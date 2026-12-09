#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for server.fleet_ops: register, claim, retire, re-activate, reassign."""
import contextlib
import gzip
import hmac
import json
import os
import sqlite3
import threading
import types

import pytest
import skypane_live_state as live

import server.fleet_db as fleet_db
from server import device_dirs, fleet_ops, hardware, history_archive, history_db, panel_format
from server.pairing import code as pairing_code

SECRET = "ab" * 32
MAC = "aa:bb:cc:dd:ee:01"
MAC2 = "aa:bb:cc:dd:ee:02"
CODE = "ABCD2345"
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")
HW = hardware.LEGACY_KEY
WHITE_BYTE = (panel_format.WHITE << 4) | panel_format.WHITE
ops_action_archive = fleet_ops.ACTION_HISTORY_ARCHIVE
PANEL_BYTES = (hardware.REGISTRY[HW].width // 2) * hardware.REGISTRY[HW].height


@pytest.fixture
def root(tmp_path):
    return str(tmp_path)


@pytest.fixture
def conn(root):
    c = fleet_db.connect(root)
    yield c
    c.close()


@pytest.fixture
def owner(conn):
    return fleet_db.add_user(conn, "owner@example.test", "admin")


def _issue(conn, pending_id, code=CODE, expires=None, now=1000):
    salt = pairing_code.new_salt()
    fleet_db.issue_pending_code(
        conn, pending_id, salt, pairing_code.hash_code(salt, code),
        now + 600 if expires is None else expires,
    )


def _pending(conn, mac=MAC, code=CODE, token=None, **kw):
    pid = fleet_ops.register_frame(conn, mac, SECRET, HW, ACTOR)
    if token:
        fleet_db.set_pending_token(conn, mac, token)
    if code:
        _issue(conn, pid, code, **kw)
    return pid


def _logical(conn):
    """The logical dump of fleet.db without the history-archive audit rows,
    which an archive that preceded a refused or rolled-back change leaves."""
    return [
        line for line in fleet_db.dump_logical(conn)
        if ops_action_archive not in line
    ]


def _audit_rows(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY id")]


# ---- register --------------------------------------------------


def test_register_normalises_and_audits(conn):
    pid = fleet_ops.register_frame(conn, "AA:BB:CC:DD:EE:01", SECRET, HW, ACTOR)
    row = fleet_db.get_pending(conn, pid)
    assert row["mac"] == MAC and row["status"] == "pending"
    assert conn.execute("SELECT token FROM pending_devices").fetchone()[0] is None
    audit = _audit_rows(conn)
    assert [a["action"] for a in audit] == ["frame.register"]
    assert audit[0]["target_id"] == pid and audit[0]["outcome"] == "ok"
    assert SECRET not in repr(audit)


@pytest.mark.parametrize("typed", [MAC + "\n", " " + MAC.upper() + "\r\n"])
def test_register_strips_the_typed_mac_before_checking_it(conn, typed):
    pid = fleet_ops.register_frame(conn, typed, SECRET, HW, ACTOR)
    assert fleet_db.get_pending(conn, pid)["mac"] == MAC
    assert [r["mac"] for r in fleet_db.list_pending(conn)] == [MAC]


@pytest.mark.parametrize(
    "mac,secret,hw",
    [
        ("nope", SECRET, HW),
        (MAC, "short", HW),
        (MAC, "AB" * 32, HW),
        (MAC, "plaintext-secret", HW),
        (MAC, SECRET, "no-such-hardware"),
    ],
)
def test_register_rejects_bad_input_and_writes_nothing(conn, mac, secret, hw):
    with pytest.raises(ValueError):
        fleet_ops.register_frame(conn, mac, secret, hw, ACTOR)
    assert fleet_db.list_pending(conn) == []
    assert _audit_rows(conn) == []


def test_register_duplicate_mac_pending_or_device(conn, owner):
    fleet_ops.register_frame(conn, MAC, SECRET, HW, ACTOR)
    with pytest.raises(fleet_ops.DuplicateFrame):
        fleet_ops.register_frame(conn, MAC, SECRET, HW, ACTOR)
    fleet_db.add_device(conn, MAC2, SECRET, HW, owner)
    with pytest.raises(fleet_ops.DuplicateFrame):
        fleet_ops.register_frame(conn, MAC2, SECRET, HW, ACTOR)


# ---- claim ------------------------------------------------------


def test_claim_creates_device_dir_and_audit(conn, root, owner):
    pid = _pending(conn, token="tok-fake")
    os.makedirs(fleet_ops.pairing_dir(root, pid))
    res = fleet_ops.claim_pairing_code(conn, root, "abcd-2345", owner, ACTOR, now=1000)
    assert res.pending_id == pid and res.owner_user_id == owner
    assert fleet_db.get_pending(conn, pid) is None
    dev = conn.execute("SELECT * FROM devices WHERE id = ?", (res.device_id,)).fetchone()
    assert (dev["mac"], dev["secret_sha256"], dev["hardware_type"], dev["token"]) == (
        MAC, SECRET, HW, "tok-fake")
    assert dev["owner_user_id"] == owner
    assert dev["state_path"] == "devices/" + res.device_id
    directory = os.path.join(root, "devices", res.device_id)
    with open(os.path.join(directory, "device_config.json")) as fh:
        assert json.load(fh) == {"wake_interval_s": 900}
    panel = open(os.path.join(directory, "panel.bin"), "rb").read()
    assert len(panel) == PANEL_BYTES and set(panel) == {WHITE_BYTE}
    claim = [a for a in _audit_rows(conn) if a["action"] == "pairing.claim"]
    assert len(claim) == 1 and claim[0]["outcome"] == "ok"
    assert claim[0]["target_id"] == res.device_id
    assert not os.path.exists(fleet_ops.pairing_dir(root, pid))
    assert CODE not in repr(_audit_rows(conn))


def test_claim_race_has_exactly_one_winner(conn, root, owner):
    _pending(conn)
    barrier = threading.Barrier(2)
    results = []

    def worker():
        c = fleet_db.connect(root)
        try:
            barrier.wait()
            try:
                results.append(fleet_ops.claim_pairing_code(c, root, CODE, owner, ACTOR, now=1000))
            except fleet_ops.ClaimRefused as exc:
                results.append(exc)
        finally:
            c.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wins = [r for r in results if isinstance(r, fleet_ops.ClaimResult)]
    refused = [r for r in results if isinstance(r, fleet_ops.ClaimRefused)]
    assert len(wins) == 1 and len(refused) == 1
    assert conn.execute("SELECT count(*) FROM devices").fetchone()[0] == 1
    assert os.listdir(os.path.join(root, "devices")) == [wins[0].device_id]


def _claim_outcome(conn, root, owner, text, monkeypatch):
    calls = []
    real = hmac.compare_digest

    def counting(a, b):
        calls.append(1)
        return real(a, b)

    monkeypatch.setattr(pairing_code.hmac, "compare_digest", counting)
    try:
        fleet_ops.claim_pairing_code(conn, root, text, owner, ACTOR, now=1000)
    except fleet_ops.ClaimRefused as exc:
        return type(exc), str(exc), len(calls)
    return None, "", len(calls)


def test_refusals_are_indistinguishable(conn, root, owner, monkeypatch):
    _pending(conn, mac=MAC, code=CODE)
    _pending(conn, mac=MAC2, code="WXYZ6789", expires=500)  # expired at now=1000
    outcomes = {
        "wrong": _claim_outcome(conn, root, owner, "ZZZZ2222", monkeypatch),
        "expired": _claim_outcome(conn, root, owner, "WXYZ6789", monkeypatch),
        "shape": _claim_outcome(conn, root, owner, "x", monkeypatch),
    }
    fleet_ops.claim_pairing_code(conn, root, CODE, owner, ACTOR, now=1000)
    outcomes["used"] = _claim_outcome(conn, root, owner, CODE, monkeypatch)
    types_msgs = {(t, m) for t, m, _ in outcomes.values()}
    assert types_msgs == {(fleet_ops.ClaimRefused, "pairing code not accepted")}
    # Two pending rows while scanning, one after the winner left: a refusal
    # scans every row exactly like a valid claim does.
    assert outcomes["wrong"][2] == outcomes["expired"][2] == outcomes["shape"][2] == 2
    assert outcomes["used"][2] == 1


def test_unavailable_owner_keeps_code_valid(conn, root, owner):
    pid = _pending(conn)
    gone = fleet_db.add_user(conn, "gone@example.test", "user")
    fleet_db.set_user_disabled(conn, "gone@example.test", True)
    for bad in (gone, 9999):
        with pytest.raises(fleet_ops.OwnerUnavailable):
            fleet_ops.claim_pairing_code(conn, root, CODE, bad, ACTOR, now=1000)
    assert fleet_db.get_pending(conn, pid) is not None
    assert not os.path.exists(os.path.join(root, "devices"))
    assert conn.execute("SELECT count(*) FROM devices").fetchone()[0] == 0
    fleet_ops.claim_pairing_code(conn, root, CODE, owner, ACTOR, now=1000)


def test_audit_failure_rolls_back_and_removes_directory(conn, root, owner, monkeypatch):
    pid = _pending(conn)

    def boom(*_a, **_k):
        raise RuntimeError("audit down")

    monkeypatch.setattr(fleet_db, "audit_append", boom)
    with pytest.raises(RuntimeError):
        fleet_ops.claim_pairing_code(conn, root, CODE, owner, ACTOR, now=1000)
    assert fleet_db.get_pending(conn, pid) is not None
    assert conn.execute("SELECT count(*) FROM devices").fetchone()[0] == 0
    devices = os.path.join(root, "devices")
    assert not os.path.isdir(devices) or os.listdir(devices) == []


def test_record_claim_failure_never_stores_the_guess(conn, root, owner):
    guess = "DISTINCT-GUESS-xyz"
    _pending(conn)
    with pytest.raises(fleet_ops.ClaimRefused):
        fleet_ops.claim_pairing_code(conn, root, guess, owner, ACTOR, now=1000)
    fleet_ops.record_claim_failure(conn, ACTOR, fleet_ops.FAIL_INVALID)
    fleet_ops.record_claim_failure(conn, ACTOR, fleet_ops.FAIL_THROTTLED)
    rows = _audit_rows(conn)
    assert [(r["action"], r["outcome"]) for r in rows] == [
        ("frame.register", "ok"), ("pairing.claim", "failed"), ("pairing.claim", "failed")]
    assert "invalid" in rows[1]["detail"] and "throttled" in rows[2]["detail"]
    dump = "\n".join(str(tuple(r.values())) for r in rows).lower()
    assert guess.lower() not in dump and "distinct" not in dump
    with pytest.raises(ValueError):
        fleet_ops.record_claim_failure(conn, ACTOR, guess)


def test_pairing_dir_validates_id(root):
    assert fleet_ops.pairing_dir(root, "p_0123abcd").endswith("pairing/p_0123abcd")
    with pytest.raises(ValueError):
        fleet_ops.pairing_dir(root, "../etc")


# ---- reassign, retire, re-activate -----------------------------

OTHER_FILES = (
    "calendar_url.secret", "history.db", "poll_state.json",
    "airline_name_overrides.json", "gallery/img1.png",
    "illustration_overrides/a.png",
)


def _seed_history(directory, rows=3):
    """A real history.db whose readings carry the previous owner's marker."""
    hconn = history_db.connect(directory)
    for i in range(rows):
        history_db.record_device_health(
            hconn, f"2026-11-0{i + 1}T10:00:00Z", battery_mv=3700 + i,
            fw_version="previous owner data")
    hconn.close()


def _claimed(conn, root, owner, mac=MAC, code=CODE, token="tok-fake"):
    _pending(conn, mac=mac, code=code, token=token)
    res = fleet_ops.claim_pairing_code(conn, root, code, owner, ACTOR, now=1000)
    directory = os.path.join(root, "devices", res.device_id)
    for rel in OTHER_FILES:
        full = os.path.join(directory, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        if rel == "history.db":
            _seed_history(directory)
            continue
        with open(full, "wb") as fh:
            fh.write(b"previous owner data")
    loc = fleet_db.add_location(conn, "Home", 48.7, 2.4, "Europe/Paris")
    conn.execute(
        "UPDATE devices SET location_id = ?, name = ? WHERE id = ?",
        (loc, "Kitchen", res.device_id),
    )
    return res.device_id, directory


def _second_user(conn):
    return fleet_db.add_user(conn, "second@example.test", "user")


def _live_device(conn, root, owner):
    ns = live.seed_live_like_state(root, migrated=False)
    did = fleet_db.add_device(conn, ns.mac, SECRET, HW, owner, token="live-tok")
    return did


def _tree(root):
    """The files under `root` other than fleet.db and the history archive."""
    snap = live.snapshot_dir(root)
    skipped = ("fleet.db", history_archive.ARCHIVE_DIRNAME + os.sep)
    return {k: v for k, v in snap.items() if not k.startswith(skipped)}


def test_reassign_wipes_and_keeps_identity(conn, root, owner):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)
    before = dict(conn.execute("SELECT * FROM devices WHERE id = ?", (did,)).fetchone())
    fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    after = dict(conn.execute("SELECT * FROM devices WHERE id = ?", (did,)).fetchone())
    assert after["owner_user_id"] == new_owner
    assert after["location_id"] is None and after["name"] is None
    for key in ("mac", "secret_sha256", "token", "state_path", "hardware_type"):
        assert after[key] == before[key]
    assert sorted(os.listdir(directory)) == ["device_config.json", "panel.bin"]
    with open(os.path.join(directory, "device_config.json")) as fh:
        assert json.load(fh) == {"wake_interval_s": 900}
    assert os.path.getsize(os.path.join(directory, "panel.bin")) == PANEL_BYTES
    row = [a for a in _audit_rows(conn) if a["action"] == "device.reassign"][0]
    assert row["outcome"] == "ok"
    assert f'"new_owner_user_id": {new_owner}' in row["detail"]
    assert f'"old_owner_user_id": {owner}' in row["detail"]


def test_reassign_live_frame_changes_only_owner(conn, root, owner, monkeypatch):
    new_owner = _second_user(conn)
    did = _live_device(conn, root, owner)
    loc = fleet_db.add_location(conn, "Orly", 48.7, 2.4, "Europe/Paris")
    conn.execute("UPDATE devices SET location_id = ?, name = ? WHERE id = ?", (loc, "Wall", did))
    snapshot = _tree(root)

    def fail(*_a, **_k):
        raise AssertionError("wipe must not run for the live frame")

    monkeypatch.setattr(device_dirs, "wipe_device_dir", fail)
    fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    assert _tree(root) == snapshot
    dev = conn.execute("SELECT * FROM devices WHERE id = ?", (did,)).fetchone()
    assert dev["owner_user_id"] == new_owner
    assert dev["location_id"] == loc and dev["name"] == "Wall"


def test_retire_live_frame_is_refused_and_audited(conn, root, owner):
    did = _live_device(conn, root, owner)
    snapshot = _tree(root)
    with pytest.raises(fleet_ops.LiveFrameProtected):
        fleet_ops.retire_frame(conn, root, did, ACTOR)
    assert conn.execute("SELECT count(*) FROM devices").fetchone()[0] == 1
    assert _tree(root) == snapshot
    row = [a for a in _audit_rows(conn) if a["action"] == "device.retire"]
    assert [r["outcome"] for r in row] == ["denied"]


def test_retire_parks_row_and_keeps_data(conn, root, owner):
    did, directory = _claimed(conn, root, owner)
    before = _tree(directory)
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR, now=2000)
    assert fleet_db.get_device(conn, did) is None
    row = conn.execute("SELECT * FROM pending_devices WHERE id = ?", (pid,)).fetchone()
    assert (row["status"], row["mac"], row["secret_sha256"], row["token"],
            row["hardware_type"]) == ("retired", MAC, SECRET, "tok-fake", HW)
    assert row["previous_owner_user_id"] == owner
    assert row["previous_device_id"] == did
    assert row["previous_state_path"] == "devices/" + did
    assert _tree(directory) == before
    assert any(a["action"] == "device.retire" and a["outcome"] == "ok" for a in _audit_rows(conn))


def test_reactivate_wipes_previous_directory(conn, root, owner):
    did, directory = _claimed(conn, root, owner)
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR)
    fleet_ops.reactivate_frame(conn, root, pid, ACTOR)
    assert not os.path.exists(directory)
    row = conn.execute("SELECT * FROM pending_devices WHERE id = ?", (pid,)).fetchone()
    assert row["status"] == "pending" and row["code_hash"] is None
    assert (row["mac"], row["secret_sha256"], row["token"]) == (MAC, SECRET, "tok-fake")
    assert any(a["action"] == "device.reactivate" for a in _audit_rows(conn))


def test_reactivate_requires_a_retired_row(conn, root, owner):
    pid = _pending(conn)
    with pytest.raises(fleet_ops.NotFound):
        fleet_ops.reactivate_frame(conn, root, pid, ACTOR)
    with pytest.raises(fleet_ops.NotFound):
        fleet_ops.reactivate_frame(conn, root, "p_00000000", ACTOR)


def test_busy_guard_blocks_every_wipe(conn, root, owner):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)

    @contextlib.contextmanager
    def busy(_directory):
        yield False

    snapshot = _tree(root)
    db_before = _logical(conn)
    with pytest.raises(fleet_ops.FrameBusy):
        fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR, busy_guard=busy)
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR)
    db_retired = _logical(conn)
    with pytest.raises(fleet_ops.FrameBusy):
        fleet_ops.reactivate_frame(conn, root, pid, ACTOR, busy_guard=busy)
    assert _logical(conn) == db_retired
    assert _tree(root) == snapshot
    assert db_before != db_retired


@pytest.mark.parametrize(
    "target,failing",
    [(device_dirs, "provision_device_dir"), (fleet_db, "audit_append")],
)
def test_failure_during_wipe_rolls_back_reassign(
    conn, root, owner, monkeypatch, target, failing
):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)
    snapshot = _tree(root)
    db_before = _logical(conn)

    def boom(*_a, **_k):
        raise OSError("disk")

    monkeypatch.setattr(target, failing, boom)
    with pytest.raises(OSError):
        fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    dev = conn.execute("SELECT * FROM devices WHERE id = ?", (did,)).fetchone()
    assert dev["owner_user_id"] == owner and dev["name"] == "Kitchen"
    assert not [a for a in _audit_rows(conn) if a["action"] == "device.reassign"]
    assert _logical(conn) == db_before
    assert _tree(root) == snapshot
    assert not _leftover_asides(root)


def _leftover_asides(root):
    return [n for n in os.listdir(os.path.join(root, "devices")) if n.startswith(".wipe-")]


def test_reassign_failure_after_the_rename_restores_the_directory(
    conn, root, owner, monkeypatch
):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)
    snapshot = _tree(root)
    seen = {}
    real = fleet_db.audit_append

    def late_failure(*args, **kwargs):
        if args[2] != fleet_ops.ACTION_REASSIGN:
            return real(*args, **kwargs)
        seen["moved"] = not os.path.exists(os.path.join(directory, "history.db"))
        real(*args, **kwargs)
        raise OSError("commit-time failure")

    monkeypatch.setattr(fleet_db, "audit_append", late_failure)
    with pytest.raises(OSError):
        fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    assert seen["moved"] is True
    assert _tree(root) == snapshot
    assert not conn.in_transaction
    assert conn.execute(
        "SELECT owner_user_id FROM devices WHERE id = ?", (did,)).fetchone()[0] == owner


def test_failed_commit_restores_the_directory_and_the_database(
    conn, root, owner, monkeypatch
):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)
    snapshot = _tree(root)
    db_before = _logical(conn)

    class FailingCommit:
        def __init__(self, inner):
            self._inner = inner

        def execute(self, sql, *args):
            if sql == "COMMIT":
                raise sqlite3.OperationalError("disk full")
            return self._inner.execute(sql, *args)

        def __getattr__(self, name):
            return getattr(self._inner, name)

    with pytest.raises(sqlite3.OperationalError):
        fleet_ops.reassign_frame(FailingCommit(conn), root, did, new_owner, ACTOR)
    assert _logical(conn) == db_before
    assert _tree(root) == snapshot
    assert not _leftover_asides(root)


def test_reassign_success_leaves_no_renamed_directory_and_no_old_data(
    conn, root, owner
):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)
    fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    assert not _leftover_asides(root)
    for dirpath, _dirs, names in os.walk(os.path.join(root, "devices")):
        for name in names:
            with open(os.path.join(dirpath, name), "rb") as fh:
                assert b"previous owner data" not in fh.read()


def test_a_failed_delete_after_commit_keeps_the_change_and_hides_old_data(
    conn, root, owner, monkeypatch
):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)

    def refuse(*_a, **_k):
        raise OSError("busy")

    monkeypatch.setattr(fleet_ops.shutil, "rmtree", refuse)
    fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    assert conn.execute(
        "SELECT owner_user_id FROM devices WHERE id = ?", (did,)).fetchone()[0] == new_owner
    assert sorted(os.listdir(directory)) == ["device_config.json", "panel.bin"]
    assert len(_leftover_asides(root)) == 1


def test_reactivate_failure_before_commit_restores_the_directory(
    conn, root, owner, monkeypatch
):
    did, directory = _claimed(conn, root, owner)
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR)
    snapshot = _tree(root)
    db_before = _logical(conn)

    def boom(*_a, **_k):
        raise OSError("disk")

    monkeypatch.setattr(fleet_db, "audit_append", boom)
    with pytest.raises(OSError):
        fleet_ops.reactivate_frame(conn, root, pid, ACTOR)
    assert _logical(conn) == db_before
    assert _tree(root) == snapshot
    assert not _leftover_asides(root)


def test_reactivate_success_leaves_no_renamed_directory(conn, root, owner):
    did, directory = _claimed(conn, root, owner)
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR)
    fleet_ops.reactivate_frame(conn, root, pid, ACTOR)
    assert not os.path.exists(directory) and not _leftover_asides(root)


def test_reassign_refuses_a_state_path_that_is_not_the_frames_own(conn, root, owner):
    new_owner = _second_user(conn)
    did, _ = _claimed(conn, root, owner)
    other, other_dir = _claimed(
        conn, root, owner, mac=MAC2, code="WXYZ2345", token="tok-2")
    conn.execute("UPDATE devices SET state_path = ? WHERE id = ?", ("devices/" + other, did))
    snapshot = _tree(root)
    with pytest.raises(fleet_ops.OpsError):
        fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    assert _tree(root) == snapshot


def test_reactivate_refuses_a_state_path_that_is_not_the_frames_own(conn, root, owner):
    did, _ = _claimed(conn, root, owner)
    other, other_dir = _claimed(
        conn, root, owner, mac=MAC2, code="WXYZ2345", token="tok-2")
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR)
    conn.execute(
        "UPDATE pending_devices SET previous_state_path = ? WHERE id = ?",
        ("devices/" + other, pid))
    snapshot = _tree(root)
    with pytest.raises(fleet_ops.OpsError):
        fleet_ops.reactivate_frame(conn, root, pid, ACTOR)
    assert _tree(root) == snapshot


def test_claim_never_reuses_a_device_id_whose_directory_exists(
    conn, root, owner, monkeypatch
):
    taken = os.path.join(root, "devices", "d_00000001")
    os.makedirs(taken)
    with open(os.path.join(taken, "keep.txt"), "w") as fh:
        fh.write("old frame data")
    _pending(conn)
    ids = iter(["00000001", "00000002"])
    monkeypatch.setattr(
        fleet_db, "secrets", types.SimpleNamespace(token_hex=lambda _n: next(ids)))
    res = fleet_ops.claim_pairing_code(conn, root, CODE, owner, ACTOR, now=1000)
    assert res.device_id == "d_00000002"
    assert os.path.isfile(os.path.join(taken, "keep.txt"))
    assert conn.execute("SELECT count(*) FROM devices").fetchone()[0] == 1


def test_unavailable_new_owner_before_any_wipe(conn, root, owner, monkeypatch):
    did, directory = _claimed(conn, root, owner)
    disabled = fleet_db.add_user(conn, "off@example.test", "user", disabled=True)
    snapshot = _tree(root)

    def fail(*_a, **_k):
        raise AssertionError("wipe must not run")

    monkeypatch.setattr(device_dirs, "wipe_device_dir", fail)
    for bad in (disabled, 9999):
        with pytest.raises(fleet_ops.OwnerUnavailable):
            fleet_ops.reassign_frame(conn, root, did, bad, ACTOR)
    assert _tree(root) == snapshot


# ---- history archive before a wipe ------------------------------


def _archive_rows(conn, outcome=None):
    return [
        a for a in _audit_rows(conn)
        if a["action"] == fleet_ops.ACTION_HISTORY_ARCHIVE
        and (outcome is None or a["outcome"] == outcome)
    ]


def _archive_files(root):
    directory = os.path.join(root, history_archive.ARCHIVE_DIRNAME)
    return sorted(os.listdir(directory)) if os.path.isdir(directory) else []


def _spy_on_move_aside(monkeypatch, conn, root):
    """Record what exists when the old directory is first moved aside."""
    seen = {}
    real = fleet_ops._move_aside

    def spy(*args, **kwargs):
        seen["files"] = _archive_files(root)
        seen["ok_rows"] = _archive_rows(conn, "ok")
        return real(*args, **kwargs)

    monkeypatch.setattr(fleet_ops, "_move_aside", spy)
    return seen


def _block_archive_directory(root):
    with open(os.path.join(root, history_archive.ARCHIVE_DIRNAME), "w") as fh:
        fh.write("a file where the archive directory belongs")


def test_reactivate_archive_before_wipe(conn, root, owner, monkeypatch):
    did, directory = _claimed(conn, root, owner)
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR)
    seen = _spy_on_move_aside(monkeypatch, conn, root)
    fleet_ops.reactivate_frame(conn, root, pid, ACTOR)
    assert len(seen["files"]) == 1 and seen["files"][0].startswith(did + "-")
    assert "-reactivate-" in seen["files"][0]
    [row] = seen["ok_rows"]
    assert row["target_id"] == did
    assert f'"file": "{seen["files"][0]}"' in row["detail"]
    assert '"reason": "reactivate"' in row["detail"]
    assert not os.path.exists(directory)
    assert _archive_files(root) == seen["files"]


def test_reassign_archive_before_wipe(conn, root, owner, monkeypatch):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)
    seen = _spy_on_move_aside(monkeypatch, conn, root)
    fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    assert len(seen["files"]) == 1 and "-reassign-" in seen["files"][0]
    assert len(seen["ok_rows"]) == 1
    assert not os.path.exists(os.path.join(directory, "history.db"))


def test_archived_history_holds_the_wiped_readings(conn, root, owner):
    did, directory = _claimed(conn, root, owner)
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR)
    fleet_ops.reactivate_frame(conn, root, pid, ACTOR)
    [name] = _archive_files(root)
    plain = os.path.join(root, "restored.sqlite")
    with gzip.open(os.path.join(root, history_archive.ARCHIVE_DIRNAME, name), "rb") as src:
        with open(plain, "wb") as out:
            out.write(src.read())
    check = sqlite3.connect(plain)
    try:
        rows = check.execute(
            "SELECT battery_mv, fw_version FROM device_health ORDER BY ts").fetchall()
    finally:
        check.close()
    assert rows == [(3700, "previous owner data"), (3701, "previous owner data"),
                    (3702, "previous owner data")]


def test_reactivate_archive_failure_changes_nothing(conn, root, owner, monkeypatch):
    did, directory = _claimed(conn, root, owner)
    pid = fleet_ops.retire_frame(conn, root, did, ACTOR)
    _block_archive_directory(root)
    snapshot = _tree(root)
    db_before = _logical(conn)
    seen = _spy_on_move_aside(monkeypatch, conn, root)
    with pytest.raises(fleet_ops.ArchiveFailed):
        fleet_ops.reactivate_frame(conn, root, pid, ACTOR)
    assert "files" not in seen
    assert _tree(root) == snapshot
    assert _logical(conn) == db_before
    assert fleet_db.get_pending(conn, pid)["status"] == "retired"
    assert not _leftover_asides(root) and not conn.in_transaction
    [failed] = _archive_rows(conn)
    assert failed["outcome"] == "failed"
    assert '"reason": "archive_failed"' in failed["detail"]
    assert not [a for a in _audit_rows(conn)
                if a["action"] == "device.reactivate"]


def test_reassign_archive_failure_changes_nothing(conn, root, owner, monkeypatch):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)
    _block_archive_directory(root)
    snapshot = _tree(root)
    db_before = _logical(conn)
    seen = _spy_on_move_aside(monkeypatch, conn, root)
    with pytest.raises(fleet_ops.ArchiveFailed):
        fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    assert "files" not in seen
    assert _tree(root) == snapshot
    assert _logical(conn) == db_before
    assert conn.execute(
        "SELECT owner_user_id FROM devices WHERE id = ?", (did,)).fetchone()[0] == owner
    [failed] = _archive_rows(conn)
    assert failed["outcome"] == "failed"
    assert '"reason": "archive_failed"' in failed["detail"]
    assert not [a for a in _audit_rows(conn) if a["action"] == "device.reassign"]


def test_archive_failure_reason_is_a_known_failure_reason(conn):
    assert fleet_ops.FAIL_ARCHIVE in fleet_ops.FAILURE_REASONS
    fleet_ops.record_failure(
        conn, ACTOR, "device.reactivate", "pending", "p_00000000", fleet_ops.FAIL_ARCHIVE)
    assert '"reason": "archive_failed"' in _audit_rows(conn)[-1]["detail"]


def test_a_frame_without_history_is_audited_as_not_archived(conn, root, owner):
    new_owner = _second_user(conn)
    did, directory = _claimed(conn, root, owner)
    os.remove(os.path.join(directory, "history.db"))
    fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    [row] = _archive_rows(conn, "ok")
    assert '"archived": false' in row["detail"]
    assert _archive_files(root) == []


def test_reassign_of_the_live_frame_writes_no_archive(conn, root, owner):
    new_owner = _second_user(conn)
    did = _live_device(conn, root, owner)
    _seed_history(root)
    snapshot = _tree(root)
    fleet_ops.reassign_frame(conn, root, did, new_owner, ACTOR)
    assert _archive_files(root) == [] and _archive_rows(conn) == []
    assert _tree(root) == snapshot


# ---- claim by pending id (no pairing code) -----------------------------


def test_claim_pending_makes_a_device_of_the_owner_with_no_code(conn, root, owner):
    pid = _pending(conn, code=None, token="tok-fake")
    res = fleet_ops.claim_pending(conn, root, pid, owner, ACTOR)

    assert res.pending_id == pid and res.owner_user_id == owner
    assert fleet_db.get_pending(conn, pid) is None
    dev = conn.execute("SELECT * FROM devices WHERE id = ?", (res.device_id,)).fetchone()
    assert (dev["mac"], dev["secret_sha256"], dev["hardware_type"], dev["token"]) == (
        MAC, SECRET, HW, "tok-fake")
    assert dev["owner_user_id"] == owner
    assert os.path.isdir(os.path.join(root, "devices", res.device_id))
    claim = [a for a in _audit_rows(conn) if a["action"] == "pairing.claim"]
    assert len(claim) == 1 and claim[0]["target_id"] == res.device_id
    assert json.loads(claim[0]["detail"]) == {
        "pending_id": pid, "owner_user_id": owner, "via": "console"}


def test_claim_pending_also_claims_a_frame_that_shows_a_code(conn, root, owner):
    pid = _pending(conn)

    assert fleet_ops.claim_pending(conn, root, pid, owner, ACTOR).pending_id == pid


@pytest.mark.parametrize("pending_id", ["", "p_00000000", "../x", "d_aaaaaaaa"])
def test_claim_pending_refuses_an_unknown_or_malformed_id_the_same_way(
        conn, root, owner, pending_id):
    with pytest.raises(fleet_ops.ClaimRefused):
        fleet_ops.claim_pending(conn, root, pending_id, owner, ACTOR)


def test_claim_pending_refuses_a_retired_frame_and_changes_nothing(conn, root, owner):
    pid = _pending(conn, code=None)
    conn.execute("UPDATE pending_devices SET status = ? WHERE id = ?",
                 (fleet_db.PENDING_STATUS_RETIRED, pid))
    conn.commit()
    with pytest.raises(fleet_ops.ClaimRefused):
        fleet_ops.claim_pending(conn, root, pid, owner, ACTOR)

    assert fleet_db.get_pending(conn, pid) is not None
    assert not os.path.exists(os.path.join(root, "devices"))


def test_claim_pending_refuses_an_inactive_owner_and_keeps_the_frame(conn, root):
    pid = _pending(conn, code=None)
    gone = fleet_db.add_user(conn, "gone@example.test", "user")
    fleet_db.set_user_disabled(conn, "gone@example.test", True)
    with pytest.raises(fleet_ops.OwnerUnavailable):
        fleet_ops.claim_pending(conn, root, pid, gone, ACTOR)
    with pytest.raises(fleet_ops.OwnerUnavailable):
        fleet_ops.claim_pending(conn, root, pid, 99999, ACTOR)

    assert fleet_db.get_pending(conn, pid) is not None


def test_claim_pending_a_second_claim_of_the_same_frame_is_refused(conn, root, owner):
    pid = _pending(conn, code=None)
    fleet_ops.claim_pending(conn, root, pid, owner, ACTOR)
    with pytest.raises(fleet_ops.ClaimRefused):
        fleet_ops.claim_pending(conn, root, pid, owner, ACTOR)


def test_claim_pending_rolls_back_and_removes_the_directory_when_the_audit_fails(
        conn, root, owner, monkeypatch):
    pid = _pending(conn, code=None)

    def boom(*_a, **_k):
        raise RuntimeError("audit down")

    monkeypatch.setattr(fleet_db, "audit_append", boom)
    with pytest.raises(RuntimeError):
        fleet_ops.claim_pending(conn, root, pid, owner, ACTOR)

    assert fleet_db.get_pending(conn, pid) is not None
    assert conn.execute("SELECT count(*) FROM devices").fetchone()[0] == 0
    devices = os.path.join(root, "devices")
    assert not os.path.isdir(devices) or os.listdir(devices) == []
