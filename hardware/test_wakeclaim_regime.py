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
import zoneinfo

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


# --- Redraw counts over the hours in which an image change is possible --------------

PARIS = zoneinfo.ZoneInfo("Europe/Paris")
ACTIVE_PARIS_HOURS = range(6, 23)  # a frame that never changes image overnight
WIN_START = START + datetime.timedelta(hours=54)


def _active(ts):
    return ts.astimezone(PARIS).hour in ACTIVE_PARIS_HOURS


def build_night_quiet(every, win_hours=48, ref_active=_active):
    """A 5 min / 5 min reference and a window in which the image changes only in
    the active hours of the day; inside them one redraw every `every` wakes."""
    ref = synth.build_export(START, 48, rate=lambda ts: 0.75,
                             redraw=lambda ts, i: ref_active(ts) and i % 3 != 0,
                             hour_sigma=0.8, seed=11)
    win = synth.build_export(WIN_START, win_hours, rate=lambda ts: 0.22,
                             redraw=lambda ts, i: _active(ts) and i % every == 0,
                             mv0=3960, hour_sigma=0.8, seed=12, seq_start=100 + 48 * 12)
    return ref, win


def judge_text(setup, ref, win, tmp_path, win_hours=48):
    judge, _ = setup
    out = tmp_path / "judged.json"
    code, text, err = judge(ref + win, WIN_START, "--out", str(out), win_hours=win_hours)
    return code, text, err, (json.loads(out.read_text(encoding="utf-8")) if out.exists() else None)


def test_night_quiet_window_with_the_right_rate_in_active_hours_passes_the_counts(setup, tmp_path):
    ref, win = build_night_quiet(12)
    code, out, _, report = judge_text(setup, ref, win, tmp_path)
    assert code == 0
    assert "within 10 percent: yes" in out
    assert "verdict: demonstrated" in out
    counts = report["counts"]
    assert counts["active_hours"] == pytest.approx(34.0)
    assert counts["redraws_per_active_hour"] == pytest.approx(1.0)
    assert report["active_hours_of_day"] == list(ACTIVE_PARIS_HOURS)
    assert counts["wakes_per_hour"] == pytest.approx(12.0, abs=0.2)
    assert report["functional_proof"] is True


def test_old_defect_scenario_no_longer_rejects(setup, tmp_path):
    ref, win = build_night_quiet(12)
    redraws = sum(1 for line in win.splitlines() if json.loads(line).get("prev_redraw") == 1)
    assert 0.70 < redraws / 48 < 0.72  # about 0.71 per hour over 24 h of the day
    code, out, _, report = judge_text(setup, ref, win, tmp_path)
    assert code == 0
    assert report["verdict"] != "rejected"
    assert "verdict: rejected" not in out


@pytest.mark.parametrize("every, rate", [(6, 2.0), (8, 1.5), (16, 0.75), (24, 0.5)])
def test_wrong_redraw_rate_in_active_hours_fails_the_counts(setup, tmp_path, every, rate):
    ref, win = build_night_quiet(every)
    code, out, _, report = judge_text(setup, ref, win, tmp_path)
    assert code == 0
    assert report["counts"]["redraws_per_active_hour"] == pytest.approx(rate, rel=0.15)
    assert report["functional_proof"] is False
    assert "within 10 percent: no" in out
    assert "verdict: rejected" in out


def test_rate_just_inside_the_tolerance_passes(setup, tmp_path):
    ref, win = build_night_quiet(11)  # 12 / 11 = 1.09 redraws per active hour
    code, out, _, report = judge_text(setup, ref, win, tmp_path)
    assert code == 0 and report["functional_proof"] is True


def test_reference_without_a_redraw_fails_closed(setup, tmp_path):
    ref, win = build_night_quiet(12, ref_active=lambda ts: False)
    code, out, _, report = judge_text(setup, ref, win, tmp_path)
    assert code == 2
    assert "refused: reference window ref recorded no redraw" in out
    assert "verdict:" not in out
    assert report["refused"] is True and report["verdict"] is None


def test_window_without_an_active_hour_fails_closed():
    wakes = [{"ts": START + datetime.timedelta(minutes=5 * k), "cls": "nochange", "row": k}
             for k in range(12)]
    window = (START, START + datetime.timedelta(hours=1))
    counts = regime.observed_counts(wakes, window, [], {"quiet_hours": None}, {12})
    assert counts["active_hours"] == 0
    reasons = regime.count_reasons("ref", "new", {12}, counts)
    assert len(reasons) == 1
    assert "window new has no hour of the day in which reference window ref recorded a redraw" in reasons[0]


def test_active_hours_follow_the_reference_wakes_not_a_fixed_clock():
    wakes = [{"ts": datetime.datetime(2026, 3, 2, h, m, tzinfo=UTC), "cls": cls, "row": 0}
             for h in range(0, 24) for m, cls in ((0, "redraw" if h in (7, 9, 22) else "nochange"),
                                                  (5, "nochange"))]
    window = (START, START + datetime.timedelta(days=1))
    # 07:00 and 09:00 UTC are 08:00 and 10:00 in Paris; 22:00 UTC is 23:00.
    assert regime.active_hours_of_day(wakes, window, [], {"quiet_hours": None}) == {8, 10, 23}


def test_active_hours_of_the_committed_7_3_inch_export():
    raw = open(os.path.join(HERE, "logs", "wake-interim-2026-12-06-frame-b-export.jsonl"),
               encoding="utf-8").read()
    rows, polls, _ = regime.wm._load(raw)
    wakes = regime.wm.join_wakes(rows, polls)
    window = (datetime.datetime(2026, 12, 2, 18, tzinfo=UTC),
              datetime.datetime(2026, 12, 4, 17, 38, tzinfo=UTC))
    hours = regime.active_hours_of_day(wakes, window, [], costs()["frames"]["b"])
    assert hours == {1} | set(range(6, 24))
    assert not hours & {0, 2, 3, 4, 5}


def test_active_hours_of_the_committed_13_3_inch_export():
    raw = open(os.path.join(HERE, "logs", "wake-interim-2026-12-06-frame-a-export.jsonl"),
               encoding="utf-8").read()
    rows, polls, _ = regime.wm._load(raw)
    wakes = regime.wm.join_wakes(rows, polls)
    window = (datetime.datetime(2026, 12, 4, 22, tzinfo=UTC),
              datetime.datetime(2026, 12, 6, 21, 3, tzinfo=UTC))
    hours = regime.active_hours_of_day(wakes, window, [], costs()["frames"]["a"])
    assert hours == set(range(6, 24))
    assert not hours & set(range(0, 6))
