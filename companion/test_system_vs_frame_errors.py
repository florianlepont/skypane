# SPDX-License-Identifier: AGPL-3.0-only
"""Which page carries which error. A fault of one frame (silent, no fresh
flight data, battery) belongs on that frame's own page and in that frame's
navigation dot; the System view keeps only what concerns the server as a
whole (the poll heartbeat of the whole fleet, the data sources, the backup)."""
from datetime import datetime, timedelta, timezone

import pytest

from companion import device_scope, prefs
from companion_app_server import (
    InProcessAppServer, http_request, session_cookie_for_state_dir)
from provisioned_fleet import ADMIN_EMAIL, device_dir, mark_checked_in, provision_fleet
import companion.test_status_pages_helpers as shp
from server import history_db

# A silent frame's connection row: red, in the word the Fleet list uses for it.
FRAME_SILENT = "No contact"
FRAME_STALE_ANOMALY = "Device check-in is stale"
FLIGHT_DATA_ANOMALY = "Flight data is stale"
SERVER_STALE = "Has not run for a long time"
SOURCES_FAILED = "All data sources failed"


def _iso(age_s):
    when = datetime.now(timezone.utc) - timedelta(seconds=age_s)
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _beat(rig, device_id, check_in_age_s, run_age_s):
    """A frame's last check-in and the last poll run written into its own database."""
    mark_checked_in(rig.state_dir, device_id)
    with history_db.open_db(device_dir(rig.state_dir, device_id)) as conn:
        conn.execute("DELETE FROM device_health")
        history_db.record_device_health(conn, _iso(check_in_age_s), battery_mv=3900)
        history_db.set_meta(conn, history_db.META_LAST_PIPELINE_RUN, _iso(run_age_s))
        history_db.set_meta(conn, history_db.META_LAST_DETECTION, _iso(run_age_s))
    shp.seed_heartbeat(
        device_dir(rig.state_dir, device_id),
        {history_db.META_LAST_PIPELINE_RUN: _iso(run_age_s), history_db.META_LAST_DETECTION: _iso(run_age_s)})


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


class Rig:
    """A running companion over one provisioned fleet, signed in as the administrator."""

    def __init__(self, state_dir):
        self.state_dir = state_dir
        self.server = InProcessAppServer(state_dir)
        self.fleet = provision_fleet(state_dir, live_owner="admin")
        self.cookie = session_cookie_for_state_dir(state_dir, ADMIN_EMAIL)

    def page(self, path, expect=200):
        status, _headers, body = http_request(self.server.url(path), cookie=self.cookie)
        assert status == expect, (path, status)
        return body.decode("utf-8")

    def stop(self):
        self.server.stop()


@pytest.fixture
def rig(tmp_path):
    built = Rig(str(tmp_path / "state"))
    yield built
    built.stop()


def _frame_page(rig, device_id):
    return rig.page("/fleet?frame=%s" % device_id)


def _says_silent(page):
    """Whether the frame page's connection row (its first tile) calls the frame silent."""
    if '<div class="fleet-tile"' not in page:
        return False
    tile = page[page.index('<div class="fleet-tile"'):]
    tile = tile[:tile.index("</div>")]
    return 'data-state="error"' in tile and FRAME_SILENT in tile


def _healthy_fleet(rig):
    for device_id in (rig.fleet.a1, rig.fleet.a2, rig.fleet.b1):
        _beat(rig, device_id, check_in_age_s=60, run_age_s=20)


def test_a_silent_frame_shows_its_error_on_its_own_page_and_not_on_system(rig):
    _healthy_fleet(rig)
    default = device_scope.default_device(rig.state_dir).id
    _beat(rig, default, check_in_age_s=3 * 86400, run_age_s=3 * 86400)
    own = _frame_page(rig, default)
    assert _says_silent(own)
    system = rig.page("/fleet?view=system")
    for text in (FRAME_STALE_ANOMALY, FLIGHT_DATA_ANOMALY, SERVER_STALE):
        assert text not in system, text


def test_each_error_lands_on_the_right_frame(rig):
    _healthy_fleet(rig)
    _beat(rig, rig.fleet.a1, check_in_age_s=3 * 86400, run_age_s=3 * 86400)
    assert _says_silent(_frame_page(rig, rig.fleet.a1))
    assert not _says_silent(_frame_page(rig, rig.fleet.a2))
    assert not _says_silent(_frame_page(rig, rig.fleet.b1))


def test_the_poll_stopping_for_every_frame_is_a_server_error(rig):
    for device_id in (rig.fleet.a1, rig.fleet.a2, rig.fleet.b1):
        _beat(rig, device_id, check_in_age_s=60, run_age_s=3 * 86400)
    system = rig.page("/fleet?view=system")
    assert SERVER_STALE in system


def test_a_global_fault_shows_on_system_and_not_as_a_frame_error(rig):
    _healthy_fleet(rig)
    with history_db.open_db(device_dir(rig.state_dir, rig.fleet.a2)) as conn:
        history_db.set_meta(conn, history_db.META_SOURCE_FAULT, "True")
    shp.seed_heartbeat(
        device_dir(rig.state_dir, rig.fleet.a2),
        {history_db.META_LAST_PIPELINE_RUN: _iso(10), history_db.META_SOURCE_FAULT: "True"})
    system = rig.page("/fleet?view=system")
    assert SOURCES_FAILED in system
    assert not _says_silent(_frame_page(rig, rig.fleet.a1))


def test_a_frame_page_shows_that_frames_flight_data_row(rig):
    _healthy_fleet(rig)
    _beat(rig, rig.fleet.a1, check_in_age_s=60, run_age_s=3 * 86400)
    assert "Flight data" in _frame_page(rig, rig.fleet.a1)
    assert "Has not run for a long time" in _frame_page(rig, rig.fleet.a1)
    assert "Has not run for a long time" not in _frame_page(rig, rig.fleet.a2)


def _fleet_dot(rig, path="/fleet"):
    import re
    page = rig.page(path, 404 if "no-such" in path else 200)
    match = re.search(r'class="dot dot--(\w+) nav-notification"', page)
    return match.group(1) if match else None


def test_a_silent_frame_that_is_not_selected_still_lights_the_fleet_dot(rig):
    _healthy_fleet(rig)
    _beat(rig, rig.fleet.b1, check_in_age_s=3 * 86400, run_age_s=3 * 86400)
    assert _fleet_dot(rig, "/fleet?frame=%s" % rig.fleet.a1) == "error"
    assert _fleet_dot(rig) == "error"
    assert _fleet_dot(rig, "/no-such-page") == "error"


def test_healthy_frames_and_a_healthy_platform_light_no_fleet_dot(rig):
    _healthy_fleet(rig)
    assert _fleet_dot(rig) is None
    assert _fleet_dot(rig, "/fleet?frame=%s" % rig.fleet.a1) is None


def test_the_fleet_dot_is_the_worst_state_of_every_frame(rig):
    _healthy_fleet(rig)
    _beat(rig, rig.fleet.a1, check_in_age_s=60, run_age_s=400)
    assert _fleet_dot(rig) == "warn"
    _beat(rig, rig.fleet.b1, check_in_age_s=3 * 86400, run_age_s=3 * 86400)
    assert _fleet_dot(rig) == "error"


def test_the_system_view_shows_the_platform_when_the_default_frame_never_checked_in(rig):
    default = device_scope.default_device(rig.state_dir).id
    for device_id in (rig.fleet.a1, rig.fleet.a2, rig.fleet.b1):
        if device_id != default:
            _beat(rig, device_id, check_in_age_s=60, run_age_s=3 * 86400)

    system = rig.page("/fleet?view=system")

    assert "No system information is available yet" not in system
    assert SERVER_STALE in system


def test_the_system_view_keeps_the_fleets_own_dot(rig):
    """the Fleet tab's dot is the fleet's on the System view too, never the server's"""
    _healthy_fleet(rig)
    assert _fleet_dot(rig, "/fleet?view=system") is None
    _beat(rig, rig.fleet.b1, check_in_age_s=3 * 86400, run_age_s=3 * 86400)
    assert _fleet_dot(rig, "/fleet?view=system") == _fleet_dot(rig) == "error"
