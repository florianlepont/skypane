# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes for the pairing area: the Fleet page, frame
registration, and the shared pairing-code claim.

Security invariants:
- Pairing by code is served by companion/user_pairing.py (the one Add a
  frame page); this module keeps what it shares: claim_code, the throttles
  and the audit of a refusal.
- The typed pairing code is a guess until proven. It is never stored, put
  in an audit row, a cookie, a URL, a log line or a flash; it is re-rendered
  only into the input of the immediate (no-store) refusal response.
- Wrong, expired, used and malformed codes give one identical answer.
- Both throttles are checked before the database is touched; a locked
  caller never has a code evaluated.
- Registration accepts only the SHA-256 of the enrolment secret.
"""
import datetime
import hashlib
import re
import sqlite3
from typing import NamedTuple

from companion import audit, co_managers, device_scope, frame_state, i18n, route_types, throttle, wake
from companion.console import fleet_view as console_fleet_view, flash as console_flash
from companion.pages import co_managers_card, fleet_page
from server import (
    device_config, fleet_db, fleet_ops, frame_calibration, frame_profile, hardware, state_store)
from server.pairing import code as pairing_code

# Same literals as companion/console/routes.py and the Add a frame page (both
# import this module, so they cannot be imported here); a test pins that they
# agree.
FLEET_PATH = "/fleet"
REGISTER_PATH = "/fleet/register"
PAIR_FRAME_PATH = "/pair-frame"

SESSION_LIMIT = 5
SESSION_LOCKOUT_S = 300
GLOBAL_LIMIT = 20
GLOBAL_LOCKOUT_S = 900
_GLOBAL_KEY = "pairing-claim"
_SESSION_KEY_HEX = 16

SESSION_THROTTLE = throttle.LockoutThrottle(limit=SESSION_LIMIT, lockout_s=SESSION_LOCKOUT_S)
GLOBAL_THROTTLE = throttle.LockoutThrottle(limit=GLOBAL_LIMIT, lockout_s=GLOBAL_LOCKOUT_S)

_BARE_MAC_RE = re.compile(r"^[0-9a-f]{12}$")
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")

FLASH_PAIRED = "fleet.paired"
FLASH_REGISTERED = "fleet.registered"
FLASH_DUPLICATE = "fleet.register_duplicate"
console_flash.register_flash(
    FLASH_PAIRED, "success",
    i18n.msg("admin_fleet.flash_frame_paired", "Frame paired"),
    i18n.msg(
        "admin_fleet.flash_frame_paired_detail",
        "{frame} now belongs to {email}. It shows its first image at the next update."))
console_flash.register_flash(
    FLASH_REGISTERED, "success",
    i18n.msg("admin_fleet.flash_frame_registered", "Frame registered"),
    i18n.msg(
        "admin_fleet.flash_frame_registered_detail",
        "Power it on. It shows a pairing code within 5 minutes."))
console_flash.register_flash(
    FLASH_DUPLICATE, "error",
    i18n.msg(
        "admin_fleet.flash_frame_duplicate",
        "A frame with this address is already registered."),
    None)


# ---- page data ----------------------------------------------------------


def _read_all(state_dir):
    conn = fleet_db.connect(state_dir)
    try:
        devices = fleet_db.list_devices(conn)
        pending = fleet_db.list_pending(conn)
        labels = {
            str(row["mac"]): fleet_ops.existing_label_id(conn, str(row["mac"])) or ""
            for row in (*devices, *pending)}
        prepared = {
            str(row["mac"]): (
                fleet_ops.prepared_for_mac(conn, str(row["mac"])),
                fleet_db.get_pending_contact(conn, str(row["mac"])))
            for row in pending if row["status"] != fleet_db.PENDING_STATUS_RETIRED}
        return fleet_db.list_users(conn), devices, pending, (labels, prepared)
    finally:
        conn.close()


def _percent(millivolts, curve=None):
    """Battery percent of `millivolts` on `curve` (None: the legacy curve)."""
    from companion import battery
    return None if millivolts is None else battery.percent(millivolts, curve)


def _stored_type_curve(key):
    """The discharge curve of the stored hardware type `key`, read from the
    registry whatever the production switch says, so a pending frame of a
    hidden type still shows its own curve. An unknown type reads as legacy."""
    profile = hardware.REGISTRY.get(key) if isinstance(key, str) else None
    return None if profile is None else profile.battery.curve


def _hardware_label(key):
    profile = hardware.REGISTRY.get(key)
    return profile.label if profile is not None else key


class _Signals(NamedTuple):
    """What `frame_signals` reads, kept whole so the Fleet list's attention
    reasons reuse the same configuration and check-in instead of reading
    them again."""
    state: str | None
    screen_off: bool
    critical: bool
    cfg: dict
    last_checkin_ts: str | None


def _signals(device, now_iso):
    cfg = device_config.load_device_config(device.state_dir)
    critical = wake.read_battery_critical(device.state_dir)
    last_ts = device_scope.last_check_in_ts(device.state_dir)
    next_triple = wake.next_wake_status(last_ts, cfg, battery_critical=critical)
    state = frame_state.resolve_state(*next_triple, now_iso)
    return _Signals(state, cfg.get("display_enabled") is False, critical, cfg, last_ts)


def frame_signals(device, now_iso):
    """(frame state, screen off, battery empty) of a frame, derived the way
    the frame's Home page derives them, so one frame has one status dot."""
    signals = _signals(device, now_iso)
    return signals.state, signals.screen_off, signals.critical


def _attention(device, signals, percent, curve, last_seen, now):
    """The attention reasons of a live frame; none for a frame that never
    checked in."""
    from companion import frame_attention
    if last_seen is None:
        return ()
    return frame_attention.reasons_for(
        device.state_dir, now, signals.last_checkin_ts, signals.cfg, signals.critical,
        percent, curve)


def _calibration_modes(state_dir, now, macs):
    """{mac: CalibrationMode} of the frames among `macs` with a calibration-screen record
    still running; empty when the database cannot be read."""
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except (sqlite3.Error, fleet_db.FleetDbError, OSError):
        return {}
    try:
        found = {
            mac: frame_calibration.calibration_mode(conn, mac, int(now.timestamp()))
            for mac in macs}
        return {
            mac: mode for mac, mode in found.items()
            if mode.state != frame_calibration.MODE_OFF}
    except (sqlite3.Error, fleet_db.FleetDbError, OSError):
        return {}
    finally:
        conn.close()


def _frame_profiles(state_dir):
    """{mac: profile} of every frame with a stored profile; empty when the
    database cannot be read, so every frame reads as plane."""
    try:
        conn = fleet_db.connect_readonly(state_dir)
    except (sqlite3.Error, fleet_db.FleetDbError, OSError):
        return {}
    try:
        return frame_profile.fleet_profiles(conn)
    except (sqlite3.Error, fleet_db.FleetDbError, OSError):
        return {}
    finally:
        conn.close()


def _with_profiles(rows, profiles):
    """`rows` with each live and pending frame carrying its stored profile;
    a retired frame keeps the default."""
    return [
        row if row.kind == fleet_page.KIND_RETIRED
        else row._replace(frame_profile=profiles.get(row.mac, frame_profile.DEFAULT_PROFILE))
        for row in rows]


def _device_rows(state_dir, device_rows, now, labels):
    # Imported on use: page_context loads modules that import this one.
    from companion import page_context
    modes = _calibration_modes(state_dir, now, [str(row["mac"]) for row in device_rows])
    by_id = {str(row["id"]): row for row in device_rows}
    rows = []
    for device in device_scope.load_devices(state_dir):
        row = by_id.get(device.id)
        if row is None:
            continue
        status = device_scope.device_status(device, now.timestamp())
        signals = _signals(device, now.isoformat(timespec="seconds"))
        curve = page_context.device_curve(device)
        last_seen = device_scope.last_check_in_epoch(device.state_dir)
        percent = 0 if signals.critical else _percent(
            state_store.load_battery_state(device.state_dir), curve)
        rows.append(fleet_page.FleetRow(
            kind=fleet_page.KIND_LIVE, frame_id=device.id,
            name=row["name"] or fleet_page.unnamed_text(), mono_id=device.id,
            owner_email=row["owner_email"], previous_owner=False,
            hardware=_hardware_label(device.hardware_type),
            last_seen=last_seen, battery_percent=percent,
            offline=status == device_scope.STATUS_OFFLINE,
            state=signals.state, screen_off=signals.screen_off,
            attention=_attention(device, signals, percent, curve, last_seen, now),
            hardware_type=device.hardware_type, mac=str(row["mac"]),
            label_id=labels.get(str(row["mac"]), ""),
            **_calibration_fields(modes.get(str(row["mac"])))))
    return rows


def _calibration_fields(mode):
    """The FleetRow keywords for a frame's calibration-screen mode (None: no record)."""
    if mode is None:
        return {}
    return {"calibration": mode.state, "calibration_until": mode.until}


def _epoch(value):
    """`value` as epoch seconds when the column holds a number, else None."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _code_issued_at(row):
    """When the pairing code now stored for a pending frame was issued: the
    expiry minus the fixed code lifetime; None while no code is stored."""
    expires = _epoch(row["code_expires_at"])
    return None if expires is None else expires - pairing_code.CODE_TTL_S


def _first_contact(contact):
    """(state word, firmware) of a pending frame's first contact."""
    if contact is None:
        return fleet_ops.CONTACT_WAITING, ""
    if contact.last_seen_at is not None:
        return fleet_ops.CONTACT_SEEN, contact.fw_version or ""
    return (fleet_ops.CONTACT_ENROLLED if contact.enrolled else fleet_ops.CONTACT_WAITING), ""


def _pending_rows(pending_rows, emails, found):
    labels, prepared = found
    rows = []
    for row in pending_rows:
        retired = row["status"] == fleet_db.PENDING_STATUS_RETIRED
        record, contact = prepared.get(str(row["mac"]), (None, None))
        contact_state, firmware = _first_contact(contact)
        owner_id = row["previous_owner_user_id"]
        rows.append(fleet_page.FleetRow(
            kind=fleet_page.KIND_RETIRED if retired else fleet_page.KIND_PENDING,
            frame_id=str(row["id"]),
            name=(
                (row["previous_name"] or fleet_page.unnamed_text()) if retired
                else str(row["mac"])),
            mono_id=(
                str(row["previous_device_id"] or row["id"]) if retired else str(row["id"])),
            owner_email=emails.get(owner_id) if retired else None,
            previous_owner=retired,
            hardware=_hardware_label(str(row["hardware_type"])),
            last_seen=row["last_seen_at"],
            battery_percent=_percent(
                row["battery_mv"], _stored_type_curve(str(row["hardware_type"]))),
            offline=False,
            retired_at=_epoch(row["retired_at"]) if retired else None,
            code_issued_at=None if retired else _code_issued_at(row),
            label_id=labels.get(str(row["mac"]), ""),
            mac=str(row["mac"]), hardware_type=str(row["hardware_type"]),
            release=record.release if record is not None else "",
            pack_mah=record.pack_nominal_mah if record is not None else None,
            contact="" if retired else contact_state, fw_version=firmware))
    return rows


def _access_views(state_dir, principal):
    """((frame id, Manage access view), ...) for the frames `principal` can
    manage access of; empty without a principal or when the database cannot
    be read."""
    if principal is None:
        return ()
    views = []
    try:
        conn = fleet_db.connect(state_dir)
        try:
            for device in device_scope.load_devices(state_dir):
                view = co_managers.access_view(conn, device, principal)
                if view is not None:
                    views.append((device.id, view))
        finally:
            conn.close()
    except (sqlite3.Error, fleet_db.FleetDbError, OSError):
        return ()
    return tuple(views)


def owner_options(users, first_id=None):
    """(id, label) of every enabled user; the user `first_id` leads."""
    options = [
        (str(row["id"]), fleet_page.owner_label(row["email"], row["role"]))
        for row in users if not row["disabled"]]
    options.sort(key=lambda option: option[0] != str(first_id))
    return tuple(options)


def pairing_owners(state_dir, first_id):
    """The Owner choices of the administrator's Add a frame page."""
    conn = fleet_db.connect(state_dir)
    try:
        return owner_options(fleet_db.list_users(conn), first_id)
    finally:
        conn.close()


def build_view(state_dir, principal=None, **state):
    """The `FleetView` for the current database plus the form state of a
    refused submission (`state` overrides the form fields)."""
    users, device_rows, pending_rows, found = _read_all(state_dir)
    now = datetime.datetime.now(datetime.timezone.utc)
    emails = {row["id"]: row["email"] for row in users}
    rows = _device_rows(state_dir, device_rows, now, found[0])
    rows += _pending_rows(pending_rows, emails, found)
    rows = _with_profiles(rows, _frame_profiles(state_dir))
    owners = owner_options(users)
    return fleet_page.FleetView(
        rows=tuple(fleet_page.sort_rows(rows)), owners=owners,
        now=now, access=_access_views(state_dir, principal), **state)


def _page_body(h, query, state):
    view = build_view(h.args.state_dir, principal=h._safe_principal(), **state)
    page = console_fleet_view.page_html(h, query, view)
    return page if _is_system(query) else page + fleet_page.render(view)


def _is_system(query):
    """The System view is a page of its own: no frames list and none of the
    Fleet page's dialogs."""
    return query.get(console_fleet_view.VIEW_QUERY) == [console_fleet_view.VIEW_SYSTEM]


def _render(h, status=200, query=None, **state):
    from companion.console import routes as console_routes
    system = _is_system(query or {})
    return h._console_page(
        console_routes.FLEET_ROUTE,
        console_fleet_view.SYSTEM_HEADING if system else None,
        lambda: _page_body(h, query or {}, state),
        console_fleet_view.SYSTEM_SUB if system else None, status=status,
        page_flash=console_fleet_view.query_flash_html(h, query or {}),
        omit_title=not system, scripts=console_fleet_view.page_scripts(system))


def handle_fleet_get(h, m):
    from urllib.parse import parse_qs, urlsplit
    query = parse_qs(urlsplit(h.path).query)
    if query.get(fleet_page.PAIR_QUERY_FLAG) == ["1"]:
        # The old Add a frame address: the dialog became the page.
        return h.redirect(PAIR_FRAME_PATH)
    return _render(
        h, query=query,
        open_access=(query.get(co_managers_card.ACCESS_QUERY) or [""])[0])


# ---- register -----------------------------------------------------------


def _normalise_mac(raw):
    """`aa:bb:cc:dd:ee:ff` for a MAC typed with colons, hyphens or none."""
    text = raw.strip().lower().replace("-", ":")
    if _BARE_MAC_RE.match(text):
        text = ":".join(text[i:i + 2] for i in range(0, 12, 2))
    return text if fleet_db.is_mac(text) else None


def handle_register(h, m):
    form = h.read_form()
    mac = _normalise_mac(form.get(fleet_page.MAC_FIELD, ""))
    secret_hash = form.get(fleet_page.HASH_FIELD, "").strip().lower()
    hardware_type = form.get(fleet_page.HARDWARE_FIELD, "")
    errors = []
    if mac is None:
        errors.append(i18n.t(fleet_page.REGISTER_MAC_ERROR))
    if not _HASH_RE.match(secret_hash):
        errors.append(i18n.t(fleet_page.REGISTER_HASH_ERROR))
    if hardware_type not in hardware.available_types():
        errors.append(i18n.t(fleet_page.REGISTER_HARDWARE_ERROR))
    if errors:
        # Nothing typed is echoed: a refused paste may be a secret.
        return _render(h, status=400, register_errors=tuple(errors))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        fleet_ops.register_frame(conn, mac, secret_hash, hardware_type, audit.actor_for(h))
    except fleet_ops.DuplicateFrame:
        return h.redirect(FLEET_PATH, set_cookie=console_flash.queue_flash(FLASH_DUPLICATE))
    finally:
        conn.close()
    return h.redirect(FLEET_PATH, set_cookie=console_flash.queue_flash(FLASH_REGISTERED))


# ---- pair ---------------------------------------------------------------


def session_key(h):
    """First 16 hex of sha256 of the raw session token; never the token."""
    token = h._raw_session_token() or ""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:_SESSION_KEY_HEX]


def docked_toast(tone, title_msg, detail_msg):
    from companion.ui import components as ui_components
    return ui_components.toast_html(
        i18n.t(title_msg), i18n.t(detail_msg), tone=tone, docked=True)


def owner_choice(raw):
    """The chosen owner id, or None when it is not a plain integer."""
    text = raw.strip()
    return int(text) if text.isascii() and text.isdigit() and len(text) < 10 else None


def owner_is_active(state_dir, owner_id):
    conn = fleet_db.connect(state_dir)
    try:
        disabled = fleet_db.get_user_disabled(conn, owner_id)
    finally:
        conn.close()
    return disabled is False


def audit_refusal(h, transitioned):
    """Audit a refused code (reason enum only, never the guess) and, once, a
    lockout transition."""
    conn = fleet_db.connect(h.args.state_dir)
    try:
        actor = audit.actor_for(h)
        fleet_ops.record_claim_failure(conn, actor, fleet_ops.FAIL_INVALID)
        if transitioned:
            fleet_ops.record_claim_failure(conn, actor, fleet_ops.FAIL_THROTTLED)
    finally:
        conn.close()


def record_refused_attempt(h, key):
    """Advance both throttles (no short-circuit) for a refused code and
    audit it."""
    started_session = SESSION_THROTTLE.record_failure(key)
    started_global = GLOBAL_THROTTLE.record_failure(_GLOBAL_KEY)
    audit_refusal(h, started_session or started_global)


def is_locked(key):
    """True when the session bucket `key` or the global bucket is locked;
    checked before any code is evaluated."""
    return SESSION_THROTTLE.locked_for(key) or GLOBAL_THROTTLE.locked_for(_GLOBAL_KEY)


def claim_code(h, code, owner_id):
    """(device id, frame name, owner email) of the frame the typed `code`
    turns into a device of `owner_id`. Raises fleet_ops.ClaimRefused or
    fleet_ops.OwnerUnavailable."""
    conn = fleet_db.connect(h.args.state_dir)
    try:
        result = fleet_ops.claim_pairing_code(
            conn, h.args.state_dir, code, owner_id, audit.actor_for(h))
        device = fleet_db.get_device(conn, result.device_id)
        owner_email = fleet_db.get_user_email(conn, owner_id)
    finally:
        conn.close()
    # A frame without a name is shown as "Unnamed frame", never by its id.
    frame = (device["name"] if device is not None and device["name"]
             else fleet_page.unnamed_text())
    return result.device_id, frame, owner_email or ""


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(FLEET_PATH), handle_fleet_get, route_types.ADMIN_ONLY),
    route_types.Route(
        "POST", route_types.Exact(REGISTER_PATH), handle_register,
        route_types.ADMIN_ONLY, csrf=True),
)
