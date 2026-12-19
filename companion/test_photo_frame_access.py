# SPDX-License-Identifier: AGPL-3.0-only
"""A frame that shows photos, over real HTTP: its plane-only pages open its
Home, its plane-only writes are refused with nothing written, the Console's
device settings still save, and nobody can change what a frame shows by
posting a display mode. Plane and Both frames answer as before."""
import json
import os

import pytest

import fleet_console_support as fx
import frame_profile_support
from companion import device_scope, photo_gate, routes
from companion_app_server import InProcessAppServer, http_request, with_csrf
from companion_markup import parse_html
from server import device_config, device_dirs, fleet_db

CO_EMAIL = "co-manager@example.test"

# Plain paths of the plane-only pages every principal of the frame may open.
OWNER_PAGES = (
    "/flights", "/airlines", "/display", "/display/arrivals", "/display/special-looks",
    "/display/special-looks/new", "/display/special-looks/edit", "/display/calendar",
    "/display/calendar/connect", "/display/calendar-look", "/detection", "/settings",
)
ADMIN_ONLY_PAGES = ("/airlines/manage",)

OWNER_ACTIONS = (
    ("/detection", {"mode": "position", "lat": "48.7", "lon": "2.4"}),
    ("/settings", {"scope": "display", "theme": "white"}),
    ("/settings", {"theme": "white"}),
    ("/settings/rules/add", {"kind": "date", "theme": "white"}),
    ("/settings/rules/1/delete", {}),
    ("/settings/calendar/connect", {"calendar_url": "https://calendar.example.test/x.ics"}),
    ("/settings/calendar/disconnect", {}),
)
ADMIN_ACTIONS = (
    ("/airlines/resolve", {"callsign": "AFR1", "airline": "Air France"}),
    ("/airlines/rename", {"icao": "AFR", "name": "X"}),
    ("/airlines/default-type", {"icao": "AFR", "type": "A320"}),
)


class Rig:
    def __init__(self, server, seed, cookies, frames):
        self.server = server
        self.seed = seed
        self.cookies = cookies
        self.frames = frames
        self.dirs = {d.id: d.state_dir for d in device_scope.load_devices(server.state_dir)}

    def path(self, kind, plain):
        return "/devices/%s%s" % (self.frames[kind], "" if plain == "/" else plain)

    def home(self, kind):
        return "/devices/%s/" % self.frames[kind]

    def get(self, who, kind, plain):
        status, headers, body = http_request(
            self.server.url(self.path(kind, plain)), cookie=self.cookies[who])
        return status, headers, body.decode("utf-8", "replace")

    def post(self, who, kind, plain, form):
        cookie = self.cookies[who]
        status, headers, body = http_request(
            self.server.url(self.path(kind, plain)), method="POST", cookie=cookie,
            data=with_csrf(cookie, form), extra_headers={"Origin": self.server.base_url()})
        return status, headers, body.decode("utf-8", "replace")

    def config_bytes(self, kind):
        path = os.path.join(self.dirs[self.frames[kind]], device_dirs.CONFIG_FILENAME)
        with open(path, "rb") as fh:
            return fh.read()

    def frame_files(self, kind):
        """Every file of the frame's directory, by relative path."""
        root = self.dirs[self.frames[kind]]
        found = {}
        for folder, _dirs, names in os.walk(root):
            for name in names:
                # The history database and the frame's fast check-in window
                # are not settings; the window is armed by other visits.
                if name.startswith(("history.db", "fast_checkins", ".fast_checkins")):
                    continue
                path = os.path.join(folder, name)
                with open(path, "rb") as fh:
                    found[os.path.relpath(path, root)] = fh.read()
        return found

    def place_rows(self):
        conn = fleet_db.connect(self.server.state_dir)
        try:
            return [tuple(r) for r in conn.execute("SELECT * FROM devices ORDER BY id")]
        finally:
            conn.close()


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    state_dir = str(tmp_path_factory.mktemp("photo-gate") / "state")
    server = InProcessAppServer(state_dir)
    seed = fx.seed_fleet(state_dir)
    photo_id, both_id = fx.add_frames(state_dir, 2, seed.owner_id, prefix="Gate")
    frames = {"plane": seed.owned_id, "photo": photo_id, "both": both_id}
    for frame_id in (photo_id, both_id):
        device_dirs.provision_device_dir(state_dir, frame_id, 2, 2)
    frame_profile_support.set_frame_profile(state_dir, photo_id, "photo")
    frame_profile_support.set_frame_profile(state_dir, both_id, "both")
    cookies = {
        "owner": fx.user_cookie(state_dir, email=fx.OWNER_EMAIL),
        "co": fx.user_cookie(state_dir, email=CO_EMAIL),
        "admin": fx.admin_cookie(state_dir),
    }
    conn = fleet_db.connect(state_dir)
    try:
        co_id = fleet_db.get_user_by_email(conn, CO_EMAIL)["id"]
        for frame_id in frames.values():
            fleet_db.add_co_manager(conn, frame_id, co_id, None)
    finally:
        conn.close()
    built = Rig(server, seed, cookies, frames)
    for frame_id in frames.values():
        device_config.save_device_config(
            built.dirs[frame_id], theme="band_blue", wake_interval_s=1800, update_mode="ask")
    yield built
    server.stop()


# --- pages ---------------------------------------------------------------


@pytest.mark.parametrize("who", ["owner", "co", "admin"])
@pytest.mark.parametrize("page", OWNER_PAGES)
def test_a_plane_only_page_of_a_photo_frame_opens_its_home(rig, who, page):
    status, headers, _body = rig.get(who, "photo", page)
    assert status == 303
    assert headers["Location"] == rig.home("photo")


@pytest.mark.parametrize("page", ADMIN_ONLY_PAGES)
def test_the_airline_manage_page_of_a_photo_frame_opens_its_home(rig, page):
    status, headers, _body = rig.get("admin", "photo", page)
    assert status == 303
    assert headers["Location"] == rig.home("photo")


@pytest.mark.parametrize("kind", ["plane", "both"])
@pytest.mark.parametrize("who", ["owner", "co", "admin"])
@pytest.mark.parametrize("page", [p for p in OWNER_PAGES if p != "/settings"])
def test_plane_and_both_frames_still_open_every_page(rig, kind, who, page):
    status, headers, _body = rig.get(who, kind, page)
    assert status == 200 or headers.get("Location") != rig.home(kind), (status, headers)


@pytest.mark.parametrize("kind", ["plane", "both"])
def test_the_settings_address_of_plane_and_both_frames_still_opens_style(rig, kind):
    status, headers, _body = rig.get("owner", kind, "/settings")
    assert status == 303
    assert headers["Location"] == rig.path(kind, "/display")


@pytest.mark.parametrize("kind", ["plane", "both"])
def test_the_airline_manage_page_of_plane_and_both_frames_still_opens(rig, kind):
    assert rig.get("admin", kind, "/airlines/manage")[0] == 200


@pytest.mark.parametrize("who, page", [
    (who, page) for who in ("owner", "co", "admin") for page in ("/", "/frame-settings")
] + [("owner", "/frame/name"), ("admin", "/frame/name")])
def test_the_frame_s_own_pages_stay_open(rig, who, page):
    status, headers, _body = rig.get(who, "photo", page)
    assert status == 200 or (status == 303 and headers["Location"] != rig.home("photo")), (
        status, headers.get("Location"))


def test_a_both_frame_showing_photos_is_closed_like_a_photo_frame(rig):
    path = os.path.join(rig.dirs[rig.frames["both"]], device_dirs.CONFIG_FILENAME)
    original = rig.config_bytes("both")
    stored = json.loads(original)
    stored["display_mode"] = "photo"
    with open(path, "w") as fh:
        json.dump(stored, fh)
    try:
        status, headers, _body = rig.get("owner", "both", "/flights")
        assert (status, headers["Location"]) == (303, rig.home("both"))
    finally:
        with open(path, "wb") as fh:
            fh.write(original)
    assert rig.get("owner", "both", "/flights")[0] == 200


# --- writes --------------------------------------------------------------


def _assert_refused(rig, who, path, form):
    before = rig.frame_files("photo"), rig.place_rows()
    status, headers, _body = rig.post(who, "photo", path, form)
    assert status == 303, (path, status)
    assert headers["Location"] == rig.home("photo")
    assert (rig.frame_files("photo"), rig.place_rows()) == before


@pytest.mark.parametrize("who", ["owner", "co", "admin"])
@pytest.mark.parametrize("path, form", OWNER_ACTIONS)
def test_a_plane_only_write_on_a_photo_frame_is_refused(rig, who, path, form):
    _assert_refused(rig, who, path, form)


@pytest.mark.parametrize("path, form", ADMIN_ACTIONS)
def test_an_airline_write_on_a_photo_frame_is_refused(rig, path, form):
    _assert_refused(rig, "admin", path, form)


def test_the_console_still_saves_a_photo_frame_s_device_settings(rig):
    frame_dir = rig.dirs[rig.frames["photo"]]
    status, _headers, _body = rig.post(
        "admin", "photo", "/settings",
        {"scope": "device", "return_to": "/device", "wake_interval_s": "1200"})
    assert status == 303
    assert device_config.load_device_config(frame_dir)["wake_interval_s"] == 1200
    device_config.save_device_config(frame_dir, wake_interval_s=1800)


def test_the_screen_switch_still_works_on_a_photo_frame(rig):
    frame_dir = rig.dirs[rig.frames["photo"]]
    status, headers, _body = rig.post("owner", "photo", "/quick/display", {"state": "off"})
    assert status == 303
    assert device_config.load_device_config(frame_dir)["display_enabled"] is False
    device_config.save_device_config(frame_dir, display_enabled=True)


# --- no forged mode ------------------------------------------------------

FORGED = {"display_mode": "photo"}
FORGED_ROUTES = (
    ("/settings", {"scope": "display", **FORGED}),
    ("/settings", {"scope": "device", **FORGED}),
    ("/detection", dict(FORGED)),
    ("/frame/name", {"name": "Gate", **FORGED}),
    ("/update-settings/mode", {"mode": "ask", **FORGED}),
)


@pytest.mark.parametrize("kind", ["plane", "photo", "both"])
@pytest.mark.parametrize("who", ["owner", "co"])
@pytest.mark.parametrize("path, form", FORGED_ROUTES)
def test_a_posted_display_mode_changes_nothing(rig, kind, who, path, form):
    before = rig.config_bytes(kind)
    mode_before = device_scope.photo_mode(_device(rig, kind))
    rig.post(who, kind, path, form)
    assert rig.config_bytes(kind) == before
    assert device_scope.photo_mode(_device(rig, kind)) == mode_before


def _device(rig, kind):
    return device_scope.find_device(rig.server.state_dir, rig.frames[kind])


@pytest.mark.parametrize("kind", ["plane", "photo", "both"])
@pytest.mark.parametrize("who", ["owner", "co", "admin"])
@pytest.mark.parametrize("page", ["/", "/frame-settings", "/display", "/detection"])
def test_no_served_page_holds_a_mode_control(rig, kind, who, page):
    status, _headers, body = rig.get(who, kind, page)
    if status != 200:
        return
    assert parse_html(body).find_all(attrs={"name": "display_mode"}) == []


def test_the_account_page_holds_no_mode_control(rig):
    status, _headers, body = http_request(rig.server.url("/account"), cookie=rig.cookies["owner"])
    assert status == 200
    assert 'name="display_mode"' not in body.decode("utf-8", "replace")


# --- the closed set ------------------------------------------------------


def test_every_closed_key_is_a_real_device_scoped_route():
    table = {(r.method, r.matcher): r for r in routes.ROUTES}
    for key in photo_gate.PLANE_ONLY_PAGE_KEYS | photo_gate.PLANE_ONLY_ACTION_KEYS:
        assert key in table, key
        assert table[key].device_scoped, key
    assert all(m == "GET" for m, _ in photo_gate.PLANE_ONLY_PAGE_KEYS)
    assert all(m == "POST" for m, _ in photo_gate.PLANE_ONLY_ACTION_KEYS)
