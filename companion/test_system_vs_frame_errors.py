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
from server import history_db

FRAME_SILENT = "Has not checked in for a while"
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

    def page(self, path, who="admin"):
        status, _headers, body = http_request(self.server.url(path), cookie=self.cookie)
        assert status == 200, (path, status)
        return body.decode("utf-8")

    def stop(self):
        self.server.stop()


@pytest.fixture
def rig(tmp_path):
    built = Rig(str(tmp_path / "state"))
    yield built
    built.stop()


def _frame_page(rig, device_id):
    return rig.page("/fleet?frame=%s" % device_id, "admin")


def _own_page(rig, device_id):
    """The page of a frame as the administrator navigates: Fleet scoped to it."""
    return _frame_page(rig, device_id)


def _healthy_fleet(rig):
    for device_id in (rig.fleet.a1, rig.fleet.a2, rig.fleet.b1):
        _beat(rig, device_id, check_in_age_s=60, run_age_s=20)


def test_a_silent_frame_shows_its_error_on_its_own_page_and_not_on_system(rig):
    _healthy_fleet(rig)
    default = device_scope.live_device(rig.state_dir).id
    _beat(rig, default, check_in_age_s=3 * 86400, run_age_s=3 * 86400)
    own = _frame_page(rig, default)
    assert FRAME_SILENT in own
    system = rig.page("/fleet?view=system", "admin")
    for text in (FRAME_STALE_ANOMALY, FLIGHT_DATA_ANOMALY, SERVER_STALE):
        assert text not in system, text


def test_each_error_lands_on_the_right_frame(rig):
    _healthy_fleet(rig)
    _beat(rig, rig.fleet.a1, check_in_age_s=3 * 86400, run_age_s=3 * 86400)
    assert FRAME_SILENT in _frame_page(rig, rig.fleet.a1)
    assert FRAME_SILENT not in _frame_page(rig, rig.fleet.a2)
    assert FRAME_SILENT not in _frame_page(rig, rig.fleet.b1)


def test_the_navigation_dot_follows_the_frame_that_is_silent(rig):
    _healthy_fleet(rig)
    _beat(rig, rig.fleet.a1, check_in_age_s=3 * 86400, run_age_s=3 * 86400)
    assert "nav-notification" in _own_page(rig, rig.fleet.a1)
    assert "nav-notification" not in _own_page(rig, rig.fleet.a2)


def test_the_poll_stopping_for_every_frame_is_a_server_error(rig):
    for device_id in (rig.fleet.a1, rig.fleet.a2, rig.fleet.b1):
        _beat(rig, device_id, check_in_age_s=60, run_age_s=3 * 86400)
    system = rig.page("/fleet?view=system", "admin")
    assert SERVER_STALE in system


def test_a_global_fault_shows_on_system_and_not_as_a_frame_error(rig):
    _healthy_fleet(rig)
    with history_db.open_db(device_dir(rig.state_dir, rig.fleet.a2)) as conn:
        history_db.set_meta(conn, history_db.META_SOURCE_FAULT, "True")
    system = rig.page("/fleet?view=system", "admin")
    assert SOURCES_FAILED in system
    assert FRAME_SILENT not in _frame_page(rig, rig.fleet.a1)


def test_a_frame_page_shows_that_frames_flight_data_row(rig):
    _healthy_fleet(rig)
    _beat(rig, rig.fleet.a1, check_in_age_s=60, run_age_s=3 * 86400)
    assert "Flight data" in _frame_page(rig, rig.fleet.a1)
    assert "Has not run for a long time" in _frame_page(rig, rig.fleet.a1)
    assert "Has not run for a long time" not in _frame_page(rig, rig.fleet.a2)
