# SPDX-License-Identifier: AGPL-3.0-only
"""The companion's response mechanics (the hardening headers and the HTML,
bytes, not-modified, no-content and redirect responses), packaged as a
`ResponseMixin` that `Handler` inherits, like `SignInMixin`.

Never imports `companion.app`. The handler provides `send_response()`,
`send_header()`, `end_headers()`, `headers`, `wfile` and `referrer_policy`.
"""
import hashlib
from typing import Any

from companion import page_cache, static_files
from companion.page_policy import DEFAULT_PAGE_POLICY

# Content negotiation, not a second route shape: a form post gets a 303
# with a flash, a fetch (identified by this header) gets a 204. Only
# the value is a constant; the header name has no module-level constant.
QUICK_FETCH_HEADER_VALUE = "quick-switch"


class ResponseMixin:
    # Supplied by the request handler this mixin is combined with.
    headers: Any
    wfile: Any
    referrer_policy: str
    send_response: Any
    send_header: Any
    end_headers: Any

    def _send_hardening_headers(self, policy=DEFAULT_PAGE_POLICY):
        """Baseline hardening headers for every response: this is an
        authenticated admin panel on the public internet, so a missing
        X-Frame-Options/CSP enables clickjacking and a missing
        X-Content-Type-Options enables MIME-sniffing XSS.
        """
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", self.referrer_policy)
        self.send_header("Content-Security-Policy", policy.content_security_policy)
        self.send_header("Permissions-Policy", policy.permissions_policy)

    def send_html(self, code, html_str, etag=None, set_cookies=(),
                  policy=DEFAULT_PAGE_POLICY):
        """`etag` (default `None`) is a change TOKEN, never a cache
        freshness signal - it rides alongside `Cache-Control: no-store`
        below, always, so it can only ever be used for the freshness
        tick's own conditional GET (`_render_tab()`), never to let a
        shared cache or the back button replay a stale page. Each entry
        of `set_cookies` becomes its own Set-Cookie header. `policy` is chosen
        by the calling page handler, never derived from the request.
        """
        body = static_files.version_static_urls(html_str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        # Every HTML page is either session-gated or a login form — never
        # something a shared cache or the back button should replay
        # after sign-out.
        for name, value in page_cache.html_cache_headers(self.headers, code, set_cookies, html_str):
            self.send_header(name, value)
        if etag is not None:
            self.send_header("ETag", etag)
        for cookie in set_cookies:
            self.send_header("Set-Cookie", cookie)
        self._send_hardening_headers(policy)
        self.end_headers()
        self.wfile.write(body)

    def send_not_modified(self, etag):
        """304 for a freshness tick whose token still matches
        `_render_tab()`'s freshly-computed one: no body, the same quoted
        ETag the client's own If-None-Match already named, and
        `Cache-Control: no-store` still - the ETag here is only ever a
        change token, never a signal that a shared cache or the back
        button may replay this page.
        """
        self.send_response(304)
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "no-store")
        self._send_hardening_headers()
        self.end_headers()

    def send_bytes(self, code, content_type, payload, cache_seconds=0, public=False, immutable=False):
        """`public` (default False, fail-closed): a shared cache has no
        knowledge of the session cookie, so `public=True` must be an
        explicit opt-in, never the default, or a shared cache could
        replay a session-gated response to a different client.
        """
        # A cacheable image carries a strong validator, so an expired copy
        # the client still holds is answered with a bodiless 304.
        etag = '"%s"' % hashlib.sha256(payload).hexdigest()[:32] if cache_seconds > 0 else None
        unchanged = etag is not None and static_files.if_none_match_matches(self.headers, etag)
        self.send_response(304 if unchanged else code)
        if not unchanged:
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
        if etag is not None:
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "%s, max-age=%d%s" % (
                "public" if public else "private", cache_seconds, ", immutable" if immutable else ""))
        else:
            self.send_header("Cache-Control", "no-store")
        self._send_hardening_headers()
        self.end_headers()
        if not unchanged:
            self.wfile.write(payload)

    def send_no_content(self):
        """204 with no body and no Location — the fetch half of a
        /quick/* route's content negotiation. No Location, deliberately:
        `fetch()` follows a same-origin redirect silently by default, so
        a 303 would read as success to a client whose session just
        expired. companion/static/freshness.js sets `redirect: "manual"`
        to match.
        """
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self._send_hardening_headers()
        self.end_headers()

    def _wants_no_content(self):
        """Whether this request identified itself as a fetch rather than
        a browser form submission. An exact value test: a browser form
        post sends no `X-Requested-With` at all.
        """
        return self.headers.get("X-Requested-With") == QUICK_FETCH_HEADER_VALUE

    def redirect(self, location, set_cookie=None):
        # Cache-Control: no-store matters here because a 303 can carry a
        # Set-Cookie.
        self.send_response(303)
        self.send_header("Location", location)
        cookies = set_cookie if isinstance(set_cookie, (list, tuple)) else [set_cookie]
        for cookie in cookies:
            if cookie:
                self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self._send_hardening_headers()
        self.end_headers()
