# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for `autonomy.py`: the relative autonomy table, its refusals,
and the top part of a pack's curve. Exports and parameter files are synthetic;
the committed outputs are checked for reproducibility."""
import contextlib
import copy
import datetime
import importlib.util
import io
import json
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
UTC = datetime.timezone.utc


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


autonomy = _load("autonomy_under_test", "autonomy.py")
synth = _load("wakeclaim_synth_for_autonomy", "test_wakeclaim_synth.py")


def run(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = autonomy.main(args)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


# --- Synthetic parameter and cost files ---------------------------------------


def _item(point, low=None, high=None, source="assumption: test value"):
    return {"point": point, "low": point if low is None else low,
            "high": point if high is None else high, "source": source}


def _synthetic():
    """Costs and parameters with round numbers: standing 0, check 1, redraw 10,
    frame b with no quiet hours (24 h of wakes a day)."""
    frame = {"inches": "7.3", "daytime_hours_per_day": 24.0, "quiet_hours": None,
             "standing_mv_per_h": _item(0.0), "check_mv_per_wake": _item(1.0),
             "redraw_mv_per_wake": _item(10.0)}
    costs = {"note": "synthetic", "frames": {"b": frame}}
    params = {
        "note": "synthetic", "costs_file": "costs.json",
        "reference": {"check_s": 300, "redraw_s": 300, "source": "assumption: test"},
        "frames": {"b": {"inches": "7.3", "pack_label": "3000 mAh pack, rated, not measured"}},
        "redraw_share": {"60": _item(0.25), "300": _item(0.5), "600": _item(1.0),
                         "900_and_above": _item(1.0)},
        "intervals": [{"seconds": s, "measured": s in (60, 300)}
                      for s in (60, 300, 600, 900, 1800, 3600)],
        "pairs": [{"check_s": 300, "redraw_s": 3600, "measured": False}],
        "check_windows": {"b": [
            {"name": "W1", "checks_per_h": 6.0, "redraws_per_h": 6.0, "fall": 33.0,
             "fall_low": 31.0, "fall_high": 35.0, "source": "assumption: test"},
            {"name": "W2", "checks_per_h": 12.0, "redraws_per_h": 0.0, "fall": 6.0,
             "fall_low": 5.0, "fall_high": 7.0, "source": "assumption: test"}]},
        "unmeasured_reasons": ["no window ran at this interval"],
        "pair_reasons": ["this pair never ran"],
        "widening": {"600": {"factor": 1.0, "source": "assumption: test"},
                     "900": {"factor": 2.0, "source": "assumption: test"},
                     "1800": {"factor": 1.0, "source": "assumption: test"},
                     "3600": {"factor": 1.0, "source": "assumption: test"},
                     "unobserved_pair": {"factor": 1.0, "source": "assumption: test"}},
    }
    return costs, params


def _write(tmp_path, costs, params):
    (tmp_path / "costs.json").write_text(json.dumps(costs), encoding="utf-8")
    (tmp_path / "params.json").write_text(json.dumps(params), encoding="utf-8")
    return ["--costs", str(tmp_path / "costs.json"), "--params", str(tmp_path / "params.json")]


@pytest.fixture
def synthetic(tmp_path):
    costs, params = _synthetic()

    def make(edit=None):
        c, p = copy.deepcopy(costs), copy.deepcopy(params)
        if edit:
            edit(c, p)
        return _write(tmp_path, c, p)
    return make


def table_json(tmp_path, base, *extra):
    target = tmp_path / "table.json"
    code, out, err = run(["table", "--frame", "b", *base, *extra, "--out", str(target)])
    assert code == 0, out + err
    return json.load(open(target, encoding="utf-8")), out


def rows_by_interval(report):
    return {(r["check_s"], r["redraw_s"]): r for r in report["rows"]}


# --- Table: values -------------------------------------------------------------


def test_factors_follow_the_closed_form(tmp_path, synthetic):
    report, _ = table_json(tmp_path, synthetic())
    rows = rows_by_interval(report)
    # 300 s: 12 wakes an hour, half redraws: 6 + 60 = 66. 3600 s: one redraw: 10.
    assert rows[(300, 300)]["drain"]["point"] == pytest.approx(66.0)
    assert rows[(300, 300)]["factor"]["point"] == pytest.approx(1.0)
    assert rows[(3600, 3600)]["factor"]["point"] == pytest.approx(6.6)
    assert rows[(600, 600)]["factor"]["point"] == pytest.approx(66.0 / 60.0)
    # 60 s: 60 wakes, share 0.25: 45 checks and 15 redraws = 45 + 150.
    assert rows[(60, 60)]["factor"]["point"] == pytest.approx(66.0 / 195.0)
    assert rows[(300, 3600)]["factor"]["point"] == pytest.approx(66.0 / (11 * 1 + 1 * 10))
    assert rows[(3600, 3600)]["checks_per_day"] == pytest.approx(0.0)
    assert rows[(300, 300)]["checks_per_day"] == pytest.approx(144.0)
    assert rows[(300, 300)]["redraws_per_day"] == pytest.approx(144.0)


def test_the_reference_row_is_exactly_one_with_no_range(tmp_path, synthetic):
    report, _ = table_json(tmp_path, synthetic())
    ref = rows_by_interval(report)[(300, 300)]["factor"]
    assert (ref["low"], ref["point"], ref["high"]) == pytest.approx((1.0, 1.0, 1.0))


def test_ranges_come_from_the_corners_of_the_cost_ranges(tmp_path, synthetic):
    def widen(costs, params):
        costs["frames"]["b"]["redraw_mv_per_wake"] = _item(10.0, 5.0, 20.0)
    report, _ = table_json(tmp_path, synthetic(widen))
    f = rows_by_interval(report)[(3600, 3600)]["factor"]
    # Factor = (6 + 6 R) / R at 3600 s: R = 20 gives the lowest, R = 5 the highest.
    assert f["low"] == pytest.approx((6 + 6 * 20) / 20.0)
    assert f["high"] == pytest.approx((6 + 6 * 5) / 5.0)
    assert f["low"] < f["point"] < f["high"]


def test_unmeasured_rows_are_flagged_and_widened(tmp_path, synthetic):
    report, out = table_json(tmp_path, synthetic())
    rows = rows_by_interval(report)
    assert [rows[(s, s)]["measured"] for s in (60, 300, 600, 900, 1800, 3600)] == [
        True, True, False, False, False, False]
    f = rows[(900, 900)]["factor"]
    assert f["widened_by"] == 2.0
    assert f["point"] == pytest.approx(66.0 / 40.0)
    assert f["low"] == pytest.approx(66.0 / 40.0 / 2.0)
    assert f["high"] == pytest.approx(66.0 / 40.0 * 2.0)
    assert rows[(300, 300)]["factor"]["widened_by"] == 1.0
    assert "no window ran at this interval" in out
    assert "this pair never ran" in out


def test_pair_rows_use_the_redraw_period(tmp_path, synthetic):
    report, _ = table_json(tmp_path, synthetic())
    pair = rows_by_interval(report)[(300, 3600)]
    assert pair["kind"] == "pair"
    assert pair["redraws_per_day"] == pytest.approx(24.0)
    assert pair["checks_per_day"] == pytest.approx(288.0 - 24.0)


# --- Table: days -----------------------------------------------------------------


def test_days_read_pending_without_a_reference_time(tmp_path, synthetic):
    report, out = table_json(tmp_path, synthetic())
    assert all(r["days"] is None for r in report["rows"])
    assert out.count("pending (needs the time to empty of a full discharge)") >= 8


def test_days_scale_the_reference_time_by_the_drain_ratio(tmp_path, synthetic):
    report, out = table_json(tmp_path, synthetic(), "--t-ref-days", "100")
    rows = rows_by_interval(report)
    assert rows[(300, 300)]["days"]["point"] == pytest.approx(100.0)
    assert rows[(3600, 3600)]["days"]["point"] == pytest.approx(660.0)
    assert rows[(900, 900)]["days"]["low"] == pytest.approx(100 * 66.0 / 40.0 / 2.0)
    assert "pending" not in out


def test_days_can_use_another_reference_interval(tmp_path, synthetic):
    report, _ = table_json(tmp_path, synthetic(), "--t-ref-days", "10", "--t-ref-interval", "3600")
    rows = rows_by_interval(report)
    assert rows[(3600, 3600)]["days"]["point"] == pytest.approx(10.0)
    assert rows[(300, 300)]["days"]["point"] == pytest.approx(10.0 * 10.0 / 66.0)


def test_nonpositive_reference_time_is_a_usage_error(synthetic):
    assert run(["table", "--frame", "b", *synthetic(), "--t-ref-days", "0"])[0] == 1
    assert run(["table", "--frame", "b", *synthetic(), "--t-ref-days", "-3"])[0] == 1
    assert run(["table", "--frame", "b", *synthetic(), "--t-ref-interval", "100"])[0] == 1


# --- Table: refusals ---------------------------------------------------------------


def test_a_parameter_without_a_source_makes_the_tool_exit_2(synthetic):
    def drop(_costs, params):
        del params["redraw_share"]["600"]["source"]
    code, out, err = run(["table", "--frame", "b", *synthetic(drop)])
    assert code == 2
    assert "redraw_share 600" in out + err
    assert "Wake interval" not in out


def test_a_cost_without_a_source_makes_the_tool_exit_2(synthetic):
    def drop(costs, _params):
        costs["frames"]["b"]["check_mv_per_wake"]["source"] = ""
    code, out, err = run(["table", "--frame", "b", *synthetic(drop)])
    assert code == 2
    assert "check_mv_per_wake" in out + err


def test_a_widening_without_a_source_or_a_range_order_is_refused(synthetic):
    def drop(_costs, params):
        params["widening"]["900"].pop("source")
    assert run(["table", "--frame", "b", *synthetic(drop)])[0] == 2

    def bad_order(_costs, params):
        params["redraw_share"]["300"] = _item(0.5, 0.6, 0.4)
    code, out, err = run(["table", "--frame", "b", *synthetic(bad_order)])
    assert code == 2 and "redraw_share 300" in out + err


def test_a_source_naming_a_missing_committed_file_is_refused(synthetic):
    def point_nowhere(_costs, params):
        params["redraw_share"]["300"]["source"] = "hardware/logs/no-such-output.txt line 3"
    code, out, err = run(["table", "--frame", "b", *synthetic(point_nowhere)])
    assert code == 2 and "no-such-output.txt" in out + err


def test_an_owner_reported_source_needs_its_date(synthetic):
    def undated(_costs, params):
        params["redraw_share"]["300"]["source"] = "owner-reported, chat"

    code, out, err = run(["table", "--frame", "b", *synthetic(undated)])
    assert code == 2 and "redraw_share 300" in out + err

    def dated(_costs, params):
        params["redraw_share"]["300"]["source"] = "owner-reported (2026-11-03, chat)"
    assert run(["table", "--frame", "b", *synthetic(dated)])[0] == 0


def test_usage_errors_exit_1(tmp_path, synthetic):
    assert run(["table", "--frame", "x", *synthetic()])[0] == 1
    assert run(["table", "--frame", "b", "--params", str(tmp_path / "gone.json")])[0] == 1
    assert run(["table", "--frame", "a", "--costs", str(tmp_path / "gone.json")])[0] == 1
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    assert run(["table", "--frame", "b", "--params", str(bad)])[0] == 1
    missing_frame = synthetic()
    assert run(["table", "--frame", "a", *missing_frame])[0] == 1


# --- Table: sensitivity and text rules ------------------------------------------------


def test_the_sensitivity_block_is_sorted_and_names_the_dominant_parameter(tmp_path, synthetic):
    def wide(costs, _params):
        costs["frames"]["b"]["redraw_mv_per_wake"] = _item(10.0, 4.0, 16.0)
        costs["frames"]["b"]["standing_mv_per_h"] = _item(0.0, 0.0, 0.01)
    report, out = table_json(tmp_path, synthetic(wide))
    spreads = [s["spread"] for s in report["sensitivity"][:-1]]
    assert spreads == sorted(spreads, reverse=True)
    assert report["sensitivity"][-1]["parameter"] == "widening 900"
    assert report["sensitivity"][0]["parameter"] == "redraw_mv_per_wake"
    names = {s["parameter"] for s in report["sensitivity"]}
    assert {"standing_mv_per_h", "check_mv_per_wake", "redraw_mv_per_wake",
            "redraw_share 300", "redraw_share 900_and_above", "widening 900"} <= names
    assert "Sensitivity of the 900 s factor" in out
    assert "moves it most" in out and "redraw_mv_per_wake" in out.split("moves it most")[1]


def test_only_the_pack_label_line_mentions_mah_and_no_month_figure(tmp_path, synthetic):
    _, out = table_json(tmp_path, synthetic())
    mah = [line for line in out.splitlines() if "mAh" in line]
    assert len(mah) == 1 and "rated, not measured" in mah[0]
    assert "relative estimate from voltage slopes, not a current measurement" in out.lower()
    assert not re.search(r"[0-9]+ ?(months|mois)", out, re.I)


def test_the_output_is_deterministic(tmp_path, synthetic):
    base = synthetic()
    first = run(["table", "--frame", "b", *base])[1]
    assert first == run(["table", "--frame", "b", *base])[1]
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    run(["table", "--frame", "b", *base, "--out", str(a)])
    run(["table", "--frame", "b", *base, "--out", str(b)])
    assert a.read_bytes() == b.read_bytes()


def test_the_rated_discharge_curve_is_never_read(tmp_path, synthetic, monkeypatch):
    base = synthetic()
    before = run(["table", "--frame", "b", *base])[1]
    monkeypatch.setattr(autonomy.lt, "BATTERY_DISCHARGE_CURVE", [], raising=False)
    assert run(["table", "--frame", "b", *base])[1] == before


# --- Check against the windows the costs were fitted on ---------------------------------


def test_the_table_checks_the_costs_against_the_observed_windows(tmp_path, synthetic):
    report, out = table_json(tmp_path, synthetic())
    w1, w2 = report["check_windows"]
    assert w1["predicted"]["point"] == pytest.approx(66.0) and w1["ratio"] == pytest.approx(2.0)
    assert w2["predicted"]["point"] == pytest.approx(12.0) and w2["ratio"] == pytest.approx(2.0)
    assert w1["observed"] == {"point": 33.0, "low": 31.0, "high": 35.0}
    assert "Check against the windows the costs were fitted on" in out
    assert "Predicted over observed" in out and "2.00 to 2.00" in out
    assert "model error" in out


def test_a_window_without_a_source_is_refused(synthetic):
    def drop(_costs, params):
        del params["check_windows"]["b"][0]["source"]
    code, out, err = run(["table", "--frame", "b", *synthetic(drop)])
    assert code == 2 and "check_windows b W1" in out + err


def test_no_windows_means_no_check_block(tmp_path, synthetic):
    def none(_costs, params):
        del params["check_windows"]
    report, out = table_json(tmp_path, synthetic(none))
    assert report["check_windows"] == []
    assert "Check against the windows" not in out


def test_committed_windows_quote_the_figures_of_their_output_line():
    params = json.load(open(os.path.join(HERE, "autonomy-params.json"), encoding="utf-8"))
    for windows in params["check_windows"].values():
        for w in windows:
            ref = re.match(r"(\S+) line (\d+)", w["source"])
            text = open(os.path.join(REPO, ref.group(1)), encoding="utf-8").read().splitlines()[
                int(ref.group(2)) - 1]
            for key, digits in (("fall", 3), ("fall_low", 3), ("fall_high", 3)):
                assert "%.*f" % (digits, w[key]) in text
            assert "checks %.3f/h" % w["checks_per_h"] in text
            assert "redraws %.3f/h" % w["redraws_per_h"] in text


# --- The committed files -----------------------------------------------------------------


def test_the_committed_parameters_have_sources_and_give_a_table(tmp_path):
    for frame in ("a", "b"):
        code, out, err = run(["table", "--frame", frame])
        assert code == 0, out + err
        mah = [line for line in out.splitlines() if "mAh" in line]
        assert len(mah) == 1 and "rated, not measured" in mah[0]
        assert "pending (needs the time to empty of a full discharge)" in out


def test_the_committed_table_output_is_reproduced_by_the_tool():
    path = os.path.join(REPO, "hardware", "logs", "autonomy-output.txt")
    parts = []
    for frame in ("a", "b"):
        code, out, _ = run(["table", "--frame", frame])
        assert code == 0
        parts.append("$ python3 hardware/autonomy.py table --frame %s\n%s" % (frame, out))
    assert open(path, encoding="utf-8").read() == "\n".join(parts)


# --- Curve -------------------------------------------------------------------------------


START = datetime.datetime(2026, 3, 2, 6, 0, tzinfo=UTC)  # 07:00 Paris, daytime


def curve(tmp_path, text, *extra, frame="b", base=None):
    path = tmp_path / "export.jsonl"
    path.write_text(text, encoding="utf-8")
    target = tmp_path / "curve.json"
    code, out, err = run(["curve", str(path), "--frame", frame, *(base or []), *extra,
                          "--out", str(target)])
    return code, out, err, (json.load(open(target)) if target.exists() else None)


def test_curve_cumulative_use_matches_the_closed_form(tmp_path, synthetic):
    text = synth.build_export(START, 6, gap_s=300, rate=lambda ts: 5.0,
                              redraw=lambda ts, i: i % 3 == 0, hour_sigma=0, poll_sigma=0)
    code, out, err, report = curve(tmp_path, text, base=synthetic())
    assert code == 0, out + err
    # 72 rows; the last wake has no following row. Wakes 0..70: redraws at i % 3 == 0.
    redraws = sum(1 for i in range(71) if i % 3 == 0)
    checks = 71 - redraws
    hours = (71 * 300) / 3600.0
    assert report["totals"]["redraws"] == redraws and report["totals"]["checks"] == checks
    assert report["totals"]["unknown_wakes"] == 0
    assert report["totals"]["cumulative"]["point"] == pytest.approx(
        0.0 * hours + 1.0 * checks + 10.0 * redraws)
    last = report["hours"][-1]
    assert last["cumulative"]["point"] <= report["totals"]["cumulative"]["point"] + 1e-9
    assert "total is unknown until a full discharge" in out


def test_curve_prints_voltage_against_cumulative_use_and_the_ends(tmp_path, synthetic):
    text = synth.build_export(START, 8, rate=lambda ts: 6.0, hour_sigma=0, poll_sigma=0,
                              mv0=4000.0)
    code, out, _, report = curve(tmp_path, text, base=synthetic())
    assert code == 0
    hours = report["hours"]
    assert len(hours) == 8
    assert hours[0]["median_mv"] > hours[-1]["median_mv"]
    cums = [h["cumulative"]["point"] for h in hours]
    assert cums == sorted(cums)
    assert report["summary"]["start_mv"] == hours[0]["median_mv"]
    assert report["summary"]["end_mv"] == hours[-1]["median_mv"]
    assert "not fitted" in out and "extrapolated" in out
    assert not [line for line in out.splitlines() if "mAh" in line and "rated, not measured" not in line]


def test_curve_leaves_quiet_hours_out_of_the_voltage_column(tmp_path):
    start = datetime.datetime(2026, 3, 2, 12, 0, tzinfo=UTC)  # 13:00 Paris
    text = synth.build_export(start, 24, rate=lambda ts: 2.0, hour_sigma=0, poll_sigma=0)
    code, out, err, report = curve(tmp_path, text, frame="a")
    assert code == 0, out + err
    printed = {h["hour"][11:13] for h in report["hours"]}
    # Quiet from 23:30 to 06:00 Paris is 22:30 to 05:00 UTC in March.
    assert not printed & {"23", "00", "01", "02", "03", "04"}
    assert "22" in printed and "05" in printed


def test_curve_marks_hours_after_a_reset_and_after_a_charge(tmp_path, synthetic):
    reset_at = START + datetime.timedelta(hours=4)
    charge_at = START + datetime.timedelta(hours=40)
    text = synth.build_export(
        START, 80, rate=lambda ts: 1.0, hour_sigma=0, poll_sigma=0, mv0=3900.0,
        boot=lambda ts: "power-on" if ts == reset_at else "rtc",
        charges=((charge_at, 120),))
    code, out, err, report = curve(tmp_path, text, base=synthetic())
    assert code == 0, out + err
    marks = {h["hour"]: h["marks"] for h in report["hours"]}

    def at(hours):
        return (START + datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:00:00+00:00")
    assert "reset" in marks[at(4)] and "reset" in marks[at(6)]
    assert "reset" not in marks[at(8)]
    assert "charge" in marks[at(40)] and "charge" in marks[at(63)]
    assert "charge" not in marks[at(66)]
    assert report["summary"]["marked_hours"]["reset"] >= 3
    assert report["summary"]["charges"] == 1
    # A charge starts a new segment: cumulative use restarts and is not merged.
    seg = {h["hour"]: h["segment"] for h in report["hours"]}
    assert seg[at(39)] == 1 and seg[at(40)] == 2
    assert next(h for h in report["hours"] if h["segment"] == 2)["cumulative"]["point"] < 100
    assert "new segment" in out


def test_curve_start_and_end_voltage_skip_marked_hours(tmp_path, synthetic):
    reset_at = START + datetime.timedelta(hours=1)
    text = synth.build_export(START, 12, rate=lambda ts: 3.0, hour_sigma=0, poll_sigma=0,
                              boot=lambda ts: "other" if ts == reset_at else "rtc")
    _, _, _, report = curve(tmp_path, text, base=synthetic())
    first_clear = next(h for h in report["hours"] if not h["marks"])
    assert report["summary"]["start_mv"] == first_clear["median_mv"]
    assert report["summary"]["start_hour"] == first_clear["hour"]


def test_curve_since_drops_earlier_rows_and_counts_them(tmp_path, synthetic):
    text = synth.build_export(START, 10, rate=lambda ts: 3.0, hour_sigma=0, poll_sigma=0)
    since = (START + datetime.timedelta(hours=5)).isoformat()
    code, out, err, report = curve(tmp_path, text, "--since", since, base=synthetic())
    assert code == 0, out + err
    assert report["hours"][0]["hour"] >= since
    assert "since" in out


def test_curve_counts_unknown_wakes_and_leaves_them_out(tmp_path, synthetic):
    text = synth.build_export(START, 4, rate=lambda ts: 3.0, hour_sigma=0, poll_sigma=0)
    rows = [json.loads(x) for x in text.splitlines()]
    for row in rows[10:14]:
        for key in ("prev_seq", "prev_redraw", "prev_outcome"):
            row[key] = None
    text = "\n".join(json.dumps(r) for r in rows) + "\n"
    _, out, _, report = curve(tmp_path, text, base=synthetic())
    assert report["totals"]["unknown_wakes"] >= 4
    assert "unknown wakes left out" in out


def test_curve_refuses_an_export_it_cannot_use(tmp_path, synthetic):
    assert curve(tmp_path, "", base=synthetic())[0] == 2
    assert run(["curve", str(tmp_path / "gone.jsonl"), "--frame", "b", *synthetic()])[0] == 1
    text = synth.build_export(START, 2, rate=lambda ts: 1.0)
    assert curve(tmp_path, text, "--since", "2030-01-01T00:00:00Z", base=synthetic())[0] == 2
    assert curve(tmp_path, text, "--since", "not a time", base=synthetic())[0] == 1


def test_curve_output_ignores_the_rated_discharge_curve(tmp_path, synthetic, monkeypatch):
    text = synth.build_export(START, 6, rate=lambda ts: 4.0, hour_sigma=0, poll_sigma=0)
    base = synthetic()
    first = curve(tmp_path, text, base=base)[1]
    monkeypatch.setattr(autonomy.lt, "BATTERY_DISCHARGE_CURVE", [], raising=False)
    assert curve(tmp_path, text, base=base)[1] == first


def test_the_committed_curve_output_is_reproduced_by_the_tool():
    out_path = os.path.join(REPO, "hardware", "logs", "pack-curve-top-output.txt")
    export = os.path.join(REPO, "hardware", "logs", "pack-10000-full-history-export.jsonl")
    text = open(out_path, encoding="utf-8").read()
    command = text.splitlines()[0]
    assert command.startswith("$ python3 hardware/autonomy.py curve ")
    args = command[len("$ python3 hardware/autonomy.py "):].split()
    args[1] = export
    code, out, err = run(args)
    assert code == 0, err
    assert text == command + "\n" + out
