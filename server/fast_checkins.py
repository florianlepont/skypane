# SPDX-License-Identifier: AGPL-3.0-only
"""The reactive window: while someone is looking at a frame, it checks in
every `FAST_SLEEP_S` seconds for `FAST_WINDOW_S` seconds.

A visit to one of the frame's pages, or an action on it, *arms* the window
(`arm`, written by the companion). The window *starts* at the frame's next
check-in (`window_sleep_s`, called by the device server), because that
check-in can come a whole normal interval later. A new arming restarts an
open window at the next check-in; an arming that no check-in picks up within
`ARM_TTL_S` seconds is dropped. The window is only two times on disk, so
nothing has to notice that the person left.

The file, `fast_checkins.json` in the frame's state directory, holds
`{"armed_at": <epoch s>, "from": <epoch s>}`. The companion writes
`armed_at`; the device server writes `from` and keeps `armed_at`. Both run
as the same service user and write it atomically.

The getting-started wizard uses the same numbers (`server.wizard_fast`), and
each completed wizard step arms this window, so a long step cannot outlast
the fast check-ins.
"""
from __future__ import annotations

import json
import os
import time

from server import atomic_io, device_policy

FAST_SLEEP_S = device_policy.FAST_CHECKIN_SLEEP_S
FAST_WINDOW_S = device_policy.FAST_CHECKIN_WINDOW_S
ARM_TTL_S = device_policy.FAST_CHECKIN_ARM_TTL_S
FILENAME = "fast_checkins.json"


def _now(now: float | None) -> int:
    return int(time.time()) if now is None else int(now)


def _int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _read(state_dir: str) -> tuple[int | None, int | None]:
    """(armed_at, from); (None, None) for a missing or unreadable file."""
    try:
        with open(os.path.join(state_dir, FILENAME), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None, None
    if not isinstance(data, dict):
        return None, None
    return _int(data.get("armed_at")), _int(data.get("from"))


def _write(state_dir: str, armed_at: int | None, start: int | None) -> None:
    data = {key: value for key, value in (("armed_at", armed_at), ("from", start))
            if value is not None}
    atomic_io.atomic_write(
        os.path.join(state_dir, FILENAME), json.dumps(data) + "\n", mode=0o640)


def arm(state_dir: str, now: float | None = None) -> None:
    """A visit or an action: the window starts (or restarts) at the frame's
    next check-in. Raises OSError when the file cannot be written."""
    _armed, start = _read(state_dir)
    _write(state_dir, _now(now), start)


def _pending(armed_at: int | None, start: int | None, now: int) -> bool:
    """True when an arming waits for a check-in and has not expired."""
    return (armed_at is not None and (start is None or armed_at > start)
            and 0 <= now - armed_at <= ARM_TTL_S)


def _open(start: int | None, now: int) -> bool:
    return start is not None and 0 <= now - start < FAST_WINDOW_S


def window_sleep_s(state_dir: str, sleep_s: int, now: float | None = None) -> int:
    """At a check-in: start the window when an arming waits, then return
    `sleep_s` shortened to `FAST_SLEEP_S` while the window is open. Never
    raises: a start that cannot be written costs only the fast check-ins."""
    at = _now(now)
    armed_at, start = _read(state_dir)
    if _pending(armed_at, start, at):
        try:
            _write(state_dir, armed_at, at)
        except OSError:
            return sleep_s
        start = at
    return min(sleep_s, FAST_SLEEP_S) if _open(start, at) else sleep_s


def fast_until(state_dir: str, now: float | None = None) -> int | None:
    """Until when the frame's pages should refresh fast (epoch s), or None:
    the open window's end, or the end of a waiting arming's lifetime (the
    next refresh after the check-in sees the started window)."""
    at = _now(now)
    armed_at, start = _read(state_dir)
    ends = []
    if _pending(armed_at, start, at) and armed_at is not None:
        ends.append(armed_at + ARM_TTL_S)
    if _open(start, at) and start is not None:
        ends.append(start + FAST_WINDOW_S)
    return max(ends) if ends else None
