# SPDX-License-Identifier: AGPL-3.0-only
"""The boot files flashed next to the app image of a release, kept per
hardware type: bootloader, partition table and the initial ota_data image.

The release registry (`server/firmware/registry.py`) holds app images only,
and it rebuilds every release record from a fixed key list on each rewrite,
so anything added to those records would be lost. The frame set therefore
lives in its own document, written only here and only under the registry
lock:

  firmware/frame-sets.json      -- {"schema": 1, "sets": {type: {tag: entry}}}
  firmware/frame-set/<sha>.bin  -- the three boot files, content-addressed, so
                                   a file shared by two hardware types is
                                   stored once.

Flash offsets are never constants of the caller: they are read from the
published partition table (after its MD5 entry is verified) when a set is
imported, and the manifest hands them out. The app image of a (type, tag)
stays where the registry keeps it; the manifest and the file lookup join the
two.

A file is looked up by its bare lower-case SHA-256 only, and only when it
belongs to a registered set or to the app image of a registered set's
release: no path is ever built from request text.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any

from server import atomic_io, hardware
from server.firmware import registry

FRAME_SETS_FILE = "frame-sets.json"
FRAME_SET_DIRNAME = "frame-set"

BOOTLOADER_OFFSET = 0x0
TABLE_OFFSET = 0x8000
TABLE_BYTES = 0xC00
BOOTLOADER_MAX_BYTES = TABLE_OFFSET - BOOTLOADER_OFFSET
SECTOR_BYTES = 0x1000
# The first partition may not start before the sector that follows the table.
FIRST_PARTITION_OFFSET = TABLE_OFFSET + SECTOR_BYTES

ENTRY_BYTES = 32
ENTRY_MAGIC = b"\xaa\x50"
MD5_MAGIC = b"\xeb\xeb"
ESP_IMAGE_MAGIC = 0xE9
IMAGE_HEADER_BYTES = 24
CHIP_ID_OFFSET = 12
CHIP_FAMILIES = {9: "esp32s3"}
# Header byte 3, high nibble: flash size in MB.
FLASH_SIZE_MB = {0x0: 1, 0x1: 2, 0x2: 4, 0x3: 8, 0x4: 16}

# Partition name -> (type, subtype) the table must declare for it.
REQUIRED_PARTITIONS = {
    "nvs": (0x01, 0x02),
    "otadata": (0x01, 0x00),
    "secret": (0x01, 0x02),
    "factory": (0x00, 0x00),
}
# The device keeps its identity record in `secret`; a smaller partition
# cannot hold it.
SECRET_MIN_BYTES = 0x3000

FILE_BOOTLOADER = "bootloader"
FILE_TABLE = "partition_table"
FILE_OTA_DATA = "ota_data"
FILE_APP = "app"
_BOOT_FILES = (FILE_BOOTLOADER, FILE_TABLE, FILE_OTA_DATA)
_FILENAME_PREFIX = {
    FILE_BOOTLOADER: "bootloader",
    FILE_TABLE: "partition-table",
    FILE_OTA_DATA: "ota_data_initial",
}

_Entry = dict[str, Any]


class FrameSetError(ValueError):
    """A frame set cannot be imported or stored. The message is fixed
    text; no file content or caller-supplied value is ever put in it."""


# --- Partition table and boot-file parsing ------------------------------


def _parse_entry(entry: bytes) -> tuple[str, tuple[int, int, int, int]]:
    """(name, (type, subtype, offset, size)) of one 32-byte table slot."""
    ptype = entry[2]
    subtype = entry[3]
    offset = int.from_bytes(entry[4:8], "little")
    size = int.from_bytes(entry[8:12], "little")
    try:
        name = entry[12:28].split(b"\x00", 1)[0].decode("ascii")
    except UnicodeDecodeError:
        raise FrameSetError("the partition table has an unreadable name") from None
    return name, (ptype, subtype, offset, size)


def _read_slots(data: bytes) -> dict[str, tuple[int, int, int, int]]:
    """Every partition entry of the table, after its MD5 entry is verified.

    The MD5 entry must exist, must equal the MD5 of the entries before it,
    and everything after it must be erased flash.
    """
    slots: dict[str, tuple[int, int, int, int]] = {}
    for position in range(0, len(data), ENTRY_BYTES):
        entry = data[position:position + ENTRY_BYTES]
        if entry[:2] == ENTRY_MAGIC:
            name, fields = _parse_entry(entry)
            if name in slots:
                raise FrameSetError("the partition table repeats a partition name")
            slots[name] = fields
            continue
        if entry[:2] != MD5_MAGIC:
            raise FrameSetError("the partition table has no MD5 entry")
        if hashlib.md5(data[:position]).digest() != entry[16:32]:
            raise FrameSetError("the partition table checksum does not match")
        rest = data[position + ENTRY_BYTES:]
        if rest != b"\xff" * len(rest):
            raise FrameSetError("the partition table has data after its checksum")
        return slots
    raise FrameSetError("the partition table has no MD5 entry")


def _check_layout(slots: dict[str, tuple[int, int, int, int]]) -> int:
    """Every partition must be sector aligned, start after the boot area and
    not overlap another one. Returns the end offset of the last partition."""
    previous_end = 0
    for offset, size in sorted((slot[2], slot[3]) for slot in slots.values()):
        if size <= 0 or offset % SECTOR_BYTES or size % SECTOR_BYTES:
            raise FrameSetError("a partition is not sector aligned")
        if offset < FIRST_PARTITION_OFFSET:
            raise FrameSetError("a partition overlaps the boot area")
        if offset < previous_end:
            raise FrameSetError("partitions overlap")
        previous_end = offset + size
    return previous_end


def _parse_table(data: bytes) -> tuple[dict[str, dict[str, int]], int]:
    """(required regions, end offset of the last partition) of a table."""
    if not isinstance(data, bytes) or len(data) != TABLE_BYTES:
        raise FrameSetError("the partition table has the wrong length")
    slots = _read_slots(data)
    regions: dict[str, dict[str, int]] = {}
    for name, expected in REQUIRED_PARTITIONS.items():
        if name not in slots:
            raise FrameSetError("the partition table lacks a required partition")
        ptype, subtype, offset, size = slots[name]
        if (ptype, subtype) != expected:
            raise FrameSetError("a required partition has the wrong type")
        regions[name] = {"offset": offset, "size": size}
    if regions["secret"]["size"] < SECRET_MIN_BYTES:
        raise FrameSetError("the secret partition is too small")
    return regions, _check_layout(slots)


def parse_partition_table(data: bytes) -> dict[str, dict[str, int]]:
    """The regions the console needs (nvs, otadata, secret, factory) from a
    published partition table, as {name: {"offset": int, "size": int}}.

    Raises FrameSetError for a wrong length, a bad or missing MD5 entry, a
    missing or mis-typed required partition, a secret partition that is too
    small, or any partition that is unaligned, overlaps another or starts
    inside the boot area.
    """
    return _parse_table(data)[0]


def _parse_bootloader(data: bytes) -> dict[str, Any]:
    """{"family", "flash_mb"} from the header of the bootloader image."""
    if len(data) < IMAGE_HEADER_BYTES or len(data) > BOOTLOADER_MAX_BYTES:
        raise FrameSetError("the bootloader has an unexpected size")
    if data[0] != ESP_IMAGE_MAGIC:
        raise FrameSetError("the bootloader is not an ESP image")
    chip_id = int.from_bytes(data[CHIP_ID_OFFSET:CHIP_ID_OFFSET + 2], "little")
    family = CHIP_FAMILIES.get(chip_id)
    flash_mb = FLASH_SIZE_MB.get(data[3] >> 4)
    if family is None:
        raise FrameSetError("the bootloader is built for an unsupported chip")
    if flash_mb is None:
        raise FrameSetError("the bootloader declares an unknown flash size")
    return {"family": family, "flash_mb": flash_mb}


def _check_ota_data(data: bytes, region: dict[str, int]) -> None:
    if len(data) != region["size"] or data != b"\xff" * len(data):
        raise FrameSetError("the ota_data image is not erased flash of the partition size")


def _check_fits_flash(table_end: int, flash_mb: int) -> None:
    if table_end > flash_mb << 20:
        raise FrameSetError("a partition does not fit the flash size")


# --- Reading the source files -------------------------------------------


def _read_capped(path: str, cap: int) -> bytes:
    """The whole file, refusing a symlink and anything longer than `cap`."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as fh:
            data = fh.read(cap + 1)
    except OSError:
        raise FrameSetError("a frame-set file cannot be read") from None
    if len(data) > cap:
        raise FrameSetError("a frame-set file is larger than allowed")
    return data


def _read_sources(source_dir: str, tag: str) -> dict[str, bytes]:
    """The three boot files of `tag` from a downloaded release directory.
    File names are built from the validated tag only."""
    caps = {
        FILE_BOOTLOADER: BOOTLOADER_MAX_BYTES,
        FILE_TABLE: TABLE_BYTES,
        FILE_OTA_DATA: 2 * SECTOR_BYTES,
    }
    out: dict[str, bytes] = {}
    for kind in _BOOT_FILES:
        name = "%s-%s.bin" % (_FILENAME_PREFIX[kind], tag)
        out[kind] = _read_capped(os.path.join(source_dir, name), caps[kind])
    return out


# --- The document and the content-addressed store ---------------------------


def document_path(state_dir: str) -> str:
    return os.path.join(registry.firmware_dir(state_dir), FRAME_SETS_FILE)


def _store_dir(state_dir: str) -> str:
    return os.path.join(registry.firmware_dir(state_dir), FRAME_SET_DIRNAME)


def _stored_path(state_dir: str, sha256: str) -> str:
    """The store path of a hash that already passed SHA256_HEX_RE."""
    return os.path.join(_store_dir(state_dir), sha256 + ".bin")


def _ensure_store_dir(state_dir: str) -> None:
    path = _store_dir(state_dir)
    if not os.path.isdir(path):
        os.makedirs(path, mode=0o750, exist_ok=True)
        os.chmod(path, 0o750)


def _int_field(raw: dict[str, Any], key: str, minimum: int) -> int | None:
    value = raw.get(key)
    if isinstance(value, int) and not isinstance(value, bool) and value >= minimum:
        return value
    return None


def _normalise_file_ref(value: object) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    sha256 = value.get("sha256")
    size = _int_field(value, "size", 1)
    if not isinstance(sha256, str) or not registry.SHA256_HEX_RE.match(sha256):
        return None
    if size is None:
        return None
    return {"sha256": sha256, "size": size}


def _normalise_regions(value: object) -> dict[str, dict[str, int]] | None:
    if not isinstance(value, dict):
        return None
    out: dict[str, dict[str, int]] = {}
    for name in REQUIRED_PARTITIONS:
        raw = value.get(name)
        if not isinstance(raw, dict):
            return None
        offset = _int_field(raw, "offset", 0)
        size = _int_field(raw, "size", 1)
        if offset is None or size is None:
            return None
        out[name] = {"offset": offset, "size": size}
    return out


def _normalise_entry(value: object) -> _Entry | None:
    if not isinstance(value, dict):
        return None
    entry: _Entry = {}
    for kind in _BOOT_FILES:
        ref = _normalise_file_ref(value.get(kind))
        if ref is None:
            return None
        entry[kind] = ref
    regions = _normalise_regions(value.get("regions"))
    chip = value.get("chip")
    imported_at = value.get("imported_at")
    if regions is None or not isinstance(chip, dict) or not isinstance(imported_at, str):
        return None
    if chip.get("family") not in CHIP_FAMILIES.values():
        return None
    if chip.get("flash_mb") not in FLASH_SIZE_MB.values():
        return None
    entry["regions"] = regions
    entry["chip"] = {"family": chip["family"], "flash_mb": chip["flash_mb"]}
    entry["imported_at"] = imported_at
    return entry


def _normalise_document(data: object) -> dict[str, dict[str, _Entry]]:
    """{type: {tag: entry}}; anything malformed is dropped, field by field."""
    sets: dict[str, dict[str, _Entry]] = {}
    raw_sets = data.get("sets") if isinstance(data, dict) else None
    if not isinstance(raw_sets, dict):
        return sets
    for hardware_type, by_tag in raw_sets.items():
        if not isinstance(hardware_type, str) or not isinstance(by_tag, dict):
            continue
        for tag, raw_entry in by_tag.items():
            entry = _normalise_entry(raw_entry)
            if isinstance(tag, str) and registry.RELEASE_TAG_RE.match(tag) and entry:
                sets.setdefault(hardware_type, {})[tag] = entry
    return sets


def load_sets(state_dir: str) -> dict[str, dict[str, _Entry]]:
    """The registered frame sets, tolerant of a missing or malformed file
    (the empty mapping). For readers only; never raises."""
    try:
        with open(document_path(state_dir)) as fh:
            return _normalise_document(json.load(fh))
    except (OSError, ValueError):
        return {}


def _load_sets_for_write(state_dir: str) -> dict[str, dict[str, _Entry]]:
    """Like `load_sets`, but a file that exists and cannot be parsed stops
    the write instead of being replaced by an empty document."""
    try:
        with open(document_path(state_dir)) as fh:
            raw = fh.read()
    except FileNotFoundError:
        return {}
    except OSError:
        raise FrameSetError("the frame-set document cannot be read") from None
    try:
        data = json.loads(raw)
    except ValueError:
        raise FrameSetError("the frame-set document is unreadable") from None
    if not isinstance(data, dict):
        raise FrameSetError("the frame-set document is unreadable")
    return _normalise_document(data)


def _save_sets(state_dir: str, sets: dict[str, dict[str, _Entry]]) -> None:
    registry.ensure_firmware_dir(state_dir)
    document = {"schema": 1, "sets": sets}
    atomic_io.atomic_write(
        document_path(state_dir), json.dumps(document, indent=1, sort_keys=True)
    )


def _store_file(state_dir: str, data: bytes) -> str:
    """Write `data` to the content-addressed store (repairing a file whose
    bytes no longer match its name) and return its SHA-256."""
    sha256 = hashlib.sha256(data).hexdigest()
    path = _stored_path(state_dir, sha256)
    try:
        with open(path, "rb") as fh:
            if hashlib.sha256(fh.read(len(data) + 1)).hexdigest() == sha256:
                return sha256
    except OSError:
        pass
    atomic_io.atomic_write(path, data)
    return sha256


# --- Import ---------------------------------------------------------------


def usable_type(hardware_type: object) -> bool:
    """A real (non-simulated) hardware type available in this environment."""
    return (
        isinstance(hardware_type, str)
        and hardware_type in hardware.available_types()
        and not hardware.REGISTRY[hardware_type].simulated
    )


def _build_entry(files: dict[str, bytes], now: str) -> _Entry:
    """Validate the three files against each other and describe them."""
    regions, table_end = _parse_table(files[FILE_TABLE])
    chip = _parse_bootloader(files[FILE_BOOTLOADER])
    _check_ota_data(files[FILE_OTA_DATA], regions["otadata"])
    _check_fits_flash(table_end, chip["flash_mb"])
    entry: _Entry = {
        kind: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        for kind, data in files.items()
    }
    entry["regions"] = regions
    entry["chip"] = chip
    entry["imported_at"] = now
    return entry


def _same_files(first: _Entry, second: _Entry) -> bool:
    return all(first[kind] == second[kind] for kind in _BOOT_FILES)


def import_frame_set(
    state_dir: str,
    hardware_type: str,
    tag: str,
    source_dir: str,
    now: str | None = None,
) -> str:
    """Validate and store the three boot files of release `tag` for
    `hardware_type`, read from a downloaded release directory.

    Returns "added", or "exists" when the same files are already registered
    for this (type, tag). A different set for an already registered
    (type, tag) is refused: a registered set is immutable. Nothing is stored
    when any file is refused.
    """
    if not usable_type(hardware_type):
        raise FrameSetError("unknown hardware type")
    if not isinstance(tag, str) or not registry.RELEASE_TAG_RE.match(tag):
        raise FrameSetError("not a release tag")
    files = _read_sources(source_dir, tag)
    entry = _build_entry(files, now if now is not None else datetime.now(timezone.utc).isoformat())
    with registry.registry_lock(state_dir):
        sets = _load_sets_for_write(state_dir)
        existing = sets.get(hardware_type, {}).get(tag)
        if existing is not None and not _same_files(existing, entry):
            raise FrameSetError("a different frame set is already registered for this release")
        _ensure_store_dir(state_dir)
        for data in files.values():
            _store_file(state_dir, data)
        if existing is not None:
            return "exists"
        sets.setdefault(hardware_type, {})[tag] = entry
        _save_sets(state_dir, sets)
        return "added"


def boot_files_state(source_dir: str, tag: str) -> str:
    """"complete" when all three boot files of `tag` sit in `source_dir`,
    "none" when none does, "partial" otherwise. Names are built from the
    tag; a symlink counts as present so that the import refuses it."""
    present = [
        os.path.lexists(os.path.join(source_dir, "%s-%s.bin" % (_FILENAME_PREFIX[kind], tag)))
        for kind in _BOOT_FILES
    ]
    if all(present):
        return "complete"
    return "partial" if any(present) else "none"


def _types_with_release(state_dir: str, tag: str) -> list[str]:
    """The usable hardware types that hold a registered, non-bench release
    of `tag`."""
    found = []
    for hardware_type in hardware.available_types():
        if not usable_type(hardware_type):
            continue
        for release in registry.load_registry(state_dir, hardware_type)["releases"]:
            if release["version"] == tag and not release["bench"]:
                found.append(hardware_type)
                break
    return found


def import_for_tag(
    state_dir: str, tag: str, source_dir: str
) -> list[tuple[str, str | None, str | None]]:
    """Import the boot files in `source_dir` for every type that holds a
    registered, non-bench release of `tag`, in the order the types are
    offered.

    One `(hardware_type, outcome, error)` per type: outcome is "added" or
    "exists" and error is None, or the outcome is None and error is a fixed
    message. A type is never skipped because another type failed.
    """
    results: list[tuple[str, str | None, str | None]] = []
    for hardware_type in _types_with_release(state_dir, tag):
        try:
            outcome = import_frame_set(state_dir, hardware_type, tag, source_dir)
        except FrameSetError as exc:
            results.append((hardware_type, None, str(exc)))
        except OSError:
            results.append((hardware_type, None, "the frame set could not be stored"))
        else:
            results.append((hardware_type, outcome, None))
    return results


# --- Manifest, file lookup, picker listing ----------------------------------


def _release_app(
    state_dir: str, release_doc: dict[str, Any], tag: str
) -> dict[str, Any] | None:
    """The registry release of `tag` when it is a real (non-bench) release
    whose image file is on disk."""
    for release in release_doc["releases"]:
        if release["version"] != tag:
            continue
        if release["bench"]:
            return None
        path = registry.firmware_image_path(state_dir, release["sha256"])
        if path is None or not os.path.isfile(path):
            return None
        return release
    return None


def _boot_files_present(state_dir: str, entry: _Entry) -> bool:
    return all(
        os.path.isfile(_stored_path(state_dir, entry[kind]["sha256"]))
        for kind in _BOOT_FILES
    )


def _manifest_of(
    state_dir: str, hardware_type: str, tag: str, entry: _Entry,
    release: dict[str, Any],
) -> dict[str, Any] | None:
    regions = entry["regions"]
    if release["size"] > regions["factory"]["size"]:
        return None
    if not _boot_files_present(state_dir, entry):
        return None
    offsets = {
        FILE_BOOTLOADER: BOOTLOADER_OFFSET,
        FILE_TABLE: TABLE_OFFSET,
        FILE_OTA_DATA: regions["otadata"]["offset"],
    }
    files = [
        {"name": kind, "offset": offsets[kind],
         "size": entry[kind]["size"], "sha256": entry[kind]["sha256"]}
        for kind in _BOOT_FILES
    ]
    files.append({
        "name": FILE_APP, "offset": regions["factory"]["offset"],
        "size": release["size"], "sha256": release["sha256"],
    })
    return {
        "hardware_type": hardware_type,
        "release": tag,
        "files": files,
        "regions": {name: dict(regions[name]) for name in ("secret", "nvs")},
        "chip": dict(entry["chip"]),
    }


def manifest(state_dir: str, hardware_type: str, tag: str) -> dict[str, Any] | None:
    """What the console flashes for (hardware_type, tag): the four files with
    offset, size and SHA-256, the secret and nvs regions, the chip family and
    flash size. None for an unknown release, a bench release, a missing app
    image, a type without a frame set, or an incomplete store."""
    if not usable_type(hardware_type):
        return None
    if not isinstance(tag, str) or not registry.RELEASE_TAG_RE.match(tag):
        return None
    entry = load_sets(state_dir).get(hardware_type, {}).get(tag)
    if entry is None:
        return None
    release = _release_app(state_dir, registry.load_registry(state_dir, hardware_type), tag)
    if release is None:
        return None
    return _manifest_of(state_dir, hardware_type, tag, entry, release)


def file_path(state_dir: str, name: object) -> str | None:
    """The path of a file the console may serve, for a bare lower-case
    64-hex hash that belongs to a registered frame set or to the app image
    of one; None for anything else (upper case, a path, a query, a
    non-string)."""
    if not isinstance(name, str) or not registry.SHA256_HEX_RE.match(name):
        return None
    for hardware_type, by_tag in load_sets(state_dir).items():
        if not usable_type(hardware_type):
            continue
        release_doc = registry.load_registry(state_dir, hardware_type)
        for tag, entry in by_tag.items():
            if any(entry[kind]["sha256"] == name for kind in _BOOT_FILES):
                path = _stored_path(state_dir, name)
                return path if os.path.isfile(path) else None
            release = _release_app(state_dir, release_doc, tag)
            if release is not None and release["sha256"] == name:
                return registry.firmware_image_path(state_dir, name)
    return None


def available_releases(state_dir: str) -> dict[str, list[dict[str, Any]]]:
    """For each available, non-simulated hardware type, the releases the
    console can flash, newest first: non-bench releases with both an app
    image and a complete frame set. A gated type is present only when its
    gate is on."""
    sets = load_sets(state_dir)
    listing: dict[str, list[dict[str, Any]]] = {}
    for hardware_type in hardware.available_types():
        if not usable_type(hardware_type):
            continue
        release_doc = registry.load_registry(state_dir, hardware_type)
        items: list[dict[str, Any]] = []
        by_build = sorted(release_doc["releases"], key=lambda r: r["build"], reverse=True)
        for release in by_build:
            tag = release["version"]
            entry = sets.get(hardware_type, {}).get(tag)
            if entry is None or _release_app(state_dir, release_doc, tag) is None:
                continue
            if _manifest_of(state_dir, hardware_type, tag, entry, release) is None:
                continue
            items.append({
                "version": tag, "released_at": release["released_at"],
                "size": release["size"], "sha256": release["sha256"],
            })
        listing[hardware_type] = items
    return listing
