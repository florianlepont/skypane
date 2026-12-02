# SPDX-License-Identifier: AGPL-3.0-only
"""The signed-in page that discloses what a frame reports (`/frame-data`).

Any signed-in person can open it, with or without a frame; a visitor with no
session is sent to sign-in by the route table's access check. The page is
static apart from the request language: this module reads no state.
"""
from companion import i18n, layout, prefs, route_types
from companion.pages import frame_data_page

FRAME_DATA_ROUTE = frame_data_page.FRAME_DATA_ROUTE
ACCOUNT_ROUTE = frame_data_page.ACCOUNT_ROUTE


def handle_get(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    page = layout.page_shell(
        title=i18n.t(frame_data_page.FRAME_DATA_TITLE),
        active=layout.nav_slug(ACCOUNT_ROUTE), body=frame_data_page.render(),
        ui_theme=h._resolved_ui_theme(), health_alert=None)
    return h.send_html(200, page)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(FRAME_DATA_ROUTE), handle_get, route_types.SIGNED_IN),
)
