# SPDX-License-Identifier: AGPL-3.0-only
"""Where a frame's margins and its calibration-screen record live: the meta
keys, the record's limits, and their survival through the fleet operations.

Every case runs against a real fleet.db in a temporary state root, through
the real claim, Reset and retire operations.
"""
import json

import pytest

from server import (
    device_dirs,
    device_policy,
    fleet_db,
    fleet_db_migrations,
    fleet_ops,
    frame_calibration as cal,
    frame_window,
    hardware,
)

SECOND_ON = {hardware.SECOND_ENV_VAR: "1"}
EE04_KEY = hardware.EVALUATION_KEY
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")
MAC = "aa:bb:cc:dd:ee:01"
OTHER_MAC = "aa:bb:cc:dd:ee:02"
SECRET = "ab" * 32
RELEASE = "fw-v1.2.2"
M = frame_window.Margins
MARGINS = M(40, 20, 44, 6)


@pytest.fixture
def root(tmp_path):
    return str(tmp_path)


@pytest.fixture
def conn(root):
    c = fleet_db.connect(root)
    yield c
    c.close()


@pytest.fixture
def owner(conn):
    return fleet_db.add_user(conn, "admin@example.test", "admin")


def _pending(conn, mac=MAC, hardware_type=EE04_KEY):
    return fleet_db.register_pending(conn, mac, SECRET, hardware_type, None, SECOND_ON)


def _device(conn, root, owner, mac=MAC):
    device_id = fleet_db.add_device(
        conn, mac, SECRET, EE04_KEY, owner, state_path="auto", environ=SECOND_ON)
    device_dirs.provision_device_dir(root, device_id, 800, 480)
    return device_id


def _audit(conn, action=cal.ACTION_CALIBRATION):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM audit_log WHERE action = ? ORDER BY id", (action,))]


def _all_audit(conn):
    return conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]


def _columns(conn):
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    return {t: [r[1] for r in conn.execute(f"PRAGMA table_info({t})")] for t in tables}


# ---- the record --------------------------------------------------------


def test_a_request_becomes_a_showing_window_at_the_first_fetch(conn):
    _pending(conn)

    assert cal.start_calibration(conn, MAC, now=1000) is True
    assert cal.calibration_mode(conn, MAC, 1000) == cal.CalibrationMode(
        "requested", 1000 + cal.REQUEST_LIMIT_S)

    assert cal.mark_shown(conn, MAC, now=1300) is True
    assert cal.calibration_mode(conn, MAC, 1300) == cal.CalibrationMode(
        "showing", 1300 + cal.CALIBRATION_LIMIT_S)

    assert cal.mark_shown(conn, MAC, now=1400) is False
    assert cal.calibration_mode(conn, MAC, 1400).until == 1300 + cal.CALIBRATION_LIMIT_S


def test_the_limits_are_the_accepted_ones():
    assert cal.CALIBRATION_LIMIT_S == 1800
    assert cal.SLEEP_CAP_S == 60
    assert cal.REQUEST_LIMIT_S == device_policy.WAKE_INTERVAL_MAX_S + 1800 == 5400


def test_a_request_lapses_and_a_showing_screen_ends_at_its_limit(conn):
    _pending(conn)
    cal.start_calibration(conn, MAC, now=1000)
    lapse = 1000 + cal.REQUEST_LIMIT_S

    assert cal.calibration_mode(conn, MAC, lapse - 1).state == "requested"
    assert cal.fleet_windows(conn, lapse - 1)[MAC].calibrating is True
    assert cal.calibration_mode(conn, MAC, lapse) == cal.CalibrationMode("off", None)
    assert cal.fleet_windows(conn, lapse) == {}
    assert cal.mark_shown(conn, MAC, now=lapse) is False

    cal.start_calibration(conn, MAC, now=lapse)
    cal.mark_shown(conn, MAC, now=lapse + 10)
    end = lapse + 10 + cal.CALIBRATION_LIMIT_S
    assert cal.calibration_mode(conn, MAC, end - 1).state == "showing"
    assert cal.fleet_windows(conn, end - 1)[MAC].calibrating is True
    assert cal.calibration_mode(conn, MAC, end).state == "off"
    assert cal.fleet_windows(conn, end) == {}


def test_a_restart_never_extends_an_active_record(conn):
    _pending(conn)
    cal.start_calibration(conn, MAC, now=1000)
    cal.mark_shown(conn, MAC, now=1100)

    assert cal.start_calibration(conn, MAC, now=1500) is True

    assert cal.calibration_mode(conn, MAC, 1500) == cal.CalibrationMode(
        "showing", 1100 + cal.CALIBRATION_LIMIT_S)


def test_finish_ends_the_screen_at_once_and_is_a_no_op_without_a_record(conn):
    _pending(conn)
    cal.finish_calibration(conn, MAC)
    cal.start_calibration(conn, MAC, now=1000)
    cal.mark_shown(conn, MAC, now=1001)

    cal.finish_calibration(conn, MAC)

    assert cal.calibration_mode(conn, MAC, 1002).state == "off"
    assert cal.fleet_windows(conn, 1002) == {}


def test_a_frame_that_does_not_exist_or_takes_no_window_cannot_start(conn):
    owner = fleet_db.add_user(conn, "admin@example.test", "admin")
    fleet_db.add_device(conn, OTHER_MAC, SECRET, hardware.LEGACY_KEY, owner, state_path="auto")
    before = _columns(conn)

    assert cal.start_calibration(conn, MAC, now=1000) is False
    assert cal.start_calibration(conn, OTHER_MAC, now=1000) is False
    assert cal.start_calibration(conn, "not-a-mac", now=1000) is False

    assert cal.calibration_mode(conn, MAC, 1000).state == "off"
    assert cal.calibration_mode(conn, OTHER_MAC, 1000).state == "off"
    assert conn.execute("SELECT COUNT(*) FROM meta WHERE key LIKE 'frame_calibration%'"
                        ).fetchone()[0] == 0
    assert _columns(conn) == before


def test_the_record_writes_no_audit_row(conn):
    _pending(conn)

    cal.start_calibration(conn, MAC, now=1000)
    cal.mark_shown(conn, MAC, now=1001)
    cal.finish_calibration(conn, MAC)

    assert _all_audit(conn) == 0


def test_clearing_margins_deletes_the_key_and_audits_old_and_new(conn):
    _pending(conn)
    cal.save_margins(conn, ACTOR, MAC, MARGINS)

    change = cal.save_margins(conn, ACTOR, MAC, None)

    assert change == cal.Change(MARGINS, None)
    assert fleet_db.meta_get(conn, "frame_window:" + MAC) is None
    rows = _audit(conn)
    assert len(rows) == 2
    assert json.loads(rows[1]["detail"]) == {"old": [40, 20, 44, 6], "new": None}


def test_a_malformed_record_reads_as_off_and_margins_still_read(conn):
    _pending(conn)
    cal.save_margins(conn, ACTOR, MAC, MARGINS)
    key = "frame_calibration_until:" + MAC
    bad = ["", "nope", "[]", '{"until":1}', '{"until":"9999999999","shown":false}',
           '{"until":9999999999,"shown":1}', '{"until":true,"shown":false}',
           '{"until":9999999999,"shown":false,"x":1}', "null"]

    for text in bad:
        fleet_db.meta_set(conn, key, text)
        assert cal.calibration_mode(conn, MAC, 5).state == "off", text
        assert cal.fleet_windows(conn, 5) == {MAC: cal.FrameWindow(MARGINS, False)}, text
        assert cal.mark_shown(conn, MAC, 5) is False


def test_a_record_key_with_a_malformed_mac_is_ignored(conn):
    fleet_db.meta_set(
        conn, "frame_calibration_until:zz", json.dumps({"until": 9999999999, "shown": False}))

    assert cal.fleet_windows(conn, 5) == {}


def test_a_calibrating_frame_without_margins_is_reported(conn):
    _pending(conn)
    cal.start_calibration(conn, MAC, now=10)

    assert cal.fleet_windows(conn, 11) == {MAC: cal.FrameWindow(None, True)}


# ---- survival through the fleet operations ----------------------------


def test_margins_and_a_live_record_survive_the_claim(conn, root, owner):
    pending_id = _pending(conn)
    cal.save_margins(conn, ACTOR, MAC, MARGINS)
    cal.start_calibration(conn, MAC, now=10)

    result = fleet_ops.claim_pending(conn, root, pending_id, owner, ACTOR, SECOND_ON)

    assert fleet_db.get_device_by_mac(conn, MAC)["id"] == result.device_id
    assert cal.margins_for(conn, MAC) == MARGINS
    assert cal.calibration_mode(conn, MAC, 11).state == "requested"
    assert cal.fleet_windows(conn, 11) == {MAC: cal.FrameWindow(MARGINS, True)}


def test_margins_and_a_live_record_survive_a_reset(conn, root, owner):
    device_id = _device(conn, root, owner)
    cal.save_margins(conn, ACTOR, MAC, MARGINS)
    cal.start_calibration(conn, MAC, now=10)

    result = fleet_ops.prepare_commit(
        conn, root, MAC, EE04_KEY, RELEASE, SECRET, ACTOR, environ=SECOND_ON, replace=True)

    assert fleet_db.get_device(conn, device_id) is None
    assert result.pending_id is not None
    assert cal.margins_for(conn, MAC) == MARGINS
    assert cal.calibration_mode(conn, MAC, 11).state == "requested"
    assert cal.save_margins(conn, ACTOR, MAC, M(1, 1, 1, 1)) == cal.Change(MARGINS, M(1, 1, 1, 1))


def test_margins_and_a_live_record_survive_retirement(conn, root, owner):
    device_id = _device(conn, root, owner)
    cal.save_margins(conn, ACTOR, MAC, MARGINS)
    cal.start_calibration(conn, MAC, now=10)

    assert fleet_db.park_retired(conn, device_id, 1700000000) is not None

    assert fleet_db.get_device(conn, device_id) is None
    assert cal.margins_for(conn, MAC) == MARGINS
    assert cal.calibration_mode(conn, MAC, 11).state == "requested"
    assert cal.fleet_windows(conn, 11) == {MAC: cal.FrameWindow(MARGINS, True)}


def test_the_audit_row_of_a_retired_frames_margins_targets_the_retired_row(conn, root, owner):
    device_id = _device(conn, root, owner)
    pending_id = fleet_db.park_retired(conn, device_id, 1700000000)

    cal.save_margins(conn, ACTOR, MAC, MARGINS)

    row = _audit(conn)[0]
    assert (row["target_type"], row["target_id"]) == ("pending", pending_id)


# ---- no schema change --------------------------------------------------


def test_the_fleet_schema_is_unchanged_by_margins_and_the_record(conn):
    assert fleet_db_migrations.SCHEMA_VERSION == len(fleet_db_migrations.MIGRATIONS) == 6
    before = _columns(conn)
    _pending(conn)
    cal.save_margins(conn, ACTOR, MAC, MARGINS)
    cal.start_calibration(conn, MAC, now=1)

    assert _columns(conn) == before
    assert "frame_window" not in " ".join(sum(before.values(), []))
