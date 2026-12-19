# SPDX-License-Identifier: AGPL-3.0-only
"""The first-contact status route of a prepared frame, driven by the real
device server (stub-server/byos_server.py in a subprocess) over the state
directory the companion reads: the console only reads what the device server
already writes."""
import hashlib
import json
import os
import time

import pytest

import fleet_console_support as fx
import skypane_frame_set as built
from companion import prefs
from companion.console import prepare as console_prepare
from companion_app_server import http_request
from skypane_frame_server import FrameServer
from server import device_dirs, fleet_db, fleet_ops, hardware

LIVE = hardware.LEGACY_KEY
TAG = "fw-v1.2.2"
API_BASE = "https://devices.example.test"
MAC = "02:00:00:00:00:01"
SECRET_HEX = "5e" * 32
SECRET_HASH = hashlib.sha256(SECRET_HEX.encode()).hexdigest()
FIRMWARE = "1.2.2"
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")


@pytest.fixture
def rig(app_server_in_process, tmp_path, monkeypatch):
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    built.publish_with_frame_set(server.state_dir, TAG, LIVE, tmp_path / "scratch")
    return server, fx.admin_cookie(server.state_dir), seed


@pytest.fixture
def device_server(rig):
    server, _cookie, _seed = rig
    frame = FrameServer(server.state_dir)
    frame.start()
    yield frame
    frame.stop()


def _commit(server, cookie, mac=MAC, secret_hash=SECRET_HASH):
    status, _headers, body = fx.post(server, cookie, console_prepare.COMMIT_PATH, {
        "mac": mac, "hardware_type": LIVE, "release": TAG, "secret_sha256": secret_hash,
        "profile": "plane"})
    assert status == 200
    return json.loads(body)["label_id"]


def _status(server, cookie, label_id):
    status, headers, body = fx.get(server, cookie, console_prepare.STATUS_PREFIX + label_id)
    return status, headers, json.loads(body)


def test_real_server_walk_waiting_enrolled_seen_paired(rig, device_server):
    server, cookie, seed = rig
    label = _commit(server, cookie)

    status, _headers, answer = _status(server, cookie, label)
    assert (status, answer["state"], answer["fw_version"], answer["seen_at"]) == (
        200, "waiting", None, None)

    # A wrong secret does not enrol the frame.
    assert device_server.setup(MAC, "00" * 32)[0] == 401
    assert _status(server, cookie, label)[2]["state"] == "waiting"

    enrol_status, enrolled = device_server.setup(MAC, SECRET_HEX)
    assert enrol_status == 200
    assert _status(server, cookie, label)[2]["state"] == "enrolled"

    polled_at = int(time.time())
    poll_status, _doc = device_server.display(
        enrolled["device_token"], {"X-Battery-Mv": "3900", "X-Fw-Version": FIRMWARE})
    assert poll_status == 200
    answer = _status(server, cookie, label)[2]
    assert (answer["state"], answer["fw_version"]) == ("seen", FIRMWARE)
    assert polled_at - 5 <= answer["seen_at"] <= int(time.time()) + 5

    fx.issue_code(server.state_dir, _pending_id(server.state_dir))
    status, _headers, _page = fx.post_full(server, cookie, "/pair-frame", {
        "code": fx.FAKE_CODE, "owner_user_id": str(seed.owner_id)})
    assert status == 303
    assert _status(server, cookie, label)[2]["state"] == "paired"


def _pending_id(state_dir):
    conn = fleet_db.connect(state_dir)
    try:
        return fleet_db.get_pending_by_mac(conn, MAC)["id"]
    finally:
        conn.close()


def test_real_server_walk_for_a_reset_registered_frame_is_that_of_a_new_pending_frame(
        rig, device_server):
    server, cookie, seed = rig
    profile = hardware.get_profile(LIVE)
    device_dirs.provision_device_dir(
        server.state_dir, seed.owned_id, profile.width, profile.height)
    old_token = "old-" + "7" * 40
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.set_device_token(conn, fx.MAC_OWNED, old_token)
        replaced = fleet_ops.prepare_commit(
            conn, server.state_dir, fx.MAC_OWNED, LIVE, TAG, SECRET_HASH, ACTOR, replace=True)
    finally:
        conn.close()
    label = replaced.label_id
    assert _status(server, cookie, label)[2]["state"] == "waiting"
    assert device_server.display(old_token, {"X-Fw-Version": FIRMWARE})[0] in (401, 403), (
        "the token the frame held before the reset no longer opens anything")

    enrol_status, enrolled = device_server.setup(fx.MAC_OWNED, SECRET_HEX)
    assert enrol_status == 200
    assert _status(server, cookie, label)[2]["state"] == "enrolled"
    poll_status, _doc = device_server.display(
        enrolled["device_token"], {"X-Battery-Mv": "3900", "X-Fw-Version": FIRMWARE})
    assert poll_status == 200
    answer = _status(server, cookie, label)[2]
    assert (answer["state"], answer["fw_version"]) == ("seen", FIRMWARE)
    assert isinstance(answer["seen_at"], int)


def test_status_http_is_admin_only_json_and_never_cached(rig):
    server, cookie, _seed = rig
    label = _commit(server, cookie)
    status, headers, answer = _status(server, cookie, label)
    assert status == 200
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert set(answer) == {"state", "fw_version", "seen_at"}

    path = console_prepare.STATUS_PREFIX + label
    assert http_request(server.url(path))[0] == 303
    user = fx.user_cookie(server.state_dir)
    assert fx.get(server, user, path)[0] == 404


@pytest.mark.parametrize("segment", [
    "..", "../manifest", "aa:bb:cc:00:00:03", "p_00000000", "", "not-a-label",
    "00000000-0000-4000-8000-000000000000", "A" * 8 + "-0000-4000-8000-000000000000",
    "00000000-0000-4000-8000-000000000000/extra", "%2e%2e",
])
def test_status_http_answers_404_for_anything_but_a_known_lowercase_label(rig, segment):
    server, cookie, _seed = rig
    _commit(server, cookie)
    status, headers, body = fx.get(server, cookie, console_prepare.STATUS_PREFIX + segment)
    assert status == 404
    assert headers["Cache-Control"] == "no-store"
    assert json.loads(body) == {"error": "unavailable"}


def test_a_label_in_upper_case_is_not_a_known_label(rig):
    server, cookie, _seed = rig
    label = _commit(server, cookie)
    status, _headers, _body = fx.get(
        server, cookie, console_prepare.STATUS_PREFIX + label.upper())
    assert status == 404


def test_the_status_answer_carries_no_token_hash_mac_or_pending_id(rig, device_server):
    server, cookie, _seed = rig
    label = _commit(server, cookie)
    _status_code, enrolled = device_server.setup(MAC, SECRET_HEX)
    device_server.display(enrolled["device_token"], {"X-Fw-Version": FIRMWARE})
    pending = _pending_id(server.state_dir)
    _code, headers, body = fx.get(server, cookie, console_prepare.STATUS_PREFIX + label)
    text = json.dumps(dict(headers)) + body
    for secret in (enrolled["device_token"], SECRET_HASH, SECRET_HEX, MAC, pending):
        assert secret not in text


def test_a_database_error_is_a_fixed_503(rig, monkeypatch):
    server, cookie, _seed = rig
    label = _commit(server, cookie)

    def broken(*_args, **_kwargs):
        raise fleet_db.FleetDbError("cannot open /secret/path")

    monkeypatch.setattr(fleet_ops, "prepare_contact", broken)
    status, _headers, body = fx.get(server, cookie, console_prepare.STATUS_PREFIX + label)
    assert (status, json.loads(body)) == (503, {"error": "unavailable"})
    assert "secret" not in body


def test_polling_the_status_never_writes_fleet_db(rig):
    server, cookie, _seed = rig
    label = _commit(server, cookie)
    before = fx.dump_database_text(server.state_dir)
    for _ in range(3):
        _status(server, cookie, label)
    assert fx.dump_database_text(server.state_dir) == before


def test_a_check_in_recorded_in_the_old_directory_does_not_count_as_first_contact(rig):
    server, cookie, seed = rig
    profile = hardware.get_profile(LIVE)
    directory = device_dirs.provision_device_dir(
        server.state_dir, seed.owned_id, profile.width, profile.height)
    conn = fleet_db.connect(server.state_dir)
    try:
        label = fleet_ops.prepare_commit(
            conn, server.state_dir, fx.MAC_OWNED, LIVE, TAG, SECRET_HASH, ACTOR,
            replace=True).label_id
    finally:
        conn.close()
    assert _status(server, cookie, label)[2]["state"] == "waiting"
    with open(os.path.join(directory, "battery_state.json"), "w") as handle:
        json.dump({"received_at": time.time() + 5}, handle)
    assert _status(server, cookie, label)[2]["state"] == "waiting"


def test_a_segment_that_is_not_a_lowercase_label_never_reaches_the_database(rig, monkeypatch):
    server, cookie, _seed = rig
    reads = []
    monkeypatch.setattr(
        fleet_ops, "prepare_contact", lambda *args: reads.append(args) or None)
    for segment in ("..", "ABCDEF00-0000-4000-8000-000000000000", "p_00000000", "x" * 80):
        assert fx.get(server, cookie, console_prepare.STATUS_PREFIX + segment)[0] == 404
    assert reads == []
