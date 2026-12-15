# SPDX-License-Identifier: AGPL-3.0-only
"""Strict parser for the X-Diag request header.

The value comes from a device and is untrusted: a semicolon-separated
`key=value` list of counters and codes. Any rule violation drops the whole
header (None), never a partial result, so a forged or truncated value can
only ever store NULL diagnostic columns. The raw value is never logged or
echoed.

The grammar (version 1) is a closed allow-list: every key is named in
`FIELDS` (plus `v` and `fw`), every integer has an inclusive bound, and every
token comes from a closed vocabulary. Nothing in it can carry a network
name, an address, a location, a password or free text. `v=1` is required,
every other key is optional and may appear once. The ring `fw` holds the
last failed wakes as `step:backoff` entries, newest last.

The firmware formatter compiles against the same table: a CI test builds a
reference formatter with the host compiler and feeds its output here. A
new key or token is added on the server first, never on the firmware first.

Stdlib only; leaf module.
"""
import re
from typing import NamedTuple, Optional

# Single server-side source of truth for the header size cap. It must equal
# the firmware formatter's cap, and a CI check compares the two. The worst
# case with every field at its bound is 159 bytes, so the cap never refuses
# a legitimate frame and leaves room for later keys under a new version.
DIAG_MAX_BYTES = 256

DIAG_VERSION = 1

# The ring keeps this many of the most recent failed wakes.
RING_MAX_ENTRIES = 4

_BACKOFF_MAX = 65535

# The `poll fail step=` tokens of the firmware log-line contract.
STEP_TOKENS: tuple[str, ...] = (
    "wifi", "http", "status", "json", "download", "verify", "blit", "auth",
    "enrol", "secret", "config", "reset", "deadline", "nvs", "ota",
)

# Where the previous wake crashed: no crash, during boot, or a step.
STAGE_TOKENS: tuple[str, ...] = ("none", "boot") + STEP_TOKENS


class DiagField(NamedTuple):
    """One scalar key of the header: its stored column and its rule."""

    key: str
    column: str
    kind: str  # "int" or "token"
    bound: int  # inclusive upper bound of an integer (lower bound is 0)
    tokens: tuple[str, ...]  # the closed vocabulary of a token


FIELDS: tuple[DiagField, ...] = (
    DiagField("cs", "diag_crash_stage", "token", 0, STAGE_TOKENS),
    DiagField("rr", "diag_reset_reason", "int", 31, ()),
    DiagField("rc", "diag_reset_count", "int", 65535, ()),
    DiagField("hi", "diag_heap_min", "int", 1_048_576, ()),
    DiagField("hp", "diag_psram_min", "int", 33_554_432, ()),
    DiagField("wr", "diag_wifi_reason", "int", 255, ()),
    DiagField("ch", "diag_wifi_channel", "int", 14, ()),
    DiagField("pb", "diag_panel_busy", "int", 65535, ()),
    DiagField("pd", "diag_panel_driver", "int", 65535, ()),
    # A network entered on the frame's setup page that it could not join:
    # the Wi-Fi reason code of the refusal, sent once.
    DiagField("wf", "diag_wifi_refused", "int", 255, ()),
    # 1 on the check-in made over a network just entered on the setup page,
    # the one whose 200 makes the frame keep it.
    DiagField("wn", "diag_wifi_new", "int", 1, ()),
)

# Stored column names and SQL types, in header order.
DIAG_COLUMNS: tuple[str, ...] = tuple(field.column for field in FIELDS)
DIAG_COLUMN_TYPES: dict[str, str] = {
    field.column: ("TEXT" if field.kind == "token" else "INTEGER")
    for field in FIELDS
}

_BY_KEY: dict[str, DiagField] = {field.key: field for field in FIELDS}
_VERSION_KEY = "v"
_RING_KEY = "fw"


class DiagReport(NamedTuple):
    """What a valid header carries: the columns of the keys present and the
    failed-wake ring (step token, backoff count), newest last."""

    columns: dict[str, int | str]
    failed_wakes: tuple[tuple[str, int], ...]


# ASCII digits only (str.isdigit() accepts other scripts); at most ten, so
# int() never sees an unbounded string.
_DIGITS_RE = re.compile(r"[0-9]{1,10}", re.ASCII)
_PAIR_RE = re.compile(r"([a-z]{1,2})=([^;]*)", re.ASCII)


def _bounded_int(raw: str, bound: int) -> Optional[int]:
    """`raw` as an integer in 0..bound, or None."""
    if _DIGITS_RE.fullmatch(raw) is None:
        return None
    value = int(raw)
    return value if value <= bound else None


def _parse_scalar(
    field: DiagField, raw: str, columns: dict[str, int | str]
) -> bool:
    """Store the value of one scalar key into `columns`; False on a
    violation of the field's rule."""
    if field.kind == "token":
        if raw not in field.tokens:
            return False
        columns[field.column] = raw
        return True
    number = _bounded_int(raw, field.bound)
    if number is None:
        return False
    columns[field.column] = number
    return True


def _parse_ring(raw: str) -> Optional[tuple[tuple[str, int], ...]]:
    """The `step:backoff` entries of an `fw` value, or None when it is
    empty, too long or holds an entry that breaks a rule."""
    entries = raw.split(",")
    if not raw or len(entries) > RING_MAX_ENTRIES:
        return None
    ring: list[tuple[str, int]] = []
    for entry in entries:
        parts = entry.split(":")
        if len(parts) != 2 or parts[0] not in STEP_TOKENS:
            return None
        backoff = _bounded_int(parts[1], _BACKOFF_MAX)
        if backoff is None:
            return None
        ring.append((parts[0], backoff))
    return tuple(ring)


def _apply_segment(
    segment: str,
    columns: dict[str, int | str],
    seen: set[str],
    ring: list[tuple[str, int]],
) -> bool:
    """Apply one `key=value` segment; False when it violates a rule."""
    match = _PAIR_RE.fullmatch(segment)
    if match is None:
        return False
    key, raw = match.group(1), match.group(2)
    if key in seen:
        return False
    seen.add(key)
    if key == _VERSION_KEY:
        return raw == str(DIAG_VERSION)
    if key == _RING_KEY:
        parsed = _parse_ring(raw)
        if parsed is None:
            return False
        ring.extend(parsed)
        return True
    field = _BY_KEY.get(key)
    return field is not None and _parse_scalar(field, raw, columns)


def parse_diag(value: object) -> Optional[DiagReport]:
    """The report carried by an X-Diag value, or None when any rule is
    violated. `v` must be present and equal to 1; it is validated and not
    returned. `v=1` alone is a valid, empty report. Never raises.
    """
    if not isinstance(value, str) or not value or not value.isascii():
        return None
    if len(value) > DIAG_MAX_BYTES:
        return None
    columns: dict[str, int | str] = {}
    ring: list[tuple[str, int]] = []
    seen: set[str] = set()
    for segment in value.split(";"):
        if not _apply_segment(segment, columns, seen, ring):
            return None
    if _VERSION_KEY not in seen:
        return None
    return DiagReport(columns, tuple(ring))
