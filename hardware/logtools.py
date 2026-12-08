#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""hardware/logtools.py — stdlib-only log timestamper and backoff-sequence
checker for captured SkyPane serial logs.

Subcommands:
  stamp          Prefix stdin lines with a wall-clock ISO-8601 timestamp,
                 flushing after every line. Sits at the head of a
                 multi-hour capture pipeline (firmware/monitor.sh | stamp
                 > log), so a block-buffered writer would otherwise
                 cluster every timestamp at the moment the pipe closes —
                 destroying the interval evidence this whole plan exists
                 to collect.

  check-backoff  Read one or more captured logs (concatenated in the
                 order given) and decide whether they show a real
                 exponential backoff — as opposed to a fixed-interval
                 retry, or a failure counter that resets whenever the
                 device loses power. Prints one PASS/FAIL/SKIP line per
                 check plus a summary line, and exits 0 only when every
                 check passed.

  from-journal   Convert journalctl -o short-iso output into the
                 bracketed [ISO-8601] shape check-battery already
                 parses, reading from the given file paths (concatenated
                 in order) or from stdin when none are given. Writes
                 converted lines to stdout only; journal markers and
                 lines that fail conversion are dropped, with a single
                 dropped-line count written to stderr. Bridges the
                 production server's journald record onto the exact
                 checker that was written for a locally captured pipe.
                 Retained as the documented fallback for when
                 history.db is unreachable; from-history-db (below) is
                 the primary channel.

  from-history-db
                 Convert JSON-Lines device_health rows (one JSON object
                 per line, as printed by the canonical read-only remote
                 query documented in cmd_from_history_db()'s own comment
                 block) into the same bracketed [ISO-8601] shape
                 check-battery already parses, reading from the given
                 file paths (concatenated in order) or from stdin when
                 none are given. Writes converted lines to stdout only;
                 malformed or reading-less rows are dropped, with a
                 single dropped-line count written to stderr. This is
                 the primary observation channel: history.db's
                 device_health table is filled continuously and durably
                 by production, with no setup step of any kind.

  check-battery  Read one or more captured server stdout logs — stamped
                 locally by `stamp`, converted from journald by
                 `from-journal`, or converted from history.db by
                 `from-history-db` — (concatenated in the order given)
                 and decide whether they show a valid unattended battery
                 discharge run, as opposed to a run interrupted by a
                 sleeping host or a pack that was never actually off USB
                 power. Also computes the mAh-per-cycle figure and
                 a two-ended projection band for candidate wake
                 intervals. In gated mode (the default) prints one
                 PASS/FAIL line per check plus a summary line and exits
                 0 only when every check passed. In --status mode,
                 prints the same derived figures with no gating at all
                 and always exits 0 — the daily check-in command, which
                 must never fail a developer's routine glance just
                 because the run has not finished yet.

  run-report     Turn raw device_health JSON-Lines rows plus an owner-supplied
                 params file (--params) into a JSON report (--out) and a
                 human summary. Three verdicts stay separate - continuity,
                 voltage_validity, baseline - and the cycle count is
                 reconciled three ways (nominal, observed polls, device
                 boot-counter delta). Thresholds are the fixed
                 pre-registered values, with no flags to retune them.
                 Refuses with exit 2, writing no report, when a required
                 param is missing, no usable row exists, rows are out of
                 order, or rows predate the pre-registration time.
                 An optional reference_interval_s param (frozen from the
                 first 48 hours, see reference-interval) replaces the
                 configured interval as the unit of the coverage and gap
                 gates; the figures against the configured interval are
                 always reported alongside, as information.

  reference-interval  Compute the proposed reference interval from a raw
                 export: the mean poll-to-poll gap over the first 48 hours
                 after the first row, excluding gaps above 3 times the
                 configured interval, rounded half-up to whole seconds.
                 Prints the value, the gaps used and excluded and the
                 export's sha256. Refuses (exit 2) when the export covers
                 less than 48 hours or leaves too few gaps. Only the first
                 48 hours are ever read.

  battery-model  Reproduce the two-run battery model from the run-one
                 log, the run-two export and the run-two report. Both
                 runs are counted to the first reading at or below
                 3300 mV; a closed-form solve separates per-wake energy
                 from standing consumption, and a fixed scenario
                 envelope gives autonomy to the BATTERY EMPTY park for
                 each interval. Always prints the assumptions, the
                 rated-capacity label, the continuity carry-over and
                 what the model does not measure; selects no interval
                 and no pack. Refuses (exit 2, nothing written) on
                 unreadable or inconsistent inputs.

  selftest       Run check-backoff against the three fixtures under
                 hardware/fixtures/, and check-battery against five
                 more (including a from-journal-converted one and a
                 from-history-db-converted one) — eight fixtures in
                 total — each with the flags it is meant to be judged
                 under, and assert the good ones are accepted while the
                 bad ones are rejected. A checker that has never been
                 shown a bad log has not been tested.

Only argparse, datetime, hashlib, json, os, re, statistics, subprocess and
sys are imported - no pip install, matching this phase's zero-external-install
property. json parses from-history-db's JSON-Lines input and hashlib
fingerprints the raw export in run-report; sqlite3 is deliberately not
imported here — history.db lives on the VPS and is read over SSH, never
opened directly by this file.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES_DIR = os.path.join(HERE, "fixtures")

# The exponential-backoff curve: min(2^n * 5min, 6h). This table is what
# this script CHECKS a captured device log against — it is not the
# definition of the curve. The curve itself is defined and asserted
# across its whole input domain (including n=255, no overflow) in
# firmware/main/backoff.c, proven by firmware/tests/run_host_tests.sh.
# If this table and backoff.c ever disagree, fix this table to match
# backoff.c, not the other way around.
CURVE_TABLE = {
    0: 300,
    1: 600,
    2: 1200,
    3: 2400,
    4: 4800,
    5: 9600,
    6: 19200,
}
CURVE_CAP_S = 21600  # n >= 7


def curve_seconds(n):
    return CURVE_TABLE.get(n, CURVE_CAP_S)


# --- Log Line Contract parsing (firmware/VENDOR.md "## Log Line Contract") ---
#
# Every line may carry a host-added `[ISO-8601]` prefix from `stamp` and
# an ESP log prefix (e.g. "I (746) skypane: ") before the contract
# text, so every pattern below is applied with .search(), not .match().

TS_RE = re.compile(r"^\[([^\]]+)\]")

# journalctl -o short-iso line shape (see `from-journal` below):
#   2026-08-01T00:00:00+0200 hostname python3[1234]:   telemetry: ...
# Group 1 is the timestamp (offset may be Z, +HHMM or +HH:MM); the
# hostname and syslog identifier (with an optional bracketed pid) are
# matched but not captured, since the identifier is derived from the
# interpreter binary journald ran (e.g. "python3"), not any fixed
# script name, and must not be pinned to a particular value. Group 2 is
# the rest of the line, i.e. whatever the unit actually printed to
# stdout, preserved exactly including its own leading whitespace.
JOURNAL_RE = re.compile(
    r"^([0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:?[0-9]{2})?)"
    r"\s+\S+\s+[^\s:]+(?:\[\d+\])?:\s?(.*)$"
)

WAKE_RE = re.compile(r"wake reason=([\w-]+) boot_count=(\d+)")
POLL_OK_RE = re.compile(r"poll ok sleep_s=(\d+) hash_skip=([01])")
POLL_FAIL_RE = re.compile(r"poll fail step=(\w+) backoff_n=(\d+) sleep_s=(\d+)")
SLEEP_ENTER_RE = re.compile(r"sleep enter sleep_s=(\d+)")

# The stub server (stub-server/byos_server.py, log_telemetry()) prints
# battery telemetry on its own line, e.g.:
#   "  telemetry: X-Fw-Version=0.1.0-p1 X-Boot-Reason=power-on X-Rssi=-52 X-Battery-Mv=4150"
# after `stamp` has prefixed it with "[ISO-8601] ". The token is searched
# for anywhere in the line, tolerating whatever separator/surrounding
# text the upstream server code emits, rather than matched against a
# reformatted expectation.
BATTERY_MV_RE = re.compile(r"X-Battery-Mv\D*(\d+)")


class Event(object):
    __slots__ = ("kind", "ts", "line", "fields")

    def __init__(self, kind, ts, line, **fields):
        self.kind = kind
        self.ts = ts
        self.line = line
        self.fields = fields

    def __repr__(self):
        return "Event(%s, %r)" % (self.kind, self.fields)


def parse_timestamp(line):
    m = TS_RE.match(line)
    if not m:
        return None
    try:
        return datetime.datetime.fromisoformat(m.group(1))
    except ValueError:
        return None


def normalize_journal_timestamp(raw):
    """Normalize a journalctl short-iso timestamp - or a device_health
    `ts` value, read by from-history-db - so it satisfies
    datetime.datetime.fromisoformat() the same way on every Python
    release this project might run under. Two changes only, nothing
    else: a trailing "Z" becomes "+00:00", and a four-digit offset
    written without a colon (e.g. "+0200") gains one ("+02:00").
    fromisoformat() before Python 3.11 rejects both of those raw forms;
    normalizing them here removes the whole question of which minor
    version the developer's machine or the VPS happens to run. No
    timezone conversion and no fractional-second truncation happen
    here - the instant in time is left exactly as journald (or
    device_health) recorded it. Both cmd_from_journal() and
    cmd_from_history_db() call this same function unchanged - no third
    normalization is required.
    """
    if raw.endswith("Z"):
        return raw[:-1] + "+00:00"
    m = re.search(r"[+-][0-9]{2}[0-9]{2}$", raw)
    if m:
        offset = m.group(0)
        return raw[:m.start()] + offset[:3] + ":" + offset[3:]
    return raw


def parse_line(line):
    """Return an Event for the first Log Line Contract shape this line
    matches, or None if it matches none of them.
    """
    ts = parse_timestamp(line)

    m = WAKE_RE.search(line)
    if m:
        return Event("wake", ts, line, reason=m.group(1), boot_count=int(m.group(2)))

    m = POLL_OK_RE.search(line)
    if m:
        return Event("poll_ok", ts, line, sleep_s=int(m.group(1)), hash_skip=int(m.group(2)))

    m = POLL_FAIL_RE.search(line)
    if m:
        return Event("poll_fail", ts, line, step=m.group(1),
                      backoff_n=int(m.group(2)), sleep_s=int(m.group(3)))

    m = SLEEP_ENTER_RE.search(line)
    if m:
        return Event("sleep_enter", ts, line, sleep_s=int(m.group(1)))

    return None


def load_events(paths):
    events = []
    for path in paths:
        with open(path, "r", errors="replace") as fh:
            for line in fh:
                ev = parse_line(line)
                if ev is not None:
                    events.append(ev)
    return events


# --- Checks -----------------------------------------------------------


class CheckResult(object):
    def __init__(self, name, status, reason=""):
        self.name = name
        self.status = status  # "PASS" | "FAIL" | "SKIP"
        self.reason = reason

    def line(self):
        if self.status == "PASS":
            return "PASS %s" % self.name
        if self.status == "SKIP":
            return "SKIP %s - %s" % (self.name, self.reason)
        return "FAIL %s - %s" % (self.name, self.reason)


def check_min_steps(events, min_steps):
    name = "at least %d failed polls are present" % min_steps
    fails = [e for e in events if e.kind == "poll_fail"]
    if len(fails) >= min_steps:
        return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL", "only %d failed poll(s) found" % len(fails))


def check_curve(events):
    name = "every failed poll's interval matches the curve for its own counter"
    for e in events:
        if e.kind != "poll_fail":
            continue
        expected = curve_seconds(e.fields["backoff_n"])
        if e.fields["sleep_s"] != expected:
            return CheckResult(name, "FAIL",
                "backoff_n=%d reported sleep_s=%d, curve requires %d (line: %r)" %
                (e.fields["backoff_n"], e.fields["sleep_s"], expected, e.line.rstrip()))
    return CheckResult(name, "PASS")


def check_sequence(events):
    name = "failed-poll counters form a gapless sequence, reset only by a success"
    expected = 0
    for e in events:
        if e.kind == "poll_ok":
            expected = 0
        elif e.kind == "poll_fail":
            if e.fields["backoff_n"] != expected:
                return CheckResult(name, "FAIL",
                    "expected backoff_n=%d, got %d (line: %r)" %
                    (expected, e.fields["backoff_n"], e.line.rstrip()))
            expected += 1
    return CheckResult(name, "PASS")


def check_distinct_intervals(events):
    name = "at least four distinct sleep intervals across failed polls"
    intervals = sorted(set(e.fields["sleep_s"] for e in events if e.kind == "poll_fail"))
    if len(intervals) >= 4:
        return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL", "only %d distinct interval(s) seen: %s" %
        (len(intervals), intervals))


def check_sleep_entry_follows(events):
    name = "every failed poll is immediately followed by a matching sleep-entry event"
    for i, e in enumerate(events):
        if e.kind != "poll_fail":
            continue
        nxt = events[i + 1] if i + 1 < len(events) else None
        if nxt is None or nxt.kind != "sleep_enter":
            return CheckResult(name, "FAIL",
                "no sleep-entry event immediately follows failed poll (line: %r)" %
                e.line.rstrip())
        if nxt.fields["sleep_s"] != e.fields["sleep_s"]:
            return CheckResult(name, "FAIL",
                "failed poll armed sleep_s=%d but the following sleep-entry reported "
                "sleep_s=%d (line: %r)" %
                (e.fields["sleep_s"], nxt.fields["sleep_s"], e.line.rstrip()))
    return CheckResult(name, "PASS")


def check_wall_clock(events, tolerance_pct):
    name = "wall-clock gap between wakes matches the previously armed interval within tolerance"
    if not any(e.ts is not None for e in events):
        return CheckResult(name, "SKIP", "no timestamps present in the supplied logs")

    armed = None
    last_wake = None
    for e in events:
        if e.kind == "sleep_enter":
            armed = e
        elif e.kind == "wake":
            if last_wake is not None and armed is not None and \
                    e.ts is not None and last_wake.ts is not None:
                gap = (e.ts - last_wake.ts).total_seconds()
                interval = armed.fields["sleep_s"]
                lo = interval * (1 - tolerance_pct / 100.0)
                hi = interval * (1 + tolerance_pct / 100.0) + 60
                if not (lo <= gap <= hi):
                    return CheckResult(name, "FAIL",
                        "gap of %.0fs between consecutive wakes falls outside "
                        "[%.0f, %.0f]s for the armed interval of %ds (wake line: %r)" %
                        (gap, lo, hi, interval, e.line.rstrip()))
            last_wake = e
    return CheckResult(name, "PASS")


def check_persist(events):
    name = "a power-on wake persists a non-zero backoff counter across the power cycle"
    found = False
    for i, e in enumerate(events):
        if e.kind == "wake" and e.fields["reason"] == "power-on":
            nxt = events[i + 1] if i + 1 < len(events) else None
            if nxt is not None and nxt.kind == "poll_fail":
                if nxt.fields["backoff_n"] == 0:
                    return CheckResult(name, "FAIL",
                        "power-on wake (line: %r) was followed by backoff_n=0 - the "
                        "counter did not survive the power cycle" % e.line.rstrip())
                found = True
    if not found:
        return CheckResult(name, "FAIL",
            "no power-on wake was followed by a failed poll")
    return CheckResult(name, "PASS")


def check_reset(events):
    name = "a successful poll is followed later by a failed poll reset to counter 0 / 300s"
    seen_success = False
    for e in events:
        if e.kind == "poll_ok":
            seen_success = True
        elif e.kind == "poll_fail" and seen_success:
            if e.fields["backoff_n"] == 0 and e.fields["sleep_s"] == 300:
                return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL",
        "no failed poll reporting backoff_n=0 sleep_s=300 was found after a successful poll")


# --- Battery discharge-run analysis ------------------------------
#
# check-battery reads captured stub-server stdout (not device console
# output) and treats every timestamped line carrying an X-Battery-Mv
# telemetry reading as one observed poll, and therefore one observed
# wake - the device polls exactly once per wake, so this log doubles as
# a wake counter and a voltage log.


class BatteryPoll(object):
    __slots__ = ("ts", "mv", "line")

    def __init__(self, ts, mv, line):
        self.ts = ts
        self.mv = mv
        self.line = line


def parse_battery_lines(lines):
    """Return (all_matches, polls) for an iterable of log lines, with the
    same meaning as load_battery_polls() has for a set of files.
    """
    all_matches = 0
    polls = []
    for line in lines:
        m = BATTERY_MV_RE.search(line)
        if not m:
            continue
        all_matches += 1
        ts = parse_timestamp(line)
        if ts is not None:
            polls.append(BatteryPoll(ts, int(m.group(1)), line))
    return all_matches, polls


def load_battery_polls(paths):
    """Return (all_matches, polls): all_matches is the count of lines
    carrying an X-Battery-Mv token regardless of whether they also carry
    a timestamp; polls is the list of BatteryPoll for the lines that
    carry both. The distinction lets check_timestamps_and_min_polls tell
    "no battery telemetry at all" apart from "battery telemetry present,
    but the stamp filter (for a local capture), the from-journal
    conversion step, or the from-history-db conversion step (for a
    server-side capture) was left out of the pipeline".
    """
    all_matches = 0
    polls = []
    for path in paths:
        with open(path, "r", errors="replace") as fh:
            file_matches, file_polls = parse_battery_lines(fh)
        all_matches += file_matches
        polls.extend(file_polls)
    return all_matches, polls


def compute_battery_stats(polls, interval_s, capacity_mah, boot_start, boot_end):
    """Compute the derived figures from a list of BatteryPoll, in the
    order given (assumed chronological, matching the order the logs
    were concatenated in). Uses windowed means (first/last tenth of
    samples) rather than single first/last readings, because a single
    instantaneous reading taken while the radio is transmitting is
    noisy enough to mislead on its own.
    """
    observed = len(polls)
    first, last = polls[0], polls[-1]
    span_s = (last.ts - first.ts).total_seconds()
    span_days = span_s / 86400.0
    nominal = (span_s / interval_s) if interval_s else 0.0
    coverage = (observed / nominal) if nominal > 0 else 0.0

    max_gap = 0.0
    for a, b in zip(polls, polls[1:]):
        gap_s = (b.ts - a.ts).total_seconds()
        gap_intervals = (gap_s / interval_s) if interval_s else 0.0
        if gap_intervals > max_gap:
            max_gap = gap_intervals

    tenth = max(1, observed // 10)
    open_mv = sum(p.mv for p in polls[:tenth]) / float(tenth)
    close_mv = sum(p.mv for p in polls[-tenth:]) / float(tenth)
    drop_mv = open_mv - close_mv
    last_mv = last.mv

    boot_delta = None
    if boot_start is not None and boot_end is not None:
        boot_delta = boot_end - boot_start

    if boot_delta is not None:
        cycle_count, cycle_source = boot_delta, "device boot-counter delta"
    elif observed > 0:
        cycle_count, cycle_source = observed, "observed poll count"
    else:
        cycle_count, cycle_source = nominal, "nominal count"

    mah_per_day = (capacity_mah / span_days) if span_days > 0 else None
    mah_per_cycle = (capacity_mah / cycle_count) if cycle_count else None

    return {
        "first_ts": first.ts, "last_ts": last.ts,
        "span_s": span_s, "span_days": span_days,
        "observed": observed, "nominal": nominal, "coverage": coverage,
        "max_gap": max_gap,
        "open_mv": open_mv, "close_mv": close_mv, "drop_mv": drop_mv,
        "last_mv": last_mv,
        "boot_delta": boot_delta,
        "cycle_count": cycle_count, "cycle_source": cycle_source,
        "mah_per_day": mah_per_day, "mah_per_cycle": mah_per_cycle,
    }


def check_timestamps_and_min_polls(all_matches, polls):
    name = "logs carry timestamps and at least two battery-bearing polls"
    if not all_matches:
        return CheckResult(name, "FAIL",
            "no X-Battery-Mv telemetry found in the supplied log(s)")
    if not polls:
        return CheckResult(name, "FAIL",
            "battery telemetry is present but no line carries a timestamp "
            "- the stamp filter (local capture), the from-journal "
            "conversion step, or the from-history-db conversion step "
            "(both server-side captures) was left out of the pipeline, "
            "destroying the elapsed-time evidence")
    if len(polls) < 2:
        return CheckResult(name, "FAIL",
            "only %d timestamped battery poll(s) found, need at least 2" %
            len(polls))
    aware = sum(1 for p in polls if p.ts.tzinfo is not None)
    if 0 < aware < len(polls):
        return CheckResult(name, "FAIL",
            "%d of %d timestamped polls carry timezone-offset information "
            "and %d do not - this is almost always a stamp-produced log "
            "(no offset) concatenated with a from-journal-converted one "
            "(carries an offset); analyse them as what they are rather "
            "than as one consistent series" %
            (aware, len(polls), len(polls) - aware))
    return CheckResult(name, "PASS")


def check_span(stats, min_days):
    name = "run spans at least %g day(s)" % min_days
    if stats["span_days"] >= min_days:
        return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL",
        "span is %.3f day(s) (%.0fs), need >= %g - a pack that empties "
        "inside a day is not a battery-life result" %
        (stats["span_days"], stats["span_s"], min_days))


def check_coverage(stats, min_coverage, basis=""):
    name = "coverage is at least %.2f%s" % (min_coverage, basis)
    if stats["coverage"] >= min_coverage:
        return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL",
        "coverage is %.3f (observed=%d, nominal=%.1f), below %.2f - the "
        "frame losing home Wi-Fi or internet, the server unit restarting, "
        "or journald having rotated the earliest entries out of the "
        "window being converted are the likely causes" %
        (stats["coverage"], stats["observed"], stats["nominal"], min_coverage))


def check_max_gap(stats, max_gap_intervals, basis=""):
    name = "no gap between consecutive polls exceeds %g interval(s)%s" % (
        max_gap_intervals, basis)
    if stats["max_gap"] <= max_gap_intervals:
        return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL",
        "largest gap between consecutive polls is %.2f interval(s), "
        "exceeds %g" % (stats["max_gap"], max_gap_intervals))


def check_mv_drop(stats, min_mv_drop):
    name = "millivolt drop between opening and closing windows is at least %d mV" % min_mv_drop
    if stats["drop_mv"] >= min_mv_drop:
        return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL",
        "drop is %.1f mV (opening mean=%.1f, closing mean=%.1f), below "
        "%d mV - the pack may never have left USB power" %
        (stats["drop_mv"], stats["open_mv"], stats["close_mv"], min_mv_drop))


def check_depleted(stats, cutoff_mv):
    name = "last observed millivolt reading is at or below the %d mV cutoff" % cutoff_mv
    if stats["last_mv"] <= cutoff_mv:
        return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL",
        "last observed reading is %d mV, above the %d mV cutoff - the "
        "run did not end by depletion" % (stats["last_mv"], cutoff_mv))


def check_boot_reconciliation(stats, min_coverage):
    name = "device boot-counter delta does not exceed observed polls by more than 1/min-coverage"
    delta = stats["boot_delta"]
    observed = stats["observed"]
    limit = (observed * (1.0 / min_coverage)) if min_coverage else float("inf")
    if delta <= limit:
        return CheckResult(name, "PASS")
    return CheckResult(name, "FAIL",
        "boot-counter delta is %d, observed polls is %d, limit is %.2f - "
        "the device woke far more often than it polled, i.e. it was "
        "waking and failing, not waking and polling" %
        (delta, observed, limit))


def print_battery_derived(stats, interval_s):
    print("span: %.3f day(s) (%.0fs), from %s to %s" %
        (stats["span_days"], stats["span_s"], stats["first_ts"].isoformat(),
         stats["last_ts"].isoformat()))
    boot_part = ""
    if stats["boot_delta"] is not None:
        boot_part = " device-boot-delta=%d" % stats["boot_delta"]
    print("cycle counts: observed=%d nominal=%.2f%s" %
        (stats["observed"], stats["nominal"], boot_part))
    print("coverage: %.3f" % stats["coverage"])
    if stats["mah_per_day"] is not None:
        print("mAh/day: %.2f" % stats["mah_per_day"])
    if stats["mah_per_cycle"] is not None:
        print("mAh/cycle: %.3f (dividing by %s = %.2f cycles)" %
            (stats["mah_per_cycle"], stats["cycle_source"], stats["cycle_count"]))
    print("battery mV: opening window mean=%.1f closing window mean=%.1f "
        "drop=%.1f last=%d" %
        (stats["open_mv"], stats["close_mv"], stats["drop_mv"], stats["last_mv"]))
    print("projection band (days) for candidate wake intervals - lower "
        "bound assumes all drain is standing leakage (life unchanged), "
        "upper bound assumes all drain is per-wake (life scales linearly "
        "with the interval); a single-cadence run cannot separate the two:")
    for candidate in (300, 900, 3600):
        ratio = (candidate / float(interval_s)) if interval_s else 0.0
        per_wake_life = stats["span_days"] * ratio
        leakage_life = stats["span_days"]
        lo, hi = sorted((per_wake_life, leakage_life))
        print("  %5ds interval: %.2f-%.2f days" % (candidate, lo, hi))


# --- Subcommands --------------------------------------------------------


def cmd_stamp(_args):
    """Read stdin line-at-a-time, write each line to stdout prefixed with
    the local wall-clock time as ISO-8601 (second resolution), flushing
    after every line. Uses an explicit readline() loop rather than
    `for line in sys.stdin` so a line becomes visible the moment it is
    available on the pipe, independent of any readahead buffering.
    """
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        ts = datetime.datetime.now().isoformat(timespec="seconds")
        out = "[%s] %s" % (ts, line)
        if not out.endswith("\n"):
            out += "\n"
        sys.stdout.write(out)
        sys.stdout.flush()


def cmd_from_journal(args):
    """Convert journalctl -o short-iso lines into the bracketed
    [ISO-8601] shape check-battery already parses, reading from the
    given file paths (concatenated in order) or from stdin when none
    are given, and writing converted lines to stdout only. Any input
    line that does not match the journal shape, or whose assembled
    output fails parse_timestamp(), is dropped rather than passed
    through - the durable record must never contain a line this script
    itself cannot vouch for. A single "from-journal: dropped N" summary
    is written to stderr so a redirect of stdout into the run log stays
    clean, and a silently truncated conversion still reads as visible.
    """
    def iter_lines():
        if args.logs:
            for path in args.logs:
                with open(path, "r", errors="replace") as fh:
                    for raw_line in fh:
                        yield raw_line
        else:
            for raw_line in sys.stdin:
                yield raw_line

    dropped = 0
    for raw_line in iter_lines():
        line = raw_line.rstrip("\n")
        m = JOURNAL_RE.match(line)
        if not m:
            dropped += 1
            continue
        ts_norm = normalize_journal_timestamp(m.group(1))
        message = m.group(2)
        out = "[%s] %s" % (ts_norm, message)
        if parse_timestamp(out) is None:
            dropped += 1
            continue
        sys.stdout.write(out + "\n")
    sys.stdout.flush()
    sys.stderr.write("from-journal: dropped %d line(s)\n" % dropped)
    return 0


# --- from-history-db: the read-only bridge from history.db's
# device_health table -------------------------------------------------
#
# The canonical remote query (run on the VPS, not by this script - this
# file deliberately does not import sqlite3; history.db lives on the
# server and is read over SSH, never opened directly here). Fed to
# `python3 -` on the remote's stdin via a quoted here-document, so a
# quote- and semicolon-laden one-liner never has to survive SSH's two
# levels of shell re-parsing:
#
#   ssh root@<vps-ip> "python3 - '<since-iso-8601>'" <<'PY'
#   import json, sqlite3, sys
#   conn = sqlite3.connect('file:/opt/skypane/state/history.db?mode=ro', uri=True)
#   conn.execute('PRAGMA busy_timeout=5000')
#   conn.row_factory = sqlite3.Row
#   rows = conn.execute(
#       'SELECT ts, battery_mv, fw_version, boot_reason, rssi '
#       'FROM device_health WHERE ts >= ? ORDER BY ts', (sys.argv[1],))
#   for row in rows:
#       print(json.dumps(dict(row)))
#   PY
#
# The read-only `mode=ro` URI is load-bearing, not decorative: the
# 30-second `skypane-poll.timer` ingest oneshot is writing to this
# database continuously, and a read-only connection cannot create,
# modify, or recover its WAL - so an external reader can neither corrupt
# the store nor lock out the writer. `PRAGMA busy_timeout=5000` matches
# the discipline `history_db.connect()` already applies to its own
# connections (Pitfall 9), so a read landing mid-commit waits briefly
# instead of raising "database is locked".
#
# Why regenerating the whole window is safe on this channel:
# record_device_health() inserts with INSERT OR IGNORE against a
# UNIQUE(ts, battery_mv) constraint, so re-reading an overlapping range
# cannot double-count. Neither of the two hazards the journald bridge
# (cmd_from_journal, above) has to defend against - an earliest-entries
# rotation that silently shortens the window, and duplicated polls from
# appending overlapping reads - can occur against a table with a
# uniqueness constraint on the insert. No rotation-triggered repair path
# is needed or provided here; this is a genuine simplification relative
# to from-journal, not an omission.
#
# Retention limit: `device_health` keeps raw rows for 90 days
# (server/history_db.py RAW_RETENTION_DAYS); older readings are rolled up
# into `device_health_hourly` by the nightly history maintenance. The query
# above reads raw rows only, so a window that reaches back more than 90
# days is incomplete: those hours are missing here, not lost. Read them
# with the administrator's battery-history export instead.
def history_row_to_line(row):
    """Return the bracketed [ISO-8601] telemetry line for one parsed
    device_health row, or None when the row carries no usable measurement:
    it is not an object, has no non-empty string `ts`, its `battery_mv`
    cannot be coerced to int, or the assembled line fails
    parse_timestamp().
    """
    if not isinstance(row, dict):
        return None
    ts_raw = row.get("ts")
    if not isinstance(ts_raw, str) or not ts_raw:
        return None
    try:
        battery_mv = int(row.get("battery_mv"))
    except (TypeError, ValueError):
        return None

    tokens = []
    for header, value in (
        ("X-Fw-Version", row.get("fw_version")),
        ("X-Boot-Reason", row.get("boot_reason")),
        ("X-Rssi", row.get("rssi")),
        ("X-Battery-Mv", battery_mv),
    ):
        if value is None or value == "":
            continue
        tokens.append("%s=%s" % (header, value))
    out = "[%s]   telemetry: %s" % (normalize_journal_timestamp(ts_raw), " ".join(tokens))
    if parse_timestamp(out) is None:
        return None
    return out


def cmd_from_history_db(args):
    """Convert JSON-Lines `device_health` rows (one JSON object per line,
    as printed by the canonical remote query documented above) into the
    bracketed [ISO-8601] shape check-battery already parses, reading
    from the given file paths (concatenated in order) or from stdin
    when none are given. Writes converted lines to stdout only.

    JSON Lines rather than a single JSON array is a deliberate choice: a
    line-at-a-time parser degrades to "drop that one line and count it"
    when anything unexpected arrives on the pipe (an SSH banner, a
    truncated final line, a warning the remote shell emitted), whereas a
    whole-stdin array parse fails totally on the same input. It also
    mirrors cmd_from_journal()'s existing shape exactly, so the two
    converters read as siblings.

    A row is dropped and counted when: it is not valid JSON; it is valid
    JSON but not an object; it has no non-empty string `ts`; or its
    `battery_mv` cannot be coerced to int, including null or absent -
    a real production shape, not a hypothetical one:
    the device server stores battery_mv=NULL whenever the header
    is absent or non-integer, and such a row carries no measurement at
    all. Extra keys the query did not ask for (e.g. `id`) are ignored
    rather than rendered into the message. A single
    "from-history-db: dropped N" summary is written to stderr so a
    redirect of stdout into the run log stays clean, and a silently
    truncated conversion still reads as visible.
    """
    def iter_lines():
        if args.logs:
            for path in args.logs:
                with open(path, "r", errors="replace") as fh:
                    for raw_line in fh:
                        yield raw_line
        else:
            for raw_line in sys.stdin:
                yield raw_line

    dropped = 0
    for raw_line in iter_lines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            dropped += 1
            continue
        if not isinstance(row, dict):
            dropped += 1
            continue
        out = history_row_to_line(row)
        if out is None:
            dropped += 1
            continue
        sys.stdout.write(out + "\n")
    sys.stdout.flush()
    sys.stderr.write("from-history-db: dropped %d line(s)\n" % dropped)
    return 0


def cmd_check_backoff(args):
    events = load_events(args.logs)
    results = [
        check_min_steps(events, args.min_steps),
        check_curve(events),
        check_sequence(events),
        check_distinct_intervals(events),
        check_sleep_entry_follows(events),
        check_wall_clock(events, args.tolerance),
    ]
    if args.expect_persist:
        results.append(check_persist(events))
    if args.expect_reset:
        results.append(check_reset(events))

    for r in results:
        print(r.line())

    total = len(results)
    passed = sum(1 for r in results if r.status in ("PASS", "SKIP"))
    print("backoff: %d/%d checks pass" % (passed, total))

    ok = all(r.status != "FAIL" for r in results)
    return 0 if ok else 1


def cmd_check_battery(args):
    all_matches, polls = load_battery_polls(args.logs)
    ts_check = check_timestamps_and_min_polls(all_matches, polls)

    if args.status:
        # Never gates, never fails - this is the daily check-in command.
        # Prints no PASS/FAIL lines at all, only the derived figures (or,
        # if there's not yet enough data, a plain one-line notice).
        if ts_check.status == "FAIL":
            print("battery: %s" % ts_check.reason)
            return 0
        stats = compute_battery_stats(polls, args.interval_s, args.capacity_mah,
                                       args.boot_start, args.boot_end)
        print_battery_derived(stats, args.interval_s)
        last_ts = polls[-1].ts
        # Converted (from-journal) timestamps carry a timezone offset;
        # stamp-produced ones do not. Subtracting an offset-carrying
        # timestamp from a naive "now" raises, and the daily check-in is
        # precisely the command that must never fail a routine glance.
        now = datetime.datetime.now(last_ts.tzinfo) if last_ts.tzinfo is not None \
            else datetime.datetime.now()
        age_s = (now - last_ts).total_seconds()
        print("age of last poll: %.0f s" % age_s)
        return 0

    results = [ts_check]
    if ts_check.status == "FAIL":
        for r in results:
            print(r.line())
        print("battery: %d/%d checks pass" % (0, len(results)))
        return 1

    stats = compute_battery_stats(polls, args.interval_s, args.capacity_mah,
                                   args.boot_start, args.boot_end)
    results.append(check_span(stats, args.min_days))
    results.append(check_coverage(stats, args.min_coverage))
    results.append(check_max_gap(stats, args.max_gap_intervals))
    results.append(check_mv_drop(stats, args.min_mv_drop))
    if args.expect_depleted:
        results.append(check_depleted(stats, args.cutoff_mv))
    if args.boot_start is not None and args.boot_end is not None:
        results.append(check_boot_reconciliation(stats, args.min_coverage))

    for r in results:
        print(r.line())

    total = len(results)
    passed = sum(1 for r in results if r.status in ("PASS", "SKIP"))
    print("battery: %d/%d checks pass" % (passed, total))

    print_battery_derived(stats, args.interval_s)

    ok = all(r.status != "FAIL" for r in results)
    return 0 if ok else 1


# --- run-report: second-discharge evidence from the raw export ---------
#
# The thresholds below are fixed in advance of any run and are never
# tuned from the data: run-report offers no flags to change them.

RUN_THRESHOLDS = {
    "min_days": 1,
    "min_coverage": 0.95,
    "max_gap_intervals": 3,
    "min_mv_drop": 100,
    "cutoff_mv": 3400,
}
RUN_REQUIRED_PARAMS = (
    "capacity_mah", "interval_s", "protocol_confirmed_utc",
    "disconnect_time_utc", "end_reason", "firmware_version",
    "server_revision",
)
DEFAULT_PARK_MV = 3300
REFERENCE_WINDOW_S = 48 * 3600
REFERENCE_GAP_FACTOR = 3  # gaps above this many configured intervals are excluded
REFERENCE_MIN_GAPS = 100


class RunReportError(Exception):
    """Input that run-report refuses to turn into evidence."""


def _aware_timestamp(value, label):
    if not isinstance(value, str) or not value:
        raise RunReportError("%s must be an ISO-8601 timestamp string" % label)
    try:
        ts = datetime.datetime.fromisoformat(normalize_journal_timestamp(value))
    except ValueError:
        raise RunReportError("%s is not a valid ISO-8601 timestamp: %r" % (label, value))
    if ts.tzinfo is None:
        raise RunReportError("%s must carry a timezone offset: %r" % (label, value))
    return ts


def _int_param(params, key, minimum, default=None):
    value = params.get(key)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise RunReportError("param %s must be an integer" % key)
    if value < minimum:
        raise RunReportError("param %s must be at least %d" % (key, minimum))
    return value


def validate_run_params(params):
    """Return a normalised copy of the owner-supplied params, or raise
    RunReportError naming the first problem. Required keys must be present
    and non-null so a schema example can never be mistaken for evidence.
    """
    if not isinstance(params, dict):
        raise RunReportError("params file must contain a JSON object")
    for key in RUN_REQUIRED_PARAMS:
        if params.get(key) is None or params.get(key) == "":
            raise RunReportError("missing required param: %s" % key)
    out = {
        "capacity_mah": _int_param(params, "capacity_mah", 1),
        "interval_s": _int_param(params, "interval_s", 1),
        "park_mv": _int_param(params, "park_mv", 0, DEFAULT_PARK_MV),
        "boot_count_start": _int_param(params, "boot_count_start", 0),
        "boot_count_end": _int_param(params, "boot_count_end", 0),
        "production_interval_before_s": _int_param(
            params, "production_interval_before_s", 1),
        "production_interval_restored_s": _int_param(
            params, "production_interval_restored_s", 1),
        "protocol_confirmed": _aware_timestamp(
            params["protocol_confirmed_utc"], "protocol_confirmed_utc"),
        "disconnect_time": _aware_timestamp(
            params["disconnect_time_utc"], "disconnect_time_utc"),
        "end_time": None,
    }
    if params.get("end_time_utc") is not None:
        out["end_time"] = _aware_timestamp(params["end_time_utc"], "end_time_utc")
    if params["end_reason"] not in ("depleted", "ceiling"):
        raise RunReportError("param end_reason must be 'depleted' or 'ceiling'")
    out["end_reason"] = params["end_reason"]
    for key in ("firmware_version", "server_revision"):
        if not isinstance(params[key], str):
            raise RunReportError("param %s must be a string" % key)
        out[key] = params[key]
    days = params.get("ceiling_days")
    if days is not None and (isinstance(days, bool)
                             or not isinstance(days, (int, float)) or days <= 0):
        raise RunReportError("param ceiling_days must be a positive number")
    if out["end_reason"] == "ceiling" and days is None:
        raise RunReportError("missing required param: ceiling_days (end_reason is ceiling)")
    out["ceiling_days"] = days
    start, end = out["boot_count_start"], out["boot_count_end"]
    if start is not None and end is not None and end < start:
        raise RunReportError("boot_count_end is below boot_count_start")
    _validate_reference_params(params, out)
    return out


def _validate_reference_params(params, out):
    """Add the optional frozen reference interval to the normalised params.
    The value is bounded to [interval_s, REFERENCE_GAP_FACTOR x interval_s]:
    the helper never yields more, because it excludes larger gaps. A value
    needs a non-empty source note, and a source without a value is refused,
    so a half-filled freeze is never read as a decision either way.
    """
    interval = out["interval_s"]
    value = _int_param(params, "reference_interval_s", interval)
    source = params.get("reference_interval_source")
    digest = params.get("reference_interval_export_sha256")
    if value is None:
        if source not in (None, "") or digest not in (None, ""):
            raise RunReportError(
                "reference_interval_source / reference_interval_export_sha256 "
                "given without reference_interval_s")
        out.update(reference_interval=None, reference_source=None,
                   reference_export_sha256=None)
        return
    ceiling = REFERENCE_GAP_FACTOR * interval
    if value > ceiling:
        raise RunReportError(
            "param reference_interval_s must be at most %d (%d x interval_s)"
            % (ceiling, REFERENCE_GAP_FACTOR))
    if not isinstance(source, str) or not source.strip():
        raise RunReportError(
            "param reference_interval_source is required with reference_interval_s")
    if digest not in (None, "") and not (
            isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise RunReportError(
            "param reference_interval_export_sha256 must be 64 lowercase hex digits")
    out.update(reference_interval=value, reference_source=source.strip(),
               reference_export_sha256=digest or None)


def _load_export_rows(raw_text):
    """Split a JSON-Lines export into (rows, lines, dropped): the parsed
    rows that carry a usable reading, their bracketed telemetry lines (same
    order), and the count of non-empty lines that were dropped.
    """
    rows, lines, dropped = [], [], 0
    for raw_line in raw_text.splitlines():
        if not raw_line.strip():
            continue
        try:
            row = json.loads(raw_line)
        except ValueError:
            dropped += 1
            continue
        line = history_row_to_line(row)
        if line is None:
            dropped += 1
            continue
        rows.append(row)
        lines.append(line)
    return rows, lines, dropped


def _require_fresh_ordered(polls, params):
    if any(p.ts.tzinfo is None for p in polls):
        raise RunReportError("row timestamps must carry a timezone offset")
    for a, b in zip(polls, polls[1:]):
        if b.ts < a.ts:
            raise RunReportError(
                "rows are not in chronological order (%s follows %s)" %
                (b.ts.isoformat(), a.ts.isoformat()))
    if polls[0].ts < params["protocol_confirmed"]:
        raise RunReportError(
            "export predates the pre-registration: first row %s is before "
            "protocol_confirmed_utc %s" %
            (polls[0].ts.isoformat(), params["protocol_confirmed"].isoformat()))
    if params["end_time"] is not None and polls[-1].ts > params["end_time"]:
        raise RunReportError(
            "last row %s is after end_time_utc %s" %
            (polls[-1].ts.isoformat(), params["end_time"].isoformat()))


def compute_reference_interval(polls, interval_s):
    """Return the proposed reference interval computed from the first 48
    hours of `polls` (chronological BatteryPoll list), or raise
    RunReportError. Gaps between consecutive polls inside
    [first, first + 48 h] are averaged after dropping gaps above
    REFERENCE_GAP_FACTOR x interval_s; the mean is rounded half-up to whole
    seconds. Later rows are never read, so the value cannot depend on how
    the run ended.
    """
    if len(polls) < 2:
        raise RunReportError("export has fewer than two rows")
    first = polls[0].ts
    if (polls[-1].ts - first).total_seconds() < REFERENCE_WINDOW_S:
        raise RunReportError(
            "export covers %.1f h, less than the 48 h the reference interval "
            "is measured over" % ((polls[-1].ts - first).total_seconds() / 3600.0))
    cutoff = first + datetime.timedelta(seconds=REFERENCE_WINDOW_S)
    window = [p for p in polls if p.ts <= cutoff]
    gaps = [(b.ts - a.ts).total_seconds() for a, b in zip(window, window[1:])]
    limit = REFERENCE_GAP_FACTOR * interval_s
    used = [g for g in gaps if g <= limit]
    if len(used) < REFERENCE_MIN_GAPS:
        raise RunReportError(
            "only %d gap(s) of %d in the first 48 h are at most %d s; need at "
            "least %d" % (len(used), len(gaps), limit, REFERENCE_MIN_GAPS))
    mean = sum(used) / len(used)
    return {
        "reference_interval_s": int(mean + 0.5),
        "mean_gap_s": mean,
        "gaps_used": len(used),
        "gaps_excluded": len(gaps) - len(used),
        "exclusion_limit_s": limit,
        "window_start": first.isoformat(),
        "window_end": window[-1].ts.isoformat(),
    }


def _rows_to_ordered_polls(raw):
    rows, lines, _ = _load_export_rows(raw.decode("utf-8", errors="replace"))
    if not lines:
        raise RunReportError("no usable rows in the export")
    _, polls = parse_battery_lines(lines)
    if len(polls) != len(rows):
        raise RunReportError("rows could not all be timestamped")
    if any(p.ts.tzinfo is None for p in polls):
        raise RunReportError("row timestamps must carry a timezone offset")
    for a, b in zip(polls, polls[1:]):
        if b.ts < a.ts:
            raise RunReportError(
                "rows are not in chronological order (%s follows %s)" %
                (b.ts.isoformat(), a.ts.isoformat()))
    return polls


def _reference_interval_check(polls, p):
    """Continuity check: the frozen value must be what the first 48 hours of
    this very export give, so it cannot have been derived from later data."""
    name = "frozen reference interval equals the value recomputed from the first 48 h"
    try:
        again = compute_reference_interval(polls, p["interval_s"])
    except RunReportError as exc:
        return CheckResult(name, "FAIL", "cannot recompute: %s" % exc), None
    if again["reference_interval_s"] != p["reference_interval"]:
        return CheckResult(name, "FAIL",
            "params carry %d s, the first 48 h of the export give %d s" %
            (p["reference_interval"], again["reference_interval_s"])), again
    return CheckResult(name, "PASS"), again


def _verdict(results):
    status = "FAIL" if any(r.status == "FAIL" for r in results) else "PASS"
    return {"status": status,
            "checks": [{"name": r.name, "status": r.status, "reason": r.reason}
                       for r in results]}


def _continuity_verdict(polls, normal, normal_stats, params, th):
    results = [check_timestamps_and_min_polls(len(normal), normal)]
    basis = ""
    if params["reference_interval"] is not None:
        basis = " (against the %d s reference interval)" % params["reference_interval"]
    if results[0].status == "PASS":
        results.append(check_span(normal_stats, th["min_days"]))
        results.append(check_coverage(normal_stats, th["min_coverage"], basis))
        results.append(check_max_gap(normal_stats, th["max_gap_intervals"], basis))
    ceiling = params["ceiling_days"]
    name = "span does not exceed the ceiling by more than one interval"
    if ceiling is None:
        results.append(CheckResult(name, "SKIP", "no ceiling_days given"))
    else:
        span_days = (polls[-1].ts - polls[0].ts).total_seconds() / 86400.0
        limit = ceiling + params["interval_s"] / 86400.0
        if span_days <= limit:
            results.append(CheckResult(name, "PASS"))
        else:
            results.append(CheckResult(
                name, "FAIL", "span is %.3f day(s), ceiling is %g day(s) "
                "plus one interval" % (span_days, ceiling)))
    return results


def _voltage_verdict(full_stats, params, th):
    results = [check_mv_drop(full_stats, th["min_mv_drop"])]
    if params["end_reason"] == "depleted":
        results.append(check_depleted(full_stats, th["cutoff_mv"]))
    else:
        results.append(CheckResult(
            "last observed millivolt reading is at or below the %d mV cutoff"
            % th["cutoff_mv"], "SKIP",
            "run ended at the ceiling, so the result is a bound, not a depletion"))
    return results


def _baseline_verdict(rows, params):
    seen = sorted({str(r["fw_version"]) for r in rows
                   if r.get("fw_version") not in (None, "")})
    name = "firmware versions in the export equal the recorded baseline"
    if not seen:
        result = CheckResult(name, "FAIL",
            "no row carries fw_version, so the baseline cannot be verified")
    elif seen == [params["firmware_version"]]:
        result = CheckResult(name, "PASS")
    else:
        result = CheckResult(name, "FAIL",
            "export carries %s, recorded baseline is %s" %
            (seen, params["firmware_version"]))
    return result, seen


def _relative_difference(value, reference):
    if value is None or not reference:
        return None
    return (value - reference) / float(reference)


def _boot_witness(params, full_stats, normal_stats, th, observed_full):
    start, end = params["boot_count_start"], params["boot_count_end"]
    delta = None
    status = "computable"
    if start is None or end is None:
        missing = [k for k, v in (("boot_count_start", start),
                                  ("boot_count_end", end)) if v is None]
        status = "not computable: %s not recorded" % " and ".join(missing)
    else:
        delta = end - start
    return {
        "nominal": normal_stats["nominal"],
        "observed_normal": normal_stats["observed"],
        "observed_full": observed_full,
        "parked_polls": observed_full - normal_stats["observed"],
        "boot_delta": delta,
        "boot_delta_status": status,
        "nominal_vs_observed_normal": _relative_difference(
            normal_stats["observed"], normal_stats["nominal"]),
        "boot_vs_observed_full": _relative_difference(delta, observed_full),
    }


def _boot_reason_counts(rows):
    counts = {}
    for row in rows:
        key = row.get("boot_reason") or "(none)"
        counts[key] = counts.get(key, 0) + 1
    return counts


def _restore_section(p):
    before = p["production_interval_before_s"]
    restored = p["production_interval_restored_s"]
    return {
        "production_interval_before_s": before,
        "production_interval_restored_s": restored,
        "recorded": before is not None and restored is not None,
    }


def build_run_report(raw, params, thresholds=None):
    """Return the run report as a plain dict from the raw JSON-Lines export
    (bytes) and the owner-supplied params, or raise RunReportError.

    Continuity and coverage are judged on the normal-cadence window, which
    ends at the first reading at or below park_mv; voltage validity and the
    boot-counter reconciliation use the full window.
    """
    th = dict(RUN_THRESHOLDS)
    th.update(thresholds or {})
    p = validate_run_params(params)
    rows, lines, dropped = _load_export_rows(raw.decode("utf-8", errors="replace"))
    if not lines:
        raise RunReportError("no usable rows in the export")
    all_matches, polls = parse_battery_lines(lines)
    if len(polls) != len(rows):
        raise RunReportError("rows could not all be timestamped")
    _require_fresh_ordered(polls, p)

    end_idx = next((i for i, q in enumerate(polls) if q.mv <= p["park_mv"]),
                   len(polls) - 1)
    normal = polls[:end_idx + 1]
    interval = p["interval_s"]
    judged = p["reference_interval"] or interval
    full_stats = compute_battery_stats(
        polls, interval, p["capacity_mah"], p["boot_count_start"], p["boot_count_end"])
    normal_stats = compute_battery_stats(
        normal, judged, p["capacity_mah"], None, None)

    continuity = _continuity_verdict(polls, normal, normal_stats, p, th)
    reference = _reference_outcome(polls, normal, p, continuity)
    reconciliation = _boot_witness(p, full_stats, normal_stats, th, len(polls))
    if reconciliation["boot_delta"] is not None:
        continuity.append(check_boot_reconciliation(full_stats, th["min_coverage"]))
    baseline_result, fw_seen = _baseline_verdict(rows, p)

    reasons = _boot_reason_counts(rows)
    gaps = [(b.ts - a.ts).total_seconds() for a, b in zip(normal, normal[1:])]

    report = {
        "verdicts": {
            "continuity": _verdict(continuity),
            "voltage_validity": _verdict(_voltage_verdict(full_stats, p, th)),
            "baseline": _verdict([baseline_result]),
        },
        "thresholds": th,
        "reconciliation": reconciliation,
        "cadence": {
            "configured_interval_s": interval,
            "effective_mean_gap_s": (sum(gaps) / len(gaps)) if gaps else None,
            "max_gap_s": max(gaps) if gaps else None,
        },
        "window": {
            "first_ts": polls[0].ts.isoformat(),
            "last_ts": polls[-1].ts.isoformat(),
            "span_days": full_stats["span_days"],
            "normal_window_end_ts": normal[-1].ts.isoformat(),
            "disconnect_time_utc": p["disconnect_time"].isoformat(),
        },
        "endpoints": {
            "first_mv": polls[0].mv,
            "open_mv": full_stats["open_mv"],
            "close_mv": full_stats["close_mv"],
            "drop_mv": full_stats["drop_mv"],
            "last_mv": full_stats["last_mv"],
            "last_poll_mv": normal[-1].mv,
        },
        "baseline": {
            "firmware_version": p["firmware_version"],
            "server_revision": p["server_revision"],
            "fw_versions_seen": fw_seen,
            "boot_reason_counts": reasons,
        },
        "restore": _restore_section(p),
        "export": {
            "row_count": len(rows),
            "dropped_rows": dropped,
            "sha256": hashlib.sha256(raw).hexdigest(),
        },
        "energy_normal_window": {
            "basis": "observed poll count in the normal-cadence window",
            "mah_per_cycle": normal_stats["mah_per_cycle"],
            "mah_per_day": normal_stats["mah_per_day"],
        },
    }
    if reference is not None:
        report["reference_interval"] = reference
    return report


def _reference_outcome(polls, normal, p, continuity):
    """Append the frozen-value check to `continuity` and return the report
    block, or return None when no reference interval is in use."""
    if p["reference_interval"] is None:
        return None
    check, recomputed = _reference_interval_check(polls, p)
    continuity.append(check)
    return _reference_section(p, normal, recomputed)


def _reference_section(p, normal, recomputed):
    """Report block present only when a frozen reference interval is used:
    which interval each continuity gate was judged against and why, plus
    the same figures against the configured interval as information that
    never drives a verdict.
    """
    configured = compute_battery_stats(
        normal, p["interval_s"], p["capacity_mah"], None, None)
    gaps = [(b.ts - a.ts).total_seconds() for a, b in zip(normal, normal[1:])]
    mean_gap = (sum(gaps) / len(gaps)) if gaps else None
    ref = p["reference_interval"]
    return {
        "reference_interval_s": ref,
        "reference_interval_source": p["reference_source"],
        "reference_interval_export_sha256": p["reference_export_sha256"],
        "recomputed_from_first_48h": recomputed,
        "judged_against": {
            "coverage": "reference_interval_s",
            "max_gap_intervals": "reference_interval_s",
            "nominal_cycles": "reference_interval_s",
            "span_ceiling": "configured_interval_s",
        },
        "informational_vs_configured": {
            "configured_interval_s": p["interval_s"],
            "coverage": configured["coverage"],
            "nominal": configured["nominal"],
            "max_gap_intervals": configured["max_gap"],
        },
        "normal_window_mean_gap_s": mean_gap,
        "normal_window_mean_gap_vs_reference": _relative_difference(mean_gap, ref),
    }


def _print_reference_summary(ref):
    if ref is None:
        return
    info = ref["informational_vs_configured"]
    print("reference interval: continuity gates judged against %d s (frozen, "
          "source: %s); informational only, against the configured %d s: "
          "coverage=%.3f max gap=%.2f interval(s)" %
          (ref["reference_interval_s"], ref["reference_interval_source"],
           info["configured_interval_s"], info["coverage"],
           info["max_gap_intervals"]))
    drift = ref["normal_window_mean_gap_vs_reference"]
    if drift is not None:
        print("reference interval: normal-window mean gap is %+.1f%% against "
              "the frozen value" % (drift * 100.0))


def print_run_summary(report):
    for name in ("continuity", "voltage_validity", "baseline"):
        verdict = report["verdicts"][name]
        print("%s: %s" % (name, verdict["status"]))
        for check in verdict["checks"]:
            if check["status"] == "PASS":
                print("  PASS %s" % check["name"])
            else:
                print("  %s %s - %s" % (check["status"], check["name"], check["reason"]))
    _print_reference_summary(report.get("reference_interval"))
    rec = report["reconciliation"]
    print("cycle reconciliation: nominal=%.2f observed(normal)=%d "
          "observed(full)=%d parked=%d boot-delta=%s" %
          (rec["nominal"], rec["observed_normal"], rec["observed_full"],
           rec["parked_polls"],
           rec["boot_delta"] if rec["boot_delta"] is not None
           else rec["boot_delta_status"]))
    cad = report["cadence"]
    if cad["effective_mean_gap_s"] is not None:
        print("cadence: configured=%ds effective mean gap=%.1fs max gap=%.0fs" %
              (cad["configured_interval_s"], cad["effective_mean_gap_s"],
               cad["max_gap_s"]))
    win, end = report["window"], report["endpoints"]
    print("window: %s to %s (%.3f day(s)), normal cadence ends %s" %
          (win["first_ts"], win["last_ts"], win["span_days"],
           win["normal_window_end_ts"]))
    print("endpoints mV: first=%d open=%.1f close=%.1f drop=%.1f last=%d" %
          (end["first_mv"], end["open_mv"], end["close_mv"], end["drop_mv"],
           end["last_mv"]))
    base = report["baseline"]
    print("baseline: firmware=%s server=%s seen=%s" %
          (base["firmware_version"], base["server_revision"],
           ",".join(base["fw_versions_seen"]) or "none"))
    rest = report["restore"]
    print("restore: before=%s restored=%s recorded=%s" %
          (rest["production_interval_before_s"],
           rest["production_interval_restored_s"], rest["recorded"]))
    exp = report["export"]
    print("export: rows=%d dropped=%d sha256=%s" %
          (exp["row_count"], exp["dropped_rows"], exp["sha256"]))


def cmd_run_report(args):
    """Build and print the run report, writing --out only on success.
    Exit 0 when all three verdicts pass, 1 when any fails, 2 when the
    inputs are refused.
    """
    try:
        try:
            with open(args.params, "r") as fh:
                params = json.load(fh)
        except (OSError, ValueError) as exc:
            raise RunReportError("cannot read params file: %s" % exc)
        try:
            if args.rows:
                with open(args.rows, "rb") as fh:
                    raw = fh.read()
            else:
                raw = sys.stdin.buffer.read()
        except OSError as exc:
            raise RunReportError("cannot read rows: %s" % exc)
        report = build_run_report(raw, params)
    except RunReportError as exc:
        sys.stderr.write("run-report: refused: %s\n" % exc)
        return 2
    if args.out:
        with open(args.out, "w") as fh:
            fh.write(json.dumps(report, sort_keys=True, indent=2) + "\n")
    print_run_summary(report)
    ok = all(v["status"] == "PASS" for v in report["verdicts"].values())
    return 0 if ok else 1


def cmd_reference_interval(args):
    """Print the proposed reference interval for the continuity gates,
    computed from the first 48 hours of the export. Exit 0 with the value,
    2 when the export cannot support it.
    """
    try:
        if args.interval_s < 1:
            raise RunReportError("--interval-s must be at least 1")
        try:
            if args.rows:
                with open(args.rows, "rb") as fh:
                    raw = fh.read()
            else:
                raw = sys.stdin.buffer.read()
        except OSError as exc:
            raise RunReportError("cannot read rows: %s" % exc)
        result = compute_reference_interval(_rows_to_ordered_polls(raw), args.interval_s)
    except RunReportError as exc:
        sys.stderr.write("reference-interval: refused: %s\n" % exc)
        return 2
    print("reference_interval_s: %d" % result["reference_interval_s"])
    print("window: %s to %s (first 48 h only)" %
          (result["window_start"], result["window_end"]))
    print("gaps used: %d, excluded (above %d s): %d, unrounded mean %.3f s" %
          (result["gaps_used"], result["exclusion_limit_s"],
           result["gaps_excluded"], result["mean_gap_s"]))
    print("export_sha256: %s" % hashlib.sha256(raw).hexdigest())
    return 0


def _telemetry_messages(path):
    """Read a bracketed-timestamp log and return the stripped message
    text (everything after "] ") of every line carrying X-Battery-Mv,
    in file order. Used only by cmd_selftest's battery-journal case to
    compare a from-journal-converted fixture against battery-good.log.
    """
    out = []
    with open(path, "r", errors="replace") as fh:
        for line in fh:
            if not line.startswith("["):
                continue
            if "] " not in line:
                continue
            msg = line.split("] ", 1)[1].rstrip("\n")
            if "X-Battery-Mv" in msg:
                out.append(msg.strip())
    return out


def _run_converted_battery_case(script_path, battery_common, subcommand, fixture_name):
    """Convert `fixture_name` via `subcommand` (from-journal or
    from-history-db), then run check-battery over the converted output
    exactly as a daily check-in would, and additionally require its
    telemetry messages equal battery-good.log's - proving the bridge is
    lossless for content the checker already accepts, not merely that
    some output happened to pass. Prints one PASS/FAIL line naming
    `fixture_name` (minus its extension) and returns True on PASS.
    """
    label = os.path.splitext(fixture_name)[0]
    fixture_path = os.path.join(FIXTURES_DIR, fixture_name)
    tmp_path = os.path.join(
        os.environ.get("TMPDIR", "/tmp") or "/tmp",
        "logtools-selftest-%s-%d.log" % (label, os.getpid()))
    conv = subprocess.run(
        [sys.executable, script_path, subcommand, fixture_path],
        capture_output=True, text=True)
    with open(tmp_path, "w") as fh:
        fh.write(conv.stdout)
    check_proc = subprocess.run(
        [sys.executable, script_path, "check-battery", tmp_path] +
        battery_common + ["--expect-depleted"],
        capture_output=True, text=True)
    accepted = (check_proc.returncode == 0)
    converted_msgs = _telemetry_messages(tmp_path)
    good_msgs = _telemetry_messages(os.path.join(FIXTURES_DIR, "battery-good.log"))
    messages_match = (converted_msgs == good_msgs)
    os.remove(tmp_path)

    if accepted and messages_match:
        print("PASS %s (accepted via %s, telemetry messages match "
              "battery-good.log)" % (label, subcommand))
        return True

    reasons = []
    if not accepted:
        reasons.append("check-battery exit code %d" % check_proc.returncode)
    if not messages_match:
        reasons.append("converted telemetry messages differ from "
                        "battery-good.log (%d vs %d)" %
                        (len(converted_msgs), len(good_msgs)))
    print("FAIL %s (%s)" % (label, "; ".join(reasons)))
    return False


def cmd_selftest(_args):
    """Run check-backoff and check-battery, each as a subprocess of this
    same script, against the fixtures under hardware/fixtures/ with the
    flags each one is meant to be judged under. Asserts every good
    fixture is accepted (exit 0) and every negative fixture is rejected
    (non-zero exit). Also converts battery-journal.log through
    from-journal and battery-history-db.jsonl through from-history-db,
    asserting each result is accepted and its telemetry messages are
    byte-identical (stripped) to battery-good.log's - eight fixtures in
    total.
    """
    script_path = os.path.abspath(__file__)
    battery_common = ["--interval-s", "3600", "--min-days", "1",
                       "--capacity-mah", "3000"]
    cases = [
        ("check-backoff", "backoff-good.log",
         ["--expect-persist", "--expect-reset"], True),
        ("check-backoff", "backoff-fixed-interval.log", [], False),
        ("check-backoff", "backoff-rtc-reset.log",
         ["--expect-persist"], False),
        ("check-battery", "battery-good.log",
         battery_common + ["--expect-depleted"], True),
        ("check-battery", "battery-gap.log",
         battery_common + ["--expect-depleted"], False),
        ("check-battery", "battery-flat-mv.log",
         battery_common + ["--expect-depleted"], False),
    ]
    all_ok = True
    for command, fixture, flags, should_be_accepted in cases:
        path = os.path.join(FIXTURES_DIR, fixture)
        cmd = [sys.executable, script_path, command, path] + flags
        proc = subprocess.run(cmd, capture_output=True, text=True)
        actually_accepted = (proc.returncode == 0)
        requirement = "accepted" if should_be_accepted else "rejected"
        if actually_accepted == should_be_accepted:
            print("PASS %s (%s, as required)" % (fixture, requirement))
        else:
            all_ok = False
            print("FAIL %s (expected to be %s, actual exit code %d)" %
                  (fixture, requirement, proc.returncode))

    if not _run_converted_battery_case(
            script_path, battery_common, "from-journal", "battery-journal.log"):
        all_ok = False
    if not _run_converted_battery_case(
            script_path, battery_common, "from-history-db", "battery-history-db.jsonl"):
        all_ok = False

    return 0 if all_ok else 1


# --- Two-run battery model --------------------------------------------------

# Reading at or below which both runs are cut: the BATTERY EMPTY park level.
MODEL_CUT_MV = DEFAULT_PARK_MV
# Configured wake intervals, in seconds, that the autonomy table covers.
MODEL_INTERVALS_S = (300, 600, 900, 1800)
# Run-one wake energy over run-two wake energy; at least 1 because the newer
# firmware shortened the wake.
MODEL_K_GRID = (1.0, 1.5, 2.0)
# Run-two usable charge over run-one usable charge, minus one.
MODEL_D_GRID = (-0.05, 0.0, 0.05)
# Trailing rolling-median widths, in readings, of the run-one cut sensitivity.
MODEL_SMOOTH_WINDOWS = (5, 49)
# Wake-energy ratios swept one at a time with equal usable charge.
MODEL_K_SWEEP = (1.0, 1.25, 1.5, 1.75, 2.0)
# Usable-charge ratios (minus one) swept one at a time with equal wake energy.
MODEL_D_SWEEP = (-0.10, 0.0, 0.10)


def first_at_or_below(polls, cut_mv):
    """Index of the first poll whose reading is at or below cut_mv, else None."""
    for i, p in enumerate(polls):
        if p.mv <= cut_mv:
            return i
    return None


def rolling_median_cut(polls, cut_mv, window):
    """Index of the first poll whose trailing median of `window` readings
    (that poll and the window-1 before it) is at or below cut_mv, else None.
    Nothing is defined before `window` readings exist.
    """
    for i in range(window - 1, len(polls)):
        if statistics.median(p.mv for p in polls[i - window + 1:i + 1]) <= cut_mv:
            return i
    return None


def window_counts(polls, end_idx):
    """Counts for the window from the first poll to polls[end_idx] inclusive:
    polls, elapsed seconds, mean gap in seconds, and the cut poll's time and
    reading. end_idx must be at least 1.
    """
    elapsed = (polls[end_idx].ts - polls[0].ts).total_seconds()
    return {
        "polls": end_idx + 1,
        "elapsed_s": elapsed,
        "mean_gap_s": elapsed / end_idx,
        "cut_ts": polls[end_idx].ts.isoformat(),
        "cut_mv": polls[end_idx].mv,
    }


def fit_two_runs(n1, t1, n2, t2, k=1.0, d=0.0):
    """Closed-form solve of N*E + P*T = Q for two runs, in units of run-one
    charge: E is the run-two energy per wake (charge per wake) and P the
    standing consumption (charge per second). Run one's wake energy is k
    times run two's and run two's usable charge is 1 + d. A zero determinant
    or a standing consumption not above zero sets standing_nonpositive.
    """
    a, b = n1 * k, t1
    det = a * t2 - b * n2
    if det == 0:
        return {"wake": None, "standing": None, "standing_nonpositive": True}
    wake = (t2 - b * (1.0 + d)) / det
    standing = (a * (1.0 + d) - n2) / det
    return {"wake": wake, "standing": standing,
            "standing_nonpositive": standing <= 0}


def ratio_and_ceiling(n1, t1, n2, t2):
    """Wake-to-standing ratio r = E/P in seconds and the autonomy ceiling
    Q/P = n1 * r + t1 (seconds, and days), for equal wake energy and equal
    usable charge. Refuses when the faster run does not have more cycles in
    less time.
    """
    if n2 <= n1 or t1 <= t2:
        raise RunReportError(
            "the faster run must have more cycles in less time "
            "(run one: %s cycles in %s s, run two: %s cycles in %s s)" %
            (n1, t1, n2, t2))
    ratio = (t1 - t2) / (n2 - n1)
    ceiling = n1 * ratio + t1
    return {"ratio_s": ratio, "ceiling_s": ceiling,
            "ceiling_days": ceiling / 86400.0}


def autonomy_days(wake, standing, period_s):
    """Days to the cut at a mean cycle period of period_s seconds, or None
    when the standing consumption is unknown or not above zero.
    """
    if wake is None or standing is None or standing <= 0:
        return None
    return period_s / (wake + standing * period_s) / 86400.0


def _envelope_scenarios(run1_cuts, run2_counts, overheads_s, intervals_s):
    out = []
    for cut_label, n1, t1 in run1_cuts:
        for r2_label, n2, t2 in run2_counts:
            for k in MODEL_K_GRID:
                for d in MODEL_D_GRID:
                    fit = fit_two_runs(n1, t1, n2, t2, k, d)
                    for oh_label, oh in overheads_s:
                        out.append({
                            "cut": cut_label, "run2": r2_label, "k": k, "d": d,
                            "overhead": oh_label,
                            "wake": fit["wake"], "standing": fit["standing"],
                            "standing_nonpositive": fit["standing_nonpositive"],
                            "days": {i: autonomy_days(fit["wake"], fit["standing"], i + oh)
                                     for i in intervals_s},
                        })
    return out


def _scenario_axes(s):
    return {key: s[key] for key in ("cut", "run2", "k", "d", "overhead")}


def build_envelope(run1_cuts, run2_counts, overheads_s, intervals_s):
    """Enumerate every combination of run-one cut, run-two cycle count,
    wake-energy ratio, usable-charge ratio and awake overhead, and report
    per interval the central, minimum and maximum days over the combinations
    whose standing consumption is above zero. run1_cuts is [(label, n1, t1)],
    run2_counts is [(label, n2, t2)], overheads_s is [(label, seconds)]; the
    first entry of each list, with k 1 and d 0, is the central scenario.
    """
    scenarios = _envelope_scenarios(run1_cuts, run2_counts, overheads_s, intervals_s)
    central_axes = {"cut": run1_cuts[0][0], "run2": run2_counts[0][0], "k": 1.0,
                    "d": 0.0, "overhead": overheads_s[0][0]}
    valid = [s for s in scenarios if not s["standing_nonpositive"]]
    nonpositive = len(scenarios) - len(valid)
    per_interval = {}
    for interval in intervals_s:
        with_days = [s for s in valid if s["days"][interval] is not None]
        central = [s for s in with_days if _scenario_axes(s) == central_axes]
        low = min(with_days, key=lambda s: s["days"][interval], default=None)
        high = max(with_days, key=lambda s: s["days"][interval], default=None)
        pick = {}
        for name, s in (("central", central[0] if central else None),
                        ("minimum", low), ("maximum", high)):
            pick[name] = (None if s is None else
                          {"days": s["days"][interval], "scenario": _scenario_axes(s)})
        pick["nonpositive_count"] = nonpositive
        per_interval[interval] = pick
    return {"scenario_count": len(scenarios), "nonpositive_count": nonpositive,
            "intervals": per_interval, "scenarios": scenarios}


def _sweep_row(n1, t1, n2, t2, k, d, overhead_s, intervals_s):
    fit = fit_two_runs(n1, t1, n2, t2, k, d)
    standing = fit["standing"]
    ceiling = (1.0 / standing / 86400.0
               if standing is not None and standing > 0 else None)
    return {"k": k, "d": d, "ceiling_days": ceiling,
            "days": {i: autonomy_days(fit["wake"], standing, i + overhead_s)
                     for i in intervals_s}}


def sweep(n1, t1, n2, t2, overhead_s, intervals_s):
    """One-at-a-time sensitivities: the wake-energy ratio at equal usable
    charge, and the usable-charge ratio at equal wake energy.
    """
    return {
        "k_sweep": [_sweep_row(n1, t1, n2, t2, k, 0.0, overhead_s, intervals_s)
                    for k in MODEL_K_SWEEP],
        "d_sweep": [_sweep_row(n1, t1, n2, t2, 1.0, d, overhead_s, intervals_s)
                    for d in MODEL_D_SWEEP],
    }


MODEL_ASSUMPTIONS = [
    "The same usable charge flows between the full-charge plateau and the "
    "first reading at or below 3300 mV in both runs.",
    "Wake energy is equal in both runs in the central fit; the envelope "
    "allows run one's wake to cost 1.0 to 2.0 times run two's because the "
    "newer firmware shortened the wake. Run two's wake costing more than "
    "run one's is not covered.",
    "Standing consumption is constant: it does not change with the interval, "
    "the temperature or the age of the pack.",
    "The awake overhead (observed mean gap minus configured interval) is "
    "measured per run from the data and added to the configured interval.",
    "The capacity is rated, not measured; it only converts the results to "
    "mAh and mA and does not move any autonomy figure.",
    "N counts observed polls in the window and T is the time from the first "
    "poll to the cut poll.",
    "Days are to the BATTERY EMPTY park, not to a dead pack: run one kept "
    "polling for about one more day, down to 2946 mV.",
]

MODEL_DOES_NOT_MEASURE = [
    "Image-download energy and display-refresh energy are not measured by "
    "the baseline hash-skip workload of either run.",
    "The share of wakes that download an image and refresh the panel is not "
    "recorded and changes with the interval, so every figure is an estimate "
    "to be confirmed on the real frame.",
]

MODEL_STANDING_NOTE = (
    "The standing figure is whatever consumption is not proportional to wake "
    "count; it is not a measured hardware current.")

MODEL_NOT_A_CHOICE = (
    "The interval and the battery pack are the owner's choice; this tool "
    "does not select either.")


def _report_value(report, *path):
    node = report
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise RunReportError("report is missing %s" % ".".join(path))
        node = node[key]
    return node


def _report_number(report, *path):
    value = _report_value(report, *path)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RunReportError("report field %s is not a number" % ".".join(path))
    return value


def _model_run_one(log_bytes):
    """Polls of run one and the cut index of each rule (raw first)."""
    _, polls = parse_battery_lines(log_bytes.decode("utf-8", errors="replace").splitlines())
    if len(polls) < 2:
        raise RunReportError("run one log has fewer than two battery polls")
    if any(p.ts.tzinfo is None for p in polls):
        raise RunReportError("run one timestamps must carry a timezone offset")
    for a, b in zip(polls, polls[1:]):
        if b.ts < a.ts:
            raise RunReportError("run one is not in chronological order (%s follows %s)" %
                                 (b.ts.isoformat(), a.ts.isoformat()))
    raw = first_at_or_below(polls, MODEL_CUT_MV)
    if raw is None or raw < 1:
        raise RunReportError(
            "run one never reaches a reading at or below %d mV after its first poll" %
            MODEL_CUT_MV)
    cuts = {"raw": raw}
    for width in MODEL_SMOOTH_WINDOWS:
        idx = rolling_median_cut(polls, MODEL_CUT_MV, width)
        if idx is not None:
            cuts["median-%d" % width] = idx
    return polls, cuts


def _model_run_two(export_bytes, report):
    """Polls of run two and the cut index, cross-checked against the report."""
    expected = _report_value(report, "export", "sha256")
    actual = hashlib.sha256(export_bytes).hexdigest()
    if actual != expected:
        raise RunReportError("run two export sha256 %s differs from the report's %s" %
                             (actual, expected))
    polls = _rows_to_ordered_polls(export_bytes)
    idx = first_at_or_below(polls, MODEL_CUT_MV)
    if idx is None or idx < 1:
        raise RunReportError(
            "run two never reaches a reading at or below %d mV after its first row" %
            MODEL_CUT_MV)
    want_polls = _report_number(report, "reconciliation", "observed_normal")
    want_ts = _aware_timestamp(
        _report_value(report, "window", "normal_window_end_ts"), "normal_window_end_ts")
    want_first = _aware_timestamp(_report_value(report, "window", "first_ts"), "first_ts")
    if idx + 1 != want_polls or polls[idx].ts != want_ts:
        raise RunReportError(
            "run two window recomputed from the export (%d polls, cut at %s) differs "
            "from the report (%s polls, cut at %s)" %
            (idx + 1, polls[idx].ts.isoformat(), want_polls, want_ts.isoformat()))
    if polls[0].ts != want_first:
        raise RunReportError("run two first row %s differs from the report's %s" %
                             (polls[0].ts.isoformat(), want_first.isoformat()))
    return polls, idx


def _model_neighbourhood(polls, idx):
    return [p.mv for p in polls[max(0, idx - 3):idx + 4]]


def _model_run_one_inputs(polls, cuts, name, digest, interval_s):
    raw = window_counts(polls, cuts["raw"])
    smoothed = {}
    for label, idx in cuts.items():
        if label == "raw":
            continue
        counts = window_counts(polls, idx)
        counts["extra_polls_vs_raw"] = counts["polls"] - raw["polls"]
        counts["extra_days_vs_raw"] = (counts["elapsed_s"] - raw["elapsed_s"]) / 86400.0
        smoothed[label] = counts
    whole = window_counts(polls, len(polls) - 1)
    whole["label"] = "whole run, not like-for-like"
    return {
        "file": name, "sha256": digest, "configured_interval_s": interval_s,
        "raw_cut": raw, "smoothed_cuts": smoothed, "whole_run": whole,
        "raw_cut_neighbourhood_mv": _model_neighbourhood(polls, cuts["raw"]),
    }


def _model_run_two_inputs(polls, idx, report, name, digest):
    win = window_counts(polls, idx)
    return {
        "file": name, "sha256": digest,
        "configured_interval_s": _report_number(report, "cadence", "configured_interval_s"),
        "reference_interval_s": _report_number(
            report, "reference_interval", "reference_interval_s"),
        "firmware_version": _report_value(report, "baseline", "firmware_version"),
        "window": win,
        "nominal_cycles": _report_number(report, "reconciliation", "nominal"),
        "report_max_gap_s": _report_number(report, "cadence", "max_gap_s"),
    }


def _model_warnings(report, inputs, rows, env):
    run1, run2 = inputs["run1"], inputs["run2"]
    verdict = _report_value(report, "verdicts", "continuity")
    out = ["run two continuity verdict: %s (copied from the report)" %
           _report_value(verdict, "status")]
    for check in _report_value(verdict, "checks"):
        if check.get("status") != "PASS":
            out.append("continuity check %s (%s): %s" %
                       (check.get("name"), check.get("status"), check.get("reason")))
    out.append(
        "run two's true cycle count lies between %d observed polls and %.1f nominal "
        "cycles; both are carried in the envelope rather than hidden" %
        (run2["window"]["polls"], run2["nominal_cycles"]))
    out.append("no boot-counter witness exists for either run; cycle counts are "
               "observed polls, not device boots")
    shifts = ", ".join("%s +%d polls (+%.3f d)" % (k, v["extra_polls_vs_raw"], v["extra_days_vs_raw"])
                       for k, v in run1["smoothed_cuts"].items())
    out.append(
        "run one's raw cut is one reading (%d mV) with readings %s around it; "
        "the smoothed cuts move it later by %s" %
        (run1["raw_cut"]["cut_mv"],
         ", ".join(str(m) for m in run1["raw_cut_neighbourhood_mv"]), shifts or "n/a"))
    lo, hi = inputs["observed_gap_range_s"]
    outside = [r["configured_s"] for r in rows if r["outside_observed_range"]]
    out.append(
        "extrapolation: observed gap range is %.1f to %.1f s; intervals outside it: %s" %
        (lo, hi, ", ".join("%d s" % s for s in outside) if outside else "none"))
    out.append("two runs give zero degrees of freedom, so no statistical interval is "
               "reported; the envelope is the uncertainty")
    out.append("production quiet hours were off in run two and are not modelled; field "
               "autonomy is expected to be somewhat longer")
    out.append(
        "%d of %d envelope scenarios have a standing draw not above zero; they are "
        "counted, left out of the minimum and maximum, and the maximum is open "
        "where they exist" % (env["nonpositive_count"], env["scenario_count"]))
    return out


def _model_autonomy_rows(env, intervals_s, overhead_s, gap_range):
    rows = []
    first = None
    for interval in intervals_s:
        cell = env["intervals"][interval]
        days = {n: (cell[n]["days"] if cell[n] else None)
                for n in ("central", "minimum", "maximum")}
        if first is None:
            first = days
        period = interval + overhead_s
        rows.append({
            "configured_s": interval, "period_s": period,
            "central_days": days["central"], "min_days": days["minimum"],
            "max_days": days["maximum"],
            "nonpositive_count": cell["nonpositive_count"],
            "outside_observed_range": not gap_range[0] <= period <= gap_range[1],
            "gain_vs_first_interval_days": {
                "central": _model_diff(days["central"], first["central"]),
                "min": _model_diff(days["minimum"], first["minimum"])},
            "worst_case_data_age_s": period,
        })
    return rows


def _model_diff(value, base):
    return None if value is None or base is None else value - base


def build_battery_model(run1_bytes, run1_name, export_bytes, export_name, report,
                        report_bytes, report_name, run1_interval_s, capacity_mah,
                        intervals_s):
    """Build the two-run model as a plain dict, or raise RunReportError."""
    polls1, cuts1 = _model_run_one(run1_bytes)
    polls2, idx2 = _model_run_two(export_bytes, report)
    run1 = _model_run_one_inputs(polls1, cuts1, run1_name,
                                 hashlib.sha256(run1_bytes).hexdigest(), run1_interval_s)
    run2 = _model_run_two_inputs(polls2, idx2, report, export_name,
                                 hashlib.sha256(export_bytes).hexdigest())
    raw, win = run1["raw_cut"], run2["window"]
    overhead2 = win["mean_gap_s"] - run2["configured_interval_s"]
    overhead1 = raw["mean_gap_s"] - run1_interval_s
    gap_range = (win["mean_gap_s"], raw["mean_gap_s"])
    ratio = ratio_and_ceiling(raw["polls"], raw["elapsed_s"], win["polls"], win["elapsed_s"])
    fit = fit_two_runs(raw["polls"], raw["elapsed_s"], win["polls"], win["elapsed_s"])
    cuts = [("raw", raw["polls"], raw["elapsed_s"])] + [
        (k, v["polls"], v["elapsed_s"]) for k, v in run1["smoothed_cuts"].items()]
    env = build_envelope(
        cuts, [("observed", win["polls"], win["elapsed_s"]),
               ("nominal", run2["nominal_cycles"], win["elapsed_s"])],
        [("run-two", overhead2), ("run-one", overhead1)], intervals_s)
    rows = _model_autonomy_rows(env, intervals_s, overhead2, gap_range)
    inputs = {"run1": run1, "run2": run2,
              "report": {"file": report_name,
                         "sha256": hashlib.sha256(report_bytes).hexdigest()},
              "overhead_s": {"run-two": overhead2, "run-one": overhead1,
                             "label": "measured from the data"},
              "observed_gap_range_s": list(gap_range)}
    return {
        "inputs": inputs,
        "rated_capacity": {"mah": capacity_mah, "label": "rated, not measured"},
        "central_fit": {
            "basis": "raw cut, observed run-two polls, equal wake energy, equal "
                     "usable charge",
            "ratio_s": ratio["ratio_s"], "ceiling_days": ratio["ceiling_days"],
            "wake_mah": fit["wake"] * capacity_mah,
            "standing_ma": fit["standing"] * capacity_mah * 3600.0,
            "note": MODEL_STANDING_NOTE},
        "autonomy": rows, "envelope": env,
        "sweeps": sweep(raw["polls"], raw["elapsed_s"], win["polls"], win["elapsed_s"],
                        overhead2, intervals_s),
        "assumptions": MODEL_ASSUMPTIONS, "does_not_measure": MODEL_DOES_NOT_MEASURE,
        "warnings": _model_warnings(report, inputs, rows, env),
        "owner_choice": MODEL_NOT_A_CHOICE,
    }


def _model_round(value):
    """Copy of value with floats rounded to 4 decimals (serialisation only)."""
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: _model_round(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_model_round(v) for v in value]
    return value


def _days(value):
    return "n/a" if value is None else "%.2f" % value


def _print_model_inputs(model):
    inp = model["inputs"]
    run1, run2, raw, win = inp["run1"], inp["run2"], inp["run1"]["raw_cut"], inp["run2"]["window"]
    print("Inputs (like-for-like, both runs to the first reading at or below %d mV)" %
          MODEL_CUT_MV)
    for label, item in (("run one log", run1), ("run two export", run2),
                        ("run two report", inp["report"])):
        print("  %s: %s sha256=%s" % (label, item["file"], item["sha256"]))
    print("  run one (configured %d s): %d polls, %.0f s elapsed, mean gap %.1f s, "
          "cut at %s (%d mV)" % (run1["configured_interval_s"], raw["polls"],
                                 raw["elapsed_s"], raw["mean_gap_s"], raw["cut_ts"],
                                 raw["cut_mv"]))
    print("  run one readings around the cut (mV): %s" %
          ", ".join(str(m) for m in run1["raw_cut_neighbourhood_mv"]))
    for label, cut in run1["smoothed_cuts"].items():
        print("  run one smoothed cut %s (sensitivity): %d polls, %.0f s elapsed "
              "(+%d polls, +%.3f d versus raw)" % (
                  label, cut["polls"], cut["elapsed_s"], cut["extra_polls_vs_raw"],
                  cut["extra_days_vs_raw"]))
    whole = run1["whole_run"]
    print("  run one %s: %d polls, %.0f s elapsed, last reading %d mV" %
          (whole["label"], whole["polls"], whole["elapsed_s"], whole["cut_mv"]))
    print("  run two (configured %d s, reference %d s, firmware %s): %d polls, %.0f s "
          "elapsed, mean gap %.1f s, cut at %s (%d mV); nominal cycles %.1f" % (
              run2["configured_interval_s"], run2["reference_interval_s"],
              run2["firmware_version"], win["polls"], win["elapsed_s"], win["mean_gap_s"],
              win["cut_ts"], win["cut_mv"], run2["nominal_cycles"]))
    print("  awake overhead, measured from the data: run two %.1f s, run one %.1f s" %
          (inp["overhead_s"]["run-two"], inp["overhead_s"]["run-one"]))
    print("  observed gap range: %.1f to %.1f s" % tuple(inp["observed_gap_range_s"]))
    print("  capacity: %d mAh (%s)" % (model["rated_capacity"]["mah"],
                                      model["rated_capacity"]["label"]))


def _print_model_tables(model):
    fit = model["central_fit"]
    print("\nCentral fit (%s)" % fit["basis"])
    print("  wake-to-standing ratio: %.1f s; autonomy ceiling: %.2f d" %
          (fit["ratio_s"], fit["ceiling_days"]))
    print("  wake energy: %.4f mAh per wake; standing: %.3f mA (derived, capacity %s)" %
          (fit["wake_mah"], fit["standing_ma"], model["rated_capacity"]["label"]))
    print("  " + fit["note"])
    print("\nAutonomy to the BATTERY EMPTY park")
    print("  interval(s)  period(s)  central(d)  min(d)  max(d)  gain-vs-first(d)  "
          "data-age(s)  outside-observed-range")
    for r in model["autonomy"]:
        print("  %-11d  %9.1f  %10s  %6s  %6s  %16s  %11.1f  %s" % (
            r["configured_s"], r["period_s"], _days(r["central_days"]),
            _days(r["min_days"]), _days(r["max_days"]),
            _days(r["gain_vs_first_interval_days"]["central"]),
            r["worst_case_data_age_s"], "yes" if r["outside_observed_range"] else "no"))
    print("\nSensitivities (raw cut, observed run-two polls)")
    for name, key in (("wake-energy ratio k", "k_sweep"), ("usable-charge ratio d", "d_sweep")):
        print("  %s:" % name)
        for r in model["sweeps"][key]:
            cells = "  ".join("%ds=%s" % (i, _days(v)) for i, v in r["days"].items())
            print("    k=%.2f d=%+.2f ceiling %s d  %s" %
                  (r["k"], r["d"], _days(r["ceiling_days"]), cells))


def print_battery_model(model):
    _print_model_inputs(model)
    _print_model_tables(model)
    print("\nAssumptions")
    for text in model["assumptions"]:
        print("  - " + text)
    print("\nUncertainty")
    env = model["envelope"]
    print("  envelope: %d scenarios (run-one cut x run-two cycles x k x d x overhead); "
          "%d with standing draw not above zero" %
          (env["scenario_count"], env["nonpositive_count"]))
    for interval, cell in env["intervals"].items():
        for name in ("minimum", "maximum"):
            if cell[name]:
                print("  %s at %d s: %s d (%s)" % (name, interval, _days(cell[name]["days"]),
                                                  ", ".join("%s=%s" % kv for kv in
                                                            cell[name]["scenario"].items())))
    for text in model["warnings"]:
        print("  ! " + text)
    print("\nWhat this model does not measure")
    for text in model["does_not_measure"]:
        print("  - " + text)
    print("\n" + model["owner_choice"])


def _parse_model_intervals(text):
    out = []
    for part in text.split(","):
        part = part.strip()
        if not re.fullmatch(r"[0-9]+", part) or int(part) < 1:
            raise RunReportError(
                "--intervals must be positive whole seconds separated by commas, got %r" %
                text)
        out.append(int(part))
    if len(set(out)) != len(out):
        raise RunReportError("--intervals lists a value twice: %r" % text)
    return out


def _read_bytes(path, what):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError as exc:
        raise RunReportError("cannot read %s: %s" % (what, exc))


def cmd_battery_model(args):
    """Print the two-run model and write --out only on success. Exit 0, or 2
    when the inputs are refused.
    """
    try:
        intervals = _parse_model_intervals(args.intervals)
        if args.capacity_mah < 1 or args.run1_interval_s < 1:
            raise RunReportError("--capacity-mah and --run1-interval-s must be at least 1")
        run1_bytes = _read_bytes(args.run1_log, "run one log")
        export_bytes = _read_bytes(args.run2_export, "run two export")
        report_bytes = _read_bytes(args.run2_report, "run two report")
        try:
            report = json.loads(report_bytes.decode("utf-8"))
        except ValueError as exc:
            raise RunReportError("run two report is not valid JSON: %s" % exc)
        if not isinstance(report, dict):
            raise RunReportError("run two report is not a JSON object")
        model = build_battery_model(
            run1_bytes, os.path.basename(args.run1_log), export_bytes,
            os.path.basename(args.run2_export), report, report_bytes,
            os.path.basename(args.run2_report), args.run1_interval_s,
            args.capacity_mah, intervals)
        text = json.dumps(_model_round(model), sort_keys=True, indent=2) + "\n"
        if args.out:
            with open(args.out, "w") as fh:
                fh.write(text)
    except (RunReportError, OSError) as exc:
        sys.stderr.write("battery-model: refused: %s\n" % exc)
        return 2
    print_battery_model(model)
    return 0


# --- sleep-trend ------------------------------------------------------------
#
# Average current from the voltage fall of a long-interval run. The rated
# capacity and the repository discharge curve are ratings, not measurements,
# so the result is an estimate with stated biases, never a measured current.

TREND_IGNORE_HOURS = 24.0  # settling after a full charge (rest-voltage creep)
TREND_EDGE_HOURS = 12.0  # width of each end-point window, hours
TREND_MIN_SPAN_HOURS = 48.0  # least span left after the ignore cut, hours
TREND_MIN_POLLS = 5  # least non-quiet polls inside each end-point window
# The owner's production quiet window, set here rather than read from the
# policy module's code default (23:00 to 07:00).
TREND_QUIET_START = "23:30"
TREND_QUIET_END = "06:00"
TREND_ALLOWANCE_HOURS = 4320.0  # 180 days
TREND_SENSITIVITY_MV = 10  # end-point error used for the sensitivity figure
# Above this the curve is not calibrated against a discharge: the segment between
# its 4000 and 4112 mV knots was never measured on a falling pack.
TREND_CURVE_LIMIT_MV = 4000

_DEVICE_POLICY = []


def _device_policy():
    """The stdlib-only server/device_policy.py, loaded by file path and
    cached, so this script stays standalone.
    """
    if not _DEVICE_POLICY:
        import importlib.util
        path = os.path.join(os.path.dirname(HERE), "server", "device_policy.py")
        spec = importlib.util.spec_from_file_location("skypane_device_policy", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except (OSError, ImportError) as exc:
            raise RunReportError("cannot load server/device_policy.py: %s" % exc)
        _DEVICE_POLICY.append(module)
    return _DEVICE_POLICY[0]


def check_trend_quiet_window(start, end):
    """Return (start, end) when both are HH:MM, else raise RunReportError."""
    pattern = _device_policy().HHMM_RE
    for label, value in (("--quiet-start", start), ("--quiet-end", end)):
        if not isinstance(value, str) or not pattern.match(value):
            raise RunReportError("%s must be HH:MM (24 h), got %r" % (label, value))
    return start, end


def is_trend_quiet(ts, quiet_window):
    """True when the aware timestamp falls inside the daily Europe/Paris
    [start, end) quiet window; always False when quiet_window is None.
    """
    if quiet_window is None:
        return False
    policy = _device_policy()
    return policy.seconds_until_quiet_hours_end(ts, quiet_window[0], quiet_window[1]) is not None


def _median_point(polls):
    """(median mV, median timestamp, count) of a non-empty poll list."""
    mv = statistics.median(p.mv for p in polls)
    epoch = statistics.median(p.ts.timestamp() for p in polls)
    return mv, datetime.datetime.fromtimestamp(epoch, tz=datetime.timezone.utc), len(polls)


def select_trend_endpoints(polls, ignore_hours=TREND_IGNORE_HOURS,
                           edge_hours=TREND_EDGE_HOURS,
                           quiet_window=(TREND_QUIET_START, TREND_QUIET_END)):
    """Cut the first `ignore_hours` after the first poll, then return the
    median millivolts, median timestamp and poll count over the first and
    last `edge_hours` of the remaining non-quiet polls, plus the share of
    the remaining polls that fall in quiet hours. Raises RunReportError
    when the data cannot support an estimate.
    """
    if len(polls) < 2:
        raise RunReportError("export has fewer than two usable rows")
    cut = polls[0].ts + datetime.timedelta(hours=ignore_hours)
    kept = [p for p in polls if p.ts >= cut]
    span_h = (kept[-1].ts - kept[0].ts).total_seconds() / 3600.0 if kept else 0.0
    if span_h < TREND_MIN_SPAN_HOURS:
        raise RunReportError(
            "only %.1f h remain after the first %g h are ignored; at least %g h "
            "are needed" % (span_h, ignore_hours, TREND_MIN_SPAN_HOURS))
    edge = datetime.timedelta(hours=edge_hours)
    quiet_count = sum(1 for p in kept if is_trend_quiet(p.ts, quiet_window))
    usable = [p for p in kept if not is_trend_quiet(p.ts, quiet_window)]
    windows = {
        "first": [p for p in usable if p.ts < kept[0].ts + edge],
        "last": [p for p in usable if p.ts > kept[-1].ts - edge],
    }
    out = {"cut": cut, "polls_after_cut": len(kept), "span_hours": span_h,
           "quiet_share": quiet_count / len(kept) if quiet_window else 0.0}
    for name, chosen in windows.items():
        if len(chosen) < TREND_MIN_POLLS:
            raise RunReportError(
                "only %d non-quiet poll(s) in the %s %g h window; at least %d are "
                "needed" % (len(chosen), name, edge_hours, TREND_MIN_POLLS))
        mv, ts, count = _median_point(chosen)
        out[name] = {"mv": mv, "ts": ts, "polls": count}
    return out


def _trend_fraction(mv):
    value = _device_policy().battery_fraction(mv)
    if value is None:
        raise RunReportError("millivolt reading %r is not usable" % (mv,))
    return value


def estimate_average_current_ma(polls, capacity_mah, ignore_hours=TREND_IGNORE_HOURS,
                                edge_hours=TREND_EDGE_HOURS,
                                quiet_window=(TREND_QUIET_START, TREND_QUIET_END)):
    """Average current in mA from the fall of the curve fraction between two
    median end points: fraction fall x rated capacity (mAh) / elapsed hours.
    Raises RunReportError when no positive fall can be resolved.
    """
    if capacity_mah < 1:
        raise RunReportError("--capacity-mah must be at least 1")
    ends = select_trend_endpoints(polls, ignore_hours, edge_hours, quiet_window)
    f_first = _trend_fraction(ends["first"]["mv"])
    f_last = _trend_fraction(ends["last"]["mv"])
    elapsed_h = (ends["last"]["ts"] - ends["first"]["ts"]).total_seconds() / 3600.0
    if f_first - f_last <= 0 or elapsed_h <= 0:
        raise RunReportError(
            "the voltage fall between the two end points is zero or negative "
            "(%.0f mV to %.0f mV), below what the voltage can resolve here; no "
            "current is claimed" % (ends["first"]["mv"], ends["last"]["mv"]))
    charge_mah = (f_first - f_last) * capacity_mah
    policy = _device_policy()
    sensitivity = {}
    for name in ("first", "last"):
        mv = ends[name]["mv"]
        step = policy.battery_fraction(mv + TREND_SENSITIVITY_MV) - _trend_fraction(mv)
        sensitivity[name] = step * capacity_mah / elapsed_h
    ends.update({
        "average_ma": charge_mah / elapsed_h,
        "charge_mah": charge_mah,
        "elapsed_hours": elapsed_h,
        "fraction": {"first": f_first, "last": f_last},
        "capacity_mah": capacity_mah,
        "sensitivity_ma_per_10mv": sensitivity,
    })
    return ends


def _json_number(source, label, *path):
    value = source
    for key in path:
        value = value.get(key) if isinstance(value, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise RunReportError("%s is missing %s" % (label, ".".join(path)))
    return float(value)


def trend_hypotheses(model_json, report_json, interval_s, capacity_mah):
    """Currents in mA at `interval_s` implied by the committed analysis:
    favourable = energy per cycle x cycles per hour (no standing draw),
    central = standing draw + wake energy x cycles per hour; allowance is
    the average that empties the rated pack in 180 days.
    """
    if interval_s < 1 or capacity_mah < 1:
        raise RunReportError("--interval-s and --capacity-mah must be at least 1")
    cycles_per_hour = 3600.0 / interval_s
    per_cycle = _json_number(report_json, "run two report", "energy_normal_window",
                             "mah_per_cycle")
    standing = _json_number(model_json, "battery model", "central_fit", "standing_ma")
    wake = _json_number(model_json, "battery model", "central_fit", "wake_mah")
    return {
        "favourable_ma": per_cycle * cycles_per_hour,
        "central_ma": standing + wake * cycles_per_hour,
        "allowance_ma": capacity_mah / TREND_ALLOWANCE_HOURS,
        "interval_s": interval_s,
    }


def classify_current_band(estimate, allowance, favourable, central):
    """Return (band key, sentence). Strict comparison with no tolerance; an
    estimate equal to a reference value falls in the lower band.
    """
    refs = "%.2f mA (180-day allowance), %.2f mA (favourable) and %.2f mA (central)" % (
        allowance, favourable, central)
    if not allowance < favourable < central:
        return "not_applicable", (
            "The bands are undefined because the 180-day allowance, the favourable "
            "and the central hypotheses are not in increasing order: %s." % refs)
    if estimate <= allowance:
        return "at_or_below_allowance", (
            "The estimate %.2f mA is at or below the %.2f mA 180-day allowance." %
            (estimate, allowance))
    if estimate <= favourable:
        return "between_allowance_and_favourable", (
            "The estimate %.2f mA lies between the %.2f mA 180-day allowance and the "
            "%.2f mA favourable hypothesis." % (estimate, allowance, favourable))
    if estimate <= central:
        return "between_favourable_and_central", (
            "The estimate %.2f mA lies between the %.2f mA favourable hypothesis and "
            "the %.2f mA central hypothesis." % (estimate, favourable, central))
    return "above_central", (
        "The estimate %.2f mA is above the %.2f mA central hypothesis." %
        (estimate, central))


TREND_DOES_NOT_MEASURE = [
    "Rest-voltage creep after a full charge: the voltage keeps settling for "
    "days, which lowers the apparent draw early in the run.",
    "The curve shape and the 3000 or 10000 mAh figure are ratings; a real pack "
    "differs and the voltage-to-charge mapping is not a measurement.",
    "1 mV quantisation of the reading and the sensitivity above: a few mV of "
    "end-point error moves the estimate by the amounts printed.",
    "Quiet-hours wakes are longer, so the field average over a day is below a "
    "daytime-rate hypothesis; the end points leave quiet-hours polls out.",
    "The figure is an average over the window, not the instantaneous sleep current.",
    "It cannot separate the standing draw from the wake energy at a single interval.",
    "Above 4000 mV the curve is not calibrated against a discharge; an end point "
    "there gives no band, and the estimate is printed as unreliable.",
]


def trend_curve_calibrated(est):
    """False when either end-point median lies above the top-of-curve limit."""
    return max(est["first"]["mv"], est["last"]["mv"]) <= TREND_CURVE_LIMIT_MV


def uncalibrated_band_sentence(est):
    return (
        "The curve is not calibrated at this voltage (end points %.0f mV and %.0f mV; "
        "limit %d mV), so no band and no finding letter can be drawn from the %.2f mA "
        "estimate." % (est["first"]["mv"], est["last"]["mv"], TREND_CURVE_LIMIT_MV,
                       est["average_ma"]))


def _trend_start_cut(polls, start_utc):
    """(polls at or after start_utc, number dropped)."""
    if start_utc is None:
        return polls, 0
    kept = [p for p in polls if p.ts >= start_utc]
    return kept, len(polls) - len(kept)


def build_sleep_trend_report(raw, params, model_json, report_json):
    """Estimate, hypotheses and band for an export's bytes. `params` carries
    capacity_mah, interval_s, ignore_hours, edge_hours, quiet_window (or
    None) and start_utc (aware datetime or None).
    """
    polls, dropped = _trend_start_cut(_rows_to_ordered_polls(raw), params["start_utc"])
    est = estimate_average_current_ma(
        polls, params["capacity_mah"], params["ignore_hours"], params["edge_hours"],
        params["quiet_window"])
    hyp = trend_hypotheses(model_json, report_json, params["interval_s"],
                           params["capacity_mah"])
    est["curve_calibrated"] = trend_curve_calibrated(est)
    if est["curve_calibrated"]:
        band, sentence = classify_current_band(
            est["average_ma"], hyp["allowance_ma"], hyp["favourable_ma"], hyp["central_ma"])
    else:
        band, sentence = "not_applicable", uncalibrated_band_sentence(est)
    for name in ("first", "last"):
        est[name]["ts"] = est[name]["ts"].isoformat()
    est["cut"] = est["cut"].isoformat()
    return {
        "export_sha256": hashlib.sha256(raw).hexdigest(),
        "capacity_mah": params["capacity_mah"],
        "capacity_basis": "rated, not measured",
        "interval_s": params["interval_s"],
        "ignore_hours": params["ignore_hours"],
        "edge_hours": params["edge_hours"],
        "quiet_window": list(params["quiet_window"]) if params["quiet_window"] else None,
        "start_utc": params["start_utc"].isoformat() if params["start_utc"] else None,
        "rows_dropped_before_start": dropped,
        "estimate": est,
        "hypotheses": hyp,
        "band": band,
        "band_sentence": sentence,
        "does_not_measure": TREND_DOES_NOT_MEASURE,
    }


def print_sleep_trend(report):
    est, hyp = report["estimate"], report["hypotheses"]
    print("sleep-trend: average current from the battery-voltage fall")
    print("export sha256: %s" % report["export_sha256"])
    print("capacity: %d mAh (rated, not measured)" % report["capacity_mah"])
    print("interval: %d s" % report["interval_s"])
    if report["start_utc"]:
        print("start cut: %d rows before %s dropped" % (
            report["rows_dropped_before_start"], report["start_utc"]))
    print("rule: the first %g h after the first kept poll are ignored; end points are "
          "medians over %g h" % (report["ignore_hours"], report["edge_hours"]))
    if report["quiet_window"]:
        print("quiet hours: %s-%s Europe/Paris left out of the end points "
              "(%.0f%% of polls after the cut)" % (
                  report["quiet_window"][0], report["quiet_window"][1],
                  100 * est["quiet_share"]))
    else:
        print("quiet hours: off (every poll can enter the end points)")
    for name, label in (("first", "start"), ("last", "end")):
        point = est[name]
        print("%s end point: median %.1f mV at %s (%d polls, %.1f%% on the curve)" % (
            label, point["mv"], point["ts"], point["polls"],
            100 * est["fraction"][name]))
    print("elapsed between end points: %.1f h" % est["elapsed_hours"])
    note = "" if est["curve_calibrated"] else (
        " (unreliable: the curve is not calibrated above %d mV)" % TREND_CURVE_LIMIT_MV)
    print("charge drawn: %.1f mAh (curve fraction fall x rated capacity)%s" %
          (est["charge_mah"], note))
    print("average current: %.2f mA%s" % (est["average_ma"], note))
    print("sensitivity: %.2f mA per 10 mV of error at the start end point, "
          "%.2f mA at the end one" % (
              est["sensitivity_ma_per_10mv"]["first"],
              est["sensitivity_ma_per_10mv"]["last"]))
    print("\nReference values at %d s:" % hyp["interval_s"])
    print("  favourable hypothesis: %.2f mA" % hyp["favourable_ma"])
    print("  central hypothesis:    %.2f mA" % hyp["central_ma"])
    print("  180-day allowance for %d mAh (rated): %.2f mA" % (
        report["capacity_mah"], hyp["allowance_ma"]))
    print("\nband: %s" % report["band"])
    print(report["band_sentence"])
    print("\nWhat this estimate does not measure:")
    for text in report["does_not_measure"]:
        print("  - " + text)


def _sleep_trend_params(args):
    quiet = None
    if args.no_quiet_hours:
        if args.quiet_start is not None or args.quiet_end is not None:
            raise RunReportError("--no-quiet-hours cannot be combined with "
                                 "--quiet-start or --quiet-end")
    else:
        quiet = check_trend_quiet_window(args.quiet_start or TREND_QUIET_START,
                                         args.quiet_end or TREND_QUIET_END)
    start = _aware_timestamp(args.start_utc, "--start-utc") if args.start_utc else None
    if args.ignore_hours < 0 or args.edge_hours <= 0:
        raise RunReportError("--ignore-hours must be at least 0 and --edge-hours above 0")
    return {"capacity_mah": args.capacity_mah, "interval_s": args.interval_s,
            "ignore_hours": args.ignore_hours, "edge_hours": args.edge_hours,
            "quiet_window": quiet, "start_utc": start}


def _read_json_object(path, what):
    try:
        value = json.loads(_read_bytes(path, what).decode("utf-8"))
    except ValueError as exc:
        raise RunReportError("%s is not valid JSON: %s" % (what, exc))
    if not isinstance(value, dict):
        raise RunReportError("%s is not a JSON object" % what)
    return value


def cmd_sleep_trend(args):
    """Print the voltage-trend current estimate; write --out only on success.
    Exit 0, or 2 when the input is refused. Never modifies its input.
    """
    try:
        params = _sleep_trend_params(args)
        if args.rows:
            raw = _read_bytes(args.rows, "export")
        else:
            raw = sys.stdin.buffer.read()
        report = build_sleep_trend_report(
            raw, params, _read_json_object(args.model, "battery model"),
            _read_json_object(args.run2_report, "run two report"))
        if args.out:
            text = json.dumps(_model_round(report), sort_keys=True, indent=2) + "\n"
            with open(args.out, "w") as fh:
                fh.write(text)
    except (RunReportError, OSError) as exc:
        sys.stderr.write("sleep-trend: refused: %s\n" % exc)
        return 2
    print_sleep_trend(report)
    return 0


def _gaps_params(args):
    quiet = None
    if args.no_quiet_hours:
        if args.quiet_start is not None or args.quiet_end is not None:
            raise RunReportError("--no-quiet-hours cannot be combined with "
                                 "--quiet-start or --quiet-end")
    else:
        quiet = check_trend_quiet_window(args.quiet_start or TREND_QUIET_START,
                                         args.quiet_end or TREND_QUIET_END)
    if args.expect_s <= 0:
        raise RunReportError("--expect-s must be above 0")
    if args.skip_first_gaps < 0:
        raise RunReportError("--skip-first-gaps must be at least 0")
    lower = _aware_timestamp(args.from_utc, "--from") if args.from_utc else None
    upper = _aware_timestamp(args.to_utc, "--to") if args.to_utc else None
    return {"expect_s": args.expect_s, "quiet_window": quiet,
            "skip_first": args.skip_first_gaps, "from": lower, "to": upper}


def split_checkin_gaps(polls, quiet_window, skip_first):
    """Return (judged, quiet, skipped) gap lists in seconds for chronological
    `polls`. A gap is quiet when its start poll is inside the quiet window;
    quiet gaps are set aside first, then the first `skip_first` of the rest.
    """
    judged, quiet = [], []
    for a, b in zip(polls, polls[1:]):
        gap = (b.ts - a.ts).total_seconds()
        (quiet if is_trend_quiet(a.ts, quiet_window) else judged).append(gap)
    if skip_first > len(judged):
        raise RunReportError("--skip-first-gaps %d is more than the %d gap(s) "
                             "left after quiet hours" % (skip_first, len(judged)))
    return judged[skip_first:], quiet, judged[:skip_first]


def gap_gate_stats(judged, expect_s):
    """The stats the continuity gates read, from judged gaps in seconds, with
    the definitions compute_battery_stats uses.
    """
    total = sum(judged)
    if total <= 0:
        raise RunReportError("judged gaps add up to zero seconds")
    nominal = total / expect_s
    return {"observed": len(judged), "nominal": nominal,
            "coverage": len(judged) / nominal,
            "max_gap": max(judged) / expect_s, "span_days": total / 86400.0,
            "span_s": total}


def build_checkin_gaps_report(raw, params):
    """Judge the check-in cadence of a window of an export against the
    expected interval, with the run-report continuity gates read from
    RUN_THRESHOLDS at call time.
    """
    polls = _rows_to_ordered_polls(raw)
    if params["from"] is not None:
        polls = [p for p in polls if p.ts >= params["from"]]
    if params["to"] is not None:
        polls = [p for p in polls if p.ts <= params["to"]]
    if len(polls) < 2:
        raise RunReportError("the window holds %d row(s), need at least 2" % len(polls))
    judged, quiet, skipped = split_checkin_gaps(
        polls, params["quiet_window"], params["skip_first"])
    if len(judged) < 2:
        raise RunReportError("%d judged gap(s) left, need at least 2" % len(judged))
    expect = params["expect_s"]
    stats = gap_gate_stats(judged, expect)
    th = RUN_THRESHOLDS
    basis = " (judged gaps only)"
    results = [check_coverage(stats, th["min_coverage"], basis),
               check_max_gap(stats, th["max_gap_intervals"], basis)]
    median = statistics.median(judged)
    return {
        "expect_s": expect, "window_start": polls[0].ts.isoformat(),
        "window_end": polls[-1].ts.isoformat(), "rows": len(polls),
        "gaps_judged": len(judged), "quiet_window": params["quiet_window"],
        "quiet_gaps": quiet, "skipped_gaps": skipped,
        "min_gap_s": min(judged), "median_gap_s": median, "max_gap_s": max(judged),
        "median_ratio": median / expect,
        "share_within": sum(1 for g in judged if expect <= g <= 1.5 * expect) / len(judged),
        "gaps_above_limit": sum(1 for g in judged if g > th["max_gap_intervals"] * expect),
        "limit_intervals": th["max_gap_intervals"],
        "coverage": stats["coverage"], "max_gap_intervals": stats["max_gap"],
        "gates": [{"name": r.name, "status": r.status, "reason": r.reason}
                  for r in results],
        "verdict": "PASS" if all(r.status == "PASS" for r in results) else "FAIL",
        "results": results,
    }


def print_checkin_gaps(rep):
    print("checkin-gaps: check-in cadence against an expected interval")
    print("window: %s to %s (%d rows)" % (rep["window_start"], rep["window_end"], rep["rows"]))
    print("expected interval: %d s" % rep["expect_s"])
    if rep["quiet_window"]:
        print("quiet hours: %s-%s Europe/Paris" % tuple(rep["quiet_window"]))
        print("quiet gaps set aside: %d" % len(rep["quiet_gaps"]))
        for gap in rep["quiet_gaps"]:
            print("  quiet gap: %g s" % gap)
    else:
        print("quiet hours: off, no gap set aside")
    if rep["skipped_gaps"]:
        print("first gap(s) set aside: " + ", ".join("%g" % g for g in rep["skipped_gaps"]))
    print("gaps: %d judged (coverage and largest gap describe the judged gaps only)" %
          rep["gaps_judged"])
    print("min / median / max gap: %g / %g / %g s" % (
        rep["min_gap_s"], rep["median_gap_s"], rep["max_gap_s"]))
    print("median gap vs expected: %g s, %.3f x expected (information only)" % (
        rep["median_gap_s"], rep["median_ratio"]))
    print("gaps within expected to 1.5 x expected: %.1f%%" % (100 * rep["share_within"]))
    print("gaps above %g x expected: %d" % (rep["limit_intervals"], rep["gaps_above_limit"]))
    for result in rep["results"]:
        print(result.line())
    print("cadence verdict: %s" % rep["verdict"])


def cmd_checkin_gaps(args):
    """Print the check-in cadence verdict; exit 0 PASS, 1 FAIL, 2 refused.
    Never modifies its input; --out is written only on a non-refused run.
    """
    try:
        params = _gaps_params(args)
        raw = _read_bytes(args.rows, "export") if args.rows else sys.stdin.buffer.read()
        rep = build_checkin_gaps_report(raw, params)
        if args.out:
            body = {k: v for k, v in rep.items() if k != "results"}
            with open(args.out, "w") as fh:
                fh.write(json.dumps(body, sort_keys=True, indent=2) + "\n")
    except (RunReportError, OSError) as exc:
        sys.stderr.write("checkin-gaps: refused: %s\n" % exc)
        return 2
    print_checkin_gaps(rep)
    return 0 if rep["verdict"] == "PASS" else 1


# --- CLI ------------------------------------------------------------------


def _add_sleep_trend_parser(sub):
    st = sub.add_parser(
        "sleep-trend",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        help="estimate the average current from the voltage fall of a "
             "long-interval export (read-only)",
        description="Estimate the frame's average current from the battery-voltage "
                    "fall in an owner export. The capacity and the discharge curve "
                    "are ratings, not measurements.",
        epilog="The printed band key is one of: at_or_below_allowance, "
               "between_allowance_and_favourable, between_favourable_and_central, "
               "above_central, not_applicable (also printed when an end point is above "
               "4000 mV, where the curve is not calibrated). The key only places the estimate "
               "against the three reference values printed with it.")
    st.add_argument("rows", nargs="?", default=None,
        help="JSON-Lines export; reads stdin when omitted")
    st.add_argument("--capacity-mah", type=int, required=True,
        help="the pack's rated capacity in mAh (printed as rated, not measured)")
    st.add_argument("--interval-s", type=int, required=True,
        help="the configured wake interval in seconds")
    st.add_argument("--ignore-hours", type=float, default=TREND_IGNORE_HOURS,
        help="hours ignored after the first kept poll (default: %(default)g)")
    st.add_argument("--edge-hours", type=float, default=TREND_EDGE_HOURS,
        help="width of each end-point window in hours (default: %(default)g)")
    st.add_argument("--quiet-start", default=None,
        help="quiet-hours start, HH:MM Paris time (default: %s)" % TREND_QUIET_START)
    st.add_argument("--quiet-end", default=None,
        help="quiet-hours end, HH:MM Paris time (default: %s)" % TREND_QUIET_END)
    st.add_argument("--no-quiet-hours", action="store_true",
        help="do not leave quiet-hours polls out of the end points")
    st.add_argument("--start-utc", default=None,
        help="drop rows before this ISO-8601 instant (for a window broken by charging)")
    st.add_argument("--model", default=os.path.join(HERE, "logs", "battery-model.json"),
        help="battery model JSON (default: %(default)s)")
    st.add_argument("--run2-report", default=os.path.join(HERE, "logs", "battery-run2-report.json"),
        help="run two report JSON (default: %(default)s)")
    st.add_argument("--out", default=None,
        help="write the JSON report here (only on a non-refused run)")


def _add_checkin_gaps_parser(sub):
    cg = sub.add_parser(
        "checkin-gaps",
        help="judge the check-in cadence of an export window against an "
             "expected interval (read-only)",
        description="Measure the gaps between consecutive check-ins in an owner "
                    "export and judge them with the run-report continuity gates "
                    "(thresholds read from RUN_THRESHOLDS). Gaps that start in "
                    "quiet hours are listed separately and not judged.")
    cg.add_argument("rows", nargs="?", default=None,
        help="JSON-Lines export; reads stdin when omitted")
    cg.add_argument("--expect-s", type=int, required=True,
        help="the interval the frame is expected to keep, in seconds")
    cg.add_argument("--from", dest="from_utc", default=None,
        help="keep rows at or after this ISO-8601 instant")
    cg.add_argument("--to", dest="to_utc", default=None,
        help="keep rows at or before this ISO-8601 instant")
    cg.add_argument("--quiet-start", default=None,
        help="quiet-hours start, HH:MM Paris time (default: %s)" % TREND_QUIET_START)
    cg.add_argument("--quiet-end", default=None,
        help="quiet-hours end, HH:MM Paris time (default: %s)" % TREND_QUIET_END)
    cg.add_argument("--no-quiet-hours", action="store_true",
        help="judge every gap in the window")
    cg.add_argument("--skip-first-gaps", type=int, default=0,
        help="set aside the first N judged gaps and print them (default: %(default)d)")
    cg.add_argument("--out", default=None,
        help="write the JSON report here (only on a non-refused run)")


def _add_run_report_parsers(sub):
    rr = sub.add_parser("run-report",
        help="turn raw device_health JSON-Lines rows plus a params file "
             "into a report with separate continuity, voltage-validity "
             "and baseline verdicts")
    rr.add_argument("rows", nargs="?", default=None,
        help="JSON-Lines rows file; reads stdin when omitted")
    rr.add_argument("--params", required=True,
        help="owner-supplied params JSON (see run2-params.example.json)")
    rr.add_argument("--out", default=None,
        help="write the JSON report here (only on a non-refused run)")

    ri = sub.add_parser("reference-interval",
        help="compute the proposed continuity reference interval from the "
             "first 48 hours of a raw device_health export")
    ri.add_argument("rows", nargs="?", default=None,
        help="JSON-Lines rows file; reads stdin when omitted")
    ri.add_argument("--interval-s", type=int, required=True,
        help="the configured wake interval in seconds (gaps above 3x it "
             "are excluded)")


def _add_battery_model_parser(sub):
    bm = sub.add_parser("battery-model",
        help="reproduce the two-run battery model from the run-one log, the "
             "run-two export and the run-two report")
    bm.add_argument("run1_log",
        help="run-one server log (bracketed timestamps, X-Battery-Mv)")
    bm.add_argument("--run2-export", required=True,
        help="run-two JSON-Lines export")
    bm.add_argument("--run2-report", required=True,
        help="run-two report written by run-report")
    bm.add_argument("--run1-interval-s", type=int, default=300,
        help="run one's configured interval in seconds (default: 300)")
    bm.add_argument("--capacity-mah", type=int, required=True,
        help="the pack's rated capacity in mAh (printed as rated, not measured)")
    bm.add_argument("--intervals", default=",".join(str(i) for i in MODEL_INTERVALS_S),
        help="comma-separated configured intervals in seconds "
             "(default: %(default)s)")
    bm.add_argument("--out", default=None,
        help="write the JSON model here (only on a non-refused run)")


def build_parser():
    p = argparse.ArgumentParser(
        prog="logtools.py",
        description="Stdlib-only timestamper and backoff-sequence checker "
                     "for SkyPane captured serial logs.")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("stamp",
        help="prefix stdin lines with a wall-clock ISO-8601 timestamp, flushed per line")

    fj = sub.add_parser("from-journal",
        help="convert journalctl -o short-iso lines into the bracketed "
             "[ISO-8601] shape check-battery parses")
    fj.add_argument("logs", nargs="*",
        help="log file path(s), read and concatenated in the order given; "
             "reads stdin when none are given")

    fhd = sub.add_parser("from-history-db",
        help="convert JSON-Lines device_health rows into the bracketed "
             "[ISO-8601] shape check-battery parses")
    fhd.add_argument("logs", nargs="*",
        help="log file path(s), read and concatenated in the order given; "
             "reads stdin when none are given")

    cb = sub.add_parser("check-backoff",
        help="check captured log(s) for a real exponential backoff curve")
    cb.add_argument("logs", nargs="+",
        help="log file path(s), read and concatenated in the order given")
    cb.add_argument("--min-steps", type=int, default=5,
        help="minimum number of failed polls required (default: 5)")
    cb.add_argument("--tolerance", type=float, default=15,
        help="wall-clock tolerance as a percentage (default: 15)")
    cb.add_argument("--expect-persist", action="store_true",
        help="require the counter to survive a power-on wake, non-zero")
    cb.add_argument("--expect-reset", action="store_true",
        help="require a success to reset the counter back to 0 / 300s")

    bat = sub.add_parser("check-battery",
        help="check captured server stdout - stamped locally or converted "
             "from journald via from-journal - for a valid unattended "
             "battery discharge run and compute the D-07 mAh/cycle figure")
    bat.add_argument("logs", nargs="+",
        help="log file path(s), read and concatenated in the order given")
    bat.add_argument("--capacity-mah", type=int, required=True,
        help="the pack's rated capacity in mAh")
    bat.add_argument("--interval-s", type=int, default=300,
        help="the server's configured sleep value in seconds (default: 300)")
    bat.add_argument("--min-days", type=float, default=1,
        help="minimum run span in days required (default: 1)")
    bat.add_argument("--min-coverage", type=float, default=0.95,
        help="minimum observed/nominal poll coverage required (default: 0.95)")
    bat.add_argument("--max-gap-intervals", type=float, default=3,
        help="maximum allowed gap between consecutive polls, in "
             "intervals (default: 3)")
    bat.add_argument("--min-mv-drop", type=int, default=100,
        help="minimum millivolt drop between opening and closing "
             "windows required (default: 100)")
    bat.add_argument("--cutoff-mv", type=int, default=3400,
        help="millivolt value at or below which the pack is considered "
             "depleted (default: 3400)")
    bat.add_argument("--boot-start", type=int, default=None,
        help="device NVS boot counter read before the run started")
    bat.add_argument("--boot-end", type=int, default=None,
        help="device NVS boot counter read after the run ended "
             "(post-mortem boot already subtracted out, if it incremented it)")
    bat.add_argument("--expect-depleted", action="store_true",
        help="require the run to have ended by depletion (last reading "
             "at or below --cutoff-mv)")
    bat.add_argument("--status", action="store_true",
        help="ungated daily check-in: print derived figures only, no "
             "PASS/FAIL gating, always exits 0")

    _add_run_report_parsers(sub)
    _add_battery_model_parser(sub)
    _add_sleep_trend_parser(sub)
    _add_checkin_gaps_parser(sub)

    sub.add_parser("selftest",
        help="run check-backoff and check-battery against "
             "hardware/fixtures/*.log and assert outcomes")

    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.command == "stamp":
        cmd_stamp(args)
        return 0
    if args.command == "from-journal":
        return cmd_from_journal(args)
    if args.command == "from-history-db":
        return cmd_from_history_db(args)
    if args.command == "check-backoff":
        return cmd_check_backoff(args)
    if args.command == "check-battery":
        return cmd_check_battery(args)
    if args.command == "run-report":
        return cmd_run_report(args)
    if args.command == "reference-interval":
        return cmd_reference_interval(args)
    if args.command == "battery-model":
        return cmd_battery_model(args)
    if args.command == "sleep-trend":
        return cmd_sleep_trend(args)
    if args.command == "checkin-gaps":
        return cmd_checkin_gaps(args)
    if args.command == "selftest":
        return cmd_selftest(args)
    return 1  # pragma: no cover — argparse enforces `required=True` above


if __name__ == "__main__":
    sys.exit(main())
