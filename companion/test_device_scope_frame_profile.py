# SPDX-License-Identifier: AGPL-3.0-only
"""Every companion Device carries its frame's profile, plane when none is
stored or the read fails, and photo_mode says whether the frame draws photos
now. The profile words read the same in every surface, in both languages.

Every case runs against a real fleet.db seeded in a temporary state root.
"""
import json
import os
import sqlite3

import pytest

from access_matrix_support import OWNER_EMAIL, seed_matrix_fleet
from companion import access, device_scope, frame_profile_text, prefs
from frame_profile_support import clear_frame_profile, set_frame_profile
from server import device_config, fleet_db, frame_profile, hardware


@pytest.fixture
def fleet(tmp_path):
    (tmp_path / "state").mkdir()
    state_dir = str(tmp_path / "state")
    return state_dir, seed_matrix_fleet(state_dir)


@pytest.fixture
def french():
    prefs.set_request_prefs(lang="fr")
    yield
    prefs.set_request_prefs(lang="en")


def _profiles(devices):
    return {device.id: device.frame_profile for device in devices}


def test_a_frame_with_no_stored_profile_is_a_plane_frame(fleet):
    state_dir, seeded = fleet

    assert _profiles(device_scope.load_devices(state_dir)) == {
        seeded.owner_device: "plane", seeded.other_device: "plane"}
    assert device_scope.find_device(state_dir, seeded.owner_device).frame_profile == "plane"


def test_every_reader_carries_the_stored_profile(fleet):
    state_dir, seeded = fleet
    set_frame_profile(state_dir, seeded.owner_device, "photo")
    set_frame_profile(state_dir, seeded.other_device, "both")

    assert _profiles(device_scope.load_devices(state_dir)) == {
        seeded.owner_device: "photo", seeded.other_device: "both"}
    assert device_scope.find_device(state_dir, seeded.owner_device).frame_profile == "photo"
    owner = access.Principal(access.KIND_USER, seeded.owner_id, OWNER_EMAIL, "user")
    assert _profiles(device_scope.load_devices_for(state_dir, owner)) == {
        seeded.owner_device: "photo"}
    assert _profiles(device_scope.personal_frames_for(state_dir, owner)) == {
        seeded.owner_device: "photo"}


def test_a_cleared_profile_reads_as_plane_again(fleet):
    state_dir, seeded = fleet
    set_frame_profile(state_dir, seeded.owner_device, "photo")
    clear_frame_profile(state_dir, seeded.owner_device)

    assert device_scope.find_device(state_dir, seeded.owner_device).frame_profile == "plane"


def test_an_unknown_stored_value_reads_as_plane(fleet):
    state_dir, seeded = fleet
    conn = fleet_db.connect(state_dir)
    try:
        mac = str(fleet_db.get_device(conn, seeded.owner_device)["mac"])
        with fleet_db.transaction(conn):
            fleet_db.meta_set(conn, frame_profile.PROFILE_META_PREFIX + mac, "giant")
    finally:
        conn.close()

    assert device_scope.find_device(state_dir, seeded.owner_device).frame_profile == "plane"


def test_a_failed_profile_read_keeps_the_rows_as_plane_frames(fleet, monkeypatch):
    state_dir, seeded = fleet
    set_frame_profile(state_dir, seeded.owner_device, "photo")

    def unreadable(conn):
        raise sqlite3.OperationalError("no such table: meta")

    monkeypatch.setattr(frame_profile, "fleet_profiles", unreadable)

    assert _profiles(device_scope.load_devices(state_dir)) == {
        seeded.owner_device: "plane", seeded.other_device: "plane"}


def test_a_device_built_with_the_older_fields_is_a_plane_frame():
    device = device_scope.Device("d_00000001", "n", hardware.LEGACY_KEY, "devices/x", "/x", 1, None)
    assert device.frame_profile == "plane"
    assert device_scope.Device("a", "b", "c", "d", "e").frame_profile == "plane"


def test_no_device_carries_a_mac(fleet):
    state_dir, seeded = fleet
    set_frame_profile(state_dir, seeded.owner_device, "photo")
    conn = fleet_db.connect(state_dir)
    try:
        macs = {str(row["mac"]) for row in fleet_db.list_devices(conn)}
    finally:
        conn.close()

    for device in device_scope.load_devices(state_dir):
        assert not macs & {str(value) for value in device}


# ---- photo_mode -------------------------------------------------------------


def _frame(state_dir, seeded):
    return device_scope.find_device(state_dir, seeded.owner_device)


def _choose_photo(frame):
    """A device_config.json holding display_mode photo, as a later release's
    owner switch would write it."""
    os.makedirs(frame.state_dir, exist_ok=True)
    with open(device_config.device_config_path(frame.state_dir), "w") as handle:
        json.dump({"display_mode": "photo"}, handle)


def test_photo_mode_of_no_device_is_false():
    assert device_scope.photo_mode(None) is False


def test_a_photo_frame_is_in_photo_mode(fleet):
    state_dir, seeded = fleet
    set_frame_profile(state_dir, seeded.owner_device, "photo")
    assert device_scope.photo_mode(_frame(state_dir, seeded)) is True


def test_a_plane_frame_is_not_in_photo_mode_whatever_its_configuration(fleet):
    state_dir, seeded = fleet
    frame = _frame(state_dir, seeded)
    _choose_photo(frame)
    assert device_scope.photo_mode(frame) is False


def test_a_both_frame_follows_its_configuration(fleet):
    state_dir, seeded = fleet
    set_frame_profile(state_dir, seeded.owner_device, "both")
    frame = _frame(state_dir, seeded)

    assert device_scope.photo_mode(frame) is False
    _choose_photo(frame)
    assert device_scope.photo_mode(frame) is True


# ---- the shared words -------------------------------------------------------


@pytest.mark.parametrize("profile, name, option", [
    ("photo", "Photo", "Photo"),
    ("plane", "Plane", "Plane"),
    ("both", "Both", "Both – early testers only"),
    ("unknown", "Plane", "Plane"),
])
def test_the_profile_words_in_english(profile, name, option):
    assert frame_profile_text.name(profile) == name
    assert frame_profile_text.option_text(profile) == option


@pytest.mark.parametrize("profile, name, option", [
    ("photo", "Photo", "Photo"),
    ("plane", "Avion", "Avion"),
    ("both", "Les deux", "Les deux – premiers testeurs uniquement"),
])
def test_the_profile_words_in_french(french, profile, name, option):
    assert frame_profile_text.name(profile) == name
    assert frame_profile_text.option_text(profile) == option
