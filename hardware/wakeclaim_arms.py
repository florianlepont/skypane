#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Energy claim: does the voltage fall less when the change acts? Standard
library only.

    python3 hardware/wakeclaim_arms.py energy EXPORT --since START --until END \\
        [--fw VERSION] [--out FILE]
    python3 hardware/wakeclaim_arms.py energy EXPORT --sequential \\
        --pre START,END --post START,END [--pre-fw V] [--post-fw V] [--out FILE]

Interleaved form (the default). The frame switches the change on by UTC day:
a day is an ON day when floor(unix_time / 86400) is odd and the time is on or
after 2026-01-01T00:00:00Z. The arm is derived from the poll's own server
timestamp, so no telemetry key carries it. Within each 24 h block the hourly
median voltages are fitted by a line; the blocks of one arm are pooled (a
common slope with one level per block, so every block counts by its own
information) and the two arms are compared:

    demonstrated  iff  the 95 percent range of (OFF fall - ON fall) excludes
                       zero and the difference is at least 10 percent of the
                       OFF fall

The usable blocks must have run one regime (median gap and daytime redraw
share within the duration claim's limits), otherwise the comparison is refused.

Polls within 1 h of a block boundary, within 3 h after a restart or firmware
change, within 24 h after a charge (a rise above 30 mV within one hour) and
inside the quiet hours are left out and counted; a block whose hourly medians
span more than 30 mV is left out and reported.

Sequential form. Two windows are compared, each by the fall of the whole window
over the fall of its own check-only hours (the control, fitted inside runs of
consecutive check-only hours). The result is the post over pre ratio of those
normalised falls with its 95 percent range; it is demonstrated iff the range
lies below 1 and the point estimate is at most 0.9. A falling pack gives a
smaller fall lower on the curve for the same current, so a sequential result is
biased towards a saving; the control reduces the bias but does not remove it.

Every fall is a relative voltage-based estimate, not a current measurement.
Exit 0 is a verdict, 2 a refusal, 1 a usage error.
"""
import argparse
import datetime
import hashlib
import importlib.util
import math
import os
import statistics
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))


def _sibling(path, alias):
    spec = importlib.util.spec_from_file_location(alias, os.path.join(HERE, path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[alias] = module
    spec.loader.exec_module(module)
    return module


wc = _sibling("wakeclaim.py", "wakeclaim_for_arms")
wm = wc.wm
lt = wc.lt

UTC = datetime.timezone.utc
DAY_S = 86400
ARM_EPOCH = datetime.datetime(2026, 1, 1, tzinfo=UTC).timestamp()
MIN_SHARE = 0.10  # smallest difference worth claiming, as a share of the OFF fall
SEQ_RATIO_LIMIT = 0.9
RUN_GAP_HOURS = 1.5  # hourly samples further apart than this start a new run
CONTROL_CLASSES = ("nochange", "deferred")
DEFAULTS = {
    "boundary_hours": 1.0, "reset_hours": 3.0, "charge_rise_mv": 30.0,
    "charge_hours": 24.0, "min_blocks": 4, "block_band_mv": 30.0,
    "min_block_hours": 6, "min_hour_polls": 3, "seq_band_mv": 60.0,
    "min_control_hours": 24, "min_window_hours": 24,
    "quiet": (wm.DEFAULTS["quiet_start"], wm.DEFAULTS["quiet_end"]),
}
ENERGY_SENTENCE = ("These falls are relative voltage-based estimates in mV per hour, "
                   "not current measurements; no charge or capacity figure is given.")
BIAS_SENTENCE = ("Sequential windows on a falling pack are biased towards a saving (the "
                 "same current gives a smaller fall lower on the curve); the check-only "
                 "control reduces this bias but does not remove it, so this is weaker "
                 "evidence than the interleaved form.")


# --- Arms --------------------------------------------------------------------------


def arm_of(unix_time):
    """ON on odd UTC days from 2026-01-01, OFF otherwise."""
    if unix_time < ARM_EPOCH:
        return "OFF"
    return "ON" if int(unix_time // DAY_S) % 2 == 1 else "OFF"


def arm_of_ts(ts):
    return arm_of(ts.timestamp())


# --- Series and exclusions ---------------------------------------------------------


def charge_times(polls, rise_mv, within_hours):
    """Times of polls that follow a rise above `rise_mv` within `within_hours`."""
    span = datetime.timedelta(hours=within_hours)
    return [b.ts for a, b in zip(polls, polls[1:])
            if b.mv - a.mv > rise_mv and b.ts - a.ts <= span]


def load_series(raw, device_filter, opts=None):
    """Rows, polls, joined wakes, restart times and charge times of an export
    (bytes). `device_filter` holds seq_min and seq_max or is None. Raises
    wm.Refusal when the export cannot be read.
    """
    opts = opts or DEFAULTS
    rows, polls, _dropped = wm._load(raw.decode("utf-8", errors="replace"))
    info = None
    if device_filter is not None:
        rows, polls, info = wm.filter_rows(rows, polls, device_filter)
        if not rows:
            raise wm.Refusal([wm.NO_ROW_AFTER_FILTER])
    return {"rows": rows, "polls": polls, "wakes": wc._joined(rows, polls), "info": info,
            "resets": wm.reset_times(rows, polls),
            "charges": charge_times(polls, opts["charge_rise_mv"], 1.0),
            "sha256": hashlib.sha256(raw).hexdigest()}


def _near_boundary(ts, hours):
    second = ts.timestamp() % DAY_S
    return second < hours * 3600 or second >= DAY_S - hours * 3600


def _context(series, window, fw, opts, boundary, quiet):
    start, end = window
    return {
        "window": window, "fw": fw, "quiet": opts["quiet"] if quiet else None,
        "boundary_hours": opts["boundary_hours"] if boundary else None,
        "reset": wm._excluded_intervals(start, end, series["resets"], opts["reset_hours"]),
        "charge": wm._excluded_intervals(start, end, series["charges"], opts["charge_hours"]),
    }


def _reason(ts, fw_value, ctx):
    """Why a poll or wake is left out, or None when it is kept."""
    if ctx["fw"] is not None and fw_value != ctx["fw"]:
        return "other_firmware"
    if ctx["boundary_hours"] is not None and _near_boundary(ts, ctx["boundary_hours"]):
        return "boundary"
    if wm._inside(ts, ctx["reset"]):
        return "reset"
    if wm._inside(ts, ctx["charge"]):
        return "charge"
    if ctx["quiet"] is not None and lt.is_trend_quiet(ts, ctx["quiet"]):
        return "quiet"
    return None


def select_polls(series, window, fw, opts, boundary, quiet=True):
    """(kept polls, counts by reason) inside the window."""
    ctx = _context(series, window, fw, opts, boundary, quiet)
    counts, kept = Counter(), []
    for row, poll in zip(series["rows"], series["polls"]):
        if not window[0] <= poll.ts < window[1]:
            continue
        counts["in_window"] += 1
        why = _reason(poll.ts, row.get("fw_version"), ctx)
        if why:
            counts[why] += 1
        else:
            kept.append(poll)
    counts["kept"] = len(kept)
    return kept, counts


def select_wakes(series, window, fw, opts, boundary):
    """(kept wakes, counts by reason) inside the window; quiet hours are not a
    reason here, they only leave voltage samples."""
    ctx = _context(series, window, fw, opts, boundary, False)
    counts, kept = Counter(), []
    for wake in series["wakes"]:
        if not window[0] <= wake["ts"] < window[1]:
            continue
        counts["in_window"] += 1
        why = _reason(wake["ts"], wake["fw"], ctx)
        if why:
            counts[why] += 1
        else:
            kept.append(wake)
    counts["kept"] = len(kept)
    return kept, counts


def default_window(series):
    first, last = series["polls"][0].ts, series["polls"][-1].ts
    return first, last + datetime.timedelta(seconds=1)


# --- Fits --------------------------------------------------------------------------


def pooled_fall(point_sets):
    """Pooled within-set fall in mV per hour of (hour, mV) point sets: one common
    slope, one level per set. None when it is not resolved."""
    sxx = sxy = 0.0
    n = 0
    stats = []
    for points in point_sets:
        mx = sum(x for x, _ in points) / len(points)
        my = sum(y for _, y in points) / len(points)
        sxx += sum((x - mx) ** 2 for x, _ in points)
        sxy += sum((x - mx) * (y - my) for x, y in points)
        stats.append((points, mx, my))
        n += len(points)
    dof = n - len(point_sets) - 1
    if dof < 1 or sxx <= 0:
        return None
    slope = sxy / sxx
    rss = sum((y - my - slope * (x - mx)) ** 2 for pts, mx, my in stats for x, y in pts)
    return {"fall": -slope, "se": math.sqrt(rss / dof / sxx), "dof": dof,
            "blocks": len(point_sets), "hours": n}


def _t(dof):
    return wm.t_quantile(max(1, int(dof)))


def compare_falls(off, on):
    """Difference OFF - ON of two pooled falls with its 95 percent range, the
    ON over OFF ratio with its range, and the two flags the claim rules use."""
    var_off, var_on = off["se"] ** 2, on["se"] ** 2
    se = math.sqrt(var_off + var_on)
    if se > 0:
        dof = (var_off + var_on) ** 2 / (var_off ** 2 / off["dof"] + var_on ** 2 / on["dof"])
    else:
        dof = off["dof"] + on["dof"]
    t = _t(dof)
    diff = off["fall"] - on["fall"]
    base = off["fall"]
    big = base > 0 and abs(diff) >= MIN_SHARE * base
    out = {"difference": diff, "difference_low": diff - t * se,
           "difference_high": diff + t * se, "ratio": None,
           "demonstrated": big and diff > 0 and diff - t * se > 0,
           "worse": big and diff < 0 and diff + t * se < 0}
    if off["fall"] > 0 and on["fall"] > 0:
        ratio = on["fall"] / off["fall"]
        se_r = ratio * math.sqrt(var_on / on["fall"] ** 2 + var_off / off["fall"] ** 2)
        out["ratio"] = {"value": ratio, "low": ratio - t * se_r, "high": ratio + t * se_r}
    return out


# --- Interleaved form --------------------------------------------------------------


def build_blocks(kept, opts):
    """Per UTC day: arm, hourly points, span, and whether it is usable."""
    by_day = {}
    for poll in kept:
        by_day.setdefault(int(poll.ts.timestamp() // DAY_S), []).append(poll)
    blocks = []
    for day in sorted(by_day):
        start = datetime.datetime.fromtimestamp(day * DAY_S, UTC)
        points = wm._hour_bins(by_day[day], start, None, [], opts["min_hour_polls"])
        span = max(y for _, y in points) - min(y for _, y in points) if points else 0.0
        why = None
        if len(points) < opts["min_block_hours"]:
            why = "too few usable hours"
        elif span > opts["block_band_mv"]:
            why = "voltage span above the band"
        blocks.append({"day": start.date().isoformat(), "arm": arm_of(day * DAY_S),
                       "hours": len(points), "span_mv": span, "left_out": why,
                       "points": points})
    return blocks


def _block_reasons(usable, opts):
    reasons = []
    if len(usable) < opts["min_blocks"]:
        reasons.append("only %d usable 24 h blocks, at least %d are needed (%d missing)"
                       % (len(usable), opts["min_blocks"], opts["min_blocks"] - len(usable)))
    each = opts["min_blocks"] // 2
    for arm in ("OFF", "ON"):
        have = sum(1 for b in usable if b["arm"] == arm)
        if have < each:
            reasons.append("only %d usable %s blocks, at least %d are needed" % (have, arm, each))
    return reasons


def _arm_fits(usable):
    return {arm: pooled_fall([b["points"] for b in usable if b["arm"] == arm])
            for arm in ("OFF", "ON")}


def _summaries(blocks):
    return [{k: v for k, v in b.items() if k != "points"} for b in blocks]


def regime_across_blocks(wakes, usable):
    """Reasons to refuse because the usable blocks did not run one regime: the
    median gap between polls or the daytime redraw share differs between them."""
    days = {b["day"] for b in usable}
    by_day = {}
    for w in wakes:
        day = w["ts"].astimezone(UTC).date().isoformat()
        if day in days:
            by_day.setdefault(day, []).append(w)
    gaps = [g for g in (wc._median_gap_s(v) for v in by_day.values()) if g is not None]
    shares = [x for x in (wc._daytime_redraw_share(v) for v in by_day.values()) if x is not None]
    reasons = []
    if gaps and max(gaps) - min(gaps) > wc.GAP_TOLERANCE * statistics.median(gaps):
        reasons.append("regime differs between blocks: median gap between polls from %.0f s "
                       "to %.0f s, more than %d percent apart"
                       % (min(gaps), max(gaps), wc.GAP_TOLERANCE * 100))
    if shares and max(shares) - min(shares) > wc.SHARE_TOLERANCE:
        reasons.append("regime differs between blocks: daytime redraw share from %.1f to %.1f "
                       "percent, more than %d points apart"
                       % (min(shares) * 100, max(shares) * 100, wc.SHARE_TOLERANCE * 100))
    return reasons


def energy_interleaved(series, window, fw, opts):
    """The interleaved energy comparison as a plain dict. `refused` is true with
    `reasons` when it cannot be judged; otherwise `verdict` is demonstrated or
    not demonstrated, with `worse` set when the ON arm falls faster by at least
    the threshold."""
    opts = DEFAULTS if opts is None else opts
    kept, counts = select_polls(series, window, fw, opts, True)
    blocks = build_blocks(kept, opts)
    usable = [b for b in blocks if b["left_out"] is None]
    wakes, _ = select_wakes(series, window, fw, opts, True)
    result = {"form": "interleaved", "refused": True, "verdict": None, "worse": False,
              "reasons": _block_reasons(usable, opts) + regime_across_blocks(wakes, usable), "counts": dict(counts),
              "blocks": _summaries(blocks),
              "usable_blocks": {a: sum(1 for b in usable if b["arm"] == a)
                                for a in ("OFF", "ON")},
              "span_mv": (max(p.mv for p in kept) - min(p.mv for p in kept)) if kept else 0}
    if result["reasons"]:
        return result
    fits = _arm_fits(usable)
    if None in fits.values():
        result["reasons"] = ["a pooled fall is not resolved: too few hourly samples"]
        return result
    result.update(compare_falls(fits["OFF"], fits["ON"]))
    result.update({"off": fits["OFF"], "on": fits["ON"], "refused": False,
                   "verdict": "demonstrated" if result["demonstrated"] else "not demonstrated"})
    return result


# --- Sequential form ---------------------------------------------------------------


def _hour_key(ts):
    return ts.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def _runs(points):
    runs = []
    for point in points:
        if runs and point[0] - runs[-1][-1][0] <= RUN_GAP_HOURS:
            runs[-1].append(point)
        else:
            runs.append([point])
    return [r for r in runs if len(r) >= 3]


def _control_polls(kept, wakes, window):
    classes = {}
    for w in wakes:
        if window[0] <= w["ts"] < window[1]:
            classes.setdefault(_hour_key(w["ts"]), set()).add(w["cls"])
    return [p for p in kept
            if classes.get(_hour_key(p.ts)) and classes[_hour_key(p.ts)] <= set(CONTROL_CLASSES)]


def window_falls(series, window, fw, opts):
    """Whole-window fall and control fall of one window, with the counts and
    the reasons it cannot be used."""
    kept, counts = select_polls(series, window, fw, opts, False)
    start = window[0]
    whole = wm._hour_bins(kept, start, None, [], opts["min_hour_polls"])
    control = _runs(wm._hour_bins(_control_polls(kept, series["wakes"], window), start,
                                  None, [], opts["min_hour_polls"]))
    out = {"counts": dict(counts), "usable_hours": len(whole),
           "control_hours": sum(len(r) for r in control), "reasons": [],
           "span_mv": (max(y for _, y in whole) - min(y for _, y in whole)) if whole else 0,
           "whole": pooled_fall([whole]) if len(whole) >= 3 else None,
           "control": pooled_fall(control) if control else None}
    return out


def _window_problems(label, w, opts):
    reasons = []
    if w["usable_hours"] < opts["min_window_hours"] or w["whole"] is None:
        reasons.append("%s window has %d usable hours, at least %d are needed"
                       % (label, w["usable_hours"], opts["min_window_hours"]))
    if w["control_hours"] < opts["min_control_hours"] or w["control"] is None:
        reasons.append("%s window has %d usable control hours, at least %d are needed"
                       % (label, w["control_hours"], opts["min_control_hours"]))
    if w["span_mv"] > opts["seq_band_mv"]:
        reasons.append("%s window spans %.0f mV, more than the %g mV band"
                       % (label, w["span_mv"], opts["seq_band_mv"]))
    if not reasons and (w["whole"]["fall"] <= 0 or w["control"]["fall"] <= 0):
        reasons.append("%s window or its control does not fall; the ratio is not defined"
                       % label)
    return reasons


def _normalised(w):
    whole, control = w["whole"], w["control"]
    value = whole["fall"] / control["fall"]
    rel = math.sqrt((whole["se"] / whole["fall"]) ** 2 + (control["se"] / control["fall"]) ** 2)
    return {"value": value, "se": value * rel,
            "dof": min(whole["dof"], control["dof"])}


def energy_sequential(series, pre, post, fws, opts):
    """The sequential energy comparison as a plain dict (see the module text)."""
    wins = {"pre": window_falls(series, pre, fws[0], opts),
            "post": window_falls(series, post, fws[1], opts)}
    reasons = _window_problems("pre", wins["pre"], opts) + _window_problems("post", wins["post"], opts)
    result = {"form": "sequential", "refused": bool(reasons), "reasons": reasons,
              "verdict": None, "worse": False, "windows": {
                  k: {"counts": v["counts"], "usable_hours": v["usable_hours"],
                      "control_hours": v["control_hours"], "span_mv": v["span_mv"],
                      "whole": v["whole"], "control": v["control"]} for k, v in wins.items()}}
    if reasons:
        return result
    qa, qb = _normalised(wins["pre"]), _normalised(wins["post"])
    ratio = qb["value"] / qa["value"]
    se = ratio * math.sqrt((qa["se"] / qa["value"]) ** 2 + (qb["se"] / qb["value"]) ** 2)
    t = _t(min(qa["dof"], qb["dof"]))
    low, high = ratio - t * se, ratio + t * se
    demonstrated = high < 1 and ratio <= SEQ_RATIO_LIMIT
    result.update({"pre_normalised": qa["value"], "post_normalised": qb["value"],
                   "ratio": {"value": ratio, "low": low, "high": high},
                   "worse": low > 1 and ratio >= 1 / SEQ_RATIO_LIMIT,
                   "verdict": "demonstrated" if demonstrated else "not demonstrated"})
    return result


# --- Output ------------------------------------------------------------------------


def _fmt(value, digits=3):
    return "n/a" if value is None else "%.*f" % (digits, value)


def _print_counts(counts, out):
    out("polls in window: %d; left out: %d other firmware, %d within 1 h of a block "
        "boundary, %d within 3 h after a restart or firmware change, %d within 24 h after "
        "a charge, %d in quiet hours; kept %d"
        % (counts.get("in_window", 0), counts.get("other_firmware", 0),
           counts.get("boundary", 0), counts.get("reset", 0), counts.get("charge", 0),
           counts.get("quiet", 0), counts.get("kept", 0)))


def _print_blocks(result, out):
    blocks = result["blocks"]
    usable = result["usable_blocks"]
    out("blocks: %d in window, %d OFF and %d ON usable"
        % (len(blocks), usable["OFF"], usable["ON"]))
    for b in blocks:
        if b["left_out"]:
            out("block %s (%s) left out: %s (%d hours, span %.1f mV)"
                % (b["day"], b["arm"], b["left_out"], b["hours"], b["span_mv"]))
    out("voltage span of the window: %.1f mV" % result["span_mv"])


def print_interleaved(result, out=print):
    out("energy comparison, interleaved by UTC day (ON on odd days)")
    out(ENERGY_SENTENCE)
    _print_counts(result["counts"], out)
    if result["blocks"]:
        _print_blocks(result, out)
    if result["refused"]:
        for reason in result["reasons"]:
            out("refused: %s" % reason)
        return
    for arm, key in (("OFF", "off"), ("ON", "on")):
        f = result[key]
        out("%s fall: %s mV/h (95%% range %s to %s) over %d blocks"
            % (arm, _fmt(f["fall"]), _fmt(f["fall"] - _t(f["dof"]) * f["se"]),
               _fmt(f["fall"] + _t(f["dof"]) * f["se"]), f["blocks"]))
    out("difference OFF - ON: %s mV/h (95%% range %s to %s)"
        % (_fmt(result["difference"]), _fmt(result["difference_low"]),
           _fmt(result["difference_high"])))
    ratio = result["ratio"]
    if ratio:
        out("ON over OFF: %s (95%% range %s to %s)"
            % (_fmt(ratio["value"], 2), _fmt(ratio["low"], 2), _fmt(ratio["high"], 2)))
    if result["worse"]:
        out("the ON arm falls faster than the OFF arm by at least the threshold")
    out("energy: %s" % result["verdict"])


def print_sequential(result, out=print):
    out("energy comparison, sequential windows with a check-only control")
    out(ENERGY_SENTENCE)
    out(BIAS_SENTENCE)
    for label in ("pre", "post"):
        w = result["windows"][label]
        out("%s window: %d usable hours, %d control hours, span %.1f mV"
            % (label, w["usable_hours"], w["control_hours"], w["span_mv"]))
        _print_counts(w["counts"], out)
        if w["whole"] and w["control"]:
            out("%s fall %s mV/h, control fall %s mV/h"
                % (label, _fmt(w["whole"]["fall"]), _fmt(w["control"]["fall"])))
    if result["refused"]:
        for reason in result["reasons"]:
            out("refused: %s" % reason)
        return
    ratio = result["ratio"]
    out("post over pre ratio of the normalised falls: %s (95%% range %s to %s)"
        % (_fmt(ratio["value"], 2), _fmt(ratio["low"], 2), _fmt(ratio["high"], 2)))
    out("energy: %s" % result["verdict"])


# --- CLI ---------------------------------------------------------------------------


class Parser(argparse.ArgumentParser):
    """Usage errors exit 1; exit 2 is reserved for a refusal."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print("%s: error: %s" % (self.prog, message), file=sys.stderr)
        raise SystemExit(1)


def add_device_args(parser):
    parser.add_argument("--seq-min", type=int, default=None,
                        help="keep rows with wake_seq at least this (one device)")
    parser.add_argument("--seq-max", type=int, default=None,
                        help="keep rows with wake_seq at most this")


def device_filter(args):
    """(filter dict or None, error text or None) from --seq-min and --seq-max."""
    if args.seq_min is None and args.seq_max is None:
        return None, None
    if args.seq_min is not None and args.seq_max is not None and args.seq_min > args.seq_max:
        return None, "--seq-min must not exceed --seq-max"
    return {"seq_min": args.seq_min, "seq_max": args.seq_max, "since": None,
            "until": None}, None


def add_rule_args(parser):
    d = DEFAULTS
    parser.add_argument("--boundary-hours", type=float, default=d["boundary_hours"])
    parser.add_argument("--reset-hours", type=float, default=d["reset_hours"])
    parser.add_argument("--charge-rise-mv", type=float, default=d["charge_rise_mv"])
    parser.add_argument("--charge-hours", type=float, default=d["charge_hours"])
    parser.add_argument("--min-blocks", type=int, default=d["min_blocks"])
    parser.add_argument("--block-band-mv", type=float, default=d["block_band_mv"])
    parser.add_argument("--seq-band-mv", type=float, default=d["seq_band_mv"])
    parser.add_argument("--min-control-hours", type=int, default=d["min_control_hours"])
    parser.add_argument("--no-quiet-hours", action="store_true",
                        help="keep polls inside the quiet hours (default: leave them out)")


def rule_options(args):
    opts = dict(DEFAULTS)
    opts.update({"boundary_hours": args.boundary_hours, "reset_hours": args.reset_hours,
                 "charge_rise_mv": args.charge_rise_mv, "charge_hours": args.charge_hours,
                 "min_blocks": args.min_blocks, "block_band_mv": args.block_band_mv,
                 "seq_band_mv": args.seq_band_mv, "min_control_hours": args.min_control_hours})
    if args.no_quiet_hours:
        opts["quiet"] = None
    return opts


def _time(text):
    return wm._parse_utc(text) if text is not None else None


def _interleaved_window(args, series):
    first, last = default_window(series)
    try:
        start, end = _time(args.since) or first, _time(args.until) or last
    except ValueError:
        return None, "--since and --until must be ISO 8601 times"
    if end <= start:
        return None, "--since must be before --until"
    return (start, end), None


def cmd_energy(args):
    flt, error = device_filter(args)
    opts = rule_options(args)
    try:
        with open(args.export, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        print("cannot read %s: %s" % (args.export, exc), file=sys.stderr)
        return 1
    if error:
        print(error, file=sys.stderr)
        return 1
    try:
        series = load_series(raw, flt, opts)
    except wm.Refusal as exc:
        print("refused: %s" % exc)
        return 2
    report = run_energy(args, series, opts)
    if isinstance(report, str):
        print(report, file=sys.stderr)
        return 1
    (print_sequential if args.sequential else print_interleaved)(report)
    if args.out:
        report["export_sha256"] = series["sha256"]
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(wm.report_json(report))
    return 2 if report["refused"] else 0


def run_energy(args, series, opts):
    """The report dict, or a usage error text."""
    if args.sequential:
        if not args.pre or not args.post:
            return "--sequential needs --pre START,END and --post START,END"
        try:
            pre, post = wc.parse_range(args.pre, "--pre"), wc.parse_range(args.post, "--post")
        except ValueError as exc:
            return str(exc)
        return energy_sequential(series, pre, post, (args.pre_fw, args.post_fw), opts)
    window, error = _interleaved_window(args, series)
    if error:
        return error
    return energy_interleaved(series, window, args.fw, opts)


def build_parser():
    parser = Parser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    en = sub.add_parser("energy", help="compare the voltage fall of the two arms or two windows")
    en.add_argument("export")
    en.add_argument("--since", default=None, help="window start (ISO 8601, naive means UTC)")
    en.add_argument("--until", default=None, help="window end (ISO 8601, naive means UTC)")
    en.add_argument("--fw", default=None, help="keep only polls reported under this fw_version")
    en.add_argument("--sequential", action="store_true")
    en.add_argument("--pre", default=None, metavar="START,END")
    en.add_argument("--post", default=None, metavar="START,END")
    en.add_argument("--pre-fw", default=None)
    en.add_argument("--post-fw", default=None)
    en.add_argument("--out", help="write the deterministic report JSON here")
    add_device_args(en)
    add_rule_args(en)
    return parser


def main(argv=None):
    return cmd_energy(build_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
