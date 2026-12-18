# SPDX-License-Identifier: AGPL-3.0-only
"""Content-Security-Policy and Permissions-Policy pairs for HTML responses.

Every response carries DEFAULT_PAGE_POLICY unless the handler that renders it
passes another pair explicitly. Two pages have their own pair. The location
page adds the map tile host (images) and the place-search host (connections)
and lets that page ask the browser for its position. The Prepare a frame page
keeps the default Content-Security-Policy and names the serial permission, so
it may ask for a USB port. The Account page adds the identity provider to
form-action when its forms start a fresh sign-in there. No policy is ever
derived from request text.
"""
import collections

PagePolicy = collections.namedtuple("PagePolicy", "content_security_policy permissions_policy")

# No 'unsafe-inline' on script-src (no inline <script> anywhere); style-src
# allows 'unsafe-inline' solely for server-built `style="..."` attributes
# (gauge widths, bar segments, preview ratios) whose values are numbers the
# server computes, never user input.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; script-src 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)
PERMISSIONS_POLICY = "geolocation=()"

MAP_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
    "connect-src 'self' https://nominatim.openstreetmap.org; "
    "style-src 'self' 'unsafe-inline'; script-src 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)
MAP_PERMISSIONS_POLICY = "geolocation=(self)"

PREPARE_PERMISSIONS_POLICY = "geolocation=(), serial=(self)"

DEFAULT_PAGE_POLICY = PagePolicy(CONTENT_SECURITY_POLICY, PERMISSIONS_POLICY)
MAP_PAGE_POLICY = PagePolicy(MAP_CONTENT_SECURITY_POLICY, MAP_PERMISSIONS_POLICY)
PREPARE_PAGE_POLICY = PagePolicy(CONTENT_SECURITY_POLICY, PREPARE_PERMISSIONS_POLICY)

_FORM_ACTION_SELF = "form-action 'self'"


def with_form_target(policy, origin):
    """`policy` whose form-action also allows `origin` (scheme://host[:port]).

    Browsers check form-action against every redirect a form submission
    follows, so a form whose POST answers with a redirect to the identity
    provider needs that provider's origin here. `origin` comes from the
    server's configuration, never from the request; anything that is not a
    bare http(s) origin leaves the policy unchanged.
    """
    if not _is_origin(origin):
        return policy
    csp = policy.content_security_policy.replace(
        _FORM_ACTION_SELF, "%s %s" % (_FORM_ACTION_SELF, origin))
    return PagePolicy(csp, policy.permissions_policy)


def _is_origin(origin):
    scheme, sep, host = (origin or "").partition("://")
    if not sep or scheme not in ("https", "http") or not host:
        return False
    return all(ch.isalnum() or ch in ".-:[]" for ch in host)
