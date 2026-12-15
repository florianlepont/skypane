# SPDX-License-Identifier: AGPL-3.0-only
"""After a firmware installation the next picture carries one band: green
when the release installed, red when it failed or rolled back, none for a
trial boot. Drives the real device server on loopback through
test_ota_offer's harness.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_ota_offer as ota  # noqa: E402

from server import panel_format, update_result  # noqa: E402


def _display(harness, ota_result=None):
    headers = {**harness.auth_headers(), "X-Fw-Version": "fw-v1.2.6"}
    if ota_result:
        headers["X-Ota-Result"] = ota_result
    status, _, body = ota.http_request(
        harness.base_url() + "/device/v1/display", method="GET", headers=headers)
    assert status == 200, status
    return json.loads(body.decode())


def _last_row_nibbles(harness, answer):
    path = answer["image_url"].split("://", 1)[1].split("/", 1)[1]
    status, _, body = ota.http_request(harness.base_url() + "/" + path, method="GET")
    assert status == 200, status
    row = body[-panel_format.ROW_BYTES:]
    return {b >> 4 for b in row} | {b & 0xF for b in row}


def _banded_once(tmp_path, header, field):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        plain = _display(harness)["image_hash"]
        banded = _display(harness, header)
        assert banded["image_hash"] != plain
        assert field in _last_row_nibbles(harness, banded)
        assert _display(harness)["image_hash"] == plain
        return update_result.read(harness.frame_dir)
    finally:
        harness.stop()


def test_an_installed_release_gets_the_green_band_on_one_picture(tmp_path):
    result = _banded_once(tmp_path, "installed;fw-v1.2.7", panel_format.GREEN)
    assert result is not None
    assert (result.kind, result.version, result.banded) == (
        update_result.DONE, "fw-v1.2.7", True)


def test_a_failed_installation_gets_the_red_band_on_one_picture(tmp_path):
    result = _banded_once(tmp_path, "fail-hash;fw-v1.2.7", panel_format.RED)
    assert result is not None and result.kind == update_result.FAILED


def test_a_rollback_counts_as_a_failure(tmp_path):
    result = _banded_once(tmp_path, "rollback;fw-v1.2.7", panel_format.RED)
    assert result is not None and result.kind == update_result.FAILED


def test_a_trial_boot_changes_nothing(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        plain = _display(harness)["image_hash"]
        assert _display(harness, "trial;fw-v1.2.7")["image_hash"] == plain
        assert not os.path.exists(os.path.join(harness.frame_dir, update_result.FILE_NAME))
    finally:
        harness.stop()
