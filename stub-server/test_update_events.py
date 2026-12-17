# SPDX-License-Identifier: AGPL-3.0-only
"""Every X-Ota-Result a frame sends with its check-in is recorded as an
update event in that frame's own history.db, so update successes and
failures can be counted per period. Drives the real device server on
loopback through test_ota_offer's harness.
"""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_ota_offer as ota  # noqa: E402

from server import history_db  # noqa: E402


@pytest.fixture
def harness(tmp_path):
    running = ota.Harness(str(tmp_path))
    running.start()
    try:
        yield running
    finally:
        running.stop()


def _display(harness, ota_result=None):
    headers = {**harness.auth_headers(), "X-Fw-Version": "1.2.8"}
    if ota_result is not None:
        headers["X-Ota-Result"] = ota_result
    status, _, body = ota.http_request(
        harness.base_url() + "/device/v1/display", method="GET", headers=headers)
    assert status == 200, status
    return json.loads(body.decode())


def _update_events(harness):
    conn = history_db.connect(harness.frame_dir)
    try:
        return [tuple(row) for row in conn.execute(
            "SELECT kind, code, value, extra FROM device_events "
            "WHERE kind LIKE 'update_%' ORDER BY id")]
    finally:
        conn.close()


def test_an_installed_result_leaves_one_update_ok_event(harness):
    _display(harness, "installed;1.2.9")
    _display(harness, "installed;1.2.9")
    assert _update_events(harness) == [("update_ok", "1.2.9", 0, 0)]


def test_a_failed_result_leaves_one_update_failed_event(harness):
    _display(harness, "fail-hash;1.2.9")
    assert _update_events(harness) == [("update_failed", "1.2.9", 0, 0)]


def test_a_trial_boot_leaves_no_event(harness):
    _display(harness, "trial;1.2.9")
    assert _update_events(harness) == []


@pytest.mark.parametrize("raw", ["installed", "installed;", "bogus;1.2.9",
                                 "installed;1.2.9;x", "installed;" + "9" * 40])
def test_a_malformed_header_writes_nothing_and_changes_no_answer(harness, raw):
    plain = _display(harness)
    sent = _display(harness, raw)
    assert _update_events(harness) == []
    assert (sent["image_hash"], sent["sleep_s"]) == (
        plain["image_hash"], plain["sleep_s"])
