# SPDX-License-Identifier: AGPL-3.0-only
"""Auth0 Management API client: create a database user and a password-change
ticket so an invited person can set a password and sign in, and delete the
user when their SkyPane account is deleted.

Required Management API scopes for the machine-to-machine application, and
no others:

    create:users          POST /api/v2/users
    create:user_tickets   POST /api/v2/tickets/password-change
    delete:users          DELETE /api/v2/users/{id}
    update:users          PATCH /api/v2/users/{id} (address and name changes)
    read:users            GET /api/v2/users-by-email (deleting an invited
                          person who never signed in)

The client credential is read only from the environment (the environment
file on the server); it is never written anywhere. This module does not log
at all and its results carry short reason codes only: the client secret, the
access token, the generated password and the ticket link never appear in an
exception, a reason, a repr or a log record. The ticket link is returned to
the caller once and kept nowhere here; it is returned only when it is an
https address on the configured Auth0 domain (or its custom domain).

Sign-in stays gated by the local invite row; an Auth0 account alone grants
nothing. The user payload carries no role and no metadata.

The one-time e-mail codes of the getting-started pages go through the
sign-in application's own credentials (Auth0 Passwordless, "email"
connection, code mode), not the Management client: `send_email_code` asks
Auth0 to mail a code, `verify_email_code` checks one with the passwordless
OTP grant, and `delete_code_identity` removes the passwordless "email|..."
user that the check leaves behind (scope `delete:users`). The code never
appears in a result either.

Every public function returns a result and never raises, so an Auth0 outage
cannot break the caller's local invite.
"""

import base64
import binascii
import dataclasses
import json
import re
import secrets
import time
import urllib.parse
from collections.abc import Callable, Mapping
from typing import Any

import requests

ENV_DOMAIN = "SKYPANE_AUTH0_DOMAIN"
ENV_CLIENT_ID = "SKYPANE_AUTH0_MGMT_CLIENT_ID"
ENV_CLIENT_SECRET = "SKYPANE_AUTH0_MGMT_CLIENT_SECRET"
ENV_CONNECTION = "SKYPANE_AUTH0_DB_CONNECTION"
ENV_CONNECTION_ID = "SKYPANE_AUTH0_DB_CONNECTION_ID"
ENV_CUSTOM_DOMAIN = "SKYPANE_AUTH0_CUSTOM_DOMAIN"
ENV_ALLOW_INSECURE = "SKYPANE_AUTH0_ALLOW_INSECURE_LOOPBACK"

LOOPBACK_HOSTS = ("127.0.0.1", "::1", "localhost")

CONNECT_TIMEOUT = 3.05
READ_TIMEOUT = 10
TOTAL_DEADLINE = 15
MAX_BYTES = 64 * 1024

# How long a password-change link lasts. The first invitation of a person
# gets the long one; a link created again for someone who has not signed in
# yet gets the short one. The caller chooses.
FIRST_TICKET_TTL_SECONDS = 5 * 24 * 3600
RENEWED_TICKET_TTL_SECONDS = 24 * 3600
# A password change from the Account page: the person is at their browser.
PASSWORD_TICKET_TTL_SECONDS = 10 * 60
EMAIL_MAX_LENGTH = 254
TICKET_URL_MAX_LENGTH = 2048
# An Auth0 connection id: "con_" and sixteen letters or digits.
_CONNECTION_ID_RE = re.compile(r"\Acon_[A-Za-z0-9]{16}\Z")
# An application (client) id: letters, digits, "-" and "_".
_CLIENT_ID_RE = re.compile(r"\A[A-Za-z0-9_-]{1,128}\Z")

REASON_NOT_CONFIGURED = "not_configured"
REASON_BAD_EMAIL = "bad_email"
REASON_BAD_RESULT_URL = "bad_result_url"
REASON_UNREACHABLE = "unreachable"
REASON_TOKEN = "token_failed"
REASON_CREATE = "create_failed"
REASON_TICKET = "ticket_failed"
REASON_BAD_RESPONSE = "bad_response"
REASON_EXISTS_NO_CONNECTION_ID = "user_exists_connection_id_missing"
REASON_BAD_CONNECTION_ID = "connection_id_invalid"
REASON_BAD_TTL = "bad_ttl"
REASON_BAD_TICKET_URL = "ticket_url_rejected"
REASON_BAD_CLIENT_ID = "bad_client_id"
REASON_RATE_LIMITED = "rate_limited"
REASON_FORBIDDEN = "permission_denied"
REASON_BAD_IDENTITY = "bad_identity"
REASON_EXISTS = "exists"
REASON_CHANGE_EMAIL = "change_email_failed"
REASON_OTHER_TENANT = "other_tenant"
REASON_DELETE = "delete_failed"
REASON_NAMES = "names_failed"
REASON_LOOKUP = "lookup_failed"
REASON_SEND_CODE = "send_code_failed"
REASON_WRONG_CODE = "wrong_code"

# A sign-in subject as Auth0 issues it ("auth0|<id>", "google-oauth2|<id>"):
# printable, no space, bounded; it is sent percent-encoded as one path segment.
SUB_MAX_LENGTH = 256


@dataclasses.dataclass(frozen=True)
class Reply:
    status: int
    body: bytes


class TransportError(Exception):
    """The request could not be completed; carries no detail."""


# A transport takes (url, json document, headers) and returns a Reply or
# raises TransportError.
Transport = Callable[[str, Mapping[str, Any], Mapping[str, str]], Reply]
# A deleter takes (url, headers) and returns a Reply or raises TransportError.
Deleter = Callable[[str, Mapping[str, str]], Reply]
# A getter has the same shape, for GET.
Getter = Deleter


@dataclasses.dataclass(frozen=True)
class Result:
    ok: bool
    reason: str = ""
    link: str = dataclasses.field(default="", repr=False)


@dataclasses.dataclass(frozen=True)
class MgmtConfig:
    base_url: str
    client_id: str
    client_secret: str = dataclasses.field(repr=False)
    connection: str = ""
    connection_id: str = ""
    custom_domain: str = ""

    @property
    def audience(self) -> str:
        return self.base_url + "/api/v2/"


def _scheme(domain: str, allow_insecure: bool) -> str:
    """https, or http only for a loopback domain behind the test flag;
    an empty string when the domain is not a bare host[:port]."""
    if any(mark in domain for mark in ("://", "/", "@", "?", "#", " ")):
        return ""
    try:
        host = urllib.parse.urlsplit("//" + domain).hostname or ""
    except ValueError:
        return ""
    if not host:
        return ""
    if host in LOOPBACK_HOSTS and allow_insecure:
        return "http"
    return "https"


def from_env(environ: Mapping[str, str]) -> MgmtConfig | None:
    """The configuration, or None when the credential is absent or
    incomplete (the invitation then stays local)."""
    def value(name: str) -> str:
        return (environ.get(name) or "").strip()

    domain = value(ENV_DOMAIN)
    client_id = value(ENV_CLIENT_ID)
    secret = value(ENV_CLIENT_SECRET)
    connection = value(ENV_CONNECTION)
    if not (domain and client_id and secret and connection):
        return None
    scheme = _scheme(domain, environ.get(ENV_ALLOW_INSECURE) == "1")
    if not scheme:
        return None
    custom = value(ENV_CUSTOM_DOMAIN)
    if custom and not _scheme(custom, False):
        return None
    return MgmtConfig(
        base_url="%s://%s" % (scheme, domain), client_id=client_id,
        client_secret=secret, connection=connection,
        connection_id=value(ENV_CONNECTION_ID), custom_domain=custom)


def configured(environ: Mapping[str, str]) -> bool:
    return from_env(environ) is not None


def _read_capped(response: Any, deadline: float) -> bytes:
    chunks = []
    total = 0
    for chunk in response.iter_content(chunk_size=8192):
        total += len(chunk)
        if total > MAX_BYTES or time.monotonic() > deadline:
            raise TransportError()
        chunks.append(chunk)
    return b"".join(chunks)


def requests_post_json(url: str, document: Mapping[str, Any],
                       headers: Mapping[str, str]) -> Reply:
    """POST JSON with hardened settings: no proxy or netrc lookup,
    certificate verification on, no redirects, bounded timeouts, a capped
    body and an overall deadline."""
    deadline = time.monotonic() + TOTAL_DEADLINE
    session = requests.Session()
    session.trust_env = False
    session.verify = True
    try:
        response = session.post(
            url, json=document, headers=dict(headers), allow_redirects=False,
            stream=True, verify=True, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
        try:
            return Reply(response.status_code, _read_capped(response, deadline))
        finally:
            response.close()
    except requests.RequestException:
        raise TransportError() from None
    finally:
        session.close()


def requests_delete(url: str, headers: Mapping[str, str]) -> Reply:
    """DELETE with the same hardened settings as `requests_post_json`."""
    return _hardened("DELETE", url, None, headers)


def requests_get(url: str, headers: Mapping[str, str]) -> Reply:
    """GET with the same hardened settings as `requests_post_json`."""
    return _hardened("GET", url, None, headers)


def requests_patch_json(url: str, document: Mapping[str, Any],
                        headers: Mapping[str, str]) -> Reply:
    """PATCH JSON with the same hardened settings as `requests_post_json`."""
    return _hardened("PATCH", url, document, headers)


def _hardened(method: str, url: str, document: Mapping[str, Any] | None,
              headers: Mapping[str, str]) -> Reply:
    deadline = time.monotonic() + TOTAL_DEADLINE
    session = requests.Session()
    session.trust_env = False
    session.verify = True
    try:
        response = session.request(
            method, url, json=document, headers=dict(headers), allow_redirects=False,
            stream=True, verify=True, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
        try:
            return Reply(response.status_code, _read_capped(response, deadline))
        finally:
            response.close()
    except requests.RequestException:
        raise TransportError() from None
    finally:
        session.close()


def _json_object(reply: Reply) -> dict[str, Any] | None:
    try:
        doc = json.loads(reply.body)
    except (ValueError, UnicodeError):
        return None
    return doc if isinstance(doc, dict) else None


def _call(post: Transport, url: str, document: Mapping[str, Any],
          headers: Mapping[str, str]) -> tuple[Reply | None, str]:
    try:
        return post(url, document, headers), ""
    except TransportError:
        return None, REASON_UNREACHABLE
    except Exception:  # a broken transport must not escape to the caller
        return None, REASON_UNREACHABLE


def _failure(reply: Reply, reason: str) -> str:
    """The reason for a refused call: rate limiting is told apart so the
    caller can say "try again in a moment", and a 403 on creating a user or a
    ticket so it can name the missing Management API permission."""
    if reply.status == 429:
        return REASON_RATE_LIMITED
    if reply.status == 403 and reason in (REASON_CREATE, REASON_TICKET):
        return REASON_FORBIDDEN
    return reason


def _access_token(cfg: MgmtConfig, post: Transport) -> tuple[str, str]:
    """(token, "") or ("", reason). Only the audience is requested."""
    reply, reason = _call(post, cfg.base_url + "/oauth/token", {
        "grant_type": "client_credentials",
        "client_id": cfg.client_id,
        "client_secret": cfg.client_secret,
        "audience": cfg.audience,
    }, {})
    if reply is None:
        return "", reason
    doc = _json_object(reply)
    token = doc.get("access_token") if doc else None
    if reply.status != 200:
        return "", _failure(reply, REASON_TOKEN)
    if not isinstance(token, str) or not token:
        return "", REASON_BAD_RESPONSE
    return token, ""


def _create_user(cfg: MgmtConfig, post: Transport, auth: Mapping[str, str],
                 email: str) -> tuple[str, str]:
    """(user_id, "") for a new user, ("", "exists") on a conflict, or
    ("", reason). The random password is never kept or returned. The payload
    carries exactly these fields and nothing else."""
    reply, reason = _call(post, cfg.base_url + "/api/v2/users", {
        "email": email,
        "email_verified": False,
        "connection": cfg.connection,
        "password": secrets.token_urlsafe(32),
        "verify_email": False,
    }, auth)
    if reply is None:
        return "", reason
    if reply.status == 409:
        return "", "exists"
    if reply.status != 201:
        return "", _failure(reply, REASON_CREATE)
    doc = _json_object(reply)
    user_id = doc.get("user_id") if doc else None
    if not isinstance(user_id, str) or not user_id:
        return "", REASON_BAD_RESPONSE
    return user_id, ""


def _host_port(domain: str) -> tuple[str, int | None]:
    parts = urllib.parse.urlsplit("//" + domain)
    return (parts.hostname or "").lower(), parts.port


def _ticket_url_ok(cfg: MgmtConfig, link: str, allow_insecure: bool) -> bool:
    """Whether `link` may be shown to the administrator: an https address
    (http only for the loopback test provider) on the Auth0 domain or its
    configured custom domain, with no credentials, whitespace or control
    characters. Anything else is never displayed."""
    if len(link) > TICKET_URL_MAX_LENGTH or any(
            ord(ch) <= 32 or ord(ch) == 127 or ch == "\\" for ch in link):
        return False
    try:
        parts = urllib.parse.urlsplit(link)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return False
    if parts.username or parts.password or not host:
        return False
    loopback_test = (parts.scheme == "http" and allow_insecure
                     and host in LOOPBACK_HOSTS)
    if parts.scheme != "https" and not loopback_test:
        return False
    for domain in (cfg.base_url.split("://", 1)[1], cfg.custom_domain):
        if not domain:
            continue
        want_host, want_port = _host_port(domain)
        default = 443 if parts.scheme == "https" else 80
        if host == want_host and (port or default) == (want_port or default):
            return True
    return False


def _ticket(cfg: MgmtConfig, post: Transport, auth: Mapping[str, str],
            who: Mapping[str, str], result_url: str | None, ttl_sec: int,
            allow_insecure: bool) -> Result:
    """`result_url` None leaves it out: Auth0 refuses it next to a
    `client_id`, which then sends the person to the application's login
    address instead."""
    document: dict[str, Any] = dict(who)
    document.update({"ttl_sec": ttl_sec, "mark_email_as_verified": True})
    if result_url is not None:
        document["result_url"] = result_url
    reply, reason = _call(
        post, cfg.base_url + "/api/v2/tickets/password-change", document, auth)
    if reply is None:
        return Result(False, reason)
    if reply.status != 201:
        return Result(False, _failure(reply, REASON_TICKET))
    doc = _json_object(reply)
    link = doc.get("ticket") if doc else None
    if not isinstance(link, str) or not link:
        return Result(False, REASON_BAD_RESPONSE)
    if not _ticket_url_ok(cfg, link, allow_insecure):
        return Result(False, REASON_BAD_TICKET_URL)
    return Result(True, link=link)


def _valid_email(email: str) -> bool:
    if not isinstance(email, str) or not 3 <= len(email) <= EMAIL_MAX_LENGTH:
        return False
    if any(ord(ch) < 33 or ord(ch) == 127 for ch in email):
        return False
    local, _, domain = email.partition("@")
    return bool(local) and "." in domain and "@" not in domain


def _valid_result_url(url: str, allow_insecure: bool) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
    except (ValueError, AttributeError):
        return False
    if parts.username or parts.password or not host:
        return False
    if parts.scheme == "https":
        return True
    return parts.scheme == "http" and allow_insecure and host in LOOPBACK_HOSTS


def create_invitation(environ: Mapping[str, str], email: str, result_url: str,
                      ttl_sec: int, post: Transport = requests_post_json) -> Result:
    """Create the Auth0 user for `email` (or reuse an existing one) and
    return a password-change ticket link in `Result.link`, valid for
    `ttl_sec` seconds (`FIRST_TICKET_TTL_SECONDS` or
    `RENEWED_TICKET_TTL_SECONDS`).

    The address is lowercased before any call. `result_url` is where the
    person lands after setting the password; the caller passes its own
    validated application URL. The link comes back only when it is an https
    address on the Auth0 domain. Never raises.
    """
    cfg = from_env(environ)
    if cfg is None:
        return Result(False, REASON_NOT_CONFIGURED)
    if not isinstance(email, str):
        return Result(False, REASON_BAD_EMAIL)
    email = email.strip().lower()
    allow_insecure = environ.get(ENV_ALLOW_INSECURE) == "1"
    if not _valid_email(email):
        return Result(False, REASON_BAD_EMAIL)
    if not _valid_result_url(result_url, allow_insecure):
        return Result(False, REASON_BAD_RESULT_URL)
    if not isinstance(ttl_sec, int) or isinstance(ttl_sec, bool) or ttl_sec <= 0:
        return Result(False, REASON_BAD_TTL)
    token, reason = _access_token(cfg, post)
    if not token:
        return Result(False, reason)
    auth = {"Authorization": "Bearer " + token}
    user_id, reason = _create_user(cfg, post, auth, email)
    if user_id:
        return _ticket(cfg, post, auth, {"user_id": user_id}, result_url,
                       ttl_sec, allow_insecure)
    if reason != "exists":
        return Result(False, reason)
    if not cfg.connection_id:
        return Result(False, REASON_EXISTS_NO_CONNECTION_ID)
    if not _CONNECTION_ID_RE.match(cfg.connection_id):
        return Result(False, REASON_BAD_CONNECTION_ID)
    return _ticket(cfg, post, auth,
                   {"email": email, "connection_id": cfg.connection_id},
                   result_url, ttl_sec, allow_insecure)


def _same_tenant(cfg: MgmtConfig, iss: str) -> bool:
    """Whether the stored issuer names the configured tenant (its Auth0
    domain or custom domain), so a deletion never reaches another tenant."""
    try:
        parts = urllib.parse.urlsplit(iss)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        return False
    if not host or parts.username or parts.password:
        return False
    for domain in (cfg.base_url.split("://", 1)[1], cfg.custom_domain):
        if domain and (host, port) == _host_port(domain):
            return True
    return False


def _valid_sub(sub: object) -> bool:
    return (isinstance(sub, str) and 0 < len(sub) <= SUB_MAX_LENGTH
            and all(32 < ord(ch) < 127 for ch in sub))


def password_ticket(environ: Mapping[str, str], iss: str | None, sub: str | None,
                    result_url: str, post: Transport = requests_post_json) -> Result:
    """A password-change ticket link for the Auth0 user behind a SkyPane
    account (`iss` / `sub`, its stored identity), valid
    `PASSWORD_TICKET_TTL_SECONDS`, in `Result.link`.

    The caller has just made the person sign in again (step-up), so the link
    goes straight to their browser. `result_url` is where Auth0 sends them
    after the change. Same tenant and subject checks as `delete_user`.
    Never raises; the subject never appears in a result.
    """
    cfg = from_env(environ)
    if cfg is None:
        return Result(False, REASON_NOT_CONFIGURED)
    if not isinstance(iss, str) or not _valid_sub(sub):
        return Result(False, REASON_BAD_IDENTITY)
    if not _same_tenant(cfg, iss):
        return Result(False, REASON_OTHER_TENANT)
    allow_insecure = environ.get(ENV_ALLOW_INSECURE) == "1"
    if not _valid_result_url(result_url, allow_insecure):
        return Result(False, REASON_BAD_RESULT_URL)
    token, reason = _access_token(cfg, post)
    if not token:
        return Result(False, reason)
    return _ticket(cfg, post, {"Authorization": "Bearer " + token}, {"user_id": str(sub)},
                   result_url, PASSWORD_TICKET_TTL_SECONDS, allow_insecure)


def first_password_ticket(environ: Mapping[str, str], email: str, client_id: str,
                          post: Transport = requests_post_json) -> Result:
    """A password-change ticket link, valid `PASSWORD_TICKET_TTL_SECONDS`,
    for the existing Auth0 user of `email` on the configured connection, in
    `Result.link`: how an invited person who has never signed in chooses a
    password from the getting-started pages.

    The ticket names the sign-in application `client_id` and no
    `result_url`: the New Universal Login ignores `result_url` and instead
    offers a "Back to" button to that application's login address, which
    the tenant points at the companion's `/welcome/signin`. Never creates a
    user. Never raises; the address never appears in a result.
    """
    cfg = from_env(environ)
    if cfg is None:
        return Result(False, REASON_NOT_CONFIGURED)
    if not isinstance(email, str) or not _valid_email(email.strip().lower()):
        return Result(False, REASON_BAD_EMAIL)
    if not isinstance(client_id, str) or not _CLIENT_ID_RE.match(client_id):
        return Result(False, REASON_BAD_CLIENT_ID)
    if not cfg.connection_id:
        return Result(False, REASON_EXISTS_NO_CONNECTION_ID)
    if not _CONNECTION_ID_RE.match(cfg.connection_id):
        return Result(False, REASON_BAD_CONNECTION_ID)
    token, reason = _access_token(cfg, post)
    if not token:
        return Result(False, reason)
    return _ticket(cfg, post, {"Authorization": "Bearer " + token},
                   {"email": email.strip().lower(), "connection_id": cfg.connection_id,
                    "client_id": client_id},
                   None, PASSWORD_TICKET_TTL_SECONDS,
                   environ.get(ENV_ALLOW_INSECURE) == "1")


def change_email(environ: Mapping[str, str], iss: str | None, sub: str | None,
                 new_email: str, post: Transport = requests_post_json,
                 patch: Transport = requests_patch_json) -> Result:
    """Change the address of the Auth0 user behind a SkyPane account and have
    Auth0 send a confirmation link to the new one (`PATCH /api/v2/users/<id>`
    with `verify_email`; scope `update:users`). The address becomes the
    sign-in at once. Same tenant and subject checks as `delete_user`; a 409
    (the address belongs to another Auth0 user) is `REASON_EXISTS`.
    Never raises; neither address nor the subject appears in a result.
    """
    cfg = from_env(environ)
    if cfg is None:
        return Result(False, REASON_NOT_CONFIGURED)
    if not isinstance(iss, str) or not _valid_sub(sub):
        return Result(False, REASON_BAD_IDENTITY)
    if not _same_tenant(cfg, iss):
        return Result(False, REASON_OTHER_TENANT)
    if not isinstance(new_email, str) or not _valid_email(new_email.strip().lower()):
        return Result(False, REASON_BAD_EMAIL)
    token, reason = _access_token(cfg, post)
    if not token:
        return Result(False, reason)
    document: dict[str, Any] = {
        "email": new_email.strip().lower(), "email_verified": False, "verify_email": True}
    if cfg.connection:
        document["connection"] = cfg.connection
    url = cfg.base_url + "/api/v2/users/" + urllib.parse.quote(str(sub), safe="")
    reply, reason = _call(patch, url, document, {"Authorization": "Bearer " + token})
    if reply is None:
        return Result(False, reason)
    if reply.status == 200:
        return Result(True)
    if reply.status == 409:
        return Result(False, REASON_EXISTS)
    if reply.status == 403:
        return Result(False, REASON_FORBIDDEN)
    return Result(False, _failure(reply, REASON_CHANGE_EMAIL))


def delete_user(environ: Mapping[str, str], iss: str | None, sub: str | None,
                post: Transport = requests_post_json,
                delete: Deleter = requests_delete) -> Result:
    """Delete the Auth0 user behind a SkyPane account's sign-in identity.

    `iss` and `sub` are the account's stored identity. A user Auth0 no
    longer knows counts as deleted. An account that never signed in (no
    identity) has nothing to delete at Auth0 and returns ok. An issuer that
    is not the configured tenant is refused. Never raises; the subject never
    appears in a result.
    """
    if not iss and not sub:
        return Result(True)
    cfg = from_env(environ)
    if cfg is None:
        return Result(False, REASON_NOT_CONFIGURED)
    if not isinstance(iss, str) or not _valid_sub(sub):
        return Result(False, REASON_BAD_IDENTITY)
    if not _same_tenant(cfg, iss):
        return Result(False, REASON_OTHER_TENANT)
    token, reason = _access_token(cfg, post)
    if not token:
        return Result(False, reason)
    url = cfg.base_url + "/api/v2/users/" + urllib.parse.quote(str(sub), safe="")
    try:
        reply = delete(url, {"Authorization": "Bearer " + token})
    except Exception:  # a broken transport must not escape to the caller
        return Result(False, REASON_UNREACHABLE)
    if reply.status in (204, 200, 404):
        return Result(True)
    if reply.status == 403:
        return Result(False, REASON_FORBIDDEN)
    return Result(False, _failure(reply, REASON_DELETE))


def _connection_users(cfg: MgmtConfig, reply: Reply) -> list[str] | None:
    """The ids of the users in a users-by-email answer whose identity is on
    the configured connection, or None for a malformed answer."""
    try:
        docs = json.loads(reply.body)
    except (ValueError, UnicodeError):
        return None
    if not isinstance(docs, list):
        return None
    found = []
    for doc in docs:
        if not isinstance(doc, dict):
            return None
        identities = doc.get("identities")
        user_id = doc.get("user_id")
        if not isinstance(identities, list) or not _valid_sub(user_id):
            return None
        if any(isinstance(i, dict) and i.get("connection") == cfg.connection
               for i in identities):
            found.append(str(user_id))
    return found


def _delete_ids(cfg: MgmtConfig, token: str, ids: list[str], delete: Deleter) -> Result:
    for user_id in ids:
        url = cfg.base_url + "/api/v2/users/" + urllib.parse.quote(user_id, safe="")
        try:
            reply = delete(url, {"Authorization": "Bearer " + token})
        except Exception:  # a broken transport must not escape to the caller
            return Result(False, REASON_UNREACHABLE)
        if reply.status == 403:
            return Result(False, REASON_FORBIDDEN)
        if reply.status not in (204, 200, 404):
            return Result(False, _failure(reply, REASON_DELETE))
    return Result(True)


def delete_invited_user(environ: Mapping[str, str], email: str,
                        post: Transport = requests_post_json,
                        get: Getter = requests_get,
                        delete: Deleter = requests_delete) -> Result:
    """Delete the Auth0 user that an invitation created for `email`, for an
    account deleted before it ever signed in (SkyPane learns the Auth0 id
    only at the first sign-in).

    Only users of the configured database connection are touched, so a
    social or other-connection user with the same address is left alone. No
    such user counts as deleted. Without a Management API configuration no
    invitation created one either, so there is nothing to do. Never raises;
    the address never appears in a result.
    """
    cfg = from_env(environ)
    if cfg is None:
        return Result(True)
    if not isinstance(email, str) or not _valid_email(email.strip().lower()):
        return Result(False, REASON_BAD_EMAIL)
    token, reason = _access_token(cfg, post)
    if not token:
        return Result(False, reason)
    query = urllib.parse.urlencode({"email": email.strip().lower()})
    try:
        reply = get(cfg.base_url + "/api/v2/users-by-email?" + query,
                    {"Authorization": "Bearer " + token})
    except Exception:  # a broken transport must not escape to the caller
        return Result(False, REASON_UNREACHABLE)
    if reply.status == 403:
        return Result(False, REASON_FORBIDDEN)
    if reply.status != 200:
        return Result(False, _failure(reply, REASON_LOOKUP))
    ids = _connection_users(cfg, reply)
    if ids is None:
        return Result(False, REASON_BAD_RESPONSE)
    return _delete_ids(cfg, token, ids, delete)


def names_document(first: str, last: str) -> dict[str, str]:
    """The Auth0 profile fields for a first and last name: `given_name`,
    `family_name` and the full `name`. Auth0 refuses an empty value, so an
    empty name is left out and both empty gives an empty document."""
    document = {}
    if first:
        document["given_name"] = first
    if last:
        document["family_name"] = last
    full = " ".join(part for part in (first, last) if part)
    if full:
        document["name"] = full
    return document


def set_names(environ: Mapping[str, str], iss: str | None, sub: str | None,
              first: str, last: str, post: Transport = requests_post_json,
              patch: Transport = requests_patch_json) -> Result:
    """Copy a SkyPane account's first and last name onto its Auth0 user
    (`PATCH /api/v2/users/<id>`; scope `update:users`). Nothing to do, and
    ok, without a Management configuration, for an account that never signed
    in or when both names are empty. Same tenant and subject checks as
    `delete_user`. Never raises; no name or subject appears in a result.
    """
    cfg = from_env(environ)
    document = names_document(first, last)
    if cfg is None or (not iss and not sub) or not document:
        return Result(True)
    if not isinstance(iss, str) or not _valid_sub(sub):
        return Result(False, REASON_BAD_IDENTITY)
    if not _same_tenant(cfg, iss):
        return Result(False, REASON_OTHER_TENANT)
    token, reason = _access_token(cfg, post)
    if not token:
        return Result(False, reason)
    url = cfg.base_url + "/api/v2/users/" + urllib.parse.quote(str(sub), safe="")
    reply, reason = _call(patch, url, document, {"Authorization": "Bearer " + token})
    if reply is None:
        return Result(False, reason)
    if reply.status == 200:
        return Result(True)
    if reply.status == 403:
        return Result(False, REASON_FORBIDDEN)
    return Result(False, _failure(reply, REASON_NAMES))


# The grant Auth0 accepts for a one-time code sent by its Passwordless
# e-mail connection; the code is checked against the address it was sent to.
PASSWORDLESS_OTP_GRANT = "http://auth0.com/oauth/grant-type/passwordless/otp"
PASSWORDLESS_CONNECTION = "email"
# A passwordless e-mail identity's subject: "email|" then Auth0's id.
PASSWORDLESS_SUB_PREFIX = "email|"
CODE_MAX_LENGTH = 12


@dataclasses.dataclass(frozen=True)
class AppClient:
    """The sign-in application's own credentials (not the Management
    client's): where Auth0 is and who is asking."""
    base_url: str
    client_id: str
    client_secret: str = dataclasses.field(repr=False)


@dataclasses.dataclass(frozen=True)
class CodeCheck:
    """The outcome of a code check: `sub` is the passwordless identity
    Auth0 signed in when the code matched, kept out of the repr."""
    ok: bool
    reason: str = ""
    sub: str = dataclasses.field(default="", repr=False)


def send_email_code(client: AppClient, email: str,
                    post: Transport = requests_post_json) -> Result:
    """Have Auth0 mail a one-time sign-in code to `email`
    (`POST /passwordless/start`, the "email" connection in code mode).
    Never raises; the address never appears in a result."""
    if not isinstance(email, str) or not _valid_email(email.strip().lower()):
        return Result(False, REASON_BAD_EMAIL)
    reply, reason = _call(post, client.base_url + "/passwordless/start", {
        "client_id": client.client_id,
        "client_secret": client.client_secret,
        "connection": PASSWORDLESS_CONNECTION,
        "email": email.strip().lower(),
        "send": "code",
    }, {})
    if reply is None:
        return Result(False, reason)
    if reply.status != 200:
        return Result(False, _failure(reply, REASON_SEND_CODE))
    return Result(True)


def _token_sub(id_token: object) -> str:
    """The `sub` of an ID token's payload, or "" when it has none. The
    signature is not checked: the token comes straight from Auth0 over the
    TLS connection this module opened, never from a browser."""
    if not isinstance(id_token, str) or id_token.count(".") != 2:
        return ""
    segment = id_token.split(".")[1]
    try:
        payload = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
    except (ValueError, UnicodeError, binascii.Error):
        return ""
    sub = payload.get("sub") if isinstance(payload, dict) else None
    return str(sub) if _valid_sub(sub) else ""


def verify_email_code(client: AppClient, email: str, code: str,
                      post: Transport = requests_post_json) -> CodeCheck:
    """Check a one-time code that Auth0 mailed to `email`, with the
    passwordless OTP grant on `POST /oauth/token`. A refused code (400 or
    403) is `REASON_WRONG_CODE`. Never raises; neither the address nor the
    code appears in a result."""
    if not isinstance(email, str) or not _valid_email(email.strip().lower()):
        return CodeCheck(False, REASON_BAD_EMAIL)
    if not isinstance(code, str) or not code or len(code) > CODE_MAX_LENGTH:
        return CodeCheck(False, REASON_WRONG_CODE)
    reply, reason = _call(post, client.base_url + "/oauth/token", {
        "grant_type": PASSWORDLESS_OTP_GRANT,
        "client_id": client.client_id,
        "client_secret": client.client_secret,
        "username": email.strip().lower(),
        "otp": code,
        "realm": PASSWORDLESS_CONNECTION,
        "scope": "openid",
    }, {})
    if reply is None:
        return CodeCheck(False, reason)
    if reply.status in (400, 401, 403):
        return CodeCheck(False, REASON_WRONG_CODE)
    if reply.status != 200:
        return CodeCheck(False, _failure(reply, REASON_TOKEN))
    doc = _json_object(reply)
    sub = _token_sub(doc.get("id_token") if doc else None)
    if not sub:
        return CodeCheck(False, REASON_BAD_RESPONSE)
    return CodeCheck(True, sub=sub)


def delete_code_identity(environ: Mapping[str, str], sub: str,
                         post: Transport = requests_post_json,
                         delete: Deleter = requests_delete) -> Result:
    """Delete the passwordless "email|..." Auth0 user that a code check
    signed in, so checking a code leaves no second identity behind. Any
    other subject is refused untouched. Never raises; the subject never
    appears in a result."""
    if not _valid_sub(sub) or not sub.startswith(PASSWORDLESS_SUB_PREFIX):
        return Result(False, REASON_BAD_IDENTITY)
    cfg = from_env(environ)
    if cfg is None:
        return Result(False, REASON_NOT_CONFIGURED)
    token, reason = _access_token(cfg, post)
    if not token:
        return Result(False, reason)
    return _delete_ids(cfg, token, [sub], delete)
