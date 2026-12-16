# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's "Change Wi-Fi" request: its view for Frame settings and the
Console, and the two POST actions that make and cancel it.

A request asks the frame to open its setup screen at its next check-in (the
device server hands it over once, see `server.wifi_setup_request`). No
network name or password ever passes through here: they are typed on the
frame's own page.

Security invariants:
- Both routes are device-scoped for the frame's owner, a co-manager of it or
  an administrator; the frame comes from the matched path and nothing else
  names a frame. Both POSTs need the anti-forgery token.
- A request is stored only for a frame whose reported firmware can act on
  it; the stored actor is the signed-in person's own address, never request
  text.
- The only request field read is `from`, compared with one literal, and only
  an administrator is sent back to the Console.
- Every action is audited (who, which frame, outcome), nothing else; a
  cancellation with nothing pending, or an acknowledgement with nothing to
  clear, writes no row.
"""
import datetime

from companion import access, audit, firmware_frames, fleet_moves, layout, prefs, route_types
from companion.console import flash as console_flash
from companion.pages import co_managers_card, wifi_change_card as card
from server import diag_codes, hardware, wake, wifi_setup_request, wifi_setup_result
from server.firmware import versions

OWNER_DEVICE = route_types.OWNER_DEVICE

AUDIT_REQUEST = "device.wifi_change_request"
AUDIT_CANCEL = "device.wifi_change_cancel"
AUDIT_ACK = "device.wifi_change_ack"

_SETTINGS_SECTION = "settings"

console_flash.register_flash(card.FLASH_REQUESTED, "success", card.FLASH_REQUESTED_TEXT)


def _clock(iso, now_iso):
    parsed = layout.parse_iso(iso) if iso else None
    if parsed is None:
        return ""
    now = layout.parse_iso(now_iso) if now_iso else None
    return layout.local_clock_text(parsed, now) or ""


def _next_clock(ctx):
    """The local time of the frame's next check-in, "" when unknown or
    already past (an overdue frame has no time to promise)."""
    iso, _interval, _hold = wake.next_wake_status(
        ctx.last_checkin_ts, ctx.device_config or {}, battery_critical=ctx.battery_critical)
    if not iso or (ctx.now and iso <= ctx.now):
        return ""
    return _clock(iso, ctx.now)


# The check-in that takes a request is recorded just before the handover, so only a
# contact this long after it counts as the frame being back.
_BACK_AFTER_S = 30
# How long the row says when the frame came back.
_BACK_SHOWN_S = 3600


def _epoch(iso):
    parsed = layout.parse_iso(iso) if iso else None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.timestamp()


def _after_handover(ctx, device):
    """The state of a request already handed to the frame: (`card.STATE_SETUP`, "")
    while the frame has not been back since, (`card.STATE_READY`, its local time of
    return) within an hour of it coming back, else None."""
    handed = wifi_setup_request.handed_at(device.state_dir)
    if handed is None:
        return None
    back = _epoch(ctx.last_checkin_ts)
    if back is None or back < handed + _BACK_AFTER_S:
        return card.STATE_SETUP, ""
    now = _epoch(ctx.now)
    if now is not None and now - back > _BACK_SHOWN_S:
        return None
    return card.STATE_READY, _clock(ctx.last_checkin_ts, ctx.now)


def _reason_text(code):
    """A Wi-Fi reason for the Console: its number, and its name when known."""
    if code is None:
        return ""
    name = diag_codes.wifi_reason_name(code)
    return str(code) if name == str(code) else "%d (%s)" % (code, name)


def _result_view(ctx, device, next_clock):
    """The refused or joined `card.View` when the last setup's outcome is
    newer than the last handover and still shown, else None."""
    result = wifi_setup_result.read(device.state_dir)
    state = wifi_setup_result.site_state(result, _epoch(ctx.now))
    if result is None or state is None:
        return None
    handed = wifi_setup_request.handed_at(device.state_dir)
    if handed is not None and result.at < handed:
        return None
    return card.View(
        device.id, card.STATE_REFUSED if state == wifi_setup_result.REFUSED
        else card.STATE_JOINED, next_clock,
        result_clock=_clock(_iso_of(result.at), ctx.now),
        reason=_reason_text(result.reason))


# How long a frame's setup screen stays open after the check-in that hands it
# the request: the frame's setup window plus the time to draw the screen.
_SETUP_OPEN_S = 600 + 60


def _landscape(device):
    profile = hardware.REGISTRY.get(device.hardware_type)
    return profile is not None and profile.width > profile.height


def _until_clock(ctx, device):
    handed = wifi_setup_request.handed_at(device.state_dir)
    return "" if handed is None else _clock(_iso_of(handed + _SETUP_OPEN_S), ctx.now)


def view_for(ctx, device, facts):
    """The `card.View` of `device`, from its page context `ctx` and its
    update `facts` (`firmware_frames.frame_update_for`)."""
    return _base_view(ctx, device, facts)._replace(
        landscape=_landscape(device),
        page_path=co_managers_card.frame_settings_path(device.id))


def _base_view(ctx, device, facts):
    next_clock = _next_clock(ctx)
    pending = wifi_setup_request.read(device.state_dir)
    if pending is not None:
        at = layout.parse_iso(
            _iso_of(pending.requested_at)) if pending.requested_at else None
        now = layout.parse_iso(ctx.now) if ctx.now else None
        return card.View(
            device.id, card.STATE_PENDING, next_clock, pending.requested_by,
            (layout.local_clock_text(at, now) or "") if at is not None else "")
    result = _result_view(ctx, device, next_clock)
    if result is not None:
        return result
    handed = _after_handover(ctx, device)
    if handed is not None and handed[0] == card.STATE_SETUP:
        return card.View(
            device.id, card.STATE_SETUP, next_clock,
            setup_until_clock=_until_clock(ctx, device))
    if versions.has_capability(facts.get("running_version"), wifi_setup_request.CAPABILITY):
        return card.View(
            device.id, card.STATE_READY, next_clock, back_clock=handed[1] if handed else "")
    return card.View(device.id, card.STATE_UNSUPPORTED, next_clock)


def _iso_of(epoch_s):
    return datetime.datetime.fromtimestamp(
        epoch_s, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _back(h, device, form, confirm=False):
    """Back to the Console's page of the frame for an administrator who came
    from it, else to the frame's Frame settings. `confirm` adds the one-shot
    "request sent" toast: the Console's cookie, or the `flash` query the
    personal pages read."""
    principal = h._safe_principal()
    if (form.get(card.FROM_FIELD) == card.FROM_CONSOLE and principal is not None
            and principal.role == access.ADMIN):
        # Back to the Settings section, where the Change Wi-Fi row now shows its state.
        url = fleet_moves.frame_url(device.id, tab=_SETTINGS_SECTION)
        if confirm:
            return h.redirect(url, set_cookie=console_flash.queue_flash(card.FLASH_REQUESTED))
        return h.redirect(url)
    target = co_managers_card.frame_settings_path(device.id)
    if confirm:
        target = fleet_moves.with_flash(target, card.FLASH_REQUESTED)
    return h.redirect(target)


def _capable(h, device):
    facts = firmware_frames.frame_update_for(
        {"state_dir": h.args.state_dir, "root_state_dir": h.args.state_dir}, device)
    return versions.has_capability(facts.get("running_version"), wifi_setup_request.CAPABILITY)


def handle_request(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    form = h.read_form()
    if not _capable(h, m.device):
        audit.record_standalone(h, AUDIT_REQUEST, "device", m.device.id, "denied")
        return _back(h, m.device, form)
    try:
        wifi_setup_request.request(
            m.device.state_dir, audit.actor_for(h).label, lang=prefs.current_lang())
    except OSError:
        audit.record_standalone(h, AUDIT_REQUEST, "device", m.device.id, "failed")
        return _back(h, m.device, form)
    audit.record_standalone(h, AUDIT_REQUEST, "device", m.device.id, "ok")
    return _back(h, m.device, form, confirm=True)


def handle_cancel(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    form = h.read_form()
    try:
        removed = wifi_setup_request.cancel(m.device.state_dir)
    except OSError:
        removed = None
    if removed is not False:
        audit.record_standalone(
            h, AUDIT_CANCEL, "device", m.device.id, "ok" if removed else "failed")
    return _back(h, m.device, form)


def handle_ack(h, m):
    """"Got it" on a refused network: the site's alert and the frame's red
    band go away. Audited when there was something to clear."""
    prefs.set_request_prefs(lang=h._lang_from_request())
    form = h.read_form()
    try:
        cleared = wifi_setup_result.clear(m.device.state_dir)
    except OSError:
        cleared = None
    if cleared is not False:
        audit.record_standalone(
            h, AUDIT_ACK, "device", m.device.id, "ok" if cleared else "failed")
    return _back(h, m.device, form)


ROUTES = (
    route_types.Route(
        "POST", route_types.Exact(card.ROUTE), handle_request, OWNER_DEVICE, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(card.CANCEL_ROUTE), handle_cancel, OWNER_DEVICE, csrf=True),
    route_types.Route(
        "POST", route_types.Exact(card.ACK_ROUTE), handle_ack, OWNER_DEVICE, csrf=True),
)
