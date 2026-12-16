# SPDX-License-Identifier: AGPL-3.0-only
"""Admin console routes for the users area: the Users page, invite, role
change, disable, enable, identity unlink and delete.

Security invariants:
- Every route is admin-only and every POST carries a CSRF token.
- A role is read only from the local user row. The accepted role names are
  exactly `user` and `admin`.
- The user id in the path is shape-checked (digits only) before any lookup.
- Each change and its audit row share one `BEGIN IMMEDIATE` transaction, so
  the last-administrator and self-action guards cannot be raced. A refusal
  rolls the change back and is audited afterwards as a denied row.
- Disabling, unlinking or deleting deletes the user's sessions in the same
  transaction. A delete runs the shared account deletion
  (`server.account_deletion`): the person's frames are retired and emptied,
  their address is redacted from the audit log, then their Auth0 identity is
  deleted. It is refused for the signed-in administrator and for the last
  active administrator, and nothing changes.
- The page never shows the issuer or subject of a linked identity.
- An invitation link is a one-time credential. It is rendered once, into the
  response of the POST that created it, sent `no-store` with `Pragma:
  no-cache` and `Referrer-Policy: no-referrer`. It is never put in the
  database, an audit row, a log record, a cookie, a flash or an address. The
  local invite is the only access gate: an Auth0 account alone grants nothing.
"""
import datetime
import os
import re
import sqlite3
from urllib.parse import parse_qs, urlencode, urlsplit

from companion import audit, identity_delete, auth0_management, i18n, route_types, static_files
from companion.console import flash as console_flash
from companion.ui import base as ui_base
from companion.pages import users_page
from server import account_deletion, fleet_db, fleet_sessions

# Same literals as companion/console/routes.py (which imports this module, so
# it cannot be imported at module level); a test pins that the two agree.
USERS_PATH = "/users"
USERS_INVITE_PATH = "/users/invite"
USER_ACTION_PREFIX = "/users/"
ROLE_SUFFIX = "/role"
DISABLE_SUFFIX = "/disable"
DELETE_SUFFIX = "/delete"
ENABLE_SUFFIX = "/enable"
UNLINK_SUFFIX = "/unlink"

DISABLE_ACTION = "user.disable"
ENABLE_ACTION = "user.enable"

_USER_ID_RE = re.compile(r"\A[0-9]{1,9}\Z")
_MAX_EMAIL_CHARS = 254
_ROLES = (users_page.ROLE_USER, users_page.ROLE_ADMIN)

FLASH_ROLE_SAVED = "users.role_saved"
FLASH_DISABLED = "users.disabled"
FLASH_ENABLED = "users.enabled"
FLASH_UNLINKED = "users.unlinked"
FLASH_DELETED = "users.deleted"
FLASH_DELETED_FRAME = "users.deleted_frame"
FLASH_DELETED_FRAMES = "users.deleted_frames"
FLASH_LAST_ADMIN = "users.last_admin"
FLASH_SELF_ACTION = "users.self_action"
FLASH_NOT_FOUND = "users.not_found"
FLASH_NOT_LINKED = "users.not_linked"
FLASH_BAD_ROLE = "users.bad_role"

_REFUSED_TITLE = i18n.msg("admin_users.flash_action_refused", "Action refused")
console_flash.register_flash(
    FLASH_ROLE_SAVED, "success",
    i18n.msg("admin_users.flash_role_saved", "Role saved"),
    i18n.msg("admin_users.flash_role_saved_detail", "{email} is now {role}."))
console_flash.register_flash(
    FLASH_DISABLED, "success",
    i18n.msg("admin_users.flash_user_disabled", "Account archived"),
    i18n.msg(
        "admin_users.flash_user_disabled_detail",
        "{email} is signed out and cannot sign in."))
console_flash.register_flash(
    FLASH_ENABLED, "success",
    i18n.msg("admin_users.flash_user_enabled", "Account reactivated"),
    i18n.msg("admin_users.flash_user_enabled_detail", "{email} can sign in again."))
console_flash.register_flash(
    FLASH_UNLINKED, "success",
    i18n.msg("admin_users.flash_identity_unlinked", "Sign-in reset"),
    i18n.msg(
        "admin_users.flash_identity_unlinked_detail",
        "{email} is signed out; their sign-in account is linked again at "
        "their next sign-in."))
_DELETED_TITLE = i18n.msg("admin_users.flash_user_deleted", "User deleted")
console_flash.register_flash(
    FLASH_DELETED, "success", _DELETED_TITLE,
    i18n.msg("admin_users.flash_user_deleted_detail", "{email} was deleted."))
console_flash.register_flash(
    FLASH_DELETED_FRAME, "success", _DELETED_TITLE,
    i18n.msg(
        "admin_users.flash_user_deleted_frame_detail",
        "{email} was deleted. Their frame is in Retired, emptied."))
console_flash.register_flash(
    FLASH_DELETED_FRAMES, "success", _DELETED_TITLE,
    i18n.msg(
        "admin_users.flash_user_deleted_frames_detail",
        "{email} was deleted. Their frames are in Retired, emptied."))
console_flash.register_flash(
    FLASH_LAST_ADMIN, "error", _REFUSED_TITLE,
    i18n.msg(
        "admin_users.flash_last_admin_detail",
        "At least one active administrator must remain."))
console_flash.register_flash(
    FLASH_SELF_ACTION, "error", _REFUSED_TITLE,
    i18n.msg(
        "admin_users.flash_self_action_detail",
        "You cannot disable, demote or delete yourself."))
console_flash.register_flash(
    FLASH_NOT_FOUND, "error",
    i18n.msg("admin_users.flash_user_not_found", "User not found"),
    i18n.msg(
        "admin_users.flash_user_not_found_detail",
        "It may already have been changed. Nothing was modified."))
console_flash.register_flash(
    FLASH_NOT_LINKED, "error",
    i18n.msg("admin_users.flash_nothing_to_unlink", "Nothing to unlink"),
    i18n.msg(
        "admin_users.flash_nothing_to_unlink_detail",
        "That user has no linked identity. Nothing was modified."))
console_flash.register_flash(
    FLASH_BAD_ROLE, "error",
    i18n.msg("admin_users.flash_choose_a_role", "Choose a role"),
    i18n.msg(
        "admin_users.flash_choose_a_role_detail",
        "The role must be User or Administrator. Nothing was modified."))


class _UnknownUser(Exception):
    """The target user row does not exist."""


class _NotLinked(Exception):
    """The target user has no linked identity."""


# ---- page ---------------------------------------------------------------


def _deletion_facts(conn, user_id):
    """What the Delete user confirmation lists for `user_id`."""
    facts = account_deletion.preview(conn, user_id)
    return {
        "owned_names": tuple(f.name or f.device_id for f in facts.owned),
        "has_places": facts.places > 0}


def _build_rows(conn, actor_id):
    raw = fleet_db.list_users_with_frame_counts(conn)
    active_admins = fleet_db.count_active_admins(conn)
    rows = []
    for row in raw:
        is_active_admin = row["role"] == "admin" and not row["disabled"]
        rows.append(users_page.UserRow(
            user_id=int(row["id"]), email=str(row["email"]), role=str(row["role"]),
            disabled=bool(row["disabled"]), has_identity=bool(row["has_identity"]),
            last_seen=None if row["last_seen_at"] is None else float(row["last_seen_at"]),
            frame_count=int(row["frame_count"]), is_self=int(row["id"]) == actor_id,
            is_last_admin=is_active_admin and active_admins <= 1,
            co_managed_count=int(row["co_managed_count"]),
            **_deletion_facts(conn, int(row["id"]))))
    return tuple(rows)


_HOST_RE = re.compile(r"[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?\Z")
_LOCAL_HOSTS = ("localhost", "127.0.0.1")


def _app_url(h):
    """The address people open this app at, from the request's Host header:
    https except for a loopback host. "" when the header is missing or is not
    a plain host name, so a hostile header never reaches the copied message."""
    host = (h.headers.get("Host") or "").strip()
    if _HOST_RE.match(host) is None:
        return ""
    scheme = "http" if host.split(":")[0] in _LOCAL_HOSTS else "https"
    return "%s://%s" % (scheme, host)


def _view(h, **invite_state):
    principal = h._safe_principal()
    actor_id = principal.user_id if principal is not None else None
    conn = fleet_db.connect(h.args.state_dir)
    try:
        rows = _build_rows(conn, actor_id)
    finally:
        conn.close()
    return users_page.UsersView(
        rows=rows, now=datetime.datetime.now(datetime.timezone.utc),
        app_url=_app_url(h), **invite_state)


# The scripts the Users page loads beyond the shared ones.
PAGE_SCRIPTS = (
    ui_base.LIST_FILTER_SCRIPT_SRC, ui_base.COPY_BUTTON_SCRIPT_SRC,
    ui_base.QUICK_SWITCH_SCRIPT_SRC)


def _render(h, status=200, **invite_state):
    from companion.console import routes as console_routes
    return h._console_page(
        console_routes.USERS_ROUTE, None,
        lambda: users_page.render(_view(h, **invite_state)),
        None, status=status,
        action_html=users_page.header_action_html,
        scripts=PAGE_SCRIPTS)


def _asked_role_change(h):
    """(user id, new role) of the role change the address asks to confirm,
    or None: the id and the role are checked, and a change that would change
    nothing asks nothing."""
    query = parse_qs(urlsplit(h.path).query)
    raw_id = (query.get(users_page.ROLE_CHANGE_PARAM) or [""])[0]
    role = (query.get(users_page.ROLE_FIELD) or [""])[0]
    if _USER_ID_RE.match(raw_id) is None or role not in _ROLES:
        return None
    return (int(raw_id), role) if _role_would_change(h, int(raw_id), role) else None


def handle_users_get(h, m):
    return _render(h, role_change=_asked_role_change(h))


# ---- invite -------------------------------------------------------------


INVITE_ACTION = "user.invite"
INVITATION_ACTION = "user.invitation"

_FAILURE_KIND = {
    auth0_management.REASON_NOT_CONFIGURED: users_page.FAIL_NOT_SET_UP,
    auth0_management.REASON_EXISTS_NO_CONNECTION_ID: users_page.FAIL_CONNECTION_ID,
    auth0_management.REASON_BAD_CONNECTION_ID: users_page.FAIL_CONNECTION_ID,
    auth0_management.REASON_RATE_LIMITED: users_page.FAIL_BUSY,
    auth0_management.REASON_BAD_TICKET_URL: users_page.FAIL_CUSTOM_DOMAIN,
    auth0_management.REASON_FORBIDDEN: users_page.FAIL_PERMISSIONS,
    auth0_management.REASON_CREATE: users_page.FAIL_CONNECTION_NAME,
    auth0_management.REASON_TOKEN: users_page.FAIL_CREDENTIALS,
    auth0_management.REASON_BAD_RESULT_URL: users_page.FAIL_RESULT_URL,
}


def _parse_invite(h):
    """(raw address, normalised address or None, role, field errors). An
    unticked Administrator box posts no role, which means a plain user."""
    form = h.read_form()
    raw_email = form.get(users_page.EMAIL_FIELD, "").strip()
    role = form.get(users_page.ROLE_FIELD, "") or users_page.ROLE_USER
    errors = {}
    email = None
    if len(raw_email) <= _MAX_EMAIL_CHARS:
        try:
            email = fleet_db.normalize_email(raw_email)
        except ValueError:
            email = None
    if email is None:
        errors["email_error"] = i18n.t(users_page.INVITE_EMAIL_ERROR)
    if role not in _ROLES:
        errors["role_error"] = i18n.t(users_page.INVITE_ROLE_ERROR)
    return raw_email, email, role, errors


def _awaiting_first_sign_in(conn, email):
    """The id of the enabled person with this address who has not signed in
    yet, else None: only such a person is sent a new link."""
    for row in _build_rows(conn, None):
        if row.email == email:
            if users_page.status_of(row) == users_page.STATUS_INVITED:
                return row.user_id
            return None
    return None


def handle_invite(h, m):
    raw_email, email, role, errors = _parse_invite(h)
    if errors:
        return _invite_failure(h, raw_email, role, errors)
    renewed = False
    conn = fleet_db.connect(h.args.state_dir)
    try:
        try:
            with fleet_db.transaction(conn):
                user_id = fleet_db.add_user(conn, email, role)
                audit.record_in(
                    h, conn, INVITE_ACTION, "user", str(user_id), "ok", {"role": role})
        except sqlite3.IntegrityError:
            user_id = _awaiting_first_sign_in(conn, email)
            if user_id is None:
                return _invite_failure(
                    h, raw_email, role,
                    {"email_error": i18n.t(users_page.INVITE_DUPLICATE_ERROR)})
            renewed = True
    finally:
        conn.close()
    return _send_invitation(h, email, user_id, renewed)


def _send_invitation(h, email, user_id, renewed):
    """Ask Auth0 for the person's link after the local invite is committed and
    show the outcome. The local invite stays whatever Auth0 answers."""
    ttl = (auth0_management.RENEWED_TICKET_TTL_SECONDS if renewed
           else auth0_management.FIRST_TICKET_TTL_SECONDS)
    result = auth0_management.create_invitation(os.environ, email, _app_url(h), ttl)
    detail = {"renewed": renewed}
    if result.ok:
        detail["ttl_sec"] = ttl
    else:
        detail["reason"] = result.reason
    audit.record_standalone(
        h, INVITATION_ACTION, "user", str(user_id), "ok" if result.ok else "failed", detail)
    if not result.ok:
        return _render(h, invite_failure=users_page.InviteFailure(
            email, _FAILURE_KIND.get(result.reason, users_page.FAIL_GENERIC)))
    return _render_one_time(h, invitation=users_page.Invitation(email, result.link, ttl))


def _send_one_time_html(h, code, html_str, set_cookies=()):
    """The response that carries a one-time link: never cached, never
    referred."""
    body = static_files.version_static_urls(html_str).encode("utf-8")
    h.send_response(code)
    h.send_header("Content-Type", "text/html; charset=utf-8")
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h.send_header("Pragma", "no-cache")
    for cookie in set_cookies:
        h.send_header("Set-Cookie", cookie)
    h._send_hardening_headers()
    h.end_headers()
    h.wfile.write(body)


def _render_one_time(h, **invite_state):
    # Both settings live on this request's handler instance only.
    h.referrer_policy = "no-referrer"
    h.send_html = lambda code, html_str, **kw: _send_one_time_html(
        h, code, html_str, kw.get("set_cookies", ()))
    return _render(h, **invite_state)


def _invite_failure(h, raw_email, role, errors):
    return _render(
        h, status=400, email_value=raw_email[:_MAX_EMAIL_CHARS],
        role_selected=role if role in _ROLES else users_page.ROLE_USER,
        open_invite_dialog=True, **errors)


# ---- row actions --------------------------------------------------------


def _back(flash_key, **params):
    return console_flash.queue_flash(flash_key, **params)


def _target_id(m):
    """The numeric user id from the path, or None for any other shape."""
    return int(m.captured) if _USER_ID_RE.match(m.captured) else None


def _actor_id(h):
    principal = h._safe_principal()
    return None if principal is None else principal.user_id


def _run_action(h, user_id, action, change, success_flash):
    """Run `change(conn, actor_id, row)` and write its audit row in one
    transaction. `change` returns (audit detail, flash params) or raises a
    guard error, in which case nothing is kept and a denied row is written.
    Returns the redirect response.
    """
    conn = fleet_db.connect(h.args.state_dir)
    try:
        try:
            with fleet_db.transaction(conn):
                row = fleet_db.get_user_account(conn, user_id)
                if row is None:
                    raise _UnknownUser()
                target = str(user_id)
                detail, params = change(conn, _actor_id(h), row)
                if detail is not None:
                    audit.record_in(h, conn, action, "user", target, "ok", detail or None)
        except _UnknownUser:
            return h.redirect(USERS_PATH, set_cookie=_back(FLASH_NOT_FOUND))
        except _NotLinked:
            return h.redirect(USERS_PATH, set_cookie=_back(FLASH_NOT_LINKED))
        except (fleet_db.LastAdminError, fleet_db.SelfActionError) as exc:
            reason = "self" if isinstance(exc, fleet_db.SelfActionError) else "last_admin"
            audit.record_standalone(
                h, action, "user", target, "denied", {"reason": reason})
            flash = FLASH_SELF_ACTION if reason == "self" else FLASH_LAST_ADMIN
            return h.redirect(USERS_PATH, set_cookie=_back(flash))
    finally:
        conn.close()
    if h._wants_no_content() and action in (DISABLE_ACTION, ENABLE_ACTION):
        # The Active switch updates in place: the page already shows the
        # result, so the answer is the confirmation the redirect would have shown.
        return _send_confirmation(h, console_flash.toast_for_key(success_flash, **params))
    return h.redirect(USERS_PATH, set_cookie=_back(success_flash, **params))


def _send_confirmation(h, toast_markup):
    """The switch's fetch answer: the toast, marked so the script knows it is
    the confirmation (a bare 200 never is one)."""
    if not toast_markup:
        return h.send_no_content()
    body = toast_markup.encode("utf-8")
    h.send_response(200)
    h.send_header("Content-Type", "text/html; charset=utf-8")
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Quick-Switch-Result", "toast")
    h._send_hardening_headers()
    h.end_headers()
    h.wfile.write(body)


def _unknown_id(h):
    return h.redirect(USERS_PATH, set_cookie=_back(FLASH_NOT_FOUND))


def _role_would_change(h, user_id, role):
    """Whether the user exists and holds another role than `role`."""
    conn = fleet_db.connect(h.args.state_dir)
    try:
        current = fleet_db.get_user_role(conn, user_id)
    finally:
        conn.close()
    return current is not None and current != role


def handle_role(h, m):
    user_id = _target_id(m)
    if user_id is None:
        return _unknown_id(h)
    form = h.read_form()
    role = form.get(users_page.ROLE_FIELD, "")
    if role not in _ROLES:
        return h.redirect(USERS_PATH, set_cookie=_back(FLASH_BAD_ROLE))
    confirmed = form.get(users_page.CONFIRMED_FIELD) == users_page.CONFIRMED_VALUE
    if not confirmed and _role_would_change(h, user_id, role):
        # Granting or removing administrator rights asks first: the Users
        # page opens on the confirmation and nothing is written.
        return h.redirect("%s?%s" % (USERS_PATH, urlencode(
            {users_page.ROLE_CHANGE_PARAM: user_id, users_page.ROLE_FIELD: role})))

    def change(conn, actor_id, row):
        if row["role"] == role:
            return None, {"email": row["email"], "role": users_page.role_name(role)}
        fleet_db.set_user_role_guarded(conn, actor_id, user_id, role)
        return (
            {"from": row["role"], "to": role},
            {"email": row["email"], "role": users_page.role_name(role)})

    return _run_action(h, user_id, "user.role", change, FLASH_ROLE_SAVED)


def handle_disable(h, m):
    user_id = _target_id(m)
    if user_id is None:
        return _unknown_id(h)

    def change(conn, actor_id, row):
        fleet_db.set_user_disabled_guarded(
            conn, actor_id, user_id, True, actor=audit.actor_for(h))
        return {}, {"email": row["email"]}

    return _run_action(h, user_id, DISABLE_ACTION, change, FLASH_DISABLED)


def handle_enable(h, m):
    user_id = _target_id(m)
    if user_id is None:
        return _unknown_id(h)

    def change(conn, actor_id, row):
        if not row["disabled"]:
            return None, {"email": row["email"]}
        fleet_db.set_user_disabled_guarded(conn, actor_id, user_id, False)
        return {}, {"email": row["email"]}

    return _run_action(h, user_id, ENABLE_ACTION, change, FLASH_ENABLED)


def handle_unlink(h, m):
    user_id = _target_id(m)
    if user_id is None:
        return _unknown_id(h)

    def change(conn, actor_id, row):
        if row["iss"] is None and row["sub"] is None:
            raise _NotLinked()
        # The same effect as `fleet_sessions.unlink_identity`, which opens a
        # transaction of its own and so cannot share the audit row's.
        fleet_sessions.delete_sessions_for_user(conn, user_id)
        fleet_sessions.clear_identity_link(conn, user_id)
        return {}, {"email": row["email"]}

    return _run_action(h, user_id, "user.unlink", change, FLASH_UNLINKED)


def _deleted_flash(result):
    count = len(result.retired)
    key = FLASH_DELETED if count == 0 else (
        FLASH_DELETED_FRAME if count == 1 else FLASH_DELETED_FRAMES)
    return _back(key, email=result.email)


def handle_delete(h, m):
    user_id = _target_id(m)
    if user_id is None:
        return _unknown_id(h)
    conn = fleet_db.connect(h.args.state_dir)
    try:
        result = account_deletion.delete_account(
            conn, h.args.state_dir, user_id, audit.actor_for(h),
            account_deletion.VIA_CONSOLE)
    except account_deletion.NotFound:
        return _unknown_id(h)
    except (fleet_db.LastAdminError, fleet_db.SelfActionError) as exc:
        reason = "self" if isinstance(exc, fleet_db.SelfActionError) else "last_admin"
        audit.record_standalone(
            h, account_deletion.ACTION_DELETE, "user", str(user_id), "denied",
            {"reason": reason})
        flash = FLASH_SELF_ACTION if reason == "self" else FLASH_LAST_ADMIN
        return h.redirect(USERS_PATH, set_cookie=_back(flash))
    finally:
        conn.close()
    identity_delete.delete_identity(h.args.state_dir, result)
    return h.redirect(USERS_PATH, set_cookie=_deleted_flash(result))


ROUTES = (
    route_types.Route(
        "GET", route_types.Exact(USERS_PATH), handle_users_get, route_types.ADMIN_ONLY),
    route_types.Route(
        "POST", route_types.Exact(USERS_INVITE_PATH), handle_invite,
        route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(USER_ACTION_PREFIX, ROLE_SUFFIX), handle_role,
        route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(USER_ACTION_PREFIX, DISABLE_SUFFIX),
        handle_disable, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(USER_ACTION_PREFIX, ENABLE_SUFFIX),
        handle_enable, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(USER_ACTION_PREFIX, UNLINK_SUFFIX),
        handle_unlink, route_types.ADMIN_ONLY, csrf=True),
    route_types.Route(
        "POST", route_types.PrefixSuffix(USER_ACTION_PREFIX, DELETE_SUFFIX),
        handle_delete, route_types.ADMIN_ONLY, csrf=True),
)
