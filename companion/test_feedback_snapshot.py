# SPDX-License-Identifier: AGPL-3.0-only
"""The frame state attached to feedback is a fixed allow-list of typed
values, read by the server, and nothing private reaches the stored row."""
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

import diag_seed
import health_seed
from companion import device_scope, feedback_snapshot
from companion_app_server import InProcessAppServer, http_request, session_cookie_for_state_dir, with_csrf
from provisioned_fleet import USER_A_EMAIL, device_dir, provision_fleet
from server import device_config, device_policy, fleet_db, state_store, update_result

_KEYS = sorted((
    "battery_percent", "crashes_24h", "failed_wakes_24h", "firmware_version",
    "last_checkin_at", "update_failed"))

# Private values a frame's own files and history may hold; none may reach a
# stored feedback row.
_SSID = "SkyHomeNet-5G-Private"
_BSSID = "a4:91:b1:0c:77:e2"
_IP = "192.168.77.31"
_LAT, _LON = "48.726243", "2.365247"
_PLACE = "12 rue des Lilas"
_FORBIDDEN = (_SSID, _BSSID, _IP, _LAT, _LON, _PLACE)


def _device(state_dir, device_id):
    return device_scope.Device(
        device_id, "Orly window", "legacy", "auto", device_dir(state_dir, device_id), 1)


def _now():
    return datetime.now(timezone.utc)


@pytest.fixture
def fleet(tmp_path):
    state_dir = str(tmp_path / "state")
    return state_dir, provision_fleet(state_dir)


def test_a_frame_with_no_history_attaches_only_empty_values(fleet):
    state_dir, ids = fleet
    values = json.loads(feedback_snapshot.build_snapshot(_device(state_dir, ids.a1), _now()))
    assert sorted(values) == _KEYS
    assert values == {
        "battery_percent": None, "crashes_24h": None, "failed_wakes_24h": None,
        "firmware_version": None, "last_checkin_at": None, "update_failed": False}


def test_the_snapshot_reads_battery_contact_version_counts_and_update(fleet):
    state_dir, ids = fleet
    directory = device_dir(state_dir, ids.a1)
    seen = _now() - timedelta(minutes=5)
    health_seed.seed_rows(directory, [
        {"ts": seen - timedelta(hours=1), "battery_mv": 3900, "fw_version": "fw-v1.4.0"},
        {"ts": seen, "battery_mv": 3950, "fw_version": "fw-v1.4.0"}])
    diag_seed.seed_report(directory, (seen - timedelta(minutes=30)).isoformat(),
                          diag_seed.CRASH_HEADER)
    update_result.note_result(directory, "rollback", "fw-v1.5.0")
    text = feedback_snapshot.build_snapshot(_device(state_dir, ids.a1), _now())
    values = json.loads(text)
    assert list(values) == _KEYS
    assert text == json.dumps(values, sort_keys=True)
    assert isinstance(values["battery_percent"], int) and 0 < values["battery_percent"] <= 100
    assert values["last_checkin_at"] == int(seen.timestamp())
    assert values["firmware_version"] == "fw-v1.4.0"
    assert values["crashes_24h"] >= 1
    assert values["failed_wakes_24h"] >= 1
    assert values["update_failed"] is True


def test_a_version_that_does_not_parse_is_left_out(fleet):
    state_dir, ids = fleet
    health_seed.seed_rows(device_dir(state_dir, ids.a1), [
        {"ts": _now() - timedelta(minutes=2), "fw_version": _IP}])
    values = json.loads(feedback_snapshot.build_snapshot(_device(state_dir, ids.a1), _now()))
    assert values["firmware_version"] is None


def test_a_held_frame_reads_zero_percent(fleet):
    state_dir, ids = fleet
    directory = device_dir(state_dir, ids.a1)
    health_seed.seed_rows(directory, [{"ts": _now() - timedelta(minutes=2)}])
    with open(os.path.join(directory, state_store.POLL_STATE_FILENAME), "w",
              encoding="utf-8") as fh:
        json.dump({device_policy.BATTERY_CRITICAL_STATE_KEY: True}, fh)
    values = json.loads(feedback_snapshot.build_snapshot(_device(state_dir, ids.a1), _now()))
    assert values["battery_percent"] == 0


def _seed_private_state(state_dir, device_id):
    """Put a Wi-Fi name, a BSSID, an IP, coordinates and an address in every
    place a frame's state lives: its settings file, a side file and its
    history."""
    directory = device_dir(state_dir, device_id)
    config_path = os.path.join(directory, device_config.DEVICE_CONFIG_FILENAME)
    with open(config_path, encoding="utf-8") as fh:
        config = json.load(fh)
    config.update({"wifi_ssid": _SSID, "bssid": _BSSID, "ip": _IP,
                   "place": {"lat": _LAT, "lon": _LON, "label": _PLACE}})
    with open(config_path, "w", encoding="utf-8") as fh:
        json.dump(config, fh)
    with open(os.path.join(directory, "wifi_setup_request.json"), "w", encoding="utf-8") as fh:
        json.dump({"ssid": _SSID, "bssid": _BSSID}, fh)
    health_seed.seed_rows(directory, [
        {"ts": _now() - timedelta(minutes=3), "fw_version": "fw-v1.4.0",
         "boot_reason": _BSSID, "rssi": _IP}])


def _stored_text(state_dir):
    conn = fleet_db.connect(state_dir)
    try:
        parts = []
        for table in ("feedback", "feedback_prompts", "audit_log"):
            for row in conn.execute("SELECT * FROM %s" % table):
                parts.extend(str(value) for value in tuple(row))
        return "\n".join(parts)
    finally:
        conn.close()


def test_no_private_network_or_location_value_reaches_the_stored_row(tmp_path):
    state_dir = str(tmp_path / "state")
    server = InProcessAppServer(state_dir)
    try:
        ids = provision_fleet(state_dir)
        _seed_private_state(state_dir, ids.a1)
        cookie = session_cookie_for_state_dir(state_dir, USER_A_EMAIL, "user")
        status, _headers, _body = http_request(
            server.url("/devices/%s/feedback" % ids.a1), method="POST",
            data=with_csrf(cookie, {"message": "The frame stopped at night."}),
            cookie=cookie, extra_headers={"Origin": server.base_url()})
        assert status == 303
        stored = _stored_text(state_dir)
        assert "The frame stopped at night." in stored
        assert '"firmware_version": "fw-v1.4.0"' in stored
        for value in _FORBIDDEN:
            assert value not in stored, value
    finally:
        server.stop()
