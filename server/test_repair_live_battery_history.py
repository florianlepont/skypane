# SPDX-License-Identifier: AGPL-3.0-only
"""The owner-run repair of mixed live battery history."""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from server import fleet_db, hardware, history_db, repair_live_battery_history as repair

FRAME = "d_3d94b8f5"
MAC = "aa:bb:cc:dd:ee:01"
SECRET = "5" * 64
TOKEN = "tok-secret-value"
SCRIPT = str(Path(__file__).resolve().parent / "repair_live_battery_history.py")
PAST = "2020-01-05"


def _cli(root, *args):
    """The tool as the owner runs it: a subprocess of `python3 -I <script>`."""
    return subprocess.run(
        [sys.executable, "-I", SCRIPT, "--state-dir", str(root), *args],
        capture_output=True, text=True, timeout=60)


def _fleet(root, with_live=True):
    conn = fleet_db.connect(str(root))
    owner = fleet_db.add_user(conn, "owner@example.com", "admin")
    live_id = None
    if with_live:
        live_id = fleet_db.add_device(
            conn, MAC, SECRET, hardware.LEGACY_KEY, owner, token=TOKEN,
            state_path=".")
    conn.close()
    return live_id


def _fleet_state(root):
    conn = fleet_db.connect(str(root), create=False)
    try:
        meta = fleet_db.meta_get(conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE)
        audit = [dict(r) for r in conn.execute(
            "SELECT * FROM audit_log WHERE action = ?",
            (fleet_db.ACTION_BATTERY_CLEAN_SINCE,))]
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        return meta, audit, version
    finally:
        conn.close()


def _seed(root, day="2026-11-29"):
    frame_dir = os.path.join(root, "devices", FRAME)
    os.makedirs(frame_dir)
    with history_db.open_db(root) as live:
        history_db.record_device_health(live, day + "T10:50:00+00:00", battery_mv=4002)
        history_db.record_device_health(live, day + "T10:57:54+00:00", battery_mv=3974)
        history_db.record_device_health(live, day + "T10:58:55+00:00", battery_mv=3974)
    with history_db.open_db(frame_dir) as other:
        history_db.record_device_health(other, day + "T10:57:54+00:00", battery_mv=3974)
        history_db.record_device_health(other, day + "T10:58:55+00:00", battery_mv=3974)
        history_db.record_device_health(other, day + "T11:00:00+00:00", battery_mv=3970)


def _live_readings(root):
    with history_db.open_db(root) as conn:
        return sorted(r["battery_mv"] for r in history_db.recent_device_health(conn))


def test_dry_run_reports_and_removes_nothing(tmp_path, capsys):
    _seed(str(tmp_path))
    assert repair.main(["--state-dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "rows matching another frame's own history: 2" in out
    assert "%s: 2 rows" % FRAME in out
    assert "dry run" in out
    assert _live_readings(str(tmp_path)) == [3974, 3974, 4002]


def test_apply_removes_only_the_matching_live_rows(tmp_path):
    _seed(str(tmp_path))
    assert repair.main(["--state-dir", str(tmp_path), "--apply"]) == 0
    assert _live_readings(str(tmp_path)) == [4002]
    frame_dir = os.path.join(str(tmp_path), "devices", FRAME)
    with history_db.open_db(frame_dir) as conn:
        assert len(history_db.recent_device_health(conn)) == 3
    assert repair.main(["--state-dir", str(tmp_path), "--apply"]) == 0


def test_a_live_only_history_is_left_alone(tmp_path, capsys):
    with history_db.open_db(str(tmp_path)) as live:
        history_db.record_device_health(live, "2026-11-29T10:50:00+00:00", battery_mv=4002)
    assert repair.main(["--state-dir", str(tmp_path), "--apply"]) == 0
    assert "nothing to do" in capsys.readouterr().out
    assert _live_readings(str(tmp_path)) == [4002]


def test_missing_live_history_is_refused(tmp_path, capsys):
    assert repair.main(["--state-dir", str(tmp_path)]) == 2
    assert "refused" in capsys.readouterr().err


def test_report_dates_name_the_first_and_last_matching_row_and_no_secret(tmp_path):
    _seed(str(tmp_path), PAST)
    _fleet(tmp_path)
    done = _cli(tmp_path)
    assert done.returncode == 0, done.stderr
    assert "%s: 2 rows first=%sT10:57:54+00:00 last=%sT10:58:55+00:00" % (
        FRAME, PAST, PAST) in done.stdout
    assert "matching live rows span %sT10:57:54+00:00 .. %sT10:58:55+00:00" % (
        PAST, PAST) in done.stdout
    for secret in (MAC, SECRET, TOKEN, "owner@example.com"):
        assert secret not in done.stdout + done.stderr


def test_report_dates_say_so_when_no_live_row_matches(tmp_path):
    with history_db.open_db(str(tmp_path)) as live:
        history_db.record_device_health(live, PAST + "T10:50:00+00:00", battery_mv=4002)
    done = _cli(tmp_path)
    assert done.returncode == 0
    assert "no matching live rows" in done.stdout
    assert "own_first=" not in done.stdout


def test_report_own_first_lists_every_other_frame_even_without_a_match(tmp_path):
    root = str(tmp_path)
    with history_db.open_db(root) as live:
        history_db.record_device_health(live, PAST + "T10:50:00+00:00", battery_mv=4002)
    empty = os.path.join(root, "devices", "d_00000001")
    os.makedirs(empty)
    with history_db.open_db(empty):
        pass
    other = os.path.join(root, "devices", FRAME)
    os.makedirs(other)
    with history_db.open_db(other) as conn:
        # Text order and instant order disagree: the +05:00 reading is the earlier instant.
        history_db.record_device_health(conn, "2020-01-03T06:00:00+00:00", battery_mv=3900)
        history_db.record_device_health(conn, "2020-01-03T10:00:00+05:00", battery_mv=3901)
    done = _cli(tmp_path)
    assert done.returncode == 0, done.stderr
    assert "no matching live rows" in done.stdout
    assert "  %s: own_first=2020-01-03T10:00:00+05:00" % FRAME in done.stdout
    assert "  d_00000001: own_first=none" in done.stdout


def _assert_nothing_written(root, before):
    assert _fleet_state(root) == before


@pytest.mark.parametrize("value", [
    "nope", "2020-01-05", "2020-01-05T12:08:00", "2020-01-05 12:08:00Z",
    "2020-01-05T12:08:00+01:00", "2020-01-05T12:08:00.5Z", "2020-13-05T12:08:00Z",
    "2020-01-05T12:08:00Z\n",
])
def test_clean_since_refuses_a_value_that_does_not_parse(tmp_path, value):
    _seed(str(tmp_path), PAST)
    _fleet(tmp_path)
    before = _fleet_state(tmp_path)
    done = _cli(tmp_path, "--record-clean-since", value)
    assert done.returncode == 2
    assert done.stderr.startswith("refused:")
    _assert_nothing_written(tmp_path, before)


def test_clean_since_refuses_the_future(tmp_path):
    _seed(str(tmp_path), PAST)
    _fleet(tmp_path)
    before = _fleet_state(tmp_path)
    done = _cli(tmp_path, "--record-clean-since", "2999-01-01T00:00:00Z")
    assert done.returncode == 2
    assert "future" in done.stderr
    _assert_nothing_written(tmp_path, before)


@pytest.mark.parametrize("value", [PAST + "T10:58:55Z", PAST + "T10:58:54Z", "2019-01-01T00:00:00Z"])
def test_clean_since_must_be_later_than_the_latest_matching_row(tmp_path, value):
    _seed(str(tmp_path), PAST)
    _fleet(tmp_path)
    before = _fleet_state(tmp_path)
    done = _cli(tmp_path, "--record-clean-since", value)
    assert done.returncode == 2
    assert "not later than the latest matching live row" in done.stderr
    _assert_nothing_written(tmp_path, before)


def test_clean_since_refuses_without_fleet_db_or_live_frame(tmp_path):
    _seed(str(tmp_path), PAST)
    done = _cli(tmp_path, "--record-clean-since", PAST + "T12:08:00Z")
    assert done.returncode == 2
    assert "no fleet.db" in done.stderr
    assert not os.path.exists(fleet_db.fleet_db_path(str(tmp_path)))
    _fleet(tmp_path, with_live=False)
    before = _fleet_state(tmp_path)
    done = _cli(tmp_path, "--record-clean-since", PAST + "T12:08:00Z")
    assert done.returncode == 2
    assert "no live frame" in done.stderr
    _assert_nothing_written(tmp_path, before)


def test_clean_since_cannot_be_combined_with_apply(tmp_path):
    _seed(str(tmp_path), PAST)
    _fleet(tmp_path)
    before = _fleet_state(tmp_path)
    done = _cli(tmp_path, "--apply", "--record-clean-since", PAST + "T12:08:00Z")
    assert done.returncode == 2
    assert _live_readings(str(tmp_path)) == [3974, 3974, 4002]
    _assert_nothing_written(tmp_path, before)


def test_clean_since_records_the_instant_once_with_one_audit_row(tmp_path):
    _seed(str(tmp_path), PAST)
    live_id = _fleet(tmp_path)
    done = _cli(tmp_path, "--record-clean-since", PAST + "T12:08:00Z")
    assert done.returncode == 0, done.stderr
    assert "recorded clean cut-off instant %sT12:08:00Z" % PAST in done.stdout
    meta, audit, version = _fleet_state(tmp_path)
    assert meta == PAST + "T12:08:00Z"
    assert version == fleet_db.SCHEMA_VERSION == 5
    assert len(audit) == 1
    row = audit[0]
    assert (row["actor_label"], row["actor_user_id"], row["target_type"],
            row["target_id"], row["outcome"]) == ("cli", None, "device", live_id, "ok")
    assert json.loads(row["detail"]) == {"clean_since": meta, "previous": None}
    assert _live_readings(str(tmp_path)) == [3974, 3974, 4002]  # nothing deleted
    again = _cli(tmp_path, "--record-clean-since", PAST + "T12:08:00+00:00")
    assert again.returncode == 0
    assert "unchanged: %sT12:08:00Z" % PAST in again.stdout
    assert _fleet_state(tmp_path) == (meta, audit, 5)


def test_clean_since_replacing_a_value_keeps_the_previous_one_in_the_audit(tmp_path):
    _seed(str(tmp_path), PAST)
    _fleet(tmp_path)
    assert _cli(tmp_path, "--record-clean-since", PAST + "T12:08:00Z").returncode == 0
    assert _cli(tmp_path, "--record-clean-since", PAST + "T13:00:00+00:00").returncode == 0
    meta, audit, _ = _fleet_state(tmp_path)
    assert meta == PAST + "T13:00:00Z"
    assert [json.loads(r["detail"])["previous"] for r in audit] == [None, PAST + "T12:08:00Z"]


@pytest.mark.parametrize("spelling", ["2026-11-29T12:08:00Z", "2026-11-29T12:08:00+00:00"])
def test_clean_since_takes_the_owners_instant_in_either_spelling(tmp_path, spelling):
    _seed(str(tmp_path))
    _fleet(tmp_path)
    now = datetime(2026, 11, 29, 13, 0, tzinfo=timezone.utc)
    code, lines = repair.run(str(tmp_path), False, spelling, now)
    assert code == 0, lines
    assert _fleet_state(tmp_path)[0] == "2026-11-29T12:08:00Z"
    early = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    code, lines = repair.run(str(tmp_path), False, "2026-11-29T12:08:01Z", early)
    assert code == 2 and "future" in lines[0]


def test_clean_since_reader_returns_none_for_absent_or_malformed_text(tmp_path):
    _fleet(tmp_path)
    conn = fleet_db.connect(str(tmp_path))
    try:
        assert fleet_db.live_battery_clean_since(conn) is None
        fleet_db.meta_set(conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE, "last tuesday")
        assert fleet_db.live_battery_clean_since(conn) is None
        fleet_db.meta_set(conn, fleet_db.META_LIVE_BATTERY_CLEAN_SINCE, "2026-11-29T12:08:00Z")
        assert fleet_db.live_battery_clean_since(conn) == datetime(
            2026, 11, 29, 12, 8, tzinfo=timezone.utc)
    finally:
        conn.close()
