# SPDX-License-Identifier: AGPL-3.0-only
"""Which area stylesheets a page links after the core one.

`static/style.css` holds what every page needs; the rules only one family of
pages uses live in `static/style-<area>.css`, so a page downloads and
matches its own area and not the others. A path not named here (an error
page, an unknown route, the components gallery) links every area sheet, so a
page never lacks a rule. A document with no request path (rendered outside a
request) and the error pages (no active tab) link the core sheet alone.
"""
import re

from companion.static_files import AREA_STYLE_NAMES, COMPONENT_STYLE_NAMES

_AREA_HREF = "/static/style-%s.css"
_DEVICE_PREFIX = re.compile(r"^/devices/[^/]+")

_EXACT = {
    "/": ("home",),
    "/flights": ("flights",),
    "/airlines": ("airlines",),
    "/airlines/manage": ("airlines", "console", "console-lists", "console-phone"),
    "/detection": ("place",),
    "/settings": ("display",),
    "/fleet": ("display", "admin", "console", "console-lists", "console-phone"),
    "/account": ("admin",),
    "/users": ("admin", "console", "console-lists", "console-phone"),
    "/audit": ("admin", "console", "console-lists", "console-phone"),
    "/console/versions": ("admin", "console", "console-lists", "console-phone"),
    "/console/feedback": ("admin", "console", "console-lists", "console-phone"),
    "/update": ("admin", "console", "console-phone"),
    "/update-settings": ("admin",),
    "/frame-settings": ("admin",),
    "/pair-frame": ("admin",),
    "/credits": ("admin",),
}


# The page families each component sheet holds rules for; a page links the
# sheet when its family is listed, before its own area sheet.
_COMPONENT_FAMILIES = {
    "c-console": ("admin", "display", "place"),
    "c-lists": ("admin", "airlines", "display", "flights"),
}


def _with_components(areas):
    """`areas` preceded by the component sheets any of them uses."""
    return tuple(
        name for name in COMPONENT_STYLE_NAMES
        if any(area in _COMPONENT_FAMILIES[name] for area in areas)) + areas


# A page under one of these prefixes links the sheets of the page the prefix names.
_FAMILY_PREFIXES = (("/console/feedback/", "/console/feedback"),)


def route_of(path):
    """`path` without its frame prefix (`/devices/<id>`): the route a page is registered under.
    A feedback message is styled as the feedback list."""
    route = _DEVICE_PREFIX.sub("", path) or "/"
    for prefix, family in _FAMILY_PREFIXES:
        if route.startswith(prefix):
            return family
    return route


def is_known_route(path):
    """True when `path` is a page with its own, named stylesheets (not the fallback that links every area sheet)."""
    route = route_of(path)
    return route in _EXACT or route == "/display" or route.startswith("/display/")


def areas_for(path):
    """The stylesheet names `path`'s page links after the core one, in link order."""
    if not path:
        return ()
    route = route_of(path)
    if route == "/display" or route.startswith("/display/"):
        return _with_components(("display",))
    areas = _EXACT.get(route)
    return _with_components(areas) if areas else AREA_STYLE_NAMES


def area_hrefs(path):
    """The stylesheet addresses for `path`, as a tuple."""
    return tuple(_AREA_HREF % name for name in areas_for(path))
