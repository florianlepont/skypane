# SPDX-License-Identifier: AGPL-3.0-only
"""What a frame shows: the stored profile, its plane default, the audited
change and the effective mode a Both frame's configuration may select.

Every storage case runs against a real fleet.db in a temporary state root.
"""
import json

import pytest

from server import device_dirs, fleet_db, frame_profile as fp, hardware

SECOND_ON = {hardware.SECOND_ENV_VAR: "1"}
EE04_KEY = hardware.EVALUATION_KEY
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")
MAC = "aa:bb:cc:dd:ee:01"
OTHER_MAC = "aa:bb:cc:dd:ee:02"
SECRET = "ab" * 32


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
    return fleet_db.add_user(conn, "admin@example.test", "admin")


def _pending(conn, mac=MAC):
    return fleet_db.register_pending(conn, mac, SECRET, EE04_KEY, None, SECOND_ON)


def _device(conn, root, owner, mac=MAC):
    device_id = fleet_db.add_device(
        conn, mac, SECRET, EE04_KEY, owner, state_path="auto", environ=SECOND_ON)
    device_dirs.provision_device_dir(root, device_id, 800, 480)
    return device_id


def _audit(conn):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM audit_log WHERE action = ? ORDER BY id", (fp.ACTION_PROFILE,))]


def _meta(conn, key):
    return fleet_db.meta_get(conn, key)


def _put(conn, key, value):
    with fleet_db.transaction(conn):
        fleet_db.meta_set(conn, key, value)


# ---- normalising ---------------------------------------------------------


@pytest.mark.parametrize("value", ["photo", "plane", "both"])
def test_a_known_profile_reads_as_itself(value):
    assert fp.normalise_profile(value) == value


@pytest.mark.parametrize("value", [None, "", "PHOTO", "other", 3, " photo"])
def test_anything_else_reads_as_plane(value):
    assert fp.normalise_profile(value) == "plane"


def test_the_profiles_are_listed_photo_plane_both_with_plane_the_default():
    assert fp.PROFILES == ("photo", "plane", "both")
    assert fp.DEFAULT_PROFILE == "plane"
    assert fp.PROFILE_META_PREFIX == "frame_profile:"


# ---- reading -------------------------------------------------------------


def test_a_frame_with_no_row_reads_as_plane(conn):
    _pending(conn)
    assert fp.profile_of(conn, MAC) == "plane"
    assert fp.fleet_profiles(conn) == {}


def test_a_stored_unknown_value_reads_as_plane(conn):
    _put(conn, fp.PROFILE_META_PREFIX + MAC, "giant")
    assert fp.profile_of(conn, MAC) == "plane"
    assert fp.fleet_profiles(conn) == {}


def test_fleet_profiles_keeps_valid_macs_and_values_only(conn):
    _put(conn, fp.PROFILE_META_PREFIX + MAC, "photo")
    _put(conn, fp.PROFILE_META_PREFIX + OTHER_MAC, "both")
    _put(conn, fp.PROFILE_META_PREFIX + "AA:BB:CC:DD:EE:03", "photo")
    _put(conn, fp.PROFILE_META_PREFIX + "not-a-mac", "photo")
    _put(conn, fp.PROFILE_META_PREFIX + "aa:bb:cc:dd:ee:04", "Photo")
    _put(conn, "frame_window:" + MAC, "[1,2,3,4]")

    assert fp.fleet_profiles(conn) == {MAC: "photo", OTHER_MAC: "both"}


# ---- the audited change ----------------------------------------------------


def test_set_profile_on_a_registered_frame_writes_the_row_and_one_audit_row(
        conn, root, owner):
    device_id = _device(conn, root, owner)

    change = fp.set_profile(conn, ACTOR, MAC, "photo")

    assert change == fp.Change(None, "photo")
    assert _meta(conn, fp.PROFILE_META_PREFIX + MAC) == "photo"
    assert fp.profile_of(conn, MAC) == "photo"
    rows = _audit(conn)
    assert len(rows) == 1
    assert rows[0]["target_type"] == "device"
    assert rows[0]["target_id"] == device_id
    assert rows[0]["outcome"] == "ok"
    assert json.loads(rows[0]["detail"]) == {"old": None, "new": "photo"}


def test_set_profile_on_a_pending_frame_targets_the_pending_row(conn):
    pending_id = _pending(conn)

    change = fp.set_profile(conn, ACTOR, MAC, "both")

    assert change == fp.Change(None, "both")
    rows = _audit(conn)
    assert [(r["target_type"], r["target_id"]) for r in rows] == [("pending", pending_id)]


def test_a_second_change_records_the_old_value(conn):
    _pending(conn)
    fp.set_profile(conn, ACTOR, MAC, "photo")

    assert fp.set_profile(conn, ACTOR, MAC, "both") == fp.Change("photo", "both")
    assert [json.loads(r["detail"]) for r in _audit(conn)] == [
        {"old": None, "new": "photo"}, {"old": "photo", "new": "both"}]


def test_setting_the_stored_value_again_writes_nothing(conn):
    _pending(conn)
    fp.set_profile(conn, ACTOR, MAC, "photo")

    assert fp.set_profile(conn, ACTOR, MAC, "photo") == fp.Change("photo", "photo")
    assert len(_audit(conn)) == 1


def test_plane_on_a_frame_with_no_row_writes_nothing(conn):
    _pending(conn)

    assert fp.set_profile(conn, ACTOR, MAC, "plane") == fp.Change(None, "plane")
    assert _meta(conn, fp.PROFILE_META_PREFIX + MAC) is None
    assert _audit(conn) == []


def test_an_unknown_profile_is_refused_before_any_write(conn):
    _pending(conn)

    with pytest.raises(ValueError):
        fp.set_profile(conn, ACTOR, MAC, "x")
    assert _meta(conn, fp.PROFILE_META_PREFIX + MAC) is None
    assert _audit(conn) == []


def test_an_unknown_mac_returns_none_and_writes_nothing(conn):
    assert fp.set_profile(conn, ACTOR, MAC, "photo") is None
    assert fp.set_profile(conn, ACTOR, "not-a-mac", "photo") is None
    assert fp.fleet_profiles(conn) == {}
    assert _audit(conn) == []


def test_set_profile_leaves_every_other_meta_row_untouched(conn):
    _pending(conn)
    _put(conn, "frame_window:" + MAC, "[40,20,44,6]")
    _put(conn, "frame_prep:" + MAC, '{"x":1}')
    before = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}

    fp.set_profile(conn, ACTOR, MAC, "photo")

    after = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
    added = {k: v for k, v in after.items() if k not in before}
    assert added == {fp.PROFILE_META_PREFIX + MAC: "photo"}
    assert {k: after[k] for k in before} == before


def test_set_profile_joins_the_callers_transaction(conn):
    _pending(conn)

    with pytest.raises(RuntimeError):
        with fleet_db.transaction(conn):
            fp.set_profile(conn, ACTOR, MAC, "photo")
            raise RuntimeError("roll back")

    assert fp.profile_of(conn, MAC) == "plane"
    assert _audit(conn) == []


# ---- the unaudited write ---------------------------------------------------


def test_write_profile_writes_in_the_callers_transaction_without_audit(conn):
    _pending(conn)

    with fleet_db.transaction(conn):
        fp.write_profile(conn, MAC, "both")

    assert fp.profile_of(conn, MAC) == "both"
    assert _audit(conn) == []


@pytest.mark.parametrize("mac, profile", [(MAC, "x"), (MAC, "PHOTO"), ("nope", "photo")])
def test_write_profile_refuses_an_unknown_value_or_mac(conn, mac, profile):
    with fleet_db.transaction(conn):
        with pytest.raises(ValueError):
            fp.write_profile(conn, mac, profile)
    assert fp.fleet_profiles(conn) == {}


# ---- the effective mode ----------------------------------------------------


@pytest.mark.parametrize("profile, cfg, mode", [
    ("photo", {}, "photo"),
    ("photo", {"display_mode": "plane"}, "photo"),
    ("both", {"display_mode": "photo"}, "photo"),
    ("both", {}, "plane"),
    ("both", {"display_mode": "other"}, "plane"),
    ("plane", {"display_mode": "photo"}, "plane"),
    ("plane", {}, "plane"),
])
def test_effective_mode(profile, cfg, mode):
    assert fp.effective_mode(profile, cfg) == mode


@pytest.mark.parametrize("profile, allowed", [
    ("both", True), ("photo", False), ("plane", False), ("", False)])
def test_only_a_both_frame_may_choose_its_mode(profile, allowed):
    assert fp.may_choose_mode(profile) is allowed
