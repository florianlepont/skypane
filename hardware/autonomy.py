#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Relative autonomy of a frame as a function of its wake interval, and the top
part of its battery pack's curve. Standard library only.

    python3 hardware/autonomy.py table --frame {a,b} [--costs FILE] [--params FILE] \\
        [--t-ref-days D [--t-ref-interval S]] [--out FILE]
    python3 hardware/autonomy.py curve EXPORT --frame {a,b} [--since T] [--until T] \\
        [--seq-min N] [--seq-max N] [--costs FILE] [--params FILE] [--out FILE]

`table` compares wake intervals (and pairs of a check interval and a redraw
interval) with one another, relative to the 5 min / 5 min regime that ran on an
instrumented frame. Each row has a factor, "the battery should last this many
times as long as at 300 s", with a range. The drain of a regime is the standing
fall plus the cost of each check wake and of each redraw wake, from
`wake-relative-costs.json`, through the same `relative_rate()` the redraw-period
tool uses; the redraw share of the wakes comes from `autonomy-params.json`.
The range is the smallest and largest factor over the ends of every parameter's
range, widened for intervals never run on an instrumented frame.

Nothing here is a charge or current measurement and nothing reads a rated
discharge curve: the factors are ratios of voltage slopes. Absolute days are
printed only when the time to empty of a full discharge is supplied
(--t-ref-days); until then the days column reads pending.

`curve` accumulates the relative use of the hours of an export (the same
costs, per wake counted by the frame itself) and prints each hour's median
voltage against it. It does not fit or extrapolate the curve.

A parameter without a source (a committed file, a dated owner-reported fact or
a labelled assumption) makes the tool refuse. Exit 0 is a result, 2 a refusal,
1 a usage error.
"""
import argparse
import datetime
import hashlib
import importlib.util
import itertools
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DEFAULT_COSTS = os.path.join(HERE, "wake-relative-costs.json")
DEFAULT_PARAMS = os.path.join(HERE, "autonomy-params.json")
_spec = importlib.util.spec_from_file_location(
    "wakeclaim_regime_for_autonomy", os.path.join(HERE, "wakeclaim_regime.py"))
regime = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = regime
_spec.loader.exec_module(regime)
wm = regime.wm
lt = regime.lt
relative_rate = regime.relative_rate

COST_KEYS = ("standing_mv_per_h", "check_mv_per_wake", "redraw_mv_per_wake")
RANGE_KEYS = ("point", "low", "high")
PENDING_DAYS = "pending (needs the time to empty of a full discharge)"
RELATIVE_LINE = ("Relative estimate from voltage slopes, not a current measurement. "
                 "No figure comes from a rated discharge curve.")
HOUR = datetime.timedelta(hours=1)
RESET_HOURS = 3
CHARGE_HOURS = 24
CHARGE_RISE_MV = 30.0
OWNER_SOURCE = re.compile(r"owner-reported \(\d{4}-\d{2}-\d{2}")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print("%s: error: %s" % (self.prog, message), file=sys.stderr)
        raise SystemExit(1)


# --- Inputs and their checks -------------------------------------------------------


def _read(path):
    """(parsed JSON, SHA-256 of the file). ValueError for an unusable file."""
    return regime.load_costs(path)


def load_context(args):
    """The costs of the frame, the parameters and the hashes of both files."""
    costs, costs_sha = _read(args.costs)
    params, params_sha = _read(args.params)
    try:
        entry = costs["frames"][args.frame]
        params["frames"][args.frame]["pack_label"]
        for key in ("redraw_share", "widening", "reference", "intervals", "pairs"):
            params[key]
    except (KeyError, TypeError) as exc:
        raise ValueError("an input file lacks %s" % exc)
    return {"frame": args.frame, "costs": entry, "params": params, "costs_sha": costs_sha,
            "params_sha": params_sha, "costs_name": os.path.basename(args.costs),
            "params_name": os.path.basename(args.params)}


def source_problem(source):
    """Why a source text is unusable, or None."""
    if not isinstance(source, str) or not source.strip():
        return "has no source"
    if source.startswith("assumption:") or OWNER_SOURCE.match(source):
        return None
    if source.startswith("hardware/"):
        path = source.split()[0].rstrip(",:;")
        if os.path.exists(os.path.join(REPO, path)):
            return None
        return "names %s, which is not a committed file" % path
    return ("has a source that is not a committed file, a dated owner-reported fact "
            "or a labelled assumption")


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _item_problem(item):
    if not isinstance(item, dict):
        return "is not a value with a range"
    if not all(_number(item.get(k)) for k in RANGE_KEYS):
        return "lacks a value or a range"
    if not item["low"] <= item["point"] <= item["high"]:
        return "has a value outside its range"
    return source_problem(item.get("source"))


def _widening_problem(item):
    if not isinstance(item, dict) or not _number(item.get("factor")) or item["factor"] < 1:
        return "lacks a widening factor of at least 1"
    return source_problem(item.get("source"))


def _window_problem(window):
    keys = ("checks_per_h", "redraws_per_h", "fall", "fall_low", "fall_high")
    if not isinstance(window, dict) or not all(_number(window.get(k)) for k in keys):
        return "lacks a wake rate or an observed fall"
    return source_problem(window.get("source"))


def parameter_problems(ctx, with_params=True):
    """['name: why', ...] for every parameter of the frame that cannot be trusted."""
    found = [(key, _item_problem(ctx["costs"].get(key))) for key in COST_KEYS]
    if with_params:
        params = ctx["params"]
        found.append(("reference", source_problem(params["reference"].get("source"))))
        found += [("redraw_share %s" % k, _item_problem(v))
                  for k, v in sorted(params["redraw_share"].items())]
        found += [("widening %s" % k, _widening_problem(v))
                  for k, v in sorted(params["widening"].items())]
        found += [("check_windows %s %s" % (ctx["frame"], w.get("name")), _window_problem(w))
                  for w in params.get("check_windows", {}).get(ctx["frame"], [])]
    return ["%s: %s" % (name, why) for name, why in found if why]


# --- The drain of a regime and the factor between two ----------------------------


def share_key(ctx, seconds):
    """The redraw-share entry that applies to an interval of `seconds`."""
    shares = ctx["params"]["redraw_share"]
    if seconds <= 0:
        raise ValueError("an interval must be positive")
    if str(int(seconds)) in shares and seconds <= 600:
        return str(int(seconds))
    if seconds >= 900 and "900_and_above" in shares:
        return "900_and_above"
    raise ValueError("no redraw share is given for an interval of %g s" % seconds)


def _entry_at(costs, picks):
    """The costs entry with every cost fixed at the `picks` end of its range."""
    out = dict(costs)
    for key in COST_KEYS:
        value = costs[key][picks[key]]
        out[key] = {"point": value, "low": value, "high": value}
    return out


def wake_counts(ctx, pair, share):
    """(checks, redraws) per daytime hour of a (check s, redraw s) regime."""
    check_s, redraw_s = pair
    wakes = 3600.0 / check_s
    redraws = min(share * 3600.0 / redraw_s, wakes)
    return wakes - redraws, redraws


def drain_at(ctx, pair, setting):
    """Drain in mV per wall-clock hour with every parameter at the `setting` end."""
    dim = share_dim(ctx, pair)
    share = ctx["params"]["redraw_share"][dim[6:]][setting.get(dim, "point")]
    checks, redraws = wake_counts(ctx, pair, share)
    wall = ctx["costs"]["daytime_hours_per_day"] / 24.0
    return relative_rate(_entry_at(ctx["costs"], setting), checks * wall,
                         redraws * wall)["point"]


def share_dim(ctx, pair):
    """Name of the share parameter a regime uses; regimes sharing an entry share it."""
    return "share %s" % share_key(ctx, pair[1])


def _extremes(evaluate, dims):
    """Smallest and largest of `evaluate(setting)` over the ends of each dimension."""
    values = []
    for ends in itertools.product(("low", "high"), repeat=len(dims)):
        setting = dict(zip(dims, ends))
        values.append(evaluate(setting))
    return min(values), max(values)


def _all_point(dims):
    return {d: "point" for d in dims}


def drain_range(ctx, pair):
    """{'point', 'low', 'high'} of the drain of a regime, over every parameter's range."""
    dims = list(COST_KEYS) + [share_dim(ctx, pair)]

    def evaluate(setting):
        return drain_at(ctx, pair, setting)
    low, high = _extremes(evaluate, dims)
    return {"point": evaluate(_all_point(dims)), "low": low, "high": high}


def _factor(ctx, row, ref, setting):
    return drain_at(ctx, ref, setting) / drain_at(ctx, row, setting)


def factor_range(ctx, row, ref):
    """{'point', 'low', 'high'} of drain(ref) / drain(row), before any widening.

    The reference and the row share one share parameter when their redraw
    intervals use the same entry, so the pair is not widened by itself.
    """
    if row == ref:
        return {"point": 1.0, "low": 1.0, "high": 1.0}
    dims = list(COST_KEYS) + sorted({share_dim(ctx, row), share_dim(ctx, ref)})

    def evaluate(setting):
        return _factor(ctx, row, ref, setting)
    low, high = _extremes(evaluate, dims)
    return {"point": evaluate(_all_point(dims)), "low": low, "high": high}


# --- Table rows ---------------------------------------------------------------------


def widening_for(ctx, pair, kind, measured, ref):
    """(factor, why) applied to the ends of a row's range."""
    if measured or pair == ref:
        return 1.0, []
    params = ctx["params"]
    if kind == "pair":
        return params["widening"]["unobserved_pair"]["factor"], params.get("pair_reasons", [])
    return (params["widening"][str(int(pair[0]))]["factor"],
            params.get("unmeasured_reasons", []))


def _widened(rng, width):
    return {"point": rng["point"], "low": rng["low"] / width, "high": rng["high"] * width}


def _scaled(rng, scale):
    return {k: rng[k] * scale for k in RANGE_KEYS}


def _day_counts(ctx, pair):
    """Checks per day, redraws per day, and the share used (point, low, high)."""
    share = ctx["params"]["redraw_share"][share_key(ctx, pair[1])]
    hours = ctx["costs"]["daytime_hours_per_day"]
    checks, redraws = wake_counts(ctx, pair, share["point"])
    low_r = wake_counts(ctx, pair, share["low"])[1] * hours
    high_r = wake_counts(ctx, pair, share["high"])[1] * hours
    return checks * hours, redraws * hours, {"point": share["point"], "low": share["low"],
                                              "high": share["high"],
                                              "redraws_low": low_r, "redraws_high": high_r}


def build_row(ctx, spec, kind, ref, t_ref):
    """One table row as a dict. `spec` is a params entry of an interval or a pair."""
    if kind == "interval":
        pair = (float(spec["seconds"]), float(spec["seconds"]))
    else:
        pair = (float(spec["check_s"]), float(spec["redraw_s"]))
    measured = bool(spec["measured"])
    width, why = widening_for(ctx, pair, kind, measured, ref)
    checks, redraws, share = _day_counts(ctx, pair)
    narrow = factor_range(ctx, pair, (300.0, 300.0))
    row = {"kind": kind, "check_s": int(pair[0]), "redraw_s": int(pair[1]), "measured": measured,
           "checks_per_day": checks, "redraws_per_day": redraws, "share": share,
           "drain": drain_range(ctx, pair), "note": spec.get("note"), "reasons": why,
           "factor": dict(_widened(narrow, width), widened_by=width), "days": None}
    if t_ref is not None:
        width_ref = 1.0 if pair == (t_ref["interval"], t_ref["interval"]) else width
        scaled = factor_range(ctx, pair, (t_ref["interval"], t_ref["interval"]))
        row["days"] = _scaled(_widened(scaled, width_ref), t_ref["days"])
    return row


# --- Sensitivity ----------------------------------------------------------------------


def _sensitivity_item(name, low_value, high_value, at_low, at_high):
    return {"parameter": name, "low_value": low_value, "high_value": high_value,
            "factor_at_low": at_low, "factor_at_high": at_high,
            "spread": abs(at_high - at_low)}


def sensitivity(ctx, interval=900.0):
    """How far the factor of `interval` moves between each parameter's low and high
    value with the others at their point value, sorted by the spread. The stated
    widening of an unmeasured row comes last: it is an assumed width, not a parameter
    the data bound, so it never competes for the largest."""
    row, ref = (interval, interval), (300.0, 300.0)
    dims = list(COST_KEYS) + sorted({share_dim(ctx, row), share_dim(ctx, ref)})
    base = _all_point(dims)
    items = []
    for dim in dims:
        at = {end: _factor(ctx, row, ref, dict(base, **{dim: end})) for end in ("low", "high")}
        items.append(_sensitivity_item(*_describe(ctx, dim), at["low"], at["high"]))
    point = _factor(ctx, row, ref, base)
    width = ctx["params"]["widening"][str(int(interval))]["factor"]
    items.sort(key=lambda i: (-i["spread"], i["parameter"]))
    items.append(_sensitivity_item("widening %d" % interval, 1.0 / width, width,
                                   point / width, point * width))
    return items


def _describe(ctx, dim):
    """(display name, low value, high value) of a sensitivity dimension."""
    if dim in COST_KEYS:
        item = ctx["costs"][dim]
        return dim, item["low"], item["high"]
    key = dim[6:]
    item = ctx["params"]["redraw_share"][key]
    return "redraw_share %s" % key, item["low"], item["high"]


# --- Table output -----------------------------------------------------------------------


def _duration(seconds):
    if seconds % 3600 == 0:
        return "%d h" % (seconds // 3600)
    if seconds % 60 == 0 and seconds >= 120:
        return "%d min" % (seconds // 60)
    return "%d s" % seconds


def _trio(rng, digits):
    fmt = "%%.%df (%%.%df to %%.%df)" % (digits, digits, digits)
    return fmt % (rng["point"], rng["low"], rng["high"])


def _header(ctx, args):
    entry, frame = ctx["costs"], ctx["params"]["frames"][ctx["frame"]]
    quiet = ("quiet hours %s to %s Paris" % tuple(entry["quiet_hours"])
             if entry.get("quiet_hours") else "no quiet hours")
    ref = ctx["params"]["reference"]
    return [
        "Relative autonomy table, frame %s (%s inch)" % (ctx["frame"], frame["inches"]),
        "pack: %s" % frame["pack_label"],
        RELATIVE_LINE,
        "A factor above 1 means the battery should last that many times as long as at the "
        "reference; below 1, that fraction of it. Each range carries the ranges of the "
        "fitted costs and of the redraw share.",
        "Reference: check every %d s and redraw every %d s (measured on an instrumented "
        "frame), factor 1.00." % (ref["check_s"], ref["redraw_s"]),
        "Inputs",
        "  costs: %s (SHA-256 %s)" % (ctx["costs_name"], ctx["costs_sha"]),
        "  parameters: %s (SHA-256 %s)" % (ctx["params_name"], ctx["params_sha"]),
        "  wakes: %g h a day, %s" % (entry["daytime_hours_per_day"], quiet),
    ]


def _label(row):
    if row["kind"] == "interval":
        return "%d s" % row["check_s"]
    return "check %s, redraw %s" % (_duration(row["check_s"]), _duration(row["redraw_s"]))


def _row_text(row, label_width, days_text):
    label = _label(row)
    share = row["share"]
    return "%-*s  %-8s  %10.0f  %8.1f (share %.2f to %.2f)  %-28s  %-30s  %6.2f  %s" % (
        label_width, label, "yes" if row["measured"] else "no", row["checks_per_day"],
        row["redraws_per_day"], share["low"], share["high"], _trio(row["drain"], 3),
        _trio(row["factor"], 2), row["factor"]["widened_by"], days_text)


def _days_text(row):
    return PENDING_DAYS if row["days"] is None else _trio(row["days"], 1)


def _table_block(title, rows, label_width, out):
    out("")
    out(title)
    out("%-*s  %-8s  %10s  %-38s  %-28s  %-30s  %6s  %s" % (
        label_width, "regime", "measured", "checks/day", "redraws/day", "drain mV/h",
        "factor vs 300 s", "widened", "days"))
    for row in rows:
        out(_row_text(row, label_width, _days_text(row)))


def _why_lines(report, out):
    rows = [r for r in report["rows"] if not r["measured"]]
    out("")
    out("Why some rows are wider")
    if not rows:
        out("  every row ran on an instrumented frame")
    reasons = sorted({why for r in rows for why in r["reasons"]})
    for why in reasons:
        out("  - %s" % why)
    for r in rows:
        out("  %s: both ends of the range moved by a factor %.2f (a stated width, not derived)"
            % (_label(r), r["factor"]["widened_by"]))
    for r in report["rows"]:
        if r["note"]:
            out("  note on %s: %s" % (_label(r), r["note"]))


def _sensitivity_lines(report, out):
    out("")
    out("Sensitivity of the 900 s factor (point value %.2f): each parameter moved between its "
        "low and high value, the others at their point value" % report["factor_900_point"])
    out("%-30s  %10s  %10s  %14s  %15s  %8s" % ("parameter", "low", "high", "factor at low",
                                                  "factor at high", "spread"))
    for item in report["sensitivity"]:
        out("%-30s  %10.4f  %10.4f  %14.3f  %15.3f  %8.3f" % (
            item["parameter"], item["low_value"], item["high_value"], item["factor_at_low"],
            item["factor_at_high"], item["spread"]))
    out("Parameter that moves it most (widening apart): %s" % report["sensitivity"][0]["parameter"])
    out("The last line is the stated widening of an unmeasured row: an assumed width, not a "
        "measurement, so it is listed apart; its ends are the point value divided and "
        "multiplied by the factor.")


def _window_lines(report, out):
    windows = report["check_windows"]
    if not windows:
        return
    out("")
    out("Check against the windows the costs were fitted on (observed fall with its 95 percent "
        "range, against the drain the costs predict for the same wakes)")
    out("%-32s  %9s  %10s  %-26s  %-26s  %s" % ("window", "checks/h", "redraws/h",
                                                 "observed mV/h", "predicted mV/h",
                                                 "predicted / observed"))
    for w in windows:
        out("%-32s  %9.3f  %10.3f  %-26s  %-26s  %.2f" % (
            w["name"], w["checks_per_h"], w["redraws_per_h"], _trio(w["observed"], 3),
            _trio(w["predicted"], 3), w["ratio"]))
    ratios = [w["ratio"] for w in windows]
    out("Predicted over observed runs from %.2f to %.2f. The ranges above carry the ranges of "
        "the costs only; this model error is on top of them, so a factor is less certain than "
        "its range says. One possible cause, not tested here: the windows lie at different "
        "battery voltages, where a mV of fall is a different amount of charge."
        % (min(ratios), max(ratios)))


def print_table(report, ctx, args, out=print):
    for line in _header(ctx, args):
        out(line)
    t_ref = report["t_ref"]
    if t_ref is None:
        out("Days: %s" % PENDING_DAYS)
    else:
        out("Days: scaled from a time to empty of %g days supplied at check and redraw every "
            "%g s; the range carries the costs only, not the uncertainty of that time."
            % (t_ref["days"], t_ref["interval"]))
    intervals = [r for r in report["rows"] if r["kind"] == "interval"]
    pairs = [r for r in report["rows"] if r["kind"] == "pair"]
    width = max([len("regime")] + [len(_label(r)) for r in report["rows"]])
    _table_block("Wake interval (check and redraw at the same interval)", intervals, width, out)
    _table_block("Check interval with a longer redraw interval", pairs, width, out)
    _why_lines(report, out)
    _sensitivity_lines(report, out)
    _window_lines(report, out)


def _clean(value):
    if isinstance(value, float):
        return round(value, 9)
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def _write_json(path, report):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(_clean(report), indent=2, sort_keys=True) + "\n")


def check_windows(ctx):
    """Each observed window against the drain the costs predict for its wake rates."""
    out = []
    for w in ctx["params"].get("check_windows", {}).get(ctx["frame"], []):
        predicted = relative_rate(ctx["costs"], w["checks_per_h"], w["redraws_per_h"])
        out.append({"name": w["name"], "checks_per_h": w["checks_per_h"],
                    "redraws_per_h": w["redraws_per_h"], "predicted": predicted,
                    "observed": {"point": w["fall"], "low": w["fall_low"],
                                 "high": w["fall_high"]},
                    "ratio": predicted["point"] / w["fall"]})
    return out


def build_table(ctx, t_ref):
    """The whole table as a dict."""
    params = ctx["params"]
    ref = (float(params["reference"]["check_s"]), float(params["reference"]["redraw_s"]))
    rows = [build_row(ctx, s, "interval", ref, t_ref) for s in params["intervals"]]
    rows += [build_row(ctx, s, "pair", ref, t_ref) for s in params["pairs"]]
    items = sensitivity(ctx)
    return {"frame": ctx["frame"], "reference": {"check_s": ref[0], "redraw_s": ref[1]},
            "rows": rows, "sensitivity": items, "t_ref": t_ref,
            "factor_900_point": factor_range(ctx, (900.0, 900.0), ref)["point"],
            "check_windows": check_windows(ctx),
            "costs_sha256": ctx["costs_sha"], "params_sha256": ctx["params_sha"]}


def cmd_table(args):
    if args.t_ref_days is not None and args.t_ref_days <= 0:
        print("--t-ref-days must be positive", file=sys.stderr)
        return 1
    try:
        ctx = load_context(args)
        problems = parameter_problems(ctx)
        if problems:
            return _refuse(ctx, problems)
        t_ref = ({"days": args.t_ref_days, "interval": float(args.t_ref_interval)}
                 if args.t_ref_days is not None else None)
        share_key(ctx, args.t_ref_interval)
        report = build_table(ctx, t_ref)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print_table(report, ctx, args)
    if args.out:
        _write_json(args.out, report)
    return 0


def _refuse(ctx, problems):
    for problem in problems:
        print("refused: parameter %s" % problem)
    try:
        top = sensitivity(ctx)[0]["parameter"]
        print("Parameter that moves it most (the 900 s factor, values only, not trusted until "
              "every source is given): %s" % top)
    except (ValueError, KeyError, TypeError, ZeroDivisionError):
        pass
    return 2


# --- Curve ---------------------------------------------------------------------------------


def _hour_floor(ts):
    return ts.astimezone(datetime.timezone.utc).replace(minute=0, second=0, microsecond=0)


def _no_standing(entry):
    out = dict(entry)
    out["standing_mv_per_h"] = {k: 0.0 for k in RANGE_KEYS}
    return out


def _hour_use(entry, checks, redraws, fraction):
    """Relative use of one hour: wake costs plus the standing fall for the covered part."""
    base = relative_rate(_no_standing(entry), checks, redraws)
    return {k: base[k] + entry["standing_mv_per_h"][k] * fraction for k in RANGE_KEYS}


def _count_wakes(wakes):
    """{hour: [checks, redraws]} and the number of unknown wakes."""
    per_hour, unknown = {}, 0
    for w in wakes:
        if w["cls"] == "unknown":
            unknown += 1
            continue
        slot = per_hour.setdefault(_hour_floor(w["ts"]), [0, 0])
        slot[1 if w["cls"] == "redraw" else 0] += 1
    return per_hour, unknown


def _voltage_hours(polls, quiet):
    """{hour: (median mV, polls)} of hours with enough polls outside quiet hours."""
    bins = {}
    for q in polls:
        if not lt.is_trend_quiet(q.ts, quiet):
            bins.setdefault(_hour_floor(q.ts), []).append(q.mv)
    need = wm.RATES_DEFAULTS["min_hour_polls"]
    return {h: (statistics.median(v), len(v)) for h, v in bins.items() if len(v) >= need}


def _reset_marked(hour, resets):
    span = datetime.timedelta(hours=RESET_HOURS)
    return any(r < hour + HOUR and r + span > hour for r in resets)


def _covered_fraction(hour, first, last):
    start, end = max(hour, first), min(hour + HOUR, last)
    return max((end - start) / HOUR, 0.0)


def _walk_hours(polls, rows, wakes, entry, quiet):
    """Hour by hour: cumulative use, voltage rows and marks."""
    first, last = polls[0].ts, polls[-1].ts
    counts, unknown = _count_wakes(wakes)
    volts = _voltage_hours(polls, quiet)
    resets = wm.reset_times(rows, polls)
    cum = {k: 0.0 for k in RANGE_KEYS}
    state = {"segment": 1, "charge_until": None, "previous_mv": None, "charges": []}
    listed, hour = [], _hour_floor(first)
    while hour <= last:
        if hour in volts and _is_charge(volts[hour][0], state):
            state["segment"] += 1
            state["charge_until"] = hour + datetime.timedelta(hours=CHARGE_HOURS)
            state["charges"].append(hour)
            cum = {k: 0.0 for k in RANGE_KEYS}
        checks, redraws = counts.get(hour, [0, 0])
        use = _hour_use(entry, checks, redraws, _covered_fraction(hour, first, last))
        cum = {k: cum[k] + use[k] for k in RANGE_KEYS}
        if hour in volts:
            listed.append(_hour_row(hour, volts[hour], cum, state, resets))
            state["previous_mv"] = volts[hour][0]
        hour += HOUR
    return listed, cum, state, unknown, counts


def _is_charge(mv, state):
    prev = state["previous_mv"]
    return prev is not None and mv - prev > CHARGE_RISE_MV


def _hour_row(hour, volt, cum, state, resets):
    marks = []
    if _reset_marked(hour, resets):
        marks.append("reset")
    if state["charge_until"] is not None and hour < state["charge_until"]:
        marks.append("charge")
    return {"hour": hour.isoformat(), "median_mv": volt[0], "polls": volt[1],
            "cumulative": dict(cum), "segment": state["segment"], "marks": marks,
            "new_segment": bool(state["charges"]) and state["charges"][-1] == hour}


def build_curve(rows, polls, entry, quiet):
    """The curve as a dict: hours, summary and totals."""
    wakes = wm.join_wakes(rows, polls)
    listed, cum, state, unknown, counts = _walk_hours(polls, rows, wakes, entry, quiet)
    clear = [h for h in listed if not h["marks"]]
    marked = {m: sum(1 for h in listed if m in h["marks"]) for m in ("reset", "charge")}
    summary = {"hours_listed": len(listed), "marked_hours": marked,
               "charges": len(state["charges"]), "segments": state["segment"],
               "start_mv": clear[0]["median_mv"] if clear else None,
               "start_hour": clear[0]["hour"] if clear else None,
               "end_mv": clear[-1]["median_mv"] if clear else None,
               "end_hour": clear[-1]["hour"] if clear else None,
               "lowest_mv": min((h["median_mv"] for h in listed), default=None)}
    totals = {"checks": sum(c[0] for c in counts.values()),
              "redraws": sum(c[1] for c in counts.values()), "unknown_wakes": unknown,
              "cumulative": cum, "first_row": polls[0].ts.isoformat(),
              "last_row": polls[-1].ts.isoformat()}
    return {"hours": listed, "summary": summary, "totals": totals}


def _curve_header(ctx, args, raw, name, info, quiet):
    frame = ctx["params"]["frames"][ctx["frame"]]
    lines = [
        "Top part of the pack's curve, frame %s (%s inch)" % (ctx["frame"], frame["inches"]),
        "pack: %s" % frame["pack_label"],
        RELATIVE_LINE,
        "Use is the cumulative relative use of the hours below, in mV of fall the fitted "
        "costs predict: the standing fall per hour plus the cost of each check wake and "
        "each redraw wake the frame counted, with the range of those costs.",
        "Inputs",
        "  export: %s (SHA-256 %s)" % (name, hashlib.sha256(raw).hexdigest()),
        "  costs: %s (SHA-256 %s)" % (ctx["costs_name"], ctx["costs_sha"]),
        "  voltage hours left out: %s" % ("quiet hours %s to %s Paris" % quiet if quiet
                                          else "none, the frame has no quiet hours")]
    if info is not None:
        limits = ["%s %s" % (k.replace("_", " "), info[k]) for k in
                  ("seq_min", "seq_max", "since", "until") if info[k] is not None]
        lines.append("  device filter: kept %d of %d rows (%s)" % (
            info["rows_kept"], info["rows_before"], ", ".join(limits)))
    return lines


def _curve_summary(curve, out):
    s, t = curve["summary"], curve["totals"]
    out("Summary")
    out("  rows from %s to %s" % (t["first_row"], t["last_row"]))
    out("  hours listed: %d; marked after a restart or firmware change: %d; marked after a "
        "charge: %d; charges seen: %d" % (s["hours_listed"], s["marked_hours"]["reset"],
                                          s["marked_hours"]["charge"], s["charges"]))
    if s["start_mv"] is not None:
        out("  start (first hour not marked): %s, %.0f mV" % (s["start_hour"], s["start_mv"]))
        out("  end (last hour not marked): %s, %.0f mV; lowest hourly median %.0f mV"
            % (s["end_hour"], s["end_mv"], s["lowest_mv"]))
    out("  wakes counted: %d checks, %d redraws; unknown wakes left out: %d"
        % (t["checks"], t["redraws"], t["unknown_wakes"]))
    out("  cumulative relative use at the end of the last segment: %s mV" % _trio(t["cumulative"], 1))
    out("The total is unknown until a full discharge of this pack. The curve is not fitted "
        "below the lowest observed voltage and is not extrapolated.")
    out("Marks: reset = within %d h after a restart or firmware change; charge = within %d h "
        "after a rise above %g mV in one hour. A charge starts a new segment and the "
        "cumulative use restarts from zero." % (RESET_HOURS, CHARGE_HOURS, CHARGE_RISE_MV))


def print_curve(curve, ctx, args, raw, name, info, quiet, out=print):
    for line in _curve_header(ctx, args, raw, name, info, quiet):
        out(line)
    _curve_summary(curve, out)
    out("")
    out("%-25s  %6s  %5s  %7s  %-28s  %s" % ("hour (UTC)", "mV", "polls", "segment",
                                              "cumulative use (mV)", "marks"))
    for h in curve["hours"]:
        if h["new_segment"]:
            out("-- charge seen: a new segment starts here")
        out("%-25s  %6.0f  %5d  %7d  %-28s  %s" % (
            h["hour"], h["median_mv"], h["polls"], h["segment"], _trio(h["cumulative"], 1),
            ", ".join(h["marks"])))


def _filter_from(args):
    flt = {"seq_min": args.seq_min, "seq_max": args.seq_max, "since": None, "until": None}
    try:
        for key, text in (("since", args.since), ("until", args.until)):
            flt[key] = wm._parse_utc(text) if text else None
    except ValueError:
        raise ValueError("--since and --until must be ISO 8601 times")
    return flt


def _load_curve_inputs(args):
    """(ctx, raw bytes, rows, polls, filter info) or raises ValueError / wm.Refusal."""
    ctx = load_context(args)
    flt = _filter_from(args)
    try:
        with open(args.export, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        raise ValueError("cannot read the export %s: %s" % (args.export, exc))
    rows, polls, _ = wm._load(raw.decode("utf-8", errors="replace"))
    info = None
    if any(v is not None for v in flt.values()):
        rows, polls, info = wm.filter_rows(rows, polls, flt)
        if not rows:
            raise wm.Refusal([wm.NO_ROW_AFTER_FILTER])
    return ctx, raw, rows, polls, info


def cmd_curve(args):
    try:
        ctx, raw, rows, polls, info = _load_curve_inputs(args)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    except wm.Refusal as exc:
        print("refused: %s" % "; ".join(exc.reasons))
        return 2
    problems = parameter_problems(ctx, with_params=False)
    if problems:
        for problem in problems:
            print("refused: parameter %s" % problem)
        return 2
    quiet = tuple(ctx["costs"]["quiet_hours"]) if ctx["costs"].get("quiet_hours") else None
    curve = build_curve(rows, polls, ctx["costs"], quiet)
    print_curve(curve, ctx, args, raw, os.path.basename(args.export), info, quiet)
    if args.out:
        _write_json(args.out, curve)
    return 0


# --- CLI -----------------------------------------------------------------------------------


def build_parser():
    parser = _Parser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--frame", required=True, choices=("a", "b"))
    common.add_argument("--costs", default=DEFAULT_COSTS)
    common.add_argument("--params", default=DEFAULT_PARAMS)
    common.add_argument("--out")
    table = sub.add_parser("table", parents=[common], help="relative autonomy per wake interval")
    table.add_argument("--t-ref-days", type=float,
                       help="time to empty of a full discharge, in days, at --t-ref-interval")
    table.add_argument("--t-ref-interval", type=float, default=300.0,
                       help="check and redraw interval of that discharge in seconds (300)")
    curve = sub.add_parser("curve", parents=[common],
                           help="voltage against cumulative relative use")
    curve.add_argument("export")
    curve.add_argument("--since")
    curve.add_argument("--until")
    curve.add_argument("--seq-min", type=int)
    curve.add_argument("--seq-max", type=int)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return cmd_table(args) if args.command == "table" else cmd_curve(args)


if __name__ == "__main__":
    sys.exit(main())
