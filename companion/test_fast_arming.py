# SPDX-License-Identifier: AGPL-3.0-only
"""A visit to a frame's own page, or an action on it, arms the frame's
reactive window (`server.fast_checkins`) for its owner, a co-manager and an
administrator; other pages, refused requests and freshness.js's automatic
refresh never arm it. Served requests against the in-process app."""
import os

import pytest

import fleet_console_support as fx
from companion import device_scope
from companion_app_server import InProcessAppServer, http_request, with_csrf
from server import fast_checkins, fleet_db

CO_EMAIL = "co-manager@example.test"
STRANGER_EMAIL = "stranger@example.test"
ARMING_PAGES = ("", "/display", "/display/special-looks", "/display/calendar",
                "/detection", "/frame-settings", "/update-settings")
QUIET_PAGES = ("/flights", "/airlines")


class Rig:
    def __init__(self, server, seed, cookies):
        self.server = server
        self.cookies = cookies
        self.device = seed.owned_id
        self.state_dir = {
            d.id: d.state_dir for d in device_scope.load_devices(server.state_dir)
        }[seed.owned_id]
        os.makedirs(self.state_dir, exist_ok=True)

    def path(self, page):
        return "/devices/%s%s" % (self.device, page)

    def get(self, who, page, headers=None):
        return http_request(
            self.server.url(self.path(page)), cookie=self.cookies[who],
            extra_headers=headers)[0]

    def post(self, who, page, form):
        cookie = self.cookies[who]
        return http_request(
            self.server.url(self.path(page)), method="POST", cookie=cookie,
            data=with_csrf(cookie, form),
            extra_headers={"Origin": self.server.base_url()})[0]

    def armed(self):
        return fast_checkins.fast_until(self.state_dir) is not None

    def disarm(self):
        try:
            os.unlink(os.path.join(self.state_dir, fast_checkins.FILENAME))
        except FileNotFoundError:
            pass


@pytest.fixture
def rig(tmp_path):
    state_dir = str(tmp_path / "state")
    server = InProcessAppServer(state_dir)
    seed = fx.seed_fleet(state_dir)
    cookies = {
        "owner": fx.user_cookie(state_dir, email=fx.OWNER_EMAIL),
        "co": fx.user_cookie(state_dir, email=CO_EMAIL),
        "stranger": fx.user_cookie(state_dir, email=STRANGER_EMAIL),
        "admin": fx.admin_cookie(state_dir),
    }
    conn = fleet_db.connect(state_dir)
    try:
        user = fleet_db.get_user_by_email(conn, CO_EMAIL)["id"]
        fleet_db.add_co_manager(conn, seed.owned_id, user, None)
    finally:
        conn.close()
    built = Rig(server, seed, cookies)
    built.disarm()
    yield built
    server.stop()


@pytest.mark.parametrize("who", ("owner", "co", "admin"))
@pytest.mark.parametrize("page", ARMING_PAGES)
def test_a_frame_page_visit_arms_the_window(rig, who, page):
    assert rig.get(who, page) in (200, 303)
    assert rig.armed()


@pytest.mark.parametrize("page", QUIET_PAGES)
def test_pages_about_other_things_never_arm_it(rig, page):
    assert rig.get("owner", page) == 200
    assert not rig.armed()


def test_the_automatic_refresh_never_arms_it(rig):
    assert rig.get("owner", "/display", {"X-Requested-With": "freshness"}) in (200, 304)
    assert not rig.armed()


def test_a_prefetch_arms_it_because_the_tap_is_served_from_the_cache(rig):
    assert rig.get("owner", "/display", {"X-Requested-With": "prefetch"}) == 200
    assert rig.armed()


def test_a_stranger_never_arms_it(rig):
    assert rig.get("stranger", "/display") == 404
    assert rig.post("stranger", "/quick/display", {"state": "off"}) == 404
    assert not rig.armed()


@pytest.mark.parametrize("who", ("owner", "co"))
def test_an_action_arms_it(rig, who):
    assert rig.post(who, "/quick/display", {"state": "off", "return_to": "/home"}) == 303
    assert rig.armed()


def test_an_action_about_people_never_arms_it(rig):
    rig.post("owner", "/co-managers/add", {"email": "someone@example.test"})
    assert not rig.armed()
