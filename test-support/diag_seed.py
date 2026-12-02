# SPDX-License-Identifier: AGPL-3.0-only
"""Seed a frame's history.db with diagnostics through the real writer.

Companion tests use these helpers instead of writing SQL, so a stored report
is exactly what `record_device_health` stores for the same X-Diag header.
Every value here is a made-up test value.
"""
from server import history_db

# A frame that restarted normally after a deep sleep and has nothing to
# report: memory marks, no Wi-Fi disconnect, no panel fault.
HEALTHY_HEADER = (
    "v=1;cs=none;rr=8;rc=0;hi=61440;hp=7340032;wr=0;ch=0;pb=0;pd=0")

# A frame that crashed at the Wi-Fi step after a panic reset, lost its
# network with reason 201 on channel 6 and failed two wakes.
CRASH_HEADER = (
    "v=1;cs=wifi;rr=4;rc=3;hi=40960;hp=6291456;wr=201;ch=6;pb=2;pd=1;"
    "fw=http:1,wifi:3")

# Breaks the grammar (no version), so the server drops and counts it.
REFUSED_HEADER = "cs=wifi"


def seed_report(state_dir, ts_iso, header, battery_mv=3800, wake_stats=None):
    """Store one wake of the frame whose state directory is `state_dir`:
    the `device_health` row at `ts_iso` with the X-Diag `header` (a valid one
    fills the diagnostic columns and events, an invalid one is counted as
    dropped). `battery_mv` keeps rows of equal `ts_iso` distinct."""
    conn = history_db.connect(str(state_dir))
    try:
        history_db.record_device_health(
            conn, ts_iso, battery_mv=battery_mv, diag_header=header,
            wake_stats=wake_stats)
    finally:
        conn.close()


def seed_refused(state_dir, ts_iso, battery_mv=3800):
    """Store one wake at `ts_iso` whose X-Diag header broke the grammar."""
    seed_report(state_dir, ts_iso, REFUSED_HEADER, battery_mv=battery_mv)
