# SPDX-License-Identifier: AGPL-3.0-only
"""The bounded policy normaliser and the administrator's brake setters:
pause, resume, critical, attempt reset and pointer clearing, each under the
registry lock, with the return values the companion pages rely on.
"""
import hashlib
import json
import os

import pytest

from server import hardware
from server.firmware import registry as registry_mod
from skypane_fw_image import build_image

NOW = "2026-12-01T12:00:00+00:00"
LATER = "2026-12-02T12:00:00+00:00"
FRAME = "aa:bb:cc:dd:ee:01"
OTHER_FRAME = "aa:bb:cc:dd:ee:02"


def _publish(state_dir, version, hardware_type=hardware.LEGACY_KEY):
    image = build_image(version)
    path = os.path.join(state_dir, version + ".bin")
    with open(path, "wb") as fh:
        fh.write(image)
    sha = hashlib.sha256(image).hexdigest()
    manifest = {
        "version": version, "sha256": sha, "size": len(image),
        "released_at": "2026-12-01", "commit": "a" * 40, "notes": [],
        "hardware_type": hardware_type,
    }
    registry_mod.publish_release(state_dir, manifest, path, now=NOW, hardware_type=hardware_type)
    return sha


def _bytes(state_dir):
    with open(registry_mod.registry_path(state_dir), "rb") as fh:
        return fh.read()


def _write_policy(state_dir, policy):
    """Store `policy` verbatim in the registry file, bypassing the normaliser."""
    path = registry_mod.registry_path(state_dir)
    with open(path) as fh:
        doc = json.load(fh)
    doc["policy"] = policy
    with open(path, "w") as fh:
        json.dump(doc, fh)


def _policy(state_dir):
    return registry_mod.load_registry(state_dir)["policy"]


def _paused_row(by="admin", reason="admin", frames=0, tokens=()):
    return {"by": by, "at": NOW, "reason": reason, "frames": frames, "tokens": list(tokens)}


def _device_row(attempts=1, token="fail-hash", installed_at=None):
    return {"attempts": attempts, "last_token": token, "last_at": NOW, "installed_at": installed_at}


# --- normaliser ------------------------------------------------------------

def _versions(count):
    return ["fw-v1.%d.0" % minor for minor in range(count)]


def test_seventy_paused_versions_keep_the_sixty_four_newest(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    versions = _versions(70)
    _write_policy(state_dir, {"paused": {v: _paused_row() for v in versions}})
    kept = set(_policy(state_dir)["paused"])
    assert kept == set(versions[6:])


def test_six_hundred_device_rows_keep_the_five_hundred_twelve_first_ids(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    ids = ["frame-%04d" % n for n in range(600)]
    _write_policy(state_dir, {
        "devices": {"fw-v1.1.0": {i: _device_row() for i in ids}},
        "last_result": {i: {"kind": "failed", "version": "fw-v1.1.0", "token": "fail-hash", "at": NOW}
                        for i in ids},
        "breaker": {"fw-v1.1.0": {i: {"token": "fail-hash", "at": NOW} for i in ids}},
    })
    policy = _policy(state_dir)
    assert sorted(policy["devices"]["fw-v1.1.0"]) == ids[:512]
    assert sorted(policy["last_result"]) == ids[:512]
    assert sorted(policy["breaker"]["fw-v1.1.0"]) == ids[:512]


@pytest.mark.parametrize("raw", [
    {"latest": _paused_row()},
    {"fw-v1.1.0": "paused"},
    {"fw-v1.1.0": _paused_row(by="stranger")},
    {"fw-v1.1.0": _paused_row(reason="whim")},
    {"fw-v1.1.0": dict(_paused_row(), at=5)},
    {"fw-v1.1.0": dict(_paused_row(), frames=-1)},
    {"fw-v1.1.0": dict(_paused_row(), frames=True)},
    {"fw-v1.1.0": dict(_paused_row(), tokens="fail-hash")},
    {"fw-v1.%d.0" % 1 + "x" * 40: _paused_row()},
])
def test_a_malformed_paused_row_is_dropped(tmp_path, raw):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"paused": raw})
    assert _policy(state_dir)["paused"] == {}


def test_paused_tokens_are_filtered_and_capped_at_eight(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    tokens = ["fail-hash", "nonsense", 7] + ["rollback"] * 10
    _write_policy(state_dir, {"paused": {"fw-v1.1.0": _paused_row(tokens=tokens)}})
    assert _policy(state_dir)["paused"]["fw-v1.1.0"]["tokens"] == ["fail-hash"] + ["rollback"] * 7


@pytest.mark.parametrize("row", [
    "not a dict",
    dict(_device_row(), attempts=-1),
    dict(_device_row(), attempts=True),
    dict(_device_row(), attempts=13),
    dict(_device_row(), attempts="2"),
    dict(_device_row(), last_token="exploded"),
    dict(_device_row(), last_at=3),
    dict(_device_row(), installed_at=3),
])
def test_a_malformed_device_row_is_dropped(tmp_path, row):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"devices": {"fw-v1.1.0": {FRAME: row, OTHER_FRAME: _device_row()}}})
    assert list(_policy(state_dir)["devices"]["fw-v1.1.0"]) == [OTHER_FRAME]


def test_device_ids_outside_one_to_sixty_four_characters_are_dropped(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"devices": {"fw-v1.1.0": {
        "x" * 65: _device_row(), "": _device_row(), "y" * 64: _device_row()}}})
    assert list(_policy(state_dir)["devices"]["fw-v1.1.0"]) == ["y" * 64]


def test_a_version_with_no_surviving_rows_is_omitted(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"devices": {"fw-v1.1.0": {FRAME: "junk"}, "latest": {FRAME: _device_row()}}})
    assert _policy(state_dir)["devices"] == {}


@pytest.mark.parametrize("raw", [
    {FRAME: {"kind": "weird", "version": "fw-v1.1.0", "token": None, "at": NOW}},
    {FRAME: {"kind": "failed", "version": "latest", "token": None, "at": NOW}},
    {FRAME: {"kind": "failed", "version": "fw-v1.1.0", "token": "boom", "at": NOW}},
    {FRAME: {"kind": "failed", "version": "fw-v1.1.0", "token": None, "at": 4}},
    {FRAME: [1, 2]},
])
def test_a_malformed_last_result_is_dropped(tmp_path, raw):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"last_result": raw})
    assert _policy(state_dir)["last_result"] == {}


def test_a_malformed_breaker_row_is_dropped(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"breaker": {"fw-v1.1.0": {
        FRAME: {"token": "boom", "at": NOW},
        OTHER_FRAME: {"token": "fail-size", "at": NOW}}}})
    assert _policy(state_dir)["breaker"] == {
        "fw-v1.1.0": {OTHER_FRAME: {"token": "fail-size", "at": NOW}}}


@pytest.mark.parametrize("policy", [None, [], "x", {"paused": [], "devices": 4, "breaker": "z", "last_result": None}])
def test_a_wrong_shaped_policy_reads_as_the_default(tmp_path, policy):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, policy)
    assert _policy(state_dir) == registry_mod._default_policy()


def test_a_full_valid_policy_round_trips_through_save_and_load(tmp_path):
    state_dir = str(tmp_path)
    sha = _publish(state_dir, "fw-v1.1.0")
    full = {
        "recommended": {"version": "fw-v1.1.0", "sha256": sha, "set_at": NOW, "critical": True,
                        "summary": {"en": "e", "fr": "f"}},
        "paused": {"fw-v1.2.0": _paused_row(by="breaker", reason="early_failures",
                                            frames=2, tokens=["fail-hash", "rollback"])},
        "devices": {"fw-v1.1.0": {FRAME: _device_row(2, "rollback", NOW)}},
        "last_result": {FRAME: {"kind": "rollback", "version": "fw-v1.1.0", "token": "rollback", "at": NOW}},
        "breaker": {"fw-v1.2.0": {FRAME: {"token": "fail-hash", "at": NOW}}},
    }
    _write_policy(state_dir, full)
    doc = registry_mod.load_registry(state_dir)
    assert doc["policy"] == full
    registry_mod._save_registry(state_dir, doc)
    assert registry_mod.load_registry(state_dir)["policy"] == full


def test_a_policy_back_at_the_default_is_written_without_the_key(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    assert registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW) == "recommended"
    assert "policy" in json.loads(_bytes(state_dir))
    assert registry_mod.clear_recommended(state_dir) == "cleared"
    assert "policy" not in json.loads(_bytes(state_dir))


# --- pause_release -----------------------------------------------------------

def test_pause_records_who_and_when(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    assert registry_mod.pause_release(state_dir, "fw-v1.1.0", now=NOW) == "paused"
    assert _policy(state_dir)["paused"] == {"fw-v1.1.0": _paused_row()}


def test_pause_stores_the_breaker_evidence(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    outcome = registry_mod.pause_release(
        state_dir, "fw-v1.1.0", now=NOW, by="breaker", reason="early_failures",
        frames=3, tokens=("fail-hash", "bogus", "rollback"))
    assert outcome == "paused"
    assert _policy(state_dir)["paused"]["fw-v1.1.0"] == _paused_row(
        by="breaker", reason="early_failures", frames=3, tokens=["fail-hash", "rollback"])


def _write_offered_event(state_dir, schedule_id):
    os.makedirs(registry_mod.firmware_dir(state_dir), exist_ok=True)
    report = {"schema": 1, "next_seq": 2, "devices": {FRAME: {
        "fw_version": "fw-v1.0.0", "reported_at": NOW,
        "events": [{"seq": 1, "at": NOW, "kind": "offered", "schedule_id": schedule_id,
                    "token": None, "version": "fw-v1.1.0"}],
    }}}
    with open(registry_mod.device_report_path(state_dir), "w") as fh:
        json.dump(report, fh)


def test_pause_ignores_acknowledgement(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    registry_mod.schedule_release(state_dir, "fw-v1.1.0", "fw-v1.0.0", now=NOW)
    _write_offered_event(state_dir, registry_mod.load_registry(state_dir)["schedule"]["id"])
    assert registry_mod.cancel_schedule(state_dir) == "not_cancellable"
    assert registry_mod.pause_release(state_dir, "fw-v1.1.0", now=LATER) == "paused"
    assert "fw-v1.1.0" in _policy(state_dir)["paused"]


def test_pausing_twice_keeps_the_first_record(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    registry_mod.pause_release(state_dir, "fw-v1.1.0", now=NOW)
    before = _bytes(state_dir)
    assert registry_mod.pause_release(state_dir, "fw-v1.1.0", now=LATER, by="breaker",
                                      reason="early_failures") == "already_paused"
    assert _bytes(state_dir) == before


def test_pausing_an_unpublished_version_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    before = _bytes(state_dir)
    assert registry_mod.pause_release(state_dir, "fw-v1.9.0", now=NOW) == "unknown"
    assert _bytes(state_dir) == before


@pytest.mark.parametrize("kwargs", [{"by": "stranger"}, {"reason": "whim"}])
def test_pause_refuses_an_unknown_actor_or_reason(tmp_path, kwargs):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    with pytest.raises(ValueError):
        registry_mod.pause_release(state_dir, "fw-v1.1.0", now=NOW, **kwargs)


# --- resume_release ----------------------------------------------------------

def _seed_evidence(state_dir):
    _write_policy(state_dir, {
        "devices": {"fw-v1.1.0": {FRAME: _device_row()}, "fw-v1.2.0": {FRAME: _device_row()}},
        "breaker": {"fw-v1.1.0": {FRAME: {"token": "fail-hash", "at": NOW}},
                    "fw-v1.2.0": {FRAME: {"token": "fail-hash", "at": NOW}}},
    })


def test_resuming_an_admin_pause_keeps_the_attempts(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _publish(state_dir, "fw-v1.2.0")
    _seed_evidence(state_dir)
    registry_mod.pause_release(state_dir, "fw-v1.1.0", now=NOW)
    assert registry_mod.resume_release(state_dir, "fw-v1.1.0") == "resumed"
    policy = _policy(state_dir)
    assert policy["paused"] == {}
    assert FRAME in policy["devices"]["fw-v1.1.0"]
    assert "fw-v1.1.0" not in policy["breaker"]
    assert "fw-v1.2.0" in policy["breaker"]


def test_resuming_a_breaker_pause_clears_the_evidence_of_that_release_only(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _publish(state_dir, "fw-v1.2.0")
    _seed_evidence(state_dir)
    registry_mod.pause_release(state_dir, "fw-v1.1.0", now=NOW, by="breaker", reason="early_failures")
    assert registry_mod.resume_release(state_dir, "fw-v1.1.0") == "resumed"
    policy = _policy(state_dir)
    assert "fw-v1.1.0" not in policy["devices"]
    assert "fw-v1.1.0" not in policy["breaker"]
    assert FRAME in policy["devices"]["fw-v1.2.0"]
    assert FRAME in policy["breaker"]["fw-v1.2.0"]


def test_resuming_an_unpaused_version_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _seed_evidence(state_dir)
    before = _bytes(state_dir)
    assert registry_mod.resume_release(state_dir, "fw-v1.1.0") == "not_paused"
    assert _bytes(state_dir) == before


# --- set_critical and the pointer ------------------------------------------

def test_set_critical_toggles_the_flag_on_the_pointer(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW)
    assert registry_mod.set_critical(state_dir, "fw-v1.1.0", True) == "critical"
    assert _policy(state_dir)["recommended"]["critical"] is True
    assert registry_mod.set_critical(state_dir, "fw-v1.1.0", False) == "not_critical"
    assert _policy(state_dir)["recommended"]["critical"] is False


def test_set_critical_refuses_anything_but_the_pointer(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _publish(state_dir, "fw-v1.2.0")
    assert registry_mod.set_critical(state_dir, "fw-v1.1.0", True) == "not_recommended"
    registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW)
    before = _bytes(state_dir)
    assert registry_mod.set_critical(state_dir, "fw-v1.2.0", True) == "not_recommended"
    assert _bytes(state_dir) == before


def test_moving_the_pointer_resets_critical(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _publish(state_dir, "fw-v1.2.0")
    registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW)
    registry_mod.set_critical(state_dir, "fw-v1.1.0", True)
    registry_mod.set_recommended(state_dir, "fw-v1.2.0", now=LATER)
    assert _policy(state_dir)["recommended"]["critical"] is False


def test_a_paused_release_cannot_become_the_pointer(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    registry_mod.pause_release(state_dir, "fw-v1.1.0", now=NOW)
    before = _bytes(state_dir)
    assert registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=LATER) == "paused"
    assert _bytes(state_dir) == before
    registry_mod.resume_release(state_dir, "fw-v1.1.0")
    assert registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=LATER) == "recommended"


def test_clear_recommended_keeps_pauses_and_rows(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _publish(state_dir, "fw-v1.2.0")
    registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW)
    registry_mod.pause_release(state_dir, "fw-v1.2.0", now=NOW)
    _write_policy(state_dir, dict(json.loads(_bytes(state_dir))["policy"],
                                  devices={"fw-v1.1.0": {FRAME: _device_row()}}))
    assert registry_mod.clear_recommended(state_dir) == "cleared"
    policy = _policy(state_dir)
    assert policy["recommended"] is None
    assert "fw-v1.2.0" in policy["paused"]
    assert FRAME in policy["devices"]["fw-v1.1.0"]


def test_clear_recommended_without_a_pointer_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    before = _bytes(state_dir)
    assert registry_mod.clear_recommended(state_dir) == "none"
    assert _bytes(state_dir) == before


# --- reset_attempts ----------------------------------------------------------

def test_reset_attempts_touches_one_frame_on_one_release(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _publish(state_dir, "fw-v1.2.0")
    _write_policy(state_dir, {"devices": {
        "fw-v1.1.0": {FRAME: _device_row(3), OTHER_FRAME: _device_row(2)},
        "fw-v1.2.0": {FRAME: _device_row(1)},
    }})
    assert registry_mod.reset_attempts(state_dir, "fw-v1.1.0", FRAME) == "reset"
    devices = _policy(state_dir)["devices"]
    assert FRAME not in devices["fw-v1.1.0"]
    assert devices["fw-v1.1.0"][OTHER_FRAME]["attempts"] == 2
    assert devices["fw-v1.2.0"][FRAME]["attempts"] == 1


def test_reset_attempts_keeps_the_installed_time(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"devices": {"fw-v1.1.0": {FRAME: _device_row(2, "fail-size", NOW)}}})
    assert registry_mod.reset_attempts(state_dir, "fw-v1.1.0", FRAME) == "reset"
    row = _policy(state_dir)["devices"]["fw-v1.1.0"][FRAME]
    assert row["attempts"] == 0
    assert row["installed_at"] == NOW
    assert registry_mod.reset_attempts(state_dir, "fw-v1.1.0", FRAME) == "none"


def test_reset_attempts_for_an_unknown_frame_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"devices": {"fw-v1.1.0": {FRAME: _device_row()}}})
    before = _bytes(state_dir)
    assert registry_mod.reset_attempts(state_dir, "fw-v1.1.0", OTHER_FRAME) == "none"
    assert registry_mod.reset_attempts(state_dir, "fw-v1.2.0", FRAME) == "none"
    assert registry_mod.reset_attempts(state_dir, "fw-v1.1.0", "x" * 65) == "none"
    assert _bytes(state_dir) == before


# --- schedule_release --------------------------------------------------------

def test_scheduling_gives_every_frame_fresh_attempts_on_that_release(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _publish(state_dir, "fw-v1.2.0")
    _write_policy(state_dir, {"devices": {
        "fw-v1.1.0": {FRAME: _device_row(3), OTHER_FRAME: _device_row(2)},
        "fw-v1.2.0": {FRAME: _device_row(1)},
    }})
    assert registry_mod.schedule_release(state_dir, "fw-v1.1.0", "fw-v1.0.0", now=NOW) == "scheduled"
    devices = _policy(state_dir)["devices"]
    assert "fw-v1.1.0" not in devices
    assert FRAME in devices["fw-v1.2.0"]


def test_a_refused_schedule_keeps_the_attempts(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    _write_policy(state_dir, {"devices": {"fw-v1.1.0": {FRAME: _device_row(3)}}})
    before = _bytes(state_dir)
    assert registry_mod.schedule_release(state_dir, "fw-v1.1.0", "fw-v1.1.0", now=NOW) == "same_as_running"
    assert _bytes(state_dir) == before


# --- every setter on a corrupt file ----------------------------------------

SETTERS = {
    "clear_recommended": lambda s: registry_mod.clear_recommended(s),
    "pause_release": lambda s: registry_mod.pause_release(s, "fw-v1.1.0", now=NOW),
    "resume_release": lambda s: registry_mod.resume_release(s, "fw-v1.1.0"),
    "set_critical": lambda s: registry_mod.set_critical(s, "fw-v1.1.0", True),
    "reset_attempts": lambda s: registry_mod.reset_attempts(s, "fw-v1.1.0", FRAME),
}


@pytest.mark.parametrize("name", sorted(SETTERS))
def test_a_setter_refuses_a_corrupt_registry_and_moves_it_aside(tmp_path, name):
    state_dir = str(tmp_path)
    registry_mod.ensure_firmware_dir(state_dir)
    path = registry_mod.registry_path(state_dir)
    with open(path, "w") as fh:
        fh.write("{not json")
    with pytest.raises(registry_mod.RegistryCorruptError):
        SETTERS[name](state_dir)
    assert not os.path.exists(path)
    assert any(".corrupt-" in entry for entry in os.listdir(os.path.dirname(path)))


def test_the_setters_work_on_another_types_document(tmp_path, monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    other = hardware.SIM_CLONE_KEY
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0", hardware_type=other)
    assert registry_mod.pause_release(state_dir, "fw-v1.1.0", now=NOW, hardware_type=other) == "paused"
    assert "fw-v1.1.0" in registry_mod.load_registry(state_dir, other)["policy"]["paused"]
    assert registry_mod.resume_release(state_dir, "fw-v1.1.0", hardware_type=other) == "resumed"
    assert registry_mod.clear_recommended(state_dir, hardware_type=other) == "none"
