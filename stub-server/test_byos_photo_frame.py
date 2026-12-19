#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""A frame switched to photos keeps the image it shows, through a real
byos_server.py subprocess: the display answer before the switch and after a
poll cycle of the frame as a photo frame name the same image, and the panel
file is untouched, so the device skips the redraw."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in (REPO_ROOT, HERE, os.path.join(REPO_ROOT, "test-support")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import frame_profile_support  # noqa: E402
from skypane_frame_server import FrameServer  # noqa: E402
from skypane_live_state import seed_live_like_state  # noqa: E402

from server import poll_cycle  # noqa: E402

GEOFENCE = os.path.join(REPO_ROOT, "server", "data", "runway3.json")
SNAPSHOT = os.path.join(REPO_ROOT, "server", "fixtures", "geofence_multi_aircraft.json")


@pytest.fixture(autouse=True)
def _no_sim(monkeypatch):
    monkeypatch.delenv("SKYPANE_SIM_HARDWARE", raising=False)


@pytest.fixture
def server(tmp_path):
    seeded = seed_live_like_state(str(tmp_path))
    frame = FrameServer(seeded.state_dir)
    frame.start()
    yield seeded, frame
    frame.stop()


def _panel(frame_dir):
    path = os.path.join(frame_dir, "panel.bin")
    with open(path, "rb") as fh:
        return fh.read(), os.stat(path).st_mtime_ns


def _image_url(frame, token):
    status, doc = frame.display(token)
    assert status == 200
    return doc["image_url"]


def test_a_frame_switched_to_photos_is_served_the_same_image(server):
    seeded, frame = server
    with open(SNAPSHOT) as fh:
        snapshot = json.load(fh)
    poll_cycle.run_once(snapshot=snapshot, state_dir=seeded.frame_dir, geofence=GEOFENCE)
    before_url = _image_url(frame, seeded.token)
    before_panel = _panel(seeded.frame_dir)

    frame_profile_support.set_frame_profile(seeded.state_dir, seeded.device_id, "photo")
    result = poll_cycle.run_once(
        snapshot=snapshot, state_dir=seeded.frame_dir, geofence=GEOFENCE, photo=True)

    assert result["state"] == "photo"
    assert _panel(seeded.frame_dir) == before_panel
    assert _image_url(frame, seeded.token) == before_url
