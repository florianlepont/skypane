# SPDX-License-Identifier: AGPL-3.0-only
"""Which requests arm a frame's reactive window (`server.fast_checkins`).

A visit to one of the frame's own pages, or an action on it, by someone who
passed the access gate (its owner, a co-manager or an administrator), makes
the frame check in every few seconds for a while, so the change shows on the
frame quickly. Pages about other things (flights, airlines, the account,
co-managers, the frame's name or removal) never arm it, and neither does
freshness.js's automatic refresh, so a tab left open stops costing battery
when the window ends. A prefetch (prefetch.js) does arm it: the tap that
follows is served from the browser's cache and never reaches the server.
"""
from companion import route_types

# The frame's own pages: Home, Display and its subpages, Detection, frame
# settings, update settings and the settings form.
ARMING_GETS = frozenset((
    "/", "/display", "/display/arrivals", "/display/special-looks",
    "/display/special-looks/new", "/display/special-looks/edit", "/display/calendar",
    "/display/calendar/connect", "/display/calendar-look", "/detection", "/settings",
    "/frame-settings", "/update-settings",
))
# Actions on the frame: settings (look, colours, rules, special looks,
# calendar, wake interval), display on/off, quiet hours, LED, detection
# (tracked runway), updates, Wi-Fi change.
ARMING_POSTS = frozenset((
    "/settings", "/detection", "/quick/display", "/quick/quiet-hours",
    "/quick/quiet-hours/window", "/quick/led", "/settings/rules/add",
    "/settings/calendar/disconnect", "/settings/calendar/connect",
    "/update-settings/mode", "/update-settings/accept", "/update-settings/cancel",
    "/wifi-change", "/wifi-change/cancel", "/wifi-change/ack",
))
ARMING_POST_PREFIXES = (("/settings/rules/", "/delete"),)
FRESHNESS_HEADER_VALUE = "freshness"


def arms(route, headers) -> bool:
    """True when this request, already past the access gate, arms the
    window of the frame it resolved to."""
    if headers.get("X-Requested-With") == FRESHNESS_HEADER_VALUE:
        return False
    matcher = route.matcher
    if isinstance(matcher, route_types.Exact):
        table = ARMING_GETS if route.method == "GET" else ARMING_POSTS
        return matcher.path in table
    if isinstance(matcher, route_types.PrefixSuffix) and route.method == "POST":
        return (matcher.prefix, matcher.suffix) in ARMING_POST_PREFIXES
    return False
