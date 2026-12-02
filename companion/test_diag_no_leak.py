# SPDX-License-Identifier: AGPL-3.0-only
"""No raw diagnostic value reaches a page an owner or a co-manager can open.

A frame is seeded, through the real writer, with distinctive diagnostics. The
owner's and the co-manager's sessions then fetch every page they can open, in
both languages: every signed-in GET route of the route table (device-scoped
ones under the frame's own prefix, so a page added later is covered without
editing this file) and the Account page. None of the seeded values and none
of the code names may appear in any body. An administrator's personal pages
carry the same plain note and never the Fleet console's Diagnostics block.
"""
from datetime import datetime, timedelta, timezone

import pytest

import diag_seed
from companion import routes
from companion_app_server import InProcessAppServer, http_request, session_cookie_for_state_dir
from provisioned_fleet import ADMIN_EMAIL, USER_A_EMAIL, USER_B_EMAIL, device_dir, provision_fleet
from server import diag_codes, fleet_db

# A report with values nobody would print by accident: a lowest internal heap
# mark of 41234, a lowest PSRAM mark of 7340031, panic, Wi-Fi reason 204 on
# channel 11, restart count 37, and a failed wake at the blit step.
DISTINCTIVE_HEADER = (
    "v=1;cs=wifi;rr=4;rc=37;hi=41234;hp=7340031;wr=204;ch=11;pb=2;pd=1;"
    "fw=blit:53")

# Strings that name or carry a raw value. The numbers and names of the report
# above, the markers of the administrator block, and the identifier prefix of
# every diagnostic column and message.
FORBIDDEN = (
    "41234", "7340031", "handshake", "panic", "(code ",
    "Not reported by this firmware", "Non communiqué par ce firmware", "diag_",
    "diag-card", "fleet-block--diag")

_LANGS = (None, "fr")


def _extra(lang):
    return {"Accept-Language": lang} if lang else None


class _Rig:
    def __init__(self, state_dir):
        self.state_dir = str(state_dir)
        self.server = InProcessAppServer(self.state_dir)
        self.fleet = provision_fleet(self.state_dir)
        conn = fleet_db.connect(self.state_dir)
        try:
            fleet_db.add_co_manager(
                conn, self.fleet.a1, self.fleet.b_id, self.fleet.a_id)
        finally:
            conn.close()
        self.cookies = {
            "owner": session_cookie_for_state_dir(self.state_dir, USER_A_EMAIL, "user"),
            "co": session_cookie_for_state_dir(self.state_dir, USER_B_EMAIL, "user"),
            "admin": session_cookie_for_state_dir(self.state_dir, ADMIN_EMAIL),
        }

    def seed(self):
        for device_id in (self.fleet.a1, self.fleet.a2, self.fleet.b1):
            stamp = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            diag_seed.seed_report(
                device_dir(self.state_dir, device_id), stamp, DISTINCTIVE_HEADER)

    def get(self, who, path, lang=None):
        status, _headers, body = http_request(
            self.server.url(path), cookie=self.cookies[who], extra_headers=_extra(lang))
        return status, body.decode("utf-8", "replace")

    def stop(self):
        self.server.stop()


@pytest.fixture
def rig(tmp_path):
    built = _Rig(tmp_path / "state")
    built.seed()
    yield built
    built.stop()


def _probe_path(route):
    matcher = route.matcher
    if isinstance(matcher, routes.Exact):
        return matcher.path
    return matcher.prefix + "probe" + matcher.suffix


def _page_paths(frame_id, admin):
    """(label, path) for every GET page the caller's role may open: each
    device-scoped route under the frame's prefix, then each other signed-in
    route. `admin` adds the administrator-only routes."""
    found = []
    for route in routes.ROUTES:
        if route.method != "GET" or route.access.min_role == routes.ANONYMOUS:
            continue
        if route.access.min_role == routes.ADMIN and not admin:
            continue
        path = _probe_path(route)
        if route.device_scoped:
            path = "/devices/%s%s" % (frame_id, path if path != "/" else "/")
        found.append(path)
    return sorted(set(found))


def _absent_names():
    """Code names that a frame without diagnostics never shows on any page
    either: a hyphenated name, which no ordinary word of the interface is."""
    names = set(diag_codes.RESET_REASONS.values()) | set(diag_codes.WIFI_REASONS.values())
    return sorted(name for name in names if "-" in name)


def test_the_route_enumeration_comes_from_the_route_table(rig):
    paths = _page_paths(rig.fleet.a1, admin=False)
    prefix = "/devices/%s" % rig.fleet.a1
    for page in ("/", "/display", "/flights", "/airlines", "/detection"):
        assert prefix + page in paths, page
    assert "/account" in paths
    scoped = [r for r in routes.ROUTES if r.device_scoped and r.method == "GET"
              and r.access.min_role != routes.ADMIN]
    assert len([p for p in paths if p.startswith(prefix)]) == len(
        {_probe_path(r) for r in scoped})


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize("who", ("owner", "co"))
def test_no_raw_value_reaches_any_page_of_an_owner_or_a_co_manager(rig, who, lang):
    paths = _page_paths(rig.fleet.a1, admin=False)
    assert len(paths) > 15
    seen_home_note = False
    for path in paths:
        status, body = rig.get(who, path, lang)
        assert status in (200, 303, 400, 404), (path, status)
        for needle in FORBIDDEN + tuple(_absent_names()):
            assert needle not in body, (who, lang, path, needle)
        if path.endswith(rig.fleet.a1 + "/"):
            seen_home_note = "home-diag" in body
    # The frame did report trouble, so the scan is not vacuous: Home carries
    # the plain note while holding none of the values.
    assert seen_home_note


@pytest.mark.parametrize("lang", _LANGS)
def test_the_account_page_holds_no_diagnostic_value(rig, lang):
    for who in ("owner", "co"):
        status, body = rig.get(who, "/account", lang)
        assert status == 200
        for needle in FORBIDDEN + tuple(_absent_names()):
            assert needle not in body, (who, needle)


@pytest.mark.parametrize("lang", _LANGS)
def test_an_administrators_personal_pages_carry_the_note_and_no_block(rig, lang):
    frame = "/devices/%s" % rig.fleet.a1
    status, home = rig.get("admin", frame + "/", lang)
    assert status == 200
    assert "home-diag" in home
    for path in _page_paths(rig.fleet.a1, admin=True):
        if not path.startswith(frame):
            continue
        _status, body = rig.get("admin", path, lang)
        for needle in FORBIDDEN + tuple(_absent_names()):
            assert needle not in body, (path, needle)


def test_the_administrator_block_exists_in_the_fleet_console_only(rig):
    page = "/fleet?frame=%s" % rig.fleet.a1
    status, body = rig.get("admin", page)
    assert status == 200
    assert "fleet-block--diag" in body
    for who in ("owner", "co"):
        status, body = rig.get(who, page)
        assert status == 404
        assert "fleet-block--diag" not in body


def test_owner_and_co_manager_get_the_same_note(rig):
    notes = []
    for who in ("owner", "co"):
        _status, body = rig.get(who, "/devices/%s/" % rig.fleet.a1)
        start = body.index("home-diag")
        notes.append(body[start:body.index("</p>", start)])
    assert notes[0] == notes[1]
