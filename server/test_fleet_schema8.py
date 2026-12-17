#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for fleet.db schema 8: the feedback and feedback_prompts tables are
added without touching any existing row, the step is idempotent, a newer
file is refused and the report names the step."""
import sqlite3

import pytest

import server.fleet_db as fleet_db
import server.sqlite_migrations as sqlite_migrations
from server import hardware

T0 = 1_800_000_000
FEEDBACK_INSERT = (
    "INSERT INTO feedback (user_id, device_id, frame_name, message, state_json,"
    " status, created_at) VALUES (?, 'd1', 'Kitchen', 'hello', '{}', ?, ?)")


def _v7_file(tmp_path):
    """A v7 fleet.db with two users, a frame, a location and a session."""
    path = fleet_db.fleet_db_path(str(tmp_path))
    raw = sqlite3.connect(path, isolation_level=None)
    raw.row_factory = sqlite3.Row
    fleet_db.migrate_schema(raw, fleet_db.MIGRATIONS[:7])
    assert fleet_db.schema_version(raw) == 7
    raw.execute("PRAGMA foreign_keys=ON")
    uid = fleet_db.add_user(raw, "a@example.com", "admin")
    other = fleet_db.add_user(raw, "b@example.com", "user")
    fleet_db.add_device(raw, "aa:bb:cc:dd:ee:01", "a" * 64, hardware.LEGACY_KEY,
                        other, state_path="auto")
    raw.execute("INSERT INTO sessions VALUES ('h1', ?, 'user', ?, ?, ?)",
                (uid, T0, T0, T0 + 100))
    raw.close()
    return path


def _dump(path, tables):
    conn = sqlite3.connect(path)
    try:
        return {t: conn.execute("SELECT * FROM " + t + " ORDER BY rowid").fetchall()
                for t in tables}
    finally:
        conn.close()


def _bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


V7_TABLES = ("users", "locations", "devices", "meta", "sessions", "pending_devices",
             "audit_log", "device_co_managers")


def test_schema_version_is_8_and_the_last_step_is_feedback():
    assert fleet_db.SCHEMA_VERSION == len(fleet_db.MIGRATIONS) == 8
    assert fleet_db.FLEET_STEPS[7].name == "feedback-and-prompts"


def test_v7_file_migrates_to_8_with_tables_and_indexes(tmp_path):
    path = _v7_file(tmp_path)
    before = _dump(path, V7_TABLES)
    conn = fleet_db.connect(str(tmp_path))
    try:
        assert fleet_db.schema_version(conn) == 8
        names = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table', 'index')")}
        assert {"feedback", "feedback_prompts", "feedback_created",
                "feedback_user"} <= names
        assert conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM feedback_prompts").fetchone()[0] == 0
    finally:
        conn.close()
    assert _dump(path, V7_TABLES) == before


def test_second_open_is_a_no_op_byte_for_byte(tmp_path):
    path = _v7_file(tmp_path)
    fleet_db.connect(str(tmp_path)).close()
    first = _bytes(path)
    fleet_db.connect(str(tmp_path)).close()
    assert _bytes(path) == first


def test_a_schema_9_file_is_refused(tmp_path):
    path = _v7_file(tmp_path)
    fleet_db.connect(str(tmp_path)).close()
    raw = sqlite3.connect(path)
    raw.execute("PRAGMA user_version = 9")
    raw.commit()
    raw.close()
    before = _bytes(path)
    with pytest.raises(fleet_db.FleetDbTooNew) as excinfo:
        fleet_db.connect(str(tmp_path))
    assert str(excinfo.value) == "fleet.db schema 9 is newer than supported 8"
    assert _bytes(path) == before


def test_a_runner_with_seven_steps_refuses_a_v8_file(tmp_path):
    path = _v7_file(tmp_path)
    fleet_db.connect(str(tmp_path)).close()
    raw = sqlite3.connect(path, isolation_level=None)
    try:
        with pytest.raises(fleet_db.FleetDbTooNew):
            fleet_db.migrate_schema(raw, fleet_db.MIGRATIONS[:7])
    finally:
        raw.close()


def test_status_accepts_only_the_three_words(tmp_path):
    _v7_file(tmp_path)
    conn = fleet_db.connect(str(tmp_path))
    try:
        uid = conn.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
        for status in ("unread", "read", "done"):
            conn.execute(FEEDBACK_INSERT, (uid, status, T0))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(FEEDBACK_INSERT, (uid, "archived", T0))
        conn.execute(
            "INSERT INTO feedback (user_id, device_id, frame_name, message,"
            " state_json, created_at) VALUES (?, 'd1', 'K', 'm', '{}', ?)", (uid, T0))
        assert conn.execute(
            "SELECT status FROM feedback ORDER BY id DESC LIMIT 1").fetchone()[0] == "unread"
    finally:
        conn.close()


def test_feedback_rows_need_an_existing_user(tmp_path):
    _v7_file(tmp_path)
    conn = fleet_db.connect(str(tmp_path))
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(FEEDBACK_INSERT, (9999, "unread", T0))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO feedback_prompts VALUES (9999, 'd1', ?)", (T0,))
    finally:
        conn.close()


def test_report_lists_step_8_pending_on_a_v7_file(tmp_path):
    _v7_file(tmp_path)
    lines, code = sqlite_migrations.report(str(tmp_path))
    assert code == sqlite_migrations.EXIT_PENDING
    assert lines[0] == (
        "fleet.db pending current=7 target=8 pending=1 "
        "step=8:feedback-and-prompts:creates-tables:feedback,feedback_prompts,indexes:2")
