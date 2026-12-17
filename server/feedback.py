# SPDX-License-Identifier: AGPL-3.0-only
"""The tester feedback store in fleet.db: message rules, the per-person and
global daily limits, the unread/read/done status, the invitation dismissals
and the 12-month retention.

Security invariants:
- The message is stored as typed (after normalisation) and escaped only
  where it is rendered; nothing here formats it as markup or a link.
- `state_json` is built by the caller from an allow-list of frame health
  fields; it never carries an SSID, BSSID, IP address or location. This
  module stores it verbatim and never adds to it.
- Every statement uses bound parameters; table and column names are fixed
  in this module.
- Readers ignore rows older than the retention, so a missed nightly prune
  changes nothing anyone can see.
"""
from __future__ import annotations

import sqlite3
import unicodedata
from typing import NamedTuple

from server import fleet_db

FEEDBACK_RETENTION_DAYS = 365
MAX_MESSAGE_CHARS = 1000
PER_DAY = 5
GLOBAL_PER_DAY = 200
PAGE_SIZE = 50

UNREAD = "unread"
READ = "read"
DONE = "done"

EMPTY = "empty"
TOO_LONG = "too_long"
INVALID = "invalid"

_DAY_SECONDS = 86400
_ALLOWED_CONTROLS = frozenset("\n\t")

_SELECT = (
    "SELECT f.id, f.user_id, f.device_id, f.frame_name, f.message, f.state_json,"
    " f.status, f.created_at, f.read_at, f.done_at,"
    " COALESCE(u.first_name, '') AS first_name,"
    " COALESCE(u.last_name, '') AS last_name, u.email AS email"
    " FROM feedback f JOIN users u ON u.id = f.user_id"
)


class RateLimited(Exception):
    """The sender, or everyone together, reached the daily limit."""


class InvalidMessage(ValueError):
    """The message breaks a rule; `error` is EMPTY, TOO_LONG or INVALID."""

    def __init__(self, error: str) -> None:
        super().__init__(error)
        self.error = error


class FeedbackRow(NamedTuple):
    id: int
    user_id: int
    device_id: str
    frame_name: str
    message: str
    state_json: str
    status: str
    created_at: int
    read_at: int | None
    done_at: int | None
    first_name: str
    last_name: str
    email: str


def _cutoff(now: int) -> int:
    """Oldest created_at still kept at `now` (epoch seconds)."""
    return now - FEEDBACK_RETENTION_DAYS * _DAY_SECONDS


def normalise_message(raw: str) -> str | None:
    """Trimmed, NFC, LF-only text; None when it holds a control character
    other than newline and tab. An empty result is returned as ""."""
    text = unicodedata.normalize("NFC", raw).replace("\r\n", "\n").replace("\r", "\n")
    text = text.strip()
    for char in text:
        if char not in _ALLOWED_CONTROLS and unicodedata.category(char) == "Cc":
            return None
    return text


def check_message(raw: str) -> tuple[str | None, str | None]:
    """(normalised text, None) when the message may be stored, else
    (None, error word). Length counts characters, not bytes."""
    text = normalise_message(raw)
    if text is None:
        return None, INVALID
    if not text:
        return None, EMPTY
    if len(text) > MAX_MESSAGE_CHARS:
        return None, TOO_LONG
    return text, None


def _count_since(conn: sqlite3.Connection, since: int, user_id: int | None) -> int:
    if user_id is None:
        row = conn.execute(
            "SELECT COUNT(*) FROM feedback WHERE created_at > ?", (since,)).fetchone()
    else:
        row = conn.execute(
            "SELECT COUNT(*) FROM feedback WHERE user_id = ? AND created_at > ?",
            (user_id, since)).fetchone()
    return int(row[0])


def add(conn: sqlite3.Connection, user_id: int, device_id: str, frame_name: str,
        message: str, state_json: str, now: int) -> int:
    """Store one message and return its id.

    Raises InvalidMessage when the text breaks a rule and RateLimited when
    the sender already sent PER_DAY messages, or everyone GLOBAL_PER_DAY,
    in the last 24 hours. The counts and the insert share one BEGIN
    IMMEDIATE transaction, so two concurrent sends cannot both pass. The
    invitation for this person and frame is marked done at the same time.
    """
    text, error = check_message(message)
    if text is None:
        raise InvalidMessage(error or INVALID)
    since = now - _DAY_SECONDS
    with fleet_db.transaction(conn):
        if _count_since(conn, since, user_id) >= PER_DAY:
            raise RateLimited("per-person daily limit")
        if _count_since(conn, since, None) >= GLOBAL_PER_DAY:
            raise RateLimited("global daily limit")
        cursor = conn.execute(
            "INSERT INTO feedback (user_id, device_id, frame_name, message,"
            " state_json, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, device_id, frame_name, text, state_json, UNREAD, now))
        conn.execute(
            "INSERT OR IGNORE INTO feedback_prompts (user_id, device_id, at)"
            " VALUES (?, ?, ?)", (user_id, device_id, now))
    return int(cursor.lastrowid or 0)


def _optional_int(value: object) -> int | None:
    return None if value is None else int(str(value))


def _row(row: sqlite3.Row) -> FeedbackRow:
    return FeedbackRow(
        id=int(row["id"]), user_id=int(row["user_id"]),
        device_id=str(row["device_id"]), frame_name=str(row["frame_name"]),
        message=str(row["message"]), state_json=str(row["state_json"]),
        status=str(row["status"]), created_at=int(row["created_at"]),
        read_at=_optional_int(row["read_at"]), done_at=_optional_int(row["done_at"]),
        first_name=str(row["first_name"]), last_name=str(row["last_name"]),
        email=str(row["email"]))


def get(conn: sqlite3.Connection, feedback_id: int, now: int) -> FeedbackRow | None:
    """One kept message with its author's names and e-mail, or None."""
    row = conn.execute(
        _SELECT + " WHERE f.id = ? AND f.created_at >= ?",
        (feedback_id, _cutoff(now))).fetchone()
    return None if row is None else _row(row)


def list_page(conn: sqlite3.Connection, now: int, device_id: str | None = None,
              page: int = 1, page_size: int = PAGE_SIZE,
              ) -> tuple[list[FeedbackRow], int]:
    """One page of kept messages, newest first, and the total count.
    `device_id` narrows to one frame; a page below 1 reads as 1."""
    where = " WHERE f.created_at >= ?"
    params: list[object] = [_cutoff(now)]
    if device_id is not None:
        where += " AND f.device_id = ?"
        params.append(device_id)
    total = int(conn.execute(
        "SELECT COUNT(*) FROM feedback f" + where, params).fetchone()[0])
    offset = (max(page, 1) - 1) * page_size
    rows = conn.execute(
        _SELECT + where + " ORDER BY f.created_at DESC, f.id DESC LIMIT ? OFFSET ?",
        [*params, page_size, offset]).fetchall()
    return [_row(r) for r in rows], total


def all_kept(conn: sqlite3.Connection, now: int) -> list[FeedbackRow]:
    """Every kept message, newest first, with its author's names."""
    rows = conn.execute(
        _SELECT + " WHERE f.created_at >= ? ORDER BY f.created_at DESC, f.id DESC",
        (_cutoff(now),)).fetchall()
    return [_row(r) for r in rows]


def count_unread(conn: sqlite3.Connection, now: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM feedback WHERE status = ? AND created_at >= ?",
        (UNREAD, _cutoff(now))).fetchone()
    return int(row[0])


def frames_with_feedback(conn: sqlite3.Connection, now: int) -> list[tuple[str, str]]:
    """(device id, frame name of its latest kept message) for every frame
    with at least one kept message, ordered by that name."""
    rows = conn.execute(
        "SELECT f.device_id, f.frame_name FROM feedback f"
        " WHERE f.id = (SELECT g.id FROM feedback g"
        "   WHERE g.device_id = f.device_id AND g.created_at >= ?"
        "   ORDER BY g.created_at DESC, g.id DESC LIMIT 1)"
        " ORDER BY f.frame_name COLLATE NOCASE, f.device_id",
        (_cutoff(now),)).fetchall()
    return [(str(r[0]), str(r[1])) for r in rows]


def _transition(conn: sqlite3.Connection, feedback_id: int, now: int,
                sources: tuple[str, ...], assignments: str,
                values: tuple[object, ...]) -> bool:
    """Apply `assignments` when the kept row's status is in `sources`.
    False only when no kept row has this id. `assignments` is fixed text
    from this module."""
    with fleet_db.transaction(conn):
        row = conn.execute(
            "SELECT status FROM feedback WHERE id = ? AND created_at >= ?",
            (feedback_id, _cutoff(now))).fetchone()
        if row is None:
            return False
        if row[0] in sources:
            conn.execute("UPDATE feedback SET " + assignments + " WHERE id = ?",
                         (*values, feedback_id))
    return True


def mark_opened(conn: sqlite3.Connection, feedback_id: int, now: int) -> bool:
    """unread -> read, stamping read_at; read and done stay as they are."""
    return _transition(conn, feedback_id, now, (UNREAD,),
                       "status = ?, read_at = ?", (READ, now))


def set_done(conn: sqlite3.Connection, feedback_id: int, now: int) -> bool:
    """unread or read -> done, stamping done_at (and read_at if unset)."""
    return _transition(conn, feedback_id, now, (UNREAD, READ),
                       "status = ?, done_at = ?, read_at = COALESCE(read_at, ?)",
                       (DONE, now, now))


def reopen(conn: sqlite3.Connection, feedback_id: int, now: int) -> bool:
    """done -> read, clearing done_at."""
    return _transition(conn, feedback_id, now, (DONE,),
                       "status = ?, done_at = NULL", (READ,))


def mark_unread(conn: sqlite3.Connection, feedback_id: int, now: int) -> bool:
    """read or done -> unread, clearing both stamps."""
    return _transition(conn, feedback_id, now, (READ, DONE),
                       "status = ?, read_at = NULL, done_at = NULL", (UNREAD,))


def dismiss_prompt(conn: sqlite3.Connection, user_id: int, device_id: str,
                   now: int) -> None:
    """Record that this person dismissed the invitation for this frame.
    Idempotent: the first dismissal's time is kept."""
    with fleet_db.transaction(conn):
        conn.execute(
            "INSERT OR IGNORE INTO feedback_prompts (user_id, device_id, at)"
            " VALUES (?, ?, ?)", (user_id, device_id, now))


def prompt_done(conn: sqlite3.Connection, user_id: int, device_id: str) -> bool:
    """True once this person dismissed or answered the invitation."""
    return conn.execute(
        "SELECT 1 FROM feedback_prompts WHERE user_id = ? AND device_id = ?",
        (user_id, device_id)).fetchone() is not None


def count_expired(conn: sqlite3.Connection, now: int) -> int:
    """How many rows the prune at `now` would delete."""
    row = conn.execute(
        "SELECT COUNT(*) FROM feedback WHERE created_at < ?", (_cutoff(now),)
    ).fetchone()
    return int(row[0])


def prune(conn: sqlite3.Connection, now: int) -> int:
    """Delete messages older than the retention; return how many went."""
    with fleet_db.transaction(conn):
        cursor = conn.execute(
            "DELETE FROM feedback WHERE created_at < ?", (_cutoff(now),))
    return int(cursor.rowcount)
