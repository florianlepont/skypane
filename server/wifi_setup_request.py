# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's pending "Change Wi-Fi" request, one small JSON file in the
frame's own state directory.

The companion and the console write it (`request`) or remove it
(`cancel`); the device server takes it (`take`) when it answers a display
request with 200 from a firmware that has the `wifi_setup` capability, adds
`"wifi_setup": true` to that answer and removes the file, so the request
reaches the frame once. Taking it leaves a second small file (`HANDED_NAME`)
saying when it was handed over, so the site can show that it waits for the frame to
come back on a network; the next request replaces it. The file holds when the request was made and the
address of who made it, nothing about any network: the network and its
password are typed on the frame's own page and never reach the server.
"""
import json
import os
import time
from typing import NamedTuple

from server.atomic_io import atomic_write
from server.firmware import versions

FILE_NAME = "wifi_setup_request.json"
HANDED_NAME = "wifi_setup_handed.json"
CAPABILITY = "wifi_setup"
_ACTOR_MAX = 320


class Request(NamedTuple):
    requested_at: int
    requested_by: str


def _path(state_dir: str) -> str:
    return os.path.join(state_dir, FILE_NAME)


def _handed_path(state_dir: str) -> str:
    return os.path.join(state_dir, HANDED_NAME)


def read(state_dir: str) -> Request | None:
    """The pending request, or None when there is none or the file is not
    a valid one. Never raises."""
    try:
        with open(_path(state_dir), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    at, by = data.get("requested_at"), data.get("requested_by")
    if isinstance(at, bool) or not isinstance(at, int) or at <= 0:
        return None
    if not isinstance(by, str) or len(by) > _ACTOR_MAX:
        return None
    return Request(at, by)


def request(state_dir: str, actor: str, now: float | None = None) -> Request:
    """Records a request by `actor` (an address, or "" when unknown),
    replacing any earlier one. Raises OSError when it cannot be written."""
    made = Request(int(time.time() if now is None else now), str(actor)[:_ACTOR_MAX])
    atomic_write(_path(state_dir), json.dumps(made._asdict(), sort_keys=True))
    _forget_handed(state_dir)
    return made


def _forget_handed(state_dir: str) -> None:
    try:
        os.unlink(_handed_path(state_dir))
    except OSError:
        pass


def handed_at(state_dir: str) -> int | None:
    """When the last request was handed to the frame (epoch seconds), or None when none
    was or the file is not a valid one. Never raises."""
    try:
        with open(_handed_path(state_dir), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    at = data.get("handed_at") if isinstance(data, dict) else None
    if isinstance(at, bool) or not isinstance(at, int) or at <= 0:
        return None
    return at


def cancel(state_dir: str) -> bool:
    """Removes the pending request. True when there was one."""
    try:
        os.unlink(_path(state_dir))
    except FileNotFoundError:
        return False
    return True


def take(state_dir: str, fw_version: object, now: float | None = None) -> bool:
    """True, with the request removed and the handover time recorded, when one is
    pending and `fw_version` has the capability; False otherwise, the request left in
    place for a firmware that cannot act on it yet. Never raises: a file that cannot be
    removed is not sent, so it is never sent twice. A handover time that cannot be
    written only costs the site its waiting state."""
    if not versions.has_capability(fw_version, CAPABILITY) or read(state_dir) is None:
        return False
    try:
        taken = cancel(state_dir)
    except OSError:
        return False
    if taken:
        try:
            atomic_write(_handed_path(state_dir), json.dumps(
                {"handed_at": int(time.time() if now is None else now)}))
        except OSError:
            pass
    return taken
