# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for the tester feedback store: message rules, daily limits, status
moves, invitation dismissals, retention and the readers' user join."""
import json
import sqlite3

import pytest

from server import feedback, fleet_db

T0 = 1_800_000_000
DAY = 86400
STATE = json.dumps({"battery_percent": 80}, sort_keys=True)


@pytest.fixture
def conn(tmp_path):
    c = fleet_db.connect(str(tmp_path))
    yield c
    c.close()


@pytest.fixture
def users(conn):
    a = fleet_db.add_user(conn, "ada@example.com", "user")
    b = fleet_db.add_user(conn, "bob@example.com", "user")
    conn.execute("UPDATE users SET first_name = 'Ada', last_name = 'Lovelace' "
                 "WHERE id = ?", (a,))
    return a, b


def _add(conn, user_id, now, device_id="d_00000001", message="hello",
         frame_name="Kitchen"):
    return feedback.add(conn, user_id, device_id, frame_name, message, STATE, now)


def _status(conn, feedback_id):
    return conn.execute("SELECT status, read_at, done_at FROM feedback WHERE id = ?",
                        (feedback_id,)).fetchone()


# ---- message rules -------------------------------------------------------------


def test_normalise_trims_and_turns_crlf_into_lf():
    assert feedback.normalise_message("  a\r\nb  ") == "a\nb"
    assert feedback.normalise_message("a\rb") == "a\nb"
    assert feedback.normalise_message("tab\there") == "tab\there"


def test_normalise_applies_nfc():
    assert feedback.normalise_message("e\u0301") == "\u00e9"


@pytest.mark.parametrize("raw", ["a\x00b", "a\x07", "\x1bxx", "a\x7fb"])
def test_a_control_character_is_invalid(raw):
    assert feedback.normalise_message(raw) is None
    assert feedback.check_message(raw) == (None, feedback.INVALID)


@pytest.mark.parametrize("raw", ["", "   ", "\r\n\t "])
def test_empty_and_whitespace_only_are_empty(raw):
    assert feedback.normalise_message(raw) == ""
    assert feedback.check_message(raw) == (None, feedback.EMPTY)


def test_length_counts_characters_and_stops_at_1000():
    assert feedback.check_message("é" * 1000) == ("é" * 1000, None)
    assert feedback.check_message("x" * 1001) == (None, feedback.TOO_LONG)
    assert feedback.check_message("  " + "x" * 1000 + "  ") == ("x" * 1000, None)


def test_add_refuses_a_bad_message_and_stores_nothing(conn, users):
    for raw, word in (("", feedback.EMPTY), ("x" * 1001, feedback.TOO_LONG),
                      ("a\x00", feedback.INVALID)):
        with pytest.raises(feedback.InvalidMessage) as excinfo:
            _add(conn, users[0], T0, message=raw)
        assert excinfo.value.error == word
    assert conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0] == 0
    assert not conn.in_transaction


# ---- add and limits -------------------------------------------------------------


def test_add_stores_one_unread_row_with_the_normalised_text(conn, users):
    fid = _add(conn, users[0], T0, message="  Hi\r\nthere ")
    row = feedback.get(conn, fid, T0)
    assert row is not None
    assert (row.status, row.message, row.frame_name, row.state_json) == (
        feedback.UNREAD, "Hi\nthere", "Kitchen", STATE)
    assert (row.created_at, row.read_at, row.done_at) == (T0, None, None)
    assert (row.first_name, row.last_name, row.email) == (
        "Ada", "Lovelace", "ada@example.com")


def test_add_ends_the_invitation_for_that_person_and_frame(conn, users):
    a, b = users
    assert not feedback.prompt_done(conn, a, "d_00000001")
    _add(conn, a, T0)
    assert feedback.prompt_done(conn, a, "d_00000001")
    assert not feedback.prompt_done(conn, b, "d_00000001")
    assert not feedback.prompt_done(conn, a, "d_00000002")
    _add(conn, a, T0 + 1)
    assert [tuple(r) for r in conn.execute("SELECT at FROM feedback_prompts")] == [(T0,)]


def test_sixth_message_in_24_hours_is_refused(conn, users):
    a, b = users
    for i in range(feedback.PER_DAY):
        _add(conn, a, T0 + i)
    with pytest.raises(feedback.RateLimited):
        _add(conn, a, T0 + DAY - 1)
    assert not conn.in_transaction
    assert conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0] == 5
    _add(conn, b, T0 + 10)
    _add(conn, a, T0 + DAY + 1)


def test_global_cap_refuses_everyone(conn, users):
    a, b = users
    rows = [(a if i % 2 else b, "d1", "K", "m", "{}", "unread", T0 + i)
            for i in range(feedback.GLOBAL_PER_DAY)]
    conn.executemany(
        "INSERT INTO feedback (user_id, device_id, frame_name, message, state_json,"
        " status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    c = fleet_db.add_user(conn, "cy@example.com", "user")
    with pytest.raises(feedback.RateLimited):
        _add(conn, c, T0 + 300)
    _add(conn, c, T0 + DAY + 1)


def test_the_limit_check_runs_under_the_write_lock(conn, users, tmp_path, monkeypatch):
    seen = []
    real = feedback._count_since

    def spy(c, since, user_id):
        other = sqlite3.connect(fleet_db.fleet_db_path(str(tmp_path)),
                                isolation_level=None, timeout=0)
        try:
            other.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            seen.append(str(exc))
        finally:
            other.close()
        return real(c, since, user_id)

    monkeypatch.setattr(feedback, "_count_since", spy)
    _add(conn, users[0], T0)
    assert seen == ["database is locked", "database is locked"]


# ---- status ----------------------------------------------------------------------


def test_opening_marks_unread_as_read_once(conn, users):
    fid = _add(conn, users[0], T0)
    assert feedback.mark_opened(conn, fid, T0 + 5)
    assert tuple(_status(conn, fid)) == ("read", T0 + 5, None)
    assert feedback.mark_opened(conn, fid, T0 + 9)
    assert tuple(_status(conn, fid)) == ("read", T0 + 5, None)


def test_opening_a_done_row_leaves_it_done(conn, users):
    fid = _add(conn, users[0], T0)
    assert feedback.set_done(conn, fid, T0 + 3)
    assert feedback.mark_opened(conn, fid, T0 + 9)
    assert tuple(_status(conn, fid)) == ("done", T0 + 3, T0 + 3)


def test_done_reopen_and_unread(conn, users):
    fid = _add(conn, users[0], T0)
    feedback.mark_opened(conn, fid, T0 + 1)
    assert feedback.set_done(conn, fid, T0 + 2)
    assert tuple(_status(conn, fid)) == ("done", T0 + 1, T0 + 2)
    assert feedback.reopen(conn, fid, T0 + 3)
    assert tuple(_status(conn, fid)) == ("read", T0 + 1, None)
    assert feedback.mark_unread(conn, fid, T0 + 4)
    assert tuple(_status(conn, fid)) == ("unread", None, None)
    assert feedback.set_done(conn, fid, T0 + 5)
    assert feedback.mark_unread(conn, fid, T0 + 6)
    assert _status(conn, fid)[0] == "unread"


def test_reopen_only_moves_done_rows(conn, users):
    fid = _add(conn, users[0], T0)
    assert feedback.reopen(conn, fid, T0 + 1)
    assert _status(conn, fid)[0] == "unread"


@pytest.mark.parametrize("move", ["mark_opened", "set_done", "reopen", "mark_unread"])
def test_every_move_returns_false_for_an_unknown_id(conn, users, move):
    assert getattr(feedback, move)(conn, 9999, T0) is False
    assert not conn.in_transaction


# ---- readers and retention ---------------------------------------------------------


def _seed_two_frames(conn, users):
    a, b = users
    ids = [
        _add(conn, a, T0, device_id="d_00000001", frame_name="Kitchen"),
        _add(conn, b, T0 + 10, device_id="d_00000002", frame_name="Attic"),
        _add(conn, a, T0 + 20, device_id="d_00000001", frame_name="Kitchen 2"),
    ]
    return ids


def test_list_is_newest_first_with_names_and_filter(conn, users):
    ids = _seed_two_frames(conn, users)
    rows, total = feedback.list_page(conn, T0 + 30)
    assert total == 3 and [r.id for r in rows] == ids[::-1]
    assert rows[1].email == "bob@example.com" and rows[1].first_name == ""
    rows, total = feedback.list_page(conn, T0 + 30, device_id="d_00000001")
    assert total == 2 and [r.id for r in rows] == [ids[2], ids[0]]


def test_list_pages(conn, users):
    ids = _seed_two_frames(conn, users)
    rows, total = feedback.list_page(conn, T0 + 30, page=2, page_size=2)
    assert total == 3 and [r.id for r in rows] == [ids[0]]
    rows, _total = feedback.list_page(conn, T0 + 30, page=0, page_size=2)
    assert [r.id for r in rows] == [ids[2], ids[1]]


def test_frames_with_feedback_use_the_latest_name(conn, users):
    _seed_two_frames(conn, users)
    assert feedback.frames_with_feedback(conn, T0 + 30) == [
        ("d_00000002", "Attic"), ("d_00000001", "Kitchen 2")]


def test_count_unread_and_all_kept(conn, users):
    ids = _seed_two_frames(conn, users)
    feedback.mark_opened(conn, ids[1], T0 + 30)
    assert feedback.count_unread(conn, T0 + 30) == 2
    assert [r.id for r in feedback.all_kept(conn, T0 + 30)] == ids[::-1]


def test_readers_ignore_rows_past_the_retention(conn, users):
    a, _b = users
    old = _add(conn, a, T0)
    new = _add(conn, a, T0 + 30 * DAY)
    later = T0 + feedback.FEEDBACK_RETENTION_DAYS * DAY + 1
    assert feedback.get(conn, old, later) is None
    assert feedback.get(conn, new, later) is not None
    assert feedback.list_page(conn, later)[1] == 1
    assert [r.id for r in feedback.all_kept(conn, later)] == [new]
    assert feedback.count_unread(conn, later) == 1
    assert feedback.mark_opened(conn, old, later) is False
    assert feedback.frames_with_feedback(conn, later) == [("d_00000001", "Kitchen")]


def test_prune_deletes_only_rows_older_than_365_days(conn, users):
    a, _b = users
    now = T0 + 400 * DAY
    old = _add(conn, a, now - 366 * DAY)
    edge = _add(conn, a, now - 365 * DAY)
    recent = _add(conn, a, now - 10 * DAY)
    assert feedback.count_expired(conn, now) == 1
    assert feedback.prune(conn, now) == 1
    left = [r[0] for r in conn.execute("SELECT id FROM feedback ORDER BY id")]
    assert left == [edge, recent] and old not in left
    assert feedback.prune(conn, now) == 0


# ---- invitation ---------------------------------------------------------------------


def test_dismiss_prompt_is_idempotent(conn, users):
    a, _b = users
    feedback.dismiss_prompt(conn, a, "d_00000001", T0)
    feedback.dismiss_prompt(conn, a, "d_00000001", T0 + 50)
    assert feedback.prompt_done(conn, a, "d_00000001")
    assert [tuple(r) for r in conn.execute(
        "SELECT user_id, device_id, at FROM feedback_prompts")] == [(a, "d_00000001", T0)]
