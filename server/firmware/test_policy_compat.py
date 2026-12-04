# SPDX-License-Identifier: AGPL-3.0-only
"""A registry document written with a policy object stays readable by the
previous release, and a rewrite by the previous release (which drops the
policy) leaves every frame without an automatic offer: the storage change is
expand-only and a server rollback loses only the policy.
"""
import hashlib
import json
import os

import pytest

from server import hardware
from server.firmware import offer_policy
from server.firmware import registry as registry_mod
from server.firmware.offer_policy import OfferInputs
from skypane_fw_image import build_image
from skypane_legacy_registry import (
    PREVIOUS_RELEASE_KEYS,
    previous_release_rewrite,
    write_legacy_registry,
)

NOW = "2026-12-01T12:00:00+00:00"
BASE_URL = "http://example.org"
RUNNING = "fw-v1.0.0"
FRAMES = ("aa:bb:cc:dd:ee:01", "aa:bb:cc:dd:ee:02", "aa:bb:cc:dd:ee:03")
DONE_FRAME = "aa:bb:cc:dd:ee:99"


def _publish(state_dir, version, hardware_type=hardware.LEGACY_KEY):
    image = build_image(version)
    path = os.path.join(state_dir, version + ".bin")
    with open(path, "wb") as fh:
        fh.write(image)
    manifest = {
        "version": version, "sha256": hashlib.sha256(image).hexdigest(), "size": len(image),
        "released_at": "2026-12-01", "commit": "a" * 40, "notes": [],
        "hardware_type": hardware_type,
    }
    registry_mod.publish_release(state_dir, manifest, path, now=NOW, hardware_type=hardware_type)


def _policy_bearing(state_dir, *, schedule=None, hardware_type=hardware.LEGACY_KEY):
    """Releases 1.1.0 (recommended, critical), 1.2.0 and 1.3.0 (paused),
    an optional explicit schedule of 1.2.0, and the history the previous
    release keeps: installed_by, last outcome and the reconcile counter.
    """
    for version in ("fw-v1.1.0", "fw-v1.2.0", "fw-v1.3.0"):
        _publish(state_dir, version, hardware_type)
    registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW, hardware_type=hardware_type)
    registry_mod.set_critical(state_dir, "fw-v1.1.0", True, hardware_type=hardware_type)
    registry_mod.pause_release(state_dir, "fw-v1.3.0", now=NOW, hardware_type=hardware_type)
    if schedule:
        registry_mod.schedule_release(
            state_dir, schedule, RUNNING, now=NOW, hardware_type=hardware_type)
    path = registry_mod.registry_path(state_dir, hardware_type)
    with open(path) as fh:
        data = json.load(fh)
    if data["schedule"] is not None:
        data["schedule"]["installed_by"] = {DONE_FRAME: NOW}
    data["last_outcome"] = {"kind": "installed", "version": "fw-v1.0.1", "back_on": None, "at": NOW}
    data["reconciled_seq"] = 7
    data["policy"]["devices"] = {"fw-v1.1.0": {FRAMES[0]: {
        "attempts": 2, "last_token": "fail-hash", "last_at": NOW, "installed_at": None}}}
    with open(path, "w") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    return path


def _entry(version=RUNNING):
    return {"fw_version": version, "reported_at": NOW, "events": []}


def _decisions(state_dir, hardware_type=hardware.LEGACY_KEY):
    registry = registry_mod.load_registry(state_dir, hardware_type)
    return [
        offer_policy.decide_offer(OfferInputs(
            registry=registry, hardware_type=hardware_type, device_id=frame,
            device_entry=_entry(), now=NOW, base_url=BASE_URL, battery_mv=3900))
        for frame in FRAMES
    ]


def _without_policy(document):
    return {key: value for key, value in document.items() if key != "policy"}


def _bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def test_the_key_set_is_what_a_registry_without_a_policy_carries(tmp_path):
    state_dir = str(tmp_path)
    write_legacy_registry(state_dir)
    with open(registry_mod.registry_path(state_dir)) as fh:
        assert set(json.load(fh)) <= PREVIOUS_RELEASE_KEYS
    assert "policy" not in PREVIOUS_RELEASE_KEYS


@pytest.mark.parametrize("schedule", [None, "fw-v1.2.0"])
def test_the_previous_release_reads_every_other_part_of_a_policy_bearing_document(tmp_path, schedule):
    state_dir = str(tmp_path)
    path = _policy_bearing(state_dir, schedule=schedule)
    with_policy = registry_mod.load_registry(state_dir)
    assert with_policy["policy"]["recommended"]["version"] == "fw-v1.1.0"
    previous_release_rewrite(path)
    after = registry_mod.load_registry(state_dir)
    assert _without_policy(after) == _without_policy(with_policy)
    assert after["reconciled_seq"] == 7
    assert after["last_outcome"]["version"] == "fw-v1.0.1"
    assert [r["version"] for r in after["releases"]] == ["fw-v1.1.0", "fw-v1.2.0", "fw-v1.3.0"]
    if schedule:
        assert after["schedule"]["installed_by"] == {DONE_FRAME: NOW}


def test_a_previous_release_rewrite_loads_back_as_no_pointer_and_no_pause(tmp_path):
    state_dir = str(tmp_path)
    path = _policy_bearing(state_dir)
    previous_release_rewrite(path)
    assert registry_mod.load_registry(state_dir)["policy"] == registry_mod._default_policy()


def test_a_rewrite_offers_no_frame_anything_automatic(tmp_path):
    state_dir = str(tmp_path)
    path = _policy_bearing(state_dir)
    before = _decisions(state_dir)
    assert [d.reason for d in before] == ["offered"] * 3
    previous_release_rewrite(path)
    for decision in _decisions(state_dir):
        assert decision.offer is None
        assert decision.reason == "no_target"
        assert decision.source is None


def test_an_explicit_schedule_is_offered_the_same_before_and_after_a_rewrite(tmp_path):
    state_dir = str(tmp_path)
    path = _policy_bearing(state_dir, schedule="fw-v1.2.0")
    before = [d.offer for d in _decisions(state_dir)]
    assert all(offer is not None and offer["version"] == "fw-v1.2.0" for offer in before)
    previous_release_rewrite(path)
    assert [d.offer for d in _decisions(state_dir)] == before


def test_a_pause_on_the_scheduled_release_is_lost_by_the_rewrite(tmp_path):
    state_dir = str(tmp_path)
    path = _policy_bearing(state_dir, schedule="fw-v1.2.0")
    registry_mod.pause_release(state_dir, "fw-v1.2.0", now=NOW)
    assert [d.reason for d in _decisions(state_dir)] == ["paused"] * 3
    previous_release_rewrite(path)
    assert [d.reason for d in _decisions(state_dir)] == ["offered"] * 3


def test_the_schedule_offer_never_reads_the_policy(tmp_path):
    state_dir = str(tmp_path)
    _policy_bearing(state_dir, schedule="fw-v1.2.0")
    registry = registry_mod.load_registry(state_dir)
    bare = dict(registry, policy=registry_mod._default_policy())
    assert registry["policy"] != bare["policy"]
    for frame_entry in (_entry(), _entry("fw-v1.2.0"), None):
        assert registry_mod.compute_offer(registry, frame_entry, False, BASE_URL) == \
            registry_mod.compute_offer(bare, frame_entry, False, BASE_URL)


def test_another_types_document_survives_the_same_rewrite(tmp_path, monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    state_dir = str(tmp_path)
    other = hardware.SIM_CLONE_KEY
    path = _policy_bearing(state_dir, hardware_type=other)
    with_policy = registry_mod.load_registry(state_dir, other)
    previous_release_rewrite(path)
    after = registry_mod.load_registry(state_dir, other)
    assert _without_policy(after) == _without_policy(with_policy)
    assert after["policy"] == registry_mod._default_policy()
    assert after["hardware_type"] == other


def test_a_document_without_a_policy_keeps_its_bytes_through_every_refusal(tmp_path):
    state_dir = str(tmp_path)
    before = write_legacy_registry(state_dir, releases=["fw-v1.0.0", "fw-v1.0.1"])
    path = registry_mod.registry_path(state_dir)
    registry_mod.load_registry(state_dir)
    assert registry_mod.apply_reconcile(state_dir, now=NOW) == []
    refusals = [
        registry_mod.set_recommended(state_dir, "fw-v9.9.9", now=NOW),
        registry_mod.pause_release(state_dir, "fw-v9.9.9", now=NOW),
        registry_mod.resume_release(state_dir, "fw-v1.0.1"),
        registry_mod.set_critical(state_dir, "fw-v1.0.1", True),
        registry_mod.reset_attempts(state_dir, "fw-v1.0.1", FRAMES[0]),
        registry_mod.clear_recommended(state_dir),
        registry_mod.cancel_schedule(state_dir),
        registry_mod.schedule_release(state_dir, "fw-v9.9.9", RUNNING, now=NOW),
        registry_mod.schedule_release(state_dir, "fw-v1.0.1", "fw-v1.0.1", now=NOW),
    ]
    assert refusals == [
        "unknown", "unknown", "not_paused", "not_recommended", "none", "none", "none",
        "unknown", "same_as_running",
    ]
    assert _bytes(path) == before


def test_a_policy_back_at_its_default_leaves_a_document_the_previous_release_rewrites_unchanged(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    path = registry_mod.registry_path(state_dir)
    registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW)
    registry_mod.pause_release(state_dir, "fw-v1.1.0", now=NOW)
    assert "policy" in json.loads(_bytes(path))
    registry_mod.resume_release(state_dir, "fw-v1.1.0")
    registry_mod.clear_recommended(state_dir)
    written = _bytes(path)
    assert set(json.loads(written)) <= PREVIOUS_RELEASE_KEYS
    assert previous_release_rewrite(path) == written
