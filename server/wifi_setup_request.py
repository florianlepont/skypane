# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's pending "Change Wi-Fi" request, one small JSON file in the
frame's own state directory.

The companion and the console write it (`request`) or remove it
(`cancel`); the device server takes it (`take`) when it answers a display
request with 200 from a firmware that has the `wifi_setup` capability, adds
`"wifi_setup": true` to that answer and removes the file, so the request
reaches the frame once. Taking it leaves a second small file (`HANDED_NAME`)
saying when it was handed over, so the site can show that it waits for the frame to
come back on a network; the next request replaces it. The file holds when the request was made, the
address of who made it and their site language (for the band the picture
then carries, `server.wifi_setup_result`), nothing about any network: the
network and its password are typed on the frame's own page and never reach
the server. A new request forgets how the last setup ended.
"""
import json
import os
import time
from typing import NamedTuple

from server import wifi_setup_result
from server.atomic_io import atomic_write
from server.firmware import versions

FILE_NAME = "wifi_setup_request.json"
HANDED_NAME = "wifi_setup_handed.json"
CAPABILITY = "wifi_setup"
# How long a frame's setup screen stays open after the check-in that hands it a
# request: the firmware's setup window (600 s) plus the time to draw the screen.
SETUP_OPEN_S = 600 + 60
_ACTOR_MAX = 320


class Request(NamedTuple):
    requested_at: int
    requested_by: str
    lang: str = wifi_setup_result.DEFAULT_LANG


def _lang(value: object) -> str:
    if isinstance(value, str) and value in wifi_setup_result.LANGS:
        return value
    return wifi_setup_result.DEFAULT_LANG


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
    return Request(at, by, _lang(data.get("lang")))


def request(
    state_dir: str, actor: str, now: float | None = None, lang: str | None = None
) -> Request:
    """Records a request by `actor` (an address, or "" when unknown) whose
    site is in `lang`, replacing any earlier one and forgetting how the last
    setup ended. Raises OSError when it cannot be written."""
    made = Request(
        int(time.time() if now is None else now), str(actor)[:_ACTOR_MAX], _lang(lang))
    atomic_write(_path(state_dir), json.dumps(made._asdict(), sort_keys=True))
    _forget_handed(state_dir)
    wifi_setup_result.clear(state_dir)
    return made


def _forget_handed(state_dir: str) -> None:
    try:
        os.unlink(_handed_path(state_dir))
    except OSError:
        pass


def _handed(state_dir: str) -> dict:
    try:
        with open(_handed_path(state_dir), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def handed_lang(state_dir: str) -> str:
    """The site language of whoever made the request last handed to the
    frame, French when unknown. Never raises."""
    return _lang(_handed(state_dir).get("lang"))


def handed_at(state_dir: str) -> int | None:
    """When the last request was handed to the frame (epoch seconds), or None when none
    was or the file is not a valid one. Never raises."""
    at = _handed(state_dir).get("handed_at")
    if isinstance(at, bool) or not isinstance(at, int) or at <= 0:
        return None
    return at


def setup_open(state_dir: str, last_check_in: float, now: float) -> bool:
    """Whether the frame is on the setup screen a request opened: one was handed
    at its last check-in (`last_check_in`, epoch seconds) and its window, with
    one minute's margin, has not run out at `now`. Never raises."""
    handed = handed_at(state_dir)
    return (handed is not None and handed >= last_check_in - 60
            and now <= handed + SETUP_OPEN_S + 60)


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
    pending = read(state_dir)
    if not versions.has_capability(fw_version, CAPABILITY) or pending is None:
        return False
    try:
        taken = cancel(state_dir)
    except OSError:
        return False
    if taken:
        try:
            atomic_write(_handed_path(state_dir), json.dumps(
                {"handed_at": int(time.time() if now is None else now),
                 "lang": pending.lang}))
        except OSError:
            pass
    return taken
