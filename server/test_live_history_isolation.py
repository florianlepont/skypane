# SPDX-License-Identifier: AGPL-3.0-only
"""The live frame's history.db never receives readings from the access log."""
import json
import os

import pytest

from server import history_db, poll_cycle
from server.test_poll_loop import CLIMB, GEOFENCE_PATH, _snapshot


def _access_line(ts, battery_mv):
    return json.dumps({
        "ts": ts,
        "request": {
            "uri": "/device/v1/display",
            "headers": {"X-Battery-Mv": [str(battery_mv)]},
        },
    })


def test_access_log_lines_of_several_frames_never_reach_the_live_history(tmp_path):
    state_dir = str(tmp_path)
    with open(os.path.join(state_dir, "caddy-access.log"), "w") as fh:
        fh.write(_access_line(1_700_000_000.0, 4002) + "\n")
        fh.write(_access_line(1_700_000_030.0, 3974) + "\n")
    poll_cycle.run_once(
        snapshot=_snapshot("aaaaaa", "FLIGHT1 ", CLIMB),
        state_dir=state_dir, geofence=GEOFENCE_PATH)
    with history_db.open_db(state_dir) as conn:
        rows = history_db.recent_device_health(conn, limit=10)
    if rows:
        pytest.fail("the access log leaked into the live history: %r" % (rows,))
