#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for server/hardware.py: the legacy profile is pinned to the shared
constants, simulated types are env-gated, and production config never
enables them."""
import dataclasses
import glob
import os

import pytest

from skypane_test_support import REPO_ROOT

import server.device_policy as device_policy
import server.hardware as hardware
import server.panel_format as panel_format

SIM_ON = {hardware.SIM_ENV_VAR: "1"}


def test_available_types_without_gate_is_legacy_only() -> None:
    assert hardware.available_types({}) == (hardware.LEGACY_KEY,)


def test_available_types_with_gate_adds_both_sim_types() -> None:
    keys = hardware.available_types(SIM_ON)
    assert hardware.EVALUATION_KEY in keys
    assert hardware.LEGACY_KEY in keys
    assert hardware.SIM_CLONE_KEY in keys
    assert hardware.SIM_LANDSCAPE_KEY in keys


@pytest.mark.parametrize("value", ["0", "true", "", "yes", "11"])
def test_other_gate_values_leave_sim_types_out(value: str) -> None:
    keys = hardware.available_types({hardware.SIM_ENV_VAR: value})
    assert all(not hardware.REGISTRY[k].simulated for k in keys)
    assert hardware.EVALUATION_KEY not in keys


SECOND_ON = {hardware.SECOND_ENV_VAR: "1"}


def test_second_switch_exposes_only_the_real_gated_type() -> None:
    keys = hardware.available_types(SECOND_ON)
    assert keys == (hardware.LEGACY_KEY, hardware.EVALUATION_KEY)
    assert not any(k.startswith("sim-") for k in keys)
    assert hardware.get_profile(hardware.EVALUATION_KEY, SECOND_ON).key == hardware.EVALUATION_KEY
    for key in (hardware.SIM_CLONE_KEY, hardware.SIM_LANDSCAPE_KEY):
        with pytest.raises(hardware.UnknownHardwareType):
            hardware.get_profile(key, SECOND_ON)


def test_both_switches_change_nothing_beyond_sim() -> None:
    both = {**SIM_ON, **SECOND_ON}
    assert hardware.available_types(both) == hardware.available_types(SIM_ON)
    assert set(hardware.available_types(both)) == set(hardware.REGISTRY)


@pytest.mark.parametrize("value", ["0", "true", "", "11", " 1"])
def test_other_second_switch_values_leave_it_hidden(value: str) -> None:
    keys = hardware.available_types({hardware.SECOND_ENV_VAR: value})
    assert keys == (hardware.LEGACY_KEY,)


def test_second_type_stays_gated_in_the_profile() -> None:
    assert hardware.REGISTRY[hardware.EVALUATION_KEY].gated is True


def test_gate_is_read_at_call_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(hardware.SIM_ENV_VAR, raising=False)
    assert hardware.SIM_CLONE_KEY not in hardware.available_types()
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    assert hardware.SIM_CLONE_KEY in hardware.available_types()


def test_legacy_profile_matches_shared_constants() -> None:
    p = hardware.get_profile(hardware.LEGACY_KEY, {})
    assert (p.width, p.height) == (panel_format.WIDTH, panel_format.HEIGHT)
    assert p.firmware.max_image_bytes == panel_format.IMAGE_BYTES
    assert p.palette == tuple(panel_format.PALETTE_RGB)
    assert p.battery.curve == device_policy.BATTERY_DISCHARGE_CURVE
    assert p.battery.low_mv == device_policy.BATTERY_LOW_THRESHOLD_MV
    assert p.battery.low_clear_mv == device_policy.BATTERY_LOW_CLEAR_MV
    assert p.battery.critical_mv == device_policy.BATTERY_CRITICAL_MV
    assert p.battery.critical_recover_mv == device_policy.BATTERY_CRITICAL_RECOVER_MV
    assert p.firmware.idf_target == "esp32s3"
    assert p.firmware.project_name == "skypane"
    assert not p.simulated


def test_sim_types_unavailable_without_gate() -> None:
    for key in (hardware.SIM_CLONE_KEY, hardware.SIM_LANDSCAPE_KEY):
        with pytest.raises(hardware.UnknownHardwareType):
            hardware.get_profile(key, {})


def test_unknown_key_raises_value_error() -> None:
    with pytest.raises(ValueError):
        hardware.get_profile("nonsense", SIM_ON)
    assert issubclass(hardware.UnknownHardwareType, ValueError)


def test_clone_shares_legacy_geometry() -> None:
    legacy = hardware.get_profile(hardware.LEGACY_KEY, {})
    clone = hardware.get_profile(hardware.SIM_CLONE_KEY, SIM_ON)
    assert clone.simulated
    assert (clone.width, clone.height) == (legacy.width, legacy.height)
    assert clone.palette == legacy.palette
    assert clone.image_format == legacy.image_format


def test_landscape_profile() -> None:
    p = hardware.get_profile(hardware.SIM_LANDSCAPE_KEY, SIM_ON)
    assert (p.width, p.height) == (800, 480)
    assert p.firmware.max_image_bytes == 192000
    assert p.simulated


def test_is_known_ignores_gate() -> None:
    assert hardware.is_known(hardware.SIM_CLONE_KEY)
    assert hardware.is_known(hardware.LEGACY_KEY)
    assert not hardware.is_known("nonsense")


def test_profiles_and_registry_are_immutable() -> None:
    p = hardware.REGISTRY[hardware.LEGACY_KEY]
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.width = 1  # type: ignore[misc]
    with pytest.raises(TypeError):
        hardware.REGISTRY["x"] = p  # type: ignore[index]


def _env_example_assignments() -> dict[str, str]:
    out: dict[str, str] = {}
    path = os.path.join(REPO_ROOT, "deploy", "skypane.env.example")
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            out[k.strip()] = v.strip()
    return out


def _unit_environment_keys() -> set[str]:
    keys: set[str] = set()
    for path in glob.glob(os.path.join(REPO_ROOT, "deploy", "*.service")):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("Environment="):
                    for token in line[len("Environment="):].split():
                        keys.add(token.strip('"').partition("=")[0])
                elif line.startswith("EnvironmentFile="):
                    keys.add("FILE:" + line.partition("=")[2])
    return keys


def test_production_config_never_enables_second_type() -> None:
    # The second type must stay closed in every committed file; it is lifted only by a hand edit of the production env file after the owner's written confirmation. An owner who decides to commit the switch changes this test deliberately.
    env = _env_example_assignments()
    assert hardware.SECOND_ENV_VAR not in env
    assert hardware.SECOND_ENV_VAR not in _unit_environment_keys()
    for path in glob.glob(os.path.join(REPO_ROOT, "deploy", "*.service")):
        with open(path, encoding="utf-8") as f:
            assert hardware.SECOND_ENV_VAR not in f.read()
    assert hardware.available_types(env) == (hardware.LEGACY_KEY,)


def test_production_config_never_enables_sim_types() -> None:
    env = _env_example_assignments()
    assert hardware.SIM_ENV_VAR not in env
    assert hardware.SIM_ENV_VAR not in _unit_environment_keys()
    for environ in ({}, env):
        keys = hardware.available_types(environ)
        assert all(not hardware.REGISTRY[k].simulated for k in keys)
        assert hardware.EVALUATION_KEY not in keys


def test_firmware_bound_is_separate_from_display_bound() -> None:
    from skypane_fw_image import build_image

    import server.firmware.image as firmware_image

    for key in (hardware.LEGACY_KEY, hardware.SIM_CLONE_KEY, hardware.SIM_LANDSCAPE_KEY,
                hardware.EVALUATION_KEY):
        assert hardware.REGISTRY[key].firmware.max_app_bytes == 0x250000
    assert hardware.REGISTRY[hardware.LEGACY_KEY].firmware.max_image_bytes == 960000
    assert hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY].firmware.max_image_bytes == 192000
    image = build_image("fw-v1.0.0", size=1_118_208)
    for key in (hardware.LEGACY_KEY, hardware.SIM_LANDSCAPE_KEY):
        firmware_image.validate_for_target(image, hardware.REGISTRY[key].firmware)


def test_every_type_defaults_to_a_signed_image_under_the_committed_key() -> None:
    for profile in hardware.REGISTRY.values():
        assert profile.firmware.require_signature is True
        assert profile.firmware.signing_pubkey == hardware.COMMITTED_SIGNING_PUBKEY
    committed = os.path.join(REPO_ROOT, hardware.COMMITTED_SIGNING_PUBKEY)
    assert os.path.isfile(committed)


def test_firmware_target_signing_fields_are_defaulted() -> None:
    target = hardware.FirmwareTarget(
        idf_target="esp32s3", project_name="x", max_image_bytes=1)
    assert target.require_signature is True
    assert target.signing_pubkey == hardware.COMMITTED_SIGNING_PUBKEY


def _legacy() -> hardware.HardwareProfile:
    return hardware.REGISTRY[hardware.LEGACY_KEY]


def test_legacy_provenance_covers_every_value_as_provisional() -> None:
    import datetime

    battery = _legacy().battery
    for name in hardware.BATTERY_VALUE_NAMES:
        entry = battery.provenance_for(name)
        assert entry.status == "provisional"
        assert entry.source.strip()
        datetime.date.fromisoformat(entry.date)


def test_provenance_for_unknown_name_raises() -> None:
    with pytest.raises(KeyError):
        _legacy().battery.provenance_for("nonsense")


def test_legacy_battery_stays_derived_from_policy_constants() -> None:
    battery = _legacy().battery
    assert battery.curve is device_policy.BATTERY_DISCHARGE_CURVE
    assert battery.low_mv == device_policy.BATTERY_LOW_THRESHOLD_MV
    assert battery.critical_recover_mv == device_policy.BATTERY_CRITICAL_RECOVER_MV


def test_sim_clone_shares_the_legacy_battery() -> None:
    assert hardware.REGISTRY[hardware.SIM_CLONE_KEY].battery is _legacy().battery


def test_sim_landscape_provenance_says_copied_and_keeps_values() -> None:
    sim = hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY].battery
    legacy = _legacy().battery
    for name in hardware.BATTERY_VALUE_NAMES:
        assert getattr(sim, name) == getattr(legacy, name)
        entry = sim.provenance_for(name)
        assert entry.source == (
            "copied from the legacy profile for simulation; not a measurement")
        assert entry.status == "provisional"


def test_every_profile_has_six_inks_and_a_valid_layout() -> None:
    for profile in hardware.REGISTRY.values():
        assert profile.inks == frozenset(range(6))
    assert _legacy().layout_family == hardware.LAYOUT_PORTRAIT
    assert hardware.REGISTRY[hardware.SIM_CLONE_KEY].layout_family == "portrait"
    assert hardware.REGISTRY[hardware.SIM_LANDSCAPE_KEY].layout_family == "landscape"
    assert hardware.registry_problems() == []


def test_validation_rejects_bad_layout_and_portrait_size() -> None:
    bad_family = dataclasses.replace(_legacy(), layout_family="square")
    bad_size = dataclasses.replace(_legacy(), width=800, height=480)
    for bad in (bad_family, bad_size):
        patched = {**hardware.REGISTRY, "bad": bad}
        original = hardware.REGISTRY
        hardware.REGISTRY = patched  # type: ignore[assignment]
        try:
            assert hardware.registry_problems()
        finally:
            hardware.REGISTRY = original


def test_validation_rejects_final_without_measurement_source() -> None:
    legacy = _legacy()
    entries = list(legacy.battery.provenance)
    entries[0] = dataclasses.replace(entries[0], status="final")
    bad = dataclasses.replace(
        legacy, battery=dataclasses.replace(legacy.battery, provenance=tuple(entries)))
    original = hardware.REGISTRY
    hardware.REGISTRY = {"bad": bad}  # type: ignore[assignment]
    try:
        assert any("final" in p for p in hardware.registry_problems())
    finally:
        hardware.REGISTRY = original


def test_planned_slot_has_no_numbers_and_provisional_registration() -> None:
    slot = hardware.PLANNED_BATTERY_SLOTS[hardware.EVALUATION_KEY]
    assert slot.status == "unmeasured"
    assert [n for n, _ in slot.values] == list(hardware.BATTERY_VALUE_NAMES)
    assert all(v is None for _, v in slot.values)
    for key in set(hardware.PLANNED_BATTERY_SLOTS) & set(hardware.REGISTRY):
        battery = hardware.REGISTRY[key].battery
        assert all(
            battery.provenance_for(name).status == "provisional"
            for name in hardware.BATTERY_VALUE_NAMES)


def test_evaluation_type_is_hidden_without_the_gate() -> None:
    # Extended deliberately: a second, narrower switch now exists and the type must stay hidden whenever neither switch is on.
    assert hardware.available_types({}) == (hardware.LEGACY_KEY,)
    assert hardware.available_types({hardware.SECOND_ENV_VAR: "0"}) == (hardware.LEGACY_KEY,)
    assert hardware.EVALUATION_KEY not in hardware.available_types({})
    assert hardware.EVALUATION_KEY in hardware.available_types(SIM_ON)
    with pytest.raises(hardware.UnknownHardwareType):
        hardware.get_profile(hardware.EVALUATION_KEY, {})
    assert hardware.get_profile(hardware.EVALUATION_KEY, SIM_ON).key == hardware.EVALUATION_KEY
    assert hardware.is_known(hardware.EVALUATION_KEY)


def test_evaluation_profile_geometry_and_firmware() -> None:
    p = hardware.get_profile(hardware.EVALUATION_KEY, SIM_ON)
    legacy = _legacy()
    assert hardware.EVALUATION_KEY == "seeed-ee04-7in3-spectra6"
    assert (p.width, p.height) == (800, 480)
    assert p.layout_family == hardware.LAYOUT_LANDSCAPE
    assert "EE04" in p.label and "7.3" in p.label and "Spectra 6" in p.label
    assert p.image_format == hardware.IMAGE_FORMAT_SPECTRA6_NIBBLE
    assert len(p.inks) == 6
    assert p.firmware.max_image_bytes == 192000
    assert p.firmware.idf_target == legacy.firmware.idf_target
    assert p.firmware.project_name == legacy.firmware.project_name == "skypane"
    assert p.firmware.require_signature is True
    assert p.firmware.signing_pubkey == hardware.COMMITTED_SIGNING_PUBKEY
    assert p.simulated is False
    assert p.gated is True
    assert legacy.gated is False


def test_evaluation_battery_is_copied_and_provisional() -> None:
    battery = hardware.REGISTRY[hardware.EVALUATION_KEY].battery
    legacy = _legacy().battery
    for name in hardware.BATTERY_VALUE_NAMES:
        assert getattr(battery, name) == getattr(legacy, name)
        entry = battery.provenance_for(name)
        assert entry.status == "provisional"
        assert "not a measurement" in entry.source
    assert hardware.registry_problems() == []


def _registry_problems_with(key: str, profile: hardware.HardwareProfile) -> list[str]:
    original = hardware.REGISTRY
    hardware.REGISTRY = {key: profile}  # type: ignore[assignment]
    try:
        return hardware.registry_problems()
    finally:
        hardware.REGISTRY = original


def test_pack_defaults_name_the_owner_stated_pack_of_each_real_type() -> None:
    legacy = hardware.REGISTRY[hardware.LEGACY_KEY].pack
    evaluation = hardware.REGISTRY[hardware.EVALUATION_KEY].pack
    assert legacy is not None and evaluation is not None
    assert (legacy.nominal_mah, evaluation.nominal_mah) == (10000, 3000)
    for pack in (legacy, evaluation):
        assert pack.description.strip()
        assert "hardware/BOM.md" in pack.source
        assert "Battery pack per hardware type" in pack.source


def test_pack_source_points_at_a_section_that_exists_in_the_bom() -> None:
    with open(os.path.join(REPO_ROOT, "hardware", "BOM.md"), encoding="utf-8") as handle:
        bom = handle.read()
    assert "## Battery pack per hardware type" in bom
    for key in (hardware.LEGACY_KEY, hardware.EVALUATION_KEY):
        pack = hardware.REGISTRY[key].pack
        assert pack is not None
        assert f"`{key}`" in bom
        assert f"{pack.nominal_mah:,}" in bom


def test_pack_validation_accepts_the_shipped_registry_and_rejects_bad_packs() -> None:
    assert hardware.registry_problems() == []
    legacy = _legacy()
    assert legacy.pack is not None
    for bad in (
        dataclasses.replace(legacy.pack, nominal_mah=0),
        dataclasses.replace(legacy.pack, nominal_mah=-5),
        dataclasses.replace(legacy.pack, source="  "),
    ):
        problems = _registry_problems_with("bad", dataclasses.replace(legacy, pack=bad))
        assert any("pack" in p for p in problems), bad


def test_simulated_types_may_leave_the_pack_unset() -> None:
    for key in (hardware.SIM_CLONE_KEY, hardware.SIM_LANDSCAPE_KEY):
        assert hardware.REGISTRY[key].pack is None
    assert hardware.registry_problems() == []


def test_a_real_type_without_a_pack_is_a_registry_problem() -> None:
    bare = dataclasses.replace(_legacy(), pack=None)
    assert any("pack" in p for p in _registry_problems_with("bare", bare))

