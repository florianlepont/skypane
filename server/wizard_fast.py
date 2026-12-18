# SPDX-License-Identifier: AGPL-3.0-only
"""The getting-started wizard's fast check-ins: while its owner goes through
the wizard on the phone, the frame checks in every `FAST_SLEEP_S` seconds
instead of its usual cadence, so the claim, a firmware update and the first
picture reach it within seconds.

The fast window lasts at most `FAST_WINDOW_S` seconds from its start, and a
frame that never finishes the wizard goes back to its usual cadence when the
window ends:
- a pending frame prepared for the wizard starts it at the check-in that
  says it just joined a network entered on its own setup page (the X-Diag
  `wn` flag); each such join starts it afresh, since only someone at the
  frame can make one. Its start is kept in the frame's pairing directory;
- the claim carries that start into the frame's `wizard.json`
  (`server.wizard_state`), so the window does not restart at the claim. A
  frame claimed with no window started starts it at its first check-in
  after the claim;
- a claimed frame stops at once when its first picture after the wizard's
  choices was served, or when its wizard is finished.

The window's length is the reactive window's (`server.fast_checkins`); its
sleep is shorter (`FAST_SLEEP_S`) because a panel redraw already takes about
30 s and the owner is waiting in front of the frame. Each completed wizard
step arms the reactive window too, so a long step restarts the
fast check-ins at the frame's next check-in. The window shortens the
frame's own cadence and the display-off cadence; the battery-empty hold and
quiet hours are applied after it (stub-server/byos_server.py), so they still
win. The firmware accepts any
sleep_s from 1 to 86400 s (firmware/main/validate.h).
"""
from __future__ import annotations

import json
import os
import time

from server import atomic_io, device_policy, wizard_state

# Seconds between check-ins while the wizard is open: 10 minutes at this pace
# is at most about 200 short wakes.
FAST_SLEEP_S = 3
FAST_WINDOW_S = device_policy.FAST_CHECKIN_WINDOW_S
WINDOW_FILENAME = "fast_window.json"


def _now(now: int | None) -> int:
    return int(time.time()) if now is None else int(now)


def _in_window(start: int | None, now: int) -> bool:
    return start is not None and 0 <= now - start < FAST_WINDOW_S


def pending_start(pairing_dir: str) -> int | None:
    """When the pending frame's window started, or None."""
    try:
        with open(os.path.join(pairing_dir, WINDOW_FILENAME), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    value = data.get("from") if isinstance(data, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def note_new_network(pairing_dir: str, now: int | None = None) -> None:
    """The pending frame just joined a network entered on its setup page:
    its window starts now. Raises OSError when it cannot be written."""
    os.makedirs(pairing_dir, mode=0o700, exist_ok=True)
    atomic_io.atomic_write(
        os.path.join(pairing_dir, WINDOW_FILENAME),
        json.dumps({"from": _now(now)}) + "\n", mode=0o600)


def pending_sleep_s(pairing_dir: str, sleep_s: int, now: int | None = None) -> int:
    """`sleep_s` for a pending frame prepared for the wizard, shortened to
    `FAST_SLEEP_S` inside its window."""
    if _in_window(pending_start(pairing_dir), _now(now)):
        return min(sleep_s, FAST_SLEEP_S)
    return sleep_s


def claimed_sleep_s(state_dir: str, sleep_s: int, now: int | None = None) -> int:
    """`sleep_s` for a claimed frame, shortened to `FAST_SLEEP_S` inside its
    wizard's window; a check-in that finds no window started starts it. A
    frame with no open wizard, or whose first picture was served, keeps
    `sleep_s`. Never raises: a start that cannot be written costs only the
    fast check-ins."""
    at = _now(now)
    if not wizard_state.wants_fast(state_dir):
        return sleep_s
    start = wizard_state.fast_from(state_dir)
    if start is None:
        try:
            wizard_state.mark_fast_from(state_dir, at)
        except OSError:
            return sleep_s
        start = at
    return min(sleep_s, FAST_SLEEP_S) if _in_window(start, at) else sleep_s
