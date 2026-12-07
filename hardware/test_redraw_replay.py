# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for the redraw period replay in `redraw_replay.py`.

Exports here are synthetic: one wake every 300 s with an image change at every
wake (or every n-th wake), written the way a frame reports them (the previous
wake's record in the next row). One test reruns the tool on the committed
exports and compares with the committed outputs byte for byte.
"""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(HERE, "redraw_replay.py")

_spec = importlib.util.spec_from_file_location("redraw_replay_under_test", SCRIPT)
rr = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = rr
_spec.loader.exec_module(rr)

UTC = datetime.timezone.utc
# 2026-03-02 08:00 UTC is 09:00 in Paris: inside the daytime.
T0 = datetime.datetime(2026, 3, 2, 8, 0, 0, tzinfo=UTC)


def build_export(count, gap_s=300, change_every=1, start=T0):
    lines, prev = [], None
    for i in range(count):
        row = {"ts": (start + datetime.timedelta(seconds=gap_s * i)).isoformat(),
               "battery_mv": 3900, "fw_version": "fw-a", "boot_reason": "rtc",
               "wake_seq": 100 + i, "wifi_ms": 1100, "wifi_attempts": 1}
        if prev is not None:
            row.update({"prev_seq": 100 + i - 1, "prev_awake_ms": 1500,
                        "prev_redraw": prev, "prev_outcome": "ok"})
        lines.append(json.dumps(row, sort_keys=True))
        prev = 1 if i % change_every == 0 else 0
    return "\n".join(lines) + "\n"


@pytest.fixture
def export(tmp_path):
    def write(*args, **kw):
        path = tmp_path / "export.jsonl"
        path.write_text(build_export(*args, **kw), encoding="utf-8")
        return str(path)
    return write


def run(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = rr.main(args)
    return code, out.getvalue(), err.getvalue()


def replay(path, periods="15", out=None, window="2026-03-02T08:00:00,2026-03-02T16:00:00"):
    args = [path, "--window", window, "--periods", periods]
    if out:
        args += ["--out", out]
    return run(args)


def periods_of(tmp_path, path, periods="15,60"):
    out = str(tmp_path / "r.json")
    code, _, _ = replay(path, periods, out)
    assert code == 0
    with open(out, encoding="utf-8") as fh:
        return {p["period_min"]: p for p in json.load(fh)["periods"]}


def test_fifteen_minutes_keeps_one_redraw_in_three(export, tmp_path):
    p = periods_of(tmp_path, export(96))
    assert p[0]["redraws_done"] == 95 or p[0]["redraws_done"] == 96
    assert p[15]["redraws_kept"] * 3 == pytest.approx(p[15]["redraws_done"], abs=3)
    assert p[15]["share_removed_pct"] == pytest.approx(66.7, abs=3.5)
    assert p[0]["share_removed_pct"] == 0.0


def test_ages_follow_the_period(export, tmp_path):
    p = periods_of(tmp_path, export(96))
    assert p[15]["max_age_min"] == 10.0
    assert p[15]["mean_age_min"] == pytest.approx(5.0, abs=0.5)
    assert p[60]["max_age_min"] == 55.0
    assert p[0]["max_age_min"] == 0.0


def test_lag_and_never_shown(export, tmp_path):
    p = periods_of(tmp_path, export(96))
    assert p[15]["max_lag_min"] == 10.0
    assert p[15]["share_never_shown_pct"] <= p[15]["share_removed_pct"]
    assert p[60]["share_never_shown_pct"] > p[15]["share_never_shown_pct"]


def test_checks_per_hour_counts_every_daytime_wake(export, tmp_path):
    p = periods_of(tmp_path, export(96))
    assert p[15]["checks_per_hour"] == pytest.approx(12.0, abs=0.5)


def test_quiet_hours_wakes_do_not_count(export, tmp_path):
    # 21:00 UTC is 22:00 Paris in March (winter time, +1): window straddles 23:30 Paris.
    start = datetime.datetime(2026, 3, 2, 21, 0, tzinfo=UTC)
    path = export(48, start=start)
    out = str(tmp_path / "r.json")
    code, _, _ = replay(path, "15", out, "2026-03-02T21:00:00,2026-03-03T01:00:00")
    assert code == 0
    with open(out, encoding="utf-8") as fh:
        rep = json.load(fh)
    assert rep["daytime_hours"] == 1.5
    assert rep["daytime_wakes"] == 18


def test_sparse_changes_are_not_invented(export, tmp_path):
    p = periods_of(tmp_path, export(96, change_every=12), "15")
    assert p[0]["redraws_done"] == 8
    assert p[15]["redraws_kept"] == 8
    assert p[15]["share_removed_pct"] == 0.0


def test_output_is_labelled_and_deterministic(export):
    path = export(96)
    a = replay(path)
    b = replay(path)
    assert a == b
    assert "upper bound of savings and staleness" in a[1]
    assert "replay of a recorded window" in a[1]
    assert "command: python3 hardware/redraw_replay.py" in a[1]


def test_json_out_is_deterministic(export, tmp_path):
    path = export(96)
    one, two = str(tmp_path / "1.json"), str(tmp_path / "2.json")
    replay(path, "15,30", one)
    replay(path, "15,30", two)
    assert open(one, encoding="utf-8").read() == open(two, encoding="utf-8").read()


def test_usage_errors_exit_one(export):
    path = export(10)
    assert replay(path, "0")[0] == 1
    assert replay(path, "x")[0] == 1
    assert run([path, "--window", "nonsense"])[0] == 1
    assert run([path, "--window", "2026-03-02T09:00:00,2026-03-02T08:00:00"])[0] == 1
    assert run([path, "--window", "2026-03-02T08:00:00,2026-03-02T10:00:00",
                "--tz", "Nowhere/Land"])[0] == 1
    assert run(["/nonexistent.jsonl", "--window", "2026-03-02T08:00:00,2026-03-02T10:00:00"])[0] == 1


def test_export_without_telemetry_is_refused(tmp_path):
    path = tmp_path / "old.jsonl"
    rows = [{"ts": (T0 + datetime.timedelta(minutes=5 * i)).isoformat(), "battery_mv": 3900,
             "wake_seq": i} for i in range(20)]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    code, out, _ = replay(str(path))
    assert code == 2
    assert "REFUSED" in out


FRAMES = (
    ("a", "2026-12-04T22:00:00,2026-12-06T21:03:00", ["--seq-min", "20000"]),
    ("b", "2026-12-02T18:00:00,2026-12-04T17:38:00", []),
)


@pytest.mark.parametrize("frame,window,extra", FRAMES)
def test_committed_outputs_are_reproduced(frame, window, extra):
    export = "hardware/logs/wake-interim-2026-12-06-frame-%s-export.jsonl" % frame
    expected = "hardware/logs/redraw-replay-frame-%s-output.txt" % frame
    result = subprocess.run(
        [sys.executable, "hardware/redraw_replay.py", export, "--window", window,
         "--periods", "15,30,60,120,180,360,720", *extra,
         "--day-start", "06:00", "--day-end", "23:30", "--tz", "Europe/Paris"],
        cwd=ROOT, capture_output=True, text=True, check=True)
    with open(os.path.join(ROOT, expected), encoding="utf-8") as fh:
        assert result.stdout == fh.read()
