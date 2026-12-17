# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's choice pages (style, colour) and its last page.

Security invariants:
- Same gate as every wizard page (`flow.open_wizard`): a plain user, on a
  frame they own whose wizard is open; anyone else is sent to /start.
- A choice is one of the page's fixed ids, written through
  `device_config.save_device_config`, the same write as the settings pages,
  and only to that frame. Every POST needs the anti-forgery token.
"""
import time

from companion import device_scope, firmware_frames, layout, route_types, theme_preview, welcome
from companion.pages import wizard_look_page as look_page, wizard_ready_page as ready_page
from companion.wizard import flow, steps
from server import device_config, screen_layouts, wizard_state

# The update states in which the frame is about to install, or is
# installing, a release.
_UPDATING_STATES = ("pending", "critical")
# "One moment" gives way to "It's ready" after this long, whatever the
# update reports, so a stuck update never holds the page.
UPDATE_WAIT_MAX_S = 20 * 60


def _saved(device):
    """(layout id, colour id) the frame's settings hold now."""
    cfg = device_config.load_device_config(device.state_dir)
    chosen_layout = cfg.get("layout") or screen_layouts.DEFAULT_LAYOUT_ID
    return chosen_layout, cfg.get("theme")


def _style_page(h, status, device, chosen=None, error=None):
    saved_layout, colour = _saved(device)
    chosen = chosen if chosen in look_page.LAYOUT_IDS else saved_layout
    if chosen not in look_page.LAYOUT_IDS:
        chosen = screen_layouts.DEFAULT_LAYOUT_ID
    if colour not in look_page.COLOUR_IDS:
        colour = look_page.COLOUR_IDS[0]
    return h.send_html(status, look_page.render_style(
        h._resolved_ui_theme(), steps.previous_route("style"), chosen, colour, error))


def _colour_page(h, status, device, chosen=None, error=None):
    layout_id, saved_colour = _saved(device)
    chosen = chosen if chosen in look_page.COLOUR_IDS else saved_colour
    if chosen not in look_page.COLOUR_IDS:
        chosen = look_page.COLOUR_IDS[0]
    return h.send_html(status, look_page.render_colour(
        h._resolved_ui_theme(), steps.previous_route("colour"), layout_id, chosen, error))


def _choice_get(render):
    def handle(h, m):
        _principal, device = flow.open_wizard(h)
        if device is None:
            return h.redirect(steps.START_ROUTE)
        return render(h, 200, device)
    return handle


def _choice_post(step_key, field, ids, render, save):
    """POST for one choice page: a fixed id saved through `save`, the step
    marked chosen, then on to the next step; the page again on a refusal."""
    def handle(h, m):
        _principal, device = flow.open_wizard(h)
        if device is None:
            return h.redirect(steps.START_ROUTE)
        value = h.read_form().get(field)
        if value not in ids:
            return render(h, 400, device, None, look_page.INVALID)
        try:
            save(device.state_dir, value)
            wizard_state.mark_chosen(device.state_dir, step_key)
        except (ValueError, OSError):
            return render(h, 503, device, value, look_page.UNAVAILABLE)
        return h.redirect(steps.next_route(step_key))
    return handle


def _save_layout(state_dir, value):
    device_config.save_device_config(state_dir, layout=value)


def _save_colour(state_dir, value):
    device_config.save_device_config(state_dir, theme=value)


def _updating(h, device, now):
    """True while the frame is about to install or installs an update, for
    at most UPDATE_WAIT_MAX_S after the owner reached this page."""
    since = wizard_state.choices_done_at(device.state_dir)
    if since is not None and now - since >= UPDATE_WAIT_MAX_S:
        return False
    try:
        facts = firmware_frames.frame_update_for(h.page_context(device), device)
    except (OSError, ValueError, KeyError):
        return False
    return facts.get("owner_state") in _UPDATING_STATES and facts.get("held") is None


def _picture_src(device):
    layout_id, colour = _saved(device)
    if colour not in device_config.THEME_IDS:
        colour = device_config.DEFAULT_THEME_ID
    return theme_preview.frame_preview_src(
        colour, theme_preview.FRAME_PREVIEW_STATE_DEPARTING,
        theme_preview.FRAME_PREVIEW_SIZE_LARGE, layout=layout_id)


def handle_ready_get(h, m):
    """GET /start/ready: once every earlier step is done, the frame may show
    its picture; then "It's ready", or "One moment" during an update."""
    principal, device = flow.open_wizard(h)
    if device is None:
        return h.redirect(steps.START_ROUTE)
    try:
        step = steps.first_open(flow.state_for(h.args.state_dir, principal, device))
    except flow.STORE_ERRORS:
        step = None
    if step is not None and step.key != steps.READY_KEY:
        return h.redirect(steps.START_ROUTE)
    try:
        wizard_state.mark_choices_done(device.state_dir)
    except OSError:
        pass
    # On the frame's own network the frame cannot install an update until
    # the wizard lets it go, so "One moment" would never end there.
    finish = welcome.on_frame_network(h)
    return h.send_html(200, ready_page.render(
        h._resolved_ui_theme(), steps.previous_route(steps.READY_KEY), _picture_src(device),
        updating=not finish and _updating(h, device, int(time.time())), finish=finish))


def handle_ready_post(h, m):
    """POST /start/ready ("See my frame"): the wizard closes for good and the
    person lands on the frame's Home. On the frame's own network ("Finish")
    the page sends the phone to the frame's last page instead, which ends
    the frame's sharing; a page rather than a redirect, as the form's
    Content-Security-Policy keeps redirects on this site."""
    _principal, device = flow.open_wizard(h)
    if device is None:
        return h.redirect(steps.START_ROUTE)
    wizard_state.finish(device.state_dir)
    if welcome.on_frame_network(h):
        return h.send_html(
            200, ready_page.handoff(h._resolved_ui_theme(), welcome.FRAME_FIN_URL),
            set_cookies=(welcome.frame_net_cookie_header(False),))
    return h.redirect(device_scope.target_path(layout.HOME_ROUTE, device))


def _route(method, path, handler):
    return route_types.Route(
        method, route_types.Exact(path), handler, route_types.SIGNED_IN,
        csrf=method == "POST")


ROUTES = (
    _route("GET", look_page.STYLE_ROUTE, _choice_get(_style_page)),
    _route("POST", look_page.STYLE_ROUTE, _choice_post(
        "style", look_page.LAYOUT_FIELD, look_page.LAYOUT_IDS, _style_page, _save_layout)),
    _route("GET", look_page.COLOUR_ROUTE, _choice_get(_colour_page)),
    _route("POST", look_page.COLOUR_ROUTE, _choice_post(
        "colour", look_page.COLOUR_FIELD, look_page.COLOUR_IDS, _colour_page, _save_colour)),
    _route("GET", ready_page.READY_ROUTE, handle_ready_get),
    _route("POST", ready_page.READY_ROUTE, handle_ready_post),
)
