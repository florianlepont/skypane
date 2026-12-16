# SPDX-License-Identifier: AGPL-3.0-only
"""The public page that discloses what a frame reports (`/frame-data`).

Anyone can open it, signed in or not: the getting-started wizard and the
label printed on a frame link to it before the person has an account. A
signed-in person gets it inside the usual navigation with a link back to
Account; a visitor with no session gets it with no navigation and no back
link. The page is static apart from the request language: this module reads
no state beyond whether a session exists.
"""
from companion import i18n, layout, prefs, route_types
from companion.pages import frame_data_page

FRAME_DATA_ROUTE = frame_data_page.FRAME_DATA_ROUTE
ACCOUNT_ROUTE = frame_data_page.ACCOUNT_ROUTE


def handle_get(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    signed_in = h._safe_principal() is not None
    h._scope_for_chrome()
    page = layout.page_shell(
        title=i18n.t(frame_data_page.FRAME_DATA_TITLE),
        active=layout.nav_slug(ACCOUNT_ROUTE) if signed_in else "",
        body=frame_data_page.render(back=signed_in),
        ui_theme=h._resolved_ui_theme(), health_alert=None, bare=not signed_in)
    return h.send_html(200, page)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(FRAME_DATA_ROUTE), handle_get, route_types.PUBLIC),
)
