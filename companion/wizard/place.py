# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Which planes?" pages and the save of the chosen place.

Security invariants:
- Same gate as every wizard page (`flow.open_wizard`).
- The coordinates and label in the "How far?" address come from the
  person's own browser; they are checked (numbers inside France, label
  capped and escaped) before they are shown, and the save re-checks
  everything through the Location page's rules
  (`detection_actions.save_place`), for this frame only, with the
  anti-forgery token.
- Map pages and the address page get MAP_PAGE_POLICY: map pictures from
  the tile server, address search from OpenStreetMap's search service,
  the browser's position on request. Nothing else is allowed.
"""
import sqlite3
import urllib.parse

from companion import device_scope, page_policy, route_types
from companion.pages import wizard_place_page as place_page
from companion.wizard import flow, steps
from server import airports, detection, device_config, wizard_state

STEP_KEY = "place"
_SAVE_ERRORS = (OSError, ValueError, PermissionError, sqlite3.Error)


def _query(h):
    query = urllib.parse.urlparse(h.path).query
    return {k: v[0] for k, v in urllib.parse.parse_qs(query).items() if v}


def _gate(handler):
    """Wraps a page handler: the wizard frame, or /start for anyone else and
    for a frame that shows photos (nothing read, nothing saved)."""
    def handle(h, m):
        _principal, device = flow.open_wizard(h)
        if device is None or device_scope.photo_mode(device):
            return h.redirect(steps.START_ROUTE)
        return handler(h, device)
    return handle


def _choose(h, device):
    return h.send_html(200, place_page.render_choose(
        h._resolved_ui_theme(),
        steps.previous_route(STEP_KEY, photo=device_scope.photo_mode(device))))


def _near(h, device):
    return h.send_html(200, place_page.render_near(
        h._resolved_ui_theme(), place_page.PLACE_ROUTE), policy=page_policy.MAP_PAGE_POLICY)


def _coordinate(raw):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if value == value and abs(value) <= 180 else None


def _clean_label(raw):
    text = "".join(ch for ch in str(raw or "") if ch.isprintable()).strip()
    return text[:place_page.LABEL_MAX]


def _radius_page(h, status, lat, lon, label, radius_km=place_page.RADIUS_DEFAULT,
                 error=None):
    return h.send_html(status, place_page.render_radius(
        h._resolved_ui_theme(), place_page.NEAR_ROUTE, lat, lon, label, radius_km, error),
        policy=page_policy.MAP_PAGE_POLICY)


def _radius(h, device):
    query = _query(h)
    lat, lon = _coordinate(query.get("lat")), _coordinate(query.get("lon"))
    if lat is None or lon is None or not detection.inside_france(lat, lon):
        return h.send_html(400, place_page.render_near(
            h._resolved_ui_theme(), place_page.PLACE_ROUTE, place_page.INVALID),
            policy=page_policy.MAP_PAGE_POLICY)
    label = _clean_label(query.get("label")) or "%.4f, %.4f" % (lat, lon)
    return _radius_page(h, 200, lat, lon, label)


def _airport(h, device):
    query = _clean_label(_query(h).get("q"))
    return h.send_html(200, place_page.render_airport(
        h._resolved_ui_theme(), place_page.PLACE_ROUTE, query))


def _default_runway(airport, device):
    """The runway the frame follows now at this airport, else the longest."""
    current = detection.current_selection(device_config.load_device_config(device.state_dir))
    if current.get("airport") == airport.icao and any(
            runway.designator == current.get("runway") for runway in airport.runways):
        return current["runway"]
    return max(airport.runways, key=lambda runway: runway.length_m).designator


def _runway_page(h, status, airport, chosen, error=None):
    return h.send_html(status, place_page.render_runway(
        h._resolved_ui_theme(), place_page.AIRPORT_ROUTE, airport, chosen, error),
        policy=page_policy.MAP_PAGE_POLICY)


def _runway(h, device):
    airport = airports.find_airport(_query(h).get("airport"))
    if airport is None or not airport.runways:
        return h.redirect(place_page.AIRPORT_ROUTE)
    return _runway_page(h, 200, airport, _default_runway(airport, device))


def _refused(h, form, error):
    """The page the refused post came from, again, with `error`."""
    airport = airports.find_airport(form.get("airport"))
    if form.get("mode") == detection.RUNWAY_MODE and airport is not None and airport.runways:
        return _runway_page(h, 400, airport, form.get("runway"), error)
    lat = _coordinate(form.get("latitude"))
    lon = _coordinate(form.get("longitude"))
    if lat is not None and lon is not None and detection.inside_france(lat, lon):
        try:
            radius = int(form.get("radius_km", ""))
        except ValueError:
            radius = place_page.RADIUS_DEFAULT
        radius = min(max(radius, place_page.RADIUS_MIN), place_page.RADIUS_MAX)
        return _radius_page(
            h, 400, lat, lon, _clean_label(form.get("place_label")) or "-", radius, error)
    return h.redirect(place_page.PLACE_ROUTE)


def _save(h, device):
    form = h.read_form()
    form = {k: v for k, v in form.items() if isinstance(v, str)}
    # Imported here: the Location page's module reaches the route table.
    from companion import detection_actions
    try:
        _place, errors = detection_actions.save_place(h, device, form)
    except _SAVE_ERRORS:
        return _refused(h, form, place_page.SAVE_FAILED)
    if errors:
        return _refused(h, form, place_page.INVALID)
    wizard_state.mark_chosen(device.state_dir, STEP_KEY)
    return h.redirect(steps.next_route(STEP_KEY, photo=device_scope.photo_mode(device)))


def _route(method, path, handler):
    return route_types.Route(
        method, route_types.Exact(path), _gate(handler), route_types.SIGNED_IN,
        csrf=method == "POST")


ROUTES = (
    _route("GET", place_page.PLACE_ROUTE, _choose),
    _route("POST", place_page.PLACE_ROUTE, _save),
    _route("GET", place_page.NEAR_ROUTE, _near),
    _route("GET", place_page.RADIUS_ROUTE, _radius),
    _route("GET", place_page.AIRPORT_ROUTE, _airport),
    _route("GET", place_page.RUNWAY_ROUTE, _runway),
)
