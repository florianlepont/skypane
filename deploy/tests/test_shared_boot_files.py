# SPDX-License-Identifier: AGPL-3.0-only
"""firmware/tests/check_shared_boot_files.sh: two board builds must carry
the same bootloader, partition table and ota_data image."""
import subprocess
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parent.parent.parent / "firmware" / "tests" / "check_shared_boot_files.sh"
_FILES = {
    "bootloader/bootloader.bin": b"\xe9" + b"b" * 4095,
    "partition_table/partition-table.bin": b"\xaa\x50" + b"t" * 3070,
    "ota_data_initial.bin": b"\xff" * 8192,
}


def _build_dir(root, name):
    directory = root / name
    for relative, data in _FILES.items():
        target = directory / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return directory


def _run(*args):
    return subprocess.run(
        ["sh", str(_SCRIPT), *map(str, args)],
        capture_output=True, text=True, timeout=30,
    )


def test_equal_builds_pass_and_every_file_is_named(tmp_path):
    a, b = _build_dir(tmp_path, "a"), _build_dir(tmp_path, "b")

    result = _run(a, b)

    assert result.returncode == 0, result.stdout + result.stderr
    for relative in _FILES:
        assert "OK %s" % relative in result.stdout
    assert "DIFFERENT" not in result.stdout


@pytest.mark.parametrize("relative", sorted(_FILES))
def test_one_byte_difference_fails_and_names_the_file_with_both_sizes(tmp_path, relative):
    a, b = _build_dir(tmp_path, "a"), _build_dir(tmp_path, "b")
    target = b / relative
    data = bytearray(target.read_bytes())
    data[-1] ^= 0x01
    target.write_bytes(bytes(data))

    result = _run(a, b)

    assert result.returncode == 1
    size = len(data)
    assert "DIFFERENT %s (%d bytes, %d bytes)" % (relative, size, size) in result.stdout
    assert sum(line.startswith("OK ") for line in result.stdout.splitlines()) == len(_FILES) - 1


def test_a_different_length_is_reported_with_both_sizes(tmp_path):
    a, b = _build_dir(tmp_path, "a"), _build_dir(tmp_path, "b")
    (b / "ota_data_initial.bin").write_bytes(b"\xff" * 4096)

    result = _run(a, b)

    assert result.returncode == 1
    assert "DIFFERENT ota_data_initial.bin (8192 bytes, 4096 bytes)" in result.stdout


def test_a_missing_file_is_a_usage_error_not_a_difference(tmp_path):
    a, b = _build_dir(tmp_path, "a"), _build_dir(tmp_path, "b")
    (b / "partition_table" / "partition-table.bin").unlink()

    result = _run(a, b)

    assert result.returncode == 2
    assert "partition_table/partition-table.bin" in result.stderr
    assert "OK" not in result.stdout


@pytest.mark.parametrize("arguments", [0, 1, 3])
def test_a_wrong_number_of_arguments_is_a_usage_error(tmp_path, arguments):
    a = _build_dir(tmp_path, "a")
    result = _run(*([a] * arguments))
    assert result.returncode == 2
    assert "usage" in result.stderr


def test_a_missing_directory_is_a_usage_error(tmp_path):
    a = _build_dir(tmp_path, "a")
    result = _run(a, tmp_path / "nowhere")
    assert result.returncode == 2
