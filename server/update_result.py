# SPDX-License-Identifier: AGPL-3.0-only
"""How a frame's last firmware installation ended, as far as its picture is
concerned: one small JSON file in the frame's own state directory.

The device server writes it from the frame's X-Ota-Result header: an
installed release is DONE, a rollback or any counted failure is FAILED. The
next picture then carries a band (`server.result_band`), green or red, on
one picture only and within a day of the result. The file holds a kind, a
version, a time and a flag.
"""
import json
import os
import time
from typing import NamedTuple

from server.atomic_io import atomic_write
from server.firmware.versions import COUNTED_FAILURES, VERSION_MAX_LEN

FILE_NAME = "update_result.json"

DONE = "update_done"
FAILED = "update_failed"
KINDS = (DONE, FAILED)

# A result the frame did not show within a day is no longer news.
BAND_S = 24 * 3600


class Result(NamedTuple):
    kind: str
    version: str
    at: int
    banded: bool


def _path(state_dir: str) -> str:
    return os.path.join(state_dir, FILE_NAME)


def kind_for(token: str) -> str | None:
    """The band kind an X-Ota-Result token asks for, or None for a token
    that ends nothing (a trial boot, a deferral for the battery)."""
    if token == "installed":
        return DONE
    return FAILED if token in COUNTED_FAILURES else None


def read(state_dir: str) -> Result | None:
    """The stored result, or None when there is none or the file is not a
    valid one. Never raises."""
    try:
        with open(_path(state_dir), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    kind, version, at, banded = (
        data.get("kind"), data.get("version"), data.get("at"), data.get("banded"))
    if kind not in KINDS or not isinstance(banded, bool):
        return None
    if not isinstance(version, str) or not 0 < len(version) <= VERSION_MAX_LEN:
        return None
    if isinstance(at, bool) or not isinstance(at, int) or at <= 0:
        return None
    return Result(kind, version, at, banded)


def _write(state_dir: str, result: Result) -> None:
    atomic_write(_path(state_dir), json.dumps(result._asdict(), sort_keys=True))


def note_result(
    state_dir: str, token: str, version: str, now: float | None = None
) -> Result | None:
    """Stores the result one X-Ota-Result reports, not yet shown. None, with
    nothing written, for a token that asks for no band. Raises OSError when
    the file cannot be written."""
    kind = kind_for(token)
    if kind is None:
        return None
    result = Result(kind, version, int(time.time() if now is None else now), False)
    _write(state_dir, result)
    return result


def band_due(result: Result | None, now: float | None = None) -> str | None:
    """The band the next picture carries: the result's kind until it was
    shown once, and for a day at most."""
    if result is None or result.banded:
        return None
    now = time.time() if now is None else now
    return result.kind if now - result.at < BAND_S else None


def mark_banded(state_dir: str, result: Result) -> None:
    """Records that the band was served, so the picture after it is plain
    again. Never raises: a flag that cannot be written costs one more
    picture with the band."""
    if result.banded:
        return
    try:
        _write(state_dir, result._replace(banded=True))
    except OSError:
        pass
