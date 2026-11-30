# SPDX-License-Identifier: AGPL-3.0-only
"""The companion's response mechanics (the hardening headers and the HTML,
bytes, not-modified, no-content and redirect responses), packaged as a
`ResponseMixin` that `Handler` inherits, like `SignInMixin`.

Never imports `companion.app`. The handler provides `send_response()`,
`send_header()`, `end_headers()`, `headers`, `wfile` and `referrer_policy`.
"""


class ResponseMixin:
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
