# SPDX-License-Identifier: AGPL-3.0-only
"""How a frame's last Wi-Fi setup ended, one small JSON file in the frame's
own state directory.

The device server writes it from the frame's X-Diag report: `wf` says a
network entered on the frame's setup page was refused (with its Wi-Fi reason
code), `wn` says the check-in came over a network just entered there. The
picture then carries a band (`server.result_band`): red for a refusal until
someone acknowledges it on the site or a day has passed, green for a new
network on one picture only. The companion and the Console read it for the
Wi-Fi row. The file holds a kind, two times, a reason code, a language and a
flag; never a network name or a password, which never reach the server.
"""
import json
import os
import time
from typing import NamedTuple

from server.atomic_io import atomic_write

FILE_NAME = "wifi_setup_result.json"

REFUSED = "refused"
JOINED = "joined"
KINDS = (REFUSED, JOINED)
LANGS = ("fr", "en")
DEFAULT_LANG = "fr"

# A refusal nobody acknowledged stops showing on the picture after a day.
REFUSED_BAND_S = 24 * 3600
# How long the site still says the frame joined its new network.
JOINED_SHOWN_S = 3600
# The picture with the green band is replaced this soon by a plain one: it
# only confirms what the person just did. The red band keeps the frame's
# usual rhythm, so it stays up long enough to be seen.
JOINED_BAND_SLEEP_S = 90

_REASON_MAX = 255


class Result(NamedTuple):
    kind: str
    at: int
    reason: int | None
    lang: str
    banded: bool


def _path(state_dir: str) -> str:
    return os.path.join(state_dir, FILE_NAME)


def _plain_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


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
    kind, at, reason = data.get("kind"), data.get("at"), data.get("reason")
    lang, banded = data.get("lang"), data.get("banded")
    if kind not in KINDS or not _plain_int(at) or at <= 0:
        return None
    if reason is not None and not (_plain_int(reason) and 0 <= reason <= _REASON_MAX):
        return None
    if lang not in LANGS or not isinstance(banded, bool):
        return None
    return Result(kind, at, reason, lang, banded)


def _write(state_dir: str, result: Result) -> None:
    atomic_write(_path(state_dir), json.dumps(result._asdict(), sort_keys=True))


def note_report(
    state_dir: str, columns: dict, lang: str | None, now: float | None = None
) -> Result | None:
    """Stores what one valid X-Diag report says about the last setup (the
    parsed `columns` of `server.diag_report`), in `lang` (the language of
    whoever asked for the change, French when unknown). A check-in over the
    new network wins over a refusal reported with it. None, with nothing
    written, when the report says neither. Raises OSError when the file
    cannot be written."""
    at = int(time.time() if now is None else now)
    lang = lang if lang in LANGS else DEFAULT_LANG
    if columns.get("diag_wifi_new") == 1:
        result = Result(JOINED, at, None, lang, False)
    elif _plain_int(columns.get("diag_wifi_refused")):
        result = Result(REFUSED, at, columns["diag_wifi_refused"], lang, False)
    else:
        return None
    _write(state_dir, result)
    return result


def band_due(result: Result | None, now: float | None = None) -> str | None:
    """The band the next picture carries: REFUSED within a day of the
    refusal, JOINED once, else None."""
    if result is None:
        return None
    now = time.time() if now is None else now
    if result.kind == REFUSED:
        return REFUSED if now - result.at < REFUSED_BAND_S else None
    return None if result.banded else JOINED


def band_sleep_s(kind: str | None, sleep_s: int) -> int:
    """sleep_s for the answer whose picture carries band kind: at most
    JOINED_BAND_SLEEP_S under the green band, unchanged otherwise."""
    return min(sleep_s, JOINED_BAND_SLEEP_S) if kind == JOINED else sleep_s


def mark_banded(state_dir: str, result: Result) -> None:
    """Records that the green band was served, so the picture after it is
    plain again. Never raises: a flag that cannot be written costs one more
    picture with the band."""
    if result.kind != JOINED or result.banded:
        return
    try:
        _write(state_dir, result._replace(banded=True))
    except OSError:
        pass


def site_state(result: Result | None, now: float | None = None) -> str | None:
    """What the Wi-Fi row shows: REFUSED until acknowledged, JOINED for an
    hour after the new network, else None."""
    if result is None:
        return None
    now = time.time() if now is None else now
    if result.kind == REFUSED:
        return REFUSED
    return JOINED if now - result.at < JOINED_SHOWN_S else None


def clear(state_dir: str) -> bool:
    """Forgets the result (an acknowledgement, or a new request). True when
    there was one. Raises OSError when it cannot be removed."""
    try:
        os.unlink(_path(state_dir))
    except FileNotFoundError:
        return False
    return True
