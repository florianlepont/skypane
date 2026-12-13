# SPDX-License-Identifier: AGPL-3.0-only
"""Negative controls for the canary scanner: a scan that cannot fail proves
nothing, so each channel gets a deliberate leak and the scanner must report
that channel, that canary and nothing else; a run with no leak reports nothing.

The browser channels are driven in a real Chromium against a tiny stand-in
server on the loopback interface; the server channels are fed through real
files, a real database and a real child process. Every canary is generated
here, per run."""
import base64
import http.server
import json
import os
import secrets
import subprocess
import sys
import threading
import urllib.parse

import pytest

import frame_prep_leak_scan as scan
from server import fleet_db

pytestmark = pytest.mark.browser

PAGE = (
    b"<!doctype html><title>control</title><p id=t>nothing</p>"
    b"<input id=i value=start><textarea id=a></textarea>")


class StandIn(http.server.ThreadingHTTPServer):
    """Serves a page, plain answers, and a header and a body it was told to."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.header_value = "nothing"
        self.body_value = "ok"
        self.thread = threading.Thread(
            target=self.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()

    def url(self, path):
        return "http://127.0.0.1:%d%s" % (self.server_address[1], path)

    def stop(self):
        self.shutdown()
        self.server_close()


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_args):
        return

    def _send(self, body, headers=()):
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", "text/html" if body == PAGE else "text/plain")
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/":
            self._send(PAGE)
        elif path == "/with-header":
            self._send(b"ok", [("X-Leak", self.server.header_value)])
        elif path == "/with-body":
            self._send(self.server.body_value.encode("utf-8"))
        else:
            self._send(b"ok")

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._send(b"ok")


@pytest.fixture
def stand_in():
    server = StandIn()
    yield server
    server.stop()


class Control:
    """A scanner and the page it watches; everything else is the scanner's."""

    def __init__(self, scanner, page):
        self.scanner = scanner
        self.page = page

    def __getattr__(self, name):
        return getattr(self.scanner, name)


@pytest.fixture
def control(page, stand_in):
    """A scanner watching a page that is open on the stand-in server."""
    scanner = scan.LeakScanner()
    scanner.watch(page)
    page.goto(stand_in.url("/"))
    return Control(scanner, page)


def _value():
    """A canary with characters that change under encoding."""
    return "a b/c+d=" + secrets.token_hex(24)


def _hits(scanner):
    return {(finding.channel, finding.canary) for finding in scanner.findings}


# ---- the browser channels, one deliberate leak each ----------------------------


def _fetch(page, path, **options):
    """Fetch `path` and return only once the response has been delivered to
    the page's listeners, so the scanner has recorded it."""
    route = urllib.parse.urlsplit(path).path
    with page.expect_response(lambda response: urllib.parse.urlsplit(response.url).path == route):
        page.evaluate(
            "([path, options]) => fetch(path, options).then(r => r.text())", [path, options])


def _leak_console(page, _stand_in, value):
    with page.expect_console_message():
        page.evaluate("v => console.log(v)", value)


def _leak_page_error(page, _stand_in, value):
    with page.expect_event("pageerror"):
        page.evaluate("v => setTimeout(() => { throw new Error(v); })", value)


def _leak_response_header(page, stand_in, value):
    stand_in.header_value = value
    _fetch(page, "/with-header")


def _leak_response_body(page, stand_in, value):
    stand_in.body_value = value
    _fetch(page, "/with-body")


def _in_page(script):
    return lambda page, _stand_in, value: page.evaluate(script, value)


BROWSER_LEAKS = {
    scan.REQUEST_URL: lambda page, _s, v: _fetch(page, "/ok?q=" + v),
    scan.REQUEST_HEADER: lambda page, _s, v: _fetch(page, "/ok", headers={"X-Leak": v}),
    scan.REQUEST_BODY: lambda page, _s, v: _fetch(page, "/ok", method="POST", body=v),
    scan.RESPONSE_HEADER: _leak_response_header,
    scan.RESPONSE_BODY: _leak_response_body,
    scan.CONSOLE: _leak_console,
    scan.PAGE_ERROR: _leak_page_error,
    scan.DOM_TEXT: _in_page("v => { document.getElementById('t').textContent = v; }"),
    scan.DOM_ATTRIBUTE: _in_page("v => document.getElementById('t').setAttribute('data-x', v)"),
    scan.INPUT_VALUE: _in_page("v => { document.getElementById('i').value = v; }"),
    scan.LOCAL_STORAGE: _in_page("v => localStorage.setItem('k', v)"),
    scan.SESSION_STORAGE: _in_page("v => sessionStorage.setItem('k', v)"),
    scan.COOKIE: _in_page("v => { document.cookie = 'k=' + v; }"),
    scan.HISTORY_STATE: _in_page("v => history.replaceState({k: v}, '')"),
    scan.WINDOW_NAME: _in_page("v => { window.name = v; }"),
}


@pytest.mark.parametrize("channel", scan.BROWSER_CHANNELS)
def test_negative_controls_browser_channel_is_reported_alone(control, stand_in, channel):
    value = secrets.token_hex(32)
    control.add_canary("leak", value)
    BROWSER_LEAKS[channel](control.page, stand_in, value)

    control.scan_page(control.page)

    assert _hits(control) == {(channel, "leak")}, control.report()
    assert value not in control.report()


# ---- the server channels ---------------------------------------------------------


def _leak_output(tmp_path, value, stream):
    log = tmp_path / "server.log"
    code = (
        "import os, sys; print(os.environ['LEAK'], file=sys.%s)" % stream)
    with open(log, "w") as handle:
        subprocess.run(
            [sys.executable, "-I", "-c", code], stdout=handle, stderr=subprocess.STDOUT,
            env={**os.environ, "LEAK": value}, check=True)
    return log.read_text()


def _database_with(tmp_path, value, keep_log):
    conn = fleet_db.connect(str(tmp_path))
    if keep_log:
        conn.execute("PRAGMA wal_autocheckpoint = 0")
    fleet_db.meta_set(conn, "leak", value)
    if not keep_log:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.close()
        return None
    return conn


@pytest.mark.parametrize("stream", ("stdout", "stderr"))
def test_negative_controls_server_output_stdout_and_stderr(tmp_path, stream):
    scanner = scan.LeakScanner()
    value = secrets.token_hex(32)
    scanner.add_canary("leak", value)

    scanner.scan_server_output(_leak_output(tmp_path, value, stream))

    assert _hits(scanner) == {(scan.SERVER_OUTPUT, "leak")}


def test_negative_controls_audit_row_is_reported_alone():
    scanner = scan.LeakScanner()
    value = secrets.token_hex(32)
    scanner.add_canary("leak", value)
    conn = fleet_db.connect_memory()
    actor = fleet_db.AuditActor(None, "control", None)
    fleet_db.audit_append(conn, actor, "frame.prepare", "device", "1", "ok", {"note": value})

    scanner.scan_tables(conn)

    assert _hits(scanner) == {(scan.AUDIT_ROW, "leak")}


def test_negative_controls_meta_table_is_reported_alone():
    scanner = scan.LeakScanner()
    value = secrets.token_hex(32)
    scanner.add_canary("leak", value)
    conn = fleet_db.connect_memory()
    fleet_db.meta_set(conn, "prepare:aa", json.dumps({"x": value}))

    scanner.scan_tables(conn)

    assert _hits(scanner) == {(scan.META_TABLE, "leak")}


def test_negative_controls_database_file_is_reported_alone(tmp_path):
    scanner = scan.LeakScanner()
    value = secrets.token_hex(32)
    scanner.add_canary("leak", value)
    _database_with(tmp_path, value, keep_log=False)

    scanner.scan_database(str(tmp_path))

    assert _hits(scanner) == {(scan.DATABASE_FILE, "leak")}


def test_negative_controls_database_wal_is_reported_alone(tmp_path):
    scanner = scan.LeakScanner()
    value = secrets.token_hex(32)
    scanner.add_canary("leak", value)
    conn = _database_with(tmp_path, value, keep_log=True)
    try:
        scanner.scan_database(str(tmp_path))
    finally:
        conn.close()

    assert _hits(scanner) == {(scan.DATABASE_WAL, "leak")}


def test_negative_controls_every_channel_has_its_own_control():
    covered = set(BROWSER_LEAKS) | {
        scan.SERVER_OUTPUT, scan.AUDIT_ROW, scan.META_TABLE, scan.DATABASE_FILE,
        scan.DATABASE_WAL}
    assert covered == set(scan.CHANNELS)
    assert scan.BROWSER_CHANNELS == tuple(BROWSER_LEAKS)


# ---- no leak, no finding ------------------------------------------------------------


def test_negative_controls_a_clean_run_reports_nothing(control, stand_in, tmp_path):
    value = secrets.token_hex(32)
    control.add_canary("leak", value)
    page = control.page
    near_misses = (value[:-1], value[1:], value[:-1] + "0" if value[-1] != "0" else value[:-1] + "1",
                   secrets.token_hex(32))
    for near in near_misses:
        _fetch(page, "/ok?q=" + near, method="GET")
        page.evaluate("v => { document.getElementById('i').value = v; }", near)
        page.evaluate("v => console.log(v)", near)
        page.evaluate("v => localStorage.setItem('k', v)", near)
    _database_with(tmp_path, near_misses[-1], keep_log=False)
    conn = fleet_db.connect_memory()
    fleet_db.meta_set(conn, "other", near_misses[0])

    control.scan_page(page)
    control.scan_database(str(tmp_path))
    control.scan_tables(conn)
    control.scan_server_output("served 200\n" + near_misses[1])

    assert control.findings == []
    control.assert_clean()
    assert control.report() == "no leak found"


# ---- encoded forms -------------------------------------------------------------------

_B64 = "btoa(%s)"
URL_FORMS = {
    "percent": "encodeURIComponent(v)",
    "plus-for-space": "encodeURIComponent(v).replace(/%20/g, '+')",
    "partly-encoded": "v.replace('/', '%2F').replace('=', '%3D')",
    "hex": "Array.from(v, c => c.charCodeAt(0).toString(16).padStart(2, '0')).join('')",
    "base64": "encodeURIComponent(btoa(v))",
    "base64-after-1-byte": "encodeURIComponent(btoa('x' + v))",
    "base64-after-2-bytes": "encodeURIComponent(btoa('xy' + v + 'z'))",
    "base64-url-safe": "btoa('xy' + v).replace(/[+]/g, '-').replace(/[/]/g, '_')",
}
BODY_FORMS = {
    "percent": "encodeURIComponent(v)",
    "base64": "btoa(v)",
    "base64-after-1-byte": "btoa('x' + v)",
    "base64-after-2-bytes": "btoa('xy' + v + 'zw')",
    "hex": URL_FORMS["hex"],
}


@pytest.mark.parametrize("form", sorted(URL_FORMS))
def test_negative_controls_url_form_is_found(control, form):
    value = _value()
    control.add_canary("leak", value)
    page = control.page

    page.evaluate(
        "v => fetch('/ok?q=' + (%s)).then(r => r.text())" % URL_FORMS[form], value)
    control.scan_page(page)

    assert _hits(control) == {(scan.REQUEST_URL, "leak")}, form


@pytest.mark.parametrize("form", sorted(BODY_FORMS))
def test_negative_controls_body_form_is_found(control, form):
    value = _value()
    control.add_canary("leak", value)
    page = control.page

    page.evaluate(
        "v => fetch('/ok', {method: 'POST', body: %s}).then(r => r.text())" % BODY_FORMS[form],
        value)
    control.scan_page(page)

    assert _hits(control) == {(scan.REQUEST_BODY, "leak")}, form


@pytest.mark.parametrize("before", range(4))
@pytest.mark.parametrize("after", range(4))
def test_negative_controls_base64_is_found_at_every_alignment(before, after):
    scanner = scan.LeakScanner()
    value = _value()
    scanner.add_canary("leak", value)
    raw = b"p" * before + value.encode("ascii") + b"s" * after

    for encoder in (base64.b64encode, base64.urlsafe_b64encode):
        scanner.findings.clear()
        scanner.scan_server_output(encoder(raw).decode("ascii"))
        assert _hits(scanner) == {(scan.SERVER_OUTPUT, "leak")}


def test_negative_controls_the_report_never_holds_a_canary(control, stand_in):
    value = secrets.token_hex(32)
    control.add_canary("leak", value)
    page = control.page

    _fetch(page, "/ok/" + value)
    control.scan_page(page)

    assert _hits(control) == {(scan.REQUEST_URL, "leak")}
    assert control.findings[0].where == "GET /ok/<leak>"
    assert value not in control.report()


def test_negative_controls_a_short_canary_is_refused():
    with pytest.raises(ValueError):
        scan.LeakScanner().add_canary("short", "abc123")


def test_negative_controls_a_shorter_floor_admits_a_short_value_and_only_that_scanner():
    short = "02:" + secrets.token_hex(7)
    scanner = scan.LeakScanner(min_chars=16)
    scanner.add_canary("address", short)
    scanner.scan_server_output("opened " + short.replace(":", ""))
    assert _hits(scanner) == set()
    scanner.scan_server_output("opened " + short)

    assert _hits(scanner) == {(scan.SERVER_OUTPUT, "address")}
    with pytest.raises(ValueError):
        scan.LeakScanner(min_chars=16).add_canary("short", "abc123")
    with pytest.raises(ValueError):
        scan.LeakScanner().add_canary("address", short)
    assert scanner.fork().min_chars == 16


def test_negative_controls_watching_only_some_routes_records_only_those(page, stand_in):
    value = secrets.token_hex(32)
    scanner = scan.LeakScanner()
    scanner.watch(page, only=lambda address: "/watched" in address)
    page.goto(stand_in.url("/"))
    scanner.add_canary("leak", value)

    _fetch(page, "/other?q=" + value)
    scanner.scan_page(page)
    assert scanner.findings == []

    _fetch(page, "/watched?q=" + value)
    scanner.scan_page(page)
    assert _hits(scanner) == {(scan.REQUEST_URL, "leak")}


def test_negative_controls_a_scan_of_one_element_finds_only_what_it_holds(control):
    value = secrets.token_hex(32)
    control.add_canary("leak", value)
    page = control.page
    page.evaluate(
        "v => { const p = document.createElement('p'); p.id = 'inside'; p.textContent = 'x';"
        " document.getElementById('t').after(p); document.getElementById('i').value = v; }", value)

    control.scan_page(page, root="#inside")
    assert control.findings == []

    page.evaluate("v => { document.getElementById('inside').textContent = v; }", value)
    control.scan_page(page, root="#inside")
    assert _hits(control) == {(scan.DOM_TEXT, "leak")}
    with pytest.raises(Exception, match="no element matches"):
        control.scan_page(page, root="#nothing-here")


def test_negative_controls_assert_clean_fails_on_a_finding():
    scanner = scan.LeakScanner()
    value = secrets.token_hex(32)
    scanner.add_canary("leak", value)
    scanner.scan_server_output("line " + value)

    with pytest.raises(AssertionError) as raised:
        scanner.assert_clean()

    assert "server output: leak" in str(raised.value) and value not in str(raised.value)


# ---- the hash of the secret may be in the commit body and the database only ---------------


def _hash_scanner():
    scanner = scan.LeakScanner()
    value = secrets.token_hex(32)
    scanner.add_canary("hash", value, allow=scan.ALLOW_HASH)
    return scanner, value


def test_allowed_hash_in_the_commit_body_is_not_a_finding(control):
    value = secrets.token_hex(32)
    control.add_canary("hash", value, allow=scan.ALLOW_HASH)
    page = control.page

    _fetch(page, scan.COMMIT_PATH, method="POST", body="secret_sha256=" + value)
    control.scan_page(page)

    assert control.findings == []


def test_allowed_hash_in_the_database_file_and_log_is_not_a_finding(tmp_path):
    scanner, value = _hash_scanner()
    _database_with(tmp_path, value, keep_log=False)
    scanner.scan_database(str(tmp_path))
    conn = _database_with(tmp_path, value + "2", keep_log=True)
    scanner.add_canary("hash-log", value + "2", allow=scan.ALLOW_HASH)
    try:
        scanner.scan_database(str(tmp_path))
    finally:
        conn.close()

    assert scanner.findings == []


def test_allowed_hash_the_same_value_without_the_rule_is_a_finding(control):
    value = secrets.token_hex(32)
    control.add_canary("hash", value)
    page = control.page

    _fetch(page, scan.COMMIT_PATH, method="POST", body=value)
    control.scan_page(page)

    assert _hits(control) == {(scan.REQUEST_BODY, "hash")}


@pytest.mark.parametrize("channel", scan.BROWSER_CHANNELS)
def test_allowed_hash_in_every_other_browser_channel_is_a_finding(control, stand_in, channel):
    value = secrets.token_hex(32)
    control.add_canary("hash", value, allow=scan.ALLOW_HASH)
    page = control.page

    BROWSER_LEAKS[channel](page, stand_in, value)
    control.scan_page(page)

    if channel == scan.REQUEST_BODY:
        # The control posts to /ok, not to the commit address.
        assert _hits(control) == {(scan.REQUEST_BODY, "hash")}, control.report()
    else:
        assert _hits(control) == {(channel, "hash")}, control.report()


@pytest.mark.parametrize("how", ("query", "header"))
def test_allowed_hash_on_the_commit_request_outside_its_body_is_a_finding(control, how):
    value = secrets.token_hex(32)
    control.add_canary("hash", value, allow=scan.ALLOW_HASH)
    page = control.page

    if how == "query":
        _fetch(page, scan.COMMIT_PATH + "?h=" + value, method="POST", body="x")
        channel = scan.REQUEST_URL
    else:
        _fetch(page, scan.COMMIT_PATH, method="POST", body="x", headers={"X-Hash": value})
        channel = scan.REQUEST_HEADER
    control.scan_page(page)

    assert _hits(control) == {(channel, "hash")}


def test_allowed_hash_in_audit_rows_and_the_meta_table_is_a_finding():
    scanner, value = _hash_scanner()
    conn = fleet_db.connect_memory()
    fleet_db.meta_set(conn, "k", value)
    actor = fleet_db.AuditActor(None, "control", None)
    fleet_db.audit_append(conn, actor, "frame.prepare", "device", "1", "ok", {"h": value})

    scanner.scan_tables(conn)

    assert _hits(scanner) == {(scan.META_TABLE, "hash"), (scan.AUDIT_ROW, "hash")}


def test_allowed_hash_in_the_server_output_is_a_finding():
    scanner, value = _hash_scanner()

    scanner.scan_server_output("prepared " + value)

    assert _hits(scanner) == {(scan.SERVER_OUTPUT, "hash")}
