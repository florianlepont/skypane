# SPDX-License-Identifier: AGPL-3.0-only
"""The early-failure breaker counts distinct owners, not distinct frames.

The pure reconcile function takes an owner map (frame key to the user id
fleet.db holds); the locked wrapper resolves that map from fleet.db itself.
A frame with no known owner counts as an owner of its own, so a document or
a deployment without owner data keeps the per-frame rule.
"""
import json
import os

import pytest

from server import fleet_db, hardware
from server.firmware import offer
from server.firmware import registry as registry_mod
from server.firmware.offer import BREAKER_DISTINCT_OWNERS, breaker_owner_count, reconcile

RUNNING = "fw-v1.0.0"
TARGET = "fw-v1.1.0"
PROMOTED = "2026-12-01T12:00:00+00:00"
EARLY = "2026-12-02T12:00:00+00:00"
INSIDE_EDGE = "2026-12-04T11:59:59+00:00"
WINDOW_END = "2026-12-04T12:00:00+00:00"
AFTER_ALL = "2026-12-05T00:00:00+00:00"
MACS = ["aa:bb:cc:dd:ee:0%d" % i for i in range(1, 6)]
A1, A2, B1, C1, D1 = MACS


def _doc(rows=None):
    sha = (TARGET[-1] * 64)[:64]
    return {
        "schema": 1, "floor_version": registry_mod.FLOOR_VERSION,
        "releases": [{
            "version": TARGET, "sha256": sha, "size": 10, "released_at": "2026-12-01",
            "published_at": PROMOTED, "commit": "d" * 40, "notes": [], "bench": False,
            "installed_at": [], "hardware_type": hardware.LEGACY_KEY,
        }],
        "schedule": None, "last_outcome": None, "reconciled_seq": 0,
        "policy": {
            "recommended": {
                "version": TARGET, "sha256": sha, "set_at": PROMOTED,
                "critical": False, "summary": None},
            "paused": {}, "devices": {}, "last_result": {},
            "breaker": {TARGET: rows} if rows else {},
        },
    }


def _fail(seq, token="fail-hash", at=EARLY):
    return {
        "seq": seq, "at": at, "kind": "result", "schedule_id": None,
        "token": token, "version": TARGET,
    }


def _report(failures):
    """failures: {mac: [events]}"""
    events = [e for evs in failures.values() for e in evs]
    return {
        "schema": 1, "next_seq": max((e["seq"] for e in events), default=0) + 1,
        "devices": {
            mac: {"fw_version": RUNNING, "reported_at": EARLY, "events": list(evs)}
            for mac, evs in failures.items()
        },
    }


def _run(failures, owners, doc=None):
    return reconcile(doc or _doc(), _report(failures), AFTER_ALL, owners)


def _paused(new):
    return new["policy"]["paused"]


# --- The rule --------------------------------------------------------------

def test_the_threshold_is_two_distinct_owners():
    assert BREAKER_DISTINCT_OWNERS == 2


def test_two_frames_of_one_owner_do_not_trip_the_breaker():
    new, outcomes = _run({A1: [_fail(1)], A2: [_fail(2)]}, {A1: 7, A2: 7})
    assert _paused(new) == {} and outcomes == []
    assert sorted(new["policy"]["breaker"][TARGET]) == [A1, A2]


def test_one_owner_with_many_frames_and_many_failures_never_trips():
    failures = {mac: [_fail(i + 1), _fail(i + 10, "rollback")] for i, mac in enumerate(MACS)}
    new, outcomes = _run(failures, {mac: 7 for mac in MACS})
    assert _paused(new) == {} and outcomes == []


def test_two_owners_trip_the_breaker():
    new, outcomes = _run({A1: [_fail(1)], B1: [_fail(2, "rollback")]}, {A1: 7, B1: 8})
    assert _paused(new) == {TARGET: {
        "by": "breaker", "at": AFTER_ALL, "reason": "early_failures", "frames": 2,
        "tokens": ["fail-hash", "rollback"],
    }}
    assert outcomes == [("paused", TARGET, "early_failures")]


def test_the_pause_counts_owners_not_frames():
    failures = {A1: [_fail(1)], A2: [_fail(2)], B1: [_fail(3)]}
    new, _ = _run(failures, {A1: 7, A2: 7, B1: 8})
    assert _paused(new)[TARGET]["frames"] == 2


def test_a_second_owner_after_the_first_ones_many_frames_trips_it():
    first, _ = _run({A1: [_fail(1)], A2: [_fail(2)]}, {A1: 7, A2: 7})
    second, outcomes = reconcile(
        first, _report({A1: [_fail(1)], A2: [_fail(2)], C1: [_fail(3)]}),
        AFTER_ALL, {A1: 7, A2: 7, C1: 9})
    assert TARGET in _paused(second)
    assert outcomes == [("paused", TARGET, "early_failures")]


def test_a_co_manager_is_not_an_owner():
    # The owner map holds only the frame's owner; a co-manager of A1 who
    # owns B1 is the owner of B1 alone, and owner 7 still counts once.
    new, _ = _run({A1: [_fail(1)], A2: [_fail(2)]}, {A1: 7, A2: 7})
    assert _paused(new) == {}


def test_frames_without_a_known_owner_count_one_each():
    new, outcomes = _run({A1: [_fail(1)], A2: [_fail(2)]}, {})
    assert TARGET in _paused(new) and outcomes


def test_no_owner_map_keeps_the_per_frame_rule():
    new, _ = reconcile(_doc(), _report({A1: [_fail(1)], A2: [_fail(2)]}), AFTER_ALL)
    assert TARGET in _paused(new)


def test_an_unowned_frame_and_an_owned_frame_are_two_owners():
    new, _ = _run({A1: [_fail(1)], B1: [_fail(2)]}, {A1: 7})
    assert TARGET in _paused(new)


def test_an_unowned_frame_never_merges_with_an_owner_of_the_same_number():
    # The unowned frame's key is its own frame key, never a user id.
    new, _ = _run({A1: [_fail(1)], A2: [_fail(2)]}, {A1: 2})
    assert TARGET in _paused(new)


@pytest.mark.parametrize("bad", [True, False, "7", 7.5, None, -1, 2 ** 70])
def test_an_owner_value_that_is_not_a_user_id_is_unowned(bad):
    new, _ = _run({A1: [_fail(1)], A2: [_fail(2)]}, {A1: bad, A2: bad})
    assert TARGET in _paused(new)
    assert all("owner" not in row for row in new["policy"]["breaker"][TARGET].values())


def test_the_owner_is_stored_with_the_evidence_when_known():
    new, _ = _run({A1: [_fail(1, "fail-download")]}, {A1: 7})
    assert new["policy"]["breaker"][TARGET] == {
        A1: {"token": "fail-download", "at": EARLY, "owner": 7}}


def test_the_evidence_row_of_an_unowned_frame_has_no_owner_field():
    new, _ = _run({A1: [_fail(1)]}, {})
    assert new["policy"]["breaker"][TARGET] == {A1: {"token": "fail-hash", "at": EARLY}}


def test_an_owner_change_after_the_failure_keeps_the_owner_at_failure_time():
    first, _ = _run({A1: [_fail(1)]}, {A1: 7})
    later, _ = reconcile(first, _report({A1: [_fail(1)], A2: [_fail(2)]}), AFTER_ALL,
                         {A1: 8, A2: 7})
    # A1 failed under owner 7, A2 under owner 7: one owner.
    assert _paused(later) == {}


# --- Legacy evidence --------------------------------------------------------

def test_evidence_recorded_without_an_owner_is_filled_in_from_the_owner_map():
    old = _doc({A1: {"token": "fail-hash", "at": EARLY}})
    new, _ = reconcile(old, _report({A2: [_fail(2)]}), AFTER_ALL, {A1: 7, A2: 7})
    assert _paused(new) == {}
    assert new["policy"]["breaker"][TARGET][A1]["owner"] == 7


def test_evidence_without_an_owner_and_without_one_known_counts_per_frame():
    old = _doc({A1: {"token": "fail-hash", "at": EARLY}})
    new, _ = reconcile(old, _report({A2: [_fail(2)]}), AFTER_ALL, {A2: 7})
    assert TARGET in _paused(new)


def test_the_input_document_is_never_mutated():
    old = _doc({A1: {"token": "fail-hash", "at": EARLY}})
    snapshot = json.dumps(old, sort_keys=True)
    reconcile(old, _report({A2: [_fail(2)]}), AFTER_ALL, {A1: 7, A2: 7})
    assert json.dumps(old, sort_keys=True) == snapshot


def test_breaker_owner_count_counts_stored_owners_once_and_other_rows_each():
    rows = {
        A1: {"token": "fail-hash", "at": EARLY, "owner": 7},
        A2: {"token": "fail-hash", "at": EARLY, "owner": 7},
        B1: {"token": "fail-hash", "at": EARLY},
        C1: {"token": "fail-hash", "at": EARLY},
    }
    assert breaker_owner_count(rows) == 3
    assert breaker_owner_count({}) == 0
    assert breaker_owner_count(None) == 0


# --- The 72 h window --------------------------------------------------------

@pytest.mark.parametrize("at,counts", [
    (PROMOTED, True), (INSIDE_EDGE, True), (WINDOW_END, False),
    ("2026-12-01T11:59:59+00:00", False),
])
def test_only_failures_inside_the_window_count_toward_the_owners(at, counts):
    new, _ = _run({A1: [_fail(1)], B1: [_fail(2, at=at)]}, {A1: 7, B1: 8})
    assert (TARGET in _paused(new)) is counts


def test_an_owner_whose_failure_is_outside_the_window_does_not_count():
    new, _ = _run({A1: [_fail(1)], A2: [_fail(2, at=WINDOW_END)]}, {A1: 7, A2: 8})
    assert _paused(new) == {}


# --- Persistence and bounds -------------------------------------------------

def _roundtrip(doc):
    return registry_mod._normalise_registry(json.loads(json.dumps(doc)), hardware.LEGACY_KEY)


def test_the_owner_field_survives_the_next_load():
    new, _ = _run({A1: [_fail(1)]}, {A1: 7})
    assert _roundtrip(new)["policy"]["breaker"] == new["policy"]["breaker"]


def test_a_stored_row_without_an_owner_still_loads_unchanged():
    old = _doc({A1: {"token": "fail-hash", "at": EARLY}})
    assert _roundtrip(old)["policy"]["breaker"] == old["policy"]["breaker"]


@pytest.mark.parametrize("bad", [True, "7", 7.5, None, -1, 2 ** 70, [7], {"a": 1}])
def test_a_malformed_owner_is_dropped_and_the_evidence_kept(bad):
    old = _doc({A1: {"token": "fail-hash", "at": EARLY, "owner": bad}})
    assert _roundtrip(old)["policy"]["breaker"] == {
        TARGET: {A1: {"token": "fail-hash", "at": EARLY}}}


def test_a_hostile_document_stays_bounded():
    rows = {
        "aa:bb:cc:%04d" % i: {"token": "fail-hash", "at": EARLY, "owner": i % 3}
        for i in range(2000)
    }
    kept = _roundtrip(_doc(rows))["policy"]["breaker"][TARGET]
    assert len(kept) <= 512
    assert breaker_owner_count(kept) <= 3


def test_the_pause_record_still_loads_with_its_frames_count():
    new, _ = _run({A1: [_fail(1)], B1: [_fail(2)]}, {A1: 7, B1: 8})
    assert _roundtrip(new)["policy"]["paused"] == new["policy"]["paused"]


def test_the_window_constant_is_unchanged():
    assert offer.BREAKER_EARLY_WINDOW_S == 72 * 3600


# --- Resolving the owner from fleet.db ---------------------------------------

def _seed_fleet(tmp_path, owners_by_mac, co_managers=()):
    """fleet.db with one user per distinct owner label and one device per
    MAC; `co_managers` is a list of (mac, owner label) co-manager rows.
    """
    state_dir = str(tmp_path)
    conn = fleet_db.connect(state_dir)
    users = {}
    try:
        fleet_db.meta_set(conn, fleet_db.META_MIGRATED, "1")
        for mac, label in owners_by_mac.items():
            if label not in users:
                users[label] = fleet_db.add_user(conn, "%s@example.test" % label, "user")
            fleet_db.add_device(
                conn, mac, "a" * 64, hardware.LEGACY_KEY, users[label], name=mac[-2:],
                state_path="auto", environ={})
        for mac, label in co_managers:
            device = fleet_db.get_device_by_mac(conn, mac)
            if label not in users:
                users[label] = fleet_db.add_user(conn, "%s@example.test" % label, "user")
            fleet_db.add_co_manager(conn, device["id"], users[label], None)
    finally:
        conn.close()
    return state_dir, users


def _write(state_dir, doc, report):
    os.makedirs(registry_mod.firmware_dir(state_dir), exist_ok=True)
    with open(registry_mod.registry_path(state_dir), "w") as fh:
        json.dump(doc, fh)
    with open(registry_mod.device_report_path(state_dir), "w") as fh:
        json.dump(report, fh)


def _breaker_paused(state_dir):
    return TARGET in registry_mod.load_registry(state_dir)["policy"]["paused"]


def test_the_wrapper_reads_the_owner_from_fleet_db(tmp_path):
    state_dir, users = _seed_fleet(tmp_path, {A1: "ann", A2: "ann"})
    _write(state_dir, _doc(), _report({A1: [_fail(1)], A2: [_fail(2)]}))
    assert registry_mod.apply_reconcile(state_dir, now=AFTER_ALL) == []
    rows = registry_mod.load_registry(state_dir)["policy"]["breaker"][TARGET]
    assert {row["owner"] for row in rows.values()} == {users["ann"]}


def test_the_wrapper_trips_on_two_owners(tmp_path):
    state_dir, _ = _seed_fleet(tmp_path, {A1: "ann", A2: "ann", B1: "bob"})
    _write(state_dir, _doc(), _report({A1: [_fail(1)], B1: [_fail(2)]}))
    assert registry_mod.apply_reconcile(state_dir, now=AFTER_ALL) == [
        ("paused", TARGET, "early_failures")]
    assert _breaker_paused(state_dir)


def test_a_co_manager_owning_nothing_does_not_make_a_second_owner(tmp_path):
    state_dir, _ = _seed_fleet(
        tmp_path, {A1: "ann", A2: "ann"}, co_managers=[(A1, "bob"), (A2, "bob")])
    _write(state_dir, _doc(), _report({A1: [_fail(1)], A2: [_fail(2)]}))
    assert registry_mod.apply_reconcile(state_dir, now=AFTER_ALL) == []
    assert not _breaker_paused(state_dir)


def test_a_frame_missing_from_fleet_db_counts_as_its_own_owner(tmp_path):
    state_dir, _ = _seed_fleet(tmp_path, {A1: "ann"})
    _write(state_dir, _doc(), _report({A1: [_fail(1)], A2: [_fail(2)]}))
    assert registry_mod.apply_reconcile(state_dir, now=AFTER_ALL) == [
        ("paused", TARGET, "early_failures")]


def test_without_a_fleet_db_every_frame_counts_as_its_own_owner(tmp_path):
    _write(str(tmp_path), _doc(), _report({A1: [_fail(1)], A2: [_fail(2)]}))
    assert registry_mod.apply_reconcile(str(tmp_path), now=AFTER_ALL) == [
        ("paused", TARGET, "early_failures")]
    assert not os.path.exists(fleet_db.fleet_db_path(str(tmp_path)))


def test_an_unreadable_fleet_db_degrades_to_the_per_frame_rule(tmp_path):
    with open(fleet_db.fleet_db_path(str(tmp_path)), "wb") as fh:
        fh.write(b"not a database" * 100)
    _write(str(tmp_path), _doc(), _report({A1: [_fail(1)], A2: [_fail(2)]}))
    assert registry_mod.apply_reconcile(str(tmp_path), now=AFTER_ALL) == [
        ("paused", TARGET, "early_failures")]


def test_the_wrapper_never_writes_fleet_db(tmp_path):
    state_dir, _ = _seed_fleet(tmp_path, {A1: "ann", B1: "bob"})
    path = fleet_db.fleet_db_path(state_dir)
    before = os.stat(path).st_mtime_ns
    _write(state_dir, _doc(), _report({A1: [_fail(1)], B1: [_fail(2)]}))
    registry_mod.apply_reconcile(state_dir, now=AFTER_ALL)
    assert os.stat(path).st_mtime_ns == before


def test_device_reported_data_cannot_name_an_owner(tmp_path):
    state_dir, users = _seed_fleet(tmp_path, {A1: "ann", A2: "ann"})
    report = _report({A1: [_fail(1)], A2: [_fail(2)]})
    for entry in report["devices"].values():
        entry["owner"] = 999
        entry["events"][0]["owner"] = 999
    _write(state_dir, _doc(), report)
    registry_mod.apply_reconcile(state_dir, now=AFTER_ALL)
    rows = registry_mod.load_registry(state_dir)["policy"]["breaker"][TARGET]
    assert {row["owner"] for row in rows.values()} == {users["ann"]}


def test_the_owner_map_helper_returns_only_known_user_ids(tmp_path):
    state_dir, users = _seed_fleet(tmp_path, {A1: "ann", B1: "bob"})
    assert registry_mod.fleet_owners(state_dir) == {A1: users["ann"], B1: users["bob"]}
    assert registry_mod.fleet_owners(str(tmp_path / "nowhere")) == {}


def test_an_unmigrated_fleet_db_names_no_owner(tmp_path):
    conn = fleet_db.connect(str(tmp_path))
    try:
        user = fleet_db.add_user(conn, "ann@example.test", "user")
        fleet_db.add_device(conn, A1, "a" * 64, hardware.LEGACY_KEY, user, state_path="auto",
                            environ={})
    finally:
        conn.close()
    assert registry_mod.fleet_owners(str(tmp_path)) == {}


def test_a_malformed_evidence_row_neither_counts_nor_breaks_the_pass():
    old = _doc({A1: "not a row", A2: {"token": "fail-hash", "at": EARLY}})
    new, _ = reconcile(old, _report({B1: [_fail(3)]}), AFTER_ALL, {A2: 7, B1: 7})
    assert _paused(new) == {}
    assert breaker_owner_count({A1: "not a row"}) == 0
    assert breaker_owner_count("not rows") == 0
