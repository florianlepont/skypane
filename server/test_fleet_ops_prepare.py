# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for the frame-preparation operation in server.fleet_ops: the verdict
the console asks before it writes to a chip, and the commit that registers a
frame once its flash has been verified.

Every case runs against a real fleet.db in a temporary state root.
"""
import json
import re
import threading
import uuid

import pytest

from server import device_dirs, fleet_db, fleet_ops, hardware

HW = hardware.LEGACY_KEY
SECOND = hardware.EVALUATION_KEY
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")
HASH = "ab" * 32
MAC = "aa:bb:cc:dd:ee:01"
RELEASE = "fw-v1.2.2"
UUID_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


@pytest.fixture
def root(tmp_path):
    return str(tmp_path)


@pytest.fixture
def conn(root):
    c = fleet_db.connect(root)
    yield c
    c.close()


def _commit(conn, root, mac=MAC, hardware_type=HW, secret_sha256=HASH, now=1700000000):
    return fleet_ops.prepare_commit(
        conn, root, mac, hardware_type, RELEASE, secret_sha256, ACTOR, now=now)


def _audit(conn, action=fleet_ops.ACTION_PREPARE):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM audit_log WHERE action = ? ORDER BY id", (action,))]


def test_a_mac_nobody_knows_is_new(conn, root):
    result = fleet_ops.prepare_verdict(conn, root, MAC, HW)
    assert result == fleet_ops.PrepareVerdict("new", HW)


def test_the_verdict_normalises_the_mac(conn, root):
    assert fleet_ops.prepare_verdict(conn, root, " AA:BB:CC:DD:EE:01 ", HW).verdict == "new"
    with pytest.raises(ValueError):
        fleet_ops.prepare_verdict(conn, root, "not-a-mac", HW)


def test_an_unknown_or_simulated_type_has_no_verdict_but_unknown_type(conn, root):
    assert fleet_ops.prepare_verdict(conn, root, MAC, "nope").verdict == "unknown_type"
    assert fleet_ops.prepare_verdict(conn, root, MAC, hardware.SIM_CLONE_KEY).verdict == "unknown_type"
    # A gated type is unknown until its gate is on.
    assert fleet_ops.prepare_verdict(conn, root, MAC, SECOND).verdict == "unknown_type"
    environ = {hardware.SECOND_ENV_VAR: "1"}
    assert fleet_ops.prepare_verdict(conn, root, MAC, SECOND, environ).verdict == "new"


def test_a_registered_pending_retired_and_live_frame_each_get_their_own_verdict(conn, root):
    owner = fleet_db.add_user(conn, "owner@example.test", "admin")
    live = fleet_db.add_device(conn, "aa:bb:cc:00:00:01", HASH, HW, owner, state_path=".")
    owned = fleet_db.add_device(conn, "aa:bb:cc:00:00:02", HASH, HW, owner, state_path="auto")
    fleet_ops.register_frame(conn, "aa:bb:cc:00:00:03", HASH, HW, ACTOR)
    retired = fleet_db.add_device(conn, "aa:bb:cc:00:00:04", HASH, HW, owner, state_path="auto")
    assert fleet_db.park_retired(conn, retired, 1700000000) is not None
    assert live and owned

    def verdict(mac):
        return fleet_ops.prepare_verdict(conn, root, mac, HW).verdict

    assert verdict("aa:bb:cc:00:00:01") == "live"
    assert verdict("aa:bb:cc:00:00:02") == "registered"
    assert verdict("aa:bb:cc:00:00:03") == "pending"
    assert verdict("aa:bb:cc:00:00:04") == "retired"
    assert verdict("aa:bb:cc:00:00:05") == "new"


def test_a_mac_recorded_as_live_in_the_state_root_file_is_live_without_a_database_row(conn, root):
    device_dirs.record_live_macs(root, {MAC})
    assert fleet_ops.prepare_verdict(conn, root, MAC, HW).verdict == "live"


def test_the_live_verdict_wins_over_an_unknown_type(conn, root):
    device_dirs.record_live_macs(root, {MAC})
    assert fleet_ops.prepare_verdict(conn, root, MAC, "nope").verdict == "live"


def test_the_verdict_never_writes(conn, root):
    before = fleet_db.dump_logical(conn)
    fleet_ops.prepare_verdict(conn, root, MAC, HW)
    assert fleet_db.dump_logical(conn) == before


def test_commit_registers_a_pending_frame_with_the_posted_hash_and_one_audit_row(conn, root):
    result = _commit(conn, root)

    row = fleet_db.get_pending_by_mac(conn, MAC)
    assert row["id"] == result.pending_id
    stored = conn.execute(
        "SELECT secret_sha256, hardware_type FROM pending_devices WHERE mac = ?", (MAC,)
    ).fetchone()
    assert (stored["secret_sha256"], stored["hardware_type"]) == (HASH, HW)

    record = json.loads(fleet_db.meta_get(conn, "frame_prep:" + MAC))
    assert record["label_id"] == result.label_id
    assert UUID_V4.match(result.label_id)
    assert (record["hardware_type"], record["release"]) == (HW, RELEASE)
    assert record["prepared_at"] == 1700000000
    assert HASH not in json.dumps(record)

    rows = _audit(conn)
    assert len(rows) == 1
    assert (rows[0]["outcome"], rows[0]["target_type"], rows[0]["target_id"]) == (
        "ok", "pending", result.pending_id)
    detail = json.loads(rows[0]["detail"])
    assert detail == {"hardware_type": HW, "mac": MAC, "release": RELEASE}
    assert HASH not in rows[0]["detail"]


def test_the_label_id_is_random_not_derived_from_the_mac(conn, root):
    first = _commit(conn, root, mac="aa:bb:cc:dd:ee:01")
    second = _commit(conn, root, mac="aa:bb:cc:dd:ee:02")
    assert first.label_id != second.label_id
    assert uuid.UUID(first.label_id).version == 4


@pytest.mark.parametrize("make_known, reason", [
    ("pending", "pending"),
    ("registered", "registered"),
    ("retired", "retired"),
    ("live", "live"),
])
def test_commit_refuses_a_known_mac_and_changes_nothing(conn, root, make_known, reason):
    owner = fleet_db.add_user(conn, "owner@example.test", "admin")
    if make_known == "pending":
        fleet_ops.register_frame(conn, MAC, "cd" * 32, HW, ACTOR)
    elif make_known == "registered":
        fleet_db.add_device(conn, MAC, "cd" * 32, HW, owner, state_path="auto")
    elif make_known == "retired":
        device = fleet_db.add_device(conn, MAC, "cd" * 32, HW, owner, state_path="auto")
        fleet_db.park_retired(conn, device, 1700000000)
    else:
        fleet_db.add_device(conn, MAC, "cd" * 32, HW, owner, state_path=".")
    before = [line for line in fleet_db.dump_logical(conn) if "audit_log" not in line]

    with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
        _commit(conn, root)

    assert excinfo.value.reason == reason
    assert str(excinfo.value) == reason
    assert [line for line in fleet_db.dump_logical(conn) if "audit_log" not in line] == before
    assert fleet_db.meta_get(conn, "frame_prep:" + MAC) is None
    denied = _audit(conn)
    assert [(r["outcome"], json.loads(r["detail"])) for r in denied] == [
        ("denied", {"reason": reason})]


def test_commit_refuses_the_live_mac_recorded_only_in_the_state_root_file(conn, root):
    device_dirs.record_live_macs(root, {MAC})
    with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
        _commit(conn, root)
    assert excinfo.value.reason == "live"
    assert fleet_db.get_pending_by_mac(conn, MAC) is None


def test_commit_refuses_an_unknown_type(conn, root):
    with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
        _commit(conn, root, hardware_type="nope")
    assert excinfo.value.reason == "unknown_type"
    assert fleet_db.get_pending_by_mac(conn, MAC) is None


@pytest.mark.parametrize("bad", ["", "AB" * 32, "ab" * 31, "zz" * 32, "ab" * 32 + "\n"])
def test_commit_refuses_a_hash_that_is_not_64_lowercase_hex(conn, root, bad):
    with pytest.raises(ValueError):
        _commit(conn, root, secret_sha256=bad)
    assert fleet_db.get_pending_by_mac(conn, MAC) is None
    assert _audit(conn) == []


def test_commit_refuses_a_bad_mac(conn, root):
    with pytest.raises(ValueError):
        _commit(conn, root, mac="aa:bb")


def test_a_failure_inside_the_transaction_leaves_no_half_registered_frame(conn, root, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(fleet_db, "meta_set", broken)
    with pytest.raises(RuntimeError):
        _commit(conn, root)
    assert fleet_db.get_pending_by_mac(conn, MAC) is None
    assert _audit(conn) == []
    assert not conn.in_transaction


def test_two_simultaneous_commits_for_one_mac_have_exactly_one_winner(root):
    fleet_db.connect(root).close()
    outcomes = []
    barrier = threading.Barrier(2)

    def run(hash_value):
        own = fleet_db.connect(root)
        try:
            barrier.wait()
            try:
                _commit(own, root, secret_sha256=hash_value)
                outcomes.append("won")
            except fleet_ops.PrepareRefused as refusal:
                outcomes.append(refusal.reason)
        finally:
            own.close()

    threads = [threading.Thread(target=run, args=(h * 32,)) for h in ("ab", "cd")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(outcomes) == ["pending", "won"]
    check = fleet_db.connect(root)
    try:
        count = check.execute(
            "SELECT COUNT(*) FROM pending_devices WHERE mac = ?", (MAC,)).fetchone()[0]
    finally:
        check.close()
    assert count == 1
