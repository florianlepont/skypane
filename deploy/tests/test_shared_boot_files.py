# SPDX-License-Identifier: AGPL-3.0-only
"""firmware/tests/check_shared_boot_files.sh: two board builds must carry
the same bootloader, partition table and ota_data image."""
import hashlib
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


_BUILD_TIME_AT = 72
_BUILD_TIME_LENGTH = 24


def _signed_bootloader(build_time, tweak_at=None):
    """A bootloader-shaped image: a body with a build time at offset 72, a
    checksum byte, then the SHA-256 of everything before the digest."""
    body = bytearray(b"\xe9" + b"b" * 4095)
    body[_BUILD_TIME_AT:_BUILD_TIME_AT + _BUILD_TIME_LENGTH] = build_time.ljust(_BUILD_TIME_LENGTH, b"\0")
    if tweak_at is not None:
        body[tweak_at] ^= 0x01
    body.append(sum(body) & 0xFF)
    return bytes(body) + hashlib.sha256(bytes(body)).digest()


def _two_builds(tmp_path, bootloader_a, bootloader_b):
    a, b = _build_dir(tmp_path, "a"), _build_dir(tmp_path, "b")
    (a / "bootloader" / "bootloader.bin").write_bytes(bootloader_a)
    (b / "bootloader" / "bootloader.bin").write_bytes(bootloader_b)
    return a, b


def test_bootloaders_that_differ_only_in_build_time_are_equal(tmp_path):
    a, b = _two_builds(
        tmp_path,
        _signed_bootloader(b"Dec  2 2026 20:10:12"),
        _signed_bootloader(b"Dec  2 2026 20:10:10"),
    )

    result = _run(a, b)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK bootloader/bootloader.bin (build time ignored)" in result.stdout


@pytest.mark.parametrize("offset", [0, 2, 3, 71, 72 + _BUILD_TIME_LENGTH, 2000])
def test_a_bootloader_byte_outside_the_build_time_still_differs(tmp_path, offset):
    # offset 2 and 3 are the flash mode and the flash size/frequency bytes.
    a, b = _two_builds(
        tmp_path,
        _signed_bootloader(b"Dec  2 2026 20:10:12"),
        _signed_bootloader(b"Dec  2 2026 20:10:12", tweak_at=offset),
    )

    result = _run(a, b)

    assert result.returncode == 1
    assert "DIFFERENT bootloader/bootloader.bin" in result.stdout


def test_a_build_time_difference_with_a_broken_digest_still_differs(tmp_path):
    good = _signed_bootloader(b"Dec  2 2026 20:10:10")
    forged = bytearray(_signed_bootloader(b"Dec  2 2026 20:10:12"))
    forged[-1] ^= 0x01
    a, b = _two_builds(tmp_path, good, bytes(forged))

    result = _run(a, b)

    assert result.returncode == 1
    assert "DIFFERENT bootloader/bootloader.bin" in result.stdout


def test_the_build_time_is_not_ignored_in_the_partition_table(tmp_path):
    a, b = _two_builds(
        tmp_path,
        _signed_bootloader(b"Dec  2 2026 20:10:12"),
        _signed_bootloader(b"Dec  2 2026 20:10:12"),
    )
    table = b / "partition_table" / "partition-table.bin"
    data = bytearray(table.read_bytes())
    data[_BUILD_TIME_AT] ^= 0x01
    table.write_bytes(bytes(data))

    result = _run(a, b)

    assert result.returncode == 1
    assert "DIFFERENT partition_table/partition-table.bin" in result.stdout
