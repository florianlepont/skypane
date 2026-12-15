# SPDX-License-Identifier: AGPL-3.0-only
"""After a Wi-Fi setup the picture carries a band: red while a refused
network is not acknowledged, green on one picture after a new network, replaced by the plain one
after a short sleep.
Drives the real device server on loopback through test_ota_offer's harness.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_ota_offer as ota  # noqa: E402

from server import panel_format, wifi_setup_request, wifi_setup_result  # noqa: E402
from server.firmware import versions  # noqa: E402

CAPABLE = versions.CAPABILITIES["wifi_setup"]
_RED_BYTE = panel_format.RED << 4 | panel_format.RED


def _display(harness, diag=None):
    headers = {**harness.auth_headers(), "X-Fw-Version": CAPABLE}
    if diag:
        headers["X-Diag"] = diag
    status, _, body = ota.http_request(
        harness.base_url() + "/device/v1/display", method="GET", headers=headers)
    assert status == 200, status
    return json.loads(body.decode())


def _image(harness, answer):
    path = answer["image_url"].split("://", 1)[1].split("/", 1)[1]
    status, _, body = ota.http_request(harness.base_url() + "/" + path, method="GET")
    assert status == 200, status
    return body


def _last_row(image):
    return image[-panel_format.ROW_BYTES:]


def test_a_refusal_puts_a_red_band_until_acknowledged(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        plain = _display(harness)["image_hash"]
        wifi_setup_request.request(harness.frame_dir, "owner@example.test", lang="en")
        _display(harness)
        usual = _display(harness)["sleep_s"]
        refused = _display(harness, "v=1;wf=15")
        assert refused["image_hash"] != plain
        assert refused["sleep_s"] == usual
        assert _RED_BYTE in _last_row(_image(harness, refused))
        result = wifi_setup_result.read(harness.frame_dir)
        assert result is not None and result.kind == "refused"
        assert (result.reason, result.lang) == (15, "en")
        assert _display(harness)["image_hash"] == refused["image_hash"]
        wifi_setup_result.clear(harness.frame_dir)
        assert _display(harness)["image_hash"] == plain
    finally:
        harness.stop()


def test_a_new_network_gets_the_green_band_on_one_picture(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        first = _display(harness)
        plain, usual = first["image_hash"], first["sleep_s"]
        assert usual > wifi_setup_result.JOINED_BAND_SLEEP_S
        joined = _display(harness, "v=1;wn=1")
        assert joined["image_hash"] != plain
        assert joined["sleep_s"] == wifi_setup_result.JOINED_BAND_SLEEP_S
        row = _last_row(_image(harness, joined))
        assert panel_format.GREEN in {b >> 4 for b in row} | {b & 0xF for b in row}
        after = _display(harness)
        assert (after["image_hash"], after["sleep_s"]) == (plain, usual)
        assert wifi_setup_result.site_state(wifi_setup_result.read(harness.frame_dir)) == "joined"
    finally:
        harness.stop()


def test_a_report_without_setup_keys_changes_nothing(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        plain = _display(harness)["image_hash"]
        assert _display(harness, "v=1;wr=2;ch=6")["image_hash"] == plain
        assert not os.path.exists(os.path.join(harness.frame_dir, wifi_setup_result.FILE_NAME))
    finally:
        harness.stop()


def _panel(harness, version):
    headers = {**harness.auth_headers(), "X-Fw-Version": version}
    status, _, body = ota.http_request(
        harness.base_url() + "/device/v1/display", method="GET", headers=headers)
    assert status == 200, status
    return json.loads(body.decode()).get("panel")


def test_the_setup_screens_language_goes_only_to_a_firmware_that_draws_it(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        assert _panel(harness, CAPABLE) is None
        panel_version = versions.CAPABILITIES["setup_panel"]
        assert _panel(harness, panel_version) == {"lang": "fr", "refused": False}
        wifi_setup_request.request(harness.frame_dir, "owner@example.test", lang="en")
        assert _panel(harness, panel_version) == {"lang": "en", "refused": False}
        assert _panel(harness, panel_version) == {"lang": "en", "refused": False}
    finally:
        harness.stop()


def test_the_window_is_the_frames_drawn_window(tmp_path, monkeypatch):
    import types

    import byos_calibration
    import byos_server

    from server import hardware
    ee04 = hardware.REGISTRY["seeed-ee04-7in3-spectra6"]
    monkeypatch.setattr(byos_calibration, "drawn_profile", lambda *_a: ee04)
    ctx = types.SimpleNamespace(state_dir=str(tmp_path), mac="aa:bb:cc:dd:ee:ff")
    win = ee04.visible_window
    assert byos_server._panel_prefs(str(tmp_path), ctx, ee04.key) == {
        "lang": "fr", "refused": False,
        "window": [win.x, win.y, win.width, win.height]}
    monkeypatch.setattr(byos_calibration, "drawn_profile", lambda *_a: None)
    assert byos_server._panel_prefs(str(tmp_path), ctx, None) == {
        "lang": "fr", "refused": False}


def test_the_setup_screen_stays_red_until_the_refusal_is_acknowledged(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        panel_version = versions.CAPABILITIES["setup_panel"]
        _display(harness, "v=1;wf=15")
        assert _panel(harness, panel_version)["refused"] is True
        assert _panel(harness, panel_version)["refused"] is True
        wifi_setup_result.clear(harness.frame_dir)
        assert _panel(harness, panel_version)["refused"] is False
    finally:
        harness.stop()
