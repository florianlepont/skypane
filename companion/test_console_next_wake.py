# SPDX-License-Identifier: AGPL-3.0-only
"""A frame page's Last contact row names the next wake only while it is still
ahead: a frame silent past its wake shows how long it has been silent and no
clock that already passed."""
import datetime

import pytest

import fleet_console_support as fx
from companion_app_server import InProcessAppServer
from companion_markup import parse_html
from server import device_config, device_dirs


@pytest.fixture
def rig(tmp_path):
    state_dir = str(tmp_path / "state")
    server = InProcessAppServer(state_dir)
    seed = fx.seed_fleet(state_dir)
    yield server, state_dir, seed
    server.stop()


def _state_section(server, state_dir, seed, silent, lang="en"):
    moment = datetime.datetime.now(datetime.timezone.utc) - silent
    fx.make_live_online(state_dir, moment.isoformat(timespec="seconds"), seed.live_id)
    frame_dir = device_dirs.resolve_state_dir(state_dir, device_dirs.state_path_for(seed.live_id))
    device_config.save_device_config(frame_dir, wake_interval_s=300)
    cookie = fx.admin_cookie(state_dir) + "; sp_ui_lang=" + lang
    _status, _headers, body = fx.get(server, cookie, "/fleet?frame=%s" % seed.live_id)
    return parse_html(body).select_one("#fleet-section-state").text()


def test_a_frame_silent_for_hours_shows_no_next_wake(rig):
    for lang, word in (("en", "Next wake"), ("fr", "Prochain réveil")):
        assert word not in _state_section(*rig, datetime.timedelta(hours=20), lang)


def test_a_frame_that_just_checked_in_shows_its_next_wake(rig):
    assert "Next wake" in _state_section(*rig, datetime.timedelta(minutes=1))
