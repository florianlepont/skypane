# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Which planes?" step: one choice, then two pages per way.

- Around me: "Where is the frame?" (an address typed and looked up by the
  browser, or the browser's own position), then "How far?": the map fills
  the screen with the circle at true scale and a floating card holds a free
  2 to 28 km slider and Continue.
- An airport: "Which airport?" (the server's catalogue, searched by the
  page), then "Which runway?": the airport's map fills the screen with the
  chosen runway drawn over it and a floating card holds one button per
  runway and Continue.

Both last pages post one native form to PLACE_ROUTE, saved through the
Location page's own code. Every page is complete without scripts: the
address page offers coordinates instead, the airport search is a GET form,
the slider and the runway buttons are native inputs. The maps and the
address search are the browser's own requests to OpenStreetMap, as on the
Location page (MAP_PAGE_POLICY), with its credit on the map.

Pure markup: addresses, labels and airport names are escaped; coordinates
and ids come from the server's catalogue or were checked by the caller.
"""
import json

from companion import airport_names, detection_summary, i18n, layout, prefs
from companion.pages import wizard_place_art as art, wizard_shell
from companion.ui import base as ui_base
from server import airports, detection

PLACE_ROUTE = "/start/place"
NEAR_ROUTE = PLACE_ROUTE + "/near"
RADIUS_ROUTE = PLACE_ROUTE + "/radius"
AIRPORT_ROUTE = PLACE_ROUTE + "/airport"
RUNWAY_ROUTE = PLACE_ROUTE + "/runway"
STEP = 7
SCRIPT_SRC = ui_base.WIZARD_PLACE_SCRIPT_SRC
MAP_SCRIPTS = (ui_base.LEAFLET_SCRIPT_SRC, SCRIPT_SRC)
MAP_STYLES = (ui_base.LEAFLET_STYLE_HREF,)
RADIUS_MIN = detection.RADIUS_KM_MIN
RADIUS_MAX = detection.RADIUS_KM_MAX
RADIUS_DEFAULT = 9
LABEL_MAX = 60
AIRPORT_RESULTS = 12
OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright"

CHOOSE_TITLE = i18n.msg("wizard.place_title", "Which planes?")
NEAR_CARD = i18n.msg("wizard.place_near", "The ones around me")
NEAR_CARD_LINE = i18n.msg("wizard.place_near_line", "The planes flying over your area.")
AIRPORT_CARD = i18n.msg("wizard.place_airport", "The ones at an airport")
AIRPORT_CARD_LINE = i18n.msg("wizard.place_airport_line", "Take-offs and landings.")
NEAR_TITLE = i18n.msg("wizard.near_title", "Where is the frame?")
ADDRESS_LABEL = i18n.msg("wizard.near_address", "Address")
MY_POSITION = i18n.msg("wizard.near_my_position", "My current position")
MY_POSITION_LABEL = i18n.msg("wizard.near_my_position_label", "your position")
SEARCHING = i18n.msg("wizard.near_searching", "Searching…")
NO_RESULT = i18n.msg("wizard.near_none", "No address found in France.")
SEARCH_FAILED = i18n.msg("wizard.near_failed", "Search is not available right now.")
LOCATE_FAILED = i18n.msg("wizard.near_locate_failed", "Your position is not available.")
NO_SCRIPT = i18n.msg(
    "wizard.near_no_script", "Without scripts, type the frame's coordinates.")
LATITUDE = i18n.msg("wizard.near_latitude", "Latitude")
LONGITUDE = i18n.msg("wizard.near_longitude", "Longitude")
RADIUS_TITLE = i18n.msg("wizard.radius_title", "How far?")
RADIUS_LINE = i18n.msg("wizard.radius_line", "Around %s.")
DISTANCE = i18n.msg("wizard.radius_distance", "Distance")
KM = i18n.msg("wizard.radius_km", "%d km")
AIRPORT_TITLE = i18n.msg("wizard.airport_title", "Which airport?")
AIRPORT_LABEL = i18n.msg("wizard.airport_label", "Airport")
AIRPORT_SEARCH = i18n.msg("wizard.airport_search", "Search")
AIRPORT_NONE = i18n.msg("wizard.airport_none", "No airport found.")
RUNWAY_TITLE = i18n.msg("wizard.runway_title", "Which runway?")
RUNWAY_LINE = i18n.msg("wizard.runway_line", "At %s.")
RUNWAY_GROUP = i18n.msg("wizard.runway_group", "Runway")
CONTINUE = i18n.msg("wizard.place_continue", "Continue")
CREDIT = i18n.msg("wizard.map_credit", "© OpenStreetMap")
MAP_LABEL = i18n.msg("wizard.map_label", "Map")
SAVE_FAILED = i18n.msg(
    "wizard.place_unavailable", "That did not work. Try again in a moment.")
INVALID = i18n.msg("wizard.place_invalid", "This place cannot be used. Choose another one.")

_CHEVRON = (
    '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M6 3.5 L10.5 8 L6 12.5"/></svg>')
_TARGET = (
    '<svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" '
    'stroke-width="1.6" aria-hidden="true"><circle cx="10" cy="10" r="5"></circle>'
    '<circle cx="10" cy="10" r="1.5"></circle>'
    '<path d="M10 2v3M10 15v3M2 10h3M15 10h3" stroke-linecap="round"></path></svg>')


def _t(message):
    return layout.escape_html(i18n.t(message))


def _head(title, line=None):
    return wizard_shell.page_head_html(i18n.t(title), line) if line is not None else (
        '<header class="wizard-head"><h1 class="page-title">%s</h1></header>' % _t(title))


def _error_html(error):
    return "" if error is None else '<p class="field-error" role="alert">%s</p>' % _t(error)


def _doc(title, body, ui_theme, back_href, **kwargs):
    return wizard_shell.document(i18n.t(title), body, STEP, ui_theme, back_href, **kwargs)


def _choice_card(href, drawing, title, line):
    return (
        '<a class="wizard-choice" href="%s">%s<span class="wizard-choice__text">'
        '<span class="wizard-choice__words"><b>%s</b><span>%s</span></span>'
        '<span class="wizard-choice__go" aria-hidden="true">%s</span></span></a>'
    ) % (href, drawing, _t(title), _t(line), _CHEVRON)


def render_choose(ui_theme, back_href):
    """The first page: the two ways, Around me first."""
    body = _head(CHOOSE_TITLE) + '<div class="wizard-choices">%s%s</div>' % (
        _choice_card(NEAR_ROUTE, art.NEAR, NEAR_CARD, NEAR_CARD_LINE),
        _choice_card(AIRPORT_ROUTE, art.AIRPORT, AIRPORT_CARD, AIRPORT_CARD_LINE))
    return _doc(CHOOSE_TITLE, body, ui_theme, back_href)


def _script_strings(**messages):
    """`data-text-*` attributes carrying the translated strings the script shows."""
    return "".join(
        ' data-text-%s="%s"' % (name.replace("_", "-"), _t(message))
        for name, message in messages.items())


def render_near(ui_theme, back_href, error=None):
    """Where is the frame: the address field and My current position, whose
    rows the script fills; coordinates fields without scripts."""
    lang = "fr" if prefs.current_lang() == "fr" else "en"
    body = _head(NEAR_TITLE) + (
        '<section class="wizard-card wizard-near" data-wizard-near data-radius-href="%s" '
        'data-lang="%s"%s><div class="wizard-card__body">'
        '<input class="wizard-near__field" type="search" aria-label="%s" placeholder="%s" '
        'autocomplete="street-address" maxlength="120" hidden data-near-field>'
        '<button type="button" class="wizard-row" hidden data-near-locate>'
        '<span class="wizard-row__chip">%s</span><span class="wizard-row__words"><b>%s</b>'
        '</span><span class="wizard-row__go" aria-hidden="true">%s</span></button>'
        '<div class="wizard-rows" data-near-results aria-live="polite"></div>'
        '<p class="wizard-note" data-near-status role="status"></p>'
        '<form class="wizard-near__manual" method="get" action="%s" data-near-manual>'
        '<p class="wizard-note">%s</p>%s'
        '<label class="wizard-field">%s<input name="lat" inputmode="decimal" required></label>'
        '<label class="wizard-field">%s<input name="lon" inputmode="decimal" required></label>'
        '<button type="submit" class="btn btn--primary">%s</button></form>'
        '</div></section>'
    ) % (
        RADIUS_ROUTE, lang,
        _script_strings(
            searching=SEARCHING, none=NO_RESULT, failed=SEARCH_FAILED,
            locate_failed=LOCATE_FAILED, position=MY_POSITION_LABEL),
        _t(ADDRESS_LABEL), _t(ADDRESS_LABEL), _TARGET, _t(MY_POSITION), _CHEVRON,
        RADIUS_ROUTE, _t(NO_SCRIPT), _error_html(error), _t(LATITUDE), _t(LONGITUDE),
        _t(CONTINUE))
    return _doc(NEAR_TITLE, body, ui_theme, back_href, scripts=(SCRIPT_SRC,),
                shell_class="wizard-shell--near")


def _map_html(**data):
    attrs = "".join(
        ' data-%s="%s"' % (name.replace("_", "-"), layout.escape_html(str(value)))
        for name, value in data.items())
    return (
        '<div class="wizard-map" data-wizard-map role="region" aria-label="%s"%s></div>'
        '<a class="wizard-map__credit" href="%s" target="_blank" rel="noopener noreferrer">'
        '%s</a>'
    ) % (_t(MAP_LABEL), attrs, OSM_COPYRIGHT_URL, _t(CREDIT))


def _sheet(title, line, inner, error):
    return (
        '<form class="wizard-sheet" method="post" action="%s">%s'
        '<div class="wizard-sheet__head"><h1 class="page-title">%s</h1><p>%s</p></div>'
        '%s%s<button type="submit" class="btn btn--primary">%s</button></form>'
    ) % (
        PLACE_ROUTE, layout.csrf_field(), _t(title), layout.escape_html(line), inner,
        _error_html(error), _t(CONTINUE))


def _hidden(name, value):
    return '<input type="hidden" name="%s" value="%s">' % (
        name, layout.escape_html(str(value)))


def render_radius(ui_theme, back_href, lat, lon, label, radius_km=RADIUS_DEFAULT,
                  error=None):
    """How far: the map around (`lat`, `lon`) and the slider; `label` names
    the place in the card's line."""
    line = i18n.t(RADIUS_LINE) % label
    inner = (
        '%s%s%s%s'
        '<div class="wizard-sheet__readout"><span>%s</span><b data-radius-readout '
        'data-template="%s">%s</b></div>'
        '<input class="wizard-sheet__range" type="range" name="radius_km" min="%d" max="%d" '
        'step="1" value="%d" aria-label="%s" data-radius-input>'
        '<div class="wizard-sheet__ends" aria-hidden="true"><span>%s</span><span>%s</span></div>'
    ) % (
        _hidden("mode", detection.POSITION_MODE), _hidden("latitude", "%.6f" % lat),
        _hidden("longitude", "%.6f" % lon), _hidden("place_label", label[:LABEL_MAX]),
        _t(DISTANCE), _t(KM), layout.escape_html(i18n.t(KM) % radius_km),
        RADIUS_MIN, RADIUS_MAX, radius_km, _t(DISTANCE),
        layout.escape_html(i18n.t(KM) % RADIUS_MIN), layout.escape_html(i18n.t(KM) % RADIUS_MAX))
    body = _map_html(kind="radius", lat="%.6f" % lat, lon="%.6f" % lon) + _sheet(
        RADIUS_TITLE, line, inner, error)
    return _doc(RADIUS_TITLE, body, ui_theme, back_href, scripts=MAP_SCRIPTS,
                styles=MAP_STYLES, shell_class="wizard-shell--map")


def _airport_row(airport, shown):
    name = airport_names.display_name(airport)
    search = " ".join((airport.icao, airport.iata, airport.name, name, airport.municipality))
    return (
        '<a class="wizard-row" href="%s?airport=%s" data-search="%s"%s>'
        '<span class="wizard-row__chip">%s</span><span class="wizard-row__words">'
        '<b>%s</b><span>%s</span></span><span class="wizard-row__go" aria-hidden="true">'
        '%s</span></a>'
    ) % (
        RUNWAY_ROUTE, airport.icao, layout.escape_html(search), "" if shown else " hidden",
        layout.escape_html(airport.iata or airport.icao), layout.escape_html(name),
        layout.escape_html(airport.municipality), _CHEVRON)


def render_airport(ui_theme, back_href, query=""):
    """Which airport: the search field and the matching rows. Every airport
    is listed so the script can filter as one types; only the server's
    matches for `query` show without it."""
    matches, _total = airports.search_airports(query, AIRPORT_RESULTS) if query else ([], 0)
    shown = {airport.icao for airport in matches}
    catalogue = sorted(airports.load_catalogue().values(), key=lambda a: a.name)
    rows = "".join(_airport_row(airport, airport.icao in shown) for airport in catalogue)
    none = "" if not query or matches else '<p class="wizard-note">%s</p>' % _t(AIRPORT_NONE)
    body = _head(AIRPORT_TITLE) + (
        '<section class="wizard-card" data-wizard-airport data-limit="%d">'
        '<div class="wizard-card__body"><form class="wizard-search" method="get" action="%s" '
        'role="search"><input type="search" name="q" value="%s" aria-label="%s" '
        'placeholder="%s" maxlength="64" autocomplete="off" data-airport-field>'
        '<button type="submit" class="btn btn--secondary" data-airport-submit>%s</button>'
        '</form><div class="wizard-rows">%s</div>%s</div></section>'
    ) % (
        AIRPORT_RESULTS, AIRPORT_ROUTE, layout.escape_html(query), _t(AIRPORT_LABEL),
        _t(AIRPORT_LABEL), _t(AIRPORT_SEARCH), rows, none)
    return _doc(AIRPORT_TITLE, body, ui_theme, back_href, scripts=(SCRIPT_SRC,))


def _runway_lines(airport):
    return json.dumps([
        {"id": runway.designator, "ends": [list(end) for end in runway.thresholds]}
        for runway in airport.runways], separators=(",", ":"))


def _runway_label(airport, runway):
    """The runway's designator, followed by the name Home and Location give
    it when it has one ("07/25 · Runway 3")."""
    number = detection_summary.LEGACY_PILL_NUMBER.get(
        detection_summary.display_id_for(airport.icao, runway.designator))
    if not number:
        return runway.designator
    return "%s \u00b7 %s" % (
        runway.designator, i18n.t(detection_summary.LEGACY_PILL) % {"number": number})


def render_runway(ui_theme, back_href, airport, chosen, error=None):
    """Which runway: the airport's map with its runways and one button per
    runway, `chosen` checked."""
    buttons = "".join(
        '<label class="wizard-chip"><input type="radio" name="runway" value="%s"%s>'
        '<span>%s</span></label>' % (
            layout.escape_html(runway.designator),
            " checked" if runway.designator == chosen else "",
            layout.escape_html(_runway_label(airport, runway)))
        for runway in airport.runways)
    inner = '%s<fieldset class="wizard-chips"><legend class="visually-hidden">%s</legend>%s' \
        '</fieldset>' % (_hidden("mode", detection.RUNWAY_MODE) + _hidden("airport", airport.icao),
                         _t(RUNWAY_GROUP), buttons)
    body = _map_html(
        kind="runway", lat="%.6f" % airport.lat, lon="%.6f" % airport.lon,
        runways=_runway_lines(airport)) + _sheet(
            RUNWAY_TITLE, i18n.t(RUNWAY_LINE) % airport_names.display_name(airport), inner, error)
    return _doc(RUNWAY_TITLE, body, ui_theme, back_href, scripts=MAP_SCRIPTS,
                styles=MAP_STYLES, shell_class="wizard-shell--map")
