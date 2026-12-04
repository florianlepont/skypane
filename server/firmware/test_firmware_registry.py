# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for server/firmware/registry.py: the release registry
storage, publish/schedule/cancel, and the pure offer/reconcile/view
functions every other OTA surface uses.

Every assertion is about observable behaviour (return values, files on
disk, registry contents) -- never about the module's source text.
"""
import dataclasses
import hashlib
import multiprocessing
import os

import pytest

from server.firmware import image as firmware_image
from server.firmware import registry as registry_mod
from server import hardware
import skypane_registry_workers
from skypane_fw_image import build_image, other_modulus

RUNNING_VERSION = "fw-v1.0.0"
NEXT_VERSION = "fw-v1.1.0"
OLDER_VERSION = "fw-v1.0.0"  # equal to the floor -- an "older" release still at the floor
BELOW_FLOOR_VERSION = "fw-v0.9.0"
NOW = "2026-09-28T12:00:00+00:00"
LATER = "2026-09-28T12:05:00+00:00"


def _image_bytes(version=NEXT_VERSION, size=None):
    """A valid synthetic image whose descriptor version is `version`."""
    return build_image(version, size=size)


def _manifest_for(image, version, **overrides):
    manifest = {
        "version": version,
        "sha256": hashlib.sha256(image).hexdigest(),
        "size": len(image),
        "released_at": "2026-09-28",
        "commit": "a" * 40,
        "notes": ["Fixed the thing"],
        "hardware_type": hardware.LEGACY_KEY,
    }
    manifest.update(overrides)
    return manifest


def _write_image(tmp_path, image, name="image.bin"):
    path = tmp_path / name
    path.write_bytes(image)
    return str(path)


def _publish(tmp_path, version=NEXT_VERSION, image=None, bench=False, now=NOW):
    image = image if image is not None else _image_bytes(version)
    image_path = _write_image(tmp_path, image, name=version + ".bin")
    manifest = _manifest_for(image, version)
    outcome = registry_mod.publish_release(str(tmp_path), manifest, image_path, bench=bench, now=now)
    return outcome, manifest


# --- load_registry / load_device_report tolerant loading -----------------

def test_load_registry_missing_dir_returns_defaults(tmp_path):
    missing = tmp_path / "does-not-exist"
    doc = registry_mod.load_registry(str(missing))
    assert doc == {
        "schema": 1, "floor_version": registry_mod.FLOOR_VERSION,
        "releases": [], "schedule": None, "last_outcome": None,
        "reconciled_seq": 0,
        "policy": {
            "recommended": None, "paused": {}, "devices": {},
            "last_result": {}, "breaker": {},
        },
    }


def test_load_registry_empty_file_returns_defaults(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    with open(registry_mod.registry_path(str(tmp_path)), "w") as fh:
        fh.write("")
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["releases"] == [] and doc["schedule"] is None


def test_load_registry_non_json_returns_defaults(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    with open(registry_mod.registry_path(str(tmp_path)), "w") as fh:
        fh.write("{not json")
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["releases"] == []


def test_load_registry_wrong_shape_returns_defaults(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    with open(registry_mod.registry_path(str(tmp_path)), "w") as fh:
        fh.write("[1, 2, 3]")
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc == registry_mod._default_registry()


def test_load_registry_never_raises_on_hostile_release_entries(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    with open(registry_mod.registry_path(str(tmp_path)), "w") as fh:
        fh.write('{"releases": ["not-a-dict", {"version": "../../etc/passwd"}], "schedule": "nope"}')
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["releases"] == []
    assert doc["schedule"] is None


def test_load_registry_for_write_missing_file_returns_defaults(tmp_path):
    # No firmware/ directory at all yet -- a fresh state dir, nothing to
    # lose, so this is not "corrupt".
    doc = registry_mod._load_registry_for_write(str(tmp_path))
    assert doc == registry_mod._default_registry()


def test_load_registry_for_write_refuses_non_json_and_moves_it_aside(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    path = registry_mod.registry_path(str(tmp_path))
    with open(path, "w") as fh:
        fh.write("{not json")

    with pytest.raises(registry_mod.RegistryCorruptError):
        registry_mod._load_registry_for_write(str(tmp_path))

    assert not os.path.exists(path), "a corrupt file must not be left where load_registry() would read it"
    moved = [
        name for name in os.listdir(os.path.dirname(path))
        if name.startswith(os.path.basename(path) + ".corrupt-")
    ]
    assert len(moved) == 1
    with open(os.path.join(os.path.dirname(path), moved[0])) as fh:
        assert fh.read() == "{not json", "the corrupt bytes must be preserved verbatim, not discarded"


def test_load_registry_for_write_refuses_wrong_top_level_shape(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    with open(registry_mod.registry_path(str(tmp_path)), "w") as fh:
        fh.write("[1, 2, 3]")

    with pytest.raises(registry_mod.RegistryCorruptError):
        registry_mod._load_registry_for_write(str(tmp_path))


def test_publish_release_refuses_to_overwrite_a_corrupt_registry(tmp_path):
    """The exact failure mode this guards against: without it, the next
    write after a corrupt registry.json quietly replaces every release,
    the installed_at history, the schedule and the floor with the empty
    default document, because load_registry()'s own tolerance is meant
    for readers, not for a read-modify-write.
    """
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    registry_path = registry_mod.registry_path(str(tmp_path))
    with open(registry_path, "w") as fh:
        fh.write("{not json")

    with pytest.raises(registry_mod.RegistryCorruptError):
        _publish(tmp_path)

    # The corrupt file was moved aside, not overwritten with a fresh
    # empty document -- publish_release() never got the chance to write
    # anything, since the corruption is detected before the lock's
    # read-modify-write body runs its write.
    assert not os.path.exists(registry_path)
    corrupt_siblings = [
        name for name in os.listdir(os.path.dirname(registry_path))
        if name.startswith(os.path.basename(registry_path) + ".corrupt-")
    ]
    assert len(corrupt_siblings) == 1


def test_schedule_release_refuses_a_corrupt_registry(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    with open(registry_mod.registry_path(str(tmp_path)), "w") as fh:
        fh.write("not even json")

    with pytest.raises(registry_mod.RegistryCorruptError):
        registry_mod.schedule_release(str(tmp_path), NEXT_VERSION, RUNNING_VERSION, now=NOW)


def test_load_device_report_missing_file_returns_defaults(tmp_path):
    doc = registry_mod.load_device_report(str(tmp_path))
    assert doc == {"schema": 1, "next_seq": 0, "devices": {}}


def test_load_device_report_hostile_content_never_raises(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)))
    with open(registry_mod.device_report_path(str(tmp_path)), "w") as fh:
        fh.write('{"devices": {"aa": {"events": [1, "x", {"seq": "not-an-int"}]}}}')
    doc = registry_mod.load_device_report(str(tmp_path))
    assert doc["devices"]["aa"]["events"] == []


# --- publish_release -------------------------------------------------------

def test_publish_release_adds_entry_and_copies_image(tmp_path):
    outcome, manifest = _publish(tmp_path)
    assert outcome == "added"
    doc = registry_mod.load_registry(str(tmp_path))
    assert len(doc["releases"]) == 1
    entry = doc["releases"][0]
    assert entry["version"] == NEXT_VERSION
    assert entry["sha256"] == manifest["sha256"]
    assert entry["installed_at"] == []
    image_target = registry_mod.firmware_image_path(str(tmp_path), manifest["sha256"])
    with open(image_target, "rb") as fh:
        assert fh.read() == _image_bytes(NEXT_VERSION)


def test_publish_release_idempotent_same_manifest_returns_exists(tmp_path):
    outcome1, _ = _publish(tmp_path)
    outcome2, _ = _publish(tmp_path)
    assert outcome1 == "added"
    assert outcome2 == "exists"
    doc = registry_mod.load_registry(str(tmp_path))
    assert len(doc["releases"]) == 1


def test_publish_release_rejects_bad_version(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, "not-a-version")
    with pytest.raises(ValueError, match="version"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_publish_release_rejects_bad_sha256_shape(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION, sha256="not-64-hex")
    with pytest.raises(ValueError, match="sha256"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_publish_release_rejects_hash_mismatch(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION)
    manifest["sha256"] = hashlib.sha256(b"different-bytes").hexdigest()
    with pytest.raises(ValueError, match="sha256"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_publish_release_rejects_size_mismatch(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION)
    manifest["size"] = len(image) + 1
    with pytest.raises(ValueError, match="size"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_publish_release_rejects_oversized_image(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION)
    manifest["size"] = registry_mod.MAX_IMAGE_BYTES + 1
    with pytest.raises(ValueError, match="size"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_publish_release_rejects_zero_size(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION)
    manifest["size"] = 0
    with pytest.raises(ValueError, match="size"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_publish_release_rejects_different_sha_same_version(tmp_path):
    _publish(tmp_path)
    other_image = _image_bytes(NEXT_VERSION, size=16384)
    other_path = _write_image(tmp_path, other_image, name="other.bin")
    other_manifest = _manifest_for(other_image, NEXT_VERSION)
    with pytest.raises(ValueError, match="version"):
        registry_mod.publish_release(str(tmp_path), other_manifest, other_path)


def test_publish_release_accepts_bench_version_with_suffix(tmp_path):
    image = _image_bytes("fw-v1.1.0-bench1")
    image_path = _write_image(tmp_path, image, name="bench.bin")
    manifest = _manifest_for(image, "fw-v1.1.0-bench1")
    outcome = registry_mod.publish_release(str(tmp_path), manifest, image_path, bench=True)
    assert outcome == "added"
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["releases"][0]["bench"] is True


def test_publish_release_rejects_bench_suffix_without_bench_flag(tmp_path):
    image = _image_bytes("fw-v1.1.0-bench1")
    image_path = _write_image(tmp_path, image, name="bench2.bin")
    manifest = _manifest_for(image, "fw-v1.1.0-bench1")
    with pytest.raises(ValueError, match="version"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path, bench=False)


def test_publish_release_never_deletes_a_release_or_image(tmp_path):
    _publish(tmp_path, version="fw-v1.1.0")
    _publish(tmp_path, version="fw-v1.2.0")
    doc_before = registry_mod.load_registry(str(tmp_path))
    _publish(tmp_path, version="fw-v1.1.0")  # idempotent republish
    doc_after = registry_mod.load_registry(str(tmp_path))
    assert len(doc_after["releases"]) == len(doc_before["releases"])
    for release in doc_before["releases"]:
        image_path = registry_mod.firmware_image_path(str(tmp_path), release["sha256"])
        assert os.path.exists(image_path)


def test_publish_release_repairs_a_corrupted_image_already_on_disk(tmp_path):
    """A crash between the image write and the registry save (or disk
    corruption, or a restore of a truncated archive) can leave a
    <sha>.bin on disk with the wrong bytes while the registry has no
    entry for it yet. The next publish_release() for that same version
    must notice and repair it, not trust the path's own name and skip
    writing forever.
    """
    version = "fw-v1.3.0"
    image = _image_bytes(version)
    image_path = _write_image(tmp_path, image, name=version + ".bin")
    manifest = _manifest_for(image, version)
    sha256 = manifest["sha256"]

    target = registry_mod.firmware_image_path(str(tmp_path), sha256)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as fh:
        fh.write(b"corrupted-bytes-not-the-real-image")

    outcome = registry_mod.publish_release(str(tmp_path), manifest, image_path, now=NOW)
    assert outcome == "added"
    with open(target, "rb") as fh:
        assert fh.read() == image, "the corrupted on-disk image must be repaired from the verified bytes"


# --- schedule_release / cancel_schedule / acknowledged --------------------

def test_schedule_release_returns_scheduled_and_writes_schedule(tmp_path):
    _publish(tmp_path)
    outcome = registry_mod.schedule_release(str(tmp_path), NEXT_VERSION, RUNNING_VERSION, now=NOW)
    assert outcome == "scheduled"
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["schedule"]["version"] == NEXT_VERSION
    assert doc["schedule"]["state"] == "scheduled"
    assert doc["schedule"]["attempts"] == 0
    assert doc["schedule"]["id"]


def test_schedule_release_unknown_version(tmp_path):
    outcome = registry_mod.schedule_release(str(tmp_path), "fw-v9.9.9", RUNNING_VERSION, now=NOW)
    assert outcome == "unknown"


def test_schedule_release_below_floor(tmp_path):
    image = _image_bytes(BELOW_FLOOR_VERSION)
    image_path = _write_image(tmp_path, image, name="below.bin")
    manifest = _manifest_for(image, BELOW_FLOOR_VERSION)
    registry_mod.publish_release(str(tmp_path), manifest, image_path)
    outcome = registry_mod.schedule_release(str(tmp_path), BELOW_FLOOR_VERSION, "fw-v1.5.0", now=NOW)
    assert outcome == "below_floor"


def test_schedule_release_same_as_running(tmp_path):
    _publish(tmp_path)
    outcome = registry_mod.schedule_release(str(tmp_path), NEXT_VERSION, NEXT_VERSION, now=NOW)
    assert outcome == "same_as_running"


def test_schedule_release_older_release_schedules_successfully(tmp_path):
    image = _image_bytes(OLDER_VERSION)
    image_path = _write_image(tmp_path, image, name="older.bin")
    manifest = _manifest_for(image, OLDER_VERSION)  # equals the floor, older than a running fw-v1.2.0
    registry_mod.publish_release(str(tmp_path), manifest, image_path)
    outcome = registry_mod.schedule_release(str(tmp_path), OLDER_VERSION, "fw-v1.2.0", now=NOW)
    assert outcome == "scheduled"


def test_schedule_release_replaces_failed_schedule(tmp_path):
    _publish(tmp_path, version="fw-v1.1.0")
    _publish(tmp_path, version="fw-v1.2.0")
    registry_mod.schedule_release(str(tmp_path), "fw-v1.1.0", RUNNING_VERSION, now=NOW)
    doc = registry_mod.load_registry(str(tmp_path))
    doc["schedule"]["state"] = "failed"
    registry_mod._save_registry(str(tmp_path), doc)
    outcome = registry_mod.schedule_release(str(tmp_path), "fw-v1.2.0", RUNNING_VERSION, now=LATER)
    assert outcome == "scheduled"
    doc2 = registry_mod.load_registry(str(tmp_path))
    assert doc2["schedule"]["version"] == "fw-v1.2.0"


def test_schedule_release_replaces_unacknowledged_schedule(tmp_path):
    _publish(tmp_path, version="fw-v1.1.0")
    _publish(tmp_path, version="fw-v1.2.0")
    registry_mod.schedule_release(str(tmp_path), "fw-v1.1.0", RUNNING_VERSION, now=NOW)
    outcome = registry_mod.schedule_release(str(tmp_path), "fw-v1.2.0", RUNNING_VERSION, now=LATER)
    assert outcome == "scheduled"
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["schedule"]["version"] == "fw-v1.2.0"


def test_schedule_release_busy_when_acknowledged(tmp_path):
    _publish(tmp_path, version="fw-v1.1.0")
    _publish(tmp_path, version="fw-v1.2.0")
    registry_mod.schedule_release(str(tmp_path), "fw-v1.1.0", RUNNING_VERSION, now=NOW)
    doc = registry_mod.load_registry(str(tmp_path))
    schedule_id = doc["schedule"]["id"]
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)), exist_ok=True)
    device_report = {
        "schema": 1, "next_seq": 1,
        "devices": {"aa:bb:cc:dd:ee:ff": {
            "fw_version": RUNNING_VERSION, "reported_at": NOW,
            "events": [{"seq": 1, "at": NOW, "kind": "offered", "schedule_id": schedule_id, "token": None, "version": "fw-v1.1.0"}],
        }},
    }
    import json
    with open(registry_mod.device_report_path(str(tmp_path)), "w") as fh:
        json.dump(device_report, fh)
    outcome = registry_mod.schedule_release(str(tmp_path), "fw-v1.2.0", RUNNING_VERSION, now=LATER)
    assert outcome == "busy"
    doc2 = registry_mod.load_registry(str(tmp_path))
    assert doc2["schedule"]["version"] == "fw-v1.1.0"


def _make_device_report(events, fw_version=RUNNING_VERSION, next_seq=None):
    if next_seq is None:
        next_seq = (max((e["seq"] for e in events), default=0)) + 1
    return {
        "schema": 1, "next_seq": next_seq,
        "devices": {"aa:bb:cc:dd:ee:ff": {
            "fw_version": fw_version, "reported_at": NOW, "events": events,
        }},
    }


def test_acknowledged_offered_event(tmp_path):
    schedule = {"id": "sched1"}
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "offered", "schedule_id": "sched1", "token": None, "version": NEXT_VERSION},
    ])
    assert registry_mod.acknowledged(schedule, device_report) is True


def test_acknowledged_result_event_not_deferred(tmp_path):
    schedule = {"id": "sched1"}
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "trial", "version": NEXT_VERSION},
    ])
    assert registry_mod.acknowledged(schedule, device_report) is True


def test_acknowledged_no_event(tmp_path):
    schedule = {"id": "sched1"}
    device_report = _make_device_report([])
    assert registry_mod.acknowledged(schedule, device_report) is False


def test_acknowledged_deferred_battery_newest_result(tmp_path):
    schedule = {"id": "sched1"}
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "offered", "schedule_id": "sched1", "token": None, "version": NEXT_VERSION},
        {"seq": 2, "at": LATER, "kind": "result", "schedule_id": "sched1", "token": "deferred-battery", "version": NEXT_VERSION},
    ])
    assert registry_mod.acknowledged(schedule, device_report) is False


def test_cancel_schedule_cancels_when_not_acknowledged(tmp_path):
    _publish(tmp_path)
    registry_mod.schedule_release(str(tmp_path), NEXT_VERSION, RUNNING_VERSION, now=NOW)
    outcome = registry_mod.cancel_schedule(str(tmp_path))
    assert outcome == "cancelled"
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["schedule"] is None


def test_cancel_schedule_not_cancellable_when_acknowledged(tmp_path):
    _publish(tmp_path)
    registry_mod.schedule_release(str(tmp_path), NEXT_VERSION, RUNNING_VERSION, now=NOW)
    doc = registry_mod.load_registry(str(tmp_path))
    schedule_id = doc["schedule"]["id"]
    import json
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "offered", "schedule_id": schedule_id, "token": None, "version": NEXT_VERSION},
    ])
    with open(registry_mod.device_report_path(str(tmp_path)), "w") as fh:
        json.dump(device_report, fh)
    outcome = registry_mod.cancel_schedule(str(tmp_path))
    assert outcome == "not_cancellable"
    doc2 = registry_mod.load_registry(str(tmp_path))
    assert doc2["schedule"] is not None


def test_cancel_schedule_none_when_nothing_scheduled(tmp_path):
    outcome = registry_mod.cancel_schedule(str(tmp_path))
    assert outcome == "none"


# --- concurrency: no lost update -------------------------------------------

def test_concurrent_publish_and_schedule_loses_no_update(tmp_path):
    state_dir = str(tmp_path)
    for seed_version in ("fw-v1.1.0", "fw-v1.2.0"):
        image = build_image(seed_version)
        image_path = os.path.join(state_dir, seed_version + "-seed.bin")
        with open(image_path, "wb") as fh:
            fh.write(image)
        manifest = {
            "version": seed_version,
            "sha256": hashlib.sha256(image).hexdigest(),
            "size": len(image),
            "released_at": "2026-09-28",
            "commit": "c" * 40,
            "notes": [],
            "hardware_type": hardware.LEGACY_KEY,
        }
        registry_mod.publish_release(state_dir, manifest, image_path)

    count = 50
    p1 = multiprocessing.Process(target=skypane_registry_workers.publish_worker, args=(state_dir, count))
    p2 = multiprocessing.Process(target=skypane_registry_workers.schedule_worker,
                                 args=(state_dir, count, RUNNING_VERSION))
    p1.start()
    p2.start()
    p1.join(timeout=60)
    p2.join(timeout=60)
    assert p1.exitcode == 0
    assert p2.exitcode == 0

    doc = registry_mod.load_registry(state_dir)
    assert len(doc["releases"]) == 2 + count
    published_versions = {r["version"] for r in doc["releases"]}
    for i in range(count):
        assert ("fw-v2.%d.0" % i) in published_versions
    assert doc["schedule"] is not None
    assert doc["schedule"]["version"] in ("fw-v1.1.0", "fw-v1.2.0")
    for release in doc["releases"]:
        image_path = registry_mod.firmware_image_path(state_dir, release["sha256"])
        assert os.path.exists(image_path)


# --- compute_offer ----------------------------------------------------------

def _offer_registry(version=NEXT_VERSION, sha256="a" * 64, size=1234, attempts=0, state="scheduled", reconciled_seq=0, floor_version=registry_mod.FLOOR_VERSION):
    return {
        "schema": 1, "floor_version": floor_version,
        "releases": [{
            "version": version, "sha256": sha256, "size": size,
            "released_at": "2026-09-28", "published_at": NOW, "commit": "a" * 40,
            "notes": [], "bench": False, "installed_at": [],
        }],
        "schedule": {
            "id": "sched1", "version": version, "sha256": sha256,
            "scheduled_at": NOW, "state": state, "attempts": attempts,
            "failed_at": None, "last_result": None,
        },
        "last_outcome": None, "reconciled_seq": reconciled_seq,
    }


def test_compute_offer_returns_offer_object():
    registry = _offer_registry()
    device_entry = {"fw_version": RUNNING_VERSION, "events": []}
    offer = registry_mod.compute_offer(registry, device_entry, False, "https://example.test")
    assert offer == {
        "version": NEXT_VERSION,
        "url": "https://example.test/fw/" + "a" * 64 + ".bin",
        "sha256": "sha256:" + "a" * 64,
        "size": 1234,
    }


def test_compute_offer_signature_has_no_quiet_hours_param():
    """The function takes exactly these four inputs, so quiet hours and
    display-off structurally cannot influence the offer.
    """
    registry = _offer_registry()
    device_entry = {"fw_version": RUNNING_VERSION, "events": []}
    offer = registry_mod.compute_offer(registry, device_entry, False, "https://example.test")
    assert offer is not None


@pytest.mark.parametrize("case", [
    "battery_low",
    "no_schedule",
    "failed_schedule",
    "version_equals_running",
    "below_floor",
    "max_attempts",
    "release_missing",
    "reporting_device_below_floor",
])
def test_compute_offer_none_conditions(case):
    battery_low_active = False
    device_entry = {"fw_version": RUNNING_VERSION, "events": []}

    if case == "battery_low":
        registry = _offer_registry()
        battery_low_active = True
    elif case == "no_schedule":
        registry = _offer_registry()
        registry["schedule"] = None
    elif case == "failed_schedule":
        registry = _offer_registry(state="failed")
    elif case == "version_equals_running":
        registry = _offer_registry(version=RUNNING_VERSION)
        registry["releases"][0]["version"] = RUNNING_VERSION
        registry["schedule"]["version"] = RUNNING_VERSION
    elif case == "below_floor":
        registry = _offer_registry(version=BELOW_FLOOR_VERSION, floor_version="fw-v1.0.0")
        registry["releases"][0]["version"] = BELOW_FLOOR_VERSION
        registry["schedule"]["version"] = BELOW_FLOOR_VERSION
    elif case == "max_attempts":
        registry = _offer_registry(attempts=2)
        device_entry = {
            "fw_version": RUNNING_VERSION,
            "events": [{"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "fail-hash", "version": NEXT_VERSION}],
        }
    elif case == "release_missing":
        registry = _offer_registry()
        registry["releases"] = []
    elif case == "reporting_device_below_floor":
        # A pre-OTA build's own git-describe version (never checked
        # against the floor before this fix) must not be offered a
        # schedule it can never confirm, roll back, or report on --
        # such a device can only ever be recovered by USB flash, so an
        # offer here is a wasted download that also permanently blocks
        # cancel/replace.
        registry = _offer_registry()
        device_entry = {"fw_version": "a1b2c3d", "events": []}

    offer = registry_mod.compute_offer(registry, device_entry, battery_low_active, "https://example.test")
    assert offer is None


def test_compute_offer_unreported_device_still_gets_offered():
    """fw_version=None (nothing valid ever reported yet, the ordinary
    state before a device's first poll response) must not be confused
    with a device whose reported version is known and below the floor.
    """
    registry = _offer_registry()
    device_entry = {"fw_version": None, "events": []}
    offer = registry_mod.compute_offer(registry, device_entry, False, "https://example.test")
    assert offer is not None


# --- reconcile / apply_reconcile --------------------------------------------

def _schedule_doc(version=NEXT_VERSION, sha256="d" * 64, attempts=0, state="scheduled"):
    return {
        "schema": 1, "floor_version": registry_mod.FLOOR_VERSION,
        "releases": [{
            "version": version, "sha256": sha256, "size": 10,
            "released_at": "2026-09-28", "published_at": NOW, "commit": "d" * 40,
            "notes": [], "bench": False, "installed_at": [],
        }],
        "schedule": {
            "id": "sched1", "version": version, "sha256": sha256,
            "scheduled_at": NOW, "state": state, "attempts": attempts,
            "failed_at": None, "last_result": None,
        },
        "last_outcome": None, "reconciled_seq": 0,
    }


def test_reconcile_processes_only_new_events_in_seq_order():
    registry = _schedule_doc()
    registry["reconciled_seq"] = 1
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "fail-hash", "version": NEXT_VERSION},
        {"seq": 2, "at": LATER, "kind": "result", "schedule_id": "sched1", "token": "fail-hash", "version": NEXT_VERSION},
    ])
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, LATER)
    assert new_registry["schedule"]["attempts"] == 1  # only seq=2 processed
    assert new_registry["reconciled_seq"] == 2
    assert outcomes == []


def test_reconcile_counted_failure_increments_attempts():
    registry = _schedule_doc()
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "fail-download", "version": NEXT_VERSION},
    ])
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, NOW)
    assert new_registry["schedule"]["attempts"] == 1
    assert new_registry["schedule"]["last_result"] == "fail-download"
    assert outcomes == []


def _prior_failures(registry, device_id, attempts, version=NEXT_VERSION):
    """Give `device_id` the failures it already has on `version`: attempts
    are counted per frame and release, so a frame's earlier failures live
    on its own row.
    """
    registry.setdefault("policy", {}).setdefault("devices", {}).setdefault(version, {})[device_id] = {
        "attempts": attempts, "last_token": "fail-hash", "last_at": NOW, "installed_at": None,
    }
    return registry


def test_reconcile_third_failure_marks_failed_and_reports_the_outcome():
    registry = _prior_failures(_schedule_doc(attempts=2), "aa:bb:cc:dd:ee:ff", 2)
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "fail-hash", "version": NEXT_VERSION},
    ], fw_version=RUNNING_VERSION)
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, LATER)
    assert new_registry["schedule"]["state"] == "failed"
    assert new_registry["schedule"]["failed_at"] == LATER
    assert new_registry["last_outcome"] == {
        "kind": "failed", "version": NEXT_VERSION, "back_on": RUNNING_VERSION, "at": LATER,
    }
    assert outcomes == [("failed", NEXT_VERSION, RUNNING_VERSION)]


def test_reconcile_rollback_sets_last_outcome_until_third_attempt():
    registry = _schedule_doc(attempts=0)
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "rollback", "version": NEXT_VERSION},
    ], fw_version=RUNNING_VERSION)
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, NOW)
    assert new_registry["last_outcome"]["kind"] == "rollback"
    assert new_registry["schedule"]["state"] == "scheduled"  # not yet the third attempt
    assert outcomes == []


def test_reconcile_installed_appends_installed_at_and_reports_the_outcome():
    registry = _schedule_doc()
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "installed", "version": NEXT_VERSION},
    ])
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, NOW)
    assert new_registry["schedule"] is None
    assert new_registry["releases"][0]["installed_at"] == [NOW]
    assert new_registry["last_outcome"] == {"kind": "installed", "version": NEXT_VERSION, "back_on": None, "at": NOW}
    assert outcomes == [("installed", NEXT_VERSION, None)]


FRAME_A = "aa:bb:cc:dd:ee:01"
FRAME_B = "aa:bb:cc:dd:ee:02"
OFFER_BASE_URL = "https://example.test"


def _installed_event(seq, schedule_id="sched1", at=NOW):
    return {
        "seq": seq, "at": at, "kind": "result", "schedule_id": schedule_id,
        "token": "installed", "version": NEXT_VERSION,
    }


def _two_frame_report(a_events, b_events=(), a_fw=NEXT_VERSION, b_fw=RUNNING_VERSION):
    """A device report of two legacy-type frames: A (normally already on
    the scheduled release) and B (normally still on the old one)."""
    events = list(a_events) + list(b_events)
    return {
        "schema": 1, "next_seq": max((e["seq"] for e in events), default=0) + 1,
        "devices": {
            FRAME_A: {"fw_version": a_fw, "reported_at": NOW, "events": list(a_events)},
            FRAME_B: {"fw_version": b_fw, "reported_at": NOW, "events": list(b_events)},
        },
    }


def test_reconcile_keeps_the_schedule_for_a_second_frame_still_on_the_old_release():
    registry = _schedule_doc()
    report = _two_frame_report([_installed_event(1)])
    frame_b = report["devices"][FRAME_B]
    offer = registry_mod.compute_offer(registry, frame_b, False, OFFER_BASE_URL)
    assert offer is not None and offer["version"] == NEXT_VERSION

    new_registry, outcomes = registry_mod.reconcile(registry, report, LATER)

    assert outcomes == [("installed", NEXT_VERSION, None)]
    assert new_registry["releases"][0]["installed_at"] == [LATER]
    assert new_registry["last_outcome"] == {
        "kind": "installed", "version": NEXT_VERSION, "back_on": None, "at": LATER,
    }
    still_offered = registry_mod.compute_offer(new_registry, frame_b, False, OFFER_BASE_URL)
    assert still_offered is not None and still_offered["version"] == NEXT_VERSION


def test_reconcile_records_which_frame_installed_the_schedule():
    registry = _schedule_doc()
    report = _two_frame_report([_installed_event(1)])
    new_registry, _ = registry_mod.reconcile(registry, report, LATER)
    assert new_registry["schedule"]["installed_by"] == {FRAME_A: LATER}
    assert new_registry["schedule"]["id"] == "sched1"
    assert new_registry["reconciled_seq"] == 1


def test_reconcile_clears_the_schedule_when_the_second_frame_installs_too():
    registry = _schedule_doc()
    first_report = _two_frame_report([_installed_event(1)])
    after_a, outcomes_a = registry_mod.reconcile(registry, first_report, NOW)
    assert after_a["schedule"] is not None

    second_report = _two_frame_report(
        [_installed_event(1)], [_installed_event(2, at=LATER)], b_fw=NEXT_VERSION)
    after_b, outcomes_b = registry_mod.reconcile(after_a, second_report, LATER)

    assert after_b["schedule"] is None
    assert after_b["releases"][0]["installed_at"] == [NOW, LATER]
    assert outcomes_a + outcomes_b == [
        ("installed", NEXT_VERSION, None), ("installed", NEXT_VERSION, None)]
    assert after_b["last_outcome"] == {
        "kind": "installed", "version": NEXT_VERSION, "back_on": None, "at": LATER}


def test_reconcile_counts_every_installed_result_of_one_batch():
    registry = _schedule_doc()
    report = _two_frame_report(
        [_installed_event(1)], [_installed_event(2)], b_fw=NEXT_VERSION)
    new_registry, outcomes = registry_mod.reconcile(registry, report, LATER)
    assert new_registry["schedule"] is None
    assert new_registry["releases"][0]["installed_at"] == [LATER, LATER]
    assert len(outcomes) == 2


def test_reconcile_replay_after_a_partial_install_changes_nothing():
    registry = _schedule_doc()
    report = _two_frame_report([_installed_event(1)])
    once, outcomes = registry_mod.reconcile(registry, report, NOW)
    assert outcomes
    again, replayed = registry_mod.reconcile(once, report, LATER)
    assert replayed == []
    assert again == once


def test_reconcile_ignores_a_repeated_installed_result_of_the_same_frame():
    registry = _schedule_doc()
    registry["schedule"]["installed_by"] = {FRAME_A: NOW}
    report = _two_frame_report([_installed_event(2, at=LATER)])
    new_registry, outcomes = registry_mod.reconcile(registry, report, LATER)
    assert outcomes == []
    assert new_registry["releases"][0]["installed_at"] == []
    assert new_registry["schedule"]["installed_by"] == {FRAME_A: NOW}


def test_reconcile_does_not_wait_for_a_frame_of_another_hardware_type():
    registry = _schedule_doc()
    report = _two_frame_report([_installed_event(1)])
    report["devices"][FRAME_B]["hardware_type"] = TYPE_B
    new_registry, outcomes = registry_mod.reconcile(registry, report, LATER)
    assert new_registry["schedule"] is None
    assert outcomes == [("installed", NEXT_VERSION, None)]


def test_reconcile_does_not_wait_for_a_frame_the_offer_rule_refuses():
    below_floor = _schedule_doc()
    below_floor["floor_version"] = "fw-v1.0.5"
    report = _two_frame_report([_installed_event(1)], b_fw="fw-v1.0.1")
    cleared, _ = registry_mod.reconcile(below_floor, report, LATER)
    assert cleared["schedule"] is None

    spent = _prior_failures(
        _schedule_doc(attempts=registry_mod.MAX_ATTEMPTS - 1), FRAME_B,
        registry_mod.MAX_ATTEMPTS - 1)
    failing = {"seq": 2, "at": NOW, "kind": "result", "schedule_id": "sched1",
               "token": "fail-hash", "version": NEXT_VERSION}
    report = _two_frame_report([_installed_event(1)], [failing])
    after, outcomes = registry_mod.reconcile(spent, report, LATER)
    assert after["schedule"] is None
    assert ("failed", NEXT_VERSION, RUNNING_VERSION) in outcomes

    on_target = _two_frame_report([_installed_event(1)], b_fw=NEXT_VERSION)
    done, _ = registry_mod.reconcile(_schedule_doc(), on_target, LATER)
    assert done["schedule"] is None


def test_reconcile_still_counts_failures_of_the_second_frame_after_the_first_installed():
    registry = _schedule_doc()
    first = _two_frame_report([_installed_event(1)])
    after_a, _ = registry_mod.reconcile(registry, first, NOW)
    failing = [
        {"seq": seq, "at": NOW, "kind": "result", "schedule_id": "sched1",
         "token": "fail-download", "version": NEXT_VERSION}
        for seq in (2, 3, 4)
    ]
    report = _two_frame_report([_installed_event(1)], failing)
    after_b, outcomes = registry_mod.reconcile(after_a, report, LATER)
    assert after_b["schedule"]["state"] == "failed"
    assert after_b["schedule"]["attempts"] == registry_mod.MAX_ATTEMPTS
    assert outcomes == [("failed", NEXT_VERSION, RUNNING_VERSION)]
    assert registry_mod.compute_offer(
        after_b, report["devices"][FRAME_B], False, OFFER_BASE_URL) is None


def test_a_schedule_without_the_installed_record_loads_with_an_empty_one(tmp_path):
    doc = _schedule_doc()
    assert "installed_by" not in doc["schedule"]
    _write_registry_json(tmp_path, doc)
    loaded = registry_mod.load_registry(str(tmp_path))
    assert loaded["schedule"]["installed_by"] == {}
    report = _two_frame_report([_installed_event(1)], a_fw=RUNNING_VERSION)
    new_registry, _ = registry_mod.reconcile(loaded, report, LATER)
    assert new_registry["schedule"] is not None


def test_a_malformed_installed_record_is_dropped_on_load(tmp_path):
    for bad in ("x", ["a"], 7, None, {FRAME_A: 5}, {"1": None}):
        doc = _schedule_doc()
        doc["schedule"]["installed_by"] = bad
        _write_registry_json(tmp_path, doc)
        loaded = registry_mod.load_registry(str(tmp_path))
        assert loaded["schedule"]["installed_by"] == {}
    doc = _schedule_doc()
    doc["schedule"]["installed_by"] = {FRAME_A: NOW, FRAME_B: 3}
    _write_registry_json(tmp_path, doc)
    loaded = registry_mod.load_registry(str(tmp_path))
    assert loaded["schedule"]["installed_by"] == {FRAME_A: NOW}


def test_scheduling_a_release_starts_with_an_empty_installed_record(tmp_path):
    _publish(tmp_path)
    assert registry_mod.schedule_release(
        str(tmp_path), NEXT_VERSION, RUNNING_VERSION, now=NOW) == "scheduled"
    assert registry_mod.load_registry(str(tmp_path))["schedule"]["installed_by"] == {}


def test_the_installed_record_survives_a_save_and_load(tmp_path):
    _publish(tmp_path)
    registry_mod.schedule_release(str(tmp_path), NEXT_VERSION, RUNNING_VERSION, now=NOW)
    schedule_id = registry_mod.load_registry(str(tmp_path))["schedule"]["id"]
    _write_device_report(tmp_path, _two_frame_report([_installed_event(1, schedule_id)]))
    assert registry_mod.apply_reconcile(str(tmp_path), now=LATER) == [
        ("installed", NEXT_VERSION, None)]
    schedule = registry_mod.load_registry(str(tmp_path))["schedule"]
    assert schedule["id"] == schedule_id
    assert schedule["installed_by"] == {FRAME_A: LATER}


def _write_device_report(tmp_path, report):
    import json
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)), exist_ok=True)
    with open(registry_mod.device_report_path(str(tmp_path)), "w") as fh:
        json.dump(report, fh)


def test_acknowledged_ignores_the_frames_that_already_installed():
    schedule = {"id": "sched1", "installed_by": {FRAME_A: NOW}}
    report = _two_frame_report([_installed_event(1)])
    assert registry_mod.acknowledged(schedule, report) is False
    deferred = {"seq": 2, "at": NOW, "kind": "result", "schedule_id": "sched1",
                "token": "deferred-battery", "version": NEXT_VERSION}
    report = _two_frame_report([_installed_event(1)], [deferred])
    assert registry_mod.acknowledged(schedule, report) is False


def test_acknowledged_still_sees_a_frame_that_has_started():
    schedule = {"id": "sched1", "installed_by": {FRAME_A: NOW}}
    offered = {"seq": 2, "at": NOW, "kind": "offered", "schedule_id": "sched1",
               "token": None, "version": NEXT_VERSION}
    report = _two_frame_report([_installed_event(1)], [offered])
    assert registry_mod.acknowledged(schedule, report) is True


def test_the_owner_can_cancel_after_one_frame_installed_and_no_other_started(tmp_path):
    doc = _schedule_doc()
    doc["schedule"]["installed_by"] = {FRAME_A: NOW}
    _write_registry_json(tmp_path, doc)
    _write_device_report(tmp_path, _two_frame_report([_installed_event(1)]))
    assert registry_mod.cancel_schedule(str(tmp_path)) == "cancelled"
    assert registry_mod.load_registry(str(tmp_path))["schedule"] is None


def test_the_owner_cannot_cancel_once_the_second_frame_has_started(tmp_path):
    doc = _schedule_doc()
    doc["schedule"]["installed_by"] = {FRAME_A: NOW}
    _write_registry_json(tmp_path, doc)
    offered = {"seq": 2, "at": NOW, "kind": "offered", "schedule_id": "sched1",
               "token": None, "version": NEXT_VERSION}
    _write_device_report(tmp_path, _two_frame_report([_installed_event(1)], [offered]))
    assert registry_mod.cancel_schedule(str(tmp_path)) == "not_cancellable"
    assert registry_mod.load_registry(str(tmp_path))["schedule"] is not None


def test_the_owner_can_replace_the_schedule_after_one_frame_installed(tmp_path):
    _publish(tmp_path)
    _publish(tmp_path, version="fw-v1.2.0")
    registry_mod.schedule_release(str(tmp_path), NEXT_VERSION, RUNNING_VERSION, now=NOW)
    schedule_id = registry_mod.load_registry(str(tmp_path))["schedule"]["id"]
    _write_device_report(tmp_path, _two_frame_report([_installed_event(1, schedule_id)]))
    registry_mod.apply_reconcile(str(tmp_path), now=LATER)
    assert registry_mod.schedule_release(
        str(tmp_path), "fw-v1.2.0", RUNNING_VERSION, now=LATER) == "scheduled"
    replaced = registry_mod.load_registry(str(tmp_path))["schedule"]
    assert replaced["version"] == "fw-v1.2.0"
    assert replaced["installed_by"] == {}


def test_update_view_keeps_a_partly_installed_schedule_cancellable():
    registry = _schedule_doc()
    after_a, _ = registry_mod.reconcile(registry, _two_frame_report([_installed_event(1)]), NOW)
    view = registry_mod.update_view(after_a, _two_frame_report([_installed_event(1)]), LATER)
    assert view["state"] == "scheduled"
    assert view["cancellable"] is True
    assert view["target_version"] == NEXT_VERSION


def test_reconcile_trial_and_deferred_battery_never_count():
    registry = _schedule_doc()
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "trial", "version": NEXT_VERSION},
        {"seq": 2, "at": LATER, "kind": "result", "schedule_id": "sched1", "token": "deferred-battery", "version": NEXT_VERSION},
    ])
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, LATER)
    assert new_registry["schedule"]["attempts"] == 0
    assert outcomes == []


def test_reconcile_replay_produces_no_new_outcome():
    registry = _schedule_doc()
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "installed", "version": NEXT_VERSION},
    ])
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, NOW)
    assert outcomes
    replayed_registry, replayed_outcomes = registry_mod.reconcile(new_registry, device_report, LATER)
    assert replayed_outcomes == []
    assert replayed_registry == new_registry


def test_reconcile_stale_schedule_id_updates_last_outcome_not_attempts():
    registry = _schedule_doc(attempts=0)
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "some-old-schedule", "token": "installed", "version": "fw-v0.9.0"},
    ])
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, NOW)
    assert new_registry["schedule"]["attempts"] == 0
    assert new_registry["last_outcome"] == {"kind": "installed", "version": "fw-v0.9.0", "back_on": None, "at": NOW}
    assert outcomes == []


def test_apply_reconcile_writes_only_when_changed(tmp_path):
    state_dir = str(tmp_path)
    _publish(tmp_path)  # registers NEXT_VERSION so it can be scheduled below
    registry_mod.schedule_release(state_dir, NEXT_VERSION, RUNNING_VERSION, now=NOW)

    doc = registry_mod.load_registry(state_dir)
    schedule_id = doc["schedule"]["id"] if doc["schedule"] else None
    outcomes = registry_mod.apply_reconcile(state_dir, now=NOW)
    assert outcomes == []

    import json
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": schedule_id, "token": "installed", "version": NEXT_VERSION},
    ])
    with open(registry_mod.device_report_path(state_dir), "w") as fh:
        json.dump(device_report, fh)

    # Every write goes through atomic_write's os.replace(), so a write
    # gives the path a new inode and a skipped write keeps the old one.
    # The inode is used rather than st_mtime_ns, which two writes inside
    # one filesystem timestamp tick can leave unchanged.
    registry_path = registry_mod.registry_path(state_dir)
    before_ino = os.stat(registry_path).st_ino
    outcomes2 = registry_mod.apply_reconcile(state_dir, now=LATER)
    after_ino = os.stat(registry_path).st_ino
    assert outcomes2 == [("installed", NEXT_VERSION, None)]
    assert after_ino != before_ino

    before_ino2 = os.stat(registry_path).st_ino
    outcomes3 = registry_mod.apply_reconcile(state_dir, now=LATER)
    after_ino2 = os.stat(registry_path).st_ino
    assert outcomes3 == []
    assert after_ino2 == before_ino2


# --- update_view -------------------------------------------------------------

def _view_registry(schedule=None, last_outcome=None, releases=None, floor_version=registry_mod.FLOOR_VERSION):
    return {
        "schema": 1, "floor_version": floor_version,
        "releases": releases if releases is not None else [],
        "schedule": schedule, "last_outcome": last_outcome, "reconciled_seq": 0,
    }


def _view_device_report(fw_version=RUNNING_VERSION, reported_at=NOW, events=None):
    return _make_device_report(events or [], fw_version=fw_version)


def test_update_view_available_state():
    releases = [{
        "version": NEXT_VERSION, "sha256": "e" * 64, "size": 10,
        "released_at": "2026-09-28", "published_at": NOW, "commit": "e" * 40,
        "notes": [], "bench": False, "installed_at": [],
    }]
    registry = _view_registry(releases=releases)
    device_report = _view_device_report()
    view = registry_mod.update_view(registry, device_report, NOW)
    assert view["state"] == "available"
    assert view["state_at"] == NOW
    assert view["running_version"] == RUNNING_VERSION
    assert view["cancellable"] is False
    assert view["rollback"] is None
    assert view["target_version"] is None
    assert view["releases"][0]["installable"] is True


def test_update_view_scheduled_state_is_cancellable():
    schedule = {
        "id": "sched1", "version": NEXT_VERSION, "sha256": "f" * 64,
        "scheduled_at": NOW, "state": "scheduled", "attempts": 0,
        "failed_at": None, "last_result": None,
    }
    registry = _view_registry(schedule=schedule)
    device_report = _view_device_report(events=[])
    view = registry_mod.update_view(registry, device_report, LATER)
    assert view["state"] == "scheduled"
    assert view["state_at"] == NOW
    assert view["cancellable"] is True
    assert view["target_version"] == NEXT_VERSION


def test_update_view_in_progress_state_not_cancellable():
    schedule = {
        "id": "sched1", "version": NEXT_VERSION, "sha256": "f" * 64,
        "scheduled_at": NOW, "state": "scheduled", "attempts": 0,
        "failed_at": None, "last_result": None,
    }
    registry = _view_registry(schedule=schedule)
    device_report = _view_device_report(events=[
        {"seq": 1, "at": LATER, "kind": "offered", "schedule_id": "sched1", "token": None, "version": NEXT_VERSION},
    ])
    view = registry_mod.update_view(registry, device_report, LATER)
    assert view["state"] == "in_progress"
    assert view["state_at"] == LATER
    assert view["cancellable"] is False
    assert view["target_version"] == NEXT_VERSION


def test_update_view_failed_state():
    schedule = {
        "id": "sched1", "version": NEXT_VERSION, "sha256": "f" * 64,
        "scheduled_at": NOW, "state": "failed", "attempts": 3,
        "failed_at": LATER, "last_result": "fail-hash",
    }
    registry = _view_registry(schedule=schedule)
    device_report = _view_device_report()
    view = registry_mod.update_view(registry, device_report, LATER)
    assert view["state"] == "failed"
    assert view["state_at"] == LATER
    assert view["target_version"] == NEXT_VERSION


def test_update_view_installed_state():
    last_outcome = {"kind": "installed", "version": RUNNING_VERSION, "back_on": None, "at": NOW}
    registry = _view_registry(last_outcome=last_outcome)
    device_report = _view_device_report(fw_version=RUNNING_VERSION)
    view = registry_mod.update_view(registry, device_report, LATER)
    assert view["state"] == "installed"
    assert view["state_at"] == NOW
    assert view["target_version"] is None


def test_update_view_rollback_field():
    last_outcome = {"kind": "rollback", "version": NEXT_VERSION, "back_on": RUNNING_VERSION, "at": NOW}
    registry = _view_registry(last_outcome=last_outcome)
    device_report = _view_device_report(fw_version=RUNNING_VERSION)
    view = registry_mod.update_view(registry, device_report, LATER)
    assert view["rollback"] == {"version": NEXT_VERSION, "back_on": RUNNING_VERSION}


def test_update_view_releases_installable_and_installed_at():
    releases = [
        {
            "version": NEXT_VERSION, "sha256": "1" * 64, "size": 10,
            "released_at": "2026-09-28", "published_at": LATER, "commit": "1" * 40,
            "notes": ["a note"], "bench": False, "installed_at": [],
        },
        {
            "version": RUNNING_VERSION, "sha256": "2" * 64, "size": 10,
            "released_at": "2026-09-01", "published_at": NOW, "commit": "2" * 40,
            "notes": [], "bench": False, "installed_at": [NOW],
        },
    ]
    registry = _view_registry(releases=releases)
    device_report = _view_device_report(fw_version=RUNNING_VERSION)
    view = registry_mod.update_view(registry, device_report, LATER)
    # newest published_at first
    assert [r["version"] for r in view["releases"]] == [NEXT_VERSION, RUNNING_VERSION]
    assert view["releases"][0]["installable"] is True
    # running version is not installable against itself
    assert view["releases"][1]["installable"] is False
    assert view["releases"][1]["installed_at"] == [NOW]


def _view_release(version, installed_at=(), published_at=NOW, bench=False):
    return {
        "version": version, "sha256": "3" * 64, "size": 10,
        "released_at": "2026-09-01", "published_at": published_at, "commit": "3" * 40,
        "notes": [], "bench": bench, "installed_at": list(installed_at),
    }


def test_update_view_orders_each_release_against_the_running_one():
    releases = [
        _view_release("fw-v1.0.0"), _view_release("fw-v1.1.0"), _view_release("fw-v1.2.0"),
        _view_release("fw-v1.1.0-bench1", bench=True)]
    registry = _view_registry(releases=releases)
    view = registry_mod.update_view(registry, _view_device_report(fw_version="fw-v1.1.0"), NOW)
    directions = {r["version"]: r["direction"] for r in view["releases"]}
    assert directions == {
        "fw-v1.0.0": "older", "fw-v1.1.0": None, "fw-v1.2.0": "newer", "fw-v1.1.0-bench1": None}


def test_update_view_direction_is_none_when_nothing_is_running():
    registry = _view_registry(releases=[_view_release("fw-v1.0.0")])
    view = registry_mod.update_view(registry, _make_device_report([], fw_version=None), NOW)
    assert view["releases"][0]["direction"] is None


def _release_by_version(view):
    return {r["version"]: r for r in view["releases"]}


def test_update_view_marks_exactly_the_reported_release_as_running():
    releases = [_view_release("fw-v1.0.0"), _view_release("fw-v1.1.0"), _view_release("fw-v1.2.0")]
    registry = _view_registry(releases=releases)
    view = registry_mod.update_view(registry, _view_device_report(fw_version="fw-v1.1.0"), NOW)
    assert [r["version"] for r in view["releases"] if r["running"]] == ["fw-v1.1.0"]


def test_update_view_marks_no_release_running_without_a_device_report():
    releases = [_view_release("fw-v1.0.0")]
    registry = _view_registry(releases=releases)
    view = registry_mod.update_view(registry, _make_device_report([], fw_version=None), NOW)
    assert view["running_version"] is None
    assert all(r["running"] is False for r in view["releases"])
    assert all(r["installed_now_at"] is None for r in view["releases"])


def test_update_view_installed_now_at_is_the_running_release_newest_install():
    releases = [_view_release("fw-v1.0.0", installed_at=[NOW, LATER])]
    registry = _view_registry(releases=releases)
    view = registry_mod.update_view(registry, _view_device_report(fw_version="fw-v1.0.0"), LATER)
    assert view["releases"][0]["running"] is True
    assert view["releases"][0]["installed_now_at"] == LATER


def test_update_view_usb_flashed_release_keeps_no_install_time_after_a_later_ota_elsewhere():
    """The real-hardware case: a bench build was installed over the air, then the frame was
    USB-flashed back to fw-v1.0.0. The bench row is not running; the running row must not
    borrow (or show) an install time that belongs to another release."""
    bench_install = "2026-09-29T15:27:00+00:00"
    releases = [
        _view_release("fw-v9.9.9-bench", installed_at=[bench_install], published_at=LATER, bench=True),
        _view_release("fw-v1.0.0", published_at=NOW),
    ]
    registry = _view_registry(releases=releases)
    view = registry_mod.update_view(registry, _view_device_report(fw_version="fw-v1.0.0"), LATER)
    by_version = _release_by_version(view)
    assert by_version["fw-v9.9.9-bench"]["running"] is False
    assert by_version["fw-v9.9.9-bench"]["installed_now_at"] is None
    assert by_version["fw-v9.9.9-bench"]["installed_at"] == [bench_install]
    assert by_version["fw-v1.0.0"]["running"] is True
    assert by_version["fw-v1.0.0"]["installed_now_at"] is None


def test_update_view_older_ota_install_of_running_release_is_overtaken_by_a_newer_one_elsewhere():
    releases = [
        _view_release("fw-v1.0.0", installed_at=[NOW]),
        _view_release("fw-v1.1.0", installed_at=[LATER], published_at=LATER),
    ]
    registry = _view_registry(releases=releases)
    view = registry_mod.update_view(registry, _view_device_report(fw_version="fw-v1.0.0"), LATER)
    assert _release_by_version(view)["fw-v1.0.0"]["installed_now_at"] is None


def test_update_view_rolled_back_attempt_leaves_the_running_release_its_install_time():
    """A failed or rolled-back attempt never appends to installed_at, so after a rollback
    the frame runs the old release and that release keeps its own OTA install time."""
    releases = [
        _view_release("fw-v1.0.0", installed_at=[NOW]),
        _view_release("fw-v1.1.0", published_at=LATER),
    ]
    last_outcome = {"kind": "rollback", "version": "fw-v1.1.0", "back_on": "fw-v1.0.0", "at": LATER}
    registry = _view_registry(releases=releases, last_outcome=last_outcome)
    view = registry_mod.update_view(registry, _view_device_report(fw_version="fw-v1.0.0"), LATER)
    by_version = _release_by_version(view)
    assert by_version["fw-v1.0.0"]["running"] is True
    assert by_version["fw-v1.0.0"]["installed_now_at"] == NOW
    assert by_version["fw-v1.1.0"]["installed_now_at"] is None
    assert by_version["fw-v1.1.0"]["installed_at"] == []


# --- update_view for one frame, and the policy flags ---------------------

def _two_frames_report(a_fw="fw-v1.1.0", b_fw="fw-v1.0.0", a_at=LATER, b_at=NOW, b_type=None):
    entry_b = {"fw_version": b_fw, "reported_at": b_at, "events": []}
    if b_type is not None:
        entry_b["hardware_type"] = b_type
    return {"schema": 1, "next_seq": 9, "devices": {
        "frame-a": {"fw_version": a_fw, "reported_at": a_at, "events": []},
        "frame-b": entry_b,
    }}


def _policy_registry(recommended=None, paused=None):
    releases = [_view_release("fw-v1.0.0"), _view_release("fw-v1.1.0", published_at=LATER)]
    registry = _view_registry(releases=releases)
    registry["policy"] = {
        "recommended": recommended, "paused": paused or {},
        "devices": {}, "last_result": {}, "breaker": {},
    }
    return registry


def _pointer_for(version, critical=False):
    return {
        "version": version, "sha256": "f" * 64, "set_at": NOW, "critical": critical,
        "summary": {"en": "Fixes the clock", "fr": "Corrige l'horloge"},
    }


def _pause(by="admin", reason="admin", frames=0, at=NOW):
    return {"by": by, "at": at, "reason": reason, "frames": frames, "tokens": []}


def test_update_view_without_a_device_id_keeps_the_most_recent_frame():
    view = registry_mod.update_view(_policy_registry(), _two_frames_report(), LATER)
    assert view["running_version"] == "fw-v1.1.0"
    assert view["reported_at"] == LATER


def test_update_view_for_a_frame_uses_that_frames_own_report():
    registry = _policy_registry()
    view = registry_mod.update_view(registry, _two_frames_report(), LATER, device_id="frame-b")
    assert view["running_version"] == "fw-v1.0.0"
    assert view["reported_at"] == NOW
    by_version = _release_by_version(view)
    assert by_version["fw-v1.0.0"]["running"] is True
    assert by_version["fw-v1.1.0"]["running"] is False
    assert by_version["fw-v1.1.0"]["direction"] == "newer"


def test_update_view_for_a_frame_is_unchanged_by_the_other_frames_report():
    registry = _policy_registry()
    quiet = _two_frames_report(a_fw="fw-v1.0.0", a_at=NOW)
    busy = _two_frames_report(a_fw="fw-v1.1.0", a_at=LATER)
    assert (registry_mod.update_view(registry, quiet, LATER, device_id="frame-b")
            == registry_mod.update_view(registry, busy, LATER, device_id="frame-b"))


def test_update_view_for_an_unknown_frame_has_no_running_version_and_is_available():
    view = registry_mod.update_view(_policy_registry(), _two_frames_report(), LATER, device_id="nobody")
    assert view["running_version"] is None
    assert view["reported_at"] is None
    assert view["state"] == "available"
    assert all(release["running"] is False for release in view["releases"])


def test_update_view_for_a_frame_of_another_type_reads_as_unknown():
    report = _two_frames_report(b_type=TYPE_B)
    view = registry_mod.update_view(_policy_registry(), report, LATER, device_id="frame-b")
    assert view["running_version"] is None


def test_update_view_for_a_named_frame_matches_the_default_for_a_single_frame():
    registry = _policy_registry()
    report = _view_device_report(fw_version="fw-v1.0.0")
    only = next(iter(report["devices"]))
    assert (registry_mod.update_view(registry, report, LATER)
            == registry_mod.update_view(registry, report, LATER, device_id=only))


def test_release_rows_carry_the_policy_flags():
    registry = _policy_registry(
        recommended=_pointer_for("fw-v1.1.0", critical=True),
        paused={"fw-v1.0.0": _pause(by="breaker", reason="early_failures", frames=2)})
    view = registry_mod.update_view(registry, _view_device_report(), LATER)
    by_version = _release_by_version(view)
    assert by_version["fw-v1.1.0"]["recommended"] is True
    assert by_version["fw-v1.1.0"]["critical"] is True
    assert by_version["fw-v1.1.0"]["paused"] is None
    assert by_version["fw-v1.0.0"]["recommended"] is False
    assert by_version["fw-v1.0.0"]["critical"] is False
    assert by_version["fw-v1.0.0"]["paused"] == {
        "by": "breaker", "reason": "early_failures", "frames": 2, "at": NOW}


def test_a_critical_flag_is_only_on_the_recommended_release():
    registry = _policy_registry(recommended=_pointer_for("fw-v1.1.0", critical=False))
    view = registry_mod.update_view(registry, _view_device_report(), LATER)
    assert [r["critical"] for r in view["releases"]] == [False, False]


def test_the_view_carries_the_policy_summary():
    registry = _policy_registry(
        recommended=_pointer_for("fw-v1.1.0", critical=True),
        paused={"fw-v1.1.0": _pause(), "fw-v1.0.0": _pause(by="breaker", reason="early_failures", frames=2)})
    policy = registry_mod.update_view(registry, _view_device_report(), LATER)["policy"]
    assert policy["recommended"] == {
        "version": "fw-v1.1.0", "critical": True, "set_at": NOW,
        "summary": {"en": "Fixes the clock", "fr": "Corrige l'horloge"}}
    assert [row["version"] for row in policy["paused"]] == ["fw-v1.0.0", "fw-v1.1.0"]
    assert policy["paused"][0] == {
        "version": "fw-v1.0.0", "by": "breaker", "reason": "early_failures", "frames": 2, "at": NOW}


def test_a_document_without_a_policy_has_an_empty_policy_summary():
    view = registry_mod.update_view(_view_registry(releases=[_view_release("fw-v1.0.0")]),
                                    _view_device_report(), LATER)
    assert view["policy"] == {"recommended": None, "paused": []}
    assert view["releases"][0]["recommended"] is False
    assert view["releases"][0]["paused"] is None


def test_a_malformed_policy_reads_as_no_policy():
    registry = _policy_registry()
    registry["policy"] = {"recommended": "x", "paused": ["y"]}
    view = registry_mod.update_view(registry, _view_device_report(), LATER)
    assert view["policy"] == {"recommended": None, "paused": []}


# --- additional coverage: small helpers and every tolerant-degrade branch --

def test_firmware_image_path_rejects_non_hex_or_non_string(tmp_path):
    assert registry_mod.firmware_image_path(str(tmp_path), "not-hex") is None
    assert registry_mod.firmware_image_path(str(tmp_path), 12345) is None
    assert registry_mod.firmware_image_path(str(tmp_path), "a" * 64).endswith("a" * 64 + ".bin")


def test_parse_version_rejects_non_string_and_unmatched_pattern():
    assert registry_mod.parse_version(None) is None
    assert registry_mod.parse_version(123) is None
    assert registry_mod.parse_version("not-a-version") is None
    assert registry_mod.parse_version("fw-v" + "9" * 40) is None  # over VERSION_MAX_LEN


def test_at_or_above_floor_unparsable_inputs_return_false():
    assert registry_mod.at_or_above_floor("not-a-version", registry_mod.FLOOR_VERSION) is False
    assert registry_mod.at_or_above_floor(NEXT_VERSION, "also-not-a-version") is False


def _write_registry_json(tmp_path, doc):
    import json
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)), exist_ok=True)
    with open(registry_mod.registry_path(str(tmp_path)), "w") as fh:
        json.dump(doc, fh)


def test_load_registry_filters_individually_malformed_release_fields(tmp_path):
    base = {
        "version": "fw-v9.9.9", "sha256": "a" * 64, "size": 10,
        "released_at": "2026-09-28", "published_at": NOW, "commit": "a" * 40,
        "notes": [], "bench": False, "installed_at": [],
    }
    bad_sha = dict(base, sha256="not-hex")
    bad_size = dict(base, size=0)
    missing_released_at = {k: v for k, v in base.items() if k != "released_at"}
    missing_published_at = {k: v for k, v in base.items() if k != "published_at"}
    missing_commit = {k: v for k, v in base.items() if k != "commit"}
    _write_registry_json(tmp_path, {
        "schema": 1, "floor_version": registry_mod.FLOOR_VERSION,
        "releases": [bad_sha, bad_size, missing_released_at, missing_published_at, missing_commit],
        "schedule": None, "last_outcome": None, "reconciled_seq": 0,
    })
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["releases"] == []


@pytest.mark.parametrize("override", [
    {"id": None},
    {"id": ""},
    {"version": None},
    {"sha256": "not-hex"},
    {"scheduled_at": None},
    {"state": "bogus"},
])
def test_load_registry_schedule_malformed_fields_degrade_to_none(tmp_path, override):
    schedule = dict({
        "id": "sched1", "version": NEXT_VERSION, "sha256": "a" * 64,
        "scheduled_at": NOW, "state": "scheduled", "attempts": 0,
        "failed_at": None, "last_result": None,
    }, **override)
    _write_registry_json(tmp_path, {
        "schema": 1, "floor_version": registry_mod.FLOOR_VERSION,
        "releases": [], "schedule": schedule, "last_outcome": None, "reconciled_seq": 0,
    })
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["schedule"] is None


@pytest.mark.parametrize("override", [
    {"kind": "bogus"},
    {"version": None},
    {"at": None},
])
def test_load_registry_last_outcome_malformed_fields_degrade_to_none(tmp_path, override):
    last_outcome = dict({"kind": "installed", "version": NEXT_VERSION, "back_on": None, "at": NOW}, **override)
    _write_registry_json(tmp_path, {
        "schema": 1, "floor_version": registry_mod.FLOOR_VERSION,
        "releases": [], "schedule": None, "last_outcome": last_outcome, "reconciled_seq": 0,
    })
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["last_outcome"] is None


def test_load_device_report_event_kind_and_at_validation(tmp_path):
    import json
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)), exist_ok=True)
    doc = {
        "schema": 1, "next_seq": 3,
        "devices": {"aa:bb:cc:dd:ee:ff": {
            "fw_version": RUNNING_VERSION, "reported_at": NOW,
            "events": [
                {"seq": 1, "at": NOW, "kind": "bogus-kind"},
                {"seq": 2, "at": 12345, "kind": "result"},
            ],
        }},
    }
    with open(registry_mod.device_report_path(str(tmp_path)), "w") as fh:
        json.dump(doc, fh)
    loaded = registry_mod.load_device_report(str(tmp_path))
    assert loaded["devices"]["aa:bb:cc:dd:ee:ff"]["events"] == []


def test_load_device_report_non_dict_device_entry_skipped(tmp_path):
    import json
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)), exist_ok=True)
    doc = {"schema": 1, "next_seq": 0, "devices": {"aa:bb:cc:dd:ee:ff": ["not", "a", "dict"]}}
    with open(registry_mod.device_report_path(str(tmp_path)), "w") as fh:
        json.dump(doc, fh)
    loaded = registry_mod.load_device_report(str(tmp_path))
    assert loaded["devices"] == {}


def test_load_device_report_non_dict_top_level_returns_default(tmp_path):
    os.makedirs(registry_mod.firmware_dir(str(tmp_path)), exist_ok=True)
    with open(registry_mod.device_report_path(str(tmp_path)), "w") as fh:
        fh.write("[1, 2, 3]")
    loaded = registry_mod.load_device_report(str(tmp_path))
    assert loaded == {"schema": 1, "next_seq": 0, "devices": {}}


def test_acknowledged_none_schedule_returns_false():
    assert registry_mod.acknowledged(None, _make_device_report([])) is False


def test_acknowledged_unknown_event_kind_returns_false():
    schedule = {"id": "sched1"}
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "mystery", "schedule_id": "sched1", "token": None, "version": NEXT_VERSION},
    ])
    assert registry_mod.acknowledged(schedule, device_report) is False


def test_publish_release_rejects_non_dict_manifest(tmp_path):
    image_path = _write_image(tmp_path, _image_bytes())
    with pytest.raises(ValueError, match="manifest"):
        registry_mod.publish_release(str(tmp_path), ["not", "a", "dict"], image_path)


def test_publish_release_rejects_missing_released_at(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION)
    del manifest["released_at"]
    with pytest.raises(ValueError, match="released_at"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_publish_release_rejects_bad_commit(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION, commit="too-short")
    with pytest.raises(ValueError, match="commit"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_publish_release_defaults_missing_notes_to_empty_list(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION)
    del manifest["notes"]
    outcome = registry_mod.publish_release(str(tmp_path), manifest, image_path)
    assert outcome == "added"
    doc = registry_mod.load_registry(str(tmp_path))
    assert doc["releases"][0]["notes"] == []


def test_publish_release_rejects_non_string_notes(tmp_path):
    image = _image_bytes()
    image_path = _write_image(tmp_path, image)
    manifest = _manifest_for(image, NEXT_VERSION, notes=["fine", 42])
    with pytest.raises(ValueError, match="notes"):
        registry_mod.publish_release(str(tmp_path), manifest, image_path)


def test_compute_offer_skips_events_with_other_schedule_id_or_kind():
    registry = _offer_registry(attempts=0)
    device_entry = {
        "fw_version": RUNNING_VERSION,
        "events": [
            {"seq": 1, "at": NOW, "kind": "offered", "schedule_id": "sched1", "token": None, "version": NEXT_VERSION},
            {"seq": 2, "at": NOW, "kind": "result", "schedule_id": "some-other-schedule", "token": "fail-hash", "version": NEXT_VERSION},
        ],
    }
    offer = registry_mod.compute_offer(registry, device_entry, False, "https://example.test")
    assert offer is not None  # neither event counts toward attempts


def test_compute_offer_skips_events_at_or_below_reconciled_seq():
    registry = _offer_registry(attempts=0, reconciled_seq=5)
    device_entry = {
        "fw_version": RUNNING_VERSION,
        "events": [
            {"seq": 3, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "fail-hash", "version": NEXT_VERSION},
            {"seq": 6, "at": NOW, "kind": "result", "schedule_id": "sched1", "token": "fail-hash", "version": NEXT_VERSION},
        ],
    }
    offer = registry_mod.compute_offer(registry, device_entry, False, "https://example.test")
    assert offer is not None  # only seq=6 counts (1 attempt, below MAX_ATTEMPTS)


def test_reconcile_offered_event_advances_seq_without_effect():
    registry = _schedule_doc()
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "offered", "schedule_id": "sched1", "token": None, "version": NEXT_VERSION},
    ])
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, NOW)
    assert new_registry["reconciled_seq"] == 1
    assert new_registry["schedule"]["attempts"] == 0
    assert outcomes == []


def test_reconcile_stale_schedule_id_rollback_updates_last_outcome():
    registry = _schedule_doc(attempts=0)
    device_report = _make_device_report([
        {"seq": 1, "at": NOW, "kind": "result", "schedule_id": "some-old-schedule", "token": "rollback", "version": "fw-v0.9.0"},
    ], fw_version=RUNNING_VERSION)
    new_registry, outcomes = registry_mod.reconcile(registry, device_report, NOW)
    assert new_registry["schedule"]["attempts"] == 0
    assert new_registry["last_outcome"] == {
        "kind": "rollback", "version": "fw-v0.9.0", "back_on": RUNNING_VERSION, "at": NOW,
    }
    assert outcomes == []


def test_most_recent_device_entry_skips_entries_without_reported_at():
    device_report = {
        "schema": 1, "next_seq": 2,
        "devices": {
            "no-report": {"fw_version": "fw-v0.0.1", "reported_at": None, "events": []},
            "has-report": {"fw_version": RUNNING_VERSION, "reported_at": NOW, "events": []},
        },
    }
    registry = _view_registry()
    view = registry_mod.update_view(registry, device_report, NOW)
    assert view["running_version"] == RUNNING_VERSION
    assert view["reported_at"] == NOW


# --- Per-hardware-type documents -----------------------------------------

import json as _json  # noqa: E402

from skypane_legacy_registry import (  # noqa: E402
    legacy_release, legacy_shaped_registry, write_legacy_registry,
)

LEGACY = hardware.LEGACY_KEY
TYPE_B = hardware.SIM_CLONE_KEY


@pytest.fixture
def sim_on(monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def test_registry_path_per_type(tmp_path, sim_on):
    fw = registry_mod.firmware_dir(str(tmp_path))
    assert registry_mod.registry_path(str(tmp_path)) == os.path.join(fw, "registry.json")
    assert registry_mod.registry_path(str(tmp_path), LEGACY) == os.path.join(fw, "registry.json")
    assert registry_mod.registry_path(str(tmp_path), TYPE_B) == os.path.join(fw, "registry.%s.json" % TYPE_B)


@pytest.mark.parametrize("key", ["../etc", "a/b", "..", "", "UPPER", "x" * 65, "nope", None, 3])
def test_registry_path_rejects_bad_keys_without_touching_disk(tmp_path, sim_on, key):
    with pytest.raises(ValueError, match="hardware_type"):
        registry_mod.registry_path(str(tmp_path / "state"), key)
    assert not (tmp_path / "state").exists()


def test_registry_path_rejects_simulated_key_with_gate_off(tmp_path, monkeypatch):
    monkeypatch.delenv(hardware.SIM_ENV_VAR, raising=False)
    with pytest.raises(ValueError, match="hardware_type"):
        registry_mod.registry_path(str(tmp_path), TYPE_B)


def test_build_number_orders_and_rejects_bench():
    assert registry_mod.build_number("fw-v1.2.3") == 1 * 10**8 + 2 * 10**4 + 3
    tags = ["fw-v0.9.9", "fw-v1.0.0", "fw-v1.0.1", "fw-v1.1.0", "fw-v2.0.0", "fw-v9999.9999.9999"]
    builds = [registry_mod.build_number(t) for t in tags]
    assert builds == sorted(builds) and len(set(builds)) == len(builds)
    with pytest.raises(ValueError):
        registry_mod.build_number("fw-v1.0.0-bench1")


def test_old_shape_entries_get_type_and_build_at_read_time(tmp_path):
    original = write_legacy_registry(str(tmp_path))
    doc = registry_mod.load_registry(str(tmp_path))
    assert {r["hardware_type"] for r in doc["releases"]} == {LEGACY}
    assert [r["build"] for r in doc["releases"]] == [
        registry_mod.build_number(v) for v in ("fw-v1.0.0", "fw-v1.0.1", "fw-v1.0.2")]
    assert _read(registry_mod.registry_path(str(tmp_path))) == original
    assert not os.path.exists(registry_mod.registry_path(str(tmp_path)) + ".pre-fleet")


def test_legacy_shaped_document_still_drives_offer_view_schedule(tmp_path):
    write_legacy_registry(str(tmp_path))
    assert registry_mod.schedule_release(str(tmp_path), "fw-v1.0.2", "fw-v1.0.0", now=NOW) == "scheduled"
    doc = registry_mod.load_registry(str(tmp_path))
    offer = registry_mod.compute_offer(doc, {"fw_version": "fw-v1.0.0"}, False, "https://x")
    assert offer["version"] == "fw-v1.0.2"
    view = registry_mod.update_view(doc, {"devices": {}}, NOW)
    assert view["state"] == "scheduled" and view["target_version"] == "fw-v1.0.2"
    for release in _json.loads(_read(registry_mod.registry_path(str(tmp_path))))["releases"]:
        assert "hardware_type" not in release and "build" not in release


def test_pre_fleet_copy_made_once_with_original_bytes(tmp_path):
    original = write_legacy_registry(str(tmp_path))
    path = registry_mod.registry_path(str(tmp_path))
    assert registry_mod.schedule_release(str(tmp_path), "fw-v1.0.1", "fw-v1.0.0", now=NOW) == "scheduled"
    assert _read(path + ".pre-fleet") == original
    assert _read(path) != original
    assert registry_mod.cancel_schedule(str(tmp_path)) == "cancelled"
    assert _read(path + ".pre-fleet") == original


def test_no_pre_fleet_copy_without_existing_registry_or_for_other_types(tmp_path, sim_on):
    _publish(tmp_path)
    path = registry_mod.registry_path(str(tmp_path))
    assert not os.path.exists(path + ".pre-fleet")
    other = tmp_path / "other"
    img = _image_bytes(NEXT_VERSION)
    image_path = _write_image(tmp_path, img, "b.bin")
    registry_mod.publish_release(str(other), _manifest_for(img, NEXT_VERSION, hardware_type=TYPE_B), image_path,
                                 now=NOW, hardware_type=TYPE_B)
    assert not os.path.exists(registry_mod.registry_path(str(other)) + ".pre-fleet")
    assert not os.path.exists(registry_mod.registry_path(str(other)))


def _publish_b(tmp_path, version=NEXT_VERSION):
    img = _image_bytes(version)
    image_path = _write_image(tmp_path, img, "b-%s.bin" % version)
    return registry_mod.publish_release(
        str(tmp_path), _manifest_for(img, version, hardware_type=TYPE_B), image_path, now=NOW,
        hardware_type=TYPE_B)


def test_types_have_independent_documents_and_schedules(tmp_path, sim_on):
    _publish(tmp_path, "fw-v1.1.0")
    _publish(tmp_path, "fw-v1.2.0")
    _publish_b(tmp_path, "fw-v1.1.0")
    _publish_b(tmp_path, "fw-v1.3.0")
    legacy_path = registry_mod.registry_path(str(tmp_path))
    assert registry_mod.schedule_release(str(tmp_path), "fw-v1.1.0", "fw-v1.0.0", now=NOW) == "scheduled"
    legacy_bytes = _read(legacy_path)

    assert registry_mod.schedule_release(
        str(tmp_path), "fw-v1.3.0", "fw-v1.0.0", now=NOW, hardware_type=TYPE_B) == "scheduled"
    assert _read(legacy_path) == legacy_bytes
    b_doc = registry_mod.load_registry(str(tmp_path), TYPE_B)
    assert b_doc["hardware_type"] == TYPE_B
    assert {r["version"] for r in b_doc["releases"]} == {"fw-v1.1.0", "fw-v1.3.0"}
    assert {r["hardware_type"] for r in b_doc["releases"]} == {TYPE_B}
    assert registry_mod.load_registry(str(tmp_path))["schedule"]["version"] == "fw-v1.1.0"
    assert registry_mod.schedule_release(str(tmp_path), "fw-v1.3.0", "fw-v1.0.0", now=NOW) == "unknown"

    assert registry_mod.cancel_schedule(str(tmp_path), hardware_type=TYPE_B) == "cancelled"
    assert registry_mod.load_registry(str(tmp_path))["schedule"] is not None
    assert registry_mod.load_registry(str(tmp_path), TYPE_B)["schedule"] is None


def test_legacy_load_save_round_trip_leaves_other_type_untouched(tmp_path, sim_on):
    _publish_b(tmp_path)
    b_path = registry_mod.registry_path(str(tmp_path), TYPE_B)
    before = _read(b_path)
    write_legacy_registry(str(tmp_path))
    assert registry_mod.schedule_release(str(tmp_path), "fw-v1.0.1", "fw-v1.0.0", now=NOW) == "scheduled"
    assert _read(b_path) == before


# --- Type-scoped reconcile and view --------------------------------------

def _doc(hardware_type, version="fw-v1.1.0", schedule_id="sid"):
    doc = legacy_shaped_registry([legacy_release(version)])
    doc["releases"][0]["hardware_type"] = hardware_type
    doc["schedule"] = {
        "id": schedule_id, "version": version, "sha256": doc["releases"][0]["sha256"],
        "scheduled_at": NOW, "state": "scheduled", "attempts": 0,
        "failed_at": None, "last_result": None,
    }
    if hardware_type != LEGACY:
        doc["hardware_type"] = hardware_type
    return doc


def _report(**devices):
    return {"schema": 1, "next_seq": 99, "devices": devices}


def _device(seq, token, version, hardware_type=None, schedule_id="sid", reported_at=NOW):
    entry = {
        "fw_version": version, "reported_at": reported_at,
        "events": [{"seq": seq, "at": NOW, "kind": "result", "schedule_id": schedule_id,
                    "token": token, "version": version}],
    }
    if hardware_type is not None:
        entry["hardware_type"] = hardware_type
    return entry


def test_device_entry_type_stamp_kept_or_dropped(tmp_path):
    report = registry_mod._normalise_device_report(_report(
        a=_device(1, "installed", "fw-v1.1.0", hardware_type=registry_mod.UNRESOLVED_TYPE),
        b=_device(2, "installed", "fw-v1.1.0", hardware_type="bogus"),
        c=_device(3, "installed", "fw-v1.1.0", hardware_type=TYPE_B),
        d=_device(4, "installed", "fw-v1.1.0")))
    devices = report["devices"]
    assert devices["a"]["hardware_type"] == registry_mod.UNRESOLVED_TYPE
    assert "hardware_type" not in devices["b"]
    assert devices["c"]["hardware_type"] == TYPE_B
    assert registry_mod._entry_type(devices["a"]) == registry_mod.UNRESOLVED_TYPE
    assert registry_mod._entry_type(devices["b"]) == LEGACY
    assert not hardware.is_known(registry_mod.UNRESOLVED_TYPE)


def test_unresolved_entry_never_closes_or_shows_in_any_type(sim_on):
    report = _report(x=_device(5, "installed", "fw-v1.1.0", hardware_type=registry_mod.UNRESOLVED_TYPE))
    for hardware_type in (LEGACY, TYPE_B):
        doc = _doc(hardware_type)
        new_doc, outcomes = registry_mod.reconcile(doc, report, LATER)
        assert outcomes == [] and new_doc["schedule"]["state"] == "scheduled"
        assert registry_mod.update_view(doc, report, LATER)["running_version"] is None


def test_foreign_type_event_never_closes_other_schedule(sim_on):
    legacy_doc = _doc(LEGACY)
    report = _report(b=_device(7, "installed", "fw-v1.1.0", hardware_type=TYPE_B))
    new_doc, outcomes = registry_mod.reconcile(legacy_doc, report, LATER)
    assert outcomes == []
    assert new_doc["schedule"] is not None
    assert new_doc["last_outcome"] is None and new_doc["reconciled_seq"] == 0
    b_doc, b_outcomes = registry_mod.reconcile(_doc(TYPE_B), report, LATER)
    assert b_outcomes == [("installed", "fw-v1.1.0", None)] and b_doc["schedule"] is None


def test_untyped_entry_counts_as_legacy(sim_on):
    report = _report(old=_device(3, "installed", "fw-v1.1.0"))
    _, outcomes = registry_mod.reconcile(_doc(LEGACY), report, LATER)
    assert outcomes == [("installed", "fw-v1.1.0", None)]
    _, b_outcomes = registry_mod.reconcile(_doc(TYPE_B), report, LATER)
    assert b_outcomes == []


def test_update_view_uses_only_own_type_devices(sim_on):
    report = _report(
        legacy=_device(1, "trial", "fw-v1.0.0", reported_at="2026-09-28T12:00:00+00:00"),
        other=_device(2, "trial", "fw-v1.5.0", hardware_type=TYPE_B, reported_at="2026-09-28T13:00:00+00:00"))
    assert registry_mod.update_view(_doc(LEGACY), report, LATER)["running_version"] == "fw-v1.0.0"
    assert registry_mod.update_view(_doc(TYPE_B), report, LATER)["running_version"] == "fw-v1.5.0"


def test_relevant_types(tmp_path, sim_on, monkeypatch):
    assert registry_mod.relevant_types(str(tmp_path), _report()) == []
    _publish(tmp_path)
    assert registry_mod.relevant_types(str(tmp_path), _report()) == [LEGACY]
    assert registry_mod.relevant_types(
        str(tmp_path), _report(b=_device(1, "trial", "fw-v1.0.0", hardware_type=TYPE_B))) == [LEGACY, TYPE_B]
    monkeypatch.delenv(hardware.SIM_ENV_VAR)
    assert registry_mod.relevant_types(
        str(tmp_path), _report(b=_device(1, "trial", "fw-v1.0.0", hardware_type=TYPE_B))) == [LEGACY]


# --- publish validation, grandfather rule and build gate -------------------

LEGACY_TARGET = hardware.get_profile(hardware.LEGACY_KEY).firmware


def _try_publish(tmp_path, image, version=NEXT_VERSION, bench=False,
                 hardware_type=hardware.LEGACY_KEY, allow_foreign_key=False, **overrides):
    manifest = _manifest_for(image, version, hardware_type=hardware_type, **overrides)
    image_path = _write_image(tmp_path, image, name="try-%s.bin" % hashlib.sha256(image).hexdigest()[:8])
    return registry_mod.publish_release(
        str(tmp_path), manifest, image_path, bench=bench, now=NOW, hardware_type=hardware_type,
        allow_foreign_key=allow_foreign_key)


def _nothing_written(tmp_path):
    fw_dir = registry_mod.firmware_dir(str(tmp_path))
    return not os.path.isdir(fw_dir) or [
        n for n in os.listdir(fw_dir) if n.endswith(".bin") or (n.startswith("registry") and n.endswith(".json"))
    ] == []


@pytest.mark.parametrize("kwargs, field", [
    ({"chip_id": 0x0005}, "chip"),
    ({"project_name": "other"}, "project_name"),
    ({"signed": False}, "signature"),
    ({"corrupt": "digest"}, "image"),
])
def test_publish_rejects_wrong_image_before_writing(tmp_path, kwargs, field):
    image = build_image(NEXT_VERSION, **kwargs)
    with pytest.raises(ValueError, match=field):
        _try_publish(tmp_path, image)
    assert _nothing_written(tmp_path)


def test_publish_rejects_descriptor_version_differing_from_manifest(tmp_path):
    image = build_image("fw-v1.2.0")
    with pytest.raises(ValueError, match="version"):
        _try_publish(tmp_path, image, version=NEXT_VERSION)
    assert _nothing_written(tmp_path)


def test_legacy_size_bound_is_unchanged(tmp_path):
    assert LEGACY_TARGET.max_app_bytes == 0x250000 == registry_mod.MAX_IMAGE_BYTES
    exact = build_image(NEXT_VERSION, size=0x250000)
    assert len(exact) == 0x250000
    assert _try_publish(tmp_path, exact) == "added"
    over = build_image("fw-v1.2.0", size=0x250001)
    with pytest.raises(ValueError, match="size"):
        _try_publish(tmp_path, over, version="fw-v1.2.0")


def _committed_modulus():
    return firmware_image.load_public_key_modulus(
        os.path.join(os.path.dirname(__file__), "..", "..", hardware.COMMITTED_SIGNING_PUBKEY))


def test_signing_policy_is_strict_for_every_type(sim_on):
    expected = (True, _committed_modulus())
    for key in hardware.available_types():
        assert registry_mod._signing_policy(key) == expected


def test_legacy_round_trip_is_unchanged_under_the_committed_key(tmp_path):
    image = build_image(NEXT_VERSION)
    assert _try_publish(tmp_path, image) == "added"
    release = registry_mod.load_registry(str(tmp_path))["releases"][0]
    assert release["sha256"] == hashlib.sha256(image).hexdigest()


@pytest.mark.parametrize("key", [
    hardware.LEGACY_KEY, hardware.SIM_CLONE_KEY, hardware.SIM_LANDSCAPE_KEY])
def test_publish_refuses_an_image_signed_shape_with_another_key_for_any_type(
        tmp_path, sim_on, key):
    image = build_image(NEXT_VERSION, modulus=other_modulus())
    with pytest.raises(ValueError, match="signature: key mismatch"):
        _try_publish(tmp_path, image, hardware_type=key)
    assert _nothing_written(tmp_path)


def test_foreign_key_is_allowed_only_for_a_bench_publish(tmp_path):
    image = build_image(NEXT_VERSION, modulus=other_modulus())
    with pytest.raises(ValueError, match="allow_foreign_key"):
        _try_publish(tmp_path, image, allow_foreign_key=True)
    bench_version = NEXT_VERSION + "-wrongkey"
    bench_image = build_image(bench_version, modulus=other_modulus())
    assert _try_publish(
        tmp_path, bench_image, version=bench_version, bench=True,
        allow_foreign_key=True) == "added"


def test_unreadable_committed_key_fails_closed(tmp_path, monkeypatch):
    target = dataclasses.replace(
        hardware.get_profile(hardware.LEGACY_KEY).firmware,
        signing_pubkey="firmware/signing/does-not-exist.pem")
    profile = dataclasses.replace(hardware.REGISTRY[hardware.LEGACY_KEY], firmware=target)
    monkeypatch.setattr(
        hardware, "REGISTRY",
        {**hardware.REGISTRY, hardware.LEGACY_KEY: profile})
    with pytest.raises(ValueError, match="public_key"):
        _try_publish(tmp_path, build_image(NEXT_VERSION))
    assert _nothing_written(tmp_path)


def test_publish_stores_declared_type_and_derived_build(tmp_path):
    assert _try_publish(tmp_path, build_image(NEXT_VERSION)) == "added"
    release = registry_mod.load_registry(str(tmp_path))["releases"][0]
    assert release["hardware_type"] == hardware.LEGACY_KEY
    assert release["build"] == registry_mod.build_number(NEXT_VERSION)


def test_publish_rejects_unknown_type_and_manifest_type_mismatch(tmp_path, monkeypatch):
    monkeypatch.delenv(hardware.SIM_ENV_VAR, raising=False)
    image = build_image(NEXT_VERSION)
    with pytest.raises(ValueError, match="hardware_type"):
        _try_publish(tmp_path, image, hardware_type=hardware.SIM_CLONE_KEY)
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    image_path = _write_image(tmp_path, image)
    with pytest.raises(ValueError, match="hardware_type"):
        registry_mod.publish_release(
            str(tmp_path), _manifest_for(image, NEXT_VERSION, hardware_type=hardware.LEGACY_KEY),
            image_path, hardware_type=hardware.SIM_CLONE_KEY)
    assert _nothing_written(tmp_path)


def test_reimport_of_registered_release_skips_image_validation(tmp_path):
    image = build_image(NEXT_VERSION)
    assert _try_publish(tmp_path, image) == "added"
    stored = registry_mod.firmware_image_path(str(tmp_path), hashlib.sha256(image).hexdigest())
    with open(stored, "wb") as fh:
        fh.write(b"junk")
    assert _try_publish(tmp_path, image) == "exists"
    with open(stored, "rb") as fh:
        assert fh.read() == b"junk"


def test_same_version_different_sha_is_refused(tmp_path):
    assert _try_publish(tmp_path, build_image(NEXT_VERSION)) == "added"
    other = build_image(NEXT_VERSION, size=9000)
    with pytest.raises(ValueError, match="already registered"):
        _try_publish(tmp_path, other)


def test_missing_hardware_type_is_grandfathered_up_to_the_pinned_tag(tmp_path):
    assert registry_mod.GRANDFATHERED_MAX_TAG == "fw-v1.0.2"
    old = build_image("fw-v1.0.2")
    manifest_old = _manifest_for(old, "fw-v1.0.2")
    manifest_old.pop("hardware_type")
    assert registry_mod.publish_release(
        str(tmp_path), manifest_old, _write_image(tmp_path, old, "old.bin"), now=NOW) == "added"
    newer = build_image("fw-v1.0.3")
    manifest = _manifest_for(newer, "fw-v1.0.3")
    manifest.pop("hardware_type")
    with pytest.raises(ValueError, match="must declare hardware_type"):
        registry_mod.publish_release(str(tmp_path), manifest, _write_image(tmp_path, newer), now=NOW)


def test_missing_hardware_type_is_never_accepted_for_another_type(tmp_path, sim_on):
    image = build_image("fw-v1.0.1")
    manifest = _manifest_for(image, "fw-v1.0.1")
    manifest.pop("hardware_type")
    with pytest.raises(ValueError, match="hardware_type"):
        registry_mod.publish_release(
            str(tmp_path), manifest, _write_image(tmp_path, image), now=NOW,
            hardware_type=TYPE_B)


def test_manifest_build_must_match_the_descriptor_build(tmp_path):
    image = build_image(NEXT_VERSION)
    good = registry_mod.build_number(NEXT_VERSION)
    with pytest.raises(ValueError, match="build"):
        _try_publish(tmp_path, image, build=good + 1)
    assert _try_publish(tmp_path, image, build=good) == "added"


def test_build_gate_refuses_lower_build_with_new_sha(tmp_path):
    _try_publish(tmp_path, build_image("fw-v1.0.1"), version="fw-v1.0.1")
    _try_publish(tmp_path, build_image("fw-v1.0.2"), version="fw-v1.0.2")
    with pytest.raises(ValueError, match="build"):
        _try_publish(tmp_path, build_image("fw-v1.0.0"), version="fw-v1.0.0")
    assert [r["version"] for r in registry_mod.load_registry(str(tmp_path))["releases"]] == [
        "fw-v1.0.1", "fw-v1.0.2"]


def test_build_gate_orders_numerically(tmp_path):
    _try_publish(tmp_path, build_image("fw-v1.2.0"), version="fw-v1.2.0")
    assert _try_publish(tmp_path, build_image("fw-v1.10.0"), version="fw-v1.10.0") == "added"
    with pytest.raises(ValueError, match="build"):
        _try_publish(tmp_path, build_image("fw-v1.3.0"), version="fw-v1.3.0")


def test_bench_versions_skip_the_gate_and_are_not_current(tmp_path):
    _try_publish(tmp_path, build_image("fw-v1.2.0"), version="fw-v1.2.0")
    assert _try_publish(tmp_path, build_image("fw-v1.0.1-bench1"),
                        version="fw-v1.0.1-bench1", bench=True) == "added"
    _try_publish(tmp_path, build_image("fw-v9.0.0-bench1"), version="fw-v9.0.0-bench1", bench=True)
    assert _try_publish(tmp_path, build_image("fw-v1.3.0"), version="fw-v1.3.0") == "added"


def test_build_gate_is_per_type(tmp_path, sim_on):
    _try_publish(tmp_path, build_image("fw-v2.0.0"), version="fw-v2.0.0")
    assert _publish_b(tmp_path, "fw-v1.0.0") == "added"


def test_voluntary_rollback_by_schedule_survives_the_publish_gate(tmp_path):
    _try_publish(tmp_path, build_image("fw-v1.1.0"), version="fw-v1.1.0")
    _try_publish(tmp_path, build_image("fw-v1.2.0"), version="fw-v1.2.0")
    with pytest.raises(ValueError, match="build"):
        _try_publish(tmp_path, build_image("fw-v1.0.5"), version="fw-v1.0.5")
    assert registry_mod.schedule_release(str(tmp_path), "fw-v1.1.0", "fw-v1.2.0", now=NOW) == "scheduled"
