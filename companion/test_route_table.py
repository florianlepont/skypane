# SPDX-License-Identifier: AGPL-3.0-only
"""Table-driven auth coverage for `companion/routes.py`'s ROUTES table:
every route not explicitly public is proven, by enumerating the real
table against a real running server, to answer an unauthenticated
request exactly as the pre-refactor baseline recorded.

Runtime objects and real HTTP only - never `companion/app.py`'s or
`companion/routes.py`'s source text (companion/test_suite_guards.py's
behaviour-over-source rule).
"""
import pytest

from companion import routes, static_files
from companion_app_server import http_request
import companion_render_snapshot

# One concrete sample middle per PrefixSuffix matcher in ROUTES, chosen to
# equal the exact sample companion_render_snapshot.py itself already used
# to build the committed baseline - so a fresh request built from the
# matcher's own constants lands on the identical baseline key.
_SAMPLE_MIDDLE = {
    routes.PrefixSuffix(routes.GALLERY_ROUTE_PREFIX, ""): "sample.png",
    routes.PrefixSuffix(routes.RUNWAY_IMAGE_ROUTE_PREFIX, ".png"): "09",
    routes.PrefixSuffix(routes.ILLUSTRATION_IMAGE_ROUTE_PREFIX, ".png"): "air-france",
    routes.PrefixSuffix(routes.THEME_PREVIEW_ROUTE_PREFIX, ".png"): "midnight",
    routes.PrefixSuffix(routes.FRAME_PREVIEW_ROUTE_PREFIX, ".png"): "white",
    routes.PrefixSuffix(
        routes.airlines_page.MANUAL_DELETE_ROUTE_PREFIX,
        routes.airlines_page.MANUAL_DELETE_ROUTE_SUFFIX): "RYR",
    routes.PrefixSuffix(routes.RULES_DELETE_ROUTE_PREFIX, routes.RULES_DELETE_ROUTE_SUFFIX):
        "callsign/AFR",
    routes.PrefixSuffix("/fleet/frames/", "/retire"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/reset-settings"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/delete-history"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/reactivate"): "p_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/reassign"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/label"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/calibration-save"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/calibration-clear"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/calibration-start"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/calibration-finish"): "d_00000000",
    routes.PrefixSuffix("/fleet/frames/", "/profile"): "d_00000000",
    routes.PrefixSuffix("/fleet/pair/", ""): "p_00000000",
    routes.PrefixSuffix("/fleet/prepare/files/", ".bin"): "0" * 64,
    routes.PrefixSuffix("/fleet/prepare/status/", ""): "00000000-0000-4000-8000-000000000000",
    routes.PrefixSuffix("/fleet/prepare/label/", ""): "00000000-0000-4000-8000-000000000000",
    routes.PrefixSuffix("/fleet/prepare/calibration/", ""): "00000000-0000-4000-8000-000000000000",
    routes.PrefixSuffix("/users/", "/role"): "1",
    routes.PrefixSuffix("/users/", "/disable"): "1",
    routes.PrefixSuffix("/users/", "/enable"): "1",
    routes.PrefixSuffix("/users/", "/unlink"): "1",
    routes.PrefixSuffix("/users/", "/delete"): "1",
    routes.PrefixSuffix("/c/", ""): "ABCD2345",
    routes.PrefixSuffix("/console/feedback/", "/done"): "1",
    routes.PrefixSuffix("/console/feedback/", "/unread"): "1",
    routes.PrefixSuffix("/console/feedback/", "/reopen"): "1",
    routes.PrefixSuffix("/console/feedback/", ""): "1",
}


def _sample_path(matcher):
    """Exact -> the path itself. PrefixSuffix -> prefix + the matcher's own
    sample middle (above) + suffix - byte for byte the same slice
    arithmetic `routes.match()` would recover the middle from.
    """
    if isinstance(matcher, routes.Exact):
        return matcher.path
    return matcher.prefix + _SAMPLE_MIDDLE[matcher] + matcher.suffix


def _matcher_matches(matcher, path):
    if isinstance(matcher, routes.Exact):
        return path == matcher.path
    return path.startswith(matcher.prefix) and path.endswith(matcher.suffix)


def _all_matches(method, path):
    return [r for r in routes.ROUTES if r.method == method and _matcher_matches(r.matcher, path)]


# The routes this test expects to be gated, built from the FIXED public
# exemption set (LOGIN_ROUTE + STATIC_ROUTES) rather than from each
# route's own `access` field - so a route whose access is wrongly
# loosened to PUBLIC stays in this worklist and its real,
# observed HTTP response (not the table's own bookkeeping) is what the
# assertion below checks.
_PUBLIC_EXEMPTIONS = {
    ("GET", routes.Exact(routes.LOGIN_ROUTE)),
    ("GET", routes.Exact("/login/auth0")),
    ("GET", routes.Exact("/callback")),
    ("GET", routes.Exact(routes.CREDITS_ROUTE)),
    ("GET", routes.Exact("/frame-data")),
    ("GET", routes.Exact("/welcome")),
    ("GET", routes.Exact("/welcome/address")),
    ("POST", routes.Exact("/welcome/address")),
    ("GET", routes.Exact("/welcome/code")),
    ("POST", routes.Exact("/welcome/code")),
    ("POST", routes.Exact("/welcome/code/resend")),
    ("GET", routes.Exact("/welcome/signin")),
    ("GET", routes.PrefixSuffix("/c/", "")),
    ("GET", routes.Exact("/account/deleted")),
    ("GET", routes.Exact("/account/password/done")),
    ("GET", routes.Exact("/api/export/battery-history")),
}
_PUBLIC_EXEMPTIONS |= {("GET", routes.Exact(route)) for route in routes.EXPORT_EXTRA_ROUTES}
_PUBLIC_EXEMPTIONS |= {("GET", routes.Exact(route)) for route in static_files.STATIC_ROUTES}

_GATED_ROUTES = [r for r in routes.ROUTES if (r.method, r.matcher) not in _PUBLIC_EXEMPTIONS]
_GATED_ROUTE_IDS = [
    "%s_%s" % (r.method, _sample_path(r.matcher).strip("/").replace("/", "_"))
    for r in _GATED_ROUTES
]


def test_public_routes_are_exactly_login_and_static_assets():
    """The only routes with a PUBLIC access are GET /login, the
    GET sign-in start and callback, the credits page, the frame-data disclosure, the welcome link from a
    frame and its short form /c/<code> (which check their own code), the bearer-token exports (which
    authenticate themselves), and one GET per companion/static_files.py STATIC_ROUTES entry - nothing
    else in the table ever grants pre-session access.
    """
    actual = {(r.method, r.matcher) for r in routes.ROUTES if r.access.min_role == routes.ANONYMOUS}
    expected = {
        ("GET", routes.Exact(routes.LOGIN_ROUTE)),
        ("GET", routes.Exact("/login/auth0")),
        ("GET", routes.Exact("/callback")),
        ("GET", routes.Exact(routes.CREDITS_ROUTE)),
        ("GET", routes.Exact("/frame-data")),
        ("GET", routes.Exact("/welcome")),
        ("GET", routes.Exact("/welcome/address")),
        ("POST", routes.Exact("/welcome/address")),
        ("GET", routes.Exact("/welcome/code")),
        ("POST", routes.Exact("/welcome/code")),
        ("POST", routes.Exact("/welcome/code/resend")),
        ("GET", routes.Exact("/welcome/signin")),
        ("GET", routes.PrefixSuffix("/c/", "")),
        ("GET", routes.Exact("/account/deleted")),
        ("GET", routes.Exact("/account/password/done")),
        ("GET", routes.Exact("/api/export/battery-history")),
    }
    expected |= {("GET", routes.Exact(route)) for route in routes.EXPORT_EXTRA_ROUTES}
    expected |= {("GET", routes.Exact(route)) for route in static_files.STATIC_ROUTES}
    assert actual == expected


def test_no_post_route_exists_for_login():
    assert not _all_matches("POST", routes.LOGIN_ROUTE)


_PAIR_FRAME_ROUTES = {
    ("GET", routes.Exact("/pair-frame")),
    ("POST", routes.Exact("/pair-frame")),
}

_WIZARD_ROUTES = {
    ("GET", routes.Exact("/start")),
    ("GET", routes.Exact("/start/address")),
    ("GET", routes.Exact("/start/name")),
    ("POST", routes.Exact("/start/name")),
    ("GET", routes.Exact("/start/frame-name")),
    ("POST", routes.Exact("/start/frame-name")),
    ("GET", routes.Exact("/start/style")),
    ("POST", routes.Exact("/start/style")),
    ("GET", routes.Exact("/start/colour")),
    ("POST", routes.Exact("/start/colour")),
    ("GET", routes.Exact("/start/ready")),
    ("POST", routes.Exact("/start/ready")),
    ("GET", routes.Exact("/start/place")),
    ("POST", routes.Exact("/start/place")),
    ("GET", routes.Exact("/start/place/near")),
    ("GET", routes.Exact("/start/place/radius")),
    ("GET", routes.Exact("/start/place/airport")),
    ("GET", routes.Exact("/start/place/runway")),
}


def test_signed_in_routes_are_account_its_name_the_preference_logout_and_session_check_posts():
    actual = {(r.method, r.matcher) for r in routes.ROUTES if r.access == routes.SIGNED_IN}
    assert actual == {
        ("GET", routes.Exact("/account")),
        ("POST", routes.Exact(routes.THEME_ROUTE)),
        ("POST", routes.Exact(routes.LANG_ROUTE)),
        ("POST", routes.Exact(routes.LOGOUT_ROUTE)),
        ("POST", routes.Exact(routes.SESSION_CHECK_ROUTE)),
        ("POST", routes.Exact("/account/name")),
        ("POST", routes.Exact("/account/delete")),
        ("POST", routes.Exact("/account/password")),
        ("POST", routes.Exact("/account/address")),
        ("GET", routes.Exact("/welcome/claim")),
    } | _PAIR_FRAME_ROUTES | _WIZARD_ROUTES


def test_every_other_route_is_admin_only_or_an_owner_device_route():
    handwritten_non_admin = _PUBLIC_EXEMPTIONS | {
        ("GET", routes.Exact("/account")),
        ("POST", routes.Exact(routes.THEME_ROUTE)),
        ("POST", routes.Exact(routes.LANG_ROUTE)),
        ("POST", routes.Exact(routes.LOGOUT_ROUTE)),
        ("POST", routes.Exact(routes.SESSION_CHECK_ROUTE)),
        ("POST", routes.Exact("/account/name")),
        ("POST", routes.Exact("/account/delete")),
        ("POST", routes.Exact("/account/password")),
        ("POST", routes.Exact("/account/address")),
        ("GET", routes.Exact("/welcome/claim")),
    } | _PAIR_FRAME_ROUTES | _WIZARD_ROUTES
    for r in routes.ROUTES:
        if (r.method, r.matcher) in handwritten_non_admin:
            continue
        if r.access == routes.OWNER_DEVICE:
            # The ownership gate reads the device id from the URL prefix, so
            # such a route must resolve under one.
            assert r.device_scoped, "%s %r" % (r.method, r.matcher)
            continue
        if r.access in (routes.OWNER_ONLY_DEVICE, routes.ADMIN_DEVICE):
            assert r.device_scoped, "%s %r" % (r.method, r.matcher)
            continue
        assert r.access == routes.ADMIN_ONLY, (
            "%s %r is not admin-only" % (r.method, r.matcher))


def test_owner_device_routes_are_exactly_the_user_reachable_frame_routes():
    owner = {
        (r.method, r.matcher) for r in routes.ROUTES
        if r.access == routes.OWNER_DEVICE}
    admin_device_only = {
        (r.method, r.matcher) for r in routes.ROUTES
        if r.device_scoped and r.access == routes.ADMIN_ONLY}
    assert admin_device_only == {
        ("POST", routes.Exact(routes.QUICK_LED_ROUTE)),
    }
    assert len(owner) == 37
    admin_device = {
        (r.method, r.matcher) for r in routes.ROUTES
        if r.access == routes.ADMIN_DEVICE}
    assert admin_device == {
        ("GET", routes.Exact(routes.MANAGE_ROUTE)),
        ("POST", routes.Exact(routes.airlines_page.RESOLVE_ROUTE)),
        ("POST", routes.Exact(routes.airlines_page.RENAME_ROUTE)),
        ("POST", routes.Exact(routes.airlines_page.RENAME_MANUAL_ROUTE)),
        ("POST", routes.Exact(routes.airlines_page.RENAME_RESET_ROUTE)),
        ("POST", routes.Exact(routes.airlines_page.ARTWORK_DELETE_ROUTE)),
        ("POST", routes.Exact(routes.airlines_page.DEFAULT_TYPE_ROUTE)),
        ("POST", routes.Exact(routes.airlines_page.AIRLINE_SUGGEST_ROUTE)),
        ("POST", routes.Exact(routes.airlines_page.AIRLINE_SUGGEST_REJECT_ROUTE)),
        ("POST", routes.PrefixSuffix(
            routes.airlines_page.MANUAL_DELETE_ROUTE_PREFIX,
            routes.airlines_page.MANUAL_DELETE_ROUTE_SUFFIX)),
        ("POST", routes.PrefixSuffix(routes.ILLUSTRATION_IMAGE_ROUTE_PREFIX, ".png")),
    }
    owner_only = {
        (r.method, r.matcher) for r in routes.ROUTES
        if r.access == routes.OWNER_ONLY_DEVICE}
    assert owner_only == {
        ("POST", routes.Exact("/co-managers/add")),
        ("POST", routes.Exact("/co-managers/remove")),
        ("POST", routes.Exact("/frame/remove")),
        ("GET", routes.Exact("/frame/name")),
        ("POST", routes.Exact("/frame/name")),
    }


@pytest.mark.parametrize("bad_access", [True, False, None, "admin", ("admin", None)])
def test_a_route_without_a_valid_access_cannot_be_constructed(bad_access):
    with pytest.raises(TypeError):
        routes.Route("GET", routes.Exact("/x"), lambda h, m: None, bad_access)


def test_a_route_with_a_missing_access_field_cannot_be_constructed():
    with pytest.raises(TypeError):
        routes.Route("GET", routes.Exact("/x"), lambda h, m: None)


def test_an_access_with_an_unknown_min_role_is_refused():
    with pytest.raises(TypeError):
        routes.Route(
            "GET", routes.Exact("/x"), lambda h, m: None, routes.Access("root", None))


@pytest.fixture(scope="module")
def route_table_server(module_app_server_factory):
    """A read-only-shared server: every gated route below is rejected by
    require_session() before its handler ever runs, so no parametrized
    case here can mutate state (same sharing rationale as
    companion/test_post_origin.py's origin_server fixture).
    """
    return module_app_server_factory()


@pytest.mark.parametrize("route", _GATED_ROUTES, ids=_GATED_ROUTE_IDS)
def test_every_gated_route_redirects_an_anonymous_request(route_table_server, route):
    """A sample path built from `route`'s own matcher, requested with no
    cookie (a POST carries an Origin header auth.post_origin_ok()
    accepts, so the assertion below exercises the session gate, not the
    origin gate), answers with the same status and Location the
    committed pre-refactor baseline recorded for that exact path - and
    that status is always a 303 to LOGIN_ROUTE, with `?next=` where
    require_session() adds one and `?expired=1` for a posted form.
    """
    path = _sample_path(route.matcher)
    baseline = companion_render_snapshot.load_baseline()["unauthenticated"]
    key = "%s %s" % (route.method, path)
    expected = baseline[key]

    if route.method == "GET":
        status, headers, _body = http_request(route_table_server.base_url() + path)
    else:
        status, headers, _body = http_request(
            route_table_server.base_url() + path, method="POST", data=b"",
            extra_headers={"Origin": route_table_server.base_url()})

    assert status == expected["status"] == 303, (
        "%s: expected the committed baseline's 303, got %d" % (key, status))
    location = headers.get("Location")
    assert location == expected["location"], (
        "%s: Location %r does not match the committed baseline's %r"
        % (key, location, expected["location"]))
    # A posted form is also told that unsaved changes were not kept; signing out is not.
    plain = (routes.LOGIN_ROUTE + "?expired=1"
             if route.method == "POST" and path != routes.LOGOUT_ROUTE else routes.LOGIN_ROUTE)
    assert location == plain or location.startswith(routes.LOGIN_ROUTE + "?next="), (
        "%s: expected a redirect to LOGIN_ROUTE, got %r" % (key, location))


# Routes the committed baseline still records but the app no longer serves.
_REMOVED_ROUTES = frozenset({
    "GET /locations", "POST /locations/add", "POST /locations/1/edit",
    "POST /locations/1/delete"})


def test_every_baseline_route_is_in_the_table():
    """Every 'METHOD path' the committed baseline's unauthenticated map
    records is matched by exactly one ROUTES entry - except the
    baseline's own deliberate not-a-route sample (a 404 with no
    Location), which instead proves routes.match()'s own "no match"
    fallback still 404s. No route is silently dropped, and none is
    declared twice.
    """
    baseline = companion_render_snapshot.load_baseline()["unauthenticated"]
    for key, expected in baseline.items():
        method, path = key.split(" ", 1)
        matches = _all_matches(method, path)
        if key in _REMOVED_ROUTES:
            assert not matches, "%r was removed but still matches a ROUTES entry" % (key,)
            continue
        if not matches:
            assert expected["status"] == 404 and expected["location"] is None, (
                "baseline route %r matched no ROUTES entry and is not the "
                "deliberate not-found sample" % (key,))
            continue
        assert len(matches) == 1, (
            "baseline route %r matched more than one ROUTES entry: %r" % (key, matches))


def test_every_handler_resolves():
    for route in routes.ROUTES:
        assert callable(route.handler), (
            "%s %r has a non-callable handler" % (route.method, route.matcher))
