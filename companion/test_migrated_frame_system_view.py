# SPDX-License-Identifier: AGPL-3.0-only
"""A frame moved into devices/<id>/ is the one frame the System view, the
frame's own pages and the navigation dot all read: never the state root."""
import hashlib

import pytest

from skypane_live_state import seed_live_like_state
from companion import app, device_scope, prefs
from companion_app_server import InProcessAppServer, http_request
from server import fleet_db, fleet_sessions, history_db


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def served(tmp_path):
    # No default frame: the seeded frame is the only one in the fleet.
    server = InProcessAppServer(str(tmp_path / "state"), default_frame=False)
    seeded = seed_live_like_state(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        admin = fleet_db.add_user(conn, "admin@example.test", "admin")
        fleet_sessions.create_session(
            conn, hashlib.sha256(b"tok-admin").hexdigest(), user_id=admin,
            principal="user", now=app._now())
    finally:
        conn.close()
    yield server, seeded
    server.stop()


def _get(server, path):
    status, _h, body = http_request(server.url(path), cookie="sp_session=tok-admin")
    return status, body.decode("utf-8")


STALE_RUN = "Has not run for a long time"


def _dots(page):
    return page.count("nav-notification")


def test_the_default_device_is_the_migrated_frame(served):
    server, seeded = served
    device = device_scope.default_device(server.state_dir)
    assert device.id == seeded.device_id
    assert device.state_dir == seeded.frame_dir


def test_the_system_view_reads_the_frame_not_the_state_root(served):
    server, seeded = served
    # The frame's own history.db holds the fresh heartbeat; a stale root
    # database (left behind by the move) must not be what the page reads.
    with history_db.open_db(seeded.frame_dir) as conn:
        history_db.set_meta(
            conn, history_db.META_LAST_PIPELINE_RUN, history_db.utc_now_iso())
    with history_db.open_db(server.state_dir) as conn:
        history_db.set_meta(
            conn, history_db.META_LAST_PIPELINE_RUN, "2020-01-01T00:00:00Z")
    _status, system = _get(server, "/fleet?view=system")
    _status, frame = _get(server, "/devices/%s/health" % seeded.device_id)
    assert STALE_RUN not in system
    assert STALE_RUN not in frame


def test_the_error_page_dot_follows_the_frame_and_system_keeps_to_the_platform(served):
    server, seeded = served
    _s, system = _get(server, "/fleet?view=system")
    _s, frame = _get(server, "/fleet?frame=%s" % seeded.device_id)
    _s, error = _get(server, "/no-such-page")
    # The frame's own fault lights its dot (and the error page's); the System
    # view, which holds only the server as a whole, carries none.
    assert _dots(frame) == _dots(error) > 0
    assert _dots(system) == 0
