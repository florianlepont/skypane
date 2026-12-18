#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The getting-started wizard's fast check-ins (`server.wizard_fast`): a
frame prepared for the wizard checks in every 15 s for at most 10 minutes
from the moment it joins a network entered on its setup page, the claim
keeps that window, a claimed frame stops at its first picture or when its
wizard ends, the window also applies with the display off, and the
battery-empty and quiet-hours holds still win."""
import hashlib
import json
import os
import sys
import types
from datetime import datetime, timedelta

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in (REPO_ROOT, HERE, os.path.join(REPO_ROOT, "test-support")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import byos_calibration  # noqa: E402
import byos_server  # noqa: E402
from skypane_frame_server import FrameServer  # noqa: E402
from skypane_live_state import seed_live_like_state  # noqa: E402

from server import (  # noqa: E402
    device_policy, fleet_db, fleet_migrate, fleet_ops, hardware, wizard_fast, wizard_state,
)
from server.pairing import code as pairing_code  # noqa: E402

OWNER_EMAIL = "owner@example.com"
MAC = "aa:bb:cc:00:11:34"
SECRET_HEX = "ce" * 32
SECRET_SHA = hashlib.sha256(SECRET_HEX.encode()).hexdigest()
CLAIM_SHA = hashlib.sha256(b"ABCDEFGHIJKLMNOPQRSTUVWXY3").hexdigest()
ACTOR = fleet_db.AuditActor(None, "test", None)
NOW = 1_800_000_000
WINDOW = wizard_fast.FAST_WINDOW_S
FAST = wizard_fast.FAST_SLEEP_S
REACTIVE = device_policy.FAST_CHECKIN_SLEEP_S
# The X-Diag report of a check-in over a network just entered on the
# frame's setup page (`wn`), and of an ordinary one.
NEW_NETWORK_DIAG = "v=1;wn=1"
KNOWN_NETWORK_DIAG = "v=1;wn=-1"


def _register(state_dir, wizard=True):
    seed_live_like_state(state_dir)
    fleet_migrate.migrate(state_dir, OWNER_EMAIL, dry_run=False)
    conn = fleet_db.connect(state_dir, create=False)
    try:
        pending = fleet_ops.register_frame(conn, MAC, SECRET_SHA, hardware.LEGACY_KEY, ACTOR)
        if wizard:
            fleet_db.set_pending_claim(conn, pending, CLAIM_SHA)
            conn.commit()
        owner = int(conn.execute("SELECT id FROM users LIMIT 1").fetchone()["id"])
        return pending, owner, fleet_db.get_pending(conn, pending)
    finally:
        conn.close()


def _profile():
    return hardware.get_profile(hardware.LEGACY_KEY, os.environ)


def _pending_sleep(state_dir, row, now, new_network):
    return byos_server._pending_panel(
        state_dir, row, _profile(), now, None, None, new_network)[1]


def _claim(state_dir, owner):
    conn = fleet_db.connect(state_dir, create=False)
    try:
        result = fleet_ops.claim_by_token(conn, state_dir, CLAIM_SHA, owner, ACTOR)
    finally:
        conn.close()
    return os.path.join(state_dir, "devices", result.device_id)


def test_the_firmware_accepts_the_fast_sleep():
    # firmware/main/validate.h bounds every sleep_s the frame honours.
    with open(os.path.join(REPO_ROOT, "firmware", "main", "validate.h")) as fh:
        text = fh.read()
    assert "#define FP_SLEEP_S_MIN 1u" in text
    assert 1 <= FAST < device_policy.WAKE_INTERVAL_MIN_S
    assert WINDOW == 600


def test_the_diag_flag_says_when_a_new_network_was_joined():
    assert byos_server._joined_new_network({"X-Diag": NEW_NETWORK_DIAG})
    assert not byos_server._joined_new_network({"X-Diag": KNOWN_NETWORK_DIAG})
    assert not byos_server._joined_new_network({})


def test_a_prepared_frame_is_fast_for_ten_minutes_after_joining_its_new_network(tmp_path):
    state_dir = str(tmp_path)
    _pending, _owner, row = _register(state_dir)
    assert _pending_sleep(state_dir, row, NOW, False) == pairing_code.PENDING_SLEEP_S
    assert _pending_sleep(state_dir, row, NOW, True) == FAST
    assert _pending_sleep(state_dir, row, NOW + WINDOW - 1, False) == FAST
    assert _pending_sleep(state_dir, row, NOW + WINDOW, False) == pairing_code.PENDING_SLEEP_S
    # Joining a network again (someone at the frame) starts a new window.
    assert _pending_sleep(state_dir, row, NOW + 2 * WINDOW, True) == FAST


def test_a_classic_pending_frame_keeps_its_cadence(tmp_path):
    state_dir = str(tmp_path)
    _pending, _owner, row = _register(state_dir, wizard=False)
    assert _pending_sleep(state_dir, row, NOW, True) == pairing_code.PENDING_SLEEP_S


def test_the_claim_keeps_the_window_started_before_it(tmp_path):
    state_dir = str(tmp_path)
    pending, owner, row = _register(state_dir)
    _pending_sleep(state_dir, row, NOW, True)
    device_dir = _claim(state_dir, owner)
    assert wizard_state.fast_from(device_dir) == NOW
    assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW + WINDOW - 1) == FAST
    assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW + WINDOW) == 300


def test_a_claimed_frame_without_a_window_starts_it_at_its_first_check_in(tmp_path):
    state_dir = str(tmp_path)
    _pending, owner, _row = _register(state_dir)
    device_dir = _claim(state_dir, owner)
    assert wizard_state.fast_from(device_dir) is None
    assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW) == FAST
    assert wizard_state.fast_from(device_dir) == NOW
    assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW + 60) == FAST
    # A frame that never finishes goes back to its cadence for good.
    assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW + WINDOW) == 300
    assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW + 10 * WINDOW) == 300
    # A shorter cadence of its own is never lengthened.
    assert wizard_fast.claimed_sleep_s(device_dir, FAST - 1, NOW) == FAST - 1


@pytest.mark.parametrize("end", ("first_image", "finished"))
def test_the_fast_check_ins_stop_at_the_first_picture_or_the_end(tmp_path, end):
    state_dir = str(tmp_path)
    _pending, owner, _row = _register(state_dir)
    device_dir = _claim(state_dir, owner)
    assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW) == FAST
    if end == "first_image":
        wizard_state.mark_choices_done(device_dir, NOW)
        assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW + 1) == FAST
        wizard_state.note_first_image(device_dir, NOW + 2)
    else:
        wizard_state.finish(device_dir, NOW + 2)
    assert wizard_fast.claimed_sleep_s(device_dir, 300, NOW + 3) == 300


def test_a_frame_with_no_wizard_is_never_fast(tmp_path):
    assert wizard_fast.claimed_sleep_s(str(tmp_path), 300, NOW) == 300
    assert not os.path.exists(os.path.join(str(tmp_path), wizard_state.WIZARD_FILENAME))


def _ctx(state_dir):
    return types.SimpleNamespace(
        state_dir=state_dir, recover_mv=device_policy.BATTERY_CRITICAL_RECOVER_MV)


def _write_config(device_dir, values):
    with open(os.path.join(device_dir, "device_config.json"), "w") as fh:
        json.dump(values, fh)


def _quiet_hours_now(device_dir):
    """Quiet hours from an hour ago to an hour from now, frame time."""
    local = datetime.now(byos_server.QUIET_HOURS_TZ)
    _write_config(device_dir, {
        "quiet_hours_enabled": True,
        "quiet_hours_start": (local - timedelta(hours=1)).strftime("%H:%M"),
        "quiet_hours_end": (local + timedelta(hours=1)).strftime("%H:%M"),
    })


def test_the_holds_still_win_over_the_fast_check_ins(tmp_path):
    state_dir = str(tmp_path)
    _pending, owner, _row = _register(state_dir)
    device_dir = _claim(state_dir, owner)
    off = byos_calibration.mode_for(state_dir, MAC, NOW)
    assert byos_server._composed_sleep_s(_ctx(device_dir), 300, 3900, off) == FAST
    # The fast check-ins also apply with the display off.
    _write_config(device_dir, {"display_enabled": False})
    assert byos_server._composed_sleep_s(_ctx(device_dir), 300, 3900, off) == FAST
    _quiet_hours_now(device_dir)
    assert byos_server._composed_sleep_s(_ctx(device_dir), 300, 3900, off) > 3000


def test_the_display_answer_carries_the_fast_sleep(tmp_path):
    state_dir = str(tmp_path)
    _pending, owner, _row = _register(state_dir)
    server = FrameServer(state_dir)
    server.start()
    try:
        status, doc = server.setup(MAC, SECRET_HEX)
        assert status == 200
        token = doc["device_token"]
        status, doc = server.display(token, {"X-Diag": NEW_NETWORK_DIAG})
        assert status == 200 and doc["sleep_s"] == FAST
        device_dir = _claim(state_dir, owner)
        assert wizard_state.fast_from(device_dir) is not None
        status, doc = server.display(token, {"X-Battery-Mv": "3900"})
        assert status == 200 and doc["sleep_s"] == FAST
        wizard_state.mark_choices_done(device_dir)
        server.display(token, {"X-Battery-Mv": "3900"})
        status, doc = server.display(token, {"X-Battery-Mv": "3900"})
        assert status == 200 and doc["sleep_s"] > FAST
    finally:
        server.stop()


def _write_poll_state(device_dir, values):
    with open(os.path.join(device_dir, "poll_state.json"), "w") as fh:
        json.dump(values, fh)


def test_the_reactive_window_beats_display_off_but_not_the_battery_or_quiet_hours(tmp_path):
    from server import fast_checkins
    device_dir = str(tmp_path)
    seed_live_like_state(device_dir)
    off = byos_calibration.mode_for(device_dir, MAC, NOW)
    assert byos_server._composed_sleep_s(_ctx(device_dir), 300, 3900, off) == 300
    fast_checkins.arm(device_dir)
    assert byos_server._composed_sleep_s(_ctx(device_dir), 300, 3900, off) == REACTIVE
    _write_config(device_dir, {"display_enabled": False})
    assert byos_server._composed_sleep_s(_ctx(device_dir), 300, 3900, off) == REACTIVE
    # Battery low: the reactive window is off, display off keeps its 15 minutes.
    _write_poll_state(device_dir, {"battery_low_active": True})
    assert byos_server._composed_sleep_s(
        _ctx(device_dir), 300, 3900, off) == device_policy.DISPLAY_OFF_SLEEP_S
    _write_poll_state(device_dir, {"battery_critical_active": True, "battery_low_active": True})
    assert byos_server._composed_sleep_s(
        _ctx(device_dir), 300, 3000, off) == device_policy.BATTERY_CRITICAL_SLEEP_S
    _write_poll_state(device_dir, {})
    _quiet_hours_now(device_dir)
    assert byos_server._composed_sleep_s(_ctx(device_dir), 300, 3900, off) > 3000


def test_a_completed_wizard_step_arms_the_reactive_window(tmp_path):
    from server import fast_checkins
    state_dir = str(tmp_path)
    _pending, owner, _row = _register(state_dir)
    device_dir = _claim(state_dir, owner)
    assert fast_checkins.fast_until(device_dir, NOW) is None
    wizard_state.mark_chosen(device_dir, "look")
    assert fast_checkins.fast_until(device_dir) is not None
