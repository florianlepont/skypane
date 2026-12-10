# SPDX-License-Identifier: AGPL-3.0-only
"""companion/health_signals.py: the markup-free half of Health's severity
computation — every state the nav-tab dot and the full Health page banner
need, with zero HTML built.

Never imports a page module (the Health page module imports this
module, never the reverse — the direction is one-way, so this module can
never end up needing a markup builder to compute a verdict). Every value
returned is plain data: strings, dicts, lists, never a '<' character.
The Health page module re-exports every name here under its historical
name, so nothing outside this file needs to know the split happened.
"""
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import companion.battery as battery
import companion.battery_chart as battery_chart
import companion.frame_state as frame_state
import companion.i18n as i18n
import companion.ui.time as ui_time
import companion.wake as wake
from server import device_config
from server import fleet_db
from server import history_db
from server import metrics_store
import server.state_store as state_store

# ADS-B pipeline freshness thresholds: server/poll_cycle.py's
# POLL_INTERVAL_S is a fixed 30-second systemd timer, not a tunable
# per-deployment value, so these can be set tight relative to it.
STALE_PIPELINE_WARN_S = 180  # 6x the cadence: one missed cycle is jitter, six is not.
STALE_PIPELINE_ERROR_S = 900  # 30x the cadence: well past a timer having a rough moment.

# Off-box backup freshness. Each successful pull of the VPS's nightly
# snapshot leaves a one-line marker file named by this env var, read
# here (the marker's one reader).
OFFBOX_MARKER_ENV_VAR = "SKYPANE_OFFBOX_MARKER"
OFFBOX_WARN_S = 3 * 86400  # One missed nightly pull is ordinary (sleep,
# wake catch-up); three means the pull or backup job has stopped.
# The marker holds one archive name matching this pattern plus an
# optional trailing newline, never a raw timestamp, so the file also
# proves the acked archive exists.
_OFFBOX_MARKER_RE = re.compile(r"^skypane-state-(\d{8}T\d{6}Z)\.tar\.gz$")

BATTERY_TREND_LIMIT = 20  # A display choice, not retention: bounds the
# raw-readings table, the anomaly scan and the fallback chart; the
# chart's primary series plots daily averages instead.

# The chart's primary window. Lives in companion/battery_chart.py, since
# the chart's own aria-label interpolates it directly; re-exported here
# for battery_daily_rows()'s own query window.
BATTERY_TREND_WINDOW_DAYS = battery_chart.BATTERY_TREND_WINDOW_DAYS

# 100 mV: a genuine discharge measured ~50 mV/day through the middle and
# a couple mV per reading even across the steepest final cliff
# (hardware/BATTERY-RUN.md), so crossing 100 mV between two consecutive
# readings means an anomaly, not real discharge. Like the charging
# heuristics in battery.py this is a single-pack calibration and stays
# global, not per hardware profile.
BATTERY_DROP_WARN_MV = 100

_CORROBORATION_WINDOW_DAYS = 7  # A recent window; runway_events rows are
# written only on a real transition, so even a week's worth stays small.

# Maps frame_state's own three states to the connection row's device_state
# vocabulary: due -> "ok", held -> neutral "off" (never "warn"/"error",
# so it can never light the nav dot), late -> "warn". STATE_UNKNOWN is
# absent: _device_state() falls back to the age-based staleness_status()
# path for that state instead.
_FRAME_STATE_TO_DEVICE_STATE = {
    frame_state.STATE_DUE: "ok",
    frame_state.STATE_HELD: "off",
    frame_state.STATE_LATE: "warn",
}

_DB_UNAVAILABLE = object()  # sentinel distinguishing "query raised" from
# "query succeeded and legitimately returned None/empty" (e.g. no rows
# recorded yet), which must render very differently. The one instance:
# the Health page module imports this exact object, never a
# second sentinel, so an `is _DB_UNAVAILABLE` check works across both
# modules.

# The battery-trend caption's two fixed wordings, and the two off-box
# anomaly sentences.
_LAST_90_DAYS_TEXT = i18n.msg("health.battery_last_90_days", "Last 90 days")
_DAILY_AVERAGES_TEXT = i18n.msg("health.battery_daily_averages", "Daily averages")
_LATEST_READINGS_TEMPLATE = i18n.msg("health.latest_readings", "Latest %d readings")
_NO_OFFBOX_BACKUP_PULLED_TEXT = i18n.msg(
    "health.no_off_box_backup_has_been_pulled_yet",
    "No off-box backup has been pulled yet.")
_NO_OFFBOX_BACKUP_IN_3_DAYS_TEXT = i18n.msg(
    "health.no_off_box_backup_in_the_last_3_days",
    "No off-box backup in the last 3 days.")

# collect_anomalies()'s actionable anomaly sentences.
_DEVICE_CHECK_IN_STALE_TEXT = i18n.msg(
    "health.device_check_in_is_stale", "Device check-in is stale.")
_FLIGHT_DATA_STALE_TEXT = i18n.msg("health.flight_data_is_stale", "Flight data is stale.")
_BATTERY_DROPPED_ABNORMALLY_TEXT = i18n.msg(
    "health.battery_dropped_abnormally", "Battery dropped abnormally.")
_BATTERY_LOW_TEXT = i18n.msg("health.battery_level_is_low", "Battery level is low.")
_DATA_SOURCES_DISAGREED_RECENTLY_TEXT = i18n.msg(
    "health.data_sources_disagreed_recently", "Sources disagreed recently.")
_SOME_AIRLINES_ARE_UNIDENTIFIED_TEXT = i18n.msg(
    "health.some_airlines_are_unidentified", "Some airlines are unidentified.")
_ALL_DATA_SOURCES_FAILED_TEXT = i18n.msg(
    "health.all_data_sources_failed", "All data sources failed.")
_FLEET_DATABASE_UNAVAILABLE_TEXT = i18n.msg(
    "health.fleet_database_unavailable",
    "Fleet database unavailable; using the legacy device files.")


def _safe_query(state_dir, fn):
    """Run `fn(conn)` against a fresh `history_db` connection, returning
    `_DB_UNAVAILABLE` instead of raising when the database is missing (and
    cannot be created), locked, or otherwise unreadable (sqlite3.Error /
    OSError) — so one section's data access can never fault the whole
    page render.
    """
    try:
        with history_db.open_db(state_dir) as conn:
            return fn(conn)
    except (sqlite3.Error, OSError):
        return _DB_UNAVAILABLE


def safe_metrics_query(root, fn):
    """Run `fn(conn)` against the server-level store at `root` (`conn` is None
    while no poll has written yet), returning `_DB_UNAVAILABLE` instead of
    raising when the file cannot be opened or read, so one block's data access
    can never fault the whole page render."""
    try:
        conn = metrics_store.open_read(root)
        try:
            return fn(conn)
        finally:
            if conn is not None:
                conn.close()
    except (sqlite3.Error, OSError):
        return _DB_UNAVAILABLE


def _cutoff_iso(now_ts, days):
    now_parsed = ui_time.parse_iso(now_ts)
    if now_parsed is None:
        return None
    return (now_parsed - timedelta(days=days)).isoformat(timespec="seconds")


def _meta_flag_true(value):
    """A defensive parse of a history_db boolean meta value: `set_meta()`
    stores everything as TEXT, and `"True"` (`str(bool_value)`) is the
    expected on-value; `"1"` is accepted as a fallback for other writer
    conventions. Anything else is false. Never raises.
    """
    return value in ("True", "1")


def staleness_status(age_seconds, warn_s, error_s):
    """One of `"ok"`/`"warn"`/`"error"`: a signal older than `error_s` is
    an error, older than `warn_s` (but under `error_s`) is a warning.
    "Never seen" (`age_seconds is None`) maps to `"warn"`, not `"error"`,
    since a freshly-provisioned deployment has no history yet. A
    negative age (clock skew) is treated as zero.
    """
    if age_seconds is None:
        return "warn"
    if age_seconds < 0:
        age_seconds = 0
    if age_seconds >= error_s:
        return "error"
    if age_seconds >= warn_s:
        return "warn"
    return "ok"


def offbox_backup_status(now):
    """The off-box backup freshness signal, read from `os.environ` on
    every call rather than resolved once at import time, so a deployment
    that sets the env var later is still seen.

    Returns `None` when the env var is unset or empty: the caller
    renders no card and folds no state into severity. Otherwise returns
    `{"state": "ok"|"warn", "snapshot_ts": <ISO str or None>}`; `state`
    is capped at "warn" (the file gate going dark is not the same fault
    as the flight-data pipeline) via `error_s=float("inf")`.

    Never raises: a missing file, path-traversal-shaped name, empty
    content, binary garbage, or an oversized file all degrade to
    `{"state": "warn", "snapshot_ts": None}`, the same shape as "never
    pulled". At most 256 bytes are ever read.
    """
    marker_path = os.environ.get(OFFBOX_MARKER_ENV_VAR)
    if not marker_path:
        return None
    try:
        with open(marker_path, "rb") as handle:
            raw = handle.read(256)
        text = raw.decode("ascii").strip()
        match = _OFFBOX_MARKER_RE.match(text)
        if not match:
            return {"state": "warn", "snapshot_ts": None}
        snapshot_dt = datetime.strptime(
            match.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    except (OSError, ValueError):
        return {"state": "warn", "snapshot_ts": None}
    snapshot_ts = snapshot_dt.isoformat()
    age = ui_time.age_seconds(snapshot_ts, now)
    state = staleness_status(age, OFFBOX_WARN_S, float("inf"))
    return {"state": state, "snapshot_ts": snapshot_ts}


def battery_trend_rows(conn):
    """The most recent `BATTERY_TREND_LIMIT` `device_health` rows, newest
    first. The LIMIT is a display choice for readability, not a
    retention policy: raw readings are kept `history_db.RAW_RETENTION_DAYS`
    days and then rolled up hourly, and the chart window
    (`BATTERY_TREND_WINDOW_DAYS`) stays inside the raw window, which
    `companion/test_battery_retention_window.py` pins.
    """
    return history_db.recent_device_health(conn, limit=BATTERY_TREND_LIMIT)


def battery_daily_rows(conn, now):
    """The chart's primary series: one point per calendar day in the frame's
    zone (Europe/Paris by default) over the last `BATTERY_TREND_WINDOW_DAYS`,
    via `history_db.daily_battery_averages()`.

    `_cutoff_iso()` returns `None` when `now` fails to parse, and
    `daily_battery_averages(conn, since=None)` degrades to an unbounded
    read rather than an empty one, so it shows more history rather than
    an empty card on the one input this function does not control.
    """
    return history_db.daily_battery_averages(
        conn, since=_cutoff_iso(now, BATTERY_TREND_WINDOW_DAYS),
        tz=ui_time.display_zone())


def _battery_daily_series_usable(daily_rows):
    """True when there are at least two day buckets to plot
    as a trend, kept in exactly one place so `_battery_section()` and
    `_battery_trend_caption()` (the Health page) can never
    disagree about which series is on screen. `daily_rows` may be the
    `_DB_UNAVAILABLE` sentinel: a failed read is never "usable".
    """
    return isinstance(daily_rows, list) and len(daily_rows) >= 2


def _real_trend_reading_count(trend_rows):
    """The number of `trend_rows` `battery_sparkline_svg()` will
    actually plot: the same numeric-only filter that function applies,
    since `BATTERY_TREND_LIMIT` is a query limit, not a guarantee that
    many rows exist — a fresh deployment with 3 readings must not have
    its caption claim the full limit.
    """
    return sum(
        1 for row in trend_rows
        if isinstance(row.get("battery_mv"), int) and not isinstance(row.get("battery_mv"), bool))


def _battery_trend_caption(trend_rows, daily_rows):
    """The chart title as `(title, detail)` text, honest about which series
    is on screen (`detail` is empty when the title says it all):
    uses `_battery_daily_series_usable()`, the same predicate
    `_battery_section()` (the Health page) uses, so the
    two can never disagree. Three cases: the daily series plotted, no
    readings at all (same 90-day framing), or a fallback of fewer than
    two days of raw readings ("Latest %d readings", the real count,
    never a fixed limit).
    """
    daily = (i18n.t(_LAST_90_DAYS_TEXT), i18n.t(_DAILY_AVERAGES_TEXT))
    if _battery_daily_series_usable(daily_rows):
        return daily
    if not trend_rows or trend_rows is _DB_UNAVAILABLE:
        return daily
    return i18n.t(_LATEST_READINGS_TEMPLATE) % _real_trend_reading_count(trend_rows), ""


def _latest_numeric_battery_reading(trend_rows):
    """The chronologically-latest reading's `(millivolts, timestamp)`
    pair: scans `trend_rows` (newest-first) for the first row with a
    genuine int `battery_mv`, the same numeric-only filter
    `battery_sparkline_svg()` (companion/battery_chart.py) applies.
    Returns `None` when no row qualifies.
    """
    for row in trend_rows:
        value = row.get("battery_mv")
        if isinstance(value, int) and not isinstance(value, bool):
            return value, row.get("ts")
    return None


def battery_status(rows):
    """`"warn"` when any two chronologically-consecutive readings in
    `rows` (newest-first) drop by more than `BATTERY_DROP_WARN_MV`,
    `"ok"` otherwise. Never `"error"`: a single sampling artefact must
    not paint the whole page as an outage — a sustained decline still
    shows up in the chart and percentage readout regardless. A row with
    a missing/non-numeric `battery_mv` is skipped rather than compared.
    """
    chronological = list(reversed(rows))
    for earlier, later in zip(chronological, chronological[1:]):
        earlier_mv = earlier.get("battery_mv")
        later_mv = later.get("battery_mv")
        if not isinstance(earlier_mv, int) or isinstance(earlier_mv, bool):
            continue
        if not isinstance(later_mv, int) or isinstance(later_mv, bool):
            continue
        if earlier_mv - later_mv >= BATTERY_DROP_WARN_MV:
            return "warn"
    return "ok"


def charging_likely(rows, now, device_cfg, battery_critical=False):
    """Whether the per-wake battery `rows` read as an (estimated) charge
    right now: `battery.charging_estimate()` at the cadence the device is
    actually on (`wake.effective_wake_interval_s()`, parked cadence
    included). The one place Home, Health and the freshness token resolve
    that cadence, so a "probably charging" claim goes stale at the same
    instant on all three. Never raises: an unusable `device_cfg` or an
    undetermined cadence simply means no claim."""
    interval_s = wake.effective_wake_interval_s(
        device_cfg if isinstance(device_cfg, dict) else None,
        battery_critical=battery_critical is True)
    return battery.charging_estimate(
        rows, now, interval_s) == battery.CHARGE_LIKELY


def corroboration_status(counts):
    """Maps `history_db.corroboration_counts()`'s three-state dict to a
    per-row status: agreement and the single-source unknown state are
    always `"ok"`/`"off"` (never a failure — the unknown state is purely
    informational), and a disagreement bucket with a non-zero count is
    `"warn"`, deliberately not an error.
    """
    counts = counts or {}
    return {
        "True": "ok",
        # "off", not "ok": this row cannot honestly claim health for an
        # unknown (single-source) state, only that it is not a problem.
        "None": "off",
        "False": "warn" if counts.get("False") else "ok",
    }


def _offbox_anomaly_text(offbox):
    """The single anomaly sentence for a non-ok `offbox` status, or
    `None` when `offbox` is `None` or already `"ok"`. Shared by
    `collect_anomalies()` and `_offbox_section_html()`
    (the Health page) so the two can never read different
    words for the same state.
    """
    if offbox is None or offbox["state"] == "ok":
        return None
    if offbox["snapshot_ts"] is None:
        return i18n.t(_NO_OFFBOX_BACKUP_PULLED_TEXT)
    return i18n.t(_NO_OFFBOX_BACKUP_IN_3_DAYS_TEXT)


def collect_anomalies(
    device_state, pipeline_state, battery_state, disagreement_warn,
    coverage_state="ok", source_fault=False, offbox=None, fleet_fault=False,
    battery_low=False,
):
    """A list of short, human-readable strings, one per non-healthy
    signal. An empty list means no anomaly banner renders; only the
    list's emptiness is consumed, and it stays the canonical, greppable
    definition of what counts as an anomaly. The nav-tab severity routes
    through `overall_severity()` instead, which derives severity from the
    same inputs. `fleet_fault` (byos fell back to the legacy device files
    because fleet.db is unusable) appends one sentence last.
    """
    anomalies = []
    # device_state/pipeline_state can be "off" (held frame / pipeline
    # never ran) — treated identically to "ok", never as an anomaly: a
    # held or never-run signal is not the same fact as a stale one.
    if device_state not in ("ok", "off"):
        anomalies.append(i18n.t(_DEVICE_CHECK_IN_STALE_TEXT))
    if pipeline_state not in ("ok", "off"):
        anomalies.append(i18n.t(_FLIGHT_DATA_STALE_TEXT))
    if battery_low:
        anomalies.append(i18n.t(_BATTERY_LOW_TEXT))
    elif battery_state != "ok":
        anomalies.append(i18n.t(_BATTERY_DROPPED_ABNORMALLY_TEXT))
    if disagreement_warn:
        anomalies.append(i18n.t(_DATA_SOURCES_DISAGREED_RECENTLY_TEXT))
    if source_fault:
        anomalies.append(i18n.t(_ALL_DATA_SOURCES_FAILED_TEXT))
    offbox_text = _offbox_anomaly_text(offbox)
    if offbox_text:
        anomalies.append(offbox_text)
    if fleet_fault:
        anomalies.append(i18n.t(_FLEET_DATABASE_UNAVAILABLE_TEXT))
    return anomalies


def overall_severity(
    device_state, pipeline_state, battery_state, disagreement_warn,
    coverage_state="ok", source_fault=False, offbox_state="ok",
    fleet_fault=False,
):
    """Derives one "ok"/"warn"/"error" severity from the same signals
    `collect_anomalies()` tracks, in precedence order: (1) `source_fault`
    wins outright, every ADS-B source failed so severity is "error"
    regardless of anything else; (2) otherwise "error" if any of the
    three states equals "error"; (3) otherwise "warn" if any state is
    "warn", or `disagreement_warn` or `offbox_state` is "warn" or
    `fleet_fault` is set (a fleet.db fallback is a warning, never an
    error); (4)
    otherwise "ok". `coverage_state` remains part of the snapshot for
    the informational airline-coverage section, but never promotes the
    page or navigation to a warning. `offbox_state` can never reach
    "error" here: a stale off-box backup is a warning, not a page-wide
    error. "off" (held frame / pipeline never run) is treated as
    healthy, so it can never light the nav notification dot.
    """
    if source_fault:
        return "error"
    states = (device_state, pipeline_state, battery_state)
    if "error" in states:
        return "error"
    if "warn" in states or disagreement_warn or offbox_state == "warn" or fleet_fault:
        return "warn"
    return "ok"


def _device_resolved_state(next_wake_iso, effective_interval_s, hold_reason, now):
    """The one `frame_state.resolve_state()` call both `_device_state()`
    and the Health page's connection row key off, so
    a due/held/late/unknown verdict can never differ between the
    state-only path and the row markup.
    """
    return frame_state.resolve_state(next_wake_iso, effective_interval_s, hold_reason, now)


def _device_state(
        device_health, now, warn_s=None, error_s=None,
        next_wake_iso=None, effective_interval_s=None, hold_reason=None):
    """The Frame connection row's `"ok"`/`"warn"`/`"error"`/`"off"` verdict alone,
    with no markup built: the exact state logic the connection tile used
    to compute inline, now shared so `health_signals()` can read it
    without ever calling a markup builder.
    """
    if device_health is _DB_UNAVAILABLE:
        return "ok"
    if warn_s is None or error_s is None:
        warn_s, error_s = wake.device_staleness_thresholds(None)
    resolved_state = _device_resolved_state(
        next_wake_iso, effective_interval_s, hold_reason, now)
    if resolved_state == frame_state.STATE_UNKNOWN:
        ts = (device_health or {}).get("ts")
        age = ui_time.age_seconds(ts, now)
        return staleness_status(age, warn_s, error_s)
    return _FRAME_STATE_TO_DEVICE_STATE[resolved_state]


def _pipeline_never_ran(pipeline_ts, last_detection):
    """True when the flight pipeline has produced no evidence at all: no
    `META_LAST_PIPELINE_RUN` timestamp and no `META_LAST_DETECTION` ever
    recorded, as distinct from a pipeline that has run before and gone
    stale. Scoped to the pipeline signal alone: the device's own "never
    checked in" case is a different, real warning and is left untouched.
    """
    return not pipeline_ts and not last_detection


def _pipeline_state(pipeline_ts, last_detection, now):
    """The Flight data row's verdict alone, with no markup built: the exact
    state logic the pipeline tile used to compute inline.
    """
    if pipeline_ts is _DB_UNAVAILABLE:
        return "ok"
    if _pipeline_never_ran(pipeline_ts, last_detection):
        return "off"
    age = ui_time.age_seconds(pipeline_ts, now)
    return staleness_status(age, STALE_PIPELINE_WARN_S, STALE_PIPELINE_ERROR_S)


def _battery_low(trend_rows, curve=None):
    """True when the latest numeric reading is under the low-battery mark
    of `curve` (None: the legacy curve)."""
    if trend_rows is _DB_UNAVAILABLE or not trend_rows:
        return False
    latest = _latest_numeric_battery_reading(trend_rows)
    return latest is not None and battery.is_low(latest[0], curve)


def _battery_state(trend_rows, daily_rows=None, curve=None, curve_known=True):
    """The Battery row's verdict alone, with no markup built: `"warn"` for
    an abnormal drop (`battery_status()`) or a latest reading under the
    low-battery mark, `"ok"` otherwise, and `"ok"` for the two early-exit
    cases (`_DB_UNAVAILABLE`, no readings yet) `_battery_section()`
    special-cases before ever reaching it.
    `daily_rows` plays no part in the verdict (only in which series the
    chart plots) but is accepted for signature symmetry with
    `_battery_section()`.
    """
    if trend_rows is _DB_UNAVAILABLE:
        return "ok"
    if not trend_rows:
        return "ok"
    if curve_known and _battery_low(trend_rows, curve):
        return "warn"
    return battery_status(trend_rows)


def _disagreement_warn(counts):
    """The Data sources row's disagreement flag alone, with no markup
    built: the exact state logic the corroboration tile used to
    compute inline.
    """
    if counts is _DB_UNAVAILABLE:
        return False
    counts = counts or {}
    if not any(counts.values()):
        return False
    return bool(counts.get("False"))


def unresolved_rows(state_dir):
    """The unresolved-prefix registry as a sorted list of
    `(prefix, count, first_seen, last_seen, example_callsign)` tuples,
    read through `server.state_store.load_poll_state()`'s
    `unresolved_prefixes` key. Sorted by count descending, then prefix
    ascending, for a deterministic render order. A malformed entry
    (not a dict, or a non-int `count`) is skipped rather than raising:
    the registry is hand-editable, so a bad edit must degrade gracefully.
    """
    state = state_store.load_poll_state(state_dir)
    registry = state.get("unresolved_prefixes")
    if not isinstance(registry, dict):
        return []

    rows = []
    for prefix, entry in registry.items():
        if not isinstance(entry, dict):
            continue
        count = entry.get("count")
        if not isinstance(count, int) or isinstance(count, bool):
            continue
        rows.append((
            prefix,
            count,
            entry.get("first_seen") or "",
            entry.get("last_seen") or "",
            entry.get("example_callsign") or "",
        ))
    rows.sort(key=lambda row: (-row[1], row[0]))
    return rows


def coverage_status(rows):
    """`"ok"` when the registry is empty (no coverage gaps), `"warn"`
    when it has any entries.
    """
    return "ok" if not rows else "warn"


def _read_fleet_status(state_dir):
    """The byos fleet status document, or None when it is missing,
    malformed or unreadable; this signal never fails the page."""
    try:
        return fleet_db.read_status(state_dir)
    except Exception:  # noqa: BLE001 - advisory signal, degrade to none
        return None


def _read_health_inputs(state_dir, now, fleet_root=None):
    """The reads `render()` and `compute_health_state()`
    (the Health page) both need, single-sourced into one
    dict so the nav-tab dot and the page's own anomaly banner can't
    disagree. `registry_rows` uses its own narrow `(OSError, ValueError)`
    guard, a different failure mode from the SQLite reads below
    (`_safe_query()`), so a registry failure degrades only severity, not
    the other sections. The fleet status document is global: it is read
    from `fleet_root` (the root state directory) when given, else from
    `state_dir`.
    """
    cutoff = _cutoff_iso(now, _CORROBORATION_WINDOW_DAYS)
    try:
        registry_rows = unresolved_rows(state_dir)
    except (OSError, ValueError):
        registry_rows = []
    return {
        "device_health": _safe_query(state_dir, history_db.latest_device_health),
        "pipeline_ts": _safe_query(
            state_dir,
            lambda conn: history_db.get_meta(conn, history_db.META_LAST_PIPELINE_RUN)),
        "last_detection": _safe_query(
            state_dir,
            lambda conn: history_db.get_meta(conn, history_db.META_LAST_DETECTION)),
        "source_fault_raw": _safe_query(
            state_dir,
            lambda conn: history_db.get_meta(conn, history_db.META_SOURCE_FAULT)),
        "trend_rows": _safe_query(state_dir, battery_trend_rows),
        "daily_rows": _safe_query(state_dir, lambda conn: battery_daily_rows(conn, now)),
        "corroboration_counts": _safe_query(
            state_dir,
            lambda conn: history_db.corroboration_counts(conn, since=cutoff)),
        "device_config": device_config.load_device_config(state_dir),
        "registry_rows": registry_rows,
        "fleet_status": _read_fleet_status(state_dir if fleet_root is None else fleet_root),
    }


def health_signals(state_dir, now=None, fleet_root=None, curve=None, curve_known=True):
    """Every state the nav-tab dot and the full Health page banner need
    — severity, the anomaly list, and each section's own state — derived
    from one `_read_health_inputs()` read, with zero markup built. This
    is the snapshot `health_state_from_signals()`
    (the Health page) renders from and
    `compute_health_state()` composes with it; nothing computed here is
    ever recomputed downstream, only rendered.

    Returns a dict carrying `now`, the raw `inputs` dict (consumed by the
    markup step), the device cadence/staleness/next-wake triple, every
    section's state, `disagreement_warn`, `coverage_state`,
    `source_fault`/`source_fault_raw`, `registry_rows`, `offbox`,
    `severity`, `anomalies` and `battery_low`. `fleet_root` is where the
    global fleet status is read (default: `state_dir`); `curve` is the
    device's discharge curve (None: legacy), which sets the low-battery
    mark. With `curve_known` False (no device, so no known hardware
    profile) the low-battery signal is not computed at all rather than
    read off a guessed curve; every other signal is unchanged.
    """
    if now is None:
        now = history_db.utc_now_iso()
    inputs = _read_health_inputs(state_dir, now, fleet_root)
    # The device's effective wake cadence resolves to its staleness
    # thresholds, computed once here.
    wake_interval_s = wake.effective_wake_interval_s(inputs["device_config"])
    warn_s, error_s = wake.device_staleness_thresholds(wake_interval_s)
    # The same triple companion/layout.py's frame_strip_html() consumes,
    # computed from the same last-check-in timestamp and device config.
    device_ts = None
    if inputs["device_health"] is not _DB_UNAVAILABLE:
        device_ts = (inputs["device_health"] or {}).get("ts")
    next_wake_iso, effective_interval_s, hold_reason = wake.next_wake_status(
        device_ts, inputs["device_config"])
    device_state = _device_state(
        inputs["device_health"], now, warn_s=warn_s, error_s=error_s,
        next_wake_iso=next_wake_iso, effective_interval_s=effective_interval_s,
        hold_reason=hold_reason)
    pipeline_state = _pipeline_state(inputs["pipeline_ts"], inputs["last_detection"], now)
    battery_state = _battery_state(
        inputs["trend_rows"], inputs["daily_rows"], curve, curve_known)
    battery_low = curve_known and _battery_low(inputs["trend_rows"], curve)
    disagreement_warn = _disagreement_warn(inputs["corroboration_counts"])
    coverage_state = coverage_status(inputs["registry_rows"])
    source_fault = _meta_flag_true(inputs["source_fault_raw"])
    # Read exactly once per request, here — never independently inside
    # overall_severity()/collect_anomalies()/render(), which would risk
    # two reads (and two verdicts) disagreeing within one response.
    offbox = offbox_backup_status(now)
    offbox_state = offbox["state"] if offbox is not None else "ok"
    fleet_status = inputs["fleet_status"]
    fleet_fault = bool(
        fleet_status and fleet_status.get("state") == fleet_db.STATUS_FAULT)
    severity = overall_severity(
        device_state, pipeline_state, battery_state, disagreement_warn,
        coverage_state=coverage_state, source_fault=source_fault,
        offbox_state=offbox_state, fleet_fault=fleet_fault)
    anomalies = collect_anomalies(
        device_state, pipeline_state, battery_state, disagreement_warn,
        coverage_state=coverage_state, source_fault=source_fault,
        offbox=offbox, fleet_fault=fleet_fault, battery_low=battery_low)
    return {
        "now": now,
        "inputs": inputs,
        "wake_interval_s": wake_interval_s,
        "warn_s": warn_s,
        "error_s": error_s,
        # The frame-strip and freshness-token triple: published here
        # (rather than only inside the markup step) so a caller that
        # never renders markup — the freshness token, later — can still
        # read it from one snapshot.
        "next_wake_iso": next_wake_iso,
        "effective_interval_s": effective_interval_s,
        "hold_reason": hold_reason,
        "device_state": device_state,
        "pipeline_state": pipeline_state,
        "battery_state": battery_state,
        "battery_low": battery_low,
        "disagreement_warn": disagreement_warn,
        "coverage_state": coverage_state,
        "source_fault": source_fault,
        "source_fault_raw": inputs["source_fault_raw"],
        "registry_rows": inputs["registry_rows"],
        "offbox": offbox,
        "severity": severity,
        "anomalies": anomalies,
    }


def fleet_heartbeat(fleet_root):
    """What the poll as a whole last did: the freshest pipeline run, the
    freshest detection and whether any frame saw every source fail, read from
    each frame's own history.db. The pipeline values are `_DB_UNAVAILABLE`
    only when no frame database could be read; a frame whose database cannot
    be read is skipped, never an error of the others."""
    from companion import device_scope
    runs, detections, faults = [], [], []
    for device in device_scope.load_devices(fleet_root):
        for key, found in (
                (history_db.META_LAST_PIPELINE_RUN, runs),
                (history_db.META_LAST_DETECTION, detections),
                (history_db.META_SOURCE_FAULT, faults)):
            value = _safe_query(
                device.state_dir, lambda conn, key=key: history_db.get_meta(conn, key))
            if value is not _DB_UNAVAILABLE:
                found.append(value)
    return {
        "pipeline_ts": max((v for v in runs if v), default=None) if runs else _DB_UNAVAILABLE,
        "last_detection": max((v for v in detections if v), default=None) if detections else _DB_UNAVAILABLE,
        "source_fault_raw": "True" if any(_meta_flag_true(v) for v in faults) else None,
    }


def platform_state(state, fleet_root, now):
    """`state` (a Health state dict) re-read for the System view: what
    concerns the server as a whole and nothing of one frame. The pipeline
    verdict comes from the freshest run of any frame, the source fault is set
    when any frame saw it, the source agreement and the unresolved prefixes
    come from the server-level store, and the severity and anomalies leave out
    the frame check-in and the battery."""
    beat = fleet_heartbeat(fleet_root)
    moment = history_db.instant_or_none(now) or datetime.now(timezone.utc)
    corroboration = safe_metrics_query(
        fleet_root, lambda conn: metrics_store.corroboration_counts(
            conn, moment - timedelta(days=_CORROBORATION_WINDOW_DAYS)))
    registry = safe_metrics_query(fleet_root, metrics_store.unresolved_rows)
    registry_rows = [] if registry is _DB_UNAVAILABLE else registry
    inputs = dict(
        state["inputs"], **beat, corroboration_counts=corroboration, registry_rows=registry_rows)
    pipeline_state = _pipeline_state(beat["pipeline_ts"], beat["last_detection"], now)
    source_fault = _meta_flag_true(beat["source_fault_raw"])
    offbox = state.get("offbox")
    offbox_state = offbox["state"] if offbox is not None else "ok"
    fleet_status = inputs.get("fleet_status")
    fleet_fault = bool(fleet_status and fleet_status.get("state") == fleet_db.STATUS_FAULT)
    disagreement = _disagreement_warn(corroboration)
    return dict(
        state, inputs=inputs, pipeline_state=pipeline_state, registry_rows=registry_rows,
        disagreement_warn=disagreement,
        source_fault_raw=beat["source_fault_raw"],
        severity=overall_severity(
            "ok", pipeline_state, "ok", disagreement, source_fault=source_fault,
            offbox_state=offbox_state, fleet_fault=fleet_fault),
        anomalies=collect_anomalies(
            "ok", pipeline_state, "ok", disagreement, source_fault=source_fault,
            offbox=offbox, fleet_fault=fleet_fault))


def safe_health_signals(state_dir, now=None, fleet_root=None, curve=None, curve_known=True):
    """Fail-closed wrapper around `health_signals()`, mirroring
    `safe_health_state()`'s broad `except Exception` and "`None` means
    ok" convention: `None` on any unanticipated exception, never a raise.
    """
    try:
        return health_signals(state_dir, now, fleet_root, curve, curve_known)
    except Exception:
        return None
