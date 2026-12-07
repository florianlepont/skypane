#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Several frames of one hardware type over the real device server, through
installation failures, the early-failure breaker and its resume.

One frame's repeated failures stop only that frame; two different frames of
the type failing the same release early pause it for the whole type until an
administrator resumes it; an administrator's schedule is no longer failed for
the whole type by one frame.
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "test-support")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from skypane_frame_server import FrameServer  # noqa: E402
from skypane_update_fleet import (  # noqa: E402
    frame_headers,
    publish_for_type,
    seed_same_type_frames,
)

from server import fleet_db, hardware  # noqa: E402
from server.firmware import registry as firmware_registry  # noqa: E402

SIM_ENV = {"SKYPANE_SIM_HARDWARE": "1"}
SIM_TYPE = hardware.SIM_CLONE_KEY
OLD = "fw-v1.0.0"
NEW = "fw-v1.1.0"


@pytest.fixture
def fleet(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYPANE_SIM_HARDWARE", "1")
    return seed_same_type_frames(str(tmp_path), 4)


@pytest.fixture
def server(fleet):
    srv = FrameServer(fleet.live.state_dir, env_overrides=SIM_ENV)
    srv.start()
    yield srv
    srv.stop()


def _poll(server, frame, fw_version=OLD, **kwargs):
    status, doc = server.display(
        frame.token, frame_headers(frame, fw_version, **kwargs))
    assert status == 200, doc
    return doc


def _promote(state_dir):
    publish_for_type(state_dir, NEW, SIM_TYPE)
    assert firmware_registry.set_recommended(
        state_dir, NEW, hardware_type=SIM_TYPE) == "recommended"


def _fail(server, state_dir, frame, token="fail-download"):
    """One poll that reports a failed installation, then a reconcile."""
    doc = _poll(server, frame, ota_result="%s;%s" % (token, NEW))
    firmware_registry.apply_reconcile_all(state_dir)
    return doc


def _give_new_owner(state_dir, frame, email="second-owner@example.test"):
    """Make `frame` belong to a user of its own, as fleet.db records it."""
    conn = fleet_db.connect(state_dir)
    try:
        user_id = fleet_db.add_user(conn, email, "user")
        assert fleet_db.assign_owner(conn, frame.mac, user_id)
    finally:
        conn.close()


def _policy(state_dir):
    return firmware_registry.load_registry(state_dir, SIM_TYPE)["policy"]


def test_one_frames_failures_stop_only_that_frame(fleet, server):
    state_dir = fleet.live.state_dir
    frame_a, frame_b, frame_c, frame_d = fleet.frames
    _promote(state_dir)
    for frame in (frame_a, frame_b, frame_c):
        assert _poll(server, frame)["firmware"]["version"] == NEW

    assert _fail(server, state_dir, frame_d)["firmware"] is not None
    assert _fail(server, state_dir, frame_d)["firmware"] is not None
    assert _fail(server, state_dir, frame_d)["firmware"] is None
    assert _poll(server, frame_d)["firmware"] is None

    for frame in (frame_a, frame_b, frame_c):
        assert _poll(server, frame)["firmware"]["version"] == NEW
    assert _poll(server, fleet.live, OLD)["firmware"] is None
    policy = _policy(state_dir)
    assert policy["paused"] == {}
    assert list(policy["devices"][NEW]) == [frame_d.mac]
    assert policy["devices"][NEW][frame_d.mac]["attempts"] == 3
    assert policy["last_result"][frame_d.mac]["token"] == "fail-download"


def test_two_frames_of_one_owner_failing_early_do_not_pause_the_release(fleet, server):
    state_dir = fleet.live.state_dir
    frame_a, frame_b, frame_c, _frame_d = fleet.frames
    _promote(state_dir)
    for frame in (frame_a, frame_b, frame_c):
        assert _poll(server, frame)["firmware"]["version"] == NEW
    _poll(server, frame_b, ota_result="rollback;" + NEW)
    _poll(server, frame_c, ota_result="fail-hash;" + NEW)
    assert firmware_registry.apply_reconcile_all(state_dir) == []
    assert _policy(state_dir)["paused"] == {}
    assert _poll(server, frame_a)["firmware"]["version"] == NEW


def test_two_owners_failing_early_pause_the_release_for_the_whole_type(
        fleet, server, capsys):
    state_dir = fleet.live.state_dir
    frame_a, frame_b, frame_c, frame_d = fleet.frames
    _give_new_owner(state_dir, frame_c)
    _promote(state_dir)
    for frame in (frame_a, frame_d):
        assert _poll(server, frame)["firmware"]["version"] == NEW

    _poll(server, frame_b, ota_result="rollback;" + NEW)
    _poll(server, frame_c, ota_result="fail-hash;" + NEW)
    capsys.readouterr()
    outcomes = firmware_registry.apply_reconcile_all(state_dir)
    assert ("paused", NEW, "early_failures") in outcomes

    for frame in fleet.frames:
        assert _poll(server, frame)["firmware"] is None
    paused = _policy(state_dir)["paused"][NEW]
    assert paused["by"] == "breaker" and paused["reason"] == "early_failures"
    assert paused["frames"] == 2
    assert paused["tokens"] == ["fail-hash", "rollback"]
    err = capsys.readouterr().err
    assert "release %s paused for type %s (early_failures)" % (NEW, SIM_TYPE) in err
    assert "aa:bb:cc" not in err
    for frame in fleet.frames:
        assert frame.mac not in err

    assert firmware_registry.resume_release(
        state_dir, NEW, hardware_type=SIM_TYPE) == "resumed"
    for frame in fleet.frames:
        assert _poll(server, frame)["firmware"]["version"] == NEW
    assert _policy(state_dir)["breaker"] == {}


def test_a_schedule_survives_one_frames_failures_and_reaches_the_rest(fleet, server):
    state_dir = fleet.live.state_dir
    frame_a, frame_b, frame_c, _ = fleet.frames
    publish_for_type(state_dir, NEW, SIM_TYPE)
    assert firmware_registry.schedule_release(
        state_dir, NEW, OLD, hardware_type=SIM_TYPE) == "scheduled"
    for frame in (frame_a, frame_b, frame_c):
        assert _poll(server, frame)["firmware"]["version"] == NEW

    _fail(server, state_dir, frame_a)
    _fail(server, state_dir, frame_a)
    assert _fail(server, state_dir, frame_a)["firmware"] is None
    assert _poll(server, frame_b, NEW, ota_result="installed;" + NEW)["firmware"] is None
    firmware_registry.apply_reconcile_all(state_dir)

    schedule = firmware_registry.load_registry(state_dir, SIM_TYPE)["schedule"]
    assert schedule is not None and schedule["state"] == "scheduled"
    assert list(schedule["installed_by"]) == [frame_b.mac]
    assert _poll(server, frame_a)["firmware"] is None
    assert _poll(server, frame_c)["firmware"]["version"] == NEW

    assert _poll(server, frame_c, NEW, ota_result="installed;" + NEW)["firmware"] is None
    firmware_registry.apply_reconcile_all(state_dir)
    assert firmware_registry.load_registry(state_dir, SIM_TYPE)["schedule"] is None
