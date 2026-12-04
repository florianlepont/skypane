# SPDX-License-Identifier: AGPL-3.0-only
"""An administrator's Versions view of a frame carries the same Install
automatically switch as the owner's Update page, acting on that frame and
returning to the view with the result.
"""
import pytest

import update_settings_support as uss
from companion_markup import parse_html


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    yield built
    built.server.stop()


def _view(rig, device_id=None):
    path = "/fleet?frame=%s&view=versions" % (device_id or rig.device_id)
    status, _headers, body = rig.get("admin", path)
    assert status == 200
    return body, parse_html(body)


def test_the_versions_view_shows_the_switch_for_that_frame(rig):
    _body, tree = _view(rig)
    switches = tree.select("button.switch")
    assert len(switches) == 1 and switches[0].attrs["aria-checked"] == "true"
    forms = [f for f in tree.select("form") if f.select("button.switch")]
    assert forms[0].attrs["action"] == rig.path("/update-settings/mode")
    hidden = {i.attrs["name"]: i.attrs["value"] for i in forms[0].select("input") if "name" in i.attrs}
    assert hidden["mode"] == "ask" and hidden["view"] == "versions"


def test_the_switch_reads_off_for_an_ask_me_frame(rig):
    rig.save_config(update_mode="ask")
    _body, tree = _view(rig)
    assert tree.select("button.switch")[0].attrs["aria-checked"] == "false"


def test_the_switch_returns_to_the_versions_view_with_the_result(rig):
    status, headers, _body = rig.post(
        "admin", rig.path("/update-settings/mode"), {"mode": "ask", "view": "versions"})
    assert status == 303
    location = headers["Location"]
    assert location.startswith("/fleet?frame=%s&view=versions" % rig.device_id)
    status, _headers, body = rig.get("admin", location)
    assert status == 200
    assert "Automatic updates are off" in body
    assert rig.config()["update_mode"] == "ask"


def test_the_other_frames_view_carries_its_own_switch(rig):
    rig.save_config(update_mode="ask")
    _body, tree = _view(rig, rig.seed.live_id)
    assert tree.select("button.switch")[0].attrs["aria-checked"] == "true"
