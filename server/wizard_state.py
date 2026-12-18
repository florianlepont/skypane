# SPDX-License-Identifier: AGPL-3.0-only
"""Whether a frame is in its getting-started wizard, and how far it got.

A frame claimed from its welcome link gets `wizard.json` in its own
directory: `{"started_at": <unix s>}`. The wizard is open while that file
exists without `finished_at`; reaching its end adds `finished_at`, so the
wizard never comes back even if a choice is later cleared. A frame claimed
any other way never has the file and never shows the wizard.

The file also keeps what only the wizard knows:
- `chosen`: the steps whose choice the owner saved (a saved setting alone
  cannot tell: a default layout or colour is not written to the frame's
  config file, and any settings save writes the colour key);
- `choices_done_at`: when the owner reached the last page, after which the
  frame shows its own picture instead of the "continue on your phone"
  screen;
- `first_image_at`: when the device server first served that picture;
- `step`: the step bar number of the wizard page the owner last opened,
  which the frame's "continue on your phone" screen shows;
- `fast_from`: when the frame's fast check-ins started
  (`server.wizard_fast`).
"""
from __future__ import annotations

import json
import os
import time

from collections.abc import Callable
from typing import Any

from server import atomic_io, fast_checkins

WIZARD_FILENAME = "wizard.json"

def _path(state_dir: str) -> str:
    return os.path.join(state_dir, WIZARD_FILENAME)


def _read_json(path: str) -> dict[str, Any]:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def start(state_dir: str, now: int | None = None, fast_from: int | None = None) -> None:
    """Open the wizard for the frame in `state_dir` (a fresh claim);
    `fast_from` is when its fast check-ins started before the claim, if they
    did."""
    started = int(time.time()) if now is None else int(now)
    data = {"started_at": started}
    if fast_from is not None:
        data["fast_from"] = int(fast_from)
    atomic_io.atomic_write(_path(state_dir), json.dumps(data) + "\n", mode=0o600)


def is_open(state_dir: str) -> bool:
    """True while the frame's wizard is started and not finished."""
    data = _read_json(_path(state_dir))
    return isinstance(data.get("started_at"), int) and "finished_at" not in data


def finish(state_dir: str, now: int | None = None) -> None:
    """Close the frame's wizard for good; a frame with no wizard is left alone."""
    _change(state_dir, _stamp("finished_at", now))


def _change(state_dir: str, change: Callable[[dict[str, Any]], bool]) -> None:
    """Apply `change` to an open wizard's file and write it back when
    `change` says it changed something; a closed or absent wizard is left
    alone."""
    data = _read_json(_path(state_dir))
    if not isinstance(data.get("started_at"), int) or "finished_at" in data:
        return
    if change(data):
        atomic_io.atomic_write(_path(state_dir), json.dumps(data) + "\n", mode=0o600)


def _arm_fast_checkins(state_dir: str) -> None:
    """A completed step arms the frame's fast check-ins again, so a long
    step cannot outlast them. Best effort: a failed write costs only the
    fast check-ins, never the step."""
    try:
        fast_checkins.arm(state_dir)
    except OSError:
        pass


def mark_chosen(state_dir: str, step_key: str) -> None:
    """Record that the owner saved step `step_key`'s choice, and arm the
    frame's fast check-ins."""
    def change(data: dict[str, Any]) -> bool:
        chosen = data.get("chosen")
        chosen = [k for k in chosen if isinstance(k, str)] if isinstance(chosen, list) else []
        if step_key in chosen:
            return False
        data["chosen"] = chosen + [step_key]
        return True
    _change(state_dir, change)
    _arm_fast_checkins(state_dir)


def note_step(state_dir: str, number: int) -> None:
    """The owner opened the wizard page at step bar number `number`."""
    def change(data: dict[str, Any]) -> bool:
        if data.get("step") == number:
            return False
        data["step"] = int(number)
        return True
    _change(state_dir, change)


def step(state_dir: str) -> int | None:
    """The step bar number of the page the owner last opened, or None."""
    value = _read_json(_path(state_dir)).get("step")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def chosen(state_dir: str) -> frozenset[str]:
    """The steps whose choice the owner saved (empty when unreadable)."""
    keys = _read_json(_path(state_dir)).get("chosen")
    return frozenset(k for k in keys if isinstance(k, str)) if isinstance(keys, list) else frozenset()


def _stamp(field: str, now: int | None, requires: str | None = None) -> Callable[[dict[str, Any]], bool]:
    def change(data: dict[str, Any]) -> bool:
        if field in data or (requires is not None and requires not in data):
            return False
        data[field] = int(time.time()) if now is None else int(now)
        return True
    return change


def mark_choices_done(state_dir: str, now: int | None = None) -> None:
    """The owner reached the last page: the frame may show its picture."""
    _change(state_dir, _stamp("choices_done_at", now))


def shows_continue(state_dir: str) -> bool:
    """True while the frame should show the "continue on your phone"
    screen: its wizard is open and the owner has not reached the last page."""
    data = _read_json(_path(state_dir))
    return (isinstance(data.get("started_at"), int) and "finished_at" not in data
            and "choices_done_at" not in data)


def note_first_image(state_dir: str, now: int | None = None) -> None:
    """The device server served the frame's own picture after the choices;
    the first such serving is kept."""
    _change(state_dir, _stamp("first_image_at", now, requires="choices_done_at"))


def first_image_shown(state_dir: str) -> bool:
    return "first_image_at" in _read_json(_path(state_dir))


def choices_done_at(state_dir: str) -> int | None:
    """When the owner reached the last page, or None."""
    value = _read_json(_path(state_dir)).get("choices_done_at")
    return value if isinstance(value, int) else None


def wants_fast(state_dir: str) -> bool:
    """True while the frame's wizard is open and its first picture after
    the choices was not served yet."""
    data = _read_json(_path(state_dir))
    return (isinstance(data.get("started_at"), int) and "finished_at" not in data
            and "first_image_at" not in data)


def fast_from(state_dir: str) -> int | None:
    """When the frame's fast check-ins started, or None."""
    value = _read_json(_path(state_dir)).get("fast_from")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def mark_fast_from(state_dir: str, now: int | None = None) -> None:
    """The frame's fast check-ins start now (kept when already started).
    Raises OSError when the file cannot be written."""
    _change(state_dir, _stamp("fast_from", now))
