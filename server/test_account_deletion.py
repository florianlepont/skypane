#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Deleting one account: owned frames retired and emptied, co-managed frames
left alone, places gone, the user row gone, the audit trail redacted, and
all of it or nothing."""
import contextlib
import json
import os

import pytest

import server.fleet_db as fleet_db
from server import account_deletion as deletion
from server import device_dirs, feedback, fleet_ops, hardware, history_archive

SECRET = "ab" * 32
HW = hardware.LEGACY_KEY
ADMIN_ACTOR = fleet_db.AuditActor(None, "admin@example.test", "127.0.0.1")
EMAIL = "Camille@Example.test"


class Fleet:
    """An administrator, Camille who owns two frames (one with a private
    place) and co-manages Bob's frame, and Bob."""

    def __init__(self, root, conn):
        self.root = root
        self.admin = fleet_db.add_user(conn, "admin@example.test", "admin")
        self.camille = fleet_db.add_user(conn, EMAIL.lower(), "user")
        self.bob = fleet_db.add_user(conn, "bob@example.test", "user")
        self.place = fleet_db.add_location(
            conn, "Chez Camille", 48.7, 2.4, "Europe/Paris", owner_user_id=self.camille)
        self.kitchen = fleet_db.add_device(
            conn, "aa:bb:cc:00:00:01", SECRET, HW, self.camille, name="Kitchen",
            location_id=self.place)
        self.hall = fleet_db.add_device(
            conn, "aa:bb:cc:00:00:02", SECRET, HW, self.camille, name="Hall")
        self.bobs = fleet_db.add_device(
            conn, "aa:bb:cc:00:00:03", SECRET, HW, self.bob, name="Bob's")
        fleet_db.add_co_manager(conn, self.bobs, self.camille, None)
        conn.execute("INSERT INTO sessions VALUES ('h1', ?, 'user', 1, 1, 9999999999)",
                     (self.camille,))
        fleet_db.audit_append(
            conn, fleet_db.AuditActor(self.admin, "admin@example.test", "127.0.0.1"),
            "user.invite", "user", EMAIL, "ok", {"email": EMAIL})
        conn.commit()
        for device_id in (self.kitchen, self.hall, self.bobs):
            directory = self.directory(device_id)
            os.makedirs(directory)
            with open(os.path.join(directory, "history.db"), "wb") as fh:
                fh.write(b"flights")
        archive_dir = os.path.join(root, history_archive.ARCHIVE_DIRNAME)
        os.makedirs(archive_dir)
        for device_id in (self.kitchen, self.bobs):
            with open(os.path.join(archive_dir, "%s-20261201T000000Z-reactivate-0a0a0a0a"
                                   ".sqlite.gz" % device_id), "wb") as fh:
                fh.write(b"old")

    def directory(self, device_id):
        return device_dirs.resolve_state_dir(self.root, device_dirs.state_path_for(device_id))

    def archives(self, device_id):
        return history_archive.archives_of(self.root, device_id)


@pytest.fixture
def root(tmp_path):
    return str(tmp_path)


@pytest.fixture
def conn(root):
    c = fleet_db.connect(root)
    yield c
    c.close()


@pytest.fixture
def fleet(root, conn):
    return Fleet(root, conn)


def _snapshot(conn, root):
    tables = {}
    for table in ("users", "devices", "pending_devices", "locations", "sessions",
                  "device_co_managers", "audit_log"):
        tables[table] = [tuple(r) for r in conn.execute("SELECT * FROM %s" % table)]
    files = sorted(
        os.path.relpath(os.path.join(d, f), root)
        for d, _dirs, names in os.walk(root) for f in names
        if not f.startswith("fleet.db"))
    return tables, files


def test_preview_lists_owned_and_co_managed_frames_and_places(conn, fleet):
    seen = deletion.preview(conn, fleet.camille)
    assert [f.name for f in seen.owned] == ["Hall", "Kitchen"]
    assert [f.name for f in seen.co_managed] == ["Bob's"]
    assert seen.places == 1


def test_a_self_deletion_retires_and_empties_owned_frames_and_erases_the_person(conn, fleet):
    actor = fleet_db.AuditActor(fleet.camille, EMAIL.lower(), "198.51.100.9")
    result = deletion.delete_account(conn, fleet.root, fleet.camille, actor, deletion.VIA_SELF)

    assert {f.name for f in result.retired} == {"Kitchen", "Hall"}
    assert result.email == EMAIL.lower() and result.places == 1
    assert fleet_db.get_user_account(conn, fleet.camille) is None
    retired = conn.execute(
        "SELECT previous_device_id, previous_name, status FROM pending_devices").fetchall()
    assert {(r["previous_device_id"], r["status"]) for r in retired} == {
        (fleet.kitchen, "retired"), (fleet.hall, "retired")}
    for device_id in (fleet.kitchen, fleet.hall):
        assert not os.path.exists(fleet.directory(device_id))
        assert fleet.archives(device_id) == []
    assert os.path.exists(os.path.join(fleet.directory(fleet.bobs), "history.db"))
    assert len(fleet.archives(fleet.bobs)) == 1
    assert fleet_db.get_device(conn, fleet.bobs)["owner_user_id"] == fleet.bob
    for table in ("sessions", "device_co_managers", "locations"):
        assert conn.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0] == 0
    leftovers = [os.path.basename(p) for p in os.listdir(os.path.join(fleet.root, "devices"))]
    assert not any(name.startswith(".wipe-") for name in leftovers)


def test_the_audit_log_keeps_the_trace_without_the_address(conn, fleet):
    actor = fleet_db.AuditActor(fleet.camille, EMAIL.lower(), "198.51.100.9")
    deletion.delete_account(conn, fleet.root, fleet.camille, actor, deletion.VIA_SELF)
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    dump = json.dumps([dict(r) for r in rows]).lower()
    assert EMAIL.lower() not in dump and "198.51.100.9" not in dump
    last = rows[-1]
    label = fleet_db.DELETED_USER_LABEL % fleet.camille
    assert (last["action"], last["actor_label"], last["target_id"]) == (
        deletion.ACTION_DELETE, label, label)
    detail = json.loads(last["detail"])
    assert sorted(detail["frames"]) == sorted([fleet.kitchen, fleet.hall])
    assert detail["via"] == "self" and detail["places"] == 1


def test_the_console_deletes_an_owner_and_keeps_its_own_actor(conn, fleet):
    actor = fleet_db.AuditActor(fleet.admin, "admin@example.test", "127.0.0.1")
    deletion.delete_account(conn, fleet.root, fleet.camille, actor, deletion.VIA_CONSOLE)
    last = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    assert (last["actor_label"], last["source_ip"]) == ("admin@example.test", "127.0.0.1")
    assert fleet_db.get_user_account(conn, fleet.camille) is None


def test_the_console_cannot_delete_its_own_account(conn, fleet):
    actor = fleet_db.AuditActor(fleet.admin, "admin@example.test", "127.0.0.1")
    before = _snapshot(conn, fleet.root)
    with pytest.raises(fleet_db.SelfActionError):
        deletion.delete_account(conn, fleet.root, fleet.admin, actor, deletion.VIA_CONSOLE)
    assert _snapshot(conn, fleet.root) == before


def test_the_last_active_administrator_cannot_delete_themselves(conn, fleet):
    actor = fleet_db.AuditActor(fleet.admin, "admin@example.test", "127.0.0.1")
    with pytest.raises(fleet_db.LastAdminError):
        deletion.delete_account(conn, fleet.root, fleet.admin, actor, deletion.VIA_SELF)


def test_a_self_deletion_must_come_from_the_person(conn, fleet):
    with pytest.raises(fleet_db.SelfActionError):
        deletion.delete_account(conn, fleet.root, fleet.camille, ADMIN_ACTOR, deletion.VIA_SELF)


def test_an_unknown_account_is_refused(conn, fleet):
    with pytest.raises(deletion.NotFound):
        deletion.delete_account(conn, fleet.root, 999, ADMIN_ACTOR, deletion.VIA_CONSOLE)


def test_a_failure_before_commit_leaves_the_database_and_the_files(conn, fleet, monkeypatch):
    before = _snapshot(conn, fleet.root)

    def broken(*_args, **_kwargs):
        raise RuntimeError("injected")

    monkeypatch.setattr(fleet_db, "redact_user_in_audit", broken)
    with pytest.raises(RuntimeError):
        deletion.delete_account(conn, fleet.root, fleet.camille, ADMIN_ACTOR,
                                deletion.VIA_CONSOLE)
    assert _snapshot(conn, fleet.root) == before


def test_a_busy_frame_refuses_the_deletion_with_nothing_changed(conn, fleet):
    before = _snapshot(conn, fleet.root)
    held = []

    @contextlib.contextmanager
    def busy(directory):
        held.append(directory)
        yield directory != fleet.directory(fleet.hall)

    with pytest.raises(fleet_ops.FrameBusy):
        deletion.delete_account(conn, fleet.root, fleet.camille, ADMIN_ACTOR,
                                deletion.VIA_CONSOLE, busy_guard=busy)
    assert _snapshot(conn, fleet.root) == before
    assert fleet.directory(fleet.hall) in held


def test_a_retired_emptied_frame_can_be_reactivated(conn, fleet):
    deletion.delete_account(conn, fleet.root, fleet.camille, ADMIN_ACTOR, deletion.VIA_CONSOLE)
    pending = conn.execute(
        "SELECT id FROM pending_devices WHERE previous_device_id = ?", (fleet.kitchen,)
    ).fetchone()["id"]
    fleet_ops.reactivate_frame(conn, fleet.root, pending, ADMIN_ACTOR)
    assert fleet_db.get_pending(conn, pending)["status"] == fleet_db.PENDING_STATUS_PENDING


# ---- feedback goes with its author ------------------------------------------------


def _send_feedback(conn, user_id, device_id, at):
    return feedback.add(conn, user_id, device_id, "Bob's", "hello", "{}", at)


def _feedback_authors(conn):
    return sorted(r[0] for r in conn.execute("SELECT user_id FROM feedback"))


def _prompt_people(conn):
    return sorted(r[0] for r in conn.execute("SELECT user_id FROM feedback_prompts"))


@pytest.mark.parametrize("via", [deletion.VIA_SELF, deletion.VIA_CONSOLE])
def test_deleting_an_account_erases_its_feedback_and_keeps_others(conn, fleet, via):
    _send_feedback(conn, fleet.camille, fleet.bobs, 1_800_000_000)
    _send_feedback(conn, fleet.camille, fleet.kitchen, 1_800_000_010)
    _send_feedback(conn, fleet.bob, fleet.bobs, 1_800_000_020)
    feedback.dismiss_prompt(conn, fleet.camille, fleet.hall, 1_800_000_030)
    actor = (fleet_db.AuditActor(fleet.camille, EMAIL.lower(), "198.51.100.9")
             if via == deletion.VIA_SELF else ADMIN_ACTOR)

    deletion.delete_account(conn, fleet.root, fleet.camille, actor, via)

    assert _feedback_authors(conn) == [fleet.bob]
    assert _prompt_people(conn) == [fleet.bob]


def test_the_console_user_delete_erases_feedback_of_a_person_without_frames(conn, fleet):
    carol = fleet_db.add_user(conn, "carol@example.test", "user")
    _send_feedback(conn, carol, fleet.bobs, 1_800_000_000)
    _send_feedback(conn, fleet.bob, fleet.bobs, 1_800_000_010)
    feedback.dismiss_prompt(conn, carol, fleet.hall, 1_800_000_020)

    assert fleet_db.delete_user_guarded(conn, fleet.admin, carol, ADMIN_ACTOR)

    assert _feedback_authors(conn) == [fleet.bob]
    assert _prompt_people(conn) == [fleet.bob]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
