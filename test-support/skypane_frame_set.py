# SPDX-License-Identifier: AGPL-3.0-only
"""Builders for the three boot files a frame set holds, for tests.

The bootloader and the ota_data image are synthetic (a structurally valid
header, filler body). The partition table is the real one published with a
release: `real_partition_table()` returns the committed copy, and
`corrupt_table()` derives the refusal cases from it.
"""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "server" / "fixtures" / "frame_set"
REAL_TABLE_FILENAME = "partition-table-fw-v1.2.2.bin"

CHIP_ID_ESP32S3 = 9
# Header byte 3 of a bootloader: flash size in the high nibble (0x3 is 8 MB),
# flash frequency in the low nibble (0xf is 80 MHz).
FLASH_SIZE_8MB_NIBBLE = 0x3
_FREQUENCY_NIBBLE_80MHZ = 0xF
OTA_DATA_BYTES = 0x2000
TABLE_BYTES = 0xC00
TABLE_ENTRY_BYTES = 32
CORRUPT_TABLE_VARIANTS = (
    "flip_entry_byte",
    "flip_md5_byte",
    "no_md5_entry",
    "trailing_garbage",
    "truncate",
    "extend",
    "drop_secret",
    "drop_nvs",
    "drop_otadata",
    "drop_factory",
)


def bootloader_bytes(
    flash_size_nibble: int = FLASH_SIZE_8MB_NIBBLE,
    chip_id: int = CHIP_ID_ESP32S3,
    size: int = 4096,
) -> bytes:
    """A small image that starts with the ESP image magic 0xE9.

    The chip id is little-endian at header offset 12, the flash size and
    frequency nibbles are in header byte 3. The body is deterministic filler.
    """
    header = bytearray(24)
    header[0] = 0xE9
    header[1] = 3
    header[2] = 2  # DIO flash mode
    header[3] = ((flash_size_nibble & 0xF) << 4) | _FREQUENCY_NIBBLE_80MHZ
    struct.pack_into("<H", header, 12, chip_id)
    filler = hashlib.sha256(b"skypane-test-bootloader").digest()
    body = (filler * (size // len(filler) + 1))[: size - len(header)]
    return bytes(header) + body


def ota_data_bytes() -> bytes:
    """The initial ota_data partition content: erased flash."""
    return b"\xff" * OTA_DATA_BYTES


def real_partition_table() -> bytes:
    """The partition table published with release fw-v1.2.2."""
    return (FIXTURE_DIR / REAL_TABLE_FILENAME).read_bytes()


def _entry_slot(data: bytes, name: bytes) -> int:
    for offset in range(0, len(data), TABLE_ENTRY_BYTES):
        entry = data[offset: offset + TABLE_ENTRY_BYTES]
        if entry[:2] == b"\xaa\x50" and entry[12:28].rstrip(b"\x00") == name:
            return offset
    raise ValueError("partition table has no entry named %r" % (name,))


def _md5_slot(data: bytes) -> int:
    for offset in range(0, len(data), TABLE_ENTRY_BYTES):
        if data[offset: offset + 2] == b"\xeb\xeb":
            return offset
    raise ValueError("partition table has no MD5 entry")


def _flip(data: bytes, position: int) -> bytes:
    out = bytearray(data)
    out[position] ^= 0x01
    return bytes(out)


def _without_entry(data: bytes, name: bytes) -> bytes:
    """The table with the named entry removed and the MD5 entry recomputed,
    so that only the missing partition (not a checksum mismatch) is wrong."""
    slot = _entry_slot(data, name)
    md5_slot = _md5_slot(data)
    entries = data[:md5_slot]
    entries = entries[:slot] + entries[slot + TABLE_ENTRY_BYTES:]
    md5_entry = b"\xeb\xeb" + b"\xff" * 14 + hashlib.md5(entries).digest()
    out = entries + md5_entry
    return out + b"\xff" * (len(data) - len(out))


def table_with_entry(
    data: bytes,
    name: bytes,
    *,
    ptype: int | None = None,
    subtype: int | None = None,
    offset: int | None = None,
    size: int | None = None,
) -> bytes:
    """The table with some fields of the named entry replaced and the MD5
    entry recomputed, so that only the changed field (not a checksum
    mismatch) is wrong."""
    slot = _entry_slot(data, name)
    md5_slot = _md5_slot(data)
    entry = bytearray(data[slot: slot + TABLE_ENTRY_BYTES])
    if ptype is not None:
        entry[2] = ptype
    if subtype is not None:
        entry[3] = subtype
    if offset is not None:
        entry[4:8] = offset.to_bytes(4, "little")
    if size is not None:
        entry[8:12] = size.to_bytes(4, "little")
    entries = data[:slot] + bytes(entry) + data[slot + TABLE_ENTRY_BYTES: md5_slot]
    md5_entry = b"\xeb\xeb" + b"\xff" * 14 + hashlib.md5(entries).digest()
    out = entries + md5_entry
    return out + b"\xff" * (len(data) - len(out))


def corrupt_table(data: bytes, how: str) -> bytes:
    """A refusal case derived from a valid table. `how` is one of
    CORRUPT_TABLE_VARIANTS."""
    if how not in CORRUPT_TABLE_VARIANTS:
        raise ValueError("how: unknown variant %r" % (how,))
    md5_slot = _md5_slot(data)
    if how == "flip_entry_byte":
        return _flip(data, _entry_slot(data, b"secret") + 4)
    if how == "flip_md5_byte":
        return _flip(data, md5_slot + 16)
    if how == "no_md5_entry":
        return data[:md5_slot] + b"\xff" * (len(data) - md5_slot)
    if how == "trailing_garbage":
        return _flip(data, len(data) - 1)
    if how == "truncate":
        return data[:-TABLE_ENTRY_BYTES]
    if how == "extend":
        return data + b"\xff" * TABLE_ENTRY_BYTES
    names = {
        "drop_secret": b"secret",
        "drop_nvs": b"nvs",
        "drop_otadata": b"otadata",
        "drop_factory": b"factory",
    }
    return _without_entry(data, names[how])


def write_tag_dir(
    directory: str | Path,
    tag: str,
    bootloader: bytes | None = None,
    table: bytes | None = None,
    ota_data: bytes | None = None,
) -> Path:
    """Write the three shared boot files the way a downloaded release
    directory holds them, and return the directory."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    (target / ("bootloader-%s.bin" % tag)).write_bytes(
        bootloader_bytes() if bootloader is None else bootloader
    )
    (target / ("partition-table-%s.bin" % tag)).write_bytes(
        real_partition_table() if table is None else table
    )
    (target / ("ota_data_initial-%s.bin" % tag)).write_bytes(
        ota_data_bytes() if ota_data is None else ota_data
    )
    return target


def publish_with_frame_set(
    state_dir: str | Path,
    tag: str,
    hardware_type: str,
    scratch: str | Path,
) -> dict[str, bytes]:
    """Publish a synthetic release of `hardware_type` into the registry under
    `state_dir` and import its frame set (the real partition table).

    `scratch` is a directory outside the state root for the source files.
    Returns the exact bytes the console will serve: `bootloader`,
    `partition_table`, `ota_data` and `app`.
    """
    from server.firmware import frame_set, registry
    from skypane_fw_image import build_image

    scratch_dir = Path(scratch)
    scratch_dir.mkdir(parents=True, exist_ok=True)
    image = build_image(tag)
    image_path = scratch_dir / ("app-%s.bin" % tag)
    image_path.write_bytes(image)
    manifest = {
        "version": tag,
        "sha256": hashlib.sha256(image).hexdigest(),
        "size": len(image),
        "released_at": "2026-12-01",
        "commit": "a" * 40,
        "notes": [],
        "hardware_type": hardware_type,
    }
    if registry.publish_release(
            str(state_dir), manifest, str(image_path), hardware_type=hardware_type) != "added":
        raise RuntimeError("release was not added")
    source = write_tag_dir(scratch_dir / ("boot-" + tag), tag)
    if frame_set.import_frame_set(str(state_dir), hardware_type, tag, str(source)) != "added":
        raise RuntimeError("frame set was not added")
    return {
        "bootloader": bootloader_bytes(),
        "partition_table": real_partition_table(),
        "ota_data": ota_data_bytes(),
        "app": image,
    }
