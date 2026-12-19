# SPDX-License-Identifier: AGPL-3.0-only
"""The first-contact reading of a prepared frame: what the console may say
about a label id from the pending-device state the device server writes.

Every case runs against a real fleet.db in a temporary state root.
"""
import re
import sqlite3

import fleet_console_support as fx
import pytest

from server import device_dirs, fleet_db, fleet_ops, hardware

HW = hardware.LEGACY_KEY
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")
HASH = "ab" * 32
MAC = "aa:bb:cc:dd:ee:01"
RELEASE = "fw-v1.2.2"
ISSUED = "".join(["issued", "-", "7" * 40])


@pytest.fixture
def root(tmp_path):
    return str(tmp_path)


@pytest.fixture
def conn(root):
    c = fleet_db.connect(root)
    yield c
    c.close()


def _prepare(conn, root, mac=MAC, **options):
    # A preparation carries the frame's profile; a Reset (replace=True) carries none.
    if not options.get("replace"):
        options.setdefault("profile", "plane")
    return fleet_ops.prepare_commit(
        conn, root, mac, HW, RELEASE, HASH, ACTOR, now=1700000000, **options)


def test_a_prepared_frame_nobody_has_contacted_is_waiting(conn, root):
    label = _prepare(conn, root).label_id
    reading = fleet_ops.prepare_contact(conn, root, label)
    assert reading is not None
    assert (reading.kind, reading.fw_version, reading.seen_at) == ("waiting", None, None)


def test_an_enrolled_frame_is_enrolled_once_the_device_server_stored_a_token(conn, root):
    label = _prepare(conn, root).label_id
    fleet_db.set_pending_token(conn, MAC, ISSUED)
    reading = fleet_ops.prepare_contact(conn, root, label)
    assert reading is not None and reading.kind == "enrolled"
    assert reading.seen_at is None


def test_a_polling_frame_is_seen_with_its_firmware_and_time(conn, root):
    result = _prepare(conn, root)
    fleet_db.set_pending_token(conn, MAC, ISSUED)
    fleet_db.touch_pending(conn, result.pending_id, 1700000123, 3900, "1.2.2")
    reading = fleet_ops.prepare_contact(conn, root, result.label_id)
    assert reading is not None
    assert (reading.kind, reading.fw_version, reading.seen_at) == ("seen", "1.2.2", 1700000123)


def test_a_poll_without_a_token_row_still_counts_as_seen(conn, root):
    result = _prepare(conn, root)
    fleet_db.touch_pending(conn, result.pending_id, 1700000123, None, None)
    reading = fleet_ops.prepare_contact(conn, root, result.label_id)
    assert reading is not None and reading.kind == "seen"
    assert reading.fw_version is None


def test_a_claimed_frame_is_paired(conn, root):
    owner = fleet_db.add_user(conn, "owner@example.test", "user")
    result = _prepare(conn, root)
    fx.issue_code(root, result.pending_id)
    fleet_ops.claim_pairing_code(conn, root, fx.FAKE_CODE, owner, ACTOR)
    assert fleet_db.get_pending_by_mac(conn, MAC) is None
    reading = fleet_ops.prepare_contact(conn, root, result.label_id)
    assert reading is not None and reading.kind == "paired"


def test_a_pending_frame_replaced_and_then_claimed_is_paired_not_registered(conn, root):
    owner = fleet_db.add_user(conn, "owner@example.test", "user")
    _prepare(conn, root)
    replaced = _prepare(conn, root, replace=True)
    fx.issue_code(root, replaced.pending_id)
    fleet_ops.claim_pairing_code(conn, root, fx.FAKE_CODE, owner, ACTOR)
    reading = fleet_ops.prepare_contact(conn, root, replaced.label_id)
    assert reading is not None and reading.kind == "paired"


@pytest.mark.parametrize("label", [
    "", "not-a-uuid", "../etc/passwd", MAC, "p_00000000",
    "00000000-0000-4000-8000-000000000000",
    "ABCDEF00-0000-4000-8000-000000000000",
])
def test_an_unknown_or_malformed_label_id_has_no_reading(conn, root, label):
    _prepare(conn, root)
    assert fleet_ops.prepare_contact(conn, root, label) is None


def test_a_label_whose_frame_is_gone_has_no_reading(conn, root):
    result = _prepare(conn, root)
    fleet_db.delete_pending(conn, result.pending_id)
    assert fleet_ops.prepare_contact(conn, root, result.label_id) is None


def _pair_again(conn, root, pending_id, owner_id):
    fx.issue_code(root, pending_id)
    return fleet_ops.claim_pairing_code(conn, root, fx.FAKE_CODE, owner_id, ACTOR)


def test_a_reset_registered_frame_is_waiting_until_it_is_paired_again(conn, root):
    seed = fx.seed_fleet(root)
    original = _prepare(conn, root, mac=fx.MAC_OWNED, replace=True)
    reading = fleet_ops.prepare_contact(conn, root, original.label_id)
    assert reading is not None and fleet_db.get_device_by_mac(conn, fx.MAC_OWNED) is None
    assert (reading.kind, reading.state_path, reading.since) == ("waiting", None, None)

    _pair_again(conn, root, original.pending_id, seed.admin2_id)

    reading = fleet_ops.prepare_contact(conn, root, original.label_id)
    device = fleet_db.get_device_by_mac(conn, fx.MAC_OWNED)
    assert reading is not None and device is not None
    assert reading.kind == "registered"
    assert reading.state_path == device["state_path"]
    assert device_dirs.valid_state_path(reading.state_path)
    assert reading.since == 1700000000


def test_the_reset_date_wins_over_the_preparation_date(conn, root):
    seed = fx.seed_fleet(root)
    first = fleet_ops.prepare_commit(
        conn, root, fx.MAC_OWNED, HW, RELEASE, HASH, ACTOR, now=1700000000, replace=True)
    _pair_again(conn, root, first.pending_id, seed.admin2_id)
    later = fleet_ops.prepare_commit(
        conn, root, fx.MAC_OWNED, HW, RELEASE, "cd" * 32, ACTOR, now=1700009000, replace=True)
    _pair_again(conn, root, later.pending_id, seed.owner_id)
    reading = fleet_ops.prepare_contact(conn, root, later.label_id)
    assert reading is not None and reading.kind == "registered"
    assert reading.since == 1700009000


def test_the_reading_never_carries_the_token_the_hash_or_the_mac(conn, root):
    result = _prepare(conn, root)
    fleet_db.set_pending_token(conn, MAC, ISSUED)
    reading = fleet_ops.prepare_contact(conn, root, result.label_id)
    assert reading is not None
    text = " ".join(str(value) for value in reading)
    for secret in (ISSUED, HASH, MAC):
        assert secret not in text
    assert fleet_db.PendingContact._fields == ("enrolled", "last_seen_at", "fw_version")


def test_the_pending_reading_selects_no_token_column(conn, root):
    result = _prepare(conn, root)
    fleet_db.set_pending_token(conn, MAC, ISSUED)
    statements = []
    conn.set_trace_callback(statements.append)
    try:
        fleet_ops.prepare_contact(conn, root, result.label_id)
    finally:
        conn.set_trace_callback(None)
    reads = [s for s in statements if re.search(r"\bFROM pending_devices\b", s)]
    assert reads
    for statement in reads:
        selected = statement.split(" FROM ")[0]
        assert "*" not in selected
        assert not re.search(r"\btoken\b(?! IS NOT NULL)", selected)


def test_the_reading_writes_nothing(conn, root):
    result = _prepare(conn, root)
    before = list(fleet_db.dump_logical(conn))
    version = conn.execute("PRAGMA data_version").fetchone()[0]
    fleet_ops.prepare_contact(conn, root, result.label_id)
    assert list(fleet_db.dump_logical(conn)) == before
    assert conn.execute("PRAGMA data_version").fetchone()[0] == version


def test_a_database_error_propagates_instead_of_a_reading(conn, root):
    result = _prepare(conn, root)
    conn.close()
    broken = sqlite3.connect(":memory:")
    broken.row_factory = sqlite3.Row
    try:
        with pytest.raises(sqlite3.Error):
            fleet_ops.prepare_contact(broken, root, result.label_id)
    finally:
        broken.close()
