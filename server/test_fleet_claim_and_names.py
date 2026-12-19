# SPDX-License-Identifier: AGPL-3.0-only
"""fleet.db schema 6: a prepared frame may carry the SHA-256 of its claim
token, and users carry a first and a last name. The claim hash is written by
the preparation commit on the pending row it creates, never on a registered
frame, never in an audit detail and never in a pending-frame listing."""
import json
import sqlite3

import fleet_console_support as fx
import pytest

from server import fleet_db, fleet_ops, hardware, sqlite_migrations

HW = hardware.LEGACY_KEY
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")
SECRET = "ab" * 32
CLAIM = "cd" * 32
MAC = "aa:bb:cc:dd:ee:01"
RELEASE = "fw-v1.2.2"


@pytest.fixture
def root(tmp_path):
    return str(tmp_path)


@pytest.fixture
def conn(root):
    c = fleet_db.connect(root)
    yield c
    c.close()


def _commit(conn, root, mac=MAC, **options):
    # A preparation carries the frame's profile; a Reset (replace=True) carries none.
    if not options.get("replace"):
        options.setdefault("profile", "plane")
    return fleet_ops.prepare_commit(
        conn, root, mac, HW, RELEASE, SECRET, ACTOR, now=1700000000, **options)


def _claim_of(conn, mac=MAC):
    row = conn.execute(
        "SELECT claim_sha256 FROM pending_devices WHERE mac = ?", (mac,)).fetchone()
    return None if row is None else row["claim_sha256"]


# ---- schema 6 ------------------------------------------------------------------


def test_schema_6_adds_three_empty_columns_to_a_v5_file(root):
    path = fleet_db.fleet_db_path(root)
    raw = sqlite3.connect(path, isolation_level=None)
    raw.row_factory = sqlite3.Row
    fleet_db.migrate_schema(raw, fleet_db.MIGRATIONS[:5])
    raw.execute("PRAGMA foreign_keys=ON")
    fleet_db.add_user(raw, "a@example.com", "user")
    fleet_db.register_pending(raw, MAC, SECRET, HW, None)
    raw.close()
    assert sqlite_migrations.report(root)[0][0] == (
        "fleet.db pending current=5 target=8 pending=3 step=6:claim-token-and-names:"
        "adds-columns:pending_devices.claim_sha256,users.first_name,users.last_name"
        " step=7:audit-redaction-of-deleted-users:replaces-trigger:audit_log_no_update"
        " step=8:feedback-and-prompts:creates-tables:feedback,feedback_prompts,indexes:2")
    conn = fleet_db.connect(root)
    try:
        assert fleet_db.schema_version(conn) == 8
        assert fleet_db.get_user_names(conn, 1) == ("", "")
        assert _claim_of(conn) is None
    finally:
        conn.close()


# ---- the claim hash at preparation ------------------------------------------------


def test_a_commit_with_a_claim_hash_stores_it_on_the_new_pending_row(conn, root):
    result = _commit(conn, root, claim_sha256=CLAIM)
    assert result.pending_id is not None
    assert _claim_of(conn) == CLAIM


def test_a_commit_without_a_claim_hash_leaves_the_column_empty(conn, root):
    _commit(conn, root)
    assert _claim_of(conn) is None


@pytest.mark.parametrize("bad", ["", "CD" * 32, "cd" * 31, "cd" * 32 + "\n", "zz" * 32])
def test_a_malformed_claim_hash_refuses_the_commit_and_writes_nothing(conn, root, bad):
    before = fleet_db.dump_logical(conn)
    with pytest.raises(ValueError):
        _commit(conn, root, claim_sha256=bad)
    assert fleet_db.dump_logical(conn) == before


def test_the_claim_hash_is_in_no_audit_detail_and_no_pending_listing(conn, root):
    _commit(conn, root, claim_sha256=CLAIM)
    details = [r["detail"] or "" for r in conn.execute("SELECT detail FROM audit_log")]
    assert details and all(CLAIM not in d for d in details)
    listed = [dict(r) for r in fleet_db.list_pending(conn)]
    assert listed and all("claim_sha256" not in row for row in listed)
    assert CLAIM not in json.dumps(listed)
    assert "claim_sha256" not in dict(fleet_db.get_pending_by_mac(conn, MAC))


def test_a_reset_of_a_registered_frame_stores_the_new_claim_on_its_pending_row(conn, root):
    fx.seed_fleet(root)
    result = _commit(conn, root, mac=fx.MAC_OWNED, replace=True, claim_sha256=CLAIM)
    assert result.mode == "replace_registered"
    assert _claim_of(conn, fx.MAC_OWNED) == CLAIM


def test_repeating_the_same_commit_keeps_one_row_and_its_claim(conn, root):
    _commit(conn, root, claim_sha256=CLAIM)
    _commit(conn, root, claim_sha256=CLAIM)
    assert conn.execute("SELECT COUNT(*) FROM pending_devices").fetchone()[0] == 1
    assert _claim_of(conn) == CLAIM


def test_set_pending_claim_refuses_a_token_and_an_unknown_id(conn, root):
    result = _commit(conn, root)
    with pytest.raises(ValueError):
        fleet_db.set_pending_claim(conn, result.pending_id, "ABCDEFGHIJKLMNOPQRSTUVWXY2")
    assert fleet_db.set_pending_claim(conn, "p_00000000", CLAIM) is False
    assert fleet_db.set_pending_claim(conn, result.pending_id, CLAIM) is True


# ---- names -----------------------------------------------------------------------


def test_names_are_trimmed_and_empty_is_stored_as_null(conn):
    uid = fleet_db.add_user(conn, "a@example.com", "user")
    assert fleet_db.set_user_names(conn, uid, "  Camille ", "Martin\t") is True
    assert fleet_db.get_user_names(conn, uid) == ("Camille", "Martin")
    assert fleet_db.set_user_names(conn, uid, "   ", "") is True
    assert fleet_db.get_user_names(conn, uid) == ("", "")
    row = conn.execute("SELECT first_name, last_name FROM users WHERE id = ?", (uid,)).fetchone()
    assert (row["first_name"], row["last_name"]) == (None, None)


@pytest.mark.parametrize("bad", ["a" * 61, "Ca\nmille", "Ca\x00mille", "Ca\x85mille"])
def test_a_name_too_long_or_with_a_control_character_is_refused(conn, bad):
    uid = fleet_db.add_user(conn, "a@example.com", "user")
    fleet_db.set_user_names(conn, uid, "Camille", "Martin")
    with pytest.raises(ValueError):
        fleet_db.set_user_names(conn, uid, bad, "Martin")
    assert fleet_db.get_user_names(conn, uid) == ("Camille", "Martin")


def test_names_of_an_unknown_user(conn):
    assert fleet_db.get_user_names(conn, 99) is None
    assert fleet_db.set_user_names(conn, 99, "A", "B") is False


def test_accented_and_composed_names_are_kept(conn):
    uid = fleet_db.add_user(conn, "a@example.com", "user")
    fleet_db.set_user_names(conn, uid, "Zoé-Hélène", "N’Diaye")
    assert fleet_db.get_user_names(conn, uid) == ("Zoé-Hélène", "N’Diaye")
