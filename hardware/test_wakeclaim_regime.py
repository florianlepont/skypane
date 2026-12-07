# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for the redraw-period tool in `wakeclaim_regime.py` and
for the committed relative-cost file. Exports are synthetic."""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
COSTS = os.path.join(HERE, "wake-relative-costs.json")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


regime = _load("wakeclaim_regime_under_test", "wakeclaim_regime.py")
synth = _load("wakeclaim_synth_for_regime", "test_wakeclaim_synth.py")
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 3, 2, tzinfo=UTC)


def run(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = regime.main(args)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def costs():
    return json.load(open(COSTS, encoding="utf-8"))


def test_relative_rate_propagates_the_ranges():
    entry = costs()["frames"]["b"]
    rate = regime.relative_rate(entry, 11.0, 1.0)
    assert rate["point"] == pytest.approx(0.0 + 0.0097 * 11 + 0.1092)
    assert rate["low"] == pytest.approx(0.0 + 0.0071 * 11 + 0.0876)
    assert rate["high"] == pytest.approx(0.1635 + 0.0122 * 11 + 0.1308)
    assert rate["low"] < rate["point"] < rate["high"]


def test_costs_file_traces_every_value_to_a_committed_output():
    for frame in costs()["frames"].values():
        for key in ("standing_mv_per_h", "check_mv_per_wake", "redraw_mv_per_wake"):
            item = frame[key]
            assert item["low"] <= item["point"] <= item["high"]
            path = re.match(r"(\S+) line (\d+)", item["source"])
            lines = open(os.path.join(HERE, "..", path.group(1)), encoding="utf-8").read().splitlines()
            text = lines[int(path.group(2)) - 1]
            for number in (item["point"], item["low"], item["high"]):
                assert "%.4f" % number in text
    assert "mAh" not in open(COSTS, encoding="utf-8").read()


def test_predict_prints_the_prediction_the_counts_and_the_hash(tmp_path):
    code, out, _ = run(["predict", "--frame", "b", "--check-s", "300", "--redraw-s", "3600"])
    assert code == 0
    assert "predicted fall: 0.216 mV/h (range 0.166 to 0.428)" in out
    assert "11.00 checks and 1.00 redraws per hour; night: 12.00 wakes per hour" in out
    assert "not current measurements" in out and "mAh" not in out
    again = run(["predict", "--frame", "b", "--check-s", "300", "--redraw-s", "3600"])[1]
    assert out == again
    import hashlib
    assert hashlib.sha256(open(COSTS, "rb").read()).hexdigest() in out
    code, out_a, _ = run(["predict", "--frame", "a", "--check-s", "300", "--redraw-s", "3600",
                          "--out", str(tmp_path / "p.json")])
    assert "night: 0.00 wakes per hour" in out_a
    assert json.load(open(tmp_path / "p.json"))["frame"] == "a"


def test_predict_usage_errors(tmp_path):
    assert run(["predict", "--frame", "b", "--check-s", "0", "--redraw-s", "3600"])[0] == 1
    assert run(["predict", "--frame", "b", "--check-s", "300", "--redraw-s", "3600",
                "--costs", str(tmp_path / "gone.json")])[0] == 1
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    assert run(["predict", "--frame", "b", "--check-s", "300", "--redraw-s", "3600",
                "--costs", str(bad)])[0] == 1
    assert run(["predict", "--frame", "x", "--check-s", "300", "--redraw-s", "3600"])[0] == 1


# --- Judgement --------------------------------------------------------------------


def build(reference_rate, window_rate, window_redraw_every=12, ref_hours=48, win_hours=48):
    """A reference window of 5 min / 5 min wakes, a gap, then the observed window."""
    ref = synth.build_export(START, ref_hours, rate=lambda ts: reference_rate,
                             redraw=lambda ts, i: i % 3 != 0, hour_sigma=0.8, seed=11)
    later = START + datetime.timedelta(hours=ref_hours + 6)
    win = synth.build_export(later, win_hours, rate=lambda ts: window_rate,
                             redraw=lambda ts, i: i % window_redraw_every == 0,
                             mv0=3960, hour_sigma=0.8, seed=12, seq_start=100 + ref_hours * 12)
    return ref + win, later


@pytest.fixture
def setup(tmp_path):
    pred = tmp_path / "pred.json"
    assert run(["predict", "--frame", "b", "--check-s", "300", "--redraw-s", "3600",
                "--out", str(pred)])[0] == 0

    def judge(text, later, *extra, ref_hours=48, win_hours=48, prediction=None):
        path = tmp_path / "export.jsonl"
        path.write_text(text, encoding="utf-8")
        fmt = lambda a, h: "%s,%s" % (a.isoformat(), (a + datetime.timedelta(hours=h)).isoformat())  # noqa: E731
        return run(["judge", str(path), "--window", "new=" + fmt(later, win_hours),
                    "--reference", "ref=" + fmt(START, ref_hours),
                    "--prediction", str(prediction or pred), *extra])
    return judge, pred


def test_fall_inside_the_predicted_range_is_demonstrated(setup):
    judge, _ = setup
    text, later = build(0.75, 0.22)
    code, out, _ = judge(text, later)
    assert code == 0
    assert "overlaps the predicted range: yes" in out
    assert "verdict: demonstrated" in out
    assert "not current measurements" in out and "mAh" not in out
    assert "costs file SHA-256 read" in out


def test_fall_well_below_the_reference_is_demonstrated_without_overlap(setup):
    judge, _ = setup
    text, later = build(0.75, 0.5)
    code, out, _ = judge(text, later)
    assert code == 0
    assert "overlaps the predicted range: no" in out
    assert "below the reference by the half-widths: yes" in out
    assert "verdict: demonstrated" in out


def test_fall_outside_the_range_and_not_below_the_reference_is_not_demonstrated(setup):
    judge, _ = setup
    text, later = build(0.5, 0.52)
    code, out, _ = judge(text, later)
    assert code == 0
    assert "verdict: not demonstrated" in out


def test_wrong_redraw_count_is_rejected(setup):
    judge, _ = setup
    text, later = build(0.75, 0.22, window_redraw_every=6)
    code, out, _ = judge(text, later)
    assert code == 0
    assert "within 10 percent: no" in out
    assert "verdict: rejected" in out


def test_short_or_wide_windows_are_refused(setup):
    judge, _ = setup
    text, later = build(0.75, 0.22, win_hours=12)
    code, out, _ = judge(text, later, win_hours=12)
    assert code == 2 and "usable hours, at least 24" in out
    text, later = build(0.75, 3.0)
    code, out, _ = judge(text, later)
    assert code == 2 and "mV, more than the 60 mV band" in out
    assert "verdict:" not in out


def test_changed_costs_file_is_refused(setup, tmp_path):
    judge, pred = setup
    changed = tmp_path / "costs.json"
    data = costs()
    data["frames"]["b"]["redraw_mv_per_wake"]["point"] = 0.2
    changed.write_text(json.dumps(data), encoding="utf-8")
    text, later = build(0.75, 0.22)
    code, out, _ = judge(text, later, "--costs", str(changed))
    assert code == 2
    assert "costs file changed after the prediction" in out


def test_judge_usage_and_input_errors(setup, tmp_path):
    judge, pred = setup
    text, later = build(0.75, 0.22)
    code, _, err = run(["judge", str(tmp_path / "gone"), "--window", "a=2026-03-02,2026-03-03",
                        "--reference", "b=2026-03-02,2026-03-03", "--prediction", str(pred)])
    assert code == 1
    code, _, _ = run(["judge", str(tmp_path / "gone"), "--window", "bad",
                      "--reference", "b=2026-03-02,2026-03-03", "--prediction", str(pred)])
    assert code == 1
    nameless = tmp_path / "nameless.json"
    nameless.write_text(json.dumps({"costs_sha256": regime.load_costs(COSTS)[1], "frame": "z"}),
                        encoding="utf-8")
    code, _, err = judge(text, later, prediction=nameless)
    assert code == 1 and "no known frame" in err
    code, out, _ = judge("not json\n", later)
    assert code == 2


def test_out_json_is_byte_identical(setup, tmp_path):
    judge, _ = setup
    text, later = build(0.75, 0.22)
    for name in ("a.json", "b.json"):
        assert judge(text, later, "--out", str(tmp_path / name))[0] == 0
    assert (tmp_path / "a.json").read_bytes() == (tmp_path / "b.json").read_bytes()
