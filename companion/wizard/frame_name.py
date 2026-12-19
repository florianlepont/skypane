# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Frame name" step: GET and POST /start/frame-name.

Security invariants:
- Only the owner of the frame whose wizard is open reaches it (`flow.open_wizard`);
  the frame comes from that lookup, never from the form, and the POST needs
  the anti-forgery token.
- The name is tidied and checked like the Rename dialog's (1 to 40
  printable characters), stored with its audit row in one transaction; a
  refused or failed save answers on the same page and stores nothing.
"""
from companion import device_scope, frame_rename, route_types
from companion.pages import frame_name_page, wizard_frame_name_page as page
from companion.wizard import flow, steps
from server import wizard_state

STEP_KEY = "frame_name"


def _page(h, status, device, name, error=None):
    return h.send_html(status, page.render(
        h._resolved_ui_theme(),
        steps.previous_route(STEP_KEY, photo=device_scope.photo_mode(device)), name, error))


def _shown_name(h, principal, device):
    """The frame's own name once the owner chose one, else the default
    built from their first name."""
    if STEP_KEY in wizard_state.chosen(device.state_dir):
        return device.name
    try:
        first, _last = flow.names(h.args.state_dir, principal.user_id)
    except flow.STORE_ERRORS:
        first = ""
    return page.default_name(first) or device.name


def handle_get(h, m):
    principal, device = flow.open_wizard(h)
    if device is None:
        return h.redirect(steps.START_ROUTE)
    return _page(h, 200, device, _shown_name(h, principal, device))


def handle_post(h, m):
    principal, device = flow.open_wizard(h)
    if device is None:
        return h.redirect(steps.START_ROUTE)
    raw = h.read_form().get(page.NAME_FIELD, "")
    name = frame_name_page.normalise_name(raw)
    if name is None:
        typed = " ".join(raw.split())[:page.MAX_CHARS] if isinstance(raw, str) else ""
        return _page(h, 400, device, typed, page.INVALID)
    try:
        stored = frame_rename.store_name(h, device.id, name)
        if stored:
            wizard_state.mark_chosen(device.state_dir, STEP_KEY)
    except flow.STORE_ERRORS:
        stored = False
    if not stored:
        return _page(h, 503, device, name, page.UNAVAILABLE)
    return h.redirect(steps.next_route(STEP_KEY, photo=device_scope.photo_mode(device)))


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(page.FRAME_NAME_ROUTE), handle_get, route_types.SIGNED_IN),
    route_types.Route(
        "POST", route_types.Exact(page.FRAME_NAME_ROUTE), handle_post,
        route_types.SIGNED_IN, csrf=True),
)
