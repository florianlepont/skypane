# SPDX-License-Identifier: AGPL-3.0-only
"""The admin-only Components reference pages: GET /components (the companion
catalogue) and GET /components/console (the Console components in the Console look).

Reachable by an administrator only (anyone else gets the unknown-path 404 from
the route table's default-deny gate), absent from the navigation, linked from
the Fleet page's System view.
"""
from companion import route_types

# The same literal as companion/pages/components_page.py's COMPONENTS_ROUTE (the
# page module loads after the navigation, so it is imported on use).
COMPONENTS_PATH = "/components"
# The same literal as companion/pages/components_console.py's COMPONENTS_CONSOLE_ROUTE.
COMPONENTS_CONSOLE_PATH = "/components/console"


def handle_components_get(h, m):
    from companion.pages import components_page
    return h._console_page(
        COMPONENTS_PATH, components_page.TITLE, components_page.render,
        purpose_msg=components_page.PURPOSE)


def handle_components_console_get(h, m):
    from companion.console import routes as console_routes
    from companion.pages import components_console
    # Under the Fleet slug, like the other Console pages that are not in the navigation, so
    # the shell carries the Console scope.
    return h._console_page(
        console_routes.FLEET_ROUTE, components_console.TITLE, components_console.render,
        purpose_msg=components_console.PURPOSE)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(COMPONENTS_PATH), handle_components_get,
        route_types.ADMIN_ONLY),
    route_types.Route(
        "GET", route_types.Exact(COMPONENTS_CONSOLE_PATH), handle_components_console_get,
        route_types.ADMIN_ONLY),
)
