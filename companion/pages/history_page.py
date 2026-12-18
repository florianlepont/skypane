# SPDX-License-Identifier: AGPL-3.0-only
"""The Flights page: a compact log of the latest aircraft the frame has
shown, built from `server.history_db.recent_runway_events()`, reusing
`server.plane.render`'s presentation-only mappings
(`display_airline_name()`, `_TYPE_DISPLAY_LABELS`) so this page and the
physical panel describe the same flight with the same words.

This module holds the query, the archived-picture thumbnails and the
lightbox, the search, sort and direction controls, and the page and list
fragment renderers. The list markup (the rows, the cards, the table and
the Load more block) is in `companion.pages.flights_list`, whose names
are importable from here.

Every database access goes through `_safe_query()`, so a missing or
locked database degrades to the unavailable copy instead of raising.
`layout.data_table()` escapes every cell value and cannot host the
row-level picture link, so `flights_list` builds its own table markup,
matching `data_table()`'s CSS classes and escaping every cell through
`escape_html()`.
"""
import re
from datetime import datetime, timezone

import companion.device_scope as device_scope
import companion.flight_card as flight_card
import companion.health_signals as health_signals
import companion.history_query as history_query
import companion.illustration_normalize as illustration_normalize
import companion.i18n as i18n
from companion.layout import escape_html
import companion.layout as layout
import companion.page_context as page_context
import companion.prefs as prefs
import companion.ui.components as ui_components
import companion.ui.filter as ui_filter
import companion.ui.groups as ui_groups
import companion.ui.time as ui_time
from server import history_db
from server.plane import illustrations
from server.plane import name_overrides
# The Flights list markup lives in flights_list.py; every name stays importable from this
# page for the callers and tests that name it here.
from companion.pages.flights_list import (  # noqa: F401
    AIRLINE_FALLBACK_TEXT,
    CELL_PRIMARY_CLASS,
    CELL_SECONDARY_CLASS,
    CELL_SEPARATOR_CLASS,
    CELL_SEPARATOR_TEXT,
    HISTORY_ROW_LIMIT,
    LAYOUTS,
    LAYOUT_CARDS,
    LAYOUT_COOKIE_NAME,
    LAYOUT_TABLE,
    MORE_PARAM,
    NO_CALLSIGN_NOTE_TEXT,
    PAGE_TITLE,
    ROUTE_FALLBACK_TEXT,
    SCROLLER_ARIA_LABEL,
    _CLOCK_CELL_FALLBACK,
    _COLGROUP_HTML,
    _CONFIRMED_STATE_LABELS,
    _DAY_TODAY_LABEL,
    _DAY_YESTERDAY_LABEL,
    _DIRECTION_ICONS,
    _HEADERS,
    _HEADER_AIRCRAFT_TEXT,
    _HEADER_FLIGHT_TEXT,
    _HEADER_ROUTE_TEXT,
    _HEADER_WHEN_TEXT,
    _LOAD_MORE_TEXT,
    _NEW_CARD_ANCHOR,
    _NEW_ROWS_ANCHOR,
    _NO_FLIGHTS_BODY,
    _NO_FLIGHTS_HEADING,
    _PICTURE_HEADER_TEXT,
    _SHOWN_COUNT_TEXT,
    _SORT_TEXTS,
    _TABLE_COLUMN_COUNT,
    _card_group_key,
    _confirmed_state_label,
    _day_separator_row_html,
    _direction_html,
    _filter_kind_attr,
    _filter_text_attr,
    _flight_cell_html,
    _history_card_html,
    _history_cards_html,
    _history_table_html,
    _list_html,
    _load_more_html,
    _merged_cell,
    _route_line_html,
    _row_facts,
    _row_ident_html,
    _row_identity,
    _row_label_html,
    _row_value_html,
    _when_cell_html,
    day_label,
    format_event_row,
    layout_from_cookies,
    paris_day,
    view_href,
)

# The most Load more steps `?more=` may ask for: bounded so a hand-edited value
# cannot ask for the whole table.
MAX_MORE_PAGES = 19
_FORM_ID = "flights_form"

LIGHTBOX_ARIA_LABEL = i18n.msg(
    "flights.picture_shown_on_the_frame", "Picture shown on the frame")

_GALLERY_ROUTE_PREFIX = "/gallery/"

# server/polling/cycle_history.py's _save_to_gallery() names each gallery file
# `now_iso.replace(":", "-") + ".png"`, sanitising every colon, not just
# the time portion. A naive full-string reversal would also mangle the
# date portion's own hyphens, so this regex only matches the time+offset
# portion after the first "T".
_GALLERY_TIME_PATTERN = re.compile(
    r"^(\d{2})-(\d{2})-(\d{2})([+-]\d{2})-(\d{2})$")


def _gallery_name_to_iso(name):
    """Reverses `_save_to_gallery()`'s ':' -> '-' filename sanitisation,
    or returns `None` (never raising) on any name that doesn't match the
    expected shape. `matching_gallery_entry()` skips any entry it cannot
    recover a timestamp from.
    """
    stem = name[:-4] if name.endswith(".png") else name
    if "T" not in stem:
        return None
    date_part, _, time_part = stem.partition("T")
    match = _GALLERY_TIME_PATTERN.match(time_part)
    if not match:
        return None
    hh, mm, ss, tz_sign_hh, tz_mm = match.groups()
    return "%sT%s:%s:%s%s:%s" % (date_part, hh, mm, ss, tz_sign_hh, tz_mm)


# Duplicated from health_page.py's HEALTH_UNAVAILABLE_TEXT rather than
# imported: page modules cannot import each other.
_HISTORY_UNAVAILABLE_TEXT = i18n.msg(
    "flights.the_flight_list_is_temporarily_unavailable_try",
    "The flight list is temporarily unavailable — try again in a minute.")


# "%s" is the row's callsign (or fallback): a page of ~50 identical
# "View picture" links would otherwise share one accessible name.
_VIEW_PICTURE_OF_TEMPLATE = i18n.msg("flights.view_picture_of", "View picture of %s")


# The one marker and the one guarded read shared with the Health page: it
# distinguishes "query raised a database error" from "query succeeded,
# legitimately empty".
_DB_UNAVAILABLE = health_signals._DB_UNAVAILABLE
_safe_query = health_signals._safe_query

# Driven client-side by list-filter.js's shared data-filter-* attribute
# contract. No hyphen in this id: WebKit/Safari renders a contacts
# autofill suggestion for a name-less search input whose id contains a
# hyphen, and ignores autocomplete="off" in that case — the underscore
# form is safe since the documented trigger is the hyphen character
# specifically.
_FILTER_INPUT_ID = "history_filter_input"
_FILTER_PLACEHOLDER_TEXT = i18n.msg(
    "flights.search_placeholder", "Callsign, airline, airport…")
_FILTER_CHIPS_LEGEND = i18n.msg("flights.filter_direction", "Filter by direction")
_CHIP_ALL_TEXT = i18n.msg("flights.chip_all", "All")
_CHIP_DEPARTURES_TEXT = i18n.msg("flights.chip_departures", "Departures")
_CHIP_ARRIVALS_TEXT = i18n.msg("flights.chip_arrivals", "Arrivals")
_FILTER_LABEL_TEXT = i18n.msg(
    "flights.filter_flights", "Filter flights")
_FILTER_EMPTY_HEADING = i18n.msg("flights.no_matching_flights", "No matching flights")
_FILTER_EMPTY_BODY_TEMPLATE = i18n.msg(
    "flights.try_a_different_search_or_clear_filter_to_see",
    "Try a different search, or Clear filter to see all %d flights.")
_SORT_LABEL = i18n.msg("flights.sort_by", "Sort by")
_APPLY_TEXT = i18n.msg("flights.apply_filters", "Apply")
_INFO_LABEL = i18n.msg("flights.info_label", "About this list")
_INFO_DIRECTIONS_TEXT = i18n.msg(
    "flights.info_directions", "Departures took off from the runway; arrivals landed on it.")
_INFO_FOLDED_TEXT = i18n.msg(
    "flights.info_folded", "A plane seen twice in a row is listed once.")
_OF_TOTAL_TEXT = i18n.msg("flights.count_of_total", "%d of %d flights")
_NO_MATCH_TEXT = i18n.msg("flights.matches_none", "No flight matches")
_TOTAL_TEXT = i18n.msg("flights.count_many", "%d flights")
# The whole history is not one day: the line says since when it counts, so it
# never reads as the day's count Home shows.
_TOTAL_SINCE_TEXT = i18n.msg("flights.count_since", "%d flights since %s")
_TOTAL_TODAY_TEXT = i18n.msg("flights.count_today", "%d flights today")
_TOTAL_ONE_TEXT = i18n.msg("flights.count_one", "1 flight")
_TOTAL_NONE_TEXT = i18n.msg("flights.count_none", "No flights")


def _row_name(callsign, hex_value):
    """The value substituted for the `%s` in `_VIEW_PICTURE_OF_TEMPLATE`:
    the row's callsign, falling back to its hex and finally to
    `NO_CALLSIGN_NOTE_TEXT`, so a row with neither never leaves the
    accessible name with a dangling "of ".
    """
    return callsign or hex_value or i18n.t(NO_CALLSIGN_NOTE_TEXT)


LIGHTBOX_DIALOG_ID = "panel-lookup-dialog"
LIGHTBOX_CAPTION_TEMPLATE = i18n.msg("flights.picture_from", "Picture from %s")
# LIGHTBOX_DIALOG_ID and the three data-view-panel-* attribute names
# below must equal panel-lookup.js's own literals exactly (duplicated,
# not imported: a page module has no import path to a static script),
# pinned by test_view_pages.py's three-file DOM-contract guard.
_VIEW_PANEL_SRC_ATTR = "data-view-panel-src"
_VIEW_PANEL_CAPTION_ATTR = "data-view-panel-caption"
_VIEW_PANEL_CLOSE_ATTR = "data-view-panel-close"


# Shown for a selected device that has no recorded flights yet.
DEVICE_EMPTY_HEADING = i18n.msg(
    "flights.device_empty_heading", "No history for this frame yet")
DEVICE_EMPTY_BODY = i18n.msg(
    "flights.device_empty_body",
    "Flights and checks appear here after the first poll.")

# The phone card's artwork is shared with Home's recent-flight tiles through
# companion/flight_card.py.
ILLUSTRATION_ROUTE_PREFIX = flight_card.ILLUSTRATION_ROUTE_PREFIX


# The poll cycle that records a flight is also the one that archives the
# render showing it, so a render that belongs to a flight is stamped within
# a few seconds of it. A render outside this window shows some other
# moment, however close in time it looks.
GALLERY_MATCH_BEFORE_S = 90
GALLERY_MATCH_AFTER_S = 10


def matching_gallery_entry(entries, row_ts):
    """The `(filename, iso)` pair from `entries` archived within the match
    window of `row_ts` (closest first), or `None` when no archived render
    can belong to that flight. Comparison is always between parsed
    timezone-aware `datetime` values, never raw strings: gallery filenames
    carry a local UTC offset while history timestamps are UTC-suffixed, so a
    lexicographic compare would mis-rank across an offset boundary.
    """
    if not row_ts:
        return None
    try:
        row_dt = datetime.fromisoformat(row_ts)
    except ValueError:
        return None

    best = None
    best_gap = None
    for name in entries or []:
        iso = _gallery_name_to_iso(name)
        if iso is None:
            continue
        try:
            gap = (row_dt - datetime.fromisoformat(iso)).total_seconds()
        except (ValueError, TypeError):
            continue
        if not -GALLERY_MATCH_AFTER_S <= gap <= GALLERY_MATCH_BEFORE_S:
            continue
        if best_gap is None or abs(gap) < best_gap:
            best = (name, iso)
            best_gap = abs(gap)
    return best


def lightbox_caption_text(iso):
    """The lightbox caption for a gallery entry's ISO timestamp: a
    humanised local-time form ("Picture from 3 Sep 23:38"), falling
    back to the raw ISO value when it does not parse. Plain text;
    callers escape it. The day/month prefix is built here (rather than
    through `local_clock_text()`'s own day/month branch, which never
    runs without a `now`) using the same `prefs.current_lang()`
    membership test that function applies internally.
    """
    parsed = layout.parse_iso(iso)
    if parsed is None:
        return i18n.t(LIGHTBOX_CAPTION_TEMPLATE) % iso
    local = parsed.astimezone(layout.display_zone()) if parsed.tzinfo else parsed
    month_abbr = layout._MONTH_ABBR_FR if prefs.current_lang() == "fr" else layout._MONTH_ABBR
    when = "%d %s %s" % (
        local.day, month_abbr[local.month - 1], layout.local_clock_text(parsed, None))
    return i18n.t(LIGHTBOX_CAPTION_TEMPLATE) % when


def _view_panel_attrs(name, iso, row_name):
    """The attributes both picture-link variants share: the real
    `/gallery/` href, the two `data-view-panel-*` trigger attributes
    panel-lookup.js reads, and the per-row accessible name.
    """
    src = escape_html(device_scope.scoped(_GALLERY_ROUTE_PREFIX + name))
    caption = lightbox_caption_text(iso)
    return 'href="%s" %s="%s" %s="%s" aria-label="%s"' % (
        src,
        _VIEW_PANEL_SRC_ATTR, src,
        _VIEW_PANEL_CAPTION_ATTR, escape_html(caption),
        escape_html(i18n.t(_VIEW_PICTURE_OF_TEMPLATE) % row_name),
    )


def _view_panel_thumb_html(name, iso, row_name):
    """A row's lead control: a real link to the archived render (so it works without script;
    panel-lookup.js, when present, shows the same image in the shared lightbox instead),
    drawn as the render's thumbnail. `name` becomes the link target and the trigger source
    attribute; `iso` is formatted through `LIGHTBOX_CAPTION_TEMPLATE` into the caption
    attribute. The image carries no text of its own, so the `aria-label` (which names the
    call sign) alone names the control.
    """
    src = escape_html(device_scope.scoped(_GALLERY_ROUTE_PREFIX + name))
    return (
        '<a class="history-card__thumb flight-picture-link" %s>'
        '<img class="history-card__thumb-image" src="%s" alt="" width="56" height="36" '
        'loading="lazy" decoding="async" fetchpriority="low">'
        '</a>'
    ) % (_view_panel_attrs(name, iso, row_name), src)


# The stand-in is drawn at most 72 CSS px wide: the smallest served variant covers a
# 3x phone screen and a 2x desktop one.
STAND_IN_THUMB_WIDTH = min(illustration_normalize.THUMBNAIL_WIDTHS)


def _stand_in_thumb_html(row, state_dir):
    """The phone row's lead when no archived render belongs to the flight:
    the airline's own illustration when it has one, else a neutral plane
    icon. Neither is a link, so nothing claims to be a picture of the flight."""
    airline = row.get("airline_raw")
    key = illustrations.normalise_airline_key(airline) if airline else None
    key = illustrations.display_key(key, state_dir) if key else None
    if key:
        # The 44px box never needs the full-size picture: ask for the
        # small variant, with the override's mtime so a replaced picture
        # is not served from the browser cache.
        src = escape_html(device_scope.scoped(
            flight_card.ILLUSTRATION_ROUTE_PREFIX + key + ".png")
            + illustration_normalize.thumbnail_query(
                illustration_normalize.cache_buster(key, state_dir),
                STAND_IN_THUMB_WIDTH))
        return (
            '<span class="history-card__thumb history-card__thumb--illustration">'
            '<img class="history-card__thumb-image" src="%s" alt="" width="56" '
            'height="36" loading="lazy" decoding="async" fetchpriority="low"></span>'
        ) % src
    return (
        '<span class="history-card__thumb history-card__thumb--none" '
        'aria-hidden="true">%s</span>' % layout.icon_html("icon-plane", 20))


# Owned by companion/i18n_fr/airlines.py, not flights.py — the same id
# airlines_page.py's own lightbox close button uses.
_CLOSE_TEXT = i18n.msg("airlines.close", "Close")


def _lightbox_html():
    """The single shared lightbox `<dialog>`, emitted once per page by
    `render()`, only when at least one row carries a trigger button.
    Its image src/alt and caption text are written by
    `panel-lookup.js` on trigger click; this function only emits the
    empty shell and the close button.
    """
    return (
        '<dialog class="lightbox lightbox--picture" id="%s" aria-label="%s">'
        '<img class="lightbox__image" alt="">'
        '<p class="lightbox__caption text-label"></p>'
        '<button type="button" class="btn btn--secondary" %s>%s</button>'
        "</dialog>"
    ) % (LIGHTBOX_DIALOG_ID, escape_html(i18n.t(LIGHTBOX_ARIA_LABEL)),
         _VIEW_PANEL_CLOSE_ATTR, escape_html(i18n.t(_CLOSE_TEXT)))


def more_pages(raw):
    """The `?more=` value as a page count in [0, MAX_MORE_PAGES]; anything
    that is not a plain non-negative integer is 0."""
    text = str(raw or "").strip()
    if not text.isdigit() or len(text) > 3:
        return 0
    return min(int(text), MAX_MORE_PAGES)


def history_result(conn, view, pages, airline_names=None):
    """The page of flights for `view` (the search, direction and sort the
    address carries) and `pages` Load more steps: see `history_query.select`.
    Storage keeps every event; a pass stored twice is one flight here, as on
    Home."""
    return history_query.select(conn, view, pages, HISTORY_ROW_LIMIT, airline_names)


def _chips_html(view, result):
    """The direction chips, each with its number of flights (the search
    applied): radios of the search form (`kind`) that work without a script."""
    chips = (
        ("", i18n.t(_CHIP_ALL_TEXT), result.matched),
        ("departing", i18n.t(_CHIP_DEPARTURES_TEXT), result.counts["departing"]),
        ("arriving", i18n.t(_CHIP_ARRIVALS_TEXT), result.counts["arriving"]),
    )
    return ui_filter.chips_row_html(
        chips, i18n.t(_FILTER_CHIPS_LEGEND),
        (history_query.KIND_PARAM, view.kind, 'data-flights-auto data-flights-key="kind-{kind}"'))


def _sort_html(view):
    """The sort as the shared radio menu of the search form: it works without a
    script (the Apply button sends it) and with one it reorders in place."""
    return ui_filter.sort_menu_html(
        history_query.SORT_PARAM, _SORT_TEXTS, view.sort, _SORT_LABEL,
        ' data-flights-auto data-flights-key="sort"', ' data-flights-key="sort"')


def _info_html():
    return ui_filter.info_menu_html(
        _INFO_LABEL, '<p class="text-body">%s</p><p class="text-body">%s</p>' % (
            escape_html(i18n.t(_INFO_DIRECTIONS_TEXT)), escape_html(i18n.t(_INFO_FOLDED_TEXT))))


def _matches_html(view, result):
    """How many flights the page lists, under the controls: "N flights" for
    the whole history, "N of M flights" once a search or a direction narrows it
    ("No flight matches" when nothing does)."""
    listed = result.counts[view.kind] if view.kind else result.matched
    narrowed = bool(view.q or view.kind)
    if listed == 0:
        text = i18n.t(_NO_MATCH_TEXT if narrowed else _TOTAL_NONE_TEXT)
    elif narrowed:
        text = i18n.t(_OF_TOTAL_TEXT) % (listed, result.total)
    elif listed == 1:
        text = i18n.t(_TOTAL_ONE_TEXT)
    else:
        text = _total_text(listed, result.oldest_ts)
    return ui_filter.count_line_html(text, attrs=" data-flights-view")


def _total_text(listed, oldest_ts):
    """"N flights since 12 Dec", "N flights today" when the history starts
    today, or "N flights" when the oldest time cannot be read."""
    oldest = layout.parse_iso(oldest_ts) if oldest_ts else None
    if oldest is None:
        return i18n.t(_TOTAL_TEXT) % listed
    if oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=timezone.utc)
    zone = ui_time.display_zone()
    local = oldest.astimezone(zone)
    if local.date() == layout.parse_iso(history_db.utc_now_iso()).astimezone(zone).date():
        return i18n.t(_TOTAL_TODAY_TEXT) % listed
    return i18n.t(_TOTAL_SINCE_TEXT) % (
        listed, "%d %s" % (local.day, ui_time.month_abbr(local.month)))


def _controls_html(view, result):
    """The shared filter controls under the title: the search, the sort and
    the info on one row, the direction chips on the next. One GET form the
    server answers, so Enter, a chip or the Apply button sends all of them."""
    return ui_filter.controls_html(
        device_scope.scoped(layout.FLIGHTS_ROUTE),
        ui_filter.server_search_html(
            _FILTER_INPUT_ID, i18n.t(_FILTER_LABEL_TEXT), i18n.t(_FILTER_PLACEHOLDER_TEXT),
            history_query.Q_PARAM, view.q,
            view_href(history_query.View("", view.kind, view.sort))),
        _sort_html(view), _info_html(), _chips_html(view, result), i18n.t(_APPLY_TEXT),
        attrs=' id="%s" data-flights-form' % _FORM_ID,
        extra_html=ui_filter.list_offline_template_html())


def _synced_controls_html(view, result):
    """The parts of the controls a script replaces after every answer, the
    sort menu (it names the order) and the chips (they carry the counts),
    followed by the line that counts the flights."""
    return _sort_html(view) + _chips_html(view, result) + _matches_html(view, result)


def _empty_html(view, result):
    """The card shown when the search or the direction matches nothing: the
    heading, the body quoting how many flights the whole history holds and a
    Clear link (a plain address, so it works without a script) that drops the
    search and the direction and keeps the sort."""
    clear = view_href(history_query.View("", "", view.sort))
    return ui_filter.filter_empty_html(
        i18n.t(_FILTER_EMPTY_HEADING), i18n.t(_FILTER_EMPTY_BODY_TEMPLATE) % result.total,
        ui_components.button_html(
            i18n.t(ui_filter.FILTER_CLEAR_TEXT), "secondary", href=clear, attrs=" data-flights-clear"),
        "data-flights-empty data-flights-view")


def _picture_for(row, gallery_entries):
    """The `(filename, iso)` of the render that belongs to this flight, or
    `None`. A row that stores its render names it (and has none once the
    gallery has pruned that file, or when its cycle archived none); only a
    row from before the name was stored falls back to the timestamp window."""
    stored = row.get("gallery_name")
    if stored is None:
        return matching_gallery_entry(gallery_entries, row["raw_ts"])
    iso = _gallery_name_to_iso(stored) if stored in (gallery_entries or ()) else None
    return (stored, iso) if iso else None


def _attach_pictures(formatted_rows, gallery_entries, state_dir):
    """Stores each row's picture link and thumbnail. Only the render stored
    with the flight (or, for an older row, one stamped within the match
    window) counts as its picture; any other flight gets no link and a
    stand-in thumbnail (the airline's illustration, else a plane icon)."""
    for row in formatted_rows:
        match = _picture_for(row, gallery_entries)
        row_name = _row_name(row["callsign"], row["hex"])
        row["has_picture"] = match is not None
        row["view_panel_thumb_html"] = (
            _view_panel_thumb_html(match[0], match[1], row_name) if match
            else _stand_in_thumb_html(row, state_dir))


# What a script may ask of the list instead of the whole page (`?part=`):
# the list as the address describes it, or only the flights of the last
# Load more step.
PART_PARAM = "part"
PART_LIST = "list"
PART_NEW = "new"
PARTS = (PART_LIST, PART_NEW)


def _query(ctx):
    """`(now, view, pages, result)` for the request `ctx` carries."""
    now = ctx.now or history_db.utc_now_iso()
    names = name_overrides.names_by_prefix(ctx.name_overrides)
    pages = more_pages(ctx.history_more)
    view = history_query.parse_view(ctx.history_query)
    result = _safe_query(
        ctx.state_dir, lambda conn: history_result(conn, view, pages, names))
    return now, view, pages, result


def render_part(ctx, part):
    """The list alone, with no page around it, for the script that puts it in
    the page: every element a filter, a sort or a search replaces
    (`PART_LIST`), or the flights of the last Load more step with the Load
    more block (`PART_NEW`). That part starts one flight early, on the last
    flight the page already shows: the script finds by it the group the next
    flights continue. "" when there is nothing to answer with; the script
    then loads the plain page."""
    ctx = page_context.coerce(ctx)
    now, view, pages, result = _query(ctx)
    if result is _DB_UNAVAILABLE or result.total <= 0:
        return ""
    first = pages * HISTORY_ROW_LIMIT - 1 if part == PART_NEW and pages else 0
    formatted_rows = [format_event_row(row, now) for row in result.rows[first:]]
    _attach_pictures(formatted_rows, ctx.gallery_entries or [], ctx.state_dir)
    if first:
        return _list_html(
            formatted_rows, view, result, pages, now, first, ctx.flights_layout) if (
                len(formatted_rows) > 1) else ""
    if not formatted_rows:
        return _synced_controls_html(view, result) + _empty_html(view, result)
    return _synced_controls_html(view, result) + _list_html(
        formatted_rows, view, result, pages, now, 0, ctx.flights_layout)


def render(ctx):
    ctx = page_context.coerce(ctx)
    now, view, pages, result = _query(ctx)
    available = result is not _DB_UNAVAILABLE
    has_history = available and result.total > 0

    # Flights stays on the self-refreshing loop without showing a
    # freshness line: freshness.js returns at its first guard on any page
    # with no [data-loaded-at], so the silent marker is what keeps it on
    # the loop.
    header = layout.page_header(
        i18n.t(PAGE_TITLE), freshness_html=layout.refresh_marker_html(now))

    if not available:
        body = ui_groups.group_panel('<p class="text-body">%s</p>' % escape_html(
            i18n.t(_HISTORY_UNAVAILABLE_TEXT)))
        return header + body
    if not has_history:
        device = ctx.device
        heading, text = (
            (DEVICE_EMPTY_HEADING, DEVICE_EMPTY_BODY)
            if device is not None
            else (_NO_FLIGHTS_HEADING, _NO_FLIGHTS_BODY))
        return header + ui_groups.group_panel(layout.empty_state(
            i18n.t(heading), i18n.t(text), compact=True))

    formatted_rows = [format_event_row(row, now) for row in result.rows]
    _attach_pictures(formatted_rows, ctx.gallery_entries or [], ctx.state_dir)
    inner = _controls_html(view, result) + _matches_html(view, result)
    if formatted_rows:
        inner += _list_html(formatted_rows, view, result, pages, now, 0, ctx.flights_layout)
    else:
        inner += _empty_html(view, result)
    lightbox = _lightbox_html() if any(r["has_picture"] for r in formatted_rows) else ""
    return header + inner + lightbox
