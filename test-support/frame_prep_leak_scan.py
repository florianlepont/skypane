# SPDX-License-Identifier: AGPL-3.0-only
"""A canary scanner: where, among everything a run of the Prepare a frame
page touches, does a value that must stay secret occur?

API (other tests rely on it; keep it stable)
--------------------------------------------
    scanner = LeakScanner()                  # LeakScanner(min_chars=16) for a short value
    scanner.watch(page)                      # before the first request
    ... drive the page ...
    scanner.add_canary("secret-1", value)    # a long value; any time before scanning
    scanner.add_canary("hash-1", sha256_hex, allow=ALLOW_HASH)
    scanner.scan_page(page)                  # the in-page channels, now
    scanner.scan_page(page, root=selector)   # the same, the page's text, attributes and
                                             # field values taken from that element only
    scanner.scan_state(server)               # server output, audit, meta, database
    scanner.fork()                           # same recording, no canaries yet
    scanner.assert_clean()                   # fails naming channels and canaries

`scan_page`, `scan_server_output`, `scan_tables`, `scan_database` and
`scan_state` each return the findings they made and add them to
`scanner.findings`. A `Finding` is `(channel, canary, where)`: the channel
name from `CHANNELS`, the canary's name as given to `add_canary`, and where in
that channel (the request's method and path, with any canary blanked out) or
an empty string. A finding never contains a canary value, so a failing
report can be printed and uploaded.

`watch(page, only=predicate)` records only the requests (and their responses) whose address
satisfies `predicate`, for asking whether one group of routes carries a value that other
routes legitimately carry.

Canaries are named; a canary is searched for in its plain form and in its
percent-encoded, base64 (standard and URL-safe, at all three alignments inside
a longer string), and hex forms, and in the percent-decoded form of every
haystack. A canary must be at least `min_chars` long (`MIN_CANARY_CHARS` unless the
scanner was made with a smaller floor, for a value such as a hardware address that is
shorter than a secret), so no encoded fragment of it can occur by chance in random data.

`allow` on `add_canary` lists where a canary may legitimately occur: a channel
name (anywhere in that channel) or a `(channel, where)` pair. Anything else is
a finding. `ALLOW_HASH` is the rule for the SHA-256 of an enrolment secret:
the body of the commit request and the database files, nowhere else;
`ALLOW_HASH_RESET` is the same rule for the commit request of the Reset a
frame page.

Channels (`CHANNELS`): request url, request header, request body, response
header, response body, console message, page error, dom text, dom attribute,
input value, local storage, session storage, cookie, history state, window
name, server output, audit row, meta table, database file, database wal.
The browser channels are recorded from `watch` and `scan_page`; the server
channels are read by `scan_server_output`, `scan_tables` and `scan_database`.
The database files are read as they are, the main file and the write-ahead log
separately and without a checkpoint: a checkpoint moves a value from the log
into the main file, which would blur which of the two held it.
"""
import base64
import collections
import os
import urllib.parse

from playwright import sync_api

REQUEST_URL = "request url"
REQUEST_HEADER = "request header"
REQUEST_BODY = "request body"
RESPONSE_HEADER = "response header"
RESPONSE_BODY = "response body"
CONSOLE = "console message"
PAGE_ERROR = "page error"
DOM_TEXT = "dom text"
DOM_ATTRIBUTE = "dom attribute"
INPUT_VALUE = "input value"
LOCAL_STORAGE = "local storage"
SESSION_STORAGE = "session storage"
COOKIE = "cookie"
HISTORY_STATE = "history state"
WINDOW_NAME = "window name"
SERVER_OUTPUT = "server output"
AUDIT_ROW = "audit row"
META_TABLE = "meta table"
DATABASE_FILE = "database file"
DATABASE_WAL = "database wal"

CHANNELS = (
    REQUEST_URL, REQUEST_HEADER, REQUEST_BODY, RESPONSE_HEADER, RESPONSE_BODY,
    CONSOLE, PAGE_ERROR, DOM_TEXT, DOM_ATTRIBUTE, INPUT_VALUE, LOCAL_STORAGE,
    SESSION_STORAGE, COOKIE, HISTORY_STATE, WINDOW_NAME, SERVER_OUTPUT,
    AUDIT_ROW, META_TABLE, DATABASE_FILE, DATABASE_WAL)

BROWSER_CHANNELS = CHANNELS[:15]
SERVER_CHANNELS = CHANNELS[15:]
COMMIT_PATH = "/fleet/prepare/commit"
RESET_COMMIT_PATH = "/fleet/reset/commit"
ALLOW_HASH = (
    (REQUEST_BODY, "POST " + COMMIT_PATH), DATABASE_FILE, DATABASE_WAL)
ALLOW_HASH_RESET = (
    (REQUEST_BODY, "POST " + RESET_COMMIT_PATH), DATABASE_FILE, DATABASE_WAL)
MIN_CANARY_CHARS = 24

Finding = collections.namedtuple("Finding", "channel canary where")

# Everything inside the page a script can read, in one call. Text nodes, all
# attribute values, form control values, both storages, the history entry and
# the window name; nothing is rendered or filtered.
_PAGE_STATE_JS = """(selector) => {
  const root = selector ? document.querySelector(selector) : document.documentElement;
  if (!root) throw new Error("no element matches " + selector);
  const attributes = [];
  for (const element of [root, ...root.querySelectorAll("*")]) {
    for (const attribute of element.attributes) {
      attributes.push(attribute.name + "=" + attribute.value);
    }
  }
  const values = [];
  for (const control of root.querySelectorAll("input, textarea, select")) {
    values.push(String(control.value));
    for (const option of control.options || []) values.push(String(option.value));
  }
  const dump = (storage) => {
    const out = [];
    for (let i = 0; i < storage.length; i += 1) {
      const key = storage.key(i);
      out.push(key + "=" + storage.getItem(key));
    }
    return out;
  };
  let history_state = "";
  try { history_state = JSON.stringify(history.state); } catch (error) { history_state = ""; }
  return {
    text: root.textContent,
    attributes,
    values,
    local: dump(localStorage),
    session: dump(sessionStorage),
    cookie: document.cookie,
    history: history_state + " " + location.href,
    name: window.name,
  };
}"""


def _b64_variants(raw):
    """The base64 text of `raw` as it appears inside a longer base64 string,
    at each of the three alignments, with the characters that depend on the
    neighbouring bytes cut off; standard and URL-safe alphabets."""
    out = set()
    for pad in range(3):
        encoded = base64.b64encode(b"\x00" * pad + raw).decode("ascii").rstrip("=")
        start = (0, 2, 3)[pad]
        stop = 0 if (pad + len(raw)) % 3 == 0 else 1
        stable = encoded[start:len(encoded) - stop]
        out.add(stable)
        out.add(stable.replace("+", "-").replace("/", "_"))
    return out


def _forms(value):
    """Every byte string that stands for `value`: plain, percent-encoded,
    base64 and hex."""
    raw = value.encode("utf-8")
    texts = {
        value, urllib.parse.quote(value, safe=""), urllib.parse.quote_plus(value),
        urllib.parse.quote(value), raw.hex(), raw.hex().upper()}
    texts |= _b64_variants(raw)
    return {text.encode("ascii") for text in texts if text}


def _as_bytes(data):
    return data if isinstance(data, bytes) else str(data).encode("utf-8", "replace")


class LeakScanner:
    """See the module docstring. One scanner per run."""

    def __init__(self, min_chars=MIN_CANARY_CHARS):
        self.min_chars = min_chars
        self.findings = []
        self._canaries = {}
        self._needles = {}
        self._allow = {}
        self._requests = []
        self._responses = []
        self._console = []
        self._errors = []

    def fork(self):
        """A scanner with no canaries that shares everything this one has
        recorded from the browser, for asking the same run a different
        question (for instance, with no allowed places)."""
        other = LeakScanner(self.min_chars)
        other._requests = self._requests
        other._responses = self._responses
        other._console = self._console
        other._errors = self._errors
        return other

    # ---- canaries ----------------------------------------------------------

    def add_canary(self, name, value, allow=()):
        """Register the canary `name`. `allow` is where it may occur."""
        if len(value) < self.min_chars:
            raise ValueError("a canary must be at least %d characters" % self.min_chars)
        self._canaries[name] = value
        self._needles[name] = _forms(value)
        self._allow[name] = tuple(allow)

    def _redact(self, text):
        """`text` with every canary form replaced by its name, so it can be shown."""
        out = text
        for name, needles in self._needles.items():
            for needle in sorted(needles, key=len, reverse=True):
                out = out.replace(needle.decode("ascii"), "<%s>" % name)
        return out

    def _allowed(self, name, channel, where):
        return any(rule == channel or rule == (channel, where) for rule in self._allow[name])

    def _search(self, channel, data, where="", decode=True):
        """Record a finding for each canary in `data` (bytes or text) that is
        not allowed in this place. Returns the new findings."""
        haystack = _as_bytes(data)
        views = [haystack]
        if decode and (b"%" in haystack or b"+" in haystack):
            views.append(urllib.parse.unquote_to_bytes(haystack))
            views.append(urllib.parse.unquote_to_bytes(haystack.replace(b"+", b" ")))
        found = []
        for name, needles in self._needles.items():
            if any(needle in view for view in views for needle in needles):
                if not self._allowed(name, channel, where):
                    found.append(Finding(channel, name, self._redact(where)))
        for finding in found:
            if finding not in self.findings:
                self.findings.append(finding)
        return found

    # ---- the browser -------------------------------------------------------

    def watch(self, page, only=None):
        """Record every request, response, console message and page error of
        `page` from now on; with `only`, a request and its response are
        recorded when `only(address)` is true for the request's address."""
        def wanted(address):
            return only is None or only(address)

        page.on("request", lambda request: wanted(request.url) and self._requests.append(request))
        page.on("response", lambda response: wanted(response.url) and self._keep_response(response))
        page.on("console", lambda message: self._console.append(message.text))
        page.on("pageerror", lambda error: self._errors.append(
            "%s %s" % (error, getattr(error, "stack", "") or "")))

    def _keep_response(self, response):
        try:
            body = response.body()
        except sync_api.Error:
            body = b""
        self._responses.append((response, body))

    def _scan_requests(self):
        found = []
        for request in self._requests:
            where = "%s %s" % (request.method, urllib.parse.urlsplit(request.url).path)
            found += self._search(REQUEST_URL, request.url, where)
            try:
                headers = request.all_headers()
            except sync_api.Error:
                headers = request.headers
            found += self._search(
                REQUEST_HEADER, "\n".join("%s: %s" % item for item in headers.items()), where)
            found += self._search(REQUEST_BODY, request.post_data_buffer or b"", where)
        return found

    def _scan_responses(self):
        found = []
        for response, body in self._responses:
            where = "%s %s" % (
                response.request.method, urllib.parse.urlsplit(response.url).path)
            try:
                headers = response.all_headers()
            except sync_api.Error:
                headers = response.headers
            found += self._search(
                RESPONSE_HEADER, "\n".join("%s: %s" % item for item in headers.items()), where)
            found += self._search(RESPONSE_BODY, body, where)
        return found

    def scan_page(self, page, root=None):
        """Search everything recorded so far and the page's present state;
        with `root`, a selector, the page's text, attributes and field values
        are those of that element only (storage, cookies, history and window
        name are the whole page's)."""
        found = self._scan_requests() + self._scan_responses()
        found += self._search(CONSOLE, "\n".join(self._console))
        found += self._search(PAGE_ERROR, "\n".join(self._errors))
        state = page.evaluate(_PAGE_STATE_JS, root)
        found += self._search(DOM_TEXT, state["text"])
        found += self._search(DOM_ATTRIBUTE, "\n".join(state["attributes"]))
        found += self._search(INPUT_VALUE, "\n".join(state["values"]))
        found += self._search(LOCAL_STORAGE, "\n".join(state["local"]))
        found += self._search(SESSION_STORAGE, "\n".join(state["session"]))
        cookies = "\n".join(
            "%s=%s" % (cookie["name"], cookie["value"]) for cookie in page.context.cookies())
        found += self._search(COOKIE, state["cookie"] + "\n" + cookies)
        found += self._search(HISTORY_STATE, state["history"])
        found += self._search(WINDOW_NAME, state["name"])
        return found

    # ---- the server --------------------------------------------------------

    def scan_server_output(self, text):
        """The server's captured standard output and standard error."""
        return self._search(SERVER_OUTPUT, text)

    def scan_tables(self, conn):
        """The audit rows and the meta table of an open database."""
        found = []
        for row in conn.execute("SELECT * FROM audit_log"):
            found += self._search(AUDIT_ROW, "\n".join(str(cell) for cell in row))
        for row in conn.execute("SELECT key, value FROM meta"):
            found += self._search(META_TABLE, "\n".join(str(cell) for cell in row))
        return found

    def scan_database(self, state_dir):
        """The raw bytes of fleet.db and of its write-ahead log."""
        path = os.path.join(state_dir, "fleet.db")
        found = []
        for channel, name in ((DATABASE_FILE, path), (DATABASE_WAL, path + "-wal")):
            try:
                with open(name, "rb") as handle:
                    data = handle.read()
            except FileNotFoundError:
                continue
            found += self._search(channel, data, decode=False)
        return found

    def scan_state(self, server):
        """Server output, audit rows, meta table and database bytes of a
        running (or stopped) companion server started on `server.state_dir`."""
        from server import fleet_db

        found = self.scan_server_output(server.read_stdout())
        conn = fleet_db.connect_readonly(server.state_dir)
        try:
            found += self.scan_tables(conn)
        finally:
            conn.close()
        return found + self.scan_database(server.state_dir)

    # ---- the verdict -------------------------------------------------------

    def report(self):
        """The findings as text: channel, canary name and place, never a value."""
        return "\n".join(
            "%s: %s%s" % (f.channel, f.canary, " (%s)" % f.where if f.where else "")
            for f in self.findings) or "no leak found"

    def assert_clean(self):
        assert not self.findings, "canary found where it must not be:\n" + self.report()
