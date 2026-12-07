#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Compressed container (version 2) negotiation through the device server.

A frame that announces 2 gets a raw-deflate container that inflates to the
exact panel the version 1 container carries; a frame that announces 1, or
nothing, gets the bytes it always got.
"""
import hashlib
import os
import random
import struct
import zlib

import pytest

from skypane_frame_server import FrameServer
from skypane_live_state import seed_live_like_state
from test_image_negotiation import (  # noqa: F401  (autouse fixture)
    PANEL_BYTES, REFERENCE_PANEL_SHA256, _no_sim, deterministic_panel,
    fetch_bytes, poll,
)
from server import image_container


@pytest.fixture
def served(tmp_path):
    live = seed_live_like_state(str(tmp_path))
    with open(os.path.join(live.state_dir, "panel.bin"), "wb") as fh:
        fh.write(deterministic_panel())
    server = FrameServer(live.state_dir)
    server.start()
    yield live, server
    server.stop()


def _body(server, live, announce):
    extra = {"X-Img-Fmt": announce} if announce is not None else None
    doc = poll(server, live, extra)
    return doc, fetch_bytes(doc["image_url"])


def _inflate_v2(body):
    fields = struct.unpack_from(image_container.HEADER_FORMAT_V2, body, 0)
    stream = body[image_container.HEADER_LEN_V2:]
    assert fields[1] == 2 and fields[2] == 28 and fields[3] == 1
    assert fields[11] == len(stream)
    return fields, zlib.decompress(stream, wbits=-15)


@pytest.mark.parametrize("value", ["2", "3", "999"])
def test_announce_2_serves_a_v2_container(served, value):
    live, server = served
    doc, body = _body(server, live, value)
    fields, payload = _inflate_v2(body)
    assert payload == deterministic_panel()
    assert fields[10] == zlib.crc32(payload)
    assert fields[9] == PANEL_BYTES
    assert len(body) < PANEL_BYTES
    assert doc["image_hash"] == "sha256:" + hashlib.sha256(body).hexdigest()
    assert doc["image_url"].endswith(hashlib.sha256(body).hexdigest() + ".bin")


def test_v2_payload_equals_the_v1_payload(served):
    live, server = served
    _, v1 = _body(server, live, "1")
    _, v2 = _body(server, live, "2")
    _, payload = _inflate_v2(v2)
    assert payload == v1[image_container.HEADER_LEN:]


def test_v1_and_absent_are_unchanged_next_to_v2(served):
    live, server = served
    _body(server, live, "2")
    doc, legacy = _body(server, live, None)
    assert doc["image_hash"] == "sha256:" + REFERENCE_PANEL_SHA256
    assert legacy == deterministic_panel()
    _, v1 = _body(server, live, "1")
    assert v1 == image_container.encode_container(
        deterministic_panel(), 1200, 1600)


def test_incompressible_panel_is_served_as_v1_to_a_v2_frame(served):
    live, server = served
    rng = random.Random(11)
    noise = rng.randbytes(PANEL_BYTES)
    with open(os.path.join(live.state_dir, "panel.bin"), "wb") as fh:
        fh.write(noise)
    _, body = _body(server, live, "2")
    assert body == image_container.encode_container(noise, 1200, 1600)
