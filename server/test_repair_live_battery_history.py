# SPDX-License-Identifier: AGPL-3.0-only
"""The owner-run repair of mixed live battery history."""
import os

from server import history_db, repair_live_battery_history as repair

FRAME = "d_3d94b8f5"


def _seed(root):
    frame_dir = os.path.join(root, "devices", FRAME)
    os.makedirs(frame_dir)
    with history_db.open_db(root) as live:
        history_db.record_device_health(live, "2026-11-29T10:50:00+00:00", battery_mv=4002)
        history_db.record_device_health(live, "2026-11-29T10:57:54+00:00", battery_mv=3974)
        history_db.record_device_health(live, "2026-11-29T10:58:55+00:00", battery_mv=3974)
    with history_db.open_db(frame_dir) as other:
        history_db.record_device_health(other, "2026-11-29T10:57:54+00:00", battery_mv=3974)
        history_db.record_device_health(other, "2026-11-29T10:58:55+00:00", battery_mv=3974)
        history_db.record_device_health(other, "2026-11-29T11:00:00+00:00", battery_mv=3970)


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
