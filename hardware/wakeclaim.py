#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Duration claim: did a change shorten what a frame reports about its wakes?
Standard library only.

    python3 hardware/wakeclaim.py duration EXPORT --pre START,END --post START,END \\
        --metric {p_aw,wifi_ms} [--d-min-ms N | --frame {13.3,7.3}] [--out FILE]
    python3 hardware/wakeclaim.py bound EXPORT --pre START,END --post START,END \\
        --metric {p_aw,p_aw_check,wifi_ms} [--out FILE]

Two windows of one export are compared on a device-reported duration: the
total awake time of redraw wakes (`p_aw`, the previous-wake record of the next
row) or the Wi-Fi time of every wake (`wifi_ms`). The figures are durations,
never energy and never a current. The medians are compared with a threshold
fixed in advance:

    demonstrated  iff  median(reference) - median(test) >= max(3 x SE, d_min)
    SE = 1.2533 x sigma x sqrt(1/n_reference + 1/n_test)
    sigma = 1.4826 x MAD of the reference sample

Wakes in the hours after a firmware change or a non-timer reset are left out
and counted. Guard rails G1 to G3 (failure share, new failure outcome, Wi-Fi
retry share) turn any verdict into "rejected". The tool refuses (exit 2)
instead of giving a verdict when a window is too short, holds too few wakes,
or runs a different regime from the other window. Exit 0 is any verdict, 1 a
usage error.

The bound check is the other direction: did a change make a duration longer
than the owner accepted? It compares the median and the 95th percentile
(nearest rank) of the two windows and says "within" only when the median
rose by at most BOUND_MEDIAN and the 95th percentile by at most BOUND_P95
(the owner's accepted cost of the X-Diag telemetry, hardware/WAKE-ENERGY.md), "exceeded"
otherwise; the same refusals and guard rails apply, a guard-rail breach
giving "rejected". `p_aw_check` is the awake time of no-change wakes.

The statistics, exclusions, regime check and guard rails are plain functions
over two lists of joined wakes (`load_wakes`), so a caller can feed them the
two arms of one interleaved window instead of a pre and a post window.
"""
import argparse
import bisect
import datetime
import hashlib
import importlib.util
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

_spec = importlib.util.spec_from_file_location(
    "wakemodel_for_wakeclaim", os.path.join(HERE, "wakemodel.py"))
wm = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = wm
_spec.loader.exec_module(wm)
lt = wm.lt

METRICS = ("p_aw", "wifi_ms")
BOUND_METRICS = ("p_aw", "p_aw_check", "wifi_ms")
# Minimum wakes per sample: redraw wakes for p_aw, no-change wakes for
# p_aw_check, every wake for wifi_ms.
MIN_WAKES = {"p_aw": 100, "p_aw_check": 200, "wifi_ms": 200}
# Largest accepted relative increase, post against pre: the owner's bound for
# the X-Diag telemetry (hardware/WAKE-ENERGY.md, telemetry cost check).
BOUND_MEDIAN = 0.05
BOUND_P95 = 0.10
# Smallest effect worth claiming, in milliseconds: at least five times the
# day-to-day wander of the daily medians and at least the smallest saving the
# lever could give.
D_MIN_WIFI_MS = 50.0
D_MIN_P_AW_MS = {"13.3": 1000.0, "7.3": 300.0}
SIGMA_PER_MAD = 1.4826  # robust sigma of a normal sample
SE_PER_SIGMA = 1.2533  # standard error of a median against that of a mean
THRESHOLD_SE = 3.0
MIN_HOURS = 48.0
RESET_HOURS = 3.0  # wakes this long after a firmware change or restart are left out
GAP_TOLERANCE = 0.05  # relative difference of the median gap between polls
SHARE_TOLERANCE = 0.10  # difference of the daytime redraw share (fraction of wakes)
FAILURE_FLOOR = 0.01  # one percentage point of extra failures or retries is noise
DAYTIME_QUIET = ("23:30", "06:00")  # Europe/Paris; the rest of the day is daytime
DURATION_SENTENCE = ("These figures are device-reported durations, not energy or "
                     "current measurements.")
COMPONENTS = (("prev_download_ms", "download_ms"), ("prev_draw_ms", "draw_ms"),
              ("prev_spi_ms", "spi_ms"))


# --- Wakes ------------------------------------------------------------------------


def _num(value):
    return value if wm._is_int(value) else None


def _joined(rows, polls):
    """One record per wake that has an export row. Durations and the outcome
    come from the next row's previous-wake block and are None for a wake whose
    class could not be established (the block did not name its sequence number).
    """
    out = []
    for w in wm.join_wakes(rows, polls):
        k = w["row"]
        if k is None:
            continue
        row = rows[k]
        rec = {"ts": w["ts"], "cls": w["cls"], "fw": row.get("fw_version"),
               "wifi_ms": _num(row.get("wifi_ms")),
               "wifi_attempts": _num(row.get("wifi_attempts")), "outcome": None,
               "awake_ms": None, "download_ms": None, "draw_ms": None, "spi_ms": None}
        if w["cls"] != "unknown":
            nxt = rows[k + 1]
            rec["outcome"] = nxt.get("prev_outcome")
            rec["awake_ms"] = _num(nxt.get("prev_awake_ms"))
            rec["download_ms"] = _num(nxt.get("prev_download_ms"))
            rec["draw_ms"] = _num(nxt.get("prev_draw_ms"))
            rec["spi_ms"] = _num(nxt.get("prev_spi_ms"))
        out.append(rec)
    return out


def load_wakes(raw, device_filter):
    """(wakes, resets, filter info) of an export (bytes). `device_filter` is
    the dict wakemodel's filter takes, or None. Raises wm.Refusal when the
    export cannot give wakes.
    """
    rows, polls, _dropped = wm._load(raw.decode("utf-8", errors="replace"))
    info = None
    if device_filter is not None:
        rows, polls, info = wm.filter_rows(rows, polls, device_filter)
        if not rows:
            raise wm.Refusal([wm.NO_ROW_AFTER_FILTER])
    if not any(wm._prev_block(r) is not None for r in rows):
        raise wm.Refusal([wm.NO_TELEMETRY + ": no row carries a previous-wake record; a "
                          "window from a frame that reports wake telemetry is needed"])
    return _joined(rows, polls), wm.reset_times(rows, polls), info


def exclude_after_resets(wakes, resets, hours):
    """(kept wakes, number left out): wakes within `hours` after a reset time."""
    span = datetime.timedelta(hours=hours)
    kept = []
    for w in wakes:
        i = bisect.bisect_right(resets, w["ts"])
        if i and w["ts"] - resets[i - 1] < span:
            continue
        kept.append(w)
    return kept, len(wakes) - len(kept)


def metric_values(wakes, metric):
    """The sample of a metric: p_aw of redraw wakes that ended ok, p_aw_check of
    no-change wakes, or wifi_ms of every wake."""
    if metric in ("p_aw", "p_aw_check"):
        cls = "redraw" if metric == "p_aw" else "nochange"
        return [w["awake_ms"] for w in wakes
                if w["cls"] == cls and w["outcome"] == "ok" and w["awake_ms"] is not None]
    return [w["wifi_ms"] for w in wakes if w["wifi_ms"] is not None]


def _noun(metric):
    return {"p_aw": "redraw wakes", "p_aw_check": "no-change wakes"}.get(metric, "wakes")


# --- Statistics, regime, guard rails ---------------------------------------------


def shift_statistics(ref, test):
    """Medians, shift (reference minus test), robust sigma of the reference and
    the standard error of the shift, in the unit of the samples."""
    median_ref = statistics.median(ref)
    sigma = SIGMA_PER_MAD * statistics.median(abs(x - median_ref) for x in ref)
    se = SE_PER_SIGMA * sigma * math.sqrt(1 / len(ref) + 1 / len(test))
    median_test = statistics.median(test)
    return {"n_ref": len(ref), "n_test": len(test), "median_ref": median_ref,
            "median_test": median_test, "shift": median_ref - median_test,
            "sigma": sigma, "se": se}


def threshold(se, d_min):
    return max(THRESHOLD_SE * se, d_min)


def _median_gap_s(wakes):
    times = sorted({w["ts"] for w in wakes})
    gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:])]
    return statistics.median(gaps) if gaps else None


def _daytime_redraw_share(wakes):
    day = [w for w in wakes
           if w["cls"] != "unknown" and not lt.is_trend_quiet(w["ts"], DAYTIME_QUIET)]
    if not day:
        return None
    return sum(1 for w in day if w["cls"] == "redraw") / len(day)


def regime_reasons(ref, test, labels=("reference", "test")):
    """Reasons to refuse because the two samples ran different regimes: the
    median gap between polls or the daytime share of redraws differs."""
    gaps = (_median_gap_s(ref), _median_gap_s(test))
    shares = (_daytime_redraw_share(ref), _daytime_redraw_share(test))
    reasons = []
    if None in gaps or None in shares:
        return ["regime cannot be compared: %s or %s has too few polls by day" % labels]
    if abs(gaps[1] - gaps[0]) > GAP_TOLERANCE * gaps[0]:
        reasons.append("regime mismatch: median gap between polls %.0f s (%s) against "
                       "%.0f s (%s), more than %d percent apart"
                       % (gaps[0], labels[0], gaps[1], labels[1], GAP_TOLERANCE * 100))
    if abs(shares[1] - shares[0]) > SHARE_TOLERANCE:
        reasons.append("regime mismatch: daytime redraw share %.1f percent (%s) against "
                       "%.1f percent (%s), more than %d points apart"
                       % (shares[0] * 100, labels[0], shares[1] * 100, labels[1],
                          SHARE_TOLERANCE * 100))
    return reasons


def _share(wakes, key, test):
    known = [w for w in wakes if w[key] is not None]
    if not known:
        return 0.0
    return sum(1 for w in known if test(w[key])) / len(known)


def guard_rails(ref, test):
    """G1 to G3 over two lists of wakes. Each entry has `breach` and the figures."""
    fail1 = _share(ref, "outcome", lambda o: o != "ok")
    fail2 = _share(test, "outcome", lambda o: o != "ok")
    bound1 = max(2 * fail1, fail1 + FAILURE_FLOOR)
    tokens_ref = sorted({w["outcome"] for w in ref if w["outcome"] not in (None, "ok")})
    tokens_test = sorted({w["outcome"] for w in test if w["outcome"] not in (None, "ok")})
    new = [t for t in tokens_test if t not in tokens_ref]
    retry1 = _share(ref, "wifi_attempts", lambda n: n > 1)
    retry2 = _share(test, "wifi_attempts", lambda n: n > 1)
    bound3 = retry1 + FAILURE_FLOOR
    return {
        "G1": {"ref": fail1, "test": fail2, "bound": bound1, "breach": fail2 > bound1},
        "G2": {"ref": tokens_ref, "test": tokens_test, "new": new, "breach": bool(new)},
        "G3": {"ref": retry1, "test": retry2, "bound": bound3, "breach": retry2 > bound3},
    }


def component_medians(ref, test):
    """Medians of the download, draw and SPI durations of redraw wakes, reported
    only; they never decide."""
    out = {}
    for name, key in COMPONENTS:
        pair = []
        for wakes in (ref, test):
            values = [w[key] for w in wakes
                      if w["cls"] == "redraw" and w["outcome"] == "ok" and w[key] is not None]
            pair.append(statistics.median(values) if values else None)
        out[name] = {"ref": pair[0], "test": pair[1]}
    return out


def compare_arms(ref, test, metric, d_min_ms, min_wakes=None, check_regime=True,
                 labels=("reference", "test")):
    """The verdict of one comparison of two lists of wakes: refused (with the
    reasons and no verdict), or a verdict of rejected, demonstrated or not
    demonstrated with the statistics, threshold, guard rails and components.
    """
    min_wakes = MIN_WAKES[metric] if min_wakes is None else min_wakes
    noun = _noun(metric)
    ref_v, test_v = metric_values(ref, metric), metric_values(test, metric)
    reasons = ["%s has %d %s, at least %d are needed" % (label, len(v), noun, min_wakes)
               for label, v in zip(labels, (ref_v, test_v)) if len(v) < min_wakes]
    if check_regime:
        reasons += regime_reasons(ref, test, labels)
    result = {"metric": metric, "d_min_ms": d_min_ms, "min_wakes": min_wakes,
              "refused": bool(reasons), "reasons": reasons, "verdict": None}
    if reasons:
        return result
    stats = shift_statistics(ref_v, test_v)
    stats["threshold"] = threshold(stats["se"], d_min_ms)
    rails = guard_rails(ref, test)
    if any(g["breach"] for g in rails.values()):
        verdict = "rejected"
    elif stats["shift"] >= stats["threshold"]:
        verdict = "demonstrated"
    else:
        verdict = "not demonstrated"
    result.update({"verdict": verdict, "stats": stats, "guard_rails": rails})
    if metric == "p_aw":
        result["components"] = component_medians(ref, test)
    return result


# --- Bound check ------------------------------------------------------------------


def percentile(values, q):
    """Nearest-rank percentile (q in 0..100) of a non-empty sample."""
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100.0 * len(ordered)))
    return ordered[rank - 1]


def _rise(pre, post):
    return (post - pre) / pre if pre else (0.0 if post == pre else math.inf)


def bound_statistics(ref, test):
    """Median and 95th percentile of each sample and their relative rises."""
    out = {"n_ref": len(ref), "n_test": len(test),
           "median_ref": statistics.median(ref), "median_test": statistics.median(test),
           "p95_ref": percentile(ref, 95), "p95_test": percentile(test, 95)}
    out["median_rise"] = _rise(out["median_ref"], out["median_test"])
    out["p95_rise"] = _rise(out["p95_ref"], out["p95_test"])
    return out


def compare_bound(ref, test, metric, min_wakes=None, labels=("pre", "post")):
    """Refused (with reasons), or rejected (a guard-rail breach), exceeded or
    within, against BOUND_MEDIAN and BOUND_P95."""
    min_wakes = MIN_WAKES[metric] if min_wakes is None else min_wakes
    ref_v, test_v = metric_values(ref, metric), metric_values(test, metric)
    reasons = ["%s has %d %s, at least %d are needed" % (label, len(v), _noun(metric), min_wakes)
               for label, v in zip(labels, (ref_v, test_v)) if len(v) < min_wakes]
    reasons += regime_reasons(ref, test, labels)
    result = {"metric": metric, "min_wakes": min_wakes, "bound_median": BOUND_MEDIAN,
              "bound_p95": BOUND_P95, "refused": bool(reasons), "reasons": reasons,
              "verdict": None}
    if reasons:
        return result
    stats = bound_statistics(ref_v, test_v)
    rails = guard_rails(ref, test)
    if any(g["breach"] for g in rails.values()):
        verdict = "rejected"
    elif stats["median_rise"] > BOUND_MEDIAN or stats["p95_rise"] > BOUND_P95:
        verdict = "exceeded"
    else:
        verdict = "within"
    result.update({"verdict": verdict, "stats": stats, "guard_rails": rails})
    return result


# --- Windows ----------------------------------------------------------------------


def parse_range(text, flag):
    """(start, end) aware UTC datetimes from START,END; ValueError with a plain message."""
    parts = text.split(",")
    if len(parts) != 2:
        raise ValueError("%s must look like START,END, got %r" % (flag, text))
    try:
        start, end = wm._parse_utc(parts[0]), wm._parse_utc(parts[1])
    except ValueError:
        raise ValueError("%s: START and END must be ISO 8601 times" % flag)
    if end <= start:
        raise ValueError("%s: END must be after START" % flag)
    return start, end


def _select_window(wakes, resets, window, fw, reset_hours):
    start, end = window
    chosen = [w for w in wakes if start <= w["ts"] < end]
    if fw is not None:
        chosen = [w for w in chosen if w["fw"] == fw]
    return exclude_after_resets(chosen, resets, reset_hours)


def _report_inputs(raw, name, pre, post, opts):
    return {"export": name, "export_sha256": hashlib.sha256(raw).hexdigest(),
            "metric": opts["metric"], "min_hours": opts["min_hours"],
            "reset_hours": opts["reset_hours"],
            "pre": [pre[0].isoformat(), pre[1].isoformat()],
            "post": [post[0].isoformat(), post[1].isoformat()],
            "pre_fw": opts["pre_fw"], "post_fw": opts["post_fw"]}


def _windows(raw, pre, post, opts, report):
    """(pre wakes, post wakes), or None after filling the report's refusal."""
    try:
        wakes, resets, info = load_wakes(raw, opts["device_filter"])
    except wm.Refusal as exc:
        report["reasons"] = exc.reasons
        return None
    report["inputs"]["device_filter"] = info
    pre_w, pre_out = _select_window(wakes, resets, pre, opts["pre_fw"], opts["reset_hours"])
    post_w, post_out = _select_window(wakes, resets, post, opts["post_fw"], opts["reset_hours"])
    report["left_out_after_reset"] = {"pre": pre_out, "post": post_out}
    return pre_w, post_w


def _short_windows(pre, post, min_hours):
    return ["%s window is %.1f h, at least %g h are needed" % (label, hours, min_hours)
            for label, hours in (("pre", (pre[1] - pre[0]).total_seconds() / 3600),
                                 ("post", (post[1] - post[0]).total_seconds() / 3600))
            if hours < min_hours]


def build_duration_report(raw, name, pre, post, opts):
    """The report dict for two windows of an export (bytes). Never raises for
    data that cannot be compared: `refused` is true and `reasons` says why.
    `opts`: metric, d_min_ms, min_hours, min_wakes, reset_hours, pre_fw, post_fw,
    device_filter.
    """
    inputs = _report_inputs(raw, name, pre, post, opts)
    inputs["d_min_ms"] = opts["d_min_ms"]
    report = {"inputs": inputs, "energy_or_current": False, "refused": True,
              "reasons": [], "verdict": None}
    arms = _windows(raw, pre, post, opts, report)
    if arms is None:
        return report
    result = compare_arms(arms[0], arms[1], opts["metric"], opts["d_min_ms"],
                          opts["min_wakes"], labels=("pre", "post"))
    short = _short_windows(pre, post, opts["min_hours"])
    if short:
        result = {"refused": True, "verdict": None, "reasons": short + result["reasons"]}
    report.update(result)
    return report


def build_bound_report(raw, name, pre, post, opts):
    """The bound-check report for two windows of an export (bytes); refusals
    as in build_duration_report. `opts` as there, without d_min_ms."""
    report = {"inputs": _report_inputs(raw, name, pre, post, opts),
              "energy_or_current": False, "refused": True, "reasons": [], "verdict": None}
    arms = _windows(raw, pre, post, opts, report)
    if arms is None:
        return report
    result = compare_bound(arms[0], arms[1], opts["metric"], opts["min_wakes"])
    short = _short_windows(pre, post, opts["min_hours"])
    if short:
        result = {"refused": True, "verdict": None, "reasons": short + result["reasons"]}
    report.update(result)
    return report


# --- Output -----------------------------------------------------------------------


def _ms(value):
    return "n/a" if value is None else "%.0f ms" % value


def _print_rails(rails, out):
    g1, g2, g3 = rails["G1"], rails["G2"], rails["G3"]
    flag = lambda g: "BREACH" if g["breach"] else "ok"  # noqa: E731
    out("G1 failure share: %s (pre %.2f percent, post %.2f percent, bound %.2f percent)"
        % (flag(g1), g1["ref"] * 100, g1["test"] * 100, g1["bound"] * 100))
    out("G2 new failure outcome: %s (pre %s, post %s, new %s)"
        % (flag(g2), ",".join(g2["ref"]) or "none", ",".join(g2["test"]) or "none",
           ",".join(g2["new"]) or "none"))
    out("G3 retry share: %s (pre %.2f percent, post %.2f percent, bound %.2f percent)"
        % (flag(g3), g3["ref"] * 100, g3["test"] * 100, g3["bound"] * 100))
    out("G4 owner on-glass check of the first refreshes: recorded outside the tool")
    out("G5 behaviour suites green on the release commit: recorded outside the tool")


def print_duration_report(report, out=print):
    inp = report["inputs"]
    out("duration claim, metric %s, d_min %g ms" % (inp["metric"], inp["d_min_ms"]))
    out(DURATION_SENTENCE)
    out("export: %s" % inp["export"])
    if "left_out_after_reset" in report:
        gone = report["left_out_after_reset"]
        out("left out after a firmware change or reset: %d pre, %d post"
            % (gone["pre"], gone["post"]))
    if report["refused"]:
        for reason in report["reasons"]:
            out("refused: %s" % reason)
        return
    stats = report["stats"]
    noun = _noun(inp["metric"])
    out("pre: %d %s, post: %d %s" % (stats["n_ref"], noun, stats["n_test"], noun))
    out("median pre: %s" % _ms(stats["median_ref"]))
    out("median post: %s" % _ms(stats["median_test"]))
    out("median shift (pre - post): %s" % _ms(stats["shift"]))
    out("robust sigma (pre): %s" % _ms(stats["sigma"]))
    out("standard error of the shift: %s" % _ms(stats["se"]))
    out("threshold max(3 x SE, d_min): %s" % _ms(stats["threshold"]))
    for name, pair in report.get("components", {}).items():
        out("%s median: pre %s, post %s (reported, never decides)"
            % (name, _ms(pair["ref"]), _ms(pair["test"])))
    _print_rails(report["guard_rails"], out)
    out("verdict: %s" % report["verdict"])


def _pct(value):
    return "n/a" if value is None else "%+.1f percent" % (value * 100)


def print_bound_report(report, out=print):
    inp = report["inputs"]
    out("bound check, metric %s, accepted rise: median %.0f percent, p95 %.0f percent"
        % (inp["metric"], BOUND_MEDIAN * 100, BOUND_P95 * 100))
    out(DURATION_SENTENCE)
    out("export: %s" % inp["export"])
    if "left_out_after_reset" in report:
        gone = report["left_out_after_reset"]
        out("left out after a firmware change or reset: %d pre, %d post"
            % (gone["pre"], gone["post"]))
    if report["refused"]:
        for reason in report["reasons"]:
            out("refused: %s" % reason)
        return
    stats = report["stats"]
    noun = _noun(inp["metric"])
    out("pre: %d %s, post: %d %s" % (stats["n_ref"], noun, stats["n_test"], noun))
    out("median: pre %s, post %s, rise %s" % (_ms(stats["median_ref"]),
                                              _ms(stats["median_test"]), _pct(stats["median_rise"])))
    out("p95: pre %s, post %s, rise %s" % (_ms(stats["p95_ref"]), _ms(stats["p95_test"]),
                                           _pct(stats["p95_rise"])))
    _print_rails(report["guard_rails"], out)
    out("verdict: %s" % report["verdict"])


# --- CLI --------------------------------------------------------------------------


class _Parser(argparse.ArgumentParser):
    """Usage errors exit 1; exit 2 is reserved for a refusal."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print("%s: error: %s" % (self.prog, message), file=sys.stderr)
        raise SystemExit(1)


def _resolve_d_min(args):
    """(d_min in ms, error text or None)."""
    if args.d_min_ms is not None:
        if args.d_min_ms <= 0:
            return None, "--d-min-ms must be positive"
        return args.d_min_ms, None
    if args.metric == "wifi_ms":
        return D_MIN_WIFI_MS, None
    if args.frame is None:
        return None, "metric p_aw needs --d-min-ms or --frame {13.3,7.3}"
    return D_MIN_P_AW_MS[args.frame], None


def _options(args):
    """(opts dict, error text or None) from the parsed command line."""
    d_min = None
    if args.command == "duration":
        d_min, error = _resolve_d_min(args)
        if error:
            return None, error
    try:
        pre = parse_range(args.pre, "--pre")
        post = parse_range(args.post, "--post")
    except ValueError as exc:
        return None, str(exc)
    flt, error = wm._filter_from_args(args)
    if error:
        return None, error
    min_wakes = args.min_wakes if args.min_wakes is not None else MIN_WAKES[args.metric]
    return {"metric": args.metric, "d_min_ms": d_min, "min_hours": args.min_hours,
            "min_wakes": min_wakes, "reset_hours": args.reset_hours,
            "pre_fw": args.pre_fw, "post_fw": args.post_fw, "device_filter": flt,
            "pre": pre, "post": post}, None


def _run(args, build, show):
    opts, error = _options(args)
    if error:
        print(error, file=sys.stderr)
        return 1
    try:
        with open(args.export, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        print("cannot read %s: %s" % (args.export, exc), file=sys.stderr)
        return 1
    report = build(raw, os.path.basename(args.export), opts["pre"], opts["post"], opts)
    show(report)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(wm.report_json(report))
    return 2 if report["refused"] else 0


def cmd_duration(args):
    return _run(args, build_duration_report, print_duration_report)


def cmd_bound(args):
    return _run(args, build_bound_report, print_bound_report)


def _add_window_args(cmd):
    cmd.add_argument("export")
    cmd.add_argument("--pre", required=True, metavar="START,END",
                     help="reference window, ISO 8601 times (naive means UTC)")
    cmd.add_argument("--post", required=True, metavar="START,END",
                     help="test window, ISO 8601 times (naive means UTC)")
    cmd.add_argument("--min-hours", type=float, default=MIN_HOURS)
    cmd.add_argument("--reset-hours", type=float, default=RESET_HOURS)
    cmd.add_argument("--pre-fw", default=None, help="keep only wakes reported under this fw_version")
    cmd.add_argument("--post-fw", default=None, help="keep only wakes reported under this fw_version")
    cmd.add_argument("--out", help="write the deterministic report JSON here")
    wm._add_filter_args(cmd)


def build_parser():
    parser = _Parser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    dur = sub.add_parser("duration", help="compare a device-reported duration of two windows")
    _add_window_args(dur)
    dur.add_argument("--metric", required=True, choices=METRICS)
    dur.add_argument("--d-min-ms", type=float, default=None,
                     help="smallest shift worth claiming, in ms (default for wifi_ms: 50)")
    dur.add_argument("--frame", choices=sorted(D_MIN_P_AW_MS), default=None,
                     help="panel size in inches; picks the p_aw d_min (13.3: 1000 ms, 7.3: 300 ms)")
    dur.add_argument("--min-wakes", type=int, default=None,
                     help="per window (default: 100 redraw wakes for p_aw, 200 wakes for wifi_ms)")
    bnd = sub.add_parser("bound", help="check that a duration did not rise past the accepted bound")
    _add_window_args(bnd)
    bnd.add_argument("--metric", required=True, choices=BOUND_METRICS)
    bnd.add_argument("--min-wakes", type=int, default=None,
                     help="per window (default: 100 redraw wakes for p_aw, 200 otherwise)")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return cmd_bound(args) if args.command == "bound" else cmd_duration(args)


if __name__ == "__main__":
    sys.exit(main())
