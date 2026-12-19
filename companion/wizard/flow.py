# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's signed-in pages under /start, and the Home detour into them.

Security invariants:
- Only a frame's owner sees its wizard, and only while it is open
  (`server.wizard_state`); an administrator who claimed the frame owns it
  like anyone else. A co-manager, and an administrator who does not own the
  frame, never do: for them /start is their normal landing.
- Every write goes to the caller's own account row (the user id comes from
  the session, never from the form) and needs the anti-forgery token.
- The typed names go into no address, log or audit row; a refused save
  answers on the same page.
"""
import sqlite3
from urllib.parse import urlsplit

from companion import access, account_name, device_scope, layout, prefs, route_types
from companion.pages import welcome_email_page, wizard_name_page as name_page
from companion.wizard import steps
from server import fleet_db, wizard_state

STORE_ERRORS = (sqlite3.Error, fleet_db.FleetDbError, OSError)
# The roles whose frame owner is shown the wizard.
OWNER_ROLES = (access.USER, access.ADMIN)


def wizard_frame(root, principal):
    """The frame whose wizard `principal` should see, or None: the first
    frame they own with an open wizard."""
    if principal is None or principal.role not in OWNER_ROLES or principal.user_id is None:
        return None
    for device in device_scope.personal_frames_for(root, principal):
        if device.owner_user_id == principal.user_id and wizard_state.is_open(device.state_dir):
            return device
    return None


def names(root, user_id):
    conn = fleet_db.connect_readonly(root)
    try:
        return fleet_db.get_user_names(conn, user_id) or ("", "")
    finally:
        conn.close()


def state_for(root, principal, device):
    """The steps' state for `device` and its owner `principal`."""
    return steps.State(
        names(root, principal.user_id), wizard_state.chosen(device.state_dir),
        wizard_state.first_image_shown(device.state_dir),
        photo=device_scope.photo_mode(device))


def open_wizard(h):
    """(principal, wizard frame or None) for this request; with a frame, the
    request is scoped to it, so its previews draw for its own screen."""
    prefs.set_request_prefs(lang=h._lang_from_request())
    principal = h._safe_principal()
    device = wizard_frame(h.args.state_dir, principal)
    if device is not None:
        device_scope.set_request_scope(
            device, (device,), principal.user_id, h.args.state_dir)
        _note_step(h, device)
    return principal, device


def _note_step(h, device):
    """Keep the step of the page being opened, for the frame's screen.
    Best effort: a failed write only leaves the screen one step behind."""
    step = steps.for_path(urlsplit(h.path).path)
    if step is None:
        return
    # A frame that shows photos never takes a plane step: its screen keeps
    # the step it is really on.
    if step.key in steps.PLANE_STEP_KEYS and device_scope.photo_mode(device):
        return
    try:
        wizard_state.note_step(device.state_dir, step.number)
    except OSError:
        pass


def handle_start(h, m):
    """GET /start: the first unfinished step; once every step is done the
    wizard is closed for good and the person lands on the frame's Home."""
    principal, device = open_wizard(h)
    if device is None:
        return h.redirect(h._landing_for(principal))
    try:
        step = steps.first_open(state_for(h.args.state_dir, principal, device))
    except STORE_ERRORS:
        step = steps.STEPS[0]
    if step is not None:
        return h.redirect(step.route)
    wizard_state.finish(device.state_dir)
    return h.redirect(device_scope.target_path(layout.HOME_ROUTE, device))


def handle_email(h, m):
    """GET /start/address: the email page, signed in (reached with Back)."""
    principal, device = open_wizard(h)
    if device is None:
        return h.redirect(steps.START_ROUTE)
    return h.send_html(200, welcome_email_page.render_signed_in(
        h._resolved_ui_theme(), principal.email or "", steps.next_route("email")))


def _name_page(h, status, first, last, error=None):
    return h.send_html(status, name_page.render(
        h._resolved_ui_theme(), steps.previous_route("name"), first, last, error))


def handle_name_get(h, m):
    principal, device = open_wizard(h)
    if device is None:
        return h.redirect(steps.START_ROUTE)
    try:
        first, last = names(h.args.state_dir, principal.user_id)
    except STORE_ERRORS:
        first, last = "", ""
    return _name_page(h, 200, first, last)


def handle_name_post(h, m):
    principal, device = open_wizard(h)
    if device is None:
        return h.redirect(steps.START_ROUTE)
    form = h.read_form()
    first, last = form.get(name_page.FIRST_FIELD, ""), form.get(name_page.LAST_FIELD, "")
    if not isinstance(first, str) or not isinstance(last, str):
        return _name_page(h, 400, "", "", name_page.INVALID)
    shown = (first[:name_page.MAX_CHARS * 2], last[:name_page.MAX_CHARS * 2])
    if not first.strip() or not last.strip():
        return _name_page(h, 400, *shown, name_page.MISSING)
    try:
        stored = account_name.store_names(h, principal.user_id, first, last)
    except ValueError:
        return _name_page(h, 400, *shown, name_page.INVALID)
    except STORE_ERRORS:
        stored = False
    if not stored:
        return _name_page(h, 503, *shown, name_page.UNAVAILABLE)
    return h.redirect(steps.next_route("name"))


def unless_open(h, device, render):
    """The frame's Home for everyone, except its owner while the frame's
    wizard is open: they are sent to the wizard's first unfinished step."""
    principal = h._safe_principal()
    if (device is not None and principal is not None and principal.role in OWNER_ROLES
            and device.owner_user_id == principal.user_id
            and wizard_state.is_open(device.state_dir)):
        return h.redirect(steps.START_ROUTE)
    return render()


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(steps.START_ROUTE), handle_start, route_types.SIGNED_IN),
    route_types.Route(
        "GET", route_types.Exact(steps.EMAIL_ROUTE), handle_email, route_types.SIGNED_IN),
    route_types.Route(
        "GET", route_types.Exact(name_page.NAME_ROUTE), handle_name_get,
        route_types.SIGNED_IN),
    route_types.Route(
        "POST", route_types.Exact(name_page.NAME_ROUTE), handle_name_post,
        route_types.SIGNED_IN, csrf=True),
)
