# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for the frame-preparation operation in server.fleet_ops: the verdict
the console asks before it writes to a chip, and the commit that registers a
frame once its flash has been verified.

Every case runs against a real fleet.db in a temporary state root.
"""
import dataclasses
import json
import os
import re
import sqlite3
import threading
import uuid

import fleet_console_support as fx
import pytest

from server import device_dirs, fleet_db, fleet_ops, frame_profile, hardware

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


SECOND_ON = {hardware.SECOND_ENV_VAR: "1"}


def _commit(conn, root, mac=MAC, hardware_type=HW, secret_sha256=HASH, now=1700000000,
            release=RELEASE, actor=ACTOR, environ=None, **options):
    # A preparation carries the frame's profile unless a test names one (or None); a Reset
    # (replace=True) carries none.
    if not options.get("replace"):
        options.setdefault("profile", "plane")
    return fleet_ops.prepare_commit(
        conn, root, mac, hardware_type, release, secret_sha256, actor,
        now=now, environ=environ, **options)


def _frozen(conn):
    """Everything fleet.db holds except the audit log."""
    return [line for line in fleet_db.dump_logical(conn) if "audit_log" not in line]


def _admin(conn, email="admin@example.test"):
    return fleet_db.add_user(conn, email, "admin")


def _record(conn, mac=MAC):
    return json.loads(fleet_db.meta_get(conn, "frame_prep:" + mac))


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


def test_an_unknown_or_simulated_type_has_no_verdict_but_unknown_type(conn, root, monkeypatch):
    monkeypatch.delenv(hardware.SECOND_ENV_VAR, raising=False)
    monkeypatch.delenv(hardware.SIM_ENV_VAR, raising=False)
    assert fleet_ops.prepare_verdict(conn, root, MAC, "nope").verdict == "unknown_type"
    assert fleet_ops.prepare_verdict(conn, root, MAC, hardware.SIM_CLONE_KEY).verdict == "unknown_type"
    # A gated type is unknown until its gate is on.
    assert fleet_ops.prepare_verdict(conn, root, MAC, SECOND).verdict == "unknown_type"
    environ = {hardware.SECOND_ENV_VAR: "1"}
    assert fleet_ops.prepare_verdict(conn, root, MAC, SECOND, environ).verdict == "new"


def test_a_registered_pending_and_retired_frame_each_get_their_own_verdict(conn, root):
    owner = fleet_db.add_user(conn, "owner@example.test", "admin")
    first = fleet_db.add_device(conn, "aa:bb:cc:00:00:01", HASH, HW, owner, state_path="auto")
    owned = fleet_db.add_device(conn, "aa:bb:cc:00:00:02", HASH, HW, owner, state_path="auto")
    fleet_ops.register_frame(conn, "aa:bb:cc:00:00:03", HASH, HW, ACTOR)
    retired = fleet_db.add_device(conn, "aa:bb:cc:00:00:04", HASH, HW, owner, state_path="auto")
    assert fleet_db.park_retired(conn, retired, 1700000000) is not None
    assert first and owned

    def verdict(mac):
        return fleet_ops.prepare_verdict(conn, root, mac, HW).verdict

    assert verdict("aa:bb:cc:00:00:01") == "registered"
    assert verdict("aa:bb:cc:00:00:02") == "registered"
    assert verdict("aa:bb:cc:00:00:03") == "pending"
    assert verdict("aa:bb:cc:00:00:04") == "retired"
    assert verdict("aa:bb:cc:00:00:05") == "new"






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
    assert detail == {
        "hardware_type": HW, "mac": MAC, "release": RELEASE, "mode": "new", "pack_mah": 10000,
        "profile": "plane"}
    assert HASH not in rows[0]["detail"]


def test_the_label_id_is_random_not_derived_from_the_mac(conn, root):
    first = _commit(conn, root, mac="aa:bb:cc:dd:ee:01")
    second = _commit(conn, root, mac="aa:bb:cc:dd:ee:02")
    assert first.label_id != second.label_id
    assert uuid.UUID(first.label_id).version == 4


@pytest.mark.parametrize("make_known, reason", [
    ("pending", "already_registered"),
    ("registered", "already_registered"),
    ("retired", "retired"),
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

    assert sorted(outcomes) == ["already_registered", "won"]
    check = fleet_db.connect(root)
    try:
        count = check.execute(
            "SELECT COUNT(*) FROM pending_devices WHERE mac = ?", (MAC,)).fetchone()[0]
    finally:
        check.close()
    assert count == 1


# ---- verdict table and refusals ------------------------------------------


def test_verdict_table_names_every_case_and_when_replacement_is_allowed(conn, root):
    seed = fx.seed_fleet(root)
    # A second registered frame whose stored type is the evaluation type.
    fleet_db.add_device(
        conn, "aa:bb:cc:00:00:06", HASH, SECOND, seed.owner_id, state_path="auto",
        environ=SECOND_ON)

    def verdict(mac, hardware_type=HW, environ=None):
        result = fleet_ops.prepare_verdict(conn, root, mac, hardware_type, environ)
        return result.verdict, result.replace_allowed

    assert verdict(fx.MAC_NEW) == ("new", False)
    assert verdict(fx.MAC_PENDING) == ("pending", True)
    assert verdict(fx.MAC_OWNED) == ("registered", True)
    assert verdict(fx.MAC_RETIRED) == ("retired", False)
    # The seeded default frame is an ordinary registered frame.
    assert verdict(fx.MAC_LIVE) == ("registered", True)
    assert verdict(fx.MAC_NEW, "nope") == ("unknown_type", False)
    # A registered frame offered under another type may not be replaced.
    assert verdict("aa:bb:cc:00:00:06", HW, SECOND_ON) == ("registered", False)
    assert verdict("aa:bb:cc:00:00:06", SECOND, SECOND_ON) == ("registered", True)




def test_a_pending_or_registered_mac_needs_the_replace_mode(conn, root):
    fx.seed_fleet(root)
    for mac in (fx.MAC_PENDING, fx.MAC_OWNED):
        before = _frozen(conn)
        with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
            _commit(conn, root, mac=mac, secret_sha256="cd" * 32)
        assert excinfo.value.reason == "already_registered"
        assert _frozen(conn) == before


def test_a_retired_mac_is_refused_even_with_replace(conn, root):
    fx.seed_fleet(root)
    before = _frozen(conn)
    with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
        _commit(conn, root, mac=fx.MAC_RETIRED, secret_sha256="cd" * 32, replace=True)
    assert excinfo.value.reason == "retired"
    assert _frozen(conn) == before


@pytest.mark.parametrize("replace", [False, True])
def test_an_unknown_type_is_refused_in_every_mode(conn, root, replace):
    fx.seed_fleet(root)
    for mac in (fx.MAC_NEW, fx.MAC_PENDING):
        before = _frozen(conn)
        with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
            _commit(conn, root, mac=mac, hardware_type="nope", replace=replace)
        assert excinfo.value.reason == "unknown_type"
        assert _frozen(conn) == before


def test_replace_needs_a_record(conn, root):
    before = _frozen(conn)
    with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
        _commit(conn, root, replace=True)
    assert excinfo.value.reason == "not_registered"
    assert _frozen(conn) == before
    assert fleet_db.get_pending_by_mac(conn, MAC) is None
    assert [json.loads(r["detail"]) for r in _audit(conn, fleet_ops.ACTION_RESET)] == [
        {"reason": "not_registered"}]


def test_replace_pending_swaps_the_row_and_drops_the_old_pairing_directory(conn, root):
    seed = fx.seed_fleet(root)
    old_dir = fleet_ops.pairing_dir(root, seed.pending_id)
    os.makedirs(old_dir)
    with open(os.path.join(old_dir, "state.json"), "w", encoding="utf-8") as handle:
        handle.write("{}")
    fx.issue_code(root, seed.pending_id)

    result = _commit(conn, root, mac=fx.MAC_PENDING, replace=True)

    assert result.mode == "replace_pending"
    assert result.device_id is None
    assert result.pending_id != seed.pending_id
    assert fleet_db.get_pending(conn, seed.pending_id) is None
    stored = conn.execute(
        "SELECT secret_sha256 FROM pending_devices WHERE id = ?", (result.pending_id,)
    ).fetchone()
    assert stored["secret_sha256"] == HASH
    assert not os.path.exists(old_dir)
    with pytest.raises(fleet_ops.ClaimRefused):
        fleet_ops.claim_pairing_code(conn, root, fx.FAKE_CODE, seed.owner_id, ACTOR)


def test_replace_registered_takes_the_frame_off_its_owner_and_parks_it_pending(conn, root):
    seed = fx.seed_fleet(root)
    fleet_db.set_device_token(conn, fx.MAC_OWNED, "issued-device-token")
    device_dir = os.path.join(root, device_dirs.DEVICES_DIRNAME, seed.owned_id)
    os.makedirs(device_dir, exist_ok=True)
    with open(os.path.join(device_dir, "config.json"), "w", encoding="utf-8") as handle:
        handle.write("{}")

    result = _commit(conn, root, mac=fx.MAC_OWNED, replace=True)

    assert (result.mode, result.device_id) == ("replace_registered", None)
    assert result.pending_id is not None
    assert fleet_db.get_device_by_mac(conn, fx.MAC_OWNED) is None, "the owner link is gone"
    assert fleet_db.get_device(conn, seed.owned_id) is None
    pending = conn.execute(
        "SELECT secret_sha256, token, status, hardware_type, code_hash FROM pending_devices "
        "WHERE mac = ?", (fx.MAC_OWNED,)).fetchone()
    assert dict(pending) == {
        "secret_sha256": HASH, "token": None, "status": "pending",
        "hardware_type": HW, "code_hash": None}
    assert os.path.exists(os.path.join(device_dir, "config.json")), "no data was deleted"
    assert conn.execute(
        "SELECT COUNT(*) FROM devices WHERE owner_user_id = ?", (seed.owner_id,)
    ).fetchone()[0] == 0


def test_a_reset_frame_can_be_paired_by_someone_else_with_a_new_directory(conn, root):
    seed = fx.seed_fleet(root)
    result = _commit(conn, root, mac=fx.MAC_OWNED, replace=True)
    fx.issue_code(root, result.pending_id)

    claimed = fleet_ops.claim_pairing_code(conn, root, fx.FAKE_CODE, seed.admin2_id, ACTOR)

    device = fleet_db.get_device_by_mac(conn, fx.MAC_OWNED)
    assert device is not None and device["owner_user_id"] == seed.admin2_id
    assert claimed.device_id != seed.owned_id and device["name"] is None


def test_a_reset_removes_the_co_managers_with_the_owner_and_says_so(conn, root):
    seed = fx.seed_fleet(root)
    fleet_db.add_co_manager(conn, seed.owned_id, seed.user_id, seed.admin_id)

    _commit(conn, root, mac=fx.MAC_OWNED, replace=True)

    assert conn.execute("SELECT COUNT(*) FROM device_co_managers").fetchone()[0] == 0
    removals = [json.loads(r["detail"]) for r in _audit(conn, "device.co_manager_remove")]
    assert removals == [{"co_manager_user_id": seed.user_id, "via": "reset"}]
    detail = json.loads(_audit(conn, fleet_ops.ACTION_RESET)[0]["detail"])
    assert detail["co_managers_removed"] == 1


def test_the_reset_audit_row_records_the_detachment_and_nothing_secret(conn, root):
    seed = fx.seed_fleet(root)
    fleet_db.set_device_token(conn, fx.MAC_OWNED, "issued-device-token")

    result = _commit(conn, root, mac=fx.MAC_OWNED, replace=True)

    rows = _audit(conn, fleet_ops.ACTION_RESET)
    assert [(r["outcome"], r["target_type"], r["target_id"]) for r in rows] == [
        ("ok", "device", seed.owned_id)]
    detail = json.loads(rows[0]["detail"])
    assert detail == {
        "mac": fx.MAC_OWNED, "hardware_type": HW, "release": RELEASE,
        "mode": "replace_registered", "pack_mah": 10000, "detached": True,
        "previous_device_id": seed.owned_id, "previous_owner_user_id": seed.owner_id,
        "co_managers_removed": 0, "pending_id": result.pending_id}
    text = rows[0]["detail"]
    for forbidden in (HASH, "issued-device-token", fx.OWNER_EMAIL, "Kitchen"):
        assert forbidden not in text
    assert _audit(conn, fleet_ops.ACTION_PREPARE) == []


def test_replacing_a_pending_frame_detaches_nothing_and_says_so(conn, root):
    fx.seed_fleet(root)
    _commit(conn, root, mac=fx.MAC_PENDING, replace=True)
    detail = json.loads(_audit(conn, fleet_ops.ACTION_RESET)[0]["detail"])
    assert "detached" not in detail and "previous_owner_user_id" not in detail


def test_a_second_identical_reset_of_a_registered_frame_is_a_replay_and_writes_nothing(
        conn, root):
    fx.seed_fleet(root)
    first = _commit(conn, root, mac=fx.MAC_OWNED, replace=True)
    before = _frozen(conn)

    again = _commit(conn, root, mac=fx.MAC_OWNED, replace=True)

    assert again.label_id == first.label_id and again.pending_id == first.pending_id
    assert _frozen(conn) == before
    assert len(_audit(conn, fleet_ops.ACTION_RESET)) == 1


def test_replace_registered_under_another_type_is_refused(conn, root):
    fx.seed_fleet(root)
    before = _frozen(conn)
    with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
        _commit(conn, root, mac=fx.MAC_OWNED, hardware_type=SECOND,
                environ=SECOND_ON, replace=True)
    assert excinfo.value.reason == "type_mismatch"
    assert _frozen(conn) == before


@pytest.mark.parametrize("damage", ["garbage", "truncated"])
def test_fail_closed_an_unreadable_database_gives_no_verdict(tmp_path, damage):
    root = str(tmp_path)
    path = os.path.join(root, fleet_db.FLEET_DB_FILENAME)
    fleet_db.connect(root).close()
    if damage == "garbage":
        with open(path, "wb") as handle:
            handle.write(b"this is not a database" * 200)
    else:
        with open(path, "r+b") as handle:
            handle.truncate(300)
    raw = sqlite3.connect(path, isolation_level=None)
    raw.row_factory = sqlite3.Row
    try:
        with pytest.raises(sqlite3.DatabaseError):
            fleet_ops.prepare_verdict(raw, root, MAC, HW)
        with pytest.raises(sqlite3.DatabaseError):
            _commit(raw, root)
    finally:
        raw.close()




def test_verdict_is_read_only(conn, root):
    fx.seed_fleet(root)
    watcher = fleet_db.connect(root)
    tables = ("devices", "pending_devices", "audit_log", "meta")

    def counts():
        return [watcher.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables]

    try:
        before = (counts(), watcher.execute("PRAGMA data_version").fetchone()[0])
        for mac in (fx.MAC_NEW, fx.MAC_PENDING, fx.MAC_OWNED, fx.MAC_RETIRED,
                    fx.MAC_LIVE):
            fleet_ops.prepare_verdict(conn, root, mac, HW)
        assert fleet_ops.prepare_verdict(conn, root, fx.MAC_NEW, "nope").verdict == "unknown_type"
        after = (counts(), watcher.execute("PRAGMA data_version").fetchone()[0])
    finally:
        watcher.close()
    assert after == before


# ---- the commit record ---------------------------------------------------


def test_idempotent_commit_returns_the_first_label_and_writes_nothing_more(conn, root):
    first = _commit(conn, root)
    after_first = _frozen(conn)
    second = _commit(conn, root, now=1700009999)

    assert second == first
    assert _frozen(conn) == after_first
    assert [r["outcome"] for r in _audit(conn)] == ["ok"]
    count = conn.execute("SELECT COUNT(*) FROM pending_devices").fetchone()[0]
    assert count == 1


def test_a_repeat_with_another_release_or_hash_is_not_a_repeat(conn, root):
    _commit(conn, root)
    for options in ({"release": "fw-v9.9.9"}, {"secret_sha256": "cd" * 32}):
        with pytest.raises(fleet_ops.PrepareRefused) as excinfo:
            _commit(conn, root, **options)
        assert excinfo.value.reason == "already_registered"


def test_concurrent_commits_with_different_hashes_have_one_winner(root):
    fleet_db.connect(root).close()
    outcomes = []
    barrier = threading.Barrier(10)

    def run(index):
        own = fleet_db.connect(root)
        try:
            barrier.wait()
            try:
                outcomes.append(_commit(own, root, secret_sha256=("%02x" % index) * 32).label_id)
            except fleet_ops.PrepareRefused as refusal:
                outcomes.append(refusal.reason)
        finally:
            own.close()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert outcomes.count("already_registered") == 9
    assert len([o for o in outcomes if UUID_V4.match(o)]) == 1


def test_concurrent_commits_with_one_hash_all_return_the_same_label(root):
    fleet_db.connect(root).close()
    labels = []
    barrier = threading.Barrier(10)

    def run():
        own = fleet_db.connect(root)
        try:
            barrier.wait()
            labels.append(_commit(own, root).label_id)
        finally:
            own.close()

    threads = [threading.Thread(target=run) for _ in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(labels) == 10 and len(set(labels)) == 1
    check = fleet_db.connect(root)
    try:
        assert check.execute("SELECT COUNT(*) FROM audit_log WHERE outcome = 'ok'").fetchone()[0] == 1
    finally:
        check.close()


def test_meta_snapshot_holds_the_pack_the_type_had_at_commit_time(conn, root, monkeypatch):
    admin = _admin(conn)
    actor = fleet_db.AuditActor(admin, "admin", "127.0.0.1")
    result = _commit(conn, root, actor=actor)

    record = _record(conn)
    assert sorted(record) == sorted([
        "label_id", "hardware_type", "release", "pack_nominal_mah", "prepared_at",
        "prepared_by", "mode"])
    assert record["label_id"] == result.label_id and UUID_V4.match(record["label_id"])
    assert (record["hardware_type"], record["release"], record["mode"]) == (HW, RELEASE, "new")
    assert record["pack_nominal_mah"] == 10000
    assert (record["prepared_at"], record["prepared_by"]) == (1700000000, admin)
    assert fleet_db.meta_get(conn, "frame_label:" + result.label_id) == MAC

    changed = dataclasses.replace(
        hardware.REGISTRY[HW], pack=dataclasses.replace(hardware.REGISTRY[HW].pack, nominal_mah=1234))
    monkeypatch.setattr(hardware, "REGISTRY", {**hardware.REGISTRY, HW: changed})
    assert _record(conn)["pack_nominal_mah"] == 10000
    _commit(conn, root, mac="aa:bb:cc:dd:ee:02")
    assert _record(conn, "aa:bb:cc:dd:ee:02")["pack_nominal_mah"] == 1234


def test_a_record_stored_before_the_note_was_removed_is_read_without_it(conn, root):
    result = _commit(conn, root)
    stored = _record(conn)
    stored["pack_note"] = "lot 7"
    fleet_db.meta_set(conn, "frame_prep:" + MAC, json.dumps(stored))

    found = fleet_ops.prepared_record(conn, result.label_id)

    assert found is not None
    assert (found.label_id, found.hardware_type, found.pack_nominal_mah) == (
        result.label_id, HW, 10000)
    assert "pack_note" not in found._fields
    assert _record(conn)["pack_note"] == "lot 7", "reading does not rewrite the record"


def test_a_commit_takes_no_note_and_stores_none(conn, root):
    with pytest.raises(TypeError):
        _commit(conn, root, note="lot 7")
    assert fleet_db.meta_get(conn, "frame_prep:" + MAC) is None
    _commit(conn, root)
    assert "pack_note" not in _record(conn)


def test_a_type_without_a_pack_records_null(conn, root, monkeypatch):
    bare = dataclasses.replace(hardware.REGISTRY[HW], pack=None)
    monkeypatch.setattr(hardware, "REGISTRY", {**hardware.REGISTRY, HW: bare})
    _commit(conn, root)
    assert _record(conn)["pack_nominal_mah"] is None
    detail = json.loads(_audit(conn)[0]["detail"])
    assert detail["pack_mah"] is None


def test_label_lookup_resolves_only_a_record_whose_frame_still_exists(conn, root):
    result = _commit(conn, root)
    found = fleet_ops.prepared_record(conn, result.label_id)
    assert found is not None
    assert (found.mac, found.label_id, found.hardware_type, found.release) == (
        MAC, result.label_id, HW, RELEASE)
    assert (found.pack_nominal_mah, found.mode) == (10000, "new")

    for bad in ("", "not-a-uuid", "../etc/passwd", str(uuid.uuid1()), str(uuid.uuid4()),
                result.label_id.upper(), result.label_id + "\n"):
        assert fleet_ops.prepared_record(conn, bad) is None

    assert fleet_db.delete_pending(conn, result.pending_id)
    assert fleet_ops.prepared_record(conn, result.label_id) is None


def test_audit_rows_carry_allow_listed_facts_and_no_secret(conn, root):
    _commit(conn, root)
    with pytest.raises(fleet_ops.PrepareRefused):
        _commit(conn, root, secret_sha256="cd" * 32)

    rows = [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY id")]
    assert [(r["action"], r["outcome"]) for r in rows] == [
        ("frame.prepare", "ok"), ("frame.prepare", "denied")]
    assert sorted(json.loads(rows[0]["detail"])) == [
        "hardware_type", "mac", "mode", "pack_mah", "profile", "release"]
    assert json.loads(rows[1]["detail"]) == {"reason": "already_registered"}
    text = json.dumps(rows)
    for secret in (HASH, "cd" * 32):
        assert secret not in text
    meta_text = json.dumps([tuple(r) for r in conn.execute("SELECT key, value FROM meta")])
    assert HASH not in meta_text and "cd" * 32 not in meta_text


def test_the_audit_action_follows_the_intent(conn, root):
    seed = fx.seed_fleet(root)

    _commit(conn, root, mac=fx.MAC_NEW)
    assert len(_audit(conn, "frame.prepare")) == 1 and _audit(conn, "frame.reset") == []

    _commit(conn, root, mac=fx.MAC_PENDING, replace=True)
    assert len(_audit(conn, "frame.reset")) == 1 and len(_audit(conn, "frame.prepare")) == 1

    with pytest.raises(fleet_ops.PrepareRefused):
        _commit(conn, root, mac=fx.MAC_RETIRED)
    with pytest.raises(fleet_ops.PrepareRefused):
        _commit(conn, root, mac=fx.MAC_RETIRED, replace=True)
    assert [r["outcome"] for r in _audit(conn, "frame.prepare")] == ["ok", "denied"]
    assert [r["outcome"] for r in _audit(conn, "frame.reset")] == ["ok", "denied"]
    ok_reset = json.loads(_audit(conn, "frame.reset")[0]["detail"])
    assert ok_reset["mode"] == "replace_pending"
    assert seed.pending_id


def test_a_reset_over_a_frame_with_a_record_keeps_its_label_and_pack(conn, root):
    admin = _admin(conn)
    first = fleet_db.AuditActor(admin, "admin", "127.0.0.1")
    second_admin = _admin(conn, "admin2@example.test")
    second = fleet_db.AuditActor(second_admin, "admin2", "127.0.0.1")
    original = _commit(conn, root, actor=first)
    before = fleet_ops.prepared_record(conn, original.label_id)

    result = _commit(
        conn, root, secret_sha256="cd" * 32, release="fw-v1.3.0", now=1700005000,
        actor=second, replace=True)

    assert result.label_id == original.label_id and result.mode == "replace_pending"
    record = _record(conn)
    assert record["pack_nominal_mah"] == 10000
    assert (record["prepared_at"], record["prepared_by"]) == (1700000000, admin)
    assert (record["release"], record["mode"]) == ("fw-v1.3.0", "replace_pending")
    assert (record["reset_at"], record["reset_by"]) == (1700005000, second_admin)
    assert fleet_db.meta_get(conn, "frame_label:" + original.label_id) == MAC
    after = fleet_ops.prepared_record(conn, original.label_id)
    assert before is not None and after is not None and after.label_id == before.label_id


def test_a_reset_over_a_claimed_frame_keeps_its_label_too(conn, root):
    owner = fleet_db.add_user(conn, "owner@example.test", "user")
    original = _commit(conn, root)
    fx.issue_code(root, original.pending_id)
    fleet_ops.claim_pairing_code(conn, root, fx.FAKE_CODE, owner, ACTOR)

    result = _commit(conn, root, secret_sha256="cd" * 32, release="fw-v1.3.0", replace=True)

    assert (result.mode, result.label_id, result.device_id) == (
        "replace_registered", original.label_id, None)
    assert fleet_db.get_device_by_mac(conn, MAC) is None
    assert fleet_db.get_pending_by_mac(conn, MAC) is not None
    assert _record(conn)["mode"] == "replace_registered"
    assert fleet_ops.prepared_record(conn, original.label_id) is not None


def test_a_reset_over_a_frame_with_no_record_writes_a_full_new_one(conn, root):
    fleet_ops.register_frame(conn, MAC, "cd" * 32, HW, ACTOR)
    assert fleet_db.meta_get(conn, "frame_prep:" + MAC) is None

    result = _commit(conn, root, replace=True)

    record = _record(conn)
    assert record["label_id"] == result.label_id and UUID_V4.match(result.label_id)
    assert record["pack_nominal_mah"] == 10000
    assert (record["prepared_at"], record["reset_at"]) == (1700000000, 1700000000)
    assert fleet_ops.prepared_record(conn, result.label_id) is not None


def test_replacing_a_pending_frame_under_another_type_takes_that_types_pack(conn, root):
    original = _commit(conn, root)
    result = _commit(
        conn, root, hardware_type=SECOND, environ=SECOND_ON, secret_sha256="cd" * 32,
        replace=True)
    record = _record(conn)
    assert result.label_id == original.label_id
    assert (record["hardware_type"], record["pack_nominal_mah"]) == (SECOND, 3000)


def test_no_schema_step_and_only_four_tables_change(tmp_path):
    root = str(tmp_path)
    fresh = fleet_db.connect(root)
    try:
        tables = [r[0] for r in fresh.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        version = fleet_db.schema_version(fresh)
        schema = [tuple(r) for r in fresh.execute("SELECT type, name, sql FROM sqlite_master")]
        untouched = [t for t in tables
                     if t not in ("meta", "pending_devices", "devices", "audit_log")
                     and not t.startswith("sqlite_")]
        rows_before = {t: [tuple(r) for r in fresh.execute(f"SELECT * FROM {t}")] for t in untouched}

        _commit(fresh, root)
        fx.issue_code(root, fleet_db.get_pending_by_mac(fresh, MAC)["id"])
        _commit(fresh, root, secret_sha256="cd" * 32, replace=True)

        assert fleet_db.schema_version(fresh) == version
        assert [tuple(r) for r in fresh.execute("SELECT type, name, sql FROM sqlite_master")] == schema
        assert {t: [tuple(r) for r in fresh.execute(f"SELECT * FROM {t}")]
                for t in untouched} == rows_before
    finally:
        fresh.close()
    readonly = fleet_db.connect_readonly(root)
    try:
        assert fleet_db.meta_get(readonly, "frame_prep:" + MAC) is not None
    finally:
        readonly.close()


def _stored_profile(conn, mac=MAC):
    return fleet_db.meta_get(conn, frame_profile.PROFILE_META_PREFIX + mac)


@pytest.mark.parametrize("profile", frame_profile.PROFILES)
def test_a_preparation_stores_its_profile_and_names_it_in_its_audit_row(conn, root, profile):
    _commit(conn, root, profile=profile)

    assert _stored_profile(conn) == profile
    [row] = _audit(conn)
    assert row["outcome"] == "ok"
    assert json.loads(row["detail"])["profile"] == profile
    assert _audit(conn, frame_profile.ACTION_PROFILE) == []


@pytest.mark.parametrize("bad", ["other", "", "Photo", "photo\n"])
def test_an_unknown_profile_is_refused_before_any_write(conn, root, bad):
    before = fleet_db.dump_logical(conn)
    with pytest.raises(ValueError):
        _commit(conn, root, profile=bad)
    assert fleet_db.dump_logical(conn) == before
    assert fleet_db.get_pending_by_mac(conn, MAC) is None
    assert _stored_profile(conn) is None


def test_a_reset_with_a_profile_is_refused_before_any_write(conn, root):
    fx.seed_fleet(root)
    before = fleet_db.dump_logical(conn)
    with pytest.raises(ValueError):
        _commit(conn, root, mac=fx.MAC_PENDING, replace=True, profile="plane")
    assert fleet_db.dump_logical(conn) == before
    assert _stored_profile(conn, fx.MAC_PENDING) is None


def test_a_reset_keeps_the_stored_profile_and_its_audit_row_names_none(conn, root):
    fx.seed_fleet(root)
    frame_profile.set_profile(conn, ACTOR, fx.MAC_PENDING, "photo")

    _commit(conn, root, mac=fx.MAC_PENDING, replace=True)

    assert _stored_profile(conn, fx.MAC_PENDING) == "photo"
    [row] = _audit(conn, fleet_ops.ACTION_RESET)
    assert "profile" not in json.loads(row["detail"])


def test_a_refused_preparation_stores_no_profile(conn, root):
    fleet_ops.register_frame(conn, MAC, "cd" * 32, HW, ACTOR)
    with pytest.raises(fleet_ops.PrepareRefused):
        _commit(conn, root, profile="photo")
    assert _stored_profile(conn) is None
    assert [r["outcome"] for r in _audit(conn)] == ["denied"]


def test_an_identical_retry_with_its_profile_writes_nothing_more(conn, root):
    first = _commit(conn, root, profile="both")
    after_first = fleet_db.dump_logical(conn)

    second = _commit(conn, root, now=1700009999, profile="both")

    assert second == first
    assert fleet_db.dump_logical(conn) == after_first
    assert _stored_profile(conn) == "both"


def test_a_preparation_without_profile_is_refused_before_any_write(conn, root):
    before = fleet_db.dump_logical(conn)
    with pytest.raises(ValueError):
        _commit(conn, root, profile=None)
    with pytest.raises(ValueError):
        fleet_ops.prepare_commit(conn, root, MAC, HW, RELEASE, HASH, ACTOR, now=1700000000)
    assert fleet_db.dump_logical(conn) == before
    assert fleet_db.get_pending_by_mac(conn, MAC) is None
    assert fleet_db.meta_get(conn, "frame_prep:" + MAC) is None
    assert _stored_profile(conn) is None
    assert _audit(conn) == []
