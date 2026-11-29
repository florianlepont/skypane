# SPDX-License-Identifier: AGPL-3.0-only
"""The System page's Battery history topic: the frames with their hardware
type and the links that download a frame's, a hardware type's or the whole
fleet's battery history.

The frame list comes from `history_export.list_export_frames`, which has
already validated every id and path; the type keys offered are the ones in the
hardware registry. Link targets are built with `urlencode` and every value
shown is escaped. Nothing here reads a MAC address, an owner e-mail or a
token.
"""
import sqlite3
from datetime import datetime, timezone
from typing import NamedTuple
from urllib.parse import urlencode

from companion import console_export, i18n
from companion.layout import escape_html
from companion.pages import health_page as hp
from companion.pages import system_cards as sc
from server import fleet_db, hardware, history_export

_ICON = "icon-battery"
_KEY = "battery-history"

_LABEL = i18n.msg("health.tile_battery_history", "Battery history")
_FRAMES = i18n.msg("health.battery_history_frames", "%d frames")
_FRAME = i18n.msg("health.battery_history_frame", "1 frame")
_CLEAN_FROM = i18n.msg(
    "health.battery_history_clean_from", "Live frame clean from %s")
_NO_CLEAN = i18n.msg(
    "health.battery_history_no_clean", "Live frame: no clean cut-off yet")
_DOWNLOAD = i18n.msg("health.battery_history_download", "Download")
_DOWNLOAD_FRAME = i18n.msg(
    "health.battery_history_download_frame",
    "Download the battery history of %s")
_DOWNLOAD_TYPE = i18n.msg(
    "health.battery_history_download_type",
    "Download the battery history of all %s frames")
_DOWNLOAD_ALL = i18n.msg(
    "health.battery_history_download_all",
    "Download the battery history of the whole fleet")
_TYPE = i18n.msg("health.battery_history_type", "All %s frames")
_ALL = i18n.msg("health.battery_history_all", "Whole fleet")
_RETIRED = i18n.msg("health.battery_history_retired", "Retired")
_UNNAMED = i18n.msg("admin_fleet.unnamed_frame", "Unnamed frame")


class BatteryHistory(NamedTuple):
    """What the topic shows: the listed frames and the live frame's recorded
    clean cut-off instant (None when none is recorded)."""
    frames: list
    clean_since: datetime | None


def _read_clean_since(root):
    try:
        conn = fleet_db.connect_readonly(root)
    except fleet_db.FleetDbAbsent:
        return None
    try:
        return fleet_db.live_battery_clean_since(conn)
    finally:
        conn.close()


def read(root_state_dir):
    """The topic's data: a `BatteryHistory`, `hp._DB_UNAVAILABLE` when
    fleet.db cannot be read, or None when there is no state root."""
    if not root_state_dir:
        return None
    try:
        frames = history_export.list_export_frames(root_state_dir)
        clean_since = _read_clean_since(root_state_dir)
    except (sqlite3.Error, OSError):
        return hp._DB_UNAVAILABLE
    return BatteryHistory(frames, clean_since)


def _href(**query):
    base = console_export.BATTERY_HISTORY_EXPORT_ROUTE
    return base + "?" + urlencode(query) if query else base


def _link(href, visible, accessible_name):
    return '<a class="text-link" href="%s" aria-label="%s">%s</a>' % (
        escape_html(href), escape_html(accessible_name), escape_html(visible))


def _facts_html(rows):
    """A definition list of `(term html, definition html)` rows."""
    items = "".join(
        "<div><dt>%s</dt><dd>%s</dd></div>" % (term, definition)
        for term, definition in rows)
    return '<dl class="sys-card__facts">%s</dl>' % items if items else ""


def _frame_row(frame):
    name = frame.name or i18n.t(_UNNAMED)
    parts = [escape_html(name), '<span class="mono">%s</span>' % escape_html(frame.frame_id),
             escape_html(frame.hardware_label)]
    if frame.retired:
        parts.append(escape_html(i18n.t(_RETIRED)))
    download = i18n.t(_DOWNLOAD)
    return (
        " &middot; ".join(parts),
        _link(_href(frame=frame.frame_id), download, i18n.t(_DOWNLOAD_FRAME) % name))


def _type_rows(frames):
    """One row per hardware type present, in the registry's key order."""
    labels = {}
    for frame in frames:
        if frame.hardware_type in hardware.REGISTRY:
            labels.setdefault(frame.hardware_type, frame.hardware_label)
    download = i18n.t(_DOWNLOAD)
    rows = [
        (escape_html(i18n.t(_TYPE) % label),
         _link(_href(type=key), download, i18n.t(_DOWNLOAD_TYPE) % label))
        for key, label in sorted(labels.items())]
    rows.append((
        escape_html(i18n.t(_ALL)),
        _link(_href(), download, i18n.t(_DOWNLOAD_ALL))))
    return rows


def _headline(count):
    return i18n.t(_FRAME) if count == 1 else i18n.t(_FRAMES) % count


def _clean_line(clean_since):
    if clean_since is None:
        return i18n.t(_NO_CLEAN)
    stamp = clean_since.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return i18n.t(_CLEAN_FROM) % stamp


def topics(data):
    """`(key, section label, card html)` for the topic, in the shape
    `system_cards.topics` takes. `data` is `read()`'s result; None gives no
    topic."""
    if data is None:
        return ()
    label = i18n.t(_LABEL)
    if data is hp._DB_UNAVAILABLE:
        return ((_KEY, label, sc._unavailable(_KEY, _ICON, label)),)
    body = (_facts_html([_frame_row(frame) for frame in data.frames])
            + _facts_html(_type_rows(data.frames)))
    card = sc._card(
        _KEY, "off", _ICON, label, _headline(len(data.frames)),
        sub_html='<span class="sys-card__sub">%s</span>' % escape_html(
            _clean_line(data.clean_since)),
        body_html=body)
    return ((_KEY, label, card),)


def tiles(data):
    """The System tile (`hp.SystemTile`) for the topic; `data` as for
    `topics()`. Empty when there is nothing to read."""
    if data is None:
        return ()
    label = i18n.t(_LABEL)
    if data is hp._DB_UNAVAILABLE:
        return (hp._unavailable_tile(_KEY, _ICON, label),)
    return (hp.SystemTile(
        _KEY, "off", _ICON, label, _headline(len(data.frames)),
        escape_html(_clean_line(data.clean_since))),)
