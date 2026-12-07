#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Global bundle verdict for one frame. Standard library only.

    python3 hardware/wakeclaim_bundle.py EXPORT --frame {a,b} --since START \\
        --until END --fw VERSION [--out FILE]
    python3 hardware/wakeclaim_bundle.py EXPORT --frame {a,b} --sequential \\
        --pre START,END --post START,END [--pre-fw V] [--post-fw V] [--out FILE]

The three frame changes ship together and are judged as a whole. Interleaved
form: the arm of every wake is its UTC day parity (ON on odd days, see
wakeclaim_arms.py) and the OFF arm is the reference. Sequential form: the pre
window is the reference and the post window the test.

Components, each with its own threshold fixed in advance:

    D1  device-reported awake time of redraw wakes (p_aw), at least 100 redraw
        wakes per sample; d_min 1000 ms on frame a (13.3 inch), 300 ms on b
    D2  Wi-Fi time of every wake (wifi_ms), at least 200 wakes per sample;
        d_min 50 ms
    E   the voltage fall (wakeclaim_arms.py), interleaved or sequential

Guard rails G1 to G3 (failure share, new failure outcome, Wi-Fi retry share),
G6 (the test sample's median draw time not longer by more than 300 ms) and G7
(no watchdog or panic restart in the window) turn any verdict into rejected, as
does a component that is worse by at least its own threshold. G4 and G5 are
recorded outside the tool. Otherwise the verdict is demonstrated iff at least
one component is demonstrated. A component short of its counts is refused and
the verdict rests on the others; every component refused is a refusal (exit 2).

Component figures are facts of the bundle window. No effect is attributed to
one change. Voltage figures are relative estimates, not current measurements;
durations are device-reported. Exit 0 is a verdict, 2 a refusal, 1 a usage error.
"""
import hashlib
import importlib.util
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "wakeclaim_arms_for_bundle", os.path.join(HERE, "wakeclaim_arms.py"))
arms = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = arms
_spec.loader.exec_module(arms)
wc = arms.wc
wm = arms.wm

FRAMES = {"a": {"inches": "13.3", "d_min_p_aw": wc.D_MIN_P_AW_MS["13.3"]},
          "b": {"inches": "7.3", "d_min_p_aw": wc.D_MIN_P_AW_MS["7.3"]}}
G6_LIMIT_MS = 300.0
RESTART_TOKENS = ("panic", "int_wdt", "task_wdt", "wdt")
FACTS_SENTENCE = ("Component figures are facts of the bundle window; no effect is "
                  "attributed to any single change.")
VOLTAGE_SENTENCE = ("Voltage figures are relative estimates, not current measurements; "
                    "durations are device-reported.")
FALSE_POSITIVE_SENTENCE = (
    "Chance of a wrong demonstrated under this union rule: at most about 3 percent "
    "(about 0.13 percent for each duration component and about 2.5 percent for energy; "
    "arithmetic under normal errors, not a measured rate).")


# --- Components --------------------------------------------------------------------


def duration_component(name, metric, ref, test, d_min, labels, short=()):
    """One duration component: the statistics of the plan-01 comparison, judged
    on the shift alone (the guard rails are applied once, over the whole arms)."""
    res = wc.compare_arms(ref, test, metric, d_min, labels=labels)
    reasons = list(short) + res["reasons"]
    comp = {"name": name, "metric": metric, "d_min_ms": d_min, "refused": bool(reasons),
            "reasons": reasons, "verdict": None, "worse": False}
    if reasons:
        return comp
    stats = res["stats"]
    comp["stats"] = stats
    comp["worse"] = -stats["shift"] >= stats["threshold"]
    comp["verdict"] = "demonstrated" if stats["shift"] >= stats["threshold"] else "not demonstrated"
    return comp


def energy_component(res):
    comp = {"name": "E", "refused": res["refused"], "reasons": res["reasons"],
            "verdict": res["verdict"], "worse": res["worse"], "detail": res}
    return comp


def median_draw(wakes):
    values = [w["draw_ms"] for w in wakes
              if w["cls"] == "redraw" and w["outcome"] == "ok" and w["draw_ms"] is not None]
    return statistics.median(values) if values else None


def draw_rail(ref, test):
    """G6: the test sample's median draw time against the reference's."""
    a, b = median_draw(ref), median_draw(test)
    rail = {"ref": a, "test": b, "bound": G6_LIMIT_MS, "breach": False, "evaluated": False}
    if a is not None and b is not None:
        rail["evaluated"] = True
        rail["breach"] = b - a > G6_LIMIT_MS
    return rail


def restart_rail(rows, windows, fws):
    """G7: any watchdog or panic restart reported inside the windows."""
    hits = []
    for row, poll in zip(rows, windows["polls"]):
        token = row.get("boot_reason")
        if token not in RESTART_TOKENS:
            continue
        if any(lo <= poll.ts < hi and (fw is None or row.get("fw_version") == fw)
               for (lo, hi), fw in zip(windows["ranges"], fws)):
            hits.append(token)
    return {"count": len(hits), "tokens": sorted(set(hits)), "breach": bool(hits)}


def combine(components, rails):
    """The global verdict: refused, rejected, demonstrated or not demonstrated."""
    live = [c for c in components if not c["refused"]]
    if not live:
        return "refused"
    if any(r["breach"] for r in rails.values()) or any(c["worse"] for c in live):
        return "rejected"
    return "demonstrated" if any(c["verdict"] == "demonstrated" for c in live) else "not demonstrated"


# --- Report ------------------------------------------------------------------------


def _samples(series, opts):
    """(reference wakes, test wakes, counts, windows, fws, labels, energy result)."""
    rules = opts["rules"]
    if opts["sequential"]:
        pre, post = opts["pre"], opts["post"]
        ref, c_ref = arms.select_wakes(series, pre, opts["pre_fw"], rules, False)
        test, c_test = arms.select_wakes(series, post, opts["post_fw"], rules, False)
        energy = arms.energy_sequential(series, pre, post, (opts["pre_fw"], opts["post_fw"]), rules)
        return {"ref": ref, "test": test, "counts": {"pre": dict(c_ref), "post": dict(c_test)},
                "ranges": [pre, post], "fws": [opts["pre_fw"], opts["post_fw"]],
                "labels": ("pre", "post"), "energy": energy}
    window = opts["window"]
    kept, counts = arms.select_wakes(series, window, opts["fw"], rules, True)
    energy = arms.energy_interleaved(series, window, opts["fw"], rules)
    return {"ref": [w for w in kept if arms.arm_of_ts(w["ts"]) == "OFF"],
            "test": [w for w in kept if arms.arm_of_ts(w["ts"]) == "ON"],
            "counts": dict(counts), "ranges": [window], "fws": [opts["fw"]],
            "labels": ("OFF", "ON"), "energy": energy}


def _short_windows(s, opts):
    if not opts["sequential"]:
        return []
    return ["%s window is %.1f h, at least %g h are needed" % (label, hours, wc.MIN_HOURS)
            for label, (lo, hi) in zip(s["labels"], s["ranges"])
            for hours in [(hi - lo).total_seconds() / 3600] if hours < wc.MIN_HOURS]


def build_bundle_report(raw, name, opts):
    """The report dict for one frame. Never raises for data that cannot be
    compared: `verdict` is then "refused" and `reasons` says why."""
    report = {"inputs": {"export": name, "export_sha256": hashlib.sha256(raw).hexdigest(),
                         "frame": opts["frame"], "form": "sequential" if opts["sequential"]
                         else "interleaved", "fw": opts.get("fw")},
              "energy_or_current": False, "verdict": "refused", "reasons": [],
              "components": [], "guard_rails": {}}
    try:
        series = arms.load_series(raw, opts["device_filter"], opts["rules"])
    except wm.Refusal as exc:
        report["reasons"] = exc.reasons
        return report
    s = _samples(series, opts)
    d_min = FRAMES[opts["frame"]]["d_min_p_aw"]
    short = _short_windows(s, opts)
    comps = [duration_component("D1", "p_aw", s["ref"], s["test"], d_min, s["labels"], short),
             duration_component("D2", "wifi_ms", s["ref"], s["test"], wc.D_MIN_WIFI_MS,
                                s["labels"], short),
             energy_component(s["energy"])]
    rails = dict(wc.guard_rails(s["ref"], s["test"]))
    rails["G6"] = draw_rail(s["ref"], s["test"])
    rails["G7"] = restart_rail(series["rows"], {"polls": series["polls"], "ranges": s["ranges"]},
                               s["fws"])
    report.update({"components": comps, "guard_rails": rails, "labels": list(s["labels"]),
                   "counts": s["counts"], "verdict": combine(comps, rails),
                   "reasons": [r for c in comps if c["refused"] for r in c["reasons"]]
                   if all(c["refused"] for c in comps) else []})
    return report


# --- Output ------------------------------------------------------------------------


def _ms(value):
    return "n/a" if value is None else "%.0f ms" % value


def _print_component(c, labels, out):
    if c["name"] == "E":
        return _print_energy(c, out)
    out("%s %s, d_min %g ms:" % (c["name"], c["metric"], c["d_min_ms"]))
    if c["refused"]:
        out("  refused: %s" % "; ".join(c["reasons"]))
        return None
    st = c["stats"]
    out("  %s: %d samples, median %s; %s: %d samples, median %s"
        % (labels[0], st["n_ref"], _ms(st["median_ref"]), labels[1], st["n_test"],
           _ms(st["median_test"])))
    out("  shift (%s - %s) %s, threshold %s" % (labels[0], labels[1], _ms(st["shift"]),
                                              _ms(st["threshold"])))
    out("  component verdict: %s%s" % (c["verdict"], " (worse than reference)" if c["worse"] else ""))
    return None


def _print_energy(c, out):
    out("E energy (voltage fall, mV per hour):")
    if c["refused"]:
        out("  refused: %s" % "; ".join(c["reasons"]))
        return
    d = c["detail"]
    if d["form"] == "interleaved":
        out("  OFF fall %.3f, ON fall %.3f, difference OFF - ON %.3f (95%% range %.3f to %.3f)"
            % (d["off"]["fall"], d["on"]["fall"], d["difference"], d["difference_low"],
               d["difference_high"]))
    else:
        r = d["ratio"]
        out("  post over pre ratio of the normalised falls %.2f (95%% range %.2f to %.2f)"
            % (r["value"], r["low"], r["high"]))
        out("  " + arms.BIAS_SENTENCE)
    out("  component verdict: %s%s" % (c["verdict"], " (worse than reference)" if c["worse"] else ""))


def _print_rails(rails, labels, out):
    flag = lambda g: "BREACH" if g["breach"] else "ok"  # noqa: E731
    g1, g2, g3, g6, g7 = (rails[k] for k in ("G1", "G2", "G3", "G6", "G7"))
    out("G1 failure share: %s (%s %.2f percent, %s %.2f percent, bound %.2f percent)"
        % (flag(g1), labels[0], g1["ref"] * 100, labels[1], g1["test"] * 100, g1["bound"] * 100))
    out("G2 new failure outcome: %s (new %s)" % (flag(g2), ",".join(g2["new"]) or "none"))
    out("G3 retry share: %s (%s %.2f percent, %s %.2f percent, bound %.2f percent)"
        % (flag(g3), labels[0], g3["ref"] * 100, labels[1], g3["test"] * 100, g3["bound"] * 100))
    out("G4 owner on-glass check of the first refreshes: recorded outside the tool")
    out("G5 behaviour suites green on the release commit: recorded outside the tool")
    out("G6 draw time: %s (%s median %s, %s median %s, bound +%g ms%s)"
        % (flag(g6), labels[0], _ms(g6["ref"]), labels[1], _ms(g6["test"]), g6["bound"],
           "" if g6["evaluated"] else "; not evaluated, no redraw wakes in a sample"))
    out("G7 watchdog or panic restart: %s (%d in the window)" % (flag(g7), g7["count"]))


def print_bundle_report(report, out=print):
    inp = report["inputs"]
    out("bundle claim, frame %s (%s inch), %s form" % (
        inp["frame"], FRAMES[inp["frame"]]["inches"], inp["form"]))
    out(VOLTAGE_SENTENCE)
    out(FACTS_SENTENCE)
    out("export: %s" % inp["export"])
    if not report["components"]:
        for reason in report["reasons"]:
            out("refused: %s" % reason)
        return
    labels = report["labels"]
    for c in report["components"]:
        _print_component(c, labels, out)
    _print_rails(report["guard_rails"], labels, out)
    for reason in report["reasons"]:
        out("refused: %s" % reason)
    out(FALSE_POSITIVE_SENTENCE)
    out("bundle verdict: %s" % report["verdict"])


# --- CLI ---------------------------------------------------------------------------


def _options(args):
    """(opts, error text or None)."""
    flt, error = arms.device_filter(args)
    if error:
        return None, error
    opts = {"frame": args.frame, "sequential": args.sequential, "device_filter": flt,
            "rules": arms.rule_options(args), "fw": args.fw, "pre_fw": args.pre_fw,
            "post_fw": args.post_fw}
    try:
        if args.sequential:
            if not args.pre or not args.post:
                return None, "--sequential needs --pre START,END and --post START,END"
            opts["pre"] = wc.parse_range(args.pre, "--pre")
            opts["post"] = wc.parse_range(args.post, "--post")
        else:
            if not args.since or not args.until or not args.fw:
                return None, "the interleaved form needs --since, --until and --fw"
            opts["window"] = (wm._parse_utc(args.since), wm._parse_utc(args.until))
            if opts["window"][1] <= opts["window"][0]:
                return None, "--since must be before --until"
    except ValueError as exc:
        return None, str(exc)
    return opts, None


def cmd_bundle(args):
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
    report = build_bundle_report(raw, os.path.basename(args.export), opts)
    print_bundle_report(report)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(wm.report_json(report))
    return 2 if report["verdict"] == "refused" else 0


def build_parser():
    parser = arms.Parser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("export")
    parser.add_argument("--frame", required=True, choices=sorted(FRAMES),
                        help="a: 13.3 inch frame (p_aw d_min 1000 ms), b: 7.3 inch (300 ms)")
    parser.add_argument("--since", default=None)
    parser.add_argument("--until", default=None)
    parser.add_argument("--fw", default=None, help="the bundle's fw_version")
    parser.add_argument("--sequential", action="store_true")
    parser.add_argument("--pre", default=None, metavar="START,END")
    parser.add_argument("--post", default=None, metavar="START,END")
    parser.add_argument("--pre-fw", default=None)
    parser.add_argument("--post-fw", default=None)
    parser.add_argument("--out", help="write the deterministic report JSON here")
    arms.add_device_args(parser)
    arms.add_rule_args(parser)
    return parser


def main(argv=None):
    return cmd_bundle(build_parser().parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
