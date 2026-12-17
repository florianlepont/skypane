# SPDX-License-Identifier: AGPL-3.0-only
"""Owner-aware device scope: a user's device list, URL prefix, selector and
post-POST redirect are confined to the frames they own, and every frame
is only ever reached through its real id. Admin behaviour is unchanged.
"""
import hashlib
import sqlite3

import pytest

from access_matrix_support import (
    ADMIN_EMAIL, OTHER_EMAIL, OWNER_EMAIL, seed_matrix_fleet)
from companion import access, app, device_dispatch, device_scope, frame_menu, prefs
from companion_app_server import http_request, with_csrf
from server import fleet_db, fleet_sessions, hardware



@pytest.fixture(autouse=True)
def _reset_scope():
    yield
    device_scope.set_request_scope(None, ())
    prefs.set_request_principal(None)


@pytest.fixture
def fleet(tmp_path):
    (tmp_path / "state").mkdir()
    state_dir = str(tmp_path / "state")
    seeded = seed_matrix_fleet(state_dir)
    return state_dir, seeded


def _principal(seeded, who):
    return {
        "owner": access.Principal(access.KIND_USER, seeded.owner_id, OWNER_EMAIL, "user"),
        "other": access.Principal(access.KIND_USER, seeded.other_id, OTHER_EMAIL, "user"),
        "admin": access.Principal(access.KIND_USER, seeded.admin_id, ADMIN_EMAIL, "admin"),
    }[who]


def _enter(role, devices, current):
    prefs.set_request_principal(role, role)
    device_scope.set_request_scope(current, devices)


def test_device_gains_a_defaulted_owner_field_and_load_devices_fills_it(fleet):
    state_dir, seeded = fleet
    legacy = device_scope.Device("d_00000001", "n", "t", "devices/x", "/x")
    assert legacy.owner_user_id is None
    owners = {d.id: d.owner_user_id for d in device_scope.load_devices(state_dir)}
    assert owners[seeded.owner_device] == seeded.owner_id
    assert owners[seeded.other_device] == seeded.other_id
    assert set(owners) == {seeded.owner_device, seeded.other_device}


def test_an_admin_sees_every_device_by_name(fleet):
    state_dir, seeded = fleet
    devices = device_scope.load_devices_for(state_dir, _principal(seeded, "admin"))
    assert {d.id for d in devices} == {seeded.owner_device, seeded.other_device}
    assert [(d.name, d.id) for d in devices] == sorted((d.name, d.id) for d in devices)
    assert devices == device_scope.load_devices(state_dir)


def test_a_user_sees_only_their_own_frames(fleet):
    state_dir, seeded = fleet
    devices = device_scope.load_devices_for(state_dir, _principal(seeded, "owner"))
    assert [d.id for d in devices] == [seeded.owner_device]


def _co_manager(state_dir, device_id, email="co@example.test"):
    conn = fleet_db.connect(state_dir)
    try:
        user_id = fleet_db.add_user(conn, email, "user")
        fleet_db.add_co_manager(conn, device_id, user_id, None)
    finally:
        conn.close()
    return access.Principal(access.KIND_USER, user_id, email, "user")


def test_a_user_sees_owned_and_co_managed_frames_in_name_order(fleet):
    state_dir, seeded = fleet
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.add_device(
            conn, "aa:bb:cc:dd:ee:03", "d" * 64, hardware.LEGACY_KEY,
            seeded.owner_id, name="Attic", state_path="auto")
        own = fleet_db.add_device(
            conn, "aa:bb:cc:dd:ee:04", "e" * 64, hardware.LEGACY_KEY,
            seeded.admin_id, name="Zed", state_path="auto")
    finally:
        conn.close()
    principal = _co_manager(state_dir, seeded.owner_device)
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.add_co_manager(conn, own, principal.user_id, None)
    finally:
        conn.close()
    devices = device_scope.load_devices_for(state_dir, principal)
    assert [d.id for d in devices] == sorted(
        [seeded.owner_device, own], key=lambda i: (
            {d.id: d.name for d in device_scope.load_devices(state_dir)}[i], i))
    assert seeded.other_device not in [d.id for d in devices]


def test_a_user_who_owns_nothing_sees_exactly_the_co_managed_frame(fleet):
    state_dir, seeded = fleet
    principal = _co_manager(state_dir, seeded.other_device)
    devices = device_scope.load_devices_for(state_dir, principal)
    assert [d.id for d in devices] == [seeded.other_device]
    assert devices[0].owner_user_id == seeded.other_id


def test_a_co_managed_frame_is_not_added_to_the_admin_or_unscoped_list(fleet):
    state_dir, seeded = fleet
    _co_manager(state_dir, seeded.other_device)
    assert (device_scope.load_devices_for(state_dir, None)
            == device_scope.load_devices(state_dir))
    admin = device_scope.load_devices_for(state_dir, _principal(seeded, "admin"))
    assert admin == device_scope.load_devices(state_dir)


def test_a_schema_3_database_still_lists_owned_frames(fleet):
    state_dir, seeded = fleet
    conn = fleet_db.connect(state_dir)
    try:
        conn.execute("DROP TRIGGER IF EXISTS devices_owner_not_co_manager")
        conn.execute("DROP TABLE device_co_managers")
        conn.commit()
    finally:
        conn.close()
    devices = device_scope.load_devices_for(state_dir, _principal(seeded, "owner"))
    assert [d.id for d in devices] == [seeded.owner_device]


def test_a_failing_co_manager_query_keeps_owned_frames(fleet, monkeypatch):
    state_dir, seeded = fleet

    def boom(conn, user_id):
        raise sqlite3.OperationalError("no such table")
    monkeypatch.setattr(fleet_db, "co_managed_device_ids", boom)
    devices = device_scope.load_devices_for(state_dir, _principal(seeded, "owner"))
    assert [d.id for d in devices] == [seeded.owner_device]


def test_removing_the_membership_removes_the_frame_from_the_list(fleet):
    state_dir, seeded = fleet
    principal = _co_manager(state_dir, seeded.other_device)
    assert device_scope.load_devices_for(state_dir, principal)
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.remove_co_manager(conn, seeded.other_device, principal.user_id)
    finally:
        conn.close()
    assert device_scope.load_devices_for(state_dir, principal) == []


def test_a_user_with_no_frame_gets_an_empty_list(fleet):
    state_dir, _seeded = fleet
    conn = fleet_db.connect(state_dir)
    try:
        lonely = fleet_db.add_user(conn, "lonely@example.test", "user")
    finally:
        conn.close()
    principal = access.Principal(access.KIND_USER, lonely, "lonely@example.test", "user")
    assert device_scope.load_devices_for(state_dir, principal) == []


def test_no_principal_keeps_the_previous_list(fleet):
    state_dir, _seeded = fleet
    assert device_scope.load_devices_for(state_dir, None) == device_scope.load_devices(state_dir)


def test_a_user_gets_real_id_urls_for_their_frame(fleet):
    state_dir, seeded = fleet
    frame_id = seeded.owner_device
    devices = device_scope.load_devices_for(state_dir, _principal(seeded, "owner"))
    frame = next(d for d in devices if d.id == frame_id)

    _enter("user", devices, frame)
    assert device_scope.current_prefix() == "/devices/" + frame_id
    assert device_scope.scoped("/display") == "/devices/%s/display" % frame_id
    assert device_scope.target_path("/flights", frame) == "/devices/%s/flights" % frame_id


def test_the_switcher_links_always_carry_the_frame_prefix_for_a_user(fleet):
    state_dir, seeded = fleet
    frame_id = seeded.owner_device
    # Every frame in scope, so the menu (shown from two frames) is drawn.
    devices = device_scope.load_devices(state_dir)
    _enter("user", devices, next(d for d in devices if d.id == frame_id))
    html = frame_menu.personal_menu_html("display")
    assert 'href="/devices/%s/display"' % frame_id in html
    assert 'href="/display"' not in html
    assert 'value="live"' not in html


def test_an_admin_addresses_a_frame_by_its_id(fleet):
    state_dir, seeded = fleet
    devices = device_scope.load_devices_for(state_dir, _principal(seeded, "admin"))
    frame = next(d for d in devices if d.id == seeded.owner_device)
    _enter("admin", devices, frame)
    assert device_scope.current_prefix() == "/devices/%s" % frame.id
    assert device_scope.scoped("/display") == "/devices/%s/display" % frame.id


def test_the_default_frame_is_the_first_by_name_and_a_root_without_frames_has_none(
        fleet, tmp_path):
    state_dir, _seeded = fleet
    default = device_scope.default_device(state_dir)
    assert default == device_scope.load_devices(state_dir)[0]
    empty = tmp_path / "empty"
    empty.mkdir()
    assert device_scope.default_device(str(empty)) is None


def test_switch_target_for_a_user_refuses_a_foreign_or_unknown_id(fleet):
    state_dir, seeded = fleet
    devices = device_scope.load_devices_for(state_dir, _principal(seeded, "owner"))
    _enter("user", devices, devices[0])
    for value in (seeded.other_device, "d_00000000", "live", "../x"):
        assert device_scope.switch_target(
            "/display", "device=" + value, devices) == device_scope.SWITCH_UNKNOWN
    assert device_scope.switch_target(
        "/display", "device=" + seeded.owner_device, devices
    ) == "/devices/%s/display" % seeded.owner_device


class _Handler(device_dispatch.DeviceDispatchMixin):
    def __init__(self, principal, referer):
        self._principal_value = principal
        self.headers = {"Referer": referer}

    def _safe_principal(self):
        return self._principal_value


def _referring(seeded, who, referer, state_dir, any_device=False):
    principal = _principal(seeded, who)
    devices = device_scope.load_devices_for(state_dir, principal)
    prefs.set_request_principal(principal.role, principal.role)
    device_scope.set_request_scope(devices[0] if devices else None, devices)
    return _Handler(principal, referer)._referring_tab(any_device=any_device)


def test_a_user_returns_to_the_owned_frame_page_they_came_from(fleet):
    state_dir, seeded = fleet
    referer = "https://x.test/devices/%s/display" % seeded.owner_device
    assert _referring(seeded, "owner", referer, state_dir) == (
        "/devices/%s/display" % seeded.owner_device)
    assert _referring(seeded, "owner", referer, state_dir, any_device=True) == (
        "/devices/%s/display" % seeded.owner_device)


@pytest.mark.parametrize("referer_path", [
    "/devices/{other}/display",
    "/devices/d_00000000/display",
    "/devices/{own}/update",
    "/devices/{own}/device",
    "/devices/{own}/../account",
    "//evil.test/devices/{own}/display",
    "/health",
    "",
])
def test_a_user_referer_that_is_foreign_or_not_a_user_page_goes_to_their_home(
        fleet, referer_path):
    state_dir, seeded = fleet
    path = referer_path.format(own=seeded.owner_device, other=seeded.other_device)
    target = _referring(seeded, "owner", "https://x.test" + path, state_dir)
    assert target == "/devices/%s/" % seeded.owner_device


def test_a_user_on_the_account_page_stays_there(fleet):
    state_dir, seeded = fleet
    assert _referring(seeded, "owner", "https://x.test/account", state_dir) == "/account"


def test_a_user_with_no_frame_goes_to_the_account_page(fleet):
    state_dir, seeded = fleet
    conn = fleet_db.connect(state_dir)
    try:
        lonely = fleet_db.add_user(conn, "lonely2@example.test", "user")
    finally:
        conn.close()
    principal = access.Principal(access.KIND_USER, lonely, "lonely2@example.test", "user")
    prefs.set_request_principal("user", "user")
    device_scope.set_request_scope(None, ())
    handler = _Handler(principal, "https://x.test/devices/%s/display" % seeded.owner_device)
    assert handler._referring_tab() == "/account"


def test_an_admin_keeps_the_previous_referring_tab_behaviour(fleet):
    state_dir, seeded = fleet
    default = device_scope.load_devices(state_dir)[0].id
    other = (set((seeded.owner_device, seeded.other_device)) - {default}).pop()
    referer = "https://x.test/devices/%s/flights" % other
    assert _referring(seeded, "admin", referer, state_dir) == (
        "/devices/%s/flights" % default)
    assert _referring(seeded, "admin", referer, state_dir, any_device=True) == (
        "/devices/%s/flights" % other)


# --- over real HTTP -------------------------------------------------------------

@pytest.fixture
def http_fleet(app_server_in_process):
    server = app_server_in_process
    seeded = seed_matrix_fleet(server.state_dir)
    cookies = {}
    conn = fleet_db.connect(server.state_dir)
    try:
        lonely = fleet_db.add_user(conn, "lonely3@example.test", "user")
        for name, user_id in (
                ("owner", seeded.owner_id), ("other", seeded.other_id),
                ("admin", seeded.admin_id), ("lonely", lonely)):
            token = "tok-" + name
            fleet_sessions.create_session(
                conn, hashlib.sha256(token.encode()).hexdigest(), user_id=user_id,
                principal="user", now=app._now())
            cookies[name] = "sp_session=" + token
    finally:
        conn.close()
    return server, seeded, cookies


def _get(server, path, cookie, raw=False):
    url = server.base_url() + path if raw else server.url(path)
    status, headers, body = http_request(url, cookie=cookie)
    return status, headers, body.decode("utf-8", "replace")


def _post(server, path, cookie, referer=None):
    extra = {"Origin": server.base_url()}
    if referer:
        extra["Referer"] = server.url(referer)
    return http_request(
        server.url(path), method="POST", cookie=cookie,
        data=with_csrf(cookie, {"theme": "dark", "lang": "fr"}),
        extra_headers=extra)


def test_an_owner_reaches_their_frame_and_nobody_else_does(http_fleet):
    server, seeded, cookies = http_fleet
    own = "/devices/%s/display" % seeded.owner_device
    foreign = "/devices/%s/display" % seeded.other_device
    assert _get(server, own, cookies["owner"])[0] == 200
    assert _get(server, own, cookies["admin"])[0] == 200
    unknown = _get(server, "/no-such-page-anywhere", cookies["other"])
    refused = _get(server, own, cookies["other"])
    assert (refused[0], refused[2]) == (unknown[0], unknown[2]) == (404, unknown[2])
    assert _get(server, own, None)[0] == 303
    assert _get(server, foreign, cookies["owner"])[0] == 404


def test_the_unprefixed_personal_pages_follow_the_frame_rule_for_every_role(http_fleet):
    server, seeded, cookies = http_fleet
    for path in ("/", "/display", "/flights", "/airlines"):
        # The administrator owns no frame here: the account page, not the
        # served frame.
        status, headers, _body = _get(server, path, cookies["admin"], raw=True)
        assert (status, headers["Location"]) == (303, "/account"), path
        status, headers, _body = _get(server, path, cookies["owner"], raw=True)
        assert status == 303, path
        assert headers["Location"] == "/devices/%s%s" % (
            seeded.owner_device, path), path
        status, headers, _body = _get(server, path, cookies["lonely"], raw=True)
        assert (status, headers["Location"]) == (303, "/account"), path
    # The Airline editor is the administrator's: a user is not sent to their own
    # frame, the page is simply not there.
    unknown = _get(server, "/no-such-page-anywhere", cookies["owner"])
    for path in ("/airlines/manage",):
        assert _get(server, path, cookies["admin"], raw=True)[0] == 200, path
        status, _headers, body = _get(server, path, cookies["owner"], raw=True)
        assert (status, body) == (unknown[0], unknown[2]) == (404, unknown[2]), path
        assert _get(server, path, cookies["lonely"], raw=True)[0] == 404, path
    # The removed Health page is the ordinary not-found page for everyone.
    for who in ("admin", "owner", "lonely"):
        assert _get(server, "/health", cookies[who])[0] == 404, who


def test_a_user_page_links_only_to_their_own_frame(http_fleet):
    server, seeded, cookies = http_fleet
    _status, _headers, body = _get(
        server, "/devices/%s/display" % seeded.owner_device, cookies["owner"])
    assert seeded.owner_device in body
    assert seeded.other_device not in body
    assert 'value="live"' not in body


def test_a_preference_post_returns_to_the_frame_page_the_user_came_from(http_fleet):
    server, seeded, cookies = http_fleet
    referer = "/devices/%s/flights" % seeded.owner_device
    status, headers, _body = _post(server, "/ui-theme", cookies["owner"], referer)
    assert status == 303
    assert headers["Location"] == referer


def test_a_user_with_no_frame_still_gets_global_routes_and_the_account_redirect(http_fleet):
    server, _seeded, cookies = http_fleet
    assert _get(server, "/account", cookies["lonely"])[0] == 200
    status, headers, _body = _post(server, "/ui-theme", cookies["lonely"], "/account")
    assert (status, headers["Location"]) == (303, "/account")
    status, headers, _body = _post(server, "/ui-lang", cookies["lonely"])
    assert (status, headers["Location"]) == (303, "/account")
