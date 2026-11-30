# SPDX-License-Identifier: AGPL-3.0-only
"""Maps a fleet.db `state_path` to a directory under the state root.

Leaf module: stdlib plus `server.atomic_io` and `server.panel_format`.
It is the only code that decides which directory a device may use.

Security invariant: a device directory comes from a validated `state_path`
(either "." for the live frame or "devices/<id>") and never from request
text. The shape check runs first and no string that failed it is ever
joined onto a path; the resolved directory must additionally stay inside
`<root>/devices` once symlinks are followed, and a symlinked device
directory is refused outright (the backup refuses symlinks too, so one is
never legitimate).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys

# Same repo-root sys.path bootstrap as server/fleet_db.py.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from server import atomic_io, panel_format  # noqa: E402

LIVE_STATE_PATH = "."
DEVICES_DIRNAME = "devices"
PANEL_FILENAME = "panel.bin"
CONFIG_FILENAME = "device_config.json"

# The wake interval a new frame starts with (15 minutes). It is written into
# the new frame's own config only; a frame that already exists keeps whatever
# it has stored, or the deployed default when it stores nothing.
NEW_FRAME_WAKE_INTERVAL_S = 900
# Root file naming the MACs that share the live frame's state directory.
# It is the only record of which frame is the live one that survives an
# unreadable fleet.db, so BYOS can refuse every other MAC instead of
# serving it the live image. Absent on an install that never had a
# per-device directory; the previous release ignores it.
LIVE_MACS_FILENAME = "live_frame_macs.json"
# `\Z` (not `$`) so a trailing newline cannot slip through.
DEVICE_ID_RE = re.compile(r"\Ad_[0-9a-f]{8}\Z")

_DEVICE_PATH_PREFIX = DEVICES_DIRNAME + "/"


def is_valid_device_id(value: str) -> bool:
    return DEVICE_ID_RE.match(value) is not None


def state_path_for(device_id: str) -> str:
    """The state_path a device with this id stores in fleet.db."""
    if not is_valid_device_id(device_id):
        raise ValueError(f"invalid device id: {device_id!r}")
    return _DEVICE_PATH_PREFIX + device_id


def valid_state_path(state_path: str) -> bool:
    """Pure shape check: "." or "devices/<id>". Touches no filesystem."""
    if state_path == LIVE_STATE_PATH:
        return True
    if not state_path.startswith(_DEVICE_PATH_PREFIX):
        return False
    return is_valid_device_id(state_path[len(_DEVICE_PATH_PREFIX):])


def fleet_root_for(state_dir: str) -> str:
    """The fleet root a frame's state directory belongs to.

    A per-frame directory (`<root>/devices/<id>`) maps to `<root>`; any other
    directory, the live frame's included, is its own root. Pure shape check:
    the result is `state_dir` itself or `state_dir` with its two trailing
    segments removed, and nothing is read from the filesystem.
    """
    if not isinstance(state_dir, str) or not state_dir:
        return state_dir
    stripped = state_dir.rstrip("/")
    parent, leaf = os.path.split(stripped)
    if not is_valid_device_id(leaf):
        return state_dir
    root, parent_name = os.path.split(parent.rstrip("/"))
    if parent_name != DEVICES_DIRNAME:
        return state_dir
    if not root:
        return "/" if parent.startswith("/") else "."
    return root


def real_devices_dir(root: str) -> str:
    """The resolved `<root>/devices` directory; a caller resolving many
    state paths in a row computes it once and passes it to resolve_state_dir."""
    return os.path.realpath(os.path.join(root, DEVICES_DIRNAME))


def resolve_state_dir(root: str, state_path: str, real_devices: str | None = None) -> str:
    """Return the directory for `state_path` under `root`.

    Raises ValueError for a bad shape, a symlinked device directory, or a
    directory that would resolve outside `<root>/devices`. `real_devices` is
    `real_devices_dir(root)` when the caller already has it.
    """
    if not valid_state_path(state_path):
        raise ValueError(f"invalid state_path: {state_path!r}")
    if state_path == LIVE_STATE_PATH:
        return root
    device_id = state_path[len(_DEVICE_PATH_PREFIX):]
    candidate = os.path.join(root, DEVICES_DIRNAME, device_id)
    if real_devices is None:
        real_devices = real_devices_dir(root)
    # The id is one plain path segment (DEVICE_ID_RE), so below the resolved
    # devices directory the candidate resolves to itself unless it is a link.
    if os.path.islink(candidate):
        real_candidate = os.path.realpath(candidate)
    else:
        real_candidate = os.path.join(real_devices, device_id)
    if real_candidate != os.path.join(real_devices, device_id):
        raise ValueError(f"state_path escapes the devices directory: {state_path!r}")
    if os.path.commonpath([real_devices, real_candidate]) != real_devices:
        raise ValueError(f"state_path escapes the devices directory: {state_path!r}")
    return candidate


def _seed_if_absent(path: str, data: bytes) -> None:
    if not os.path.exists(path):
        atomic_io.atomic_write(path, data)


def provision_device_dir(
    root: str,
    device_id: str,
    width: int,
    height: int,
    fill: int | None = None,
) -> str:
    """Create `<root>/devices/<id>/` with a seeded config and panel.

    The seeded config holds the new-frame wake interval
    (`NEW_FRAME_WAKE_INTERVAL_S`) and nothing else.

    The panel is two pixels per byte, `(width // 2) * height` bytes, each
    byte `fill` (default: the white nibble in both halves). Existing files
    are never overwritten and nothing else is created. Returns the
    directory.
    """
    directory = os.path.join(root, DEVICES_DIRNAME, device_id)
    state_path_for(device_id)  # validates the id before any filesystem write
    os.makedirs(directory, exist_ok=True)
    if fill is None:
        fill = (panel_format.WHITE << 4) | panel_format.WHITE
    _seed_if_absent(
        os.path.join(directory, CONFIG_FILENAME),
        (json.dumps({"wake_interval_s": NEW_FRAME_WAKE_INTERVAL_S}) + "\n").encode("ascii"))
    _seed_if_absent(
        os.path.join(directory, PANEL_FILENAME),
        bytes([fill]) * ((width // 2) * height),
    )
    return directory


def wipe_device_dir(root: str, state_path: str) -> None:
    """Remove a device's whole directory tree; a missing directory is fine.

    The live path "." is refused (it is the state root). The path goes
    through `resolve_state_dir`, so a bad shape, a symlinked directory or
    an escape raises ValueError before anything is deleted. The tree is
    removed wholesale, never file by file, so a file a later release adds
    is wiped too.
    """
    if state_path == LIVE_STATE_PATH:
        raise ValueError("refusing to wipe the live state directory")
    directory = resolve_state_dir(root, state_path)
    if os.path.lexists(directory):
        shutil.rmtree(directory)


def devices_dir_exists(root: str) -> bool:
    """True when `<root>/devices` exists in any form (even a dangling
    symlink or an unreadable entry): the install has per-device state.
    """
    return os.path.lexists(os.path.join(root, DEVICES_DIRNAME))


HISTORY_FILENAME = "history.db"


def _is_real_file(path: str) -> bool:
    return os.path.isfile(path) and not os.path.islink(path)


def history_state_dirs(root: str) -> list[tuple[str, str]]:
    """(label, state directory) of every real battery history under `root`:
    the root's own `history.db` first (the live frame), then
    `devices/<id>/history.db` in id order.

    Driven by the filesystem, not by fleet.db, so a frame whose row is gone
    still has its file bounded. A symlinked `devices` directory, a symlinked
    frame directory or `history.db`, a name that is not a frame id and a
    directory without a history file are skipped; no link is ever followed.
    """
    found: list[tuple[str, str]] = []
    if _is_real_file(os.path.join(root, HISTORY_FILENAME)):
        found.append((HISTORY_FILENAME, root))
    devices = os.path.join(root, DEVICES_DIRNAME)
    if os.path.islink(devices) or not os.path.isdir(devices):
        return found
    for name in sorted(os.listdir(devices)):
        directory = os.path.join(devices, name)
        if (is_valid_device_id(name) and not os.path.islink(directory)
                and os.path.isdir(directory)
                and _is_real_file(os.path.join(directory, HISTORY_FILENAME))):
            found.append((f"{DEVICES_DIRNAME}/{name}/{HISTORY_FILENAME}", directory))
    return found


def read_live_macs(root: str) -> frozenset[str] | None:
    """The recorded live-frame MACs, or None when the record is absent or
    unusable. Never raises.
    """
    try:
        with open(os.path.join(root, LIVE_MACS_FILENAME), encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None
    macs = doc.get("macs") if isinstance(doc, dict) else None
    if not isinstance(macs, list) or not all(isinstance(m, str) for m in macs):
        return None
    return frozenset(macs)


def record_live_macs(root: str, macs: frozenset[str] | set[str]) -> None:
    """Replace the live-frame record with `macs`, the live set as it is now:
    a MAC that is no longer live leaves the record at this write. The file
    is rewritten only when its content changes; an unreadable existing
    record is replaced. Raises OSError when the write fails.
    """
    wanted = frozenset(macs)
    if read_live_macs(root) == wanted:
        return
    data = json.dumps({"macs": sorted(wanted)}, indent=2) + "\n"
    atomic_io.atomic_write(os.path.join(root, LIVE_MACS_FILENAME), data.encode("utf-8"))
