# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for the energy claim tool in `wakeclaim_arms.py`. Exports
are synthetic (generator in test_wakeclaim_synth.py) except one test that reads
the committed interim export of the 7.3 inch frame, taken before any change
existed. Tests assert returned values, printed text and exit codes only.
"""
import contextlib
import datetime
import importlib.util
import io
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(HERE, "..", "firmware", "tests", "fixtures", "lever_arm", "arm-cases.txt")
REAL_B = os.path.join(HERE, "logs", "wake-interim-2026-12-06-frame-b-export.jsonl")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


arms = _load("wakeclaim_arms_under_test", "wakeclaim_arms.py")
synth = _load("wakeclaim_synth_for_arms", "test_wakeclaim_synth.py")
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 3, 2, tzinfo=UTC)


def on_off_rate(off=0.8, on=0.56):
    return lambda ts: on if arms.arm_of_ts(ts) == "ON" else off


def run(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = arms.main(args)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def export(tmp_path):
    def write(text, name="export.jsonl"):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return str(path)
    return write


def energy(path, hours, *extra, start=START):
    end = start + datetime.timedelta(hours=hours)
    return run(["energy", path, "--since", start.isoformat(), "--until", end.isoformat(),
                *extra])


def test_arm_cases_agree_with_the_tool():
    lines = [x for x in open(CASES, encoding="utf-8").read().splitlines()
             if x.strip() and not x.startswith("#")]
    assert len(lines) >= 8
    for line in lines:
        fields = line.split("#")[0].split()
        assert arms.arm_of(int(fields[0])) == fields[1], line


def test_arm_cases_cover_three_midnights_and_the_start():
    times = {int(x.split()[0]) for x in open(CASES, encoding="utf-8")
             if x.strip() and not x.startswith("#")}
    midnights = [t for t in times if t % 86400 == 0 and t >= arms.ARM_EPOCH]
    for m in midnights[:3]:
        assert (m - 1) in times or m + 86399 in times
    assert len([m for m in midnights if m > arms.ARM_EPOCH]) >= 3
    assert sum(1 for t in times if t < arms.ARM_EPOCH) >= 2


def test_different_falls_are_demonstrated(export):
    path = export(synth.build_export(START, 144, rate=on_off_rate()))
    code, out, _ = energy(path, 144)
    assert code == 0
    assert "energy: demonstrated" in out
    ratio = arms.energy_interleaved(
        arms.load_series(open(path, "rb").read(), None),
        (START, START + datetime.timedelta(hours=144)), None, arms.DEFAULTS)["ratio"]
    assert ratio["low"] <= 0.7 <= ratio["high"]
    assert "not current measurements" in out
    assert "mAh" not in out


def test_equal_falls_are_not_demonstrated(export):
    path = export(synth.build_export(START, 144, rate=on_off_rate(0.8, 0.8)))
    code, out, _ = energy(path, 144)
    assert code == 0
    assert "energy: not demonstrated" in out


def test_too_few_blocks_refuse(export):
    path = export(synth.build_export(START, 72, rate=on_off_rate()))
    code, out, _ = energy(path, 72)
    assert code == 2
    assert "only 3 usable 24 h blocks, at least 4 are needed (1 missing)" in out
    assert "energy:" not in out


def test_restart_charge_and_boundary_polls_are_left_out_and_counted(export):
    restart = START + datetime.timedelta(hours=60)
    charge = START + datetime.timedelta(hours=100)
    text = synth.build_export(
        START, 192, rate=on_off_rate(),
        fw=lambda ts: "fw-b" if ts >= restart else "fw-a",
        charges=[(charge, 40.0)])
    code, out, _ = energy(export(text), 192)
    assert code == 0
    counts = arms.energy_interleaved(
        arms.load_series(text.encode(), None),
        (START, START + datetime.timedelta(hours=192)), None, arms.DEFAULTS)["counts"]
    assert counts["reset"] == 36  # 3 h at 12 polls an hour
    assert counts["charge"] > 200
    assert counts["boundary"] > 0 and counts["quiet"] > 0
    assert "within 24 h after a charge" in out


def test_firmware_selection_counts_other_firmware(export):
    text = synth.build_export(START, 192, rate=on_off_rate(),
                              fw=lambda ts: "fw-b" if ts >= START + datetime.timedelta(hours=24)
                              else "fw-a")
    code, out, _ = energy(export(text), 192, "--fw", "fw-b")
    assert code == 0
    assert "288 other firmware" in out


def test_block_above_the_band_is_left_out_and_reported(export):
    def rate(ts):
        return 2.4 if ts.date() == datetime.date(2026, 3, 4) else on_off_rate()(ts)
    text = synth.build_export(START, 192, rate=rate)
    code, out, _ = energy(export(text), 192)
    assert code == 0
    assert "block 2026-03-04" in out and "voltage span above the band" in out
    assert "voltage span of the window" in out


def test_quiet_hours_polls_stay_out_unless_asked(export):
    text = synth.build_export(START, 192, rate=on_off_rate())
    _, out, _ = energy(export(text), 192)
    _, out_all, _ = energy(export(text), 192, "--no-quiet-hours")
    assert "0 in quiet hours" not in out
    assert "0 in quiet hours" in out_all


def test_out_json_is_byte_identical(export, tmp_path):
    path = export(synth.build_export(START, 144, rate=on_off_rate()))
    for name in ("a.json", "b.json"):
        assert energy(path, 144, "--out", str(tmp_path / name))[0] == 0
    first = (tmp_path / "a.json").read_bytes()
    assert first == (tmp_path / "b.json").read_bytes()
    assert b"mAh" not in first


def test_usage_errors_exit_one(export, tmp_path):
    path = export(synth.build_export(START, 48))
    assert run(["energy", str(tmp_path / "missing.jsonl")])[0] == 1
    assert run(["energy", path, "--since", "not-a-time"])[0] == 1
    assert run(["energy", path, "--since", "2026-03-04", "--until", "2026-03-03"])[0] == 1
    assert run(["energy", path, "--sequential"])[0] == 1
    assert run(["energy", path, "--sequential", "--pre", "x", "--post", "y"])[0] == 1
    assert run(["energy", path, "--seq-min", "5", "--seq-max", "1"])[0] == 1


def test_device_filter_and_unreadable_export(export):
    text = synth.build_export(START, 144, rate=on_off_rate())
    path = export(text)
    code, _, _ = run(["energy", path, "--seq-min", "100", "--seq-max", "5000"])
    assert code in (0, 2)
    code, out, _ = run(["energy", path, "--seq-min", "9000000"])
    assert code == 2 and "refused" in out
    code, out, _ = run(["energy", export("not json\n", "bad.jsonl")])
    assert code == 2


def test_committed_frame_b_export_is_never_demonstrated():
    for since, until in (("2026-11-28T19:00", "2026-12-04T17:00"),
                         ("2026-11-30T18:00", "2026-12-02T17:38"),
                         ("2026-11-28T00:00", "2026-12-07T00:00")):
        code, out, _ = run(["energy", REAL_B, "--since", since, "--until", until])
        assert code in (0, 2)
        assert "energy: demonstrated" not in out


# --- Sequential form --------------------------------------------------------------


def redraw_hours(ts, i):
    return 8 <= ts.hour < 16 and i % 3 == 0


def seq_rate(extra):
    return lambda ts: 0.2 + (extra if 8 <= ts.hour < 16 else 0.0)


def seq_export(extra_pre, extra_post, hours_each=60):
    pre = synth.build_export(START, hours_each, rate=seq_rate(extra_pre), redraw=redraw_hours,
                             mv0=4000, hour_sigma=0.6, seed=5)
    later = START + datetime.timedelta(hours=hours_each + 12)
    post = synth.build_export(later, hours_each, rate=seq_rate(extra_post), redraw=redraw_hours,
                              mv0=3960, hour_sigma=0.6, seed=6, seq_start=5000)
    return pre + post, later


def sequential(path, later, hours_each=60, *extra):
    end = later + datetime.timedelta(hours=hours_each)
    return run(["energy", path, "--sequential", "--no-quiet-hours",
                "--pre", "%s,%s" % (START.isoformat(), (START + datetime.timedelta(hours=hours_each)).isoformat()),
                "--post", "%s,%s" % (later.isoformat(), end.isoformat()), *extra])


def test_sequential_saving_is_demonstrated_and_states_the_bias(export):
    text, later = seq_export(0.6, 0.15)
    code, out, _ = sequential(export(text), later)
    assert code == 0
    assert "energy: demonstrated" in out
    assert "biased towards a saving" in out
    assert "post over pre ratio" in out


def test_sequential_equal_windows_are_not_demonstrated(export):
    text, later = seq_export(0.6, 0.6)
    code, out, _ = sequential(export(text), later)
    assert code == 0
    assert "energy: not demonstrated" in out


def test_sequential_refuses_without_enough_control_hours(export):
    text, later = seq_export(0.6, 0.15)
    code, out, _ = sequential(export(text), later, 60, "--min-control-hours", "400")
    assert code == 2
    assert "usable control hours, at least 400 are needed" in out
    code, out, _ = sequential(export(text), later, 60, "--seq-band-mv", "5")
    assert code == 2 and "mV band" in out


def test_sequential_worse_is_flagged(export):
    text, later = seq_export(0.15, 0.6)
    code, out, _ = sequential(export(text), later)
    assert code == 0
    assert "energy: not demonstrated" in out


def test_sequential_out_json_and_non_falling_control(export, tmp_path):
    text, later = seq_export(0.6, 0.15)
    path = export(text)
    out_file = tmp_path / "s.json"
    assert sequential(path, later, 60, "--out", str(out_file))[0] == 0
    assert b'"form": "sequential"' in out_file.read_bytes()
    flat, later = seq_export(0.0, 0.0)
    code, out, _ = sequential(export(flat, "flat.jsonl"), later)
    assert code in (0, 2)


def test_blocks_of_different_regimes_refuse(export):
    text = synth.build_export(
        START, 192, rate=on_off_rate(),
        redraw=lambda ts, i: i % 3 == 0 if ts.day % 2 else i % 24 == 0)
    code, out, _ = energy(export(text), 192)
    assert code == 2
    assert "regime differs between blocks" in out
