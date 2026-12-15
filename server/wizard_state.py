# SPDX-License-Identifier: AGPL-3.0-only
"""Whether a frame is in its getting-started wizard, and what it has chosen.

A frame claimed from its welcome link gets `wizard.json` in its own
directory: `{"started_at": <unix s>}`. The wizard is open while that file
exists without `finished_at`; reaching its end adds `finished_at`, so the
wizard never comes back even if a choice is later cleared. A frame claimed
any other way never has the file and never shows the wizard.

The steps themselves are not stored here: each is read from the real
setting it writes (`chosen_keys` reads which of them the frame's config file
holds), so a choice made on the normal settings pages counts too.
"""
from __future__ import annotations

import json
import os
import time

from server import atomic_io, device_dirs

WIZARD_FILENAME = "wizard.json"

# The config keys the wizard's own steps write; a key counts as chosen as
# soon as the frame's config file holds it, whatever its value.
DETECTION_KEY = "detection"
LAYOUT_KEY = "layout"
THEME_KEY = "theme"


def _path(state_dir: str) -> str:
    return os.path.join(state_dir, WIZARD_FILENAME)


def _read_json(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def start(state_dir: str, now: int | None = None) -> None:
    """Open the wizard for the frame in `state_dir` (a fresh claim)."""
    started = int(time.time()) if now is None else int(now)
    atomic_io.atomic_write(
        _path(state_dir), json.dumps({"started_at": started}) + "\n", mode=0o600)


def is_open(state_dir: str) -> bool:
    """True while the frame's wizard is started and not finished."""
    data = _read_json(_path(state_dir))
    return isinstance(data.get("started_at"), int) and "finished_at" not in data


def finish(state_dir: str, now: int | None = None) -> None:
    """Close the frame's wizard for good; a frame with no wizard is left alone."""
    data = _read_json(_path(state_dir))
    if not isinstance(data.get("started_at"), int) or "finished_at" in data:
        return
    data["finished_at"] = int(time.time()) if now is None else int(now)
    atomic_io.atomic_write(_path(state_dir), json.dumps(data) + "\n", mode=0o600)


def chosen_keys(state_dir: str) -> frozenset[str]:
    """The top-level keys of the frame's config file (empty when unreadable)."""
    return frozenset(_read_json(os.path.join(state_dir, device_dirs.CONFIG_FILENAME)))
