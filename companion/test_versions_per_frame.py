# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's Software tile and Versions view describe that frame: its own
running version, last installation result and attempts, never those of the
frame of its type that reported last. Served console pages for an
administrator, from a real companion over a seeded fleet.
"""
import json

import pytest

import fleet_console_support as fx
import release_policy_support as rps
from skypane_update_fleet import seed_same_type_frames

from companion import auth, prefs
from companion_markup import parse_html
from server import atomic_io, hardware
from server.firmware import registry as firmware_registry

SIM = hardware.SIM_CLONE_KEY
OLD = "fw-v1.0.0"
NEW = "fw-v1.1.0"
EARLIER = "2026-12-01T08:00:00+00:00"
LATER = "2026-12-01T11:00:00+00:00"


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(None)


def _write_report(state_dir, entries):
    """The device report: `entries` maps a frame's address to (version, time,
    events)."""
    devices = {
        mac: {"fw_version": version, "reported_at": at, "events": events, "hardware_type": SIM}
        for mac, (version, at, events) in entries.items()}
    document = {"schema": 1, "next_seq": 40, "devices": devices}
    atomic_io.atomic_write(
        firmware_registry.device_report_path(state_dir), json.dumps(document))


def _stored_result(state_dir, mac, kind, version, at=LATER):
    path = firmware_registry.registry_path(state_dir, SIM)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["last_result"][mac] = {"kind": kind, "version": version, "at": at}
    atomic_io.atomic_write(path, json.dumps(document))


def _exhaust(state_dir, version, mac):
    path = firmware_registry.registry_path(state_dir, SIM)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["devices"].setdefault(version, {})[mac] = {
        "attempts": 3, "last_token": "fail-hash", "last_at": rps.NOW, "installed_at": None}
    atomic_io.atomic_write(path, json.dumps(document))


@pytest.fixture
def rig(app_server_in_process):
    """Frame A runs the new release and reported later; frame B runs the old
    one and reported earlier. The new release is promoted."""
    server = app_server_in_process
    seeded = seed_same_type_frames(server.state_dir, 2)
    rps.publish(server.state_dir, OLD, notes=["first"], hardware_type=SIM, published_at=EARLIER)
    rps.publish(server.state_dir, NEW, notes=["second"], hardware_type=SIM, published_at=LATER)
    frame_a, frame_b = seeded.frames
    _write_report(server.state_dir, {
        frame_a.mac: (NEW, LATER, []), frame_b.mac: (OLD, EARLIER, [])})
    firmware_registry.set_recommended(
        server.state_dir, NEW, now=rps.NOW, hardware_type=SIM, summary_en="second",
        summary_fr="second")
    return server, fx.admin_cookie(server.state_dir), frame_a, frame_b


def _frame_page(server, cookie, frame, view=None):
    path = "/fleet?frame=%s" % frame.id + ("&view=%s" % view if view else "")
    status, _headers, body = fx.get(server, cookie, path)
    assert status == 200, body[:300]
    return body


def _software_tile(body):
    tiles = [t for t in parse_html(body).select(".fleet-tile") if "Software" in t.text()]
    assert len(tiles) == 1
    return tiles[0]


def _running_row(root):
    rows = [r for r in root.select("li.update-item") if "update-item--running" in r.attrs["class"]]
    assert len(rows) == 1
    return rows[0]


# --- the Software tile ------------------------------------------------------------------


def test_each_frames_software_tile_shows_its_own_version(rig):
    server, admin, frame_a, frame_b = rig
    tile_a = _software_tile(_frame_page(server, admin, frame_a))
    tile_b = _software_tile(_frame_page(server, admin, frame_b))
    assert NEW in tile_a.text() and OLD not in tile_a.text()
    assert OLD in tile_b.text() and NEW not in tile_b.text()


def test_a_frame_that_is_behind_is_not_shown_as_up_to_date(rig):
    server, admin, frame_a, frame_b = rig
    tile_a = _software_tile(_frame_page(server, admin, frame_a))
    tile_b = _software_tile(_frame_page(server, admin, frame_b))
    assert "up to date" in tile_a.text() and tile_a.attrs["data-state"] == "ok"
    assert "update" in tile_b.text().lower() and "up to date" not in tile_b.text()
    assert tile_b.attrs["data-state"] != "ok"


# --- the Versions view -------------------------------------------------------------------


def test_each_frames_versions_view_marks_its_own_running_release(rig):
    server, admin, frame_a, frame_b = rig
    running_a = _running_row(parse_html(_frame_page(server, admin, frame_a, "versions")))
    running_b = _running_row(parse_html(_frame_page(server, admin, frame_b, "versions")))
    assert NEW in running_a.text() and OLD not in running_a.text()
    assert OLD in running_b.text() and NEW not in running_b.text()


def test_the_frame_behind_is_offered_the_newer_release_and_the_frame_ahead_is_up_to_date(rig):
    server, admin, frame_a, frame_b = rig
    page_a = parse_html(_frame_page(server, admin, frame_a, "versions"))
    page_b = parse_html(_frame_page(server, admin, frame_b, "versions"))
    assert "up to date" in page_a.select_one(".update-cta__title").text()
    assert "Update available" in page_b.select_one(".update-cta__title").text()


# --- what the view says about this frame -------------------------------------------------


def _facts(body):
    groups = [g for g in parse_html(body).select(".group-block") if "This frame" in g.text()]
    assert len(groups) == 1
    return groups[0]


def _row_of(group, label):
    rows = [r for r in group.select("li.row") if r.select_one(".row__label").text() == label]
    assert len(rows) == 1, label
    return rows[0]


def test_the_view_names_the_installed_version_of_that_frame(rig):
    server, admin, frame_a, frame_b = rig
    row_a = _row_of(_facts(_frame_page(server, admin, frame_a, "versions")), "Installed version")
    row_b = _row_of(_facts(_frame_page(server, admin, frame_b, "versions")), "Installed version")
    assert row_a.select_one(".row__value").text() == NEW
    assert row_b.select_one(".row__value").text() == OLD


def test_a_frame_that_never_installed_says_none(rig):
    server, admin, _frame_a, frame_b = rig
    row = _row_of(_facts(_frame_page(server, admin, frame_b, "versions")), "Last installation")
    assert row.select_one(".row__value").text() == "None"


def test_a_failure_is_worded_as_the_frame_staying_on_its_version(rig):
    server, admin, frame_a, frame_b = rig
    _stored_result(server.state_dir, frame_b.mac, "failed", NEW)
    row = _row_of(_facts(_frame_page(server, admin, frame_b, "versions")), "Last installation")
    assert "Failed" in row.select_one(".row__value").text()
    detail = row.select_one(".row__detail").text()
    assert NEW in detail and "stays on %s" % OLD in detail
    other = _row_of(_facts(_frame_page(server, admin, frame_a, "versions")), "Last installation")
    assert other.select_one(".row__value").text() == "None"


@pytest.mark.parametrize("kind, word", [("installed", "Installed"), ("rollback", "Rolled back")])
def test_an_installation_or_a_rollback_is_named_with_its_version(rig, kind, word):
    server, admin, frame_a, _frame_b = rig
    _stored_result(server.state_dir, frame_a.mac, kind, NEW)
    row = _row_of(_facts(_frame_page(server, admin, frame_a, "versions")), "Last installation")
    assert word in row.select_one(".row__value").text()
    assert NEW in row.select_one(".row__detail").text()


def test_the_attempts_of_that_frame_only_are_shown(rig):
    server, admin, frame_a, frame_b = rig
    _exhaust(server.state_dir, NEW, frame_b.mac)
    row = _row_of(_facts(_frame_page(server, admin, frame_b, "versions")), "Attempts")
    assert row.select_one(".row__value").text() == "3/3"
    assert NEW in row.select_one(".row__detail").text()
    other = _facts(_frame_page(server, admin, frame_a, "versions"))
    assert "Attempts" not in other.text()


def test_the_view_links_an_administrator_to_the_fleet_page_open_on_the_frames_type(rig):
    server, admin, frame_a, _frame_b = rig
    group = [g for g in parse_html(_frame_page(server, admin, frame_a, "versions")).select(
        ".group-block") if "Fleet release policy" in g.text()]
    assert len(group) == 1
    assert group[0].select_one("a.row__main").attrs["href"] == (
        "/console/versions?type=" + hardware.SIM_CLONE_KEY)


def test_no_address_reaches_the_frames_pages(rig):
    server, admin, frame_a, frame_b = rig
    for frame in (frame_a, frame_b):
        for view in (None, "versions"):
            body = _frame_page(server, admin, frame, view)
            other = frame_b if frame is frame_a else frame_a
            assert other.mac not in body
            # A frame's own address shows on its page's head (with a copy button), and
            # nowhere on its Versions view.
            assert (frame.mac in body) == (view is None)


def test_the_view_speaks_french(rig):
    server, admin, _frame_a, frame_b = rig
    _stored_result(server.state_dir, frame_b.mac, "failed", NEW)
    cookie = "%s; %s=fr" % (admin, auth.UI_LANG_COOKIE_NAME)
    body = _frame_page(server, cookie, frame_b, "versions")
    text = parse_html(body).text()
    for phrase in ("Ce cadre", "Version installée", "Dernière installation", "Échec",
                   "Ce cadre reste sur %s" % OLD, "Politique de version de la flotte"):
        assert phrase in text, phrase
