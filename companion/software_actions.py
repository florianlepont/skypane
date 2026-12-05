# SPDX-License-Identifier: AGPL-3.0-only
"""The three actions of a frame's Updates settings, switch its automatic
updates, accept the release it offers and cancel an accepted release before
it installs, and the retired Update page address,
which sends the person to Frame settings.

Security invariants:
- All four routes are device-scoped for the frame's owner, a co-manager of
  it or an administrator; the frame comes from the matched path and nothing
  else names a frame. Both POSTs need the anti-forgery token.
- The mode is one of two values; anything else is refused before the frame's
  configuration is touched, which validates it again.
- An accepted version is stored only when it equals the release the frame's
  own update facts say is offered to it right now, so a stale or forged value
  changes nothing.
- A cancellation clears the stored acceptance only while the frame's own
  facts say that exact release is accepted and waiting to install (automatic
  updates off, not an important update); a stale, forged or repeated value
  changes nothing.
- The actions read the frame's facts through
  `firmware_frames.frame_update_for`, which never returns a device address,
  token or another frame's data.
- Owner settings changes are not audited, like the other frame settings.
"""
from companion import access, firmware_frames, fleet_moves, prefs, route_types
from companion.pages import co_managers_card, update_settings_page as page
from server import device_config, update_settings

OWNER_DEVICE = route_types.OWNER_DEVICE


def _reply(h, device, flash_key, view):
    """Send the person back with the result toast: to the administrator's
    Versions view when they came from it, else to this frame's Frame settings."""
    principal = h._safe_principal()
    if view == page.VIEW_VERSIONS and principal is not None and principal.role == access.ADMIN:
        target = fleet_moves.frame_url(device.id, view=fleet_moves.VIEW_VERSIONS)
    else:
        target = co_managers_card.frame_settings_path(device.id)
    return h.redirect(fleet_moves.with_flash(target, flash_key))


def _own_facts(h, device):
    return firmware_frames.frame_update_for(
        {"state_dir": h.args.state_dir, "root_state_dir": h.args.state_dir}, device)


def handle_get(h, m):
    """The retired Update page: the same frame's Frame settings."""
    return h.redirect(co_managers_card.frame_settings_path(m.device.id))


def handle_mode(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    form = h.read_form()
    mode = form.get(page.MODE_FIELD)
    view = form.get(page.VIEW_FIELD)
    if mode not in (page.MODE_AUTO, page.MODE_ASK):
        return _reply(h, m.device, page.FLASH_MODE_FAILED, view)
    # Automatic updates take every release the pointer names, so an earlier
    # acceptance has nothing left to say.
    accepted = device_config.CLEAR_UPDATE_ACCEPTED if mode == page.MODE_AUTO else None
    try:
        device_config.save_device_config(
            m.device.state_dir, update_mode=mode, update_accepted_version=accepted)
    except (ValueError, OSError):
        return _reply(h, m.device, page.FLASH_MODE_FAILED, view)
    return _reply(
        h, m.device,
        page.FLASH_MODE_AUTO if mode == page.MODE_AUTO else page.FLASH_MODE_ASK, view)


def _is_offered(facts, version):
    """True when `version` is the release offered to this frame right now,
    waiting for its owner's acceptance."""
    return (
        isinstance(version, str)
        and update_settings.normalise_accepted_version(version) is not None
        and facts.get("owner_state") == "available"
        and facts.get("target_version") == version)


def handle_accept(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    form = h.read_form()
    version = form.get(page.VERSION_FIELD)
    if not _is_offered(_own_facts(h, m.device), version):
        return _reply(h, m.device, page.FLASH_UNAVAILABLE, None)
    try:
        device_config.save_device_config(m.device.state_dir, update_accepted_version=version)
    except (ValueError, OSError):
        return _reply(h, m.device, page.FLASH_MODE_FAILED, None)
    return _reply(h, m.device, page.FLASH_ACCEPTED, None)


def handle_cancel(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    form = h.read_form()
    version = form.get(page.VERSION_FIELD)
    facts = _own_facts(h, m.device)
    if not (isinstance(version, str) and page.is_cancellable(facts)
            and facts.get("target_version") == version):
        return _reply(h, m.device, page.FLASH_CANCEL_UNAVAILABLE, None)
    try:
        device_config.save_device_config(
            m.device.state_dir, update_accepted_version=device_config.CLEAR_UPDATE_ACCEPTED)
    except (ValueError, OSError):
        return _reply(h, m.device, page.FLASH_MODE_FAILED, None)
    return _reply(h, m.device, page.FLASH_CANCELLED, None)


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(page.UPDATE_SETTINGS_ROUTE), handle_get, OWNER_DEVICE),
    route_types.Route(
        "POST", route_types.Exact(page.MODE_ROUTE), handle_mode, OWNER_DEVICE, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(page.ACCEPT_ROUTE), handle_accept, OWNER_DEVICE, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(page.CANCEL_ROUTE), handle_cancel, OWNER_DEVICE, csrf=True),
)
