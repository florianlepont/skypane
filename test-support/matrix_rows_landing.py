# SPDX-License-Identifier: AGPL-3.0-only
"""Access-matrix rows for the user landing behaviour. No route is added;
`ROWS` and `SAMPLES` stay empty so the module merges like the others.

`FRAME_PAGE_REDIRECTS` are the un-prefixed frame pages a user or an
administrator is moved from to the same page under their default frame (303);
a user without a frame goes to the account page (where adding a frame
is offered) and an administrator without
a frame goes to `ADMIN_FRAMELESS_TARGET` once the fleet has rows. `SIGNED_IN_LOGIN_ROLES` are the principals sent from /login to their
role landing.
"""

ROWS = {}
SAMPLES = {}

FRAME_PAGE_REDIRECTS = (
    "/", "/display", "/flights", "/airlines", "/detection",
    "/display/arrivals", "/display/special-looks", "/display/special-looks/new",
    "/display/special-looks/edit", "/display/calendar", "/display/calendar/connect",
    "/display/calendar-look")
# Old bookmarks a signed-in person is moved from to the page that replaced them,
# under their own default frame.
FRAME_LEGACY_TARGETS = {"/settings": "/display"}
# Retired administrator pages: a non-administrator is moved to their replacement;
# an administrator's request is answered by the route itself.
LEGACY_PAGE_TARGETS = dict(FRAME_LEGACY_TARGETS, **{"/update": "/"})
ADMIN_FRAMELESS_TARGET = "/account"
SIGNED_IN_LOGIN_ROLES = ("admin", "owner", "other", "co-manager")
