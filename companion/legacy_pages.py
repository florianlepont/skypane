# SPDX-License-Identifier: AGPL-3.0-only
"""Old page addresses that still arrive from bookmarks, and the page each one
moved to. Every target is a literal route path; a signed-in person, administrator
included, is sent to it under their own default frame, never to another
person's frame or an administrator page."""
from urllib.parse import parse_qs

from companion import layout

# Un-prefixed live pages of a frame: a user or an administrator is moved to the
# same page under their default frame.
LIVE_FRAME_PAGES = frozenset((
    layout.HOME_ROUTE, layout.DISPLAY_ROUTE, "/flights", "/airlines", "/detection",
    layout.DISPLAY_ARRIVALS_ROUTE, layout.DISPLAY_SPECIAL_LOOKS_ROUTE,
    layout.DISPLAY_SPECIAL_LOOK_NEW_ROUTE, layout.DISPLAY_SPECIAL_LOOK_EDIT_ROUTE,
    layout.DISPLAY_CALENDAR_ROUTE, layout.DISPLAY_CALENDAR_CONNECT_ROUTE,
    layout.DISPLAY_CALENDAR_LOOK_ROUTE))

# Old address -> the page that replaced it.
LEGACY_TARGETS = {"/settings": layout.DISPLAY_ROUTE}


def frame_page_target(path):
    """The page `path` is served as under a frame, or None when the path is not
    moved."""
    if path in LIVE_FRAME_PAGES:
        return path
    return LEGACY_TARGETS.get(path)


# The administrator pages that now live on the Fleet page, and the page a
# person who is not an administrator is moved to instead.
RETIRED_ADMIN_PAGES = {layout.UPDATE_ROUTE: layout.HOME_ROUTE}


def retired_page_target(path, query, prefix_id, own_ids, default_id):
    """Where a person who is not an administrator is moved from a retired
    administrator page: the replacement page of the frame named by the address
    prefix or `?frame=` when it is one of `own_ids`, else of `default_id`, else
    the account page. None when `path` is not a retired page."""
    page = RETIRED_ADMIN_PAGES.get(path)
    if page is None:
        return None
    if prefix_id is not None and prefix_id not in own_ids:
        return None
    wanted = prefix_id or parse_qs(query or "").get("frame", [""])[0]
    frame = wanted if wanted in own_ids else default_id
    return "/devices/%s%s" % (frame, page) if frame else "/account"
