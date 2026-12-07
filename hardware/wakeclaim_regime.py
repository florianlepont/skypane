#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Redraw-period claim: predict a regime's voltage fall, then judge the window.
Standard library only.

    python3 hardware/wakeclaim_regime.py predict --frame {a,b} --check-s N \\
        --redraw-s N [--costs FILE] [--out FILE]
    python3 hardware/wakeclaim_regime.py judge EXPORT --window NAME=START,END \\
        --reference NAME=START,END --prediction FILE [--costs FILE] [--out FILE]

`predict` computes the fall in mV per hour of a regime pair (a check interval
and a redraw period) from the relative costs in wake-relative-costs.json
(standing fall, check wake, redraw wake, each with a range) and prints it with
the wake counts it assumed and the SHA-256 of the costs file. Write its output
down before the setting is switched on; `judge` refuses a prediction made with
different costs.

`judge` fits the observed window and a reference window (the 5 min / 5 min
regime), both one regime, at least 24 usable hours and within 60 mV:

    demonstrated  iff  the observed 95 percent range overlaps the predicted
                       range, or the observed fall lies below the reference
                       fall by at least the two half-widths

and checks, from the wake counts, that redraws per active hour are within 10
percent of 3600 / redraw period and wakes per daytime hour within 10 percent of
3600 / check interval; otherwise the verdict is rejected. An active hour is an
hour of the day (Europe/Paris clock) in which the reference window recorded at
least one redraw: a frame that never changes image overnight cannot redraw
then, whatever its period. The set is read from the reference window of the same
export and printed. A reference with no redraw, or a window with no active
hour, is refused.

Every figure is a relative voltage-based estimate, not a current measurement.
Exit 0 is a verdict, 2 a refusal, 1 a usage error.
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import sys
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_COSTS = os.path.join(HERE, "wake-relative-costs.json")
_spec = importlib.util.spec_from_file_location(
    "wakeclaim_for_regime", os.path.join(HERE, "wakeclaim.py"))
wc = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = wc
_spec.loader.exec_module(wc)
wm = wc.wm
lt = wc.lt

COUNT_TOLERANCE = 0.10
STEP = datetime.timedelta(minutes=5)
CLOCK = zoneinfo.ZoneInfo("Europe/Paris")
RELATIVE_LINE = ("These figures are relative voltage-based estimates in mV per hour, "
                 "not current measurements.")


# --- Prediction --------------------------------------------------------------------


def load_costs(path):
    """(costs dict, SHA-256 of the file text). ValueError for an unusable file."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError) as exc:
        raise ValueError("cannot read the costs file %s: %s" % (path, exc))


def relative_rate(costs, checks_per_hour, redraws_per_hour):
    """Predicted fall in mV per hour of one frame's costs entry: standing fall
    plus check and redraw wakes per hour, with the range propagated from the
    ranges of the three costs (all non-negative, so the range ends are the
    sums of the range ends)."""
    out = {}
    for key in ("point", "low", "high"):
        out[key] = (costs["standing_mv_per_h"][key]
                    + costs["check_mv_per_wake"][key] * checks_per_hour
                    + costs["redraw_mv_per_wake"][key] * redraws_per_hour)
    return out


def assumed_counts(frame_costs, check_s, redraw_s):
    """Wakes per hour by day and by night, and the wall-clock averages the costs
    were fitted on. A wake is a check or a redraw; no frame wakes in quiet hours."""
    redraws = min(3600.0 / redraw_s, 3600.0 / check_s)
    checks = 3600.0 / check_s - redraws
    share = frame_costs["daytime_hours_per_day"] / 24.0
    return {"daytime_checks_per_hour": checks, "daytime_redraws_per_hour": redraws,
            "daytime_wakes_per_hour": 3600.0 / check_s,
            "night_wakes_per_hour": 0.0 if frame_costs["quiet_hours"] else 3600.0 / check_s,
            "daytime_hours_per_day": frame_costs["daytime_hours_per_day"],
            "checks_per_wall_hour": checks * share, "redraws_per_wall_hour": redraws * share}


def build_prediction(costs, costs_sha, frame, check_s, redraw_s):
    entry = costs["frames"][frame]
    counts = assumed_counts(entry, check_s, redraw_s)
    return {"frame": frame, "check_s": check_s, "redraw_s": redraw_s,
            "costs_sha256": costs_sha, "assumed": counts,
            "predicted": relative_rate(entry, counts["checks_per_wall_hour"],
                                       counts["redraws_per_wall_hour"]),
            "relative_estimate": True}


def print_prediction(pred, out=print):
    a, p = pred["assumed"], pred["predicted"]
    out("prediction, frame %s, check every %g s, redraw every %g s" % (
        pred["frame"], pred["check_s"], pred["redraw_s"]))
    out(RELATIVE_LINE)
    out("daytime (%g h a day): %.2f checks and %.2f redraws per hour; night: %.2f wakes per hour"
        % (a["daytime_hours_per_day"], a["daytime_checks_per_hour"],
           a["daytime_redraws_per_hour"], a["night_wakes_per_hour"]))
    out("predicted fall: %.3f mV/h (range %.3f to %.3f)" % (p["point"], p["low"], p["high"]))
    out("costs file SHA-256: %s" % pred["costs_sha256"])


# --- Judgement ---------------------------------------------------------------------


def _hour_of_day(ts):
    return ts.astimezone(CLOCK).hour


def _counted(ts, excluded, quiet):
    return not wm._inside(ts, excluded) and not (quiet and lt.is_trend_quiet(ts, quiet))


def _daytime_hours(window, excluded, quiet, only=None):
    """Hours of the window not excluded and not quiet; with `only`, just those
    whose hour of the day is in the set."""
    start, end = window
    hours, ts = 0.0, start
    while ts < end:
        if _counted(ts, excluded, quiet) and (only is None or _hour_of_day(ts) in only):
            hours += STEP.total_seconds() / 3600
        ts += STEP
    return hours


def _counted_wakes(wakes, window, resets, frame_costs):
    """(wakes of the window outside reset and quiet hours, excluded, quiet)."""
    excluded = wm._excluded_intervals(window[0], window[1], resets,
                                      wm.RATES_DEFAULTS["reset_hours"])
    quiet = tuple(frame_costs["quiet_hours"]) if frame_costs["quiet_hours"] else None
    day = [w for w in wakes if window[0] <= w["ts"] < window[1] and _counted(w["ts"], excluded, quiet)]
    return day, excluded, quiet


def active_hours_of_day(wakes, window, resets, frame_costs):
    """Hours of the day (Europe/Paris clock) in which at least one wake of the
    window reported a redraw: the hours in which an image change is possible.
    Read from the reference window, the frame's own recording at the reference
    setting, never chosen by hand."""
    day, _, _ = _counted_wakes(wakes, window, resets, frame_costs)
    return {_hour_of_day(w["ts"]) for w in day if w["cls"] == "redraw"}


def observed_counts(wakes, window, resets, frame_costs, active_hours):
    """Wakes per daytime hour and redraws per active hour of a window, reset
    and quiet hours left out. A redraw outside the active hours is not counted
    and neither is the time they take."""
    day, excluded, quiet = _counted_wakes(wakes, window, resets, frame_costs)
    hours = _daytime_hours(window, excluded, quiet)
    active = _daytime_hours(window, excluded, quiet, active_hours)
    redraws = sum(1 for w in day if w["cls"] == "redraw" and _hour_of_day(w["ts"]) in active_hours)
    return {"daytime_hours": hours, "active_hours": active,
            "wakes_per_hour": len(day) / hours if hours > 0 else 0.0,
            "redraws_per_active_hour": redraws / active if active > 0 else 0.0}


def count_reasons(reference_name, window_name, active_hours, counts):
    """Why the counts cannot be judged (fail closed), or an empty list."""
    if not active_hours:
        return ["reference window %s recorded no redraw, so the hours in which the image "
                "can change cannot be derived and the redraw counts cannot be judged"
                % reference_name]
    if counts["active_hours"] <= 0:
        return ["window %s has no hour of the day in which reference window %s recorded a "
                "redraw, so the redraw counts cannot be judged" % (window_name, reference_name)]
    return []


def _span_mv(polls, window, resets):
    p = wm.RATES_DEFAULTS
    excluded = wm._excluded_intervals(window[0], window[1], resets, p["reset_hours"])
    inside = [q for q in polls if window[0] <= q.ts < window[1]]
    bins = wm._hour_bins(inside, window[0], (p["quiet_start"], p["quiet_end"]), excluded,
                         p["min_hour_polls"])
    return max(y for _, y in bins) - min(y for _, y in bins) if bins else 0.0


def _window_reasons(label, stats, span, p):
    reasons = []
    if stats["usable_hours"] < p["min_usable_hours"] or stats["fall"] is None:
        reasons.append("%s window %s has %d usable hours, at least %g are needed"
                       % (label, stats["name"], stats["usable_hours"], p["min_usable_hours"]))
    if span > p["band_mv"]:
        reasons.append("%s window %s spans %.0f mV, more than the %g mV band"
                       % (label, stats["name"], span, p["band_mv"]))
    return reasons


def _within(observed, expected):
    return abs(observed - expected) <= COUNT_TOLERANCE * expected


def judge(rows, polls, prediction, frame_costs, window, reference):
    """The judgement as a plain dict. `refused` with `reasons`, or a `verdict`."""
    p = dict(wm.RATES_DEFAULTS)
    wakes = wm.join_wakes(rows, polls)
    resets = wm.reset_times(rows, polls)
    stats = {label: wm.window_stats(polls, wakes, w, resets, p)
             for label, w in (("window", window), ("reference", reference))}
    spans = {label: _span_mv(polls, w[1:], resets)
             for label, w in (("window", window), ("reference", reference))}
    reasons = []
    for label in ("window", "reference"):
        reasons += _window_reasons(label, stats[label], spans[label], p)
    result = {"refused": bool(reasons), "reasons": reasons, "verdict": None,
              "windows": {k: {kk: v[kk] for kk in ("name", "usable_hours", "fall", "se",
                                                   "half_width", "median_mv")}
                          for k, v in stats.items()}, "span_mv": spans}
    if reasons:
        return result
    active = active_hours_of_day(wakes, reference[1:], resets, frame_costs)
    counts = observed_counts(wakes, window[1:], resets, frame_costs, active)
    reasons = count_reasons(reference[0], window[0], active, counts)
    if reasons:
        return dict(result, refused=True, reasons=reasons)
    result["active_hours_of_day"] = sorted(active)
    return _verdict(result, stats, prediction, counts)


def _verdict(result, stats, prediction, counts):
    obs, ref, pred = stats["window"], stats["reference"], prediction["predicted"]
    low, high = obs["fall"] - obs["half_width"], obs["fall"] + obs["half_width"]
    overlap = high >= pred["low"] and low <= pred["high"]
    below = ref["fall"] - obs["fall"] >= obs["half_width"] + ref["half_width"]
    expected = {"wakes_per_hour": prediction["assumed"]["daytime_wakes_per_hour"],
                "redraws_per_active_hour": prediction["assumed"]["daytime_redraws_per_hour"]}
    proof = all(_within(counts[k], expected[k]) for k in expected)
    result.update({"observed_range": [low, high], "overlaps_prediction": overlap,
                   "below_reference": below, "counts": counts, "expected_counts": expected,
                   "functional_proof": proof})
    result["verdict"] = ("rejected" if not proof
                         else "demonstrated" if overlap or below else "not demonstrated")
    return result


def _ranges(hours):
    """'1, 6-23' from a sorted list of hours of the day."""
    runs = []
    for h in hours:
        if runs and h == runs[-1][1] + 1:
            runs[-1][1] = h
        else:
            runs.append([h, h])
    return ", ".join(str(a) if a == b else "%d-%d" % (a, b) for a, b in runs)


def print_judgement(result, prediction, costs_sha, out=print):
    out("redraw-period judgement, frame %s, check every %g s, redraw every %g s"
        % (prediction["frame"], prediction["check_s"], prediction["redraw_s"]))
    out(RELATIVE_LINE)
    out("costs file SHA-256 read: %s (prediction made with %s)"
        % (costs_sha, prediction["costs_sha256"]))
    out("predicted fall: %.3f mV/h (range %.3f to %.3f)" % (
        prediction["predicted"]["point"], prediction["predicted"]["low"],
        prediction["predicted"]["high"]))
    if result["refused"]:
        for reason in result["reasons"]:
            out("refused: %s" % reason)
        return
    w, r = result["windows"]["window"], result["windows"]["reference"]
    out("observed fall (%s): %.3f mV/h (95%% range %.3f to %.3f), %d usable hours"
        % (w["name"], w["fall"], result["observed_range"][0], result["observed_range"][1],
           w["usable_hours"]))
    out("reference fall (%s): %.3f mV/h (95%% half-width %.3f)" % (
        r["name"], r["fall"], r["half_width"]))
    out("observed range overlaps the predicted range: %s" % ("yes" if result["overlaps_prediction"] else "no"))
    out("observed fall below the reference by the half-widths: %s"
        % ("yes" if result["below_reference"] else "no"))
    c, e = result["counts"], result["expected_counts"]
    out("active hours of the day (Europe/Paris), hours with a redraw in the reference: %s; "
        "%.1f active hours in the window" % (_ranges(result["active_hours_of_day"]),
                                             c["active_hours"]))
    out("wakes per daytime hour: %.2f observed, %.2f expected; redraws per active hour: "
        "%.2f observed, %.2f expected (within %d percent: %s)"
        % (c["wakes_per_hour"], e["wakes_per_hour"], c["redraws_per_active_hour"],
           e["redraws_per_active_hour"], COUNT_TOLERANCE * 100,
           "yes" if result["functional_proof"] else "no"))
    out("verdict: %s" % result["verdict"])


# --- CLI ---------------------------------------------------------------------------


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print("%s: error: %s" % (self.prog, message), file=sys.stderr)
        raise SystemExit(1)


def _write(path, report):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(wm.report_json(report))


def cmd_predict(args):
    if args.check_s <= 0 or args.redraw_s <= 0:
        print("--check-s and --redraw-s must be positive", file=sys.stderr)
        return 1
    try:
        costs, sha = load_costs(args.costs)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    pred = build_prediction(costs, sha, args.frame, args.check_s, args.redraw_s)
    print_prediction(pred)
    if args.out:
        _write(args.out, pred)
    return 0


def _read_inputs(args):
    """(raw export, prediction, costs, costs sha) or an error text."""
    try:
        with open(args.export, "rb") as fh:
            raw = fh.read()
        with open(args.prediction, "r", encoding="utf-8") as fh:
            prediction = json.load(fh)
        costs, sha = load_costs(args.costs)
        window = wm.parse_window(args.window)
        reference = wm.parse_window(args.reference)
    except (OSError, ValueError) as exc:
        return str(exc)
    return raw, prediction, costs, sha, window, reference


def cmd_judge(args):
    inputs = _read_inputs(args)
    if isinstance(inputs, str):
        print(inputs, file=sys.stderr)
        return 1
    raw, prediction, costs, sha, window, reference = inputs
    if prediction.get("costs_sha256") != sha:
        print("refused: the costs file changed after the prediction was made (read %s, "
              "prediction made with %s)" % (sha, prediction.get("costs_sha256")))
        return 2
    if prediction.get("frame") not in costs["frames"]:
        print("the prediction names no known frame", file=sys.stderr)
        return 1
    try:
        rows, polls, _ = wm._load(raw.decode("utf-8", errors="replace"))
    except wm.Refusal as exc:
        print("refused: %s" % "; ".join(exc.reasons))
        return 2
    result = judge(rows, polls, prediction, costs["frames"][prediction["frame"]],
                   window, reference)
    print_judgement(result, prediction, sha)
    if args.out:
        _write(args.out, result)
    return 2 if result["refused"] else 0


def build_parser():
    parser = _Parser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    pr = sub.add_parser("predict", help="write the predicted fall of a regime pair")
    pr.add_argument("--frame", required=True, choices=("a", "b"))
    pr.add_argument("--check-s", type=float, required=True)
    pr.add_argument("--redraw-s", type=float, required=True)
    pr.add_argument("--costs", default=DEFAULT_COSTS)
    pr.add_argument("--out")
    ju = sub.add_parser("judge", help="judge an observed window against a prediction")
    ju.add_argument("export")
    ju.add_argument("--window", required=True, metavar="NAME=START,END")
    ju.add_argument("--reference", required=True, metavar="NAME=START,END")
    ju.add_argument("--prediction", required=True)
    ju.add_argument("--costs", default=DEFAULT_COSTS)
    ju.add_argument("--out")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return cmd_predict(args) if args.command == "predict" else cmd_judge(args)


if __name__ == "__main__":
    sys.exit(main())
