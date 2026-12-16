# SPDX-License-Identifier: AGPL-3.0-only
"""The pending "Change Wi-Fi" request file (server/wifi_setup_request.py)."""
import json
import os

from server import wifi_setup_request as wsr
from server.firmware import versions

CAPABLE = versions.CAPABILITIES["wifi_setup"]


def test_request_read_cancel(tmp_path):
    state = str(tmp_path)
    assert wsr.read(state) is None
    made = wsr.request(state, "admin@example.test", now=1765494720)
    assert made == wsr.Request(1765494720, "admin@example.test")
    assert wsr.read(state) == made
    assert wsr.cancel(state) is True
    assert wsr.read(state) is None
    assert wsr.cancel(state) is False


def test_take_once_for_a_capable_firmware(tmp_path):
    state = str(tmp_path)
    wsr.request(state, "a@example.test", now=100)
    assert wsr.take(state, CAPABLE) is True
    assert wsr.take(state, CAPABLE) is False
    assert not os.path.exists(os.path.join(state, wsr.FILE_NAME))


def test_an_older_firmware_leaves_the_request_pending(tmp_path):
    state = str(tmp_path)
    wsr.request(state, "a@example.test", now=100)
    for old in ("fw-v1.2.3", None, "garbage"):
        assert wsr.take(state, old) is False
    assert wsr.read(state) is not None


def test_a_malformed_file_is_no_request(tmp_path):
    path = tmp_path / wsr.FILE_NAME
    for body in ("{", "[]", json.dumps({"requested_at": "x", "requested_by": "a"}),
                 json.dumps({"requested_at": True, "requested_by": "a"}),
                 json.dumps({"requested_at": 5, "requested_by": 7})):
        path.write_text(body)
        assert wsr.read(str(tmp_path)) is None
        assert wsr.take(str(tmp_path), CAPABLE) is False


def test_the_file_names_no_network(tmp_path):
    wsr.request(str(tmp_path), "a@example.test", now=100)
    data = json.loads((tmp_path / wsr.FILE_NAME).read_text())
    assert set(data) == {"requested_at", "requested_by", "lang"}


def test_taking_a_request_records_when_it_was_handed_over(tmp_path):
    state = str(tmp_path)
    assert wsr.handed_at(state) is None
    wsr.request(state, "a@example.test", now=100)
    assert wsr.take(state, CAPABLE, now=160) is True
    assert wsr.handed_at(state) == 160
    data = json.loads((tmp_path / wsr.HANDED_NAME).read_text())
    assert set(data) == {"handed_at", "lang"}
    wsr.request(state, "a@example.test", now=200)
    assert wsr.handed_at(state) is None


def test_an_unreadable_handover_file_is_none(tmp_path):
    path = tmp_path / wsr.HANDED_NAME
    for body in ("{", "[]", json.dumps({"handed_at": "x"}), json.dumps({"handed_at": True})):
        path.write_text(body)
        assert wsr.handed_at(str(tmp_path)) is None


def test_the_setup_screen_is_open_until_its_window_ends(tmp_path):
    d = str(tmp_path)
    assert not wsr.setup_open(d, 1000, 1000)
    wsr.request(d, "owner@example.test")
    assert wsr.take(d, CAPABLE, now=1000)
    assert wsr.setup_open(d, 1000, 1000 + wsr.SETUP_OPEN_S)
    assert not wsr.setup_open(d, 1000, 1000 + wsr.SETUP_OPEN_S + 120)
    # Back on a network since: its last check-in is after the handover.
    assert not wsr.setup_open(d, 1000 + 300, 1000 + 310)
