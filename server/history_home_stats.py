# SPDX-License-Identifier: AGPL-3.0-only
"""The Home page's read-only aggregates over one frame's history database,
and the two row helpers the history store shares with them.

Each aggregate reads the one frame's own history database (`conn`), never
writes, and takes the frame's IANA time zone and an explicit `now` (an aware
datetime or an ISO string) instead of reading the clock.

Leaf module: standard library only. It must never import
`server.history_db`, which imports it and re-exports every name here.
"""
from datetime import datetime, timedelta, timezone


def _day_window(zone, first_day, last_day):
    """The stored-`ts` text bounds `[start, end)` of the local days
    `first_day..last_day` inclusive, spelled as the poll loop stores them."""
    start = datetime.combine(first_day, datetime.min.time(), tzinfo=zone)
    end = datetime.combine(last_day + timedelta(days=1), datetime.min.time(), tzinfo=zone)
    return (start.astimezone(timezone.utc).isoformat(timespec="seconds"),
            end.astimezone(timezone.utc).isoformat(timespec="seconds"))
