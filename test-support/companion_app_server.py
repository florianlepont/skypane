# SPDX-License-Identifier: AGPL-3.0-only
"""The ONE shared companion/app.py test-server implementation. Every
companion test that needs `Harness`-shaped behaviour (`_InProcessHarness`,
`http_request`, `_NoRedirectHandler`) gets it from `companion/conftest.py`'s
fixtures, which are all built on this module.

Stdlib-only, plus `skypane_test_support` (`child_env`, `FakeProviders`) and
`companion.auth` / `companion.app` (imported lazily where that keeps a
cheap import path cheap). No pytest import here: a subprocess or a plain
script can use `AppServer` directly, the same way `skypane_test_support`
itself stays pytest-light.
"""
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from skypane_default_frame import frame_dir, seed_default_frame
from skypane_test_support import REPO_ROOT, FakeProviders, child_env

TEST_ADMIN_EMAIL = "admin@example.test"
# Placeholder Auth0 settings that let main() start without any identity
# provider; tests that sign in through a fake provider override them.
DEFAULT_AUTH0_DOMAIN = "tenant.example.test"
DEFAULT_AUTH0_CLIENT_ID = "test-client-id"
DEFAULT_AUTH0_CLIENT_SECRET = "test-client-secret-please-ignore"
APP_PATH = os.path.join(REPO_ROOT, "companion", "app.py")
STARTUP_DEADLINE_S = 10.0
START_PORT_ATTEMPTS = 5

# Duplicated from companion/app.py's STYLE_ROUTE rather than imported at
# module scope, so importing this module never pays for companion/app.py's
# own (heavier) import graph (Pillow, argparse, the full route table) just
# to resolve one constant string.
_STYLE_ROUTE = "/static/style.css"
# Duplicated from companion/static_files.py's AREA_STYLE_NAMES for the same reason.
_AREA_STYLE_ROUTES = tuple(
    "/static/style-%s.css" % name
    for name in ("c-console", "c-lists",
                 "home", "flights", "airlines", "place", "display", "admin", "console", "console-lists"))


def frame_path(frame_id, path):
    """`path` under the frame's own /devices/<id> prefix when it names a
    device-scoped page or action; every other path (and one that already
    carries a prefix) is returned as it is. A test names a frame's page by
    its plain path and the server is asked for it the way any frame's page is."""
    from companion import routes
    route = path.partition("?")[0]
    if routes.DEVICE_PREFIX_RE.match(route):
        return path
    for method in ("GET", "POST"):
        found = routes.match(method, route, "")
        if found is not None and found[0].device_scoped:
            return "/devices/%s%s" % (frame_id, path)
    return path


def first_frame_id(state_dir):
    """The id of the first frame by name then id in `state_dir`'s fleet.db, or
    None when it holds none: the frame an administrator's plain page paths
    stand for."""
    from companion import device_scope
    devices = device_scope.load_devices(state_dir)
    return devices[0].id if devices else None


def pick_free_port():
    """Bind a loopback TCP socket to port 0, read back the OS-assigned
    free port, then release it — the same technique every prior Harness
    class used under its own name.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


# --- HTTP client: never follows redirects --------------------------------

class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Return None from redirect_request() so a 303 (or any other
    redirect) is surfaced to the caller as an HTTPError instead of being
    silently followed — callers need to see the raw status code and
    Location/Set-Cookie headers, not the page the redirect points at.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# A single shared opener with redirects disabled. Deliberately NOT built
# with urllib.request.HTTPCookieProcessor: companion/app.py's session
# cookie always carries the Secure flag, and http.cookiejar silently
# refuses to store/resend a Secure cookie over a plain-HTTP test
# connection. Cookies are instead captured from Set-Cookie response
# headers and threaded through explicitly as Cookie request headers.
_OPENER = urllib.request.build_opener(_NoRedirectHandler)


def with_csrf(cookie, form=None):
    """urlencoded POST body: `form` (a dict) plus the anti-forgery token
    derived from the session `cookie` ("sp_session=<token>[; ...]"); an
    anonymous caller (no cookie) gets no token.
    """
    from companion import auth
    fields = dict(form or {})
    if not cookie:
        return urllib.parse.urlencode(fields).encode()
    token = urllib.parse.parse_qs(
        cookie.replace("; ", "&")).get(auth.SESSION_COOKIE_NAME, [""])[0]
    fields["csrf_token"] = auth.csrf_token(token)
    return urllib.parse.urlencode(fields).encode()


def csrf_token_of(cookie):
    """The anti-forgery token of the session in `cookie`."""
    from companion import auth
    token = urllib.parse.parse_qs(
        cookie.replace("; ", "&")).get(auth.SESSION_COOKIE_NAME, [""])[0]
    return auth.csrf_token(token)


def with_csrf_part(cookie, body, content_type):
    """`(body, content_type)` of a multipart upload with the session's
    anti-forgery token added as the leading text part, the way the
    illustration upload form sends it."""
    boundary = content_type.split("boundary=", 1)[1].encode("ascii")
    part = (
        b"--" + boundary + b"\r\nContent-Disposition: form-data; name=\"csrf_token\""
        b"\r\n\r\n" + csrf_token_of(cookie).encode("ascii") + b"\r\n")
    return part + body, content_type


def http_request(
        url, method="GET", data=None, cookie=None, timeout=10,
        content_type=None, extra_headers=None):
    """Minimal stdlib HTTP client: returns (status, headers_dict,
    raw_bytes) for both success and HTTP-error responses;
    connection-level failures propagate.
    """
    headers = {}
    if cookie:
        headers["Cookie"] = cookie
    if content_type is not None:
        headers["Content-Type"] = content_type
    elif data is not None and method == "POST":
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


def http_request_full(
        url, method="GET", data=None, cookie=None, timeout=10, extra_headers=None):
    """Like http_request(), but the headers come back as the original
    message object so a response with several Set-Cookie headers keeps all
    of them (`headers.get_all("Set-Cookie")`).
    """
    headers = {}
    if cookie:
        headers["Cookie"] = cookie
    if data is not None and method == "POST":
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def set_cookie_headers(headers):
    """Every raw Set-Cookie header value of a response from
    http_request_full().
    """
    return list(headers.get_all("Set-Cookie") or [])


def named_cookie(headers, name):
    """The "name=value" pair of the Set-Cookie header for `name`, or None."""
    for raw in set_cookie_headers(headers):
        pair = raw.split(";", 1)[0]
        if pair.startswith(name + "="):
            return pair
    return None


def cookie_value(headers):
    """Extract just the "name=value" portion of a Set-Cookie response
    header (dropping the trailing attribute flags), or None.
    """
    raw = headers.get("Set-Cookie")
    if not raw:
        return None
    return raw.split(";", 1)[0]


DEFAULT_PUBLIC_URL = "https://frame.example.test"


def default_auth0_env(public_url=DEFAULT_PUBLIC_URL):
    """A complete, network-free Auth0 configuration so a companion starts
    (main() refuses to serve without one). It points at no live provider.
    """
    return {
        "SKYPANE_AUTH0_DOMAIN": DEFAULT_AUTH0_DOMAIN,
        "SKYPANE_AUTH0_CLIENT_ID": DEFAULT_AUTH0_CLIENT_ID,
        "SKYPANE_AUTH0_CLIENT_SECRET": DEFAULT_AUTH0_CLIENT_SECRET,
        "SKYPANE_COMPANION_PUBLIC_URL": public_url,
    }


def session_cookie_for_state_dir(state_dir, email=TEST_ADMIN_EMAIL, role="admin"):
    """Write a local user and a fresh opaque session row straight into
    `<state_dir>/fleet.db` and return the "sp_session=<token>" cookie pair.
    No HTTP and no identity-provider round trip. The user is reused when it
    already exists.
    """
    from companion import auth
    from server import fleet_db, fleet_sessions

    conn = fleet_db.connect(state_dir)
    try:
        row = fleet_db.get_user_by_email(conn, email)
        user_id = row["id"] if row is not None else fleet_db.add_user(conn, email, role)
        token = auth.new_session_token()
        fleet_sessions.create_session(
            conn, auth.hash_session_token(token), user_id=user_id,
            principal=fleet_sessions.PRINCIPAL_USER, now=int(time.time()))
    finally:
        conn.close()
    return "%s=%s" % (auth.SESSION_COOKIE_NAME, token)


_STATE_DIR_BY_PORT = {}


def login(server):
    """A signed-in administrator's "sp_session=..." cookie pair for
    `server`, created directly in its state directory.
    """
    return session_cookie_for_state_dir(server.state_dir)


def login_cookie_for_url(base_url):
    """`login()` for a server known only by its base URL (browser helpers
    that hold a URL, not the server object).
    """
    port = urllib.parse.urlsplit(base_url).port
    return session_cookie_for_state_dir(_STATE_DIR_BY_PORT[port])


def browser_login(page, base_url):
    """Sign a Playwright page in by installing a session cookie for the
    server at `base_url`; no form is driven.
    """
    pair = login_cookie_for_url(base_url)
    name, value = pair.split("=", 1)
    page.context.add_cookies([{
        "name": name, "value": value, "url": base_url, "httpOnly": True,
        "sameSite": "Strict"}])


def auth0_env(fake, public_url):
    """The environment variables that point a companion at `fake` and tell
    it its own public address.
    """
    env = fake.register_with_env({})
    env["SKYPANE_COMPANION_PUBLIC_URL"] = public_url
    return env


class Auth0Login:
    """What login_via_auth0() saw: the two hops and the callback reply."""

    def __init__(self, start, authorize, callback, attempt_cookie):
        self.start = start
        self.authorize = authorize
        self.callback = callback
        self.attempt_cookie = attempt_cookie

    @property
    def status(self):
        return self.callback[0]

    @property
    def headers(self):
        return self.callback[1]

    @property
    def body(self):
        return self.callback[2]

    @property
    def session_cookie(self):
        """The "sp_session=..." pair set by the callback, or None."""
        return named_cookie(self.headers, "sp_session")


def begin_auth0(server, fake, next_route=None, cookie=None, **identity):
    """GET /login/auth0 and follow the authorize hop to the fake by hand.
    Returns (start_reply, authorize_reply, attempt_cookie, callback_path).
    `identity` is passed to fake.next_login().
    """
    if identity:
        fake.next_login(**identity)
    path = "/login/auth0"
    if next_route is not None:
        path += "?next=" + urllib.parse.quote(next_route, safe="")
    start = http_request_full(server.url(path), cookie=cookie)
    attempt_cookie = named_cookie(start[1], "sp_oidc")
    location = start[1].get("Location") or ""
    authorize = http_request_full(location)
    back = urllib.parse.urlsplit(authorize[1].get("Location") or "")
    callback_path = back.path + ("?" + back.query if back.query else "")
    return start, authorize, attempt_cookie, callback_path


def login_via_auth0(server, fake, next_route=None, cookie=None, **identity):
    """Sign in through the whole flow with every hop done by hand against
    the loopback fake: start, authorize, then GET /callback with the
    pre-login cookie. Returns an Auth0Login; callers assert on its
    status, headers, body and session_cookie.
    """
    start, authorize, attempt_cookie, callback_path = begin_auth0(
        server, fake, next_route=next_route, cookie=cookie, **identity)
    sent = "; ".join(c for c in (cookie, attempt_cookie) if c) or None
    callback = http_request_full(server.url(callback_path), cookie=sent)
    return Auth0Login(start, authorize, callback, attempt_cookie)


def get(server, path, cookie=None):
    """GET `path` from `server` through http_request(), never following
    redirects.
    """
    return http_request(server.url(path), cookie=cookie)


def _served_css(server, route):
    status, headers, body = get(server, route)
    assert status == 200, "expected 200 from %s, got %d" % (route, status)
    content_type = headers.get("Content-Type", "")
    assert content_type.startswith("text/css"), (
        "expected a text/css Content-Type from %s, got %r" % (route, content_type))
    return body.decode("utf-8")


def served_core_stylesheet(server):
    """GET the core stylesheet (the one every page links) and return its text."""
    return _served_css(server, _STYLE_ROUTE)


def served_stylesheet(server):
    """The app's whole served stylesheet: the core sheet followed by every
    area sheet, each fetched from its route (200, text/css). Rule-level
    checks read this; a page links the core sheet and its own area only."""
    return "\n".join(
        [_served_css(server, _STYLE_ROUTE)]
        + [_served_css(server, route) for route in _AREA_STYLE_ROUTES])


def served_asset(server, path):
    """GET a served static asset (e.g. a /static/*.js route) and assert a
    200; return the decoded text.
    """
    status, headers, body = get(server, path)
    assert status == 200, "expected 200 from %s, got %d" % (path, status)
    return body.decode("utf-8")


class _PortTaken(Exception):
    """The child could not bind its port because another process holds it."""


# --- Real subprocess server -----------------------------------------------

class AppServer:
    """Owns a real `companion/app.py` subprocess: a free loopback port, an
    isolated state directory the caller provides, startup readiness
    polling, and process-GROUP teardown (start_new_session=True + killpg
    SIGTERM->SIGKILL), so an orphaned grandchild the app process itself
    spawned never survives stop().
    """

    def __init__(
            self, state_dir, *, extra_args=(), fake_providers=False,
            env_overrides=None, default_frame=True):
        self.state_dir = state_dir
        # The frame the server starts with, unless the state root already
        # holds one (or `default_frame` is off, for an install with none).
        if default_frame:
            seed_default_frame(state_dir)
        self.tmpdir = state_dir  # alias: some callers migrate from Harness.tmpdir
        self.extra_args = list(extra_args)
        self.fake_providers = fake_providers
        self.env_overrides = env_overrides
        self.port = pick_free_port()
        self.stdout_path = os.path.join(state_dir, "app.stdout.log")
        self.proc = None

    def base_url(self):
        return "http://127.0.0.1:%d" % self.port

    @property
    def frame_id(self):
        """The frame a plain page path stands for: the first frame by name."""
        return first_frame_id(self.state_dir)

    @property
    def frame_dir(self):
        """That frame's own directory, or None when the root holds no frame."""
        return frame_dir(self.state_dir) if self.frame_id is not None else None

    def url(self, path):
        current = self.frame_id
        if current is not None:
            path = frame_path(current, path)
        return self.base_url() + path

    @property
    def pid(self):
        return self.proc.pid if self.proc is not None else None

    def start(self):
        """Launch the child and return once IT is serving. pick_free_port()
        releases the port before the child binds it, so another server can
        take that port in between; the readiness check therefore waits for
        this child's own "serving on" line (printed after a successful
        bind) instead of trusting a connect, which a foreign listener on
        the same port would also satisfy. A child that lost the port exits
        with "Address already in use" and is relaunched on a fresh one.
        """
        for attempt in range(START_PORT_ATTEMPTS):
            try:
                self._launch_and_wait()
                return
            except _PortTaken:
                self.proc = None
                self.port = pick_free_port()
        raise RuntimeError(
            "companion/app.py could not get a free port after %d attempts"
            % START_PORT_ATTEMPTS)

    def _launch_and_wait(self):
        os.makedirs(self.state_dir, exist_ok=True)
        fake_providers = (
            FakeProviders() if self.fake_providers is True
            else (self.fake_providers or None)
        )
        env = child_env(
            dict(os.environ), fake_providers=fake_providers, state_dir=self.state_dir)
        env.update(default_auth0_env())
        if self.env_overrides:
            env.update(self.env_overrides)

        _STATE_DIR_BY_PORT[self.port] = self.state_dir
        stdout_fh = open(self.stdout_path, "w")
        cmd = [
            sys.executable, APP_PATH,
            "--port", str(self.port),
            "--state-dir", self.state_dir,
        ] + self.extra_args
        try:
            self.proc = subprocess.Popen(
                cmd, stdout=stdout_fh, stderr=subprocess.STDOUT, env=env,
                start_new_session=True)
        finally:
            stdout_fh.close()  # child holds its own duplicated fd

        serving_line = "companion: serving on "
        port_suffix = ":%d (state_dir=" % self.port
        deadline = time.time() + STARTUP_DEADLINE_S
        while time.time() < deadline:
            output = self.read_stdout()
            if any(serving_line in line and port_suffix in line for line in output.splitlines()):
                return
            if self.proc.poll() is not None:
                if "Address already in use" in output:
                    raise _PortTaken()
                raise RuntimeError(
                    "companion/app.py exited early (code %s) before "
                    "accepting connections:\n%s"
                    % (self.proc.returncode, output))
            time.sleep(0.05)
        raise RuntimeError(
            "companion/app.py did not start listening within %.0fs:\n%s"
            % (STARTUP_DEADLINE_S, self.read_stdout()))

    def stop(self):
        """Idempotent: SIGTERM the whole process group first (SIGTERM
        lets coverage's sigterm=true save data), wait, then SIGKILL the
        group if it is still alive. start_new_session=True made the
        child its own session/process-group leader, so its pid IS the
        pgid — any grandchild it spawned without its own setsid() shares
        that group and is killed the same way.
        """
        if self.proc is None:
            return
        pid = self.proc.pid
        if self.proc.poll() is None:
            self._killpg(pid, signal.SIGTERM)
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._killpg(pid, signal.SIGKILL)
                self.proc.wait(timeout=5)
        self.proc = None

    @staticmethod
    def _killpg(pid, sig):
        try:
            os.killpg(os.getpgid(pid), sig)
        except ProcessLookupError:
            pass  # already gone

    def read_stdout(self):
        try:
            with open(self.stdout_path) as fh:
                return fh.read()
        except OSError:
            return ""

    def fake_provider_calls(self):
        """The fake ADS-B/adsbdb providers' call log for THIS server's
        child — what companion/app.py's run_once() actually queried.
        """
        return FakeProviders.read_calls_log(
            os.path.join(self.state_dir, "fake-providers.json"))


# --- In-process server (for tests that need to monkeypatch a module the
# real subprocess would import into a separate interpreter) -------------

class InProcessAppServer:
    """A real `companion/app.py` `ThreadingHTTPServer`, running in a
    background thread of the CALLING process rather than a subprocess —
    for tests that need to monkeypatch a companion/server module in the
    same interpreter the running server uses (a `Harness` subprocess is a
    separate interpreter with its own separate copy of every module, so a
    monkeypatch there has no effect). Mirrors companion/app.py's own
    main() construction exactly: `Handler.args` set at class level, then
    a ThreadingHTTPServer built the identical way.
    """

    def __init__(self, state_dir, env_overrides=None, default_frame=True):
        import argparse
        import threading
        import companion.app as app_module
        from companion import quiet_server, sign_in

        sign_in.START_THROTTLE.reset()
        os.makedirs(state_dir, exist_ok=True)
        self.state_dir = state_dir
        if default_frame:
            seed_default_frame(state_dir)
        self._app_module = app_module
        self._saved_env = {}
        self.port = pick_free_port()
        _STATE_DIR_BY_PORT[self.port] = state_dir
        self.apply_env(default_auth0_env())
        app_module.Handler.args = argparse.Namespace(
            state_dir=state_dir, geofence=None)
        self.server = quiet_server.QuietHTTPServer(("127.0.0.1", self.port), app_module.Handler)
        # A short poll interval makes shutdown() return in milliseconds, not 0.5 s.
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        if env_overrides:
            self.apply_env(env_overrides)

    def apply_env(self, env):
        """Set environment variables the running server reads per request
        (Auth0 settings). A None value unsets the
        variable. The previous values come back at stop().
        """
        for name, value in env.items():
            self._saved_env.setdefault(name, os.environ.get(name))
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def base_url(self):
        return "http://127.0.0.1:%d" % self.port

    @property
    def frame_id(self):
        """The frame a plain page path stands for: the first frame by name."""
        return first_frame_id(self.state_dir)

    @property
    def frame_dir(self):
        """That frame's own directory, or None when the root holds no frame."""
        return frame_dir(self.state_dir) if self.frame_id is not None else None

    def url(self, path):
        current = self.frame_id
        if current is not None:
            path = frame_path(current, path)
        return self.base_url() + path

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        for name, previous in self._saved_env.items():
            if previous is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = previous
        self._saved_env = {}
