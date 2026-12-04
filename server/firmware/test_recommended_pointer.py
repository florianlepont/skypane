# SPDX-License-Identifier: AGPL-3.0-only
"""set_recommended and the recommended-release pointer stored in a type
document: what is refused, what is stored, what a malformed file reads as,
and that a document without a pointer keeps its bytes.
"""
import hashlib
import json
import os

import pytest

from server import hardware
from server.firmware import registry as registry_mod
from skypane_fw_image import build_image
from skypane_legacy_registry import write_legacy_registry

NOW = "2026-12-01T12:00:00+00:00"


def _publish(state_dir, version, bench=False):
    image = build_image(version)
    path = os.path.join(state_dir, version + ".bin")
    with open(path, "wb") as fh:
        fh.write(image)
    sha = hashlib.sha256(image).hexdigest()
    manifest = {
        "version": version, "sha256": sha, "size": len(image),
        "released_at": "2026-12-01", "commit": "a" * 40, "notes": [],
        "hardware_type": hardware.LEGACY_KEY,
    }
    registry_mod.publish_release(state_dir, manifest, path, bench=bench, now=NOW)
    return sha, len(image)


def _registry_bytes(state_dir):
    with open(registry_mod.registry_path(state_dir), "rb") as fh:
        return fh.read()


def test_set_recommended_stores_the_pointer(tmp_path):
    state_dir = str(tmp_path)
    sha, _ = _publish(state_dir, "fw-v1.1.0")
    outcome = registry_mod.set_recommended(
        state_dir, "fw-v1.1.0", now=NOW, summary_en="Better charging", summary_fr="Meilleure charge")
    assert outcome == "recommended"
    assert registry_mod.load_registry(state_dir)["policy"]["recommended"] == {
        "version": "fw-v1.1.0", "sha256": sha, "set_at": NOW, "critical": False,
        "summary": {"en": "Better charging", "fr": "Meilleure charge"},
    }


def test_summaries_are_cut_to_three_hundred_characters(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    registry_mod.set_recommended(
        state_dir, "fw-v1.1.0", now=NOW, summary_en="e" * 500, summary_fr="f" * 301)
    summary = registry_mod.load_registry(state_dir)["policy"]["recommended"]["summary"]
    assert summary == {"en": "e" * 300, "fr": "f" * 300}


def test_the_pointer_survives_other_registry_writes(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW)
    _publish(state_dir, "fw-v1.2.0")
    registry_mod.schedule_release(state_dir, "fw-v1.2.0", None, now=NOW)
    registry_mod.cancel_schedule(state_dir)
    assert registry_mod.load_registry(state_dir)["policy"]["recommended"]["version"] == "fw-v1.1.0"


def test_an_unknown_version_is_refused_and_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    before = _registry_bytes(state_dir)
    assert registry_mod.set_recommended(state_dir, "fw-v1.9.0", now=NOW) == "unknown"
    assert _registry_bytes(state_dir) == before


def test_a_release_of_another_types_document_is_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    assert registry_mod.set_recommended(
        state_dir, "fw-v1.1.0", now=NOW, hardware_type=hardware.SIM_CLONE_KEY) == "unknown"


def test_a_bench_release_is_refused_and_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0-bench1", bench=True)
    before = _registry_bytes(state_dir)
    assert registry_mod.set_recommended(state_dir, "fw-v1.1.0-bench1", now=NOW) == "bench"
    assert _registry_bytes(state_dir) == before


def test_a_release_below_the_floor_is_refused_and_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    write_legacy_registry(state_dir, releases=["fw-v1.0.0", "fw-v1.0.1"])
    with open(registry_mod.registry_path(state_dir)) as fh:
        document = json.load(fh)
    document["floor_version"] = "fw-v1.0.1"
    with open(registry_mod.registry_path(state_dir), "w") as fh:
        json.dump(document, fh, indent=1, sort_keys=True)
    before = _registry_bytes(state_dir)
    assert registry_mod.set_recommended(state_dir, "fw-v1.0.0", now=NOW) == "below_floor"
    assert _registry_bytes(state_dir) == before


def test_a_missing_image_file_is_refused_and_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    sha, _ = _publish(state_dir, "fw-v1.1.0")
    os.remove(registry_mod.firmware_image_path(state_dir, sha))
    before = _registry_bytes(state_dir)
    assert registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW) == "image_missing"
    assert _registry_bytes(state_dir) == before


def test_an_image_file_of_another_size_is_refused_and_changes_nothing(tmp_path):
    state_dir = str(tmp_path)
    sha, size = _publish(state_dir, "fw-v1.1.0")
    with open(registry_mod.firmware_image_path(state_dir, sha), "wb") as fh:
        fh.write(b"x" * (size - 1))
    before = _registry_bytes(state_dir)
    assert registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW) == "image_missing"
    assert _registry_bytes(state_dir) == before


# --- Malformed stored pointers ----------------------------------------------------

def _stored_pointer(state_dir, pointer):
    """Write the legacy-shaped registry with `pointer` in its policy."""
    write_legacy_registry(state_dir)
    path = registry_mod.registry_path(state_dir)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"] = {"recommended": pointer}
    with open(path, "w") as fh:
        json.dump(document, fh)


def _good_pointer():
    return {
        "version": "fw-v1.0.1", "sha256": "b" * 64, "set_at": NOW,
        "critical": True, "summary": {"en": "a", "fr": "b"},
    }


@pytest.mark.parametrize("change", [
    {"version": "latest"}, {"version": 5}, {"version": "fw-v1.0.1" + "x" * 40},
    {"sha256": "B" * 64}, {"sha256": "b" * 63}, {"sha256": None},
    {"set_at": 12},
])
def test_a_malformed_stored_pointer_loads_as_no_pointer(tmp_path, change):
    state_dir = str(tmp_path)
    _stored_pointer(state_dir, dict(_good_pointer(), **change))
    assert registry_mod.load_registry(state_dir)["policy"]["recommended"] is None


@pytest.mark.parametrize("pointer", ["fw-v1.0.1", 7, [], None])
def test_a_pointer_of_the_wrong_type_loads_as_no_pointer(tmp_path, pointer):
    state_dir = str(tmp_path)
    _stored_pointer(state_dir, pointer)
    assert registry_mod.load_registry(state_dir)["policy"]["recommended"] is None


def test_a_policy_of_the_wrong_type_loads_as_the_empty_policy(tmp_path):
    state_dir = str(tmp_path)
    write_legacy_registry(state_dir)
    path = registry_mod.registry_path(state_dir)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"] = "recommended"
    with open(path, "w") as fh:
        json.dump(document, fh)
    assert registry_mod.load_registry(state_dir)["policy"] == registry_mod._default_policy()


def test_a_wrong_typed_critical_flag_and_summary_read_as_defaults(tmp_path):
    state_dir = str(tmp_path)
    _stored_pointer(state_dir, dict(_good_pointer(), critical="yes", summary={"en": 3}))
    pointer = registry_mod.load_registry(state_dir)["policy"]["recommended"]
    assert pointer["critical"] is False
    assert pointer["summary"] == {"en": "", "fr": ""}


def test_a_wellformed_pointer_is_read_back(tmp_path):
    state_dir = str(tmp_path)
    _stored_pointer(state_dir, _good_pointer())
    assert registry_mod.load_registry(state_dir)["policy"]["recommended"] == _good_pointer()


# --- Expand-only: an empty policy never reaches the disk ----------------------------

def test_a_legacy_document_keeps_its_bytes_through_a_load_and_a_write(tmp_path):
    state_dir = str(tmp_path)
    original = write_legacy_registry(state_dir)
    registry_mod.load_registry(state_dir)
    assert _registry_bytes(state_dir) == original
    assert registry_mod.schedule_release(state_dir, "fw-v1.0.1", "fw-v1.0.0", now=NOW) == "scheduled"
    assert registry_mod.cancel_schedule(state_dir) == "cancelled"
    assert _registry_bytes(state_dir) == original


def test_a_recorded_pointer_is_written_and_a_cleared_one_is_not(tmp_path):
    state_dir = str(tmp_path)
    _publish(state_dir, "fw-v1.1.0")
    registry_mod.set_recommended(state_dir, "fw-v1.1.0", now=NOW)
    assert "policy" in json.loads(_registry_bytes(state_dir))
    document = registry_mod.load_registry(state_dir)
    document["policy"] = registry_mod._default_policy()
    registry_mod._save_registry(state_dir, document)
    assert "policy" not in json.loads(_registry_bytes(state_dir))
