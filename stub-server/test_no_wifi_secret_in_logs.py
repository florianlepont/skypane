# SPDX-License-Identifier: AGPL-3.0-only
"""No Wi-Fi network name or password ever lands on the server.

The frame types its network on its own setup page and never sends it: this
test keeps the server side of that promise. It runs the real device server
on loopback and plays a frame's setup sequence with the request shapes the
firmware sends (a "Change Wi-Fi" request taken by a display answer, then the
first check-in on the new network with every telemetry header, then a log
upload). Two marker strings stand for a network name and its password; they
are put where a careless frame or a future field could carry them (an extra
header, extra keys of a log entry, a diagnostics field the server refuses),
and the test then reads every file under the state root, every database row
and the server's own output for them.
"""
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import test_ota_offer as ota  # noqa: E402

from server import wifi_setup_request  # noqa: E402
from server.firmware import versions  # noqa: E402

SSID_MARKER = "MarkerNet-7f3a91"
PASSWORD_MARKER = "MarkerPass-c4e2b8"
CAPABLE = versions.CAPABILITIES["wifi_setup"]


def _frame_headers(harness, extra=None):
    """The headers a capable firmware sends on a display request."""
    headers = {
        **harness.auth_headers(),
        "X-Fw-Version": CAPABLE,
        "X-Battery-Mv": "3950",
        "X-Rssi": "-58",
        "X-Boot-Reason": "timer",
        "X-Wake-Stats": "v=1;w=12;f=0",
        "X-Img-Fmt": "2",
        "X-Hw-Type": "ee04",
    }
    headers.update(extra or {})
    return headers


def _display(harness, extra=None):
    status, _, body = ota.http_request(
        harness.base_url() + "/device/v1/display", headers=_frame_headers(harness, extra))
    assert status == 200, status
    return json.loads(body.decode())


def _play_setup_sequence(harness):
    wifi_setup_request.request(harness.frame_dir, "owner@example.test")
    assert _display(harness).get("wifi_setup") is True
    _display(harness, {
        "X-Wifi-Ssid": SSID_MARKER, "X-Wifi-Password": PASSWORD_MARKER,
        "X-Diag": "v=1;ssid=%s;psk=%s" % (SSID_MARKER, PASSWORD_MARKER)})
    status, _, _ = ota.http_request(
        harness.base_url() + "/device/v1/log", method="POST",
        headers=harness.auth_headers(),
        json_body={"logs": [{
            "level": "info", "message": "joined", "ts": 1,
            "ssid": SSID_MARKER, "password": PASSWORD_MARKER}]})
    assert status == 200, status


def _database_text(path):
    conn = sqlite3.connect(path)
    try:
        parts = []
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")]
        for table in tables:
            for row in conn.execute('SELECT * FROM "%s"' % table):
                parts.extend(str(v) for v in row)
        return "\n".join(parts)
    finally:
        conn.close()


def _everything_stored(state_dir):
    """Every file under the state root as text (write-ahead logs included),
    then every database row by row."""
    texts, databases = [], []
    for root, _dirs, files in os.walk(state_dir):
        for name in files:
            path = os.path.join(root, name)
            with open(path, "rb") as fh:
                raw = fh.read()
            if raw.startswith(b"SQLite format 3"):
                databases.append(path)
            texts.append(raw.decode("latin-1"))
    texts.extend(_database_text(path) for path in databases)
    return "\n".join(texts)


def test_no_network_name_or_password_is_stored_or_logged(tmp_path):
    harness = ota.Harness(str(tmp_path))
    try:
        harness.start()
        _play_setup_sequence(harness)
    finally:
        harness.stop()
    stored = _everything_stored(str(tmp_path))
    output = harness.read_stdout()
    for marker in (SSID_MARKER, PASSWORD_MARKER):
        assert marker not in stored, marker
        assert marker not in output, marker
