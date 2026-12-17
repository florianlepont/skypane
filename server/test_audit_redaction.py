#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""fleet.db schema 7: the audit log stays append-only except for the
redaction of a deleted person's address, and `redact_user_in_audit` replaces
that address wherever a row carries it while leaving every other row as it
was."""
import json
import sqlite3

import pytest

import server.fleet_db as fleet_db

SOURCE_IP = "203.0.113.7"
ALICE = "Alice@Example.com"
BOB = "bob@example.com"
APPEND_ONLY = (sqlite3.IntegrityError, sqlite3.OperationalError)


@pytest.fixture
def conn(tmp_path):
    c = fleet_db.connect(str(tmp_path))
    yield c
    c.close()


def _rows(conn):
    return [tuple(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY id")]


def _seed(conn):
    """Rows by Alice, about Alice, mentioning Alice, and one about Bob only."""
    alice = fleet_db.add_user(conn, ALICE.lower(), "user")
    bob = fleet_db.add_user(conn, BOB, "admin")
    as_alice = fleet_db.AuditActor(alice, ALICE.lower(), SOURCE_IP)
    as_bob = fleet_db.AuditActor(bob, BOB, SOURCE_IP)
    ids = {
        "by_alice": fleet_db.audit_append(
            conn, as_alice, "frame.rename", "device", "d_1", "ok", {"name": "Kitchen"}, now=1),
        "invite": fleet_db.audit_append(
            conn, as_bob, "user.invite", "user", ALICE, "ok", {"role": "user"}, now=2),
        "co_manager": fleet_db.audit_append(
            conn, as_bob, "device.co_manager_add", "device", "d_1", "ok",
            {"device": "d_1", "email": ALICE.upper()}, now=3),
        "bob_only": fleet_db.audit_append(
            conn, as_bob, "frame.rename", "device", "d_2", "ok", {"email": BOB}, now=4),
    }
    return alice, bob, ids


def _row(conn, row_id):
    return conn.execute("SELECT * FROM audit_log WHERE id = ?", (row_id,)).fetchone()


def test_fresh_database_has_the_update_guard(conn):
    assert fleet_db.SCHEMA_VERSION >= 7
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    assert {"audit_log_no_update", "audit_log_no_delete"} <= names


def test_v6_file_upgrades_without_touching_a_row(tmp_path):
    path = fleet_db.fleet_db_path(str(tmp_path))
    raw = sqlite3.connect(path, isolation_level=None)
    raw.row_factory = sqlite3.Row
    fleet_db.migrate_schema(raw, fleet_db.MIGRATIONS[:6])
    _seed(raw)
    before = _rows(raw)
    raw.close()
    conn = fleet_db.connect(str(tmp_path))
    try:
        assert fleet_db.schema_version(conn) == fleet_db.SCHEMA_VERSION
        assert _rows(conn) == before
    finally:
        conn.close()


@pytest.mark.parametrize("assignment", [
    "outcome = 'failed'",
    "action = 'other'",
    "ts = ts + 1",
    "actor_user_id = 99",
    "target_type = 'other'",
    "actor_label = 'someone else'",
    "target_id = 'd_9'",
    "source_ip = '198.51.100.1'",
    "detail = '{}'",
])
def test_any_change_but_a_redaction_is_refused(conn, assignment):
    _seed(conn)
    before = _rows(conn)
    with pytest.raises(APPEND_ONLY, match="append-only"):
        conn.execute("UPDATE audit_log SET %s" % assignment)
    assert _rows(conn) == before


def test_rows_still_cannot_be_deleted(conn):
    _seed(conn)
    with pytest.raises(APPEND_ONLY, match="append-only"):
        conn.execute("DELETE FROM audit_log")
    assert len(_rows(conn)) == 4


def test_redaction_replaces_the_address_everywhere_and_nowhere_else(conn):
    alice, _bob, ids = _seed(conn)
    bob_before = _row(conn, ids["bob_only"])
    label = fleet_db.DELETED_USER_LABEL % alice

    changed = fleet_db.redact_user_in_audit(conn, alice, ALICE)

    assert changed == 3
    own = _row(conn, ids["by_alice"])
    assert (own["actor_label"], own["source_ip"], own["actor_user_id"]) == (label, None, alice)
    assert json.loads(own["detail"]) == {"name": "Kitchen"}
    invite = _row(conn, ids["invite"])
    assert (invite["target_id"], invite["actor_label"], invite["source_ip"]) == (
        label, BOB, SOURCE_IP)
    co = _row(conn, ids["co_manager"])
    assert json.loads(co["detail"]) == {"device": "d_1", "email": label}
    assert co["actor_label"] == BOB
    assert tuple(_row(conn, ids["bob_only"])) == tuple(bob_before)
    dump = "\n".join(repr(r) for r in _rows(conn)).lower()
    assert ALICE.lower() not in dump


def test_redaction_is_idempotent(conn):
    alice, _bob, _ids = _seed(conn)
    fleet_db.redact_user_in_audit(conn, alice, ALICE)
    once = _rows(conn)
    fleet_db.redact_user_in_audit(conn, alice, ALICE)
    assert _rows(conn) == once


def test_an_empty_address_is_refused(conn):
    alice, _bob, _ids = _seed(conn)
    with pytest.raises(ValueError):
        fleet_db.redact_user_in_audit(conn, alice, "  ")
