# SPDX-License-Identifier: AGPL-3.0-only
"""The Airlines resolve dialog used from another page (Health).

The dialog and the data-view-panel-* vocabulary are built by `companion/pages/resolve_forms.py`
and read by `companion/static/panel-lookup.js`; the Airlines route a finished flow lands on is
owned by `companion/pages/airlines_page.py`. This module adds only what a second page needs: the
same dialog with a hidden `return` field on the name form, and the allow-list that says where a
finished flow returns to. Stdlib plus the companion modules below.
"""
from companion.pages import airlines_page as ap
from companion.pages import resolve_forms

# Where a finished resolve flow lands. The value travels as a hidden form field (name step) or a
# query parameter (artwork step) and is only ever looked up in `_RETURN_ROUTES`; a value outside
# it means the Airline editor, so no request can choose its own redirect target.
RETURN_FIELD = "return"
RETURN_HEALTH = "health"
_RETURN_ROUTES = {RETURN_HEALTH: "/fleet?view=system"}

# Which page started the flow; panel-lookup.js copies it into the name form's return field.
RETURN_ATTR = "data-view-panel-return"


def return_route(value):
    """The page a resolve flow returns to: the route `value` names in the fixed allow-list,
    otherwise the Airline editor. Never echoes `value`."""
    if isinstance(value, str) and value in _RETURN_ROUTES:
        return _RETURN_ROUTES[value]
    return ap.MANAGE_ROUTE


def with_query(route, query):
    """`route` (which may already carry a query) with `query` appended."""
    return "%s%s%s" % (route, "&" if "?" in route else "?", query)


def dialog_html():
    """The shared dialog for a page other than Airlines: the markup Airlines emits, plus the
    hidden return field on its name form, empty until a trigger fills it."""
    return resolve_forms._lightbox_html(
        name_form_hidden_html='<input type="hidden" name="%s" value="">' % RETURN_FIELD)
