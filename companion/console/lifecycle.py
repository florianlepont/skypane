# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes for the lifecycle area: reassign and re-activate a
frame, reset its settings, delete its history, and the read-only Audit log
page.

Security invariants:
- Every frame action is admin-only and carries a CSRF token.
- The frame id in the path is shape-checked before any lookup.
- A reassign changes only the owner and removes the co-managers; it never
  touches a frame's files.
- Resetting settings and deleting history touch only the frame's own
  `device_config.json` and `history.db`, and write no archive copy of what a
  deletion removes.
- A frame's directory is wiped only while no poll for it can write: the busy
  guard holds the in-process lock and the cross-process poll-cycle lock.
- The audit page has one GET route; nothing here changes or deletes a row.
"""
import contextlib
import datetime
import json
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

from companion import audit, device_scope, i18n, route_types
from companion.console import flash as console_flash
from companion.console import pairing as console_pairing
from companion.console.pairing import owner_choice as _owner_choice
from companion.pages import audit_page, fleet_page, pair_console_page
from server import device_dirs, fleet_db, fleet_ops, frame_options, hardware

# Same literals as companion/console/routes.py (which imports this module, so
# it cannot be imported at module level); a test pins that the two agree.
FRAME_ACTION_PREFIX = "/fleet/frames/"
REACTIVATE_SUFFIX = "/reactivate"
REASSIGN_SUFFIX = "/reassign"
RETIRE_SUFFIX = "/retire"
RESET_SETTINGS_SUFFIX = "/reset-settings"
DELETE_HISTORY_SUFFIX = "/delete-history"
LABEL_SUFFIX = "/label"
PAIR_PREFIX = "/fleet/pair/"
LABEL_PAGE_PREFIX = "/fleet/prepare/label/"
FLEET_PATH = "/fleet"
AUDIT_PATH = "/audit"

OWNER_FIELD = "owner_user_id"

FLASH_REASSIGNED = "lifecycle.reassigned"
FLASH_REACTIVATED = "lifecycle.reactivated"
FLASH_RETIRED = "lifecycle.retired"
FLASH_SETTINGS_RESET = "lifecycle.settings_reset"
FLASH_HISTORY_DELETED = "lifecycle.history_deleted"
FLASH_BUSY = "lifecycle.busy"
FLASH_NOT_FOUND = "lifecycle.not_found"
FLASH_OWNER_UNAVAILABLE = "lifecycle.owner_unavailable"
FLASH_SAME_OWNER = "lifecycle.same_owner"
FLASH_FAILED = "lifecycle.failed"
FLASH_ARCHIVE_FAILED = "lifecycle.archive_failed"

console_flash.register_flash(
    FLASH_REASSIGNED, "success",
    i18n.msg("admin_lifecycle.flash_reassigned", "Frame reassigned"),
    i18n.msg("admin_lifecycle.flash_reassigned_detail", "{frame} now belongs to {email}."))
console_flash.register_flash(
    FLASH_RETIRED, "success",
    i18n.msg("admin_lifecycle.flash_retired", "Frame unpaired"),
    i18n.msg(
        "admin_lifecycle.flash_retired_detail",
        "{frame} shows a retired screen at its next update. Its data is kept."))
console_flash.register_flash(
    FLASH_REACTIVATED, "success",
    i18n.msg("admin_lifecycle.flash_reactivated", "Frame re-activated"),
    i18n.msg(
        "admin_lifecycle.flash_reactivated_detail",
        "Press Reset on the frame to show its pairing code now. Otherwise it "
        "appears at its next wake, up to 24 hours from now."))
console_flash.register_flash(
    FLASH_SETTINGS_RESET, "success",
    i18n.msg("admin_lifecycle.flash_settings_reset", "Settings reset"),
    i18n.msg(
        "admin_lifecycle.flash_settings_reset_detail",
        "{frame} is back to its default connection frequency, image refresh and LED."))
console_flash.register_flash(
    FLASH_HISTORY_DELETED, "success",
    i18n.msg("admin_lifecycle.flash_history_deleted", "History deleted"),
    i18n.msg(
        "admin_lifecycle.flash_history_deleted_detail",
        "The flights seen, the battery measurements and the airline collection "
        "of {frame} are erased."))
console_flash.register_flash(
    FLASH_BUSY, "error",
    i18n.msg("admin_lifecycle.flash_frame_busy", "Frame is busy"),
    i18n.msg(
        "admin_lifecycle.flash_frame_busy_detail",
        "An update for this frame is running. Try again in a minute."))
console_flash.register_flash(
    FLASH_NOT_FOUND, "error",
    i18n.msg("admin_lifecycle.flash_frame_not_found", "Frame not found"),
    i18n.msg(
        "admin_lifecycle.flash_frame_not_found_detail",
        "It may already have been changed. Nothing was modified."))
console_flash.register_flash(
    FLASH_OWNER_UNAVAILABLE, "error",
    i18n.msg("admin_lifecycle.flash_owner_unavailable", "Choose an active owner"),
    i18n.msg(
        "admin_lifecycle.flash_owner_unavailable_detail",
        "That user is disabled or does not exist. Nothing was modified."))
console_flash.register_flash(
    FLASH_SAME_OWNER, "error",
    i18n.msg("admin_lifecycle.flash_same_owner", "Already the owner"),
    i18n.msg(
        "admin_lifecycle.flash_same_owner_detail",
        "That user already owns this frame. Nothing was modified."))
console_flash.register_flash(
    FLASH_FAILED, "error",
    i18n.msg("admin_lifecycle.flash_action_failed", "Action failed"),
    i18n.msg(
        "admin_lifecycle.flash_action_failed_detail",
        "The frame could not be changed. Its data was kept. See the audit log."))
console_flash.register_flash(
    FLASH_ARCHIVE_FAILED, "error",
    i18n.msg("admin_lifecycle.flash_archive_failed", "History not archived"),
    i18n.msg(
        "admin_lifecycle.flash_archive_failed_detail",
        "Nothing was changed: the frame's battery history could not be archived. "
        "See the activity log."))


# ---- guards -----------------------------------------------------------------


@contextlib.contextmanager
def busy_guard(state_dir):
    """Yield True while neither the in-process poll lock nor the cross-process
    poll-cycle lock for `state_dir` is held by someone else; False otherwise.
    Neither lock is ever waited for."""
    from server import poll_cycle
    lock = device_scope.poll_lock_for(state_dir)
    with contextlib.ExitStack() as stack:
        if not lock.acquire(blocking=False):
            yield False
            return
        stack.callback(lock.release)
        try:
            stack.enter_context(poll_cycle.poll_cycle_lock(state_dir, 0))
        except poll_cycle.PollBusy:
            yield False
            return
        yield True


def _back(flash_key, **params):
    return console_flash.queue_flash(flash_key, **params)


def _failure_reason(exc):
    """The audited reason word for a failed operation; never the message."""
    if isinstance(exc, ValueError):
        return fleet_ops.FAIL_INVALID_PATH
    if isinstance(exc, fleet_ops.OpsError):
        return fleet_ops.FAIL_REFUSED
    return fleet_ops.FAIL_STORAGE


def _failed(conn, h, action, target_type, target_id, exc):
    """Audit a failed lifecycle action and flash the error instead of a 500."""
    with contextlib.suppress(sqlite3.Error, OSError, ValueError):
        fleet_ops.record_failure(
            conn, audit.actor_for(h), action, target_type, target_id,
            _failure_reason(exc))
    return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_FAILED))


_OPERATION_ERRORS = (fleet_ops.OpsError, ValueError, OSError, sqlite3.Error)


def _frame_label(device):
    return str(device["name"]) if device["name"] else fleet_page.unnamed_text()


# ---- handlers -------------------------------------------------------------


def _frame_option(h, m, operation, action, flash_key):
    """Run `operation` (a `frame_options` function) on the frame in the path
    and answer with the frame's page and a flash."""
    device_id = m.captured
    if not device_dirs.DEVICE_ID_RE.match(device_id):
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        device = fleet_db.get_device(conn, device_id)
        if device is None:
            return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
        label = _frame_label(device)
        try:
            operation(conn, h.args.state_dir, device_id, audit.actor_for(h), busy_guard)
        except fleet_ops.NotFound:
            return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
        except fleet_ops.FrameBusy:
            return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_BUSY))
        except _OPERATION_ERRORS as exc:
            return _failed(conn, h, action, "device", device_id, exc)
    finally:
        conn.close()
    return h.redirect(
        "%s?frame=%s" % (FLEET_PATH, device_id),
        set_cookie=_back(flash_key, frame=label))


def handle_retire(h, m):
    """Unpair a frame: park it as a retired row that keeps its data and token."""
    device_id = m.captured
    if not device_dirs.DEVICE_ID_RE.match(device_id):
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        device = fleet_db.get_device(conn, device_id)
        if device is None:
            return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
        label = _frame_label(device)
        try:
            fleet_ops.retire_frame(conn, h.args.state_dir, device_id, audit.actor_for(h))
        except fleet_ops.NotFound:
            return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
        except _OPERATION_ERRORS as exc:
            return _failed(conn, h, fleet_ops.ACTION_RETIRE, "device", device_id, exc)
    finally:
        conn.close()
    return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_RETIRED, frame=label))


def handle_reset_settings(h, m):
    return _frame_option(
        h, m, frame_options.reset_settings, frame_options.ACTION_RESET_SETTINGS,
        FLASH_SETTINGS_RESET)


def handle_delete_history(h, m):
    return _frame_option(
        h, m, frame_options.delete_history, frame_options.ACTION_DELETE_HISTORY,
        FLASH_HISTORY_DELETED)


def handle_label(h, m):
    """Mint (once) and open the identity label of any registered frame."""
    device_id = m.captured
    if not device_dirs.DEVICE_ID_RE.match(device_id):
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        label_id = fleet_ops.label_for_device(conn, device_id)
    except fleet_ops.NotFound:
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    except _OPERATION_ERRORS:
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_FAILED))
    finally:
        conn.close()
    return h.redirect(LABEL_PAGE_PREFIX + label_id)


def _pairing_target(h, pending_id):
    """(hardware type name, owner choices) for a pending frame, or None when
    the id is malformed or names no frame waiting to be paired."""
    if not fleet_db.PENDING_ID_RE.match(pending_id):
        return None
    conn = fleet_db.connect(h.args.state_dir)
    try:
        row = fleet_db.get_pending(conn, pending_id)
        users = fleet_db.list_users(conn)
    finally:
        conn.close()
    if row is None or row["status"] != fleet_db.PENDING_STATUS_PENDING:
        return None
    principal = h._principal()
    profile = hardware.REGISTRY.get(row["hardware_type"])
    options = console_pairing.owner_options(users, principal.user_id)
    return (
        profile.label if profile is not None else row["hardware_type"],
        pair_console_page.owner_choices(options, principal.user_id, principal.email))


def handle_pair_get(h, m):
    """The page where an administrator chooses the owner of a pending frame."""
    pending_id = m.captured
    try:
        target = _pairing_target(h, pending_id)
    except (sqlite3.Error, fleet_db.FleetDbError):
        return h.send_html(503, h._not_found_page())
    if target is None:
        return h.send_html(404, h._not_found_page())
    from companion.console import routes as console_routes
    type_name, choices = target
    return h._console_page(
        console_routes.FLEET_ROUTE, pair_console_page.TITLE,
        lambda: pair_console_page.render(pending_id, type_name, choices))


def handle_pair(h, m):
    """Associate a pending frame with the chosen active owner, no code typed."""
    pending_id = m.captured
    owner_id = _owner_choice(h.read_form().get(OWNER_FIELD, ""))
    if not fleet_db.PENDING_ID_RE.match(pending_id):
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    if owner_id is None:
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_OWNER_UNAVAILABLE))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        result = fleet_ops.claim_pending(
            conn, h.args.state_dir, pending_id, owner_id, audit.actor_for(h))
        device = fleet_db.get_device(conn, result.device_id)
        email = fleet_db.get_user_email(conn, owner_id) or ""
    except fleet_ops.ClaimRefused:
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    except fleet_ops.OwnerUnavailable:
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_OWNER_UNAVAILABLE))
    except _OPERATION_ERRORS as exc:
        return _failed(conn, h, fleet_ops.ACTION_CLAIM, "pending", pending_id, exc)
    finally:
        conn.close()
    return h.redirect(
        "%s?frame=%s" % (FLEET_PATH, result.device_id),
        set_cookie=_back(console_pairing.FLASH_PAIRED, frame=_frame_label(device), email=email))


def handle_reactivate(h, m):
    pending_id = m.captured
    if not fleet_db.PENDING_ID_RE.match(pending_id):
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        fleet_ops.reactivate_frame(
            conn, h.args.state_dir, pending_id, audit.actor_for(h), busy_guard)
    except fleet_ops.NotFound:
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    except fleet_ops.FrameBusy:
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_BUSY))
    except fleet_ops.ArchiveFailed:
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_ARCHIVE_FAILED))
    except _OPERATION_ERRORS as exc:
        return _failed(conn, h, fleet_ops.ACTION_REACTIVATE, "pending", pending_id, exc)
    finally:
        conn.close()
    return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_REACTIVATED))


def _reassign_refusal(conn, device_id, owner_id):
    """The flash key refusing this reassign before anything runs, or None."""
    device = fleet_db.get_device(conn, device_id)
    if device is None:
        return FLASH_NOT_FOUND
    if owner_id is None:
        return FLASH_OWNER_UNAVAILABLE
    if fleet_db.get_user_disabled(conn, owner_id) is not False:
        return FLASH_OWNER_UNAVAILABLE
    if device["owner_user_id"] == owner_id:
        return FLASH_SAME_OWNER
    return None


def handle_reassign(h, m):
    device_id = m.captured
    if not device_dirs.DEVICE_ID_RE.match(device_id):
        return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
    owner_id = _owner_choice(h.read_form().get(OWNER_FIELD, ""))
    conn = fleet_db.connect(h.args.state_dir)
    try:
        refusal = _reassign_refusal(conn, device_id, owner_id)
        if refusal is not None:
            return h.redirect(FLEET_PATH, set_cookie=_back(refusal))
        try:
            fleet_ops.reassign_frame(conn, device_id, owner_id, audit.actor_for(h))
        except fleet_ops.NotFound:
            return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_NOT_FOUND))
        except fleet_ops.OwnerUnavailable:
            return h.redirect(FLEET_PATH, set_cookie=_back(FLASH_OWNER_UNAVAILABLE))
        except _OPERATION_ERRORS as exc:
            return _failed(conn, h, fleet_ops.ACTION_REASSIGN, "device", device_id, exc)
        device = fleet_db.get_device(conn, device_id)
        email = fleet_db.get_user_email(conn, owner_id) or ""
        label = _frame_label(device) if device is not None else device_id
    finally:
        conn.close()
    return h.redirect(
        "%s?frame=%s&tab=access" % (FLEET_PATH, device_id),
        set_cookie=_back(FLASH_REASSIGNED, frame=label, email=email))


# ---- audit log page -----------------------------------------------------------

_MAX_PAGE_DIGITS = 9


def _query_value(h, name):
    values = parse_qs(urlsplit(h.path).query).get(name)
    return values[0] if values else ""


def _category(raw):
    return raw if raw in fleet_db.AUDIT_CATEGORIES else "all"


def _page_number(raw):
    """The requested page: 1 for anything that is not a positive integer."""
    text = raw.strip()
    if not (text.isascii() and text.isdigit()) or len(text) > _MAX_PAGE_DIGITS:
        return 1
    return max(1, int(text))


_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
# A search reads the newest events of its chip up to this many, so a page stays quick.
SEARCH_SCAN = 2000


def _search_text(raw):
    """The requested search: control characters dropped, white space collapsed and
    the text cut to what the field allows."""
    return " ".join(_CONTROL_CHARS.sub(" ", raw).split())[:audit_page.MAX_SEARCH_CHARS]


_CO_MANAGER_ACTIONS = (fleet_db.ACTION_CO_MANAGER_ADD, fleet_db.ACTION_CO_MANAGER_REMOVE)


def _co_manager_note(conn, row):
    """The person and reason of a successful co-manager row, read from the
    stored detail through a whitelist of two keys; nothing else in the detail
    is used. None for every other row."""
    if row["action"] not in _CO_MANAGER_ACTIONS or row["outcome"] != "ok":
        return None
    try:
        detail = json.loads(row["detail"] or "")
    except ValueError:
        detail = None
    if not isinstance(detail, dict):
        detail = {}
    user_id, via = detail.get("co_manager_user_id"), detail.get("via")
    email = ""
    if isinstance(user_id, int) and not isinstance(user_id, bool):
        email = fleet_db.get_user_email(conn, user_id) or ""
    return audit_page.CoManagerNote(email, via if isinstance(via, str) else "")


def _event(conn, row):
    return audit_page.AuditEvent(
        ts=int(row["ts"]), actor_label=str(row["actor_label"]),
        actor_is_user=row["actor_user_id"] is not None, action=str(row["action"]),
        target_primary=fleet_db.audit_target_name(
            conn, row["target_type"], row["target_id"]),
        target_id=None if row["target_id"] is None else str(row["target_id"]),
        outcome=str(row["outcome"]), source_ip=row["source_ip"],
        note=_co_manager_note(conn, row),
        checks=audit_page.checks_from_detail(str(row["action"]), row["detail"]),
        margins=audit_page.margins_from_detail(str(row["action"]), row["detail"]),
        profiles=audit_page.profiles_from_detail(str(row["action"]), row["detail"]))


def _searched(conn, category, query, requested_page):
    """(events of the page, matches, page) of a search over the newest events of
    `category`; a page past the end falls back to the last page."""
    needle = query.casefold()
    matched = [
        event for event in (
            _event(conn, row) for row in fleet_db.list_audit(conn, category, SEARCH_SCAN, 0))
        if audit_page.matches(event, needle)]
    last_page = max(1, -(-len(matched) // audit_page.PAGE_SIZE))
    page = min(requested_page, last_page)
    start = (page - 1) * audit_page.PAGE_SIZE
    return tuple(matched[start:start + audit_page.PAGE_SIZE]), len(matched), page


def build_audit_view(state_dir, category, requested_page, query=""):
    """The `AuditView` for a category chip, a search text and a page; a page past
    the end falls back to the last page."""
    conn = fleet_db.connect(state_dir)
    try:
        overall = fleet_db.count_audit(conn, category)
        if query:
            events, total, page = _searched(conn, category, query, requested_page)
        else:
            total = overall
            last_page = max(1, -(-total // audit_page.PAGE_SIZE))
            page = min(requested_page, last_page)
            rows = fleet_db.list_audit(
                conn, category, audit_page.PAGE_SIZE, (page - 1) * audit_page.PAGE_SIZE)
            events = tuple(_event(conn, row) for row in rows)
    finally:
        conn.close()
    return audit_page.AuditView(
        events=events, category=category, total=total, page=page,
        now=datetime.datetime.now(datetime.timezone.utc), query=query, overall=overall)


def handle_audit_get(h, m):
    from companion.console import routes as console_routes
    category = _category(_query_value(h, audit_page.CATEGORY_QUERY))
    page = _page_number(_query_value(h, audit_page.PAGE_QUERY))
    query = _search_text(_query_value(h, audit_page.SEARCH_QUERY))
    return h._console_page(
        console_routes.AUDIT_ROUTE, None,
        lambda: audit_page.render(build_audit_view(h.args.state_dir, category, page, query)))


ROUTES = (
    route_types.Route(
        "POST", route_types.PrefixSuffix(FRAME_ACTION_PREFIX, REACTIVATE_SUFFIX),
        handle_reactivate, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(FRAME_ACTION_PREFIX, REASSIGN_SUFFIX),
        handle_reassign, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(FRAME_ACTION_PREFIX, RETIRE_SUFFIX),
        handle_retire, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(FRAME_ACTION_PREFIX, RESET_SETTINGS_SUFFIX),
        handle_reset_settings, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(FRAME_ACTION_PREFIX, DELETE_HISTORY_SUFFIX),
        handle_delete_history, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(FRAME_ACTION_PREFIX, LABEL_SUFFIX),
        handle_label, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(PAIR_PREFIX, ""),
        handle_pair, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "GET", route_types.PrefixSuffix(PAIR_PREFIX, ""),
        handle_pair_get, route_types.ADMIN_ONLY),
    route_types.Route(
        "GET", route_types.Exact(AUDIT_PATH), handle_audit_get, route_types.ADMIN_ONLY),
)
