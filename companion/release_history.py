# SPDX-License-Identifier: AGPL-3.0-only
"""The promotion history of one hardware type, read from the audit log.

A promotion is a "promote" event; it ends when a later event promotes another
release (it was replaced) or clears the promotion (it was stopped). The newest
promotion with nothing after it is the current one.
"""
import datetime
import json
import sqlite3
from typing import NamedTuple

from server import fleet_db

ACTION_PROMOTE = "release.recommend"
ACTION_STOP = "release.recommend_clear"

# How many promotions the page lists, and how many events are read to find them.
SHOWN = 5
_EVENTS_READ = 40

END_CURRENT = "current"
END_REPLACED = "replaced"
END_STOPPED = "stopped"


class Promotion(NamedTuple):
    version: str
    at: str
    by: str
    critical: bool
    end: str
    replaced_by: str


def _detail(raw):
    try:
        value = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def promotions(events):
    """The promotions of `events` (newest first, as `fleet_db.list_release_events`
    returns them), newest first, at most `SHOWN`."""
    found = []
    for index, event in enumerate(events):
        if event["action"] != ACTION_PROMOTE:
            continue
        detail = _detail(event["detail"])
        version = detail.get("version")
        if not isinstance(version, str) or not version:
            continue
        newer = events[index - 1] if index else None
        if newer is None:
            end, replaced_by = END_CURRENT, ""
        elif newer["action"] == ACTION_PROMOTE:
            end, replaced_by = END_REPLACED, _detail(newer["detail"]).get("version") or ""
        else:
            end, replaced_by = END_STOPPED, ""
        at = datetime.datetime.fromtimestamp(event["ts"], datetime.timezone.utc).isoformat()
        found.append(Promotion(
            version, at, event["actor_label"] or "", bool(detail.get("critical")),
            end, replaced_by if isinstance(replaced_by, str) else ""))
        if len(found) == SHOWN:
            break
    return tuple(found)


def history_for(state_dir, hardware_type):
    """The promotions of `hardware_type`, or () when the log cannot be read: the
    history is a convenience and never stops the page."""
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except (OSError, sqlite3.Error, fleet_db.FleetDbAbsent):
        return ()
    try:
        return promotions(fleet_db.list_release_events(
            conn, hardware_type, (ACTION_PROMOTE, ACTION_STOP), _EVENTS_READ))
    except sqlite3.Error:
        return ()
    finally:
        conn.close()
