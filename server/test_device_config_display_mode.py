# SPDX-License-Identifier: AGPL-3.0-only
"""The display mode in device_config.json: read as plane unless the file
holds exactly "photo", carried forward by every save, and never added to a
file that does not already carry it. No save sets it.

Every case uses a real temporary state directory.
"""
import inspect
import json

import pytest

from server import device_config


def _write(state_dir, data):
    with open(device_config.device_config_path(state_dir), "w") as handle:
        json.dump(data, handle)


def _read(state_dir):
    with open(device_config.device_config_path(state_dir)) as handle:
        return json.load(handle)


def _bytes(state_dir):
    with open(device_config.device_config_path(state_dir), "rb") as handle:
        return handle.read()


def test_a_missing_file_reads_as_plane(tmp_path):
    assert device_config.load_device_config(str(tmp_path))["display_mode"] == "plane"


def test_a_file_without_the_key_reads_as_plane(tmp_path):
    _write(str(tmp_path), {"theme": "black"})
    assert device_config.load_device_config(str(tmp_path))["display_mode"] == "plane"


def test_a_stored_photo_reads_as_photo(tmp_path):
    _write(str(tmp_path), {"display_mode": "photo"})
    assert device_config.load_device_config(str(tmp_path))["display_mode"] == "photo"


@pytest.mark.parametrize("value", ["plane", "PHOTO", "photos", "", None, 1, True, ["photo"]])
def test_any_other_stored_value_reads_as_plane(tmp_path, value):
    _write(str(tmp_path), {"display_mode": value})
    assert device_config.load_device_config(str(tmp_path))["display_mode"] == "plane"


def test_a_save_keeps_a_stored_photo(tmp_path):
    state_dir = str(tmp_path)
    _write(state_dir, {"theme": "white", "display_mode": "photo"})

    device_config.save_device_config(state_dir, theme="black")

    stored = _read(state_dir)
    assert stored["theme"] == "black"
    assert stored["display_mode"] == "photo"
    assert device_config.load_device_config(state_dir)["display_mode"] == "photo"


def test_a_save_on_a_file_without_the_key_adds_none(tmp_path):
    state_dir = str(tmp_path)
    device_config.save_device_config(state_dir, theme="black")
    first = _bytes(state_dir)

    device_config.save_device_config(state_dir, theme="black")

    assert "display_mode" not in _read(state_dir)
    assert _bytes(state_dir) == first


def test_a_save_drops_a_stored_value_that_reads_as_plane(tmp_path):
    state_dir = str(tmp_path)
    _write(state_dir, {"theme": "white", "display_mode": "bogus"})

    device_config.save_device_config(state_dir, theme="black")

    assert "display_mode" not in _read(state_dir)


def test_no_save_sets_the_display_mode(tmp_path):
    assert "display_mode" not in inspect.signature(device_config.save_device_config).parameters
    with pytest.raises(TypeError):
        device_config.save_device_config(str(tmp_path), display_mode="photo")
