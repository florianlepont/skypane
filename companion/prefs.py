# SPDX-License-Identifier: AGPL-3.0-only
"""The one per-request browser preference this package resolves:
language. Page-independent, stdlib-only (contextvars).

One set path (companion/app.py's page_context(), called once per
request), two read paths (page modules via ctx, layout.py via this
module directly), no other mutation path — same discipline auth.py's
own module-level mutable state is guarded by.
"""
import contextvars

LANG_CHOICES = ("fr", "en")
DEFAULT_LANG = "en"

_LANG_CTX = contextvars.ContextVar("skypane_lang", default=DEFAULT_LANG)


# The time zone this request renders in: the frame's own zone once a page
# context is made for it, None (the companion's default zone) otherwise.
_ZONE_CTX = contextvars.ContextVar("skypane_zone", default=None)


def set_request_prefs(lang=None):
    """Resolve and store this request's language preference, and reset the
    request's time zone to the default.
    Membership-tested against LANG_CHOICES: anything unrecognised
    (including None, the "no preference known yet" case) degrades to
    the default rather than raising. This is the sole mutation path for the
    language — call it exactly once per request, before `set_request_zone`.
    It also clears the unread feedback count.
    """
    _LANG_CTX.set(lang if lang in LANG_CHOICES else DEFAULT_LANG)
    _ZONE_CTX.set(None)
    _UNREAD_FEEDBACK_CTX.set(0)


# How many tester messages are unread, for the Console navigation's count. Set by a
# Console page only (a personal page never reads the store for it); 0 otherwise.
_UNREAD_FEEDBACK_CTX = contextvars.ContextVar("skypane_unread_feedback", default=0)


def set_request_unread_feedback(count=0):
    """Store this request's unread feedback count; anything but a positive
    int reads as 0."""
    valid = isinstance(count, int) and not isinstance(count, bool) and count > 0
    _UNREAD_FEEDBACK_CTX.set(count if valid else 0)


def current_unread_feedback():
    """The request's unread feedback count, 0 when unset."""
    return _UNREAD_FEEDBACK_CTX.get()


def set_request_zone(zone):
    """Store the time zone this request renders its clocks and days in: a
    `tzinfo`, or `None` for the companion's default zone."""
    _ZONE_CTX.set(zone)


def current_zone():
    """The request's time zone, or `None` while none has been set."""
    return _ZONE_CTX.get()


def current_lang():
    """The resolved language for the current request context — always
    a member of LANG_CHOICES ("fr" or "en"), never raises."""
    return _LANG_CTX.get()


# The signed-in principal's (kind, role) for this request, or None when no
# principal has been established (every pre-sign-in page, and any caller
# that never sets one). Shell rendering reads it to pick the user-role
# navigation.
_PRINCIPAL_CTX = contextvars.ContextVar("skypane_principal", default=None)

PRINCIPAL_KINDS = ("user", "admin")
# The signed-in principal's e-mail for this request ("" when unknown). Read by
# the account row and to scope per-person browser state.
_EMAIL_CTX = contextvars.ContextVar("skypane_principal_email", default="")
_PATH_CTX = contextvars.ContextVar("skypane_request_path", default="")
_QUERY_CTX = contextvars.ContextVar("skypane_request_query", default="")


def set_request_path(path, query=""):
    """Store the path and the raw query string of this request (page_styles
    picks the page's stylesheets from the path; the navigation marks the Fleet
    page's System view from the query)."""
    _PATH_CTX.set(path or "")
    _QUERY_CTX.set(query or "")


def current_request_path():
    return _PATH_CTX.get()


def current_request_query():
    return _QUERY_CTX.get()


def set_request_principal(kind=None, role=None, email=""):
    """Store this request's principal. Anything unrecognised (including
    None) clears it, so the shell falls back to the unchanged default
    rendering. Call it once per request, before any page is rendered.
    """
    if kind in PRINCIPAL_KINDS:
        _PRINCIPAL_CTX.set((kind, role))
        _EMAIL_CTX.set(email or "")
    else:
        _PRINCIPAL_CTX.set(None)
        _EMAIL_CTX.set("")


def current_principal_email():
    """The request principal's e-mail, or "" when unset."""
    return _EMAIL_CTX.get()


def current_principal():
    """The request's (kind, role) pair, or None when unset."""
    return _PRINCIPAL_CTX.get()


# The anti-forgery token derived from this request's session, or "" when no
# session is in scope. Only forms read it (ui_components.csrf_field()).
_CSRF_CTX = contextvars.ContextVar("skypane_csrf", default="")


def set_request_csrf(token=""):
    """Store this request's anti-forgery token; anything but a non-empty
    string clears it. Call it once per request, after the principal.
    """
    _CSRF_CTX.set(token if isinstance(token, str) else "")


def current_csrf():
    """The request's anti-forgery token, or "" when none is in scope."""
    return _CSRF_CTX.get()
