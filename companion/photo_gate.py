# SPDX-License-Identifier: AGPL-3.0-only
"""What a frame that shows photos may not open or change.

Flights, airlines, the style pages, the place and the settings form are about
planes. For a frame that shows photos they are hidden from the navigation,
and a hidden link can still be typed or replayed, so the check lives here on
the server, after the request's device is resolved: a page opens that
frame's Home instead, and an action is refused with nothing read from its
body and nothing written. The frame's stored plane settings stay as they
are; they come back if its profile changes again.

The settings form is handled by its own handler, because the administrator
still saves the frame's device settings (wake interval, image refresh, LED)
through it from the Console.

Imports the page modules the route constants come from, never
`companion.routes`, which imports this module's caller.
"""
from companion import device_scope, layout, route_types
from companion.pages import airlines_page, config_page, detection_page, personalisation_cards

_Exact = route_types.Exact
_PrefixSuffix = route_types.PrefixSuffix

# Pages: Flights, Airlines, Manage airlines, every Style view (Look is
# /display itself), Place and the settings form's address.
PLANE_ONLY_PAGE_KEYS = frozenset(
    (
        ("GET", _Exact(layout.FLIGHTS_ROUTE)),
        ("GET", _Exact(layout.AIRLINES_ROUTE)),
        ("GET", _Exact(airlines_page.MANAGE_ROUTE)),
        ("GET", _Exact(detection_page.DETECTION_ROUTE)),
        ("GET", _Exact(config_page.SETTINGS_ROUTE)),
    )
    + tuple(("GET", _Exact(route)) for route in personalisation_cards.VIEW_ROUTES.values())
)

# Writes: the place, special looks and calendar, the airline administration
# of the frame and its illustration replacement.
PLANE_ONLY_ACTION_KEYS = frozenset((
    ("POST", _Exact(detection_page.DETECTION_ROUTE)),
    ("POST", _Exact(config_page.RULES_ADD_ROUTE)),
    ("POST", _PrefixSuffix(config_page.RULES_DELETE_ROUTE_PREFIX, config_page.RULES_DELETE_ROUTE_SUFFIX)),
    ("POST", _Exact(config_page.CALENDAR_CONNECT_ROUTE)),
    ("POST", _Exact(config_page.CALENDAR_DISCONNECT_ROUTE)),
    ("POST", _Exact(airlines_page.RESOLVE_ROUTE)),
    ("POST", _Exact(airlines_page.RENAME_ROUTE)),
    ("POST", _Exact(airlines_page.RENAME_MANUAL_ROUTE)),
    ("POST", _Exact(airlines_page.RENAME_RESET_ROUTE)),
    ("POST", _Exact(airlines_page.ARTWORK_DELETE_ROUTE)),
    ("POST", _Exact(airlines_page.DEFAULT_TYPE_ROUTE)),
    ("POST", _Exact(airlines_page.AIRLINE_SUGGEST_ROUTE)),
    ("POST", _Exact(airlines_page.AIRLINE_SUGGEST_REJECT_ROUTE)),
    ("POST", _PrefixSuffix(
        airlines_page.MANUAL_DELETE_ROUTE_PREFIX, airlines_page.MANUAL_DELETE_ROUTE_SUFFIX)),
    ("POST", _PrefixSuffix(airlines_page.ILLUSTRATION_ROUTE_PREFIX, ".png")),
))

_CLOSED_KEYS = PLANE_ONLY_PAGE_KEYS | PLANE_ONLY_ACTION_KEYS


def home_of(device):
    """The frame's own Home address."""
    return device_scope.target_path(layout.HOME_ROUTE, device)


def refusal(handler, route, device):
    """The redirect to `device`'s Home when `route` is closed for a frame
    that shows photos, else None. Plane and Both-on-planes frames always
    get None."""
    if device is None or (route.method, route.matcher) not in _CLOSED_KEYS:
        return None
    if not device_scope.photo_mode(device):
        return None
    return handler.redirect(home_of(device))
