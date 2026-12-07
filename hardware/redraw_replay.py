#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Replay a redraw period over a recorded window. Standard library only.

    python3 hardware/redraw_replay.py EXPORT --window START,END \\
        [--periods 15,30,60,120,180,360,720] [--seq-min N] [--seq-max N] \\
        [--day-start HH:MM --day-end HH:MM --tz ZONE] [--out FILE]

The frame keeps checking at its wake interval. A redraw period would keep the
served picture unchanged until the period has passed, so the frame leaves the
panel alone. This tool takes the wakes of an export, finds the image changes
from the device-reported redraw flag (never from the time between rows), and
for each period replays one rule: the first image change at least one period
after the last redraw is drawn, every other image change is not.

Only daytime wakes count (quiet hours hold the panel anyway). Per period it
prints the redraws kept against the redraws done, the share removed, the share
of image changes never shown, the maximum and mean age of the picture on the
glass, the maximum lag behind the newest picture and the checks per hour.

The figures are an upper bound of savings and staleness, replayed on a
recorded window. They are counts and durations, never energy and never a
current. A window of quieter traffic would remove fewer redraws.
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

_spec = importlib.util.spec_from_file_location(
    "wakemodel_for_redraw_replay", os.path.join(HERE, "wakemodel.py"))
wm = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = wm
_spec.loader.exec_module(wm)

DEFAULT_PERIODS = (15, 30, 60, 120, 180, 360, 720)
DEFAULT_DAY = ("06:00", "23:30")
DEFAULT_TZ = "Europe/Paris"
HEADING = "Redraw period replay: upper bound of savings and staleness, replay of a recorded window"
LABEL_SENTENCE = ("These figures are counts and durations replayed on a recorded window, "
                  "not energy and not a current measurement.")


# --- Day windows ----------------------------------------------------------------


def parse_clock(text):
    """(hour, minute) from HH:MM; ValueError with a plain message."""
    try:
        hour, minute = (int(part) for part in text.split(":"))
    except ValueError:
        raise ValueError("a time of day must look like HH:MM, got %r" % text)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("a time of day must look like HH:MM, got %r" % text)
    return hour, minute


def day_intervals(start, end, tz, day_start, day_end):
    """UTC (begin, end) intervals of the daytime that fall inside [start, end)."""
    out = []
    first = start.astimezone(tz).date() - datetime.timedelta(days=1)
    last = end.astimezone(tz).date() + datetime.timedelta(days=1)
    day = first
    while day <= last:
        lo = datetime.datetime(day.year, day.month, day.day, *day_start, tzinfo=tz)
        hi = datetime.datetime(day.year, day.month, day.day, *day_end, tzinfo=tz)
        lo, hi = max(lo.astimezone(datetime.timezone.utc), start), min(
            hi.astimezone(datetime.timezone.utc), end)
        if hi > lo:
            out.append((lo, hi))
        day += datetime.timedelta(days=1)
    return out


def in_day(ts, intervals):
    return any(lo <= ts < hi for lo, hi in intervals)


# --- Replay ---------------------------------------------------------------------


def daytime_wakes(wakes, intervals):
    """Wakes inside the daytime intervals, in time order."""
    kept = [w for w in wakes if in_day(w["ts"], intervals)]
    kept.sort(key=lambda w: w["ts"])
    return kept


def replay_period(wakes, period_s):
    """Replay one period (seconds; 0 draws every image change, as recorded)
    over daytime wakes. Returns the raw counts and the age samples."""
    last_draw = newest = None
    done = kept = 0
    last_drawn = False
    ages, lags = [], []
    for w in wakes:
        if w["cls"] == "redraw":
            done += 1
            newest = w["ts"]
            last_drawn = False
            if last_draw is None or (w["ts"] - last_draw).total_seconds() >= period_s:
                last_draw = w["ts"]
                kept += 1
                last_drawn = True
        if last_draw is not None:
            ages.append((w["ts"] - last_draw).total_seconds())
            lags.append((newest - last_draw).total_seconds())
    return {"done": done, "kept": kept, "last_change_pending": bool(done) and not last_drawn,
            "ages": ages, "lags": lags}


def summarise(raw, hours, wake_count):
    done, kept = raw["done"], raw["kept"]
    removed = done - kept
    never_shown = removed - (1 if raw["last_change_pending"] else 0)
    ages, lags = raw["ages"], raw["lags"]
    return {
        "redraws_done": done,
        "redraws_kept": kept,
        "share_removed_pct": 100.0 * removed / done if done else 0.0,
        "share_never_shown_pct": 100.0 * never_shown / done if done else 0.0,
        "max_age_min": max(ages) / 60.0 if ages else 0.0,
        "mean_age_min": sum(ages) / len(ages) / 60.0 if ages else 0.0,
        "max_lag_min": max(lags) / 60.0 if lags else 0.0,
        "redraws_per_hour": kept / hours if hours else 0.0,
        "checks_per_hour": wake_count / hours if hours else 0.0,
    }


def build_report(raw_bytes, name, window, periods, flt, day, tz_name):
    """Dict report of one export window. Raises wm.Refusal when the export
    cannot give a replay."""
    rows, polls, _dropped = wm._load(raw_bytes.decode("utf-8", errors="replace"))
    if flt is not None:
        rows, polls, _info = wm.filter_rows(rows, polls, flt)
        if not rows:
            raise wm.Refusal([wm.NO_ROW_AFTER_FILTER])
    if not any(wm._prev_block(r) is not None for r in rows):
        raise wm.Refusal([wm.NO_TELEMETRY])
    tz = zoneinfo.ZoneInfo(tz_name)
    start, end = window
    intervals = day_intervals(start, end, tz, *day)
    wakes = daytime_wakes(wm.join_wakes(rows, polls), intervals)
    hours = sum((hi - lo).total_seconds() for lo, hi in intervals) / 3600.0
    unknown = sum(1 for w in wakes if w["cls"] == "unknown")
    if not wakes or hours <= 0:
        raise wm.Refusal(["no daytime wake inside the window"])
    results = []
    for minutes in (0,) + tuple(periods):
        entry = summarise(replay_period(wakes, minutes * 60), hours, len(wakes))
        entry["period_min"] = minutes
        results.append(entry)
    return {
        "export": name, "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "window": [start.isoformat(), end.isoformat()],
        "day": ["%02d:%02d" % day[0], "%02d:%02d" % day[1]], "tz": tz_name,
        "daytime_hours": hours, "daytime_wakes": len(wakes), "unknown_wakes": unknown,
        "periods": results,
    }


# --- Output ---------------------------------------------------------------------


def format_report(report, command):
    lines = [HEADING, "command: " + command, "Inputs",
             "  export: %s (sha256 %s)" % (report["export"], report["sha256"]),
             "  window: %s to %s" % tuple(report["window"]),
             "  daytime: %s to %s (%s), %.1f h in the window" % (
                 report["day"][0], report["day"][1], report["tz"], report["daytime_hours"]),
             "  daytime wakes: %d, of which %d with no previous-wake record (not counted "
             "as image changes)" % (report["daytime_wakes"], report["unknown_wakes"]),
             "Rule",
             "  an image change is a wake whose record reports a redraw",
             "  period 0 is the recording itself: every image change drawn",
             "  for a period P, the first image change at least P after the last redraw "
             "is drawn, every other is not",
             "  age of the picture: time since the redraw that put it on the glass, "
             "taken at every daytime wake once a redraw has happened",
             "  lag: how much older the picture on the glass is than the newest image "
             "change at that wake",
             "  never shown: image changes not drawn, except a last one still waiting at "
             "the end of the window",
             "Periods"]
    for p in report["periods"]:
        lines.append(
            "  period %d min: redraws %d of %d (%.2f per hour); removed %.1f%%; never "
            "shown %.1f%%; age max %.1f min, mean %.1f min; lag max %.1f min; checks "
            "%.2f per hour" % (
                p["period_min"], p["redraws_kept"], p["redraws_done"], p["redraws_per_hour"],
                p["share_removed_pct"], p["share_never_shown_pct"], p["max_age_min"],
                p["mean_age_min"], p["max_lag_min"], p["checks_per_hour"]))
    lines.append(LABEL_SENTENCE)
    return "\n".join(lines) + "\n"


def report_json(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def command_line(args):
    parts = ["python3 hardware/redraw_replay.py", args.export, "--window", args.window,
             "--periods", args.periods]
    for flag, value in (("--seq-min", args.seq_min), ("--seq-max", args.seq_max)):
        if value is not None:
            parts += [flag, str(value)]
    parts += ["--day-start", args.day_start, "--day-end", args.day_end, "--tz", args.tz]
    return " ".join(parts)


# --- Command line -----------------------------------------------------------------


def build_parser():
    parser = argparse.ArgumentParser(
        description="Replay a redraw period over a recorded window.")
    parser.add_argument("export")
    parser.add_argument("--window", required=True, help="START,END as ISO 8601 times (naive is UTC)")
    parser.add_argument("--periods", default=",".join(str(p) for p in DEFAULT_PERIODS),
                        help="redraw periods in minutes, comma separated")
    parser.add_argument("--seq-min", type=int, default=None)
    parser.add_argument("--seq-max", type=int, default=None)
    parser.add_argument("--day-start", default=DEFAULT_DAY[0])
    parser.add_argument("--day-end", default=DEFAULT_DAY[1])
    parser.add_argument("--tz", default=DEFAULT_TZ)
    parser.add_argument("--out", default=None, help="write the report as JSON")
    return parser


def parse_inputs(args):
    """(window, periods, day) from the arguments; ValueError with a plain message."""
    parts = args.window.split(",")
    if len(parts) != 2:
        raise ValueError("--window must look like START,END, got %r" % args.window)
    try:
        window = (wm._parse_utc(parts[0]), wm._parse_utc(parts[1]))
        periods = tuple(int(p) for p in args.periods.split(","))
    except ValueError:
        raise ValueError("--window needs ISO 8601 times and --periods whole minutes")
    if window[1] <= window[0]:
        raise ValueError("--window END must be after START")
    if not periods or any(p < 1 for p in periods):
        raise ValueError("--periods must be whole minutes of at least 1")
    day = (parse_clock(args.day_start), parse_clock(args.day_end))
    if day[1] <= day[0]:
        raise ValueError("--day-end must be after --day-start")
    return window, periods, day


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        window, periods, day = parse_inputs(args)
        zoneinfo.ZoneInfo(args.tz)
    except (ValueError, zoneinfo.ZoneInfoNotFoundError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    try:
        with open(args.export, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        print("cannot read %s: %s" % (args.export, exc), file=sys.stderr)
        return 1
    flt = None
    if args.seq_min is not None or args.seq_max is not None:
        flt = {"seq_min": args.seq_min, "seq_max": args.seq_max, "since": None, "until": None}
    try:
        report = build_report(raw, os.path.basename(args.export), window, periods, flt, day,
                              args.tz)
    except wm.Refusal as exc:
        print("REFUSED")
        for reason in exc.reasons:
            print("  - " + reason)
        return 2
    sys.stdout.write(format_report(report, command_line(args)))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(report_json(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
