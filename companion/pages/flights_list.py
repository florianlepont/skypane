# SPDX-License-Identifier: AGPL-3.0-only
"""The Flights list markup: the row cells `format_event_row()` builds from a
`runway_events` row, the phone cards, the desktop table with its day
separators, the Load more block and the presentation words the display
preference cookie carries.

Every cell is escaped through `escape_html()` here and nowhere else. This
module imports nothing from the Flights page; the page imports it and
re-exports every name.
"""
from urllib.parse import urlencode
from datetime import timezone
from typing import Any

import companion.device_scope as device_scope
import companion.flight_card as flight_card
import companion.history_query as history_query
import companion.i18n as i18n
from companion.layout import escape_html
import companion.layout as layout
import companion.ui.groups as ui_groups
from server.plane import render as panel_render

# history is kept forever; this is a display limit for readability,
# not a retention policy.
HISTORY_ROW_LIMIT = 50

# The query parameter that asks for more history: `?more=2` shows the
# newest (2 + 1) * HISTORY_ROW_LIMIT flights. A link, so it works without a
# script.
MORE_PARAM = "more"

# The Load more link lands on the first new row. Two links and two ids, one
# per representation: a fragment targets the first element with its id, and
# the representation the viewport hides has no box to scroll to.
_NEW_ROWS_ANCHOR = "flights-new"
_NEW_CARD_ANCHOR = "flights-new-card"

PAGE_TITLE = i18n.msg("nav.flight_history", "Flights")

# Shared with home_page.py's own NO_FLIGHTS_HEADING — the same id, since
# both pages showed the identical English heading through the old flat
# CATALOG namespace.
_NO_FLIGHTS_HEADING = i18n.msg("home.no_flights_yet", "No flights yet.")
_NO_FLIGHTS_BODY = i18n.msg(
    "flights.no_flights_detected_yet_check_back_after_the",
    "No flights detected yet — check back after the next poll cycle.")

# Four data columns plus a picture column. "When" and "Flight" are
# two-part cell-primary/secondary cells (_merged_cell()); the picture
# column's header is visually hidden, since the link names itself.
#
# "Flight" is owned by companion/i18n_fr/rules.py — declared here since
# this page reads it, with the id that catalogue's own migration derives
# for the same English text (msg() is idempotent on a repeat (id,
# English) pair).
_HEADER_WHEN_TEXT = i18n.msg("flights.when", "When")
_HEADER_FLIGHT_TEXT = i18n.msg("rules.flight", "Flight")
_HEADER_ROUTE_TEXT = i18n.msg("flights.route", "Route")
_HEADER_AIRCRAFT_TEXT = i18n.msg("flights.aircraft", "Aircraft")
_HEADERS = (
    _HEADER_FLIGHT_TEXT, _HEADER_ROUTE_TEXT, _HEADER_AIRCRAFT_TEXT,
    _HEADER_WHEN_TEXT,
)
_TABLE_COLUMN_COUNT = len(_HEADERS) + 1

# The visually-hidden header naming the picture column (the first one).
_PICTURE_HEADER_TEXT = i18n.msg("flights.picture", "Picture")

# Names the .data-table-wrap scroller for keyboard users: tabindex="0"
# plus this label turn the wrapper into a focusable, named region a
# keyboard user can Tab to and arrow-scroll.
SCROLLER_ARIA_LABEL = i18n.msg(
    "flights.recent_flights_table_scrollable", "Recent flights table, scrollable")

# Class names styled by style.css. Duplicated here rather than imported
# (a page module has no import path to the stylesheet); a cross-file
# drift guard reads style.css from disk and requires all three there.
CELL_PRIMARY_CLASS = "cell-primary"
CELL_SECONDARY_CLASS = "cell-secondary"
CELL_SEPARATOR_CLASS = "cell-inline-sep"

# Defined once so the separator can never be typed as a hyphen at one
# call site and a middle dot at another.
CELL_SEPARATOR_TEXT = "·"

_SORT_TEXTS = (
    (history_query.SORT_NEWEST, i18n.msg("flights.sort_newest", "Newest first")),
    (history_query.SORT_OLDEST, i18n.msg("flights.sort_oldest", "Oldest first")),
    (history_query.SORT_AIRLINE, i18n.msg("flights.sort_airline", "Airline")),
    (history_query.SORT_DIRECTION, i18n.msg("flights.sort_direction", "Direction")),
)

# The presentational note shown beside a promoted hex when a row has no
# callsign: a module-level constant so the desktop cell and the mobile
# card can't drift onto two different wordings.
NO_CALLSIGN_NOTE_TEXT = i18n.msg("flights.no_callsign", "no callsign")


# The stable identity of the event a row describes, rendered into
# layout.REFRESH_ROW_ID_ATTR on both of this page's row elements.
# `runway_events.id` is assigned once and never reused, unlike the loop
# counter, which renumbers whenever a newer
# detection arrives at the top. The `e` prefix keeps the value an
# opaque token, read back by freshness.js as an object key. Degrades,
# never raises: a row with no integer id falls back to its timestamp
# and hex, stable for the same row across renders; a collision
# suppresses a highlight rather than inventing one.
def _row_identity(row):
    event_id = row.get("event_id")
    if isinstance(event_id, int):
        return "e%d" % event_id
    return "t%s-%s" % (row.get("raw_ts") or "", row.get("hex") or "")


# Shared with home_page.py's own DAY_BAND_HEADING — "Today" is owned by
# companion/i18n_fr/flights.py, not home.py.
_DAY_TODAY_LABEL = i18n.msg("flights.today", "Today")
_DAY_YESTERDAY_LABEL = i18n.msg("flights.yesterday", "Yesterday")

# The phone card's route fallback wording is shared with Home's recent-flight
# tiles through companion/flight_card.py.
ROUTE_FALLBACK_TEXT = flight_card.ROUTE_FALLBACK_TEXT

# A missing airline gets its own fallback text, distinct from
# panel_render.ROUTE_FALLBACK_TEXT, so the same phrase doesn't appear
# twice in one unresolved row (Type+Airline cell and Route cell).
AIRLINE_FALLBACK_TEXT = i18n.msg("flights.airline_unknown", "Airline unknown")


# server/plane/runway_config.py is the only writer of confirmed_state: it
# produces "departing" or "arriving", and "overhead" for a level aircraft
# in position mode. Any other non-empty value degrades to a title-cased,
# underscore-stripped rendering via _confirmed_state_label() below.
# "Departing"/"Arriving" are owned by companion/i18n_fr/home.py, not
# flights.py — the same ids home_page.py's own direction text uses.
_CONFIRMED_STATE_LABELS = {
    "departing": i18n.msg("home.departing", "Departing"),
    "arriving": i18n.msg("home.arriving", "Arriving"),
    "overhead": i18n.msg("home.overhead", "Overhead"),
}


# The icon drawn for each direction the detector confirms.
_DIRECTION_ICONS = {"departing": "icon-departure", "arriving": "icon-arrival"}


def _confirmed_state_label(raw):
    """Maps a runway_events.confirmed_state raw value to its
    presentation label, already translated for the current request.
    Falsy input renders as an empty string, never the literal word
    "None". A recognised value maps via `_CONFIRMED_STATE_LABELS` (a
    Message, translated here); anything else falls back to a
    title-cased, underscore-stripped rendering of the raw value itself
    — not a Message (its text is data-dependent, not a fixed catalogue
    entry), so it is never passed to i18n.t(), exactly as it was never
    found in the legacy catalogue either.
    """
    if not raw:
        return ""
    label = _CONFIRMED_STATE_LABELS.get(raw)
    if label is not None:
        return i18n.t(label)
    return raw.replace("_", " ").title()


def view_href(view, pages=0, anchor=""):
    """The Flights address for `view` and `pages` Load more steps, under the
    current device's prefix. Defaults are left out, so the plain page keeps
    its plain address."""
    params = []
    if view.q:
        params.append((history_query.Q_PARAM, view.q))
    if view.kind:
        params.append((history_query.KIND_PARAM, view.kind))
    if view.sort != history_query.DEFAULT_SORT:
        params.append((history_query.SORT_PARAM, view.sort))
    if pages:
        params.append((MORE_PARAM, str(pages)))
    path = layout.FLIGHTS_ROUTE + ("?" + urlencode(params) if params else "")
    return device_scope.scoped(path + ("#" + anchor if anchor else ""))


def format_event_row(row, now=None):
    """Turn one `runway_events` database row into the display cells this
    page renders. Never raises: every lookup degrades to a documented
    fallback rather than an empty cell or an exception.

    `now` is the reference instant (a UTC ISO-8601 string) used to render
    the Timestamp cell's relative-age suffix; omitting it degrades to an
    absolute-only timestamp rather than raising.
    """
    aircraft_type = row.get("aircraft_type")
    if isinstance(aircraft_type, str) and aircraft_type:
        type_key = aircraft_type.strip().upper()
        aircraft_type_label = panel_render._TYPE_DISPLAY_LABELS.get(type_key, aircraft_type)
    else:
        aircraft_type_label = ""

    airline = row.get("airline")
    # Kept in English here: callers compare this against
    # AIRLINE_FALLBACK_TEXT to decide whether to append the
    # unresolved-airline link, and i18n.t() applies at their render
    # sites, so that comparison never crosses a translated string.
    airline_label = (
        panel_render.display_airline_name(airline) if airline
        else AIRLINE_FALLBACK_TEXT)

    origin = row.get("origin")
    destination = row.get("destination")
    route_label = (
        "%s → %s" % (origin, destination) if origin and destination
        else i18n.t(ROUTE_FALLBACK_TEXT))

    return {
        # The runway_events row's own integer primary key, so
        # _row_identity() can name the event rather than its position
        # in this render. .get() rather than []: this function never
        # raises on a partial row.
        "event_id": row.get("id"),
        # Plain-text "ISO (Nm ago)" form, kept for any future
        # plain-text-only need; no renderer uses this key for the
        # visible timestamp any more (both go through raw_ts instead).
        "ts": layout.absolute_and_relative(row.get("ts"), now, fallback=""),
        "raw_ts": row.get("ts") or "",
        "callsign": flight_card.shown_callsign(row.get("callsign")),
        "hex": row.get("hex") or "",
        "aircraft_type_label": aircraft_type_label,
        "airline_label": airline_label,
        # The raw stored airline string, kept beside the display label
        # because the phone card's thumbnail keys on it:
        # flight_card.art_html() resolves on the raw
        # value, never the aliased display name.
        "airline_raw": row.get("airline") or "",
        # The render stored with the flight: None for a row from before it was
        # stored, "" when none was archived that cycle, else the file name.
        "gallery_name": row.get("gallery_name"),
        "route_label": route_label,
        # The two codes on their own, for the phone card's route line.
        "origin": origin or "",
        "destination": destination or "",
        "confirmed_state": _confirmed_state_label(row.get("confirmed_state")),
        # The raw stored state, so the phone card can tell which end of
        # the route is the home airport without comparing translations.
        "state_raw": row.get("confirmed_state") or "",
    }


def _merged_cell(primary, secondary):
    """Builds one complete `<td>` holding `primary` and, when present, a
    separator and `secondary` on the same line. `secondary` renders only
    when truthy: `format_event_row()` can yield an empty string for a
    missing hex or aircraft type, and a separator with nothing after it
    would read as truncated data. Both arguments go through
    `escape_html()` here and nowhere else — do not pre-escape at the
    call site too, or values would double-encode.
    """
    html = '<span class="%s">%s</span>' % (
        CELL_PRIMARY_CLASS, escape_html(primary))
    if secondary:
        html += '<span class="%s">%s</span><span class="%s">%s</span>' % (
            CELL_SEPARATOR_CLASS, escape_html(CELL_SEPARATOR_TEXT),
            CELL_SECONDARY_CLASS, escape_html(secondary))
    return "<td>%s</td>" % html


def _filter_text_attr(row):
    """The escaped, lowercased words a row answers to (call sign, hex,
    airline as displayed, both route codes, aircraft type), carried on the
    desktop `<tr>` and the phone `<li>` of the same flight. The server's own
    search matches the same words (`history_query`); the unresolved-airline
    fallback wording is never among them."""
    airline = "" if row["airline_label"] == AIRLINE_FALLBACK_TEXT else row["airline_label"]
    parts = (
        row["callsign"], row["hex"], airline, row.get("origin", ""),
        row.get("destination", ""), row["aircraft_type_label"])
    return escape_html(" ".join(p for p in parts if p).lower())


def _filter_kind_attr(row):
    """The row's `data-filter-kind`: the runway direction the detector
    confirmed. Only departing and arriving count; anything else, an overhead
    row included, belongs to "All" alone."""
    state = row.get("state_raw") or ""
    return state if state in history_query.KINDS else ""


def _row_facts(row, index):
    """The attributes both representations of one flight share: its words, its
    direction, its loop index and its stable identity."""
    return 'data-filter-text="%s" data-filter-kind="%s" data-filter-group="%d" %s="%s"' % (
        _filter_text_attr(row), _filter_kind_attr(row), index,
        layout.REFRESH_ROW_ID_ATTR, escape_html(_row_identity(row)))


def paris_day(raw_ts):
    """The calendar date a stored timestamp falls on in the frame's zone
    (Europe/Paris by default), or `None` (never raising) for a falsy or
    unparseable value. `layout.display_zone()` is the same zone
    `layout.local_clock_text()` converts to; a naive datetime is taken as UTC, since that's what
    `history_db.utc_now_iso()` produces.
    """
    parsed = layout.parse_iso(raw_ts)
    if parsed is None:
        return None
    try:
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(layout.display_zone()).date()
    except (ValueError, OverflowError, OSError):
        return None


def day_label(day, today):
    """The day-separator's label: "Today", "Yesterday", or an absolute
    date. The absolute form uses `layout.month_abbr()`, the same table
    `local_clock_text()`'s cross-day branch uses, never a second date
    path. `today` may be `None`, in which case every group falls to its
    absolute label rather than raising.
    """
    if today is not None:
        if day == today:
            return i18n.t(_DAY_TODAY_LABEL)
        if (today - day).days == 1:
            return i18n.t(_DAY_YESTERDAY_LABEL)
    return "%d %s" % (day.day, layout.month_abbr(day.month))


def _flight_cell_html(row):
    """The desktop Flight column's cell: the airline over the call sign (nothing under the
    airline for a flight with no call sign). An unresolved airline reads as plain
    unidentified wording, with no link, for every viewer."""
    airline = row["airline_label"]
    if airline == AIRLINE_FALLBACK_TEXT:
        airline = i18n.t(AIRLINE_FALLBACK_TEXT)
    sign = ('<span class="%s history-card__callsign">%s</span>'
            % (CELL_SECONDARY_CLASS, escape_html(row["callsign"])) if row["callsign"] else "")
    return '<td><span class="%s">%s</span>%s</td>' % (
        CELL_PRIMARY_CLASS, escape_html(airline), sign)


# Mirrors layout.concise_timestamp_html()'s own default fallback string
# exactly, so a caller can't tell the two functions apart by their
# empty-value behaviour. Owned by companion/i18n_fr/flights.py, not
# home.py — the same id home_page.py's own clock-cell fallback uses.
_CLOCK_CELL_FALLBACK = i18n.msg("flights.no_reading_yet", "no reading yet")


def _when_cell_html(raw_ts, now):
    """The desktop table's When column cell: two stacked lines via
    `_merged_cell()`, never an inline suffix. A local clock primary line
    ("HH:MM", or "D Mon HH:MM" once the row is no longer from today) and
    a relative-age secondary line. Degrades gracefully: a falsy `raw_ts` renders the fallback
    text with no secondary; an unparseable one renders the raw value the
    same way. Never raises.

    The has-age branch bypasses `_merged_cell()` (kept untouched, and
    still called for the fallback/unparseable branches above): the
    secondary half is built inline from `layout.relative_time_html()`'s
    own pre-escaped `<time data-relative>` markup, using the same span
    classes and separator `_merged_cell()` emits, so a ticker script can
    find and update it. Only the primary clock half is escaped here —
    the age half is never re-escaped, matching `home_page.
    _recent_flight_time_html()`'s build-and-concatenate precedent.
    """
    if not raw_ts:
        html = _merged_cell(i18n.t(_CLOCK_CELL_FALLBACK), "")
    else:
        parsed = layout.parse_iso(raw_ts)
        if parsed is None:
            html = _merged_cell(raw_ts, "")
        else:
            now_parsed = layout.parse_iso(now)
            clock_text = layout.local_clock_text(parsed, now_parsed)
            age = layout.age_seconds(raw_ts, now)
            if age is None:
                html = _merged_cell(clock_text, "")
            else:
                html = (
                    '<td><span class="%s">%s</span>'
                    '<span class="%s">%s</span>'
                    '<span class="%s">%s</span></td>'
                ) % (
                    CELL_PRIMARY_CLASS, escape_html(clock_text),
                    CELL_SEPARATOR_CLASS, escape_html(CELL_SEPARATOR_TEXT),
                    CELL_SECONDARY_CLASS, layout.relative_time_html(raw_ts, now))
    return html


def _day_separator_row_html(day, today):
    """One day-separator row: a real table row spanning the table as a
    `<th scope="colgroup">`, carrying the day's label. Deliberately not
    sticky: this function introduces no positioning of any kind.
    """
    return (
        '<tr class="flight-day-row" data-filter-day>'
        '<th scope="colgroup" colspan="%d" class="text-label">%s</th>'
        "</tr>"
    ) % (_TABLE_COLUMN_COUNT, escape_html(day_label(day, today)))


# One <col> per column (Picture, Flight, Route, Aircraft, When). The stylesheet gives them
# fixed widths, so the columns are placed from this first element and never re-flow while the
# rows stream in or change.
_COLGROUP_HTML = (
    '<colgroup><col class="col-picture"><col class="col-flight"><col class="col-route">'
    '<col class="col-aircraft"><col class="col-when"></colgroup>')


def _history_table_html(formatted_rows, now=None, anchor_index=None, dated=True, first=0):
    """The desktop table. `first` is the list position of the first row given
    (0 for a whole list): positions, not the rows given, decide the stripes
    and the anchor."""
    if not formatted_rows:
        return ui_groups.group_panel(layout.empty_state(
            i18n.t(_NO_FLIGHTS_HEADING), i18n.t(_NO_FLIGHTS_BODY), compact=True))

    # The first <th> is the visually-hidden "Picture" header: no data
    # column behind it, so built directly here rather than through the
    # _HEADERS/i18n.t(h) loop. The header row stays for screen readers; it
    # is not drawn.
    header_cells = '<th><span class="visually-hidden">%s</span></th>' % escape_html(
        i18n.t(_PICTURE_HEADER_TEXT))
    header_cells += "".join("<th>%s</th>" % escape_html(i18n.t(h)) for h in _HEADERS)

    # `today` is the page's reference instant as a calendar date in the
    # frame's zone, so "Today"/"Yesterday" mean what a reader at the frame means.
    today = paris_day(now)
    current_day = None

    body_rows = []
    for index, row in enumerate(formatted_rows, first):
        # A row whose timestamp cannot be dated takes the ungrouped
        # path: no separator is emitted and the current group stays
        # open, so it never splits a real day in two.
        day = paris_day(row["raw_ts"]) if dated else None
        if day is not None and day != current_day:
            current_day = day
            body_rows.append(_day_separator_row_html(day, today))

        row_class = "row-alt" if index % 2 else "row"
        # When/Flight already return already-safe, fully-built
        # <td>...</td> markup, interpolated directly, never re-escaped.
        cells = (
            '<td class="flight-pic-cell">%s</td>' % row.get("view_panel_thumb_html", ""),
            _flight_cell_html(row),
            "<td>%s</td>" % _route_line_html(row, say_missing=True),
            '<td class="flight-type-cell">%s</td>' % escape_html(row["aircraft_type_label"]),
            _when_cell_html(row["raw_ts"], now),
        )
        # The stable event identity lets the refresh loop tell a new row from
        # one that only moved; the row at `anchor_index` is where the no-script
        # Load more link lands.
        body_rows.append(
            '<tr class="%s" data-flight-row %s%s>%s</tr>'
            % (row_class, _row_facts(row, index),
               ' id="%s"' % _NEW_ROWS_ANCHOR if index == anchor_index else "",
               "".join(cells)))

    return (
        '<div class="data-table-wrap" data-flights-view tabindex="0" role="region" '
        'aria-label="%s">'
        '<table class="data-table data-table--flights">'
        "%s<thead><tr>%s</tr></thead>"
        "<tbody>%s</tbody>"
        "</table>"
        "</div>"
    ) % (escape_html(i18n.t(SCROLLER_ARIA_LABEL)), _COLGROUP_HTML, header_cells,
           "".join(body_rows))


def _row_ident_html(row):
    """The call sign (or the hex, with the no-call-sign note) as visually
    hidden text: it is not drawn in the row, but a screen reader and the page's
    text still carry it."""
    if row["callsign"]:
        ident = escape_html(row["callsign"])
    elif row["hex"]:
        ident = '%s <span class="history-card__note">%s</span>' % (
            escape_html(row["hex"]), escape_html(i18n.t(NO_CALLSIGN_NOTE_TEXT)))
    else:
        return ""
    return '<span class="history-card__callsign mono visually-hidden">%s</span> ' % ident


def _row_label_html(row):
    """The row's title: the airline. The call sign is not drawn; it stays in the row's
    search text, as visually hidden text and in the picture link's accessible name."""
    airline = row["airline_label"]
    if airline == AIRLINE_FALLBACK_TEXT:
        airline = i18n.t(AIRLINE_FALLBACK_TEXT)
    return '%s<span class="history-card__airline">%s</span>' % (
        _row_ident_html(row), escape_html(airline))


def _direction_html(row):
    """The direction as a drawn icon (an arrow over a runway line) followed by the same
    word as visually hidden text, so a screen reader still hears "Departing" or
    "Arriving". Any other confirmed state (overhead, say) has no icon and is only spoken."""
    state = row.get("confirmed_state")
    if not state:
        return ""
    icon = _DIRECTION_ICONS.get(row.get("state_raw"))
    return '<span class="history-card__dir">%s<span class="visually-hidden">%s</span> </span>' % (
        layout.icon_html(icon, 18) if icon else "", escape_html(state))


def _route_line_html(row, say_missing=False):
    """The one route line: the direction icon, then the two airport codes with a chevron
    between them. With no route the line carries the shared "Route unavailable" wording
    when `say_missing` (the desktop table) and nothing but the direction otherwise (the
    phone row)."""
    origin, destination = row.get("origin"), row.get("destination")
    if origin and destination:
        codes = (
            '<span class="history-card__code">%s</span>'
            '<span class="history-card__arrow" aria-hidden="true"></span>'
            '<span class="history-card__code">%s</span>'
        ) % (escape_html(origin), escape_html(destination))
    elif say_missing:
        codes = '<span class="history-card__code">%s</span>' % escape_html(row["route_label"])
    else:
        codes = ""
    direction = _direction_html(row)
    return '<span class="history-card__route">%s%s</span>' % (direction, codes) if (
        direction or codes) else ""


def _row_value_html(row, now, dated=True):
    """The trailing value: the local clock time over the live relative age. Under a day
    grouping the group's label carries the date, so the row shows the clock alone; under
    any other order the row dates itself."""
    parsed = layout.parse_iso(row["raw_ts"]) if row["raw_ts"] else None
    if parsed is None:
        clock = escape_html(row["raw_ts"] or i18n.t(_CLOCK_CELL_FALLBACK))
        age = ""
    else:
        reference = parsed if dated else layout.parse_iso(now)
        clock = escape_html(layout.local_clock_text(parsed, reference))
        age = ('<span class="time-value time-value__age">%s</span>'
               % layout.relative_time_html(row["raw_ts"], now)
               if layout.age_seconds(row["raw_ts"], now) is not None else "")
    return (
        '<span class="history-card__when"><span class="time-value time-value--primary">%s'
        "</span>%s</span>"
    ) % (clock, age)


def _history_card_html(row, index, now, anchor_index=None, dated=True):
    """One flight as a two-line row: at the left the archived render's thumbnail
    (the control that opens it); the airline over the route line with its direction
    icon, and the clock over the age at the right. The row at `anchor_index` carries the
    id the Load more link scrolls to."""
    attrs = '%s%s' % (
        _row_facts(row, index),
        ' id="%s"' % _NEW_CARD_ANCHOR if index == anchor_index else "")
    return ui_groups.row(
        label_html=_row_label_html(row),
        detail_html=_route_line_html(row), value_html=_row_value_html(row, now, dated),
        lead_html=row.get("view_panel_thumb_html", ""),
        extra_class="history-card", attrs=attrs)


def _card_group_key(row, sort):
    """What a phone group is named by under `sort`: the airline or the direction
    of its rows, else None (the group is named by the sort itself)."""
    if sort == history_query.SORT_AIRLINE:
        label = row["airline_label"]
        return i18n.t(AIRLINE_FALLBACK_TEXT) if label == AIRLINE_FALLBACK_TEXT else label
    if sort == history_query.SORT_DIRECTION:
        return row["confirmed_state"] or None
    return None


def _history_cards_html(formatted_rows, now=None, anchor_index=None, dated=True, group_label="",
                        sort=None, first=0):
    """The phone representation, built from the same `formatted_rows` list
    `_history_table_html()` consumes. Newest or oldest first it is one glass
    group per Paris calendar day (the day is its section label); sorted by
    airline or direction it is one group per run of rows sharing that value,
    named by it; under any other order one group named `group_label`. A row
    whose timestamp cannot be dated joins the open group. Returns "" for an
    empty list. Must render as a DOM sibling immediately before the desktop
    table: style.css's `.history-cards ~ .data-table-wrap` breakpoint toggle
    depends on this order. `first` is the list position of the first row given
    (0 for a whole list); the group ids start from it, so the groups of a later
    part of the list never repeat an id of the part before it."""
    if not formatted_rows:
        return ""
    today = paris_day(now)
    days: list[tuple[Any, Any, list[str]]] = []
    current_day = None
    current_key = None
    for index, row in enumerate(formatted_rows, first):
        day = paris_day(row["raw_ts"]) if dated else None
        key = None if dated else _card_group_key(row, sort)
        if day is not None and day != current_day or not days or (
                key is not None and key != current_key):
            current_day = day if day is not None else current_day
            current_key = key
            days.append((day, key, []))
        days[-1][2].append(_history_card_html(row, index, now, anchor_index, dated))
    groups = []
    for number, (day, key, items) in enumerate(days):
        if day is not None:
            label = day_label(day, today)
        else:
            label = key or group_label or i18n.t(PAGE_TITLE)
        groups.append(ui_groups.group(
            "".join(items), label=label, label_id="history-day-%d" % (first + number),
            extra_class="history-day", attrs="data-filter-day-group"))
    return '<div class="history-cards" data-flights-view>%s</div>' % "".join(groups)


_SHOWN_COUNT_TEXT = i18n.msg("flights.flights_shown", "%d flights shown")
_LOAD_MORE_TEXT = i18n.msg("flights.load_more", "Load more")


# The display-preference cookie: which presentation of the list the browser
# shows at its width, `LAYOUT_CARDS` below the wide breakpoint and
# `LAYOUT_TABLE` from it. The page script writes it from the screen width; the
# server compares it with these two words only, never echoes it, and serves
# both lists (the stylesheet hides one) for anything else. Must equal
# LAYOUT_COOKIE and its two values in companion/static/list-filter.js.
LAYOUT_COOKIE_NAME = "sp_flights_layout"
LAYOUT_CARDS = "cards"
LAYOUT_TABLE = "table"
LAYOUTS = (LAYOUT_CARDS, LAYOUT_TABLE)


def layout_from_cookies(cookies):
    """The presentation the cookies name (`LAYOUT_CARDS` or `LAYOUT_TABLE`), or
    None for a missing cookie or any value outside the two words."""
    if not isinstance(cookies, dict):
        return None
    value = cookies.get(LAYOUT_COOKIE_NAME)
    return value if value in LAYOUTS else None


def _load_more_html(shown, view, pages, list_layout=None):
    """The end-of-list block: how many flights are shown and a Load more
    link to the next page of history. A plain link (`?more=`), so it works
    without a script; it returns to the first new row. There is one link for
    each representation of the list served (see `_NEW_ROWS_ANCHOR`): both
    when `list_layout` is None, where the stylesheet shows the one that
    matches the viewport, else the one of that presentation."""
    text = escape_html(i18n.t(_LOAD_MORE_TEXT))
    links = "".join(
        '<a class="history-more__link history-more__link--%s" href="%s" data-flights-more>%s</a>'
        % (kind, escape_html(view_href(view, pages + 1, anchor)), text)
        for kind, anchor in ((LAYOUT_CARDS, _NEW_CARD_ANCHOR), (LAYOUT_TABLE, _NEW_ROWS_ANCHOR))
        if list_layout in (None, kind))
    return (
        '<div class="history-more" data-history-more data-flights-view>'
        '<p class="text-label history-more__count" role="status">%s</p>%s</div>'
    ) % (escape_html(i18n.t(_SHOWN_COUNT_TEXT) % shown), links)


def _list_html(formatted_rows, view, result, pages, now, first=0, list_layout=None):
    """The cards, the table and the Load more block for the flights shown.
    `formatted_rows` is the list from position `first` on (the whole list
    by default). `list_layout` names the one presentation the browser shows
    (`LAYOUT_CARDS` or `LAYOUT_TABLE`): only that list is served. None serves
    both, and the stylesheet hides the one the width does not show."""
    dated = view.sort in (history_query.SORT_NEWEST, history_query.SORT_OLDEST)
    shown = first + len(formatted_rows)
    anchor_index = min(pages * HISTORY_ROW_LIMIT, shown - 1) if pages else None
    group_label = i18n.t(dict(_SORT_TEXTS)[view.sort])
    # Cards render before the table: style.css's
    # `.history-cards ~ .data-table-wrap` sibling-combinator
    # toggle depends on this DOM order.
    cards = "" if list_layout == LAYOUT_TABLE else _history_cards_html(
        formatted_rows, now, anchor_index, dated, group_label, view.sort, first)
    table = "" if list_layout == LAYOUT_CARDS else _history_table_html(
        formatted_rows, now, anchor_index, dated, first)
    return cards + table + (
        _load_more_html(shown, view, pages, list_layout) if result.has_more else "")
