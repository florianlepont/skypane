# SPDX-License-Identifier: AGPL-3.0-only
"""The display answer carries the site's "Change Wi-Fi" request once, and
only to a firmware that can open its setup page (server/wifi_setup_request.py).
Drives the real device server on loopback through test_ota_offer's harness.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_ota_offer as ota  # noqa: E402

from server import wifi_setup_request  # noqa: E402
from server.firmware import versions  # noqa: E402

CAPABLE = versions.CAPABILITIES["wifi_setup"]


def _display(harness, fw_version):
    status, _, body = ota.http_request(
        harness.base_url() + "/device/v1/display", method="GET",
        headers={**harness.auth_headers(), "X-Fw-Version": fw_version})
    assert status == 200, status
    return json.loads(body.decode())


def test_sent_once_to_a_capable_firmware(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        assert "wifi_setup" not in _display(harness, CAPABLE)
        wifi_setup_request.request(harness.frame_dir, "admin@example.test")
        assert _display(harness, CAPABLE).get("wifi_setup") is True
        assert "wifi_setup" not in _display(harness, CAPABLE)
        assert wifi_setup_request.read(harness.frame_dir) is None
    finally:
        harness.stop()


def test_never_sent_to_an_older_firmware(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        wifi_setup_request.request(harness.frame_dir, "admin@example.test")
        assert "wifi_setup" not in _display(harness, "fw-v1.2.3")
        assert wifi_setup_request.read(harness.frame_dir) is not None
    finally:
        harness.stop()
