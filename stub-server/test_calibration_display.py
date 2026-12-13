#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The device server's side of the calibration screen, through a real
byos_server.py subprocess: a pending frame (just prepared or reset, not yet
claimed) is served the screen and comes back to its pairing screen, and its
pairing screen is drawn inside the frame's own window.
"""
import hashlib
import http.server
import json
import os
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in (REPO_ROOT, HERE, os.path.join(REPO_ROOT, "test-support")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import byos_calibration  # noqa: E402
import byos_server  # noqa: E402
import skypane_two_device_fleet as two_fleet  # noqa: E402
from skypane_frame_server import FrameServer  # noqa: E402

from server import (  # noqa: E402
    calibration_screen,
    device_config,
    device_policy,
    fleet_db,
    fleet_ops,
    frame_calibration,
    frame_window,
    hardware,
    poll_cycle,
)
from server.pairing import code as pairing_code  # noqa: E402
from server.pairing import image as pairing_image  # noqa: E402
from server.polling import fleet_cycle, zone_fetch  # noqa: E402

SIM_ENV = {hardware.SIM_ENV_VAR: "1"}
LANDSCAPE = hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY]
PENDING_MAC = "aa:bb:cc:00:11:22"
SECOND_MAC = "aa:bb:cc:00:11:33"
ACTOR = fleet_db.AuditActor(None, "test", None)
HEADERS = {"X-Battery-Mv": "3900", "X-Fw-Version": "1.0.0"}
MARGINS = frame_window.Margins(40, 20, 44, 6)
FAKE_CODE = "ABCD2345"
PANEL_BYTES = 192000
CLOCK_TOLERANCE_S = 5


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


class Bench:
    """A fleet with the landscape simulated frame registered, pending frames
    added on demand, and optionally the device server over it."""

    def __init__(self, state_dir, serve):
        self.state_dir = state_dir
        self.fleet = two_fleet.seed_two_device_fleet(state_dir, with_landscape=True)
        self.server = None
        if serve:
            self.server = FrameServer(state_dir, env_overrides=SIM_ENV)
            self.server.start()

    def with_db(self, action):
        conn = fleet_db.connect(self.state_dir)
        try:
            return action(conn)
        finally:
            conn.close()

    def pending(self, mac=PENDING_MAC, hardware_type=hardware.SIM_LANDSCAPE_KEY):
        """Register a pending frame and enrol it; returns its identity."""
        secret_hex = hashlib.sha256(mac.encode()).hexdigest()
        secret_sha = hashlib.sha256(secret_hex.encode()).hexdigest()
        pending_id = self.with_db(lambda conn: fleet_ops.register_frame(
            conn, mac, secret_sha, hardware_type, ACTOR, environ=SIM_ENV))
        token = None
        if self.server is not None:
            status, doc = self.server.setup(mac, secret_hex)
            assert status == 200
            token = doc["device_token"]
        return SimpleNamespace(id=pending_id, mac=mac, token=token,
                               hardware_type=hardware_type)

    def display(self, frame, headers=None):
        hdrs = dict(HEADERS)
        hdrs.update(headers or {})
        return self.server.display(frame.token, hdrs)

    def image(self, doc):
        status, body = _get(self.server.base_url + "/" + doc["image_url"].split("/", 3)[3])
        assert status == 200
        return body

    def start(self, mac, now=None):
        now = int(time.time()) if now is None else now
        assert self.with_db(lambda c: frame_calibration.start_calibration(c, mac, now))

    def finish(self, mac):
        self.with_db(lambda c: frame_calibration.finish_calibration(c, mac))

    def mode(self, mac, now=None):
        now = int(time.time()) if now is None else now
        return self.with_db(lambda c: frame_calibration.calibration_mode(c, mac, now))

    def save_margins(self, mac, margins):
        self.with_db(lambda c: frame_calibration.save_margins(c, ACTOR, mac, margins))

    def audit_actions(self):
        return self.with_db(lambda c: [
            (r["action"], r["actor_label"], r["outcome"])
            for r in c.execute("SELECT * FROM audit_log ORDER BY id")])

    def pending_row(self, frame):
        return self.with_db(lambda c: fleet_db.get_pending(c, frame.id))

    def stop(self):
        if self.server is not None:
            self.server.stop()


@pytest.fixture
def bench(tmp_path, monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    b = Bench(str(tmp_path), serve=True)
    yield b
    b.stop()


@pytest.fixture
def local(tmp_path, monkeypatch):
    """The same fleet without a server, for tests that call the pending path
    directly with a code chosen here."""
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    return Bench(str(tmp_path), serve=False)


# --- a pending frame ------------------------------------------------------


def test_pending_frame_is_shown_the_calibration_screen_and_the_clock_starts(bench):
    frame = bench.pending()
    bench.start(frame.mac)
    assert bench.mode(frame.mac).state == frame_calibration.MODE_REQUESTED
    before = int(time.time())
    status, doc = bench.display(frame)
    after = int(time.time())
    assert status == 200
    assert doc["sleep_s"] == frame_calibration.SLEEP_CAP_S == 60
    assert bench.image(doc) == calibration_screen.render_panel(LANDSCAPE)
    mode = bench.mode(frame.mac)
    assert mode.state == frame_calibration.MODE_SHOWING
    assert before + frame_calibration.CALIBRATION_LIMIT_S - CLOCK_TOLERANCE_S <= mode.until
    assert mode.until <= after + frame_calibration.CALIBRATION_LIMIT_S + CLOCK_TOLERANCE_S


def test_a_second_call_in_the_mode_serves_the_same_screen_and_keeps_the_clock(bench):
    frame = bench.pending()
    bench.start(frame.mac)
    _, first = bench.display(frame)
    until = bench.mode(frame.mac).until
    status, again = bench.display(frame)
    assert status == 200
    assert again["image_hash"] == first["image_hash"]
    assert again["sleep_s"] == 60
    assert bench.mode(frame.mac).until == until


def test_the_pending_frame_returns_to_a_pairing_screen_in_its_new_window(bench):
    frame = bench.pending()
    _, plain = bench.display(frame)
    bench.start(frame.mac)
    _, shown = bench.display(frame)
    assert shown["image_hash"] != plain["image_hash"]
    bench.save_margins(frame.mac, MARGINS)
    bench.finish(frame.mac)
    status, back = bench.display(frame)
    assert status == 200
    assert back["sleep_s"] == pairing_code.PENDING_SLEEP_S
    image = bench.image(back)
    assert len(image) == PANEL_BYTES
    assert back["image_hash"] not in (plain["image_hash"], shown["image_hash"])
    assert bench.mode(frame.mac).state == frame_calibration.MODE_OFF


def test_the_pairing_screen_is_drawn_exactly_inside_the_new_window(local, monkeypatch):
    frame = local.pending()
    row = local.pending_row(frame)
    local.save_margins(frame.mac, MARGINS)
    monkeypatch.setattr(pairing_code, "generate_code", lambda: FAKE_CODE)
    image, sleep_s = byos_server._pending_panel(
        local.state_dir, row, LANDSCAPE, int(time.time()), 3900, "1.0.0")
    drawn = frame_window.resolve_profile(LANDSCAPE, MARGINS)
    assert drawn.visible_window == frame_window.window_of(LANDSCAPE, MARGINS)
    assert image == pairing_image.render_pairing_image(drawn, FAKE_CODE)
    assert image != pairing_image.render_pairing_image(LANDSCAPE, FAKE_CODE)
    assert sleep_s == pairing_code.PENDING_SLEEP_S


def test_a_frame_without_a_record_or_margins_is_served_as_before(bench):
    frame = bench.pending()
    other = bench.pending(SECOND_MAC)
    bench.start(other.mac)
    _, first = bench.display(frame)
    bench.display(other)
    _, again = bench.display(frame)
    assert again["image_hash"] == first["image_hash"]
    assert again["sleep_s"] == pairing_code.PENDING_SLEEP_S
    issues = [a for a in bench.audit_actions() if a == (
        "pairing.issue", "frame:" + frame.id, "ok")]
    assert len(issues) == 1


# --- a registered frame ---------------------------------------------------

GEOFENCE = os.path.join(REPO_ROOT, "server", "data", "runway3.json")
INTERVAL_S = 600


class _Ledger:
    def zone_last_served(self):
        return {}

    def mark_zone_served(self, key, when):
        return None


def _answered(ledger, lat, lon, radius_nm, **kwargs):
    return zone_fetch.ZoneFetch((("adsbfi", []), ("adsblol", [])), ("adsbfi", "adsblol"), ())


def _poll_registered(bench, monkeypatch, now):
    """One real fleet cycle for the landscape frame alone."""
    frame = bench.fleet.landscape
    real_load = fleet_cycle.load_fleet
    monkeypatch.setattr(
        fleet_cycle, "load_fleet",
        lambda root, now=None: [d for d in real_load(root, now) if d.id == frame.id])
    fleet_cycle.run_fleet(
        bench.state_dir, GEOFENCE, ledger=_Ledger(), runner=poll_cycle.run_once,
        fetcher=_answered, route_transport="transport", environ=SIM_ENV, clock=lambda: now)


def _registered_display(bench, frame=None):
    frame = frame or bench.fleet.landscape
    headers = dict(two_fleet.device_headers(frame))
    headers.pop("Authorization")
    return bench.server.display(frame.token, headers)


def _panel(frame):
    with open(os.path.join(frame.frame_dir, "panel.bin"), "rb") as fh:
        return fh.read()


def _set_interval(frame, seconds):
    device_config.save_device_config(frame.state_dir, wake_interval_s=seconds)


def _paris_window_around_now():
    """A quiet-hours window that holds the present moment for about five hours."""
    now = datetime.now(device_policy.timezone_for(None))
    start = now - timedelta(hours=1)
    end = now + timedelta(hours=5)
    return start.strftime("%H:%M"), end.strftime("%H:%M")


def test_a_registered_frame_wakes_within_a_minute_while_the_record_is_active(bench):
    frame = bench.fleet.landscape
    _set_interval(frame, INTERVAL_S)
    assert _registered_display(bench)[1]["sleep_s"] == INTERVAL_S
    bench.start(frame.mac)
    assert _registered_display(bench)[1]["sleep_s"] == frame_calibration.SLEEP_CAP_S
    bench.finish(frame.mac)
    assert _registered_display(bench)[1]["sleep_s"] == INTERVAL_S


def test_a_short_interval_is_never_stretched_by_the_cap(bench):
    frame = bench.fleet.landscape
    _set_interval(frame, 60)
    bench.start(frame.mac)
    assert _registered_display(bench)[1]["sleep_s"] == 60


def test_the_holds_keep_their_own_sleep_while_the_record_is_active(bench):
    frame = bench.fleet.landscape
    _set_interval(frame, INTERVAL_S)
    bench.start(frame.mac)
    state_dir = frame.state_dir
    device_config.save_device_config(state_dir, display_enabled=False)
    assert _registered_display(bench)[1]["sleep_s"] == device_config.DISPLAY_OFF_SLEEP_S
    device_config.save_device_config(state_dir, display_enabled=True)
    with open(os.path.join(state_dir, "poll_state.json"), "w") as fh:
        json.dump({"battery_critical_active": True}, fh)
    status, parked = bench.server.display(frame.token, {
        **HEADERS, "X-Battery-Mv": "3290"})
    assert (status, parked["sleep_s"]) == (200, device_policy.BATTERY_CRITICAL_SLEEP_S)
    os.remove(os.path.join(state_dir, "poll_state.json"))
    start, end = _paris_window_around_now()
    device_config.save_device_config(
        state_dir, quiet_hours_enabled=True, quiet_hours_start=start, quiet_hours_end=end)
    quiet = _registered_display(bench)[1]["sleep_s"]
    bench.finish(frame.mac)
    assert abs(quiet - _registered_display(bench)[1]["sleep_s"]) <= CLOCK_TOLERANCE_S
    assert quiet > 3 * 3600


def test_the_clock_starts_when_the_screen_the_poll_drew_is_fetched(bench, monkeypatch):
    frame = bench.fleet.landscape
    bench.start(frame.mac)
    _registered_display(bench)
    assert bench.mode(frame.mac).state == frame_calibration.MODE_REQUESTED
    _poll_registered(bench, monkeypatch, time.time())
    assert _panel(frame) == calibration_screen.render_panel(LANDSCAPE)
    before = int(time.time())
    status, doc = _registered_display(bench)
    after = int(time.time())
    assert status == 200
    assert bench.image(doc) == calibration_screen.render_panel(LANDSCAPE)
    mode = bench.mode(frame.mac)
    assert mode.state == frame_calibration.MODE_SHOWING
    assert before + frame_calibration.CALIBRATION_LIMIT_S - CLOCK_TOLERANCE_S <= mode.until
    assert mode.until <= after + frame_calibration.CALIBRATION_LIMIT_S + CLOCK_TOLERANCE_S


def test_a_later_fetch_keeps_the_clock_where_the_first_one_set_it(bench, monkeypatch):
    frame = bench.fleet.landscape
    bench.start(frame.mac)
    _poll_registered(bench, monkeypatch, time.time())
    _registered_display(bench)
    until = bench.mode(frame.mac).until
    _registered_display(bench)
    assert bench.mode(frame.mac).until == until


def test_a_portrait_frame_with_a_stray_record_is_left_alone(bench):
    live = bench.fleet.live
    assert live.hardware_type == hardware.LEGACY_KEY
    plain = _registered_display(bench, live)[1]["sleep_s"]
    assert plain > frame_calibration.SLEEP_CAP_S
    bench.with_db(lambda c: fleet_db.meta_set(
        c, frame_calibration.CALIBRATION_META_PREFIX + live.mac,
        frame_calibration._dump_record(int(time.time()) + 3600, False)))
    status, doc = _registered_display(bench, live)
    assert (status, doc["sleep_s"]) == (200, plain)
    stored = bench.with_db(lambda c: fleet_db.meta_get(
        c, frame_calibration.CALIBRATION_META_PREFIX + live.mac))
    assert json.loads(stored)["shown"] is False


def test_a_calibration_read_error_leaves_the_normal_answer(bench, monkeypatch):
    frame = bench.fleet.landscape
    _set_interval(frame, INTERVAL_S)
    bench.start(frame.mac)

    def broken(conn, mac, now):
        raise sqlite3.OperationalError("meta unreadable")

    monkeypatch.setattr(frame_calibration, "calibration_mode", broken)
    mode = byos_calibration.mode_for(bench.state_dir, frame.mac, int(time.time()))
    assert mode.state == frame_calibration.MODE_OFF
    assert byos_calibration.capped_sleep_s(INTERVAL_S, mode) == INTERVAL_S
    assert byos_calibration.note_registered_fetch(
        bench.state_dir, frame.mac, mode, calibration_screen.render_panel(LANDSCAPE),
        hardware.SIM_LANDSCAPE_KEY, int(time.time())) is False


def test_a_display_poll_in_a_failing_server_is_still_a_200(tmp_path, monkeypatch):
    """The handler itself, with the calibration read raising: the poll answers
    200 with the frame's own sleep."""
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    local = Bench(str(tmp_path), serve=False)
    frame = local.fleet.landscape
    _set_interval(frame, INTERVAL_S)
    local.start(frame.mac)

    def broken(conn, mac, now):
        raise sqlite3.OperationalError("meta unreadable")

    monkeypatch.setattr(frame_calibration, "calibration_mode", broken)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), byos_server.Handler)
    monkeypatch.setattr(byos_server.Handler, "args", SimpleNamespace(
        state_dir=local.state_dir, sleep=30, image_url_scheme="http",
        secret="", image=None), raising=False)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, body = _get_with_headers(
            "http://127.0.0.1:%d/device/v1/display" % server.server_address[1],
            {**dict(two_fleet.device_headers(frame))})
    finally:
        server.shutdown()
        server.server_close()
    assert status == 200
    assert json.loads(body)["sleep_s"] == INTERVAL_S


def _get_with_headers(url, headers):
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
