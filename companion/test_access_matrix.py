# SPDX-License-Identifier: AGPL-3.0-only
"""Default-deny proof: every route in `routes.ROUTES` against every kind of
caller, plus the owner dimension on a test-only device-scoped probe family.

Three layers:
- a pure layer calling `access.decide` for each route x principal cell;
- a completeness check that fails, naming the route, when a route exists
  that the hand-written policy table below does not list;
- an HTTP layer over a real in-process server whose handlers are all
  replaced by recording stubs, so a request that is allowed proves it
  reached the handler and a refused one proves the handler never ran.

The policy table is written by hand and states the intended policy per
route independently of each route's own `access` field. When a real
device-scoped route (`/d/<id>/...`) is added to the table it needs a row
here; the completeness test names the missing route.

Routes that act on one device also resolve under `/devices/<id>/...`. The
hand-written `DEVICE_SCOPED` set names them, and each is exercised under a
real device prefix with the same expectation as its un-prefixed counterpart:
anonymous is sent to sign-in, a role below the route's minimum gets the
unknown-path 404, and the device is only looked up after that decision (an
anonymous caller gets the same sign-in redirect for an unknown id).
"""
import sqlite3
import time

import pytest

import companion.test_companion_app_helpers as cah
from companion import access, app, auth, routes, static_files
from companion_app_server import (
    InProcessAppServer, auth0_env, http_request, with_csrf_part,
    login_via_auth0)
from fake_auth0 import FakeAuth0
from access_matrix_support import (
    ADMIN_EMAIL, OTHER_EMAIL, OWNER_EMAIL, REACHED_BODY, Recorder, probe_path,
    plant_legacy_session_row, probe_routes, seed_matrix_fleet, session_cookie_for,
    stub_routes)
import matrix_rows_admin_frame
import matrix_rows_co_managers
import matrix_rows_csv_export
import matrix_rows_feedback
import matrix_rows_frame_data
import matrix_rows_label
import matrix_rows_landing
import matrix_rows_lifecycle
import matrix_rows_pairing
import matrix_rows_place
import matrix_rows_release_policy
import matrix_rows_retours
import matrix_rows_update_settings
import matrix_rows_users
from server import fleet_db, fleet_sessions

# --- the hand-written policy -------------------------------------------------

PUBLIC = "public"
SIGNED_IN = "signed-in"
ADMIN_ONLY = "admin-only"
OWNER_DEVICE = "owner-device"
OWNER_ONLY = "owner-only-device"
ADMIN_DEVICE = "admin-only-device"

CO_MANAGER_EMAIL = "co-manager@example.test"
_PUBLIC_PATHS = ("/login", "/login/auth0", "/callback")
# Where a request without a session goes when its own address is not a page to return to: a
# posted form is also told that unsaved changes were not kept (signing out is not).
_LOGIN_ANSWER = {"GET": "/login", "POST": "/login?expired=1"}
_STATIC_PATHS = tuple(static_files.STATIC_ROUTES)

ROUTE_POLICY = {
    ("GET", "/login"): PUBLIC,
    ("GET", "/login/auth0"): PUBLIC,
    ("GET", "/callback"): PUBLIC,
    ("GET", "/credits"): PUBLIC,
    ("GET", "/welcome"): PUBLIC,
    ("GET", "/welcome/address"): PUBLIC,
    ("POST", "/welcome/address"): PUBLIC,
    ("GET", "/welcome/code"): PUBLIC,
    ("POST", "/welcome/code"): PUBLIC,
    ("POST", "/welcome/code/resend"): PUBLIC,
    ("GET", "/welcome/signin"): PUBLIC,
    ("GET", "/c/{}"): PUBLIC,
    ("GET", "/welcome/claim"): SIGNED_IN,
    ("GET", "/start"): SIGNED_IN,
    ("GET", "/start/address"): SIGNED_IN,
    ("GET", "/start/name"): SIGNED_IN,
    ("POST", "/start/name"): SIGNED_IN,
    ("GET", "/start/frame-name"): SIGNED_IN,
    ("POST", "/start/frame-name"): SIGNED_IN,
    ("GET", "/start/style"): SIGNED_IN,
    ("POST", "/start/style"): SIGNED_IN,
    ("GET", "/start/colour"): SIGNED_IN,
    ("POST", "/start/colour"): SIGNED_IN,
    ("GET", "/start/ready"): SIGNED_IN,
    ("POST", "/start/ready"): SIGNED_IN,
    ("GET", "/start/place"): SIGNED_IN,
    ("POST", "/start/place"): SIGNED_IN,
    ("GET", "/start/place/near"): SIGNED_IN,
    ("GET", "/start/place/radius"): SIGNED_IN,
    ("GET", "/start/place/airport"): SIGNED_IN,
    ("GET", "/start/place/runway"): SIGNED_IN,
    # Self-authenticating: the handler checks its own bearer token and never
    # looks at a session cookie, so the cookie gate has nothing to add.
    ("GET", "/api/export/battery-history"): PUBLIC,
    ("GET", "/api/export/flights"): PUBLIC,
    ("GET", "/api/export/poll-cycles"): PUBLIC,
    ("GET", "/api/export/status"): PUBLIC,
    ("GET", "/account"): SIGNED_IN,
    ("POST", "/ui-theme"): SIGNED_IN,
    ("POST", "/ui-lang"): SIGNED_IN,
    ("POST", "/logout"): SIGNED_IN,
    ("POST", "/account/name"): SIGNED_IN,
    ("POST", "/account/delete"): SIGNED_IN,
    ("GET", "/account/deleted"): PUBLIC,
    ("POST", "/account/password"): SIGNED_IN,
    ("POST", "/account/address"): SIGNED_IN,
    ("GET", "/account/password/done"): PUBLIC,
    ("POST", "/session/check"): SIGNED_IN,
    ("GET", "/"): OWNER_DEVICE,
    ("GET", "/display"): OWNER_DEVICE,
    ("GET", "/display/special-looks"): OWNER_DEVICE,
    ("GET", "/display/special-looks/new"): OWNER_DEVICE,
    ("GET", "/display/special-looks/edit"): OWNER_DEVICE,
    ("GET", "/display/arrivals"): OWNER_DEVICE,
    ("GET", "/display/calendar"): OWNER_DEVICE,
    ("GET", "/display/calendar/connect"): OWNER_DEVICE,
    ("GET", "/display/calendar-look"): OWNER_DEVICE,
    ("GET", "/detection"): OWNER_DEVICE,
    ("GET", "/flights"): OWNER_DEVICE,
    ("GET", "/airlines"): OWNER_DEVICE,
    ("GET", "/update"): ADMIN_ONLY,
    ("GET", "/settings"): OWNER_DEVICE,
    ("GET", "/gallery/{}"): OWNER_DEVICE,
    ("GET", "/runway-image/{}.png"): ADMIN_ONLY,
    ("GET", "/illustration/{}.png"): OWNER_DEVICE,
    ("GET", "/theme-preview/{}.png"): OWNER_DEVICE,
    ("GET", "/frame-preview/{}.png"): OWNER_DEVICE,
    ("POST", "/settings"): OWNER_DEVICE,
    ("POST", "/detection"): OWNER_DEVICE,
    ("POST", "/quick/display"): OWNER_DEVICE,
    ("POST", "/quick/quiet-hours"): OWNER_DEVICE,
    ("POST", "/quick/led"): ADMIN_ONLY,
    ("POST", "/settings/rules/add"): OWNER_DEVICE,
    ("POST", "/settings/calendar/disconnect"): OWNER_DEVICE,
    ("POST", "/settings/calendar/connect"): OWNER_DEVICE,
    ("POST", "/update/install"): ADMIN_ONLY,
    ("POST", "/update/cancel"): ADMIN_ONLY,
    ("POST", "/settings/rules/{}/delete"): OWNER_DEVICE,
}
ROUTE_POLICY.update({("GET", path): PUBLIC for path in _STATIC_PATHS})

# The routes that act on one device and so also resolve under a
# `/devices/<id>` prefix. Every other route must refuse the prefix.
DEVICE_SCOPED = frozenset(
    [("GET", path) for path in (
        "/", "/display", "/display/arrivals", "/display/special-looks", "/display/calendar",
        "/display/special-looks/new", "/display/special-looks/edit", "/display/calendar/connect",
        "/display/calendar-look",
        "/detection", "/flights", "/airlines",
        "/airlines/manage",
        "/settings", "/gallery/{}",
        "/illustration/{}.png", "/theme-preview/{}.png",
        "/frame-preview/{}.png")]
    + [("POST", path) for path in (
        "/settings", "/detection", "/quick/display", "/quick/quiet-hours",
        "/quick/quiet-hours/window",
        "/quick/led", "/airlines/resolve", "/airlines/rename",
        "/airlines/rename/manual", "/airlines/rename/reset", "/airlines/artwork/delete",
        "/airlines/default-type",
        "/airlines/suggest", "/airlines/suggest/reject",
        "/airlines/manual-resolutions/{}/delete",
        "/illustration/{}.png", "/settings/rules/add",
        "/settings/calendar/disconnect", "/settings/calendar/connect",
        "/settings/rules/{}/delete")]
    + [("POST", path) for path in (
        "/co-managers/add", "/co-managers/remove", "/co-managers/leave",
        "/frame/remove", "/frame/name")]
    + [("GET", "/frame/name")]
    + [("GET", "/frame-settings"), ("GET", "/update-settings")]
    + [("POST", path) for path in (
        "/update-settings/mode", "/update-settings/accept", "/update-settings/cancel",
        "/wifi-change", "/wifi-change/cancel", "/wifi-change/ack")]
    + [("POST", path) for path in ("/feedback", "/feedback/dismiss")])

# Policy -> principal -> outcome, hand-written. A disabled, deleted or
# expired session resolves to no principal, so it reads as anonymous.
OUTCOMES = {
    PUBLIC: {
        "anonymous": "allow", "owner": "allow", "other": "allow",
        "admin": "allow", "co-manager": "allow"},
    SIGNED_IN: {
        "anonymous": "login", "owner": "allow", "other": "allow",
        "admin": "allow", "co-manager": "allow"},
    ADMIN_ONLY: {
        "anonymous": "login", "owner": "not-found", "other": "not-found",
        "admin": "allow", "co-manager": "not-found"},
    OWNER_DEVICE: {
        "anonymous": "login", "owner": "allow", "other": "not-found",
        "admin": "allow", "co-manager": "allow"},
    # Administrator only, on any frame: an owner and a co-manager are refused
    # like a stranger.
    ADMIN_DEVICE: {
        "anonymous": "login", "owner": "not-found", "other": "not-found",
        "admin": "allow", "co-manager": "not-found"},
    # Owner or admin only: a co-manager of the frame is refused.
    OWNER_ONLY: {
        "anonymous": "login", "owner": "allow", "other": "not-found",
        "admin": "allow", "co-manager": "not-found"},
}
# The un-prefixed form of a device-scoped route acts on no frame and is
# admin-only for every policy kind.
UNPREFIXED_OUTCOMES = {
    "anonymous": "login", "owner": "not-found", "other": "not-found",
    "admin": "allow", "co-manager": "not-found"}
PRINCIPAL_NAMES = ("anonymous", "owner", "other", "admin", "co-manager")

# The kinds whose prefixed form reaches a frame only through the ownership gate.
_MIN_ROLE_OF_KIND = {
    PUBLIC: access.ANONYMOUS, SIGNED_IN: access.USER, ADMIN_ONLY: access.ADMIN,
    OWNER_DEVICE: access.USER, OWNER_ONLY: access.USER,
    ADMIN_DEVICE: access.ADMIN}

MALFORMED_IDS = (
    "d_ZZZZZZZZ", "..", "d_" + "0" * 40, "a/b", "d_0000000", "D_00000000", "",
    "d_00000000/..",
)
UNKNOWN_ID = "d_00000000"

# One concrete middle per templated route.
SAMPLE_MIDDLE = {
    "/gallery/{}": "sample.png",
    "/c/{}": "ABCD2345",
    "/runway-image/{}.png": "09",
    "/illustration/{}.png": "air-france",
    "/theme-preview/{}.png": "midnight",
    "/frame-preview/{}.png": "white",
    "/airlines/manual-resolutions/{}/delete": "RYR",
    "/settings/rules/{}/delete": "callsign/AFR",
}

# The console areas keep their own rows in test-support/matrix_rows_*.py so
# each can be filled in without touching this file.
for _rows in (
        matrix_rows_pairing, matrix_rows_lifecycle, matrix_rows_users,
        matrix_rows_co_managers, matrix_rows_frame_data,
        matrix_rows_landing, matrix_rows_admin_frame, matrix_rows_place,
        matrix_rows_label, matrix_rows_release_policy,
        matrix_rows_update_settings, matrix_rows_feedback,
        matrix_rows_retours, matrix_rows_csv_export):
    ROUTE_POLICY.update(_rows.ROWS)
    SAMPLE_MIDDLE.update(_rows.SAMPLES)


def _template(route):
    matcher = route.matcher
    if isinstance(matcher, routes.Exact):
        return matcher.path
    return matcher.prefix + "{}" + matcher.suffix


def _route_key(route):
    return (route.method, _template(route))


def _sample_path(key):
    template = key[1]
    if "{}" not in template:
        return template
    return template.replace("{}", SAMPLE_MIDDLE[template])


def _sample_path_for(route):
    """KeyError naming the template when a templated route has no sample."""
    return _sample_path(_route_key(route))


_REAL_ROUTES = tuple(routes.ROUTES)
_REAL_KEYS = [_route_key(r) for r in _REAL_ROUTES]
_CELLS = [(key, name) for key in _REAL_KEYS for name in PRINCIPAL_NAMES]
_CELL_IDS = [
    "%s_%s_%s" % (key[0], key[1].strip("/").replace("/", "_") or "root", name)
    for key, name in _CELLS]
_SCOPED_KEYS = [key for key in _REAL_KEYS if key in DEVICE_SCOPED]
_UNSCOPED_KEYS = [key for key in _REAL_KEYS if key not in DEVICE_SCOPED]
_SCOPED_CELLS = [(key, name) for key in _SCOPED_KEYS for name in PRINCIPAL_NAMES]
_SCOPED_CELL_IDS = [
    "%s_%s_%s" % (key[0], key[1].strip("/").replace("/", "_") or "root", name)
    for key, name in _SCOPED_CELLS]

# --- completeness ------------------------------------------------------------


def test_every_route_has_a_policy_row_and_every_row_has_a_route():
    actual = set(_REAL_KEYS)
    expected = set(ROUTE_POLICY)
    missing = sorted(actual - expected)
    stale = sorted(expected - actual)
    assert not missing, (
        "routes with no expectation row, add them to ROUTE_POLICY in "
        "companion/test_access_matrix.py (and a sample middle if the path "
        "is templated): %r" % (missing,))
    assert not stale, "policy rows with no route in routes.ROUTES: %r" % (stale,)


def test_poll_now_is_not_a_route_at_any_prefix():
    assert ("POST", "/poll-now") not in set(_REAL_KEYS)
    assert routes.match("POST", "/poll-now", "") is None
    assert routes.match("POST", "/devices/d_00000000/poll-now", "") is None


def test_no_route_is_declared_twice():
    assert len(_REAL_KEYS) == len(set(_REAL_KEYS))


def test_the_device_scoped_set_is_exactly_the_hand_written_one():
    actual = {_route_key(r) for r in _REAL_ROUTES if r.device_scoped}
    assert actual == DEVICE_SCOPED
    assert DEVICE_SCOPED <= set(ROUTE_POLICY)


def test_no_public_route_resolves_under_a_device_prefix():
    for route in _REAL_ROUTES:
        if route.device_scoped:
            assert route.access.min_role != access.ANONYMOUS


def test_a_prefixed_route_never_has_less_access_than_its_base_route():
    for key in _SCOPED_KEYS:
        base = next(r for r in _REAL_ROUTES if _route_key(r) == key)
        prefixed, match = routes.match(
            key[0], "/devices/d_00000000" + _sample_path(key), "")
        assert match.device_id == "d_00000000"
        assert prefixed.access.min_role == base.access.min_role
        assert prefixed.access.min_role == _MIN_ROLE_OF_KIND[ROUTE_POLICY[key]]
        expected_arg = {
            OWNER_DEVICE: "device", OWNER_ONLY: "device-owner",
            ADMIN_DEVICE: "device"}.get(
                ROUTE_POLICY[key])
        assert prefixed.access.device_arg == expected_arg
        # The un-prefixed form names no frame: admin-only, no id.
        base_route, base_match = routes.match(key[0], _sample_path(key), "")
        assert app._effective_access(base_route, base_match) == (routes.ADMIN_ONLY, None)
        effective, captured = app._effective_access(prefixed, match)
        assert effective == prefixed.access and captured == "d_00000000"


def test_a_dummy_route_without_a_row_is_reported(monkeypatch):
    dummy = routes.Route(
        "GET", routes.Exact("/zz-new-page"), lambda h, m: None, routes.ADMIN_ONLY)
    monkeypatch.setattr(routes, "ROUTES", routes.ROUTES + (dummy,))
    keys = {_route_key(r) for r in routes.ROUTES}
    assert ("GET", "/zz-new-page") in keys - set(ROUTE_POLICY)


def test_a_console_route_without_a_row_is_reported_by_name(monkeypatch):
    dummy = routes.Route(
        "GET", routes.Exact("/zz-console-page"), lambda h, m: None, routes.ADMIN_ONLY)
    monkeypatch.setattr(routes, "ROUTES", routes.ROUTES + (dummy,))
    keys = {_route_key(r) for r in routes.ROUTES}
    assert ("GET", "/zz-console-page") in keys - set(ROUTE_POLICY)


def test_the_console_row_modules_are_merged_into_the_matrix():
    for module in (
            matrix_rows_pairing, matrix_rows_lifecycle, matrix_rows_users,
            matrix_rows_co_managers, matrix_rows_frame_data,
            matrix_rows_landing, matrix_rows_admin_frame, matrix_rows_place,
            matrix_rows_label, matrix_rows_release_policy,
            matrix_rows_update_settings, matrix_rows_feedback,
            matrix_rows_retours, matrix_rows_csv_export):
        for key, kind in module.ROWS.items():
            assert ROUTE_POLICY[key] == kind
        for template, middle in module.SAMPLES.items():
            assert SAMPLE_MIDDLE[template] == middle


def test_the_export_routes_are_the_only_api_routes_and_are_public_and_global():
    export_keys = {("GET", path) for path in (
        "/api/export/battery-history", *routes.EXPORT_EXTRA_ROUTES)}
    api_keys = {key for key in _REAL_KEYS if key[1].startswith("/api/")}
    assert api_keys == export_keys
    for export_key in export_keys:
        route = next(r for r in _REAL_ROUTES if _route_key(r) == export_key)
        assert route.access == routes.PUBLIC
        assert not route.device_scoped
        assert export_key not in DEVICE_SCOPED
        assert routes.match("GET", "/devices/d_00000000" + export_key[1], "") is None
        assert routes.match("POST", export_key[1], "") is None


def test_the_probe_family_is_not_in_the_production_table():
    assert all(not _template(r).startswith("/d/") for r in _REAL_ROUTES)


# --- pure layer --------------------------------------------------------------

_PRINCIPALS = {
    "anonymous": None,
    "owner": access.Principal(access.KIND_USER, 1, OWNER_EMAIL, "user"),
    "other": access.Principal(access.KIND_USER, 2, OTHER_EMAIL, "user"),
    "admin": access.Principal(access.KIND_USER, 3, ADMIN_EMAIL, "admin"),
    "co-manager": access.Principal(
        access.KIND_USER, 4, CO_MANAGER_EMAIL, "user"),
}
_DECISION_WORDS = {
    access.ALLOW: "allow", access.LOGIN: "login", access.NOT_FOUND: "not-found"}


_PURE_DEVICE = "d_0000beef"


def _never_owner(_device_id):
    raise AssertionError("a global route must not look up a device owner")


def _owner_one(device_id):
    return 1 if device_id == _PURE_DEVICE else None


def _co_manager_four(device_id, user_id):
    return (device_id, user_id) == (_PURE_DEVICE, 4)


def _pure_outcome(principal, method, path, owner_lookup):
    route, route_match = routes.match(method, path, "")
    route_access, captured = app._effective_access(route, route_match)
    return _DECISION_WORDS[
        access.decide(
            principal, route_access, captured, owner_lookup, _co_manager_four)]


@pytest.mark.parametrize("key,name", _CELLS, ids=_CELL_IDS)
def test_decide_matches_the_policy_table(key, name):
    scoped = key in DEVICE_SCOPED
    outcome = _pure_outcome(
        _PRINCIPALS[name], key[0], _sample_path(key),
        _never_owner if not scoped else _owner_one)
    expected = (
        UNPREFIXED_OUTCOMES[name] if scoped else OUTCOMES[ROUTE_POLICY[key]][name])
    assert outcome == expected


@pytest.mark.parametrize("key,name", _SCOPED_CELLS, ids=_SCOPED_CELL_IDS)
def test_decide_matches_the_policy_table_under_a_device_prefix(key, name):
    outcome = _pure_outcome(
        _PRINCIPALS[name], key[0], "/devices/%s%s" % (_PURE_DEVICE, _sample_path(key)),
        _owner_one)
    assert outcome == OUTCOMES[ROUTE_POLICY[key]][name]


def test_the_owner_gate_is_never_asked_about_a_foreign_or_unknown_id_as_owner():
    for device_id in ("d_00000000", "d_1111beef"):
        for key in _SCOPED_KEYS:
            if ROUTE_POLICY[key] != OWNER_DEVICE:
                continue
            for who in ("owner", "co-manager"):
                outcome = _pure_outcome(
                    _PRINCIPALS[who], key[0],
                    "/devices/%s%s" % (device_id, _sample_path(key)), _owner_one)
                assert outcome == "not-found"


def test_every_templated_route_has_a_sample_middle():
    for route in _REAL_ROUTES:
        _sample_path_for(route)


# --- HTTP layer --------------------------------------------------------------

class MatrixRig:
    def __init__(self, server, fake, fleet, cookies):
        self.server = server
        self.fake = fake
        self.fleet = fleet
        self.cookies = cookies
        self.state_dir = server.state_dir

    def request(self, method, path, cookie=None):
        if method == "GET":
            return http_request(self.server.base_url() + path, cookie=cookie)
        body = b""
        content_type = None
        if cookie:
            token = cookie.split("=", 1)[1]
            body = ("%s=%s" % (routes.CSRF_FIELD, auth.csrf_token(token))).encode("ascii")
        if cookie and "/illustration/" in path:
            body, content_type = with_csrf_part(
                cookie, *cah.encode_multipart(b"not an image"))
        return http_request(
            self.server.base_url() + path, method="POST", data=body, cookie=cookie,
            content_type=content_type, extra_headers={"Origin": self.server.base_url()})

    def conn(self):
        return fleet_db.connect(self.state_dir)

    def add_co_manager(self, device_id, user_id):
        conn = self.conn()
        try:
            fleet_db.add_co_manager(conn, device_id, user_id, self.fleet.owner_id)
        finally:
            conn.close()

    def add_user(self, email, role="user"):
        conn = self.conn()
        try:
            return fleet_db.add_user(conn, email, role)
        finally:
            conn.close()


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    state_dir = str(tmp_path_factory.mktemp("matrix") / "state")
    server = InProcessAppServer(state_dir, default_frame=False)
    fake = FakeAuth0(
        "test-client-id", "test-client-secret-placeholder",
        server.base_url() + "/callback",
        allowed_logout_urls=[server.base_url() + "/login"]).start()
    server.apply_env(auth0_env(fake, server.base_url()))
    fleet = seed_matrix_fleet(state_dir)
    cookies = {"anonymous": None}
    # The co-manager and its membership live here, not in the shared seed.
    conn = fleet_db.connect(state_dir)
    try:
        co_manager_id = fleet_db.add_user(conn, CO_MANAGER_EMAIL, "user")
        fleet_db.add_co_manager(
            conn, fleet.owner_device, co_manager_id, fleet.owner_id)
    finally:
        conn.close()
    assert co_manager_id == _PRINCIPALS["co-manager"].user_id
    for name, email in (
            ("owner", OWNER_EMAIL), ("other", OTHER_EMAIL), ("admin", ADMIN_EMAIL),
            ("co-manager", CO_MANAGER_EMAIL)):
        result = login_via_auth0(
            server, fake, sub="auth0|" + name, email=email)
        assert result.status == 200
        cookies[name] = result.session_cookie
    yield MatrixRig(server, fake, fleet, cookies)
    server.stop()
    fake.stop()


@pytest.fixture
def stubbed(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(
        routes, "ROUTES",
        stub_routes(_REAL_ROUTES, recorder) + probe_routes(recorder))
    return recorder


def _unknown_path_404(rig, cookie):
    status, _headers, body = rig.request("GET", "/no-such-page-anywhere", cookie)
    assert status == 404
    return body


@pytest.mark.parametrize("key,name", _CELLS, ids=_CELL_IDS)
def test_http_outcome_matches_the_policy_table(rig, stubbed, key, name):
    method = key[0]
    path = _sample_path(key)
    cookie = rig.cookies[name]
    expected = (
        UNPREFIXED_OUTCOMES[name] if key in DEVICE_SCOPED
        else OUTCOMES[ROUTE_POLICY[key]][name])

    status, headers, body = rig.request(method, path, cookie)

    if expected == "allow" and _admin_moves_to_account(key, name):
        assert status == 303
        assert headers["Location"] == matrix_rows_landing.ADMIN_FRAMELESS_TARGET
        assert stubbed.calls == []
    elif expected == "allow":
        assert status == 200 and body == REACHED_BODY
        assert stubbed.calls == [(method, path)]
    elif expected == "login":
        assert status == 303
        location = headers.get("Location")
        plain = "/login" if path == "/logout" else _LOGIN_ANSWER[method]
        assert location == plain or location.startswith("/login?next=")
        assert stubbed.calls == []
    elif _moves_to_own_frame(key, name):
        assert status == 303
        assert headers["Location"] == _own_frame_page(rig, name, path)
        assert stubbed.calls == []
    else:
        assert status == 404
        assert body == _unknown_path_404(rig, cookie)
        assert stubbed.calls == []


def _admin_moves_to_account(key, name):
    """An administrator with no frame of their own is sent from the personal
    pages to the account page; the matrix administrator owns none."""
    return (
        name == "admin" and key[0] == "GET"
        and (key[1] in matrix_rows_landing.FRAME_PAGE_REDIRECTS
             or key[1] in matrix_rows_landing.FRAME_LEGACY_TARGETS))


def _moves_to_own_frame(key, name):
    return (
        key[0] == "GET"
        and (key[1] in matrix_rows_landing.FRAME_PAGE_REDIRECTS
             or key[1] in matrix_rows_landing.LEGACY_PAGE_TARGETS)
        and name in ("owner", "other", "co-manager"))


def _own_frame_page(rig, name, path):
    frame = {
        "owner": rig.fleet.owner_device, "co-manager": rig.fleet.owner_device,
        "other": rig.fleet.other_device}[name]
    return "/devices/%s%s" % (frame, matrix_rows_landing.LEGACY_PAGE_TARGETS.get(path, path))


@pytest.mark.parametrize("path", matrix_rows_landing.FRAME_PAGE_REDIRECTS
                         + tuple(matrix_rows_landing.LEGACY_PAGE_TARGETS))
def test_a_user_without_a_frame_is_sent_to_the_account_page(rig, stubbed, path):
    _uid, cookie = _user_with_session(rig, "frameless-%s@example.test" % (path.strip("/") or "home"))
    status, headers, _body = rig.request("GET", path, cookie)
    assert status == 303 and headers["Location"] == "/account"
    assert stubbed.calls == []


@pytest.mark.parametrize("path", matrix_rows_landing.FRAME_PAGE_REDIRECTS)
def test_an_anonymous_unprefixed_frame_page_goes_to_login(rig, stubbed, path):
    status, headers, _b = rig.request("GET", path, None)
    assert status == 303 and headers["Location"].startswith("/login")


@pytest.mark.parametrize("name", matrix_rows_landing.SIGNED_IN_LOGIN_ROLES)
def test_login_while_signed_in_goes_to_the_role_landing(rig, name):
    status, headers, _b = rig.request("GET", "/login", rig.cookies[name])
    expected = "/fleet" if name == "admin" else _own_frame_page(rig, name, "/")
    assert status == 303 and headers["Location"] == expected


@pytest.mark.parametrize("name", ("owner", "other", "co-manager"))
def test_a_foreign_frame_path_stays_404_for_a_user(rig, stubbed, name):
    foreign = (
        rig.fleet.other_device if name != "other" else rig.fleet.owner_device)
    cookie = rig.cookies[name]
    status, _h, body = rig.request(
        "GET", "/devices/%s/display" % foreign, cookie)
    assert status == 404 and body == _unknown_path_404(rig, cookie)
    assert stubbed.calls == []


@pytest.mark.parametrize("name", ("owner", "other", "admin", "co-manager"))
def test_posting_to_poll_now_is_a_404_and_runs_no_cycle(rig, monkeypatch, name):
    import server.poll_cycle as poll_cycle
    calls = []
    monkeypatch.setattr(poll_cycle, "run_once", lambda **kw: calls.append(kw))
    cookie = rig.cookies[name]
    unknown = _unknown_path_404(rig, cookie)

    for path in (
            "/poll-now",
            "/devices/%s/poll-now" % rig.fleet.owner_device,
            "/devices/d_00000000/poll-now"):
        status, _headers, body = rig.request("POST", path, cookie)
        assert status == 404, path
        assert body == unknown, path
    assert calls == []


def _scoped_path(device_id, key):
    return "/devices/" + device_id + _sample_path(key)


@pytest.mark.parametrize("key,name", _SCOPED_CELLS, ids=_SCOPED_CELL_IDS)
def test_http_outcome_under_a_device_prefix_matches_the_base_route(
        rig, stubbed, key, name):
    method = key[0]
    cookie = rig.cookies[name]
    expected = OUTCOMES[ROUTE_POLICY[key]][name]

    status, headers, body = rig.request(
        method, _scoped_path(rig.fleet.owner_device, key), cookie)

    if expected == "allow":
        assert status == 200 and body == REACHED_BODY
        assert stubbed.calls == [(method, _sample_path(key))]
    elif expected == "login":
        assert status == 303
        location = headers.get("Location")
        assert location == _LOGIN_ANSWER[method] or location.startswith("/login?next=")
        assert stubbed.calls == []
    else:
        assert status == 404
        assert body == _unknown_path_404(rig, cookie)
        assert stubbed.calls == []


@pytest.mark.parametrize("key", _SCOPED_KEYS, ids=[
    "%s_%s" % (k[0], k[1].strip("/").replace("/", "_") or "root")
    for k in _SCOPED_KEYS])
def test_an_unknown_device_id_is_404_for_a_permitted_caller_and_login_for_anonymous(
        rig, stubbed, key):
    method = key[0]
    path = _scoped_path(UNKNOWN_ID, key)
    for who in ("owner", "other", "admin", "co-manager"):
        status, _h, body = rig.request(method, path, rig.cookies[who])
        assert status == 404
        assert body == _unknown_path_404(rig, rig.cookies[who])
    status, headers, _b = rig.request(method, path, None)
    # Sign-in first: an anonymous caller never learns whether the id exists.
    assert status == 303 and headers["Location"].startswith("/login")
    known_status, known_headers, _b = rig.request(
        method, _scoped_path(rig.fleet.owner_device, key), None)
    assert known_status == 303
    assert known_headers["Location"].startswith("/login")
    assert stubbed.calls == []


@pytest.mark.parametrize("raw", MALFORMED_IDS)
@pytest.mark.parametrize("who", ["owner", "other", "admin", "co-manager"])
def test_a_malformed_device_id_under_a_prefix_is_an_identical_404(
        rig, stubbed, who, raw):
    cookie = rig.cookies[who]
    unknown = _unknown_path_404(rig, cookie)
    for method, page in (("GET", "/display"), ("POST", "/settings")):
        status, _h, body = rig.request(method, "/devices/" + raw + page, cookie)
        assert status == 404 and body == unknown
    assert stubbed.calls == []


_OWNER_DEVICE_KEYS = [
    key for key in _SCOPED_KEYS if ROUTE_POLICY[key] == OWNER_DEVICE]


@pytest.mark.parametrize("key", _OWNER_DEVICE_KEYS, ids=[
    "%s_%s" % (k[0], k[1].strip("/").replace("/", "_") or "root")
    for k in _OWNER_DEVICE_KEYS])
def test_a_co_manager_gets_not_found_on_a_frame_they_do_not_co_manage(
        rig, stubbed, key):
    cookie = rig.cookies["co-manager"]
    unknown = _unknown_path_404(rig, cookie)
    status, _h, body = rig.request(
        key[0], _scoped_path(rig.fleet.other_device, key), cookie)
    assert status == 404 and body == unknown
    assert stubbed.calls == []


_ADMIN_ONLY_DEVICE_KEYS = [
    key for key in _SCOPED_KEYS
    if ROUTE_POLICY[key] in (ADMIN_ONLY, ADMIN_DEVICE)]
_REFUSED_KEYS = _ADMIN_ONLY_DEVICE_KEYS


def test_the_device_update_and_led_routes_stay_admin_only_in_both_forms():
    assert {key[1] for key in _ADMIN_ONLY_DEVICE_KEYS} == {
        "/quick/led"} | {key[1] for key in matrix_rows_admin_frame.ROWS}
    for path in ("/update", "/update/install", "/update/cancel",
                 "/runway-image/{}.png"):
        assert any(key[1] == path and ROUTE_POLICY[key] == ADMIN_ONLY
                   for key in _REAL_KEYS)


@pytest.mark.parametrize("key", _REFUSED_KEYS, ids=[
    "%s_%s" % (k[0], k[1].strip("/").replace("/", "_") or "root")
    for k in _REFUSED_KEYS])
def test_an_admin_only_device_route_refuses_its_owner_in_both_forms(
        rig, stubbed, key):
    cookie = rig.cookies["owner"]
    unknown = _unknown_path_404(rig, cookie)
    for path in (_sample_path(key), _scoped_path(rig.fleet.owner_device, key)):
        status, _h, body = rig.request(key[0], path, cookie)
        assert status == 404 and body == unknown
    assert stubbed.calls == []


_PREFIX_REFUSING_KEYS = list(_UNSCOPED_KEYS)


@pytest.mark.parametrize("key", _PREFIX_REFUSING_KEYS, ids=[
    "%s_%s" % (k[0], k[1].strip("/").replace("/", "_") or "root")
    for k in _PREFIX_REFUSING_KEYS])
def test_a_global_route_is_not_reachable_under_a_device_prefix(rig, stubbed, key):
    method = key[0]
    path = _scoped_path(rig.fleet.owner_device, key)
    for who in ("anonymous", "admin"):
        cookie = rig.cookies[who]
        status, headers, body = rig.request(method, path, cookie)
        if who == "anonymous":
            assert status == 404 and body == _unknown_path_404(rig, None)
        else:
            assert status == 404 and body == _unknown_path_404(rig, cookie)
    assert stubbed.calls == []


def test_a_user_404_shows_no_health_dot_and_no_admin_navigation(rig, stubbed):
    user_body = _unknown_path_404(rig, rig.cookies["owner"]).decode("utf-8")
    admin_body = _unknown_path_404(rig, rig.cookies["admin"]).decode("utf-8")
    assert 'href="/fleet"' in admin_body
    for marker in ('href="/fleet"', 'href="/display"', 'href="/airlines"'):
        assert marker not in user_body


# --- device-scoped probe family ---------------------------------------------


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_probe_owner_reaches_own_device_only(rig, stubbed, method):
    own = probe_path(rig.fleet.owner_device)
    status, _h, body = rig.request(method, own, rig.cookies["owner"])
    assert (status, body) == (200, REACHED_BODY)
    assert stubbed.calls == [(method, own)]

    stubbed.clear()
    foreign = probe_path(rig.fleet.other_device)
    status, _h, foreign_body = rig.request(method, foreign, rig.cookies["owner"])
    assert status == 404
    status, _h, unknown_body = rig.request(
        method, probe_path(UNKNOWN_ID), rig.cookies["owner"])
    assert status == 404
    assert foreign_body == unknown_body == _unknown_path_404(rig, rig.cookies["owner"])
    assert stubbed.calls == []


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_probe_other_user_cannot_reach_a_foreign_device(rig, stubbed, method):
    status, _h, body = rig.request(
        method, probe_path(rig.fleet.owner_device), rig.cookies["other"])
    assert status == 404
    assert body == _unknown_path_404(rig, rig.cookies["other"])
    assert stubbed.calls == []
    status, _h, _b = rig.request(
        method, probe_path(rig.fleet.other_device), rig.cookies["other"])
    assert status == 200


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("who", ["admin"])
def test_probe_admin_reaches_existing_devices_but_not_unknown_ones(
        rig, stubbed, method, who):
    for device_id in (rig.fleet.owner_device, rig.fleet.other_device):
        status, _h, body = rig.request(method, probe_path(device_id), rig.cookies[who])
        assert (status, body) == (200, REACHED_BODY)
    stubbed.clear()
    status, _h, body = rig.request(method, probe_path(UNKNOWN_ID), rig.cookies[who])
    assert status == 404
    assert body == _unknown_path_404(rig, rig.cookies[who])
    assert stubbed.calls == []


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("who", ["owner", "admin"])
@pytest.mark.parametrize("raw", MALFORMED_IDS)
def test_probe_malformed_ids_are_an_identical_404(rig, stubbed, method, who, raw):
    path = "/d/" + raw + "/_probe"
    status, _h, body = rig.request(method, path, rig.cookies[who])
    assert status == 404
    assert body == _unknown_path_404(rig, rig.cookies[who])
    assert stubbed.calls == []
    # the server keeps answering after a hostile id
    assert rig.request("GET", "/account", rig.cookies[who])[0] == 200


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_probe_anonymous_is_sent_to_login(rig, stubbed, method):
    status, headers, _b = rig.request(
        method, probe_path(rig.fleet.owner_device), None)
    assert status == 303
    assert headers["Location"].startswith("/login")
    assert stubbed.calls == []


# --- session state is re-read on every request -------------------------------

_SESSION_PATH = "/account"


def _expect_signed_in(rig, cookie):
    assert rig.request("GET", _SESSION_PATH, cookie)[0] == 200


def _expect_signed_out(rig, cookie):
    status, headers, _b = rig.request("GET", _SESSION_PATH, cookie)
    assert status == 303 and headers["Location"].startswith("/login")


def _user_with_session(rig, email, role="user"):
    user_id = rig.add_user(email, role)
    cookie = session_cookie_for(
        rig.state_dir, fleet_sessions.PRINCIPAL_USER, user_id, int(time.time()))
    return user_id, cookie


def test_a_disabled_user_is_refused_on_the_next_request(rig, stubbed):
    _uid, cookie = _user_with_session(rig, "disabled@example.test")
    _expect_signed_in(rig, cookie)
    conn = rig.conn()
    try:
        assert fleet_db.set_user_disabled(conn, "disabled@example.test", True)
    finally:
        conn.close()
    _expect_signed_out(rig, cookie)


def test_a_session_of_a_deleted_user_is_refused(rig, stubbed):
    uid, cookie = _user_with_session(rig, "deleted@example.test")
    _expect_signed_in(rig, cookie)
    conn = rig.conn()
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("DELETE FROM users WHERE id = ?", (uid,))
    finally:
        conn.close()
    _expect_signed_out(rig, cookie)


def test_an_expired_session_is_refused(rig, stubbed):
    uid = rig.add_user("expired@example.test")
    long_ago = int(time.time()) - 31 * 86400
    cookie = session_cookie_for(
        rig.state_dir, fleet_sessions.PRINCIPAL_USER, uid, long_ago)
    _expect_signed_out(rig, cookie)


def test_the_database_refuses_to_store_a_legacy_session(rig):
    def stored():
        conn = rig.conn()
        try:
            return conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        finally:
            conn.close()

    before = stored()
    with pytest.raises(sqlite3.IntegrityError):
        session_cookie_for(rig.state_dir, "legacy-admin", None, int(time.time()))
    assert stored() == before


@pytest.mark.parametrize("retired_flag", [None, "0", "1"])
def test_a_legacy_session_is_refused_whatever_the_retired_flag_says(
        rig, stubbed, retired_flag):
    cookie = plant_legacy_session_row(rig.state_dir, int(time.time()))
    rig.server.apply_env({"SKYPANE_LEGACY_PASSWORD_LOGIN": retired_flag})
    try:
        status, headers, _b = rig.request("GET", "/", cookie)
        assert status == 303 and headers["Location"].startswith("/login")
    finally:
        rig.server.apply_env({"SKYPANE_LEGACY_PASSWORD_LOGIN": None})
    # The refused row was deleted, so it cannot be revived either.
    assert rig.request("GET", "/", cookie)[0] == 303


def test_a_demoted_admin_loses_admin_pages_without_signing_in_again(rig, stubbed):
    uid, cookie = _user_with_session(rig, "demoted@example.test", role="admin")
    assert rig.request("GET", "/airlines/manage", cookie)[0] == 200
    conn = rig.conn()
    try:
        conn.execute("UPDATE users SET role = 'user' WHERE id = ?", (uid,))
    finally:
        conn.close()
    assert rig.request("GET", "/airlines/manage", cookie)[0] == 404
    assert rig.request("GET", "/account", cookie)[0] == 200
