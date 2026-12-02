# SPDX-License-Identifier: AGPL-3.0-only
"""A small, independent reader for the ESP-IDF non-volatile storage format
(version 2), for tests: it reads the items a page of the `secret` partition
holds back out of the bytes found on a chip.

It shares no code with the browser-side builder (`nvs-image.js`): the page
layout, the entry-state bitmap and the CRC rules are written here again from
the format itself, so a mistake in one would not be repeated by the other.
Only strings and the namespace marker are understood, which is all the secret
partition holds; anything else raises `NvsError`.
"""
import collections
import struct
import zlib

PAGE_BYTES = 4096
HEADER_BYTES = 32
BITMAP_BYTES = 32
ENTRY_BYTES = 32
ENTRIES_PER_PAGE = 126

_PAGE_ACTIVE = 0xFFFFFFFE
_VERSION_2 = 0xFE
_TYPE_U8 = 0x01
_TYPE_STRING = 0x21
_CHUNK_NONE = 0xFF
_STATE_EMPTY = 0b11
_STATE_WRITTEN = 0b10

Item = collections.namedtuple("Item", "namespace key value")


class NvsError(ValueError):
    """The bytes are not a well-formed page of what this reader supports."""


def _crc(data):
    # The format's checksum starts from all ones; zlib's start value is the
    # complement of its register, hence the same constant here.
    return zlib.crc32(data, 0xFFFFFFFF)


def _entry_state(bitmap, index):
    return (bitmap[index // 4] >> ((index % 4) * 2)) & 0b11


def _read_header(image):
    state, sequence = struct.unpack_from("<II", image, 0)
    if state != _PAGE_ACTIVE:
        raise NvsError("first page is not active")
    if image[8] != _VERSION_2:
        raise NvsError("not a version 2 page")
    if sequence != 0:
        raise NvsError("unexpected page sequence")
    stored = struct.unpack_from("<I", image, 28)[0]
    if _crc(image[4:28]) != stored:
        raise NvsError("page header checksum")


def _entry(image, index):
    start = HEADER_BYTES + BITMAP_BYTES + index * ENTRY_BYTES
    return image[start:start + ENTRY_BYTES]


def _check_entry_crc(entry):
    stored = struct.unpack_from("<I", entry, 4)[0]
    if _crc(entry[0:4] + entry[8:32]) != stored:
        raise NvsError("entry checksum")


def _key_of(entry):
    raw = entry[8:24]
    key = raw.split(b"\x00", 1)[0]
    if not key or any(byte != 0 for byte in raw[len(key):]):
        raise NvsError("malformed key")
    return key.decode("ascii")


def _string_value(image, index, entry):
    span = entry[2]
    size = struct.unpack_from("<H", entry, 24)[0]
    if size < 1 or span != 1 + -(-size // ENTRY_BYTES):
        raise NvsError("string span does not match its size")
    data = b"".join(_entry(image, index + 1 + n) for n in range(span - 1))[:size]
    if struct.unpack_from("<I", entry, 28)[0] != _crc(data):
        raise NvsError("string data checksum")
    if data[-1:] != b"\x00":
        raise NvsError("string is not terminated")
    return data[:-1].decode("utf-8")


def decode(image):
    """The `Item`s of the first page, in storage order. The namespace entry
    names the namespace of the strings after it. Raises `NvsError` for
    anything unexpected, including a non-erased byte after the first page."""
    image = bytes(image)
    if len(image) % PAGE_BYTES or len(image) < PAGE_BYTES:
        raise NvsError("size is not a whole number of pages")
    if set(image[PAGE_BYTES:]) - {0xFF}:
        raise NvsError("data after the first page")
    _read_header(image)
    bitmap = image[HEADER_BYTES:HEADER_BYTES + BITMAP_BYTES]
    namespaces = {}
    items = []
    index = 0
    while index < ENTRIES_PER_PAGE:
        state = _entry_state(bitmap, index)
        if state == _STATE_EMPTY:
            break
        if state != _STATE_WRITTEN:
            raise NvsError("unexpected entry state")
        entry = _entry(image, index)
        _check_entry_crc(entry)
        if entry[3] != _CHUNK_NONE:
            raise NvsError("unexpected chunk index")
        key = _key_of(entry)
        if entry[0] == 0 and entry[1] == _TYPE_U8:
            namespaces[entry[24]] = key
            index += 1
        elif entry[1] == _TYPE_STRING and entry[0] in namespaces:
            items.append(Item(namespaces[entry[0]], key, _string_value(image, index, entry)))
            index += entry[2]
        else:
            raise NvsError("unsupported entry")
    rest = [_entry_state(bitmap, n) for n in range(index, ENTRIES_PER_PAGE)]
    if any(state != _STATE_EMPTY for state in rest):
        raise NvsError("entries after the first gap")
    return items
