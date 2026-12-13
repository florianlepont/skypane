# SPDX-License-Identifier: AGPL-3.0-only
"""The Frame settings page of one frame (GET) and the retired Update page
address, which sends the person there.

Security invariants:
- The page is device-scoped for the frame's owner, a co-manager of it or an
  administrator; the frame comes from the matched path and nothing else names
  a frame.
- What the page offers follows the role and is decided here, never from having
  reached the page: renaming and managing access are for the owner or an
  administrator (the routes behind them enforce the same rule), the Access group
  (who can manage the frame, with its Remove and Add forms) is for the owner or
  an administrator alone, removing the frame is for its owner, leaving is for
  a co-manager who is not the owner, and the update section is for everyone
  who reaches the page.
- The page reads the frame's facts through `firmware_frames.frame_update_for`,
  which never returns a device address, token or another frame's data.
"""
from companion import access, firmware_frames, i18n, layout, prefs, route_types, wifi_change
from companion.pages import account_page, frame_calibration, frame_settings_page as page
from companion.ui import shell as ui_shell

OWNER_DEVICE = route_types.OWNER_DEVICE


def _frame_name(device):
    """The frame's name as Account lists it: an unnamed frame is not listed
    under its id."""
    if device.name == device.id:
        return i18n.t(account_page.UNNAMED_FRAME_TEXT)
    return ui_shell.device_display_name(device)


def _window_state(device):
    """How the frame's screen window stands, from the margins the Device already
    carries: calibrated, the type's window, or "" for a type that draws on the whole
    screen."""
    if not frame_calibration.takes_window(device):
        return ""
    return page.WINDOW_TYPE if device.margins is None else page.WINDOW_CALIBRATED


def _view(h, device, principal):
    """The page's `View` of `device` for `principal`."""
    owner = principal.user_id is not None and device.owner_user_id == principal.user_id
    can_manage = owner or principal.role == access.ADMIN
    can_leave = (
        not owner and principal.user_id is not None
        and bool(h._co_manager_lookup(device.id, principal.user_id)))
    return page.View(
        device_id=device.id, name=_frame_name(device), can_rename=can_manage,
        access=h._access_view(device, principal) if can_manage else None,
        can_leave=can_leave, frame_window=_window_state(device))


def handle_get(h, m):
    # Imported here: flash imports the page modules, which import the route table.
    from companion import flash
    principal = h._safe_principal()
    ctx = h.page_context(m.device)
    prefs.set_request_prefs(lang=h._lang_from_request())
    facts = firmware_frames.frame_update_for(ctx, m.device)
    shell = layout.page_shell(
        title=i18n.t(page.TITLE_TEXT), active=layout.nav_slug(page.ACCOUNT_ROUTE),
        body=page.render(
            _view(h, m.device, principal), facts, wifi_change.view_for(ctx, m.device, facts)), ui_theme=ctx.ui_theme,
        flash=flash.flash_toast_html(ctx.flash_key, ctx.flash, h.path),
        health_alert=ctx.health_severity, device_config=ctx.device_config)
    return h.send_html(200, shell)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(page.FRAME_SETTINGS_ROUTE), handle_get, OWNER_DEVICE),
)
