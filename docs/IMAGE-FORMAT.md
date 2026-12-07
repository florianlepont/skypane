# Image container format

## Overview

The server can send a frame its image either as the legacy raw body or inside
a small versioned container. The container is a fixed 24-byte little-endian
header followed by the packed pixel payload. The pixel buffer stays the
canonical artifact; the container is only a framing added when a body is
served. Reference implementations: `server/image_container.py` (encoder and
decoder) and `firmware/main/image_container.[ch]` (pure C reader, no ESP-IDF
dependency).

## Announcement

A frame announces what it can read with a request header on the display poll:

    X-Img-Fmt: <n>

`n` is the highest container version the frame reads.

- The server never requires the header.
- A value of 1 to 3 ASCII digits with a non-zero value is an announcement.
- A version above the server's maximum selects the server's maximum. The
  server otherwise serves the highest version it supports that is not above
  the announced one.
- Absent, empty, malformed, zero, non-numeric or longer than 3 digits all mean
  legacy raw.
- The announcement is per request only. It is not stored in device state, the
  registry or the fleet database, so a legacy frame's recorded state cannot
  change.

## Header

Struct format `<4sBBHHHBBHII`, 24 bytes, every field naturally aligned.

| Offset | Size | Field        | Type  | Meaning |
|-------:|-----:|--------------|-------|---------|
| 0      | 4    | magic        | 4s    | ASCII `SPIM` |
| 4      | 1    | version      | u8    | container version, 1 |
| 5      | 1    | header_len   | u8    | at least 24 |
| 6      | 2    | flags        | u16   | must be 0 in v1 |
| 8      | 2    | width        | u16   | pixels |
| 10     | 2    | height       | u16   | pixels |
| 12     | 1    | pixel_format | u8    | 1 |
| 13     | 1    | palette_id   | u8    | 1 |
| 14     | 2    | reserved     | u16   | must be 0 |
| 16     | 4    | payload_len  | u32   | see Lengths |
| 20     | 4    | crc32        | u32   | see Lengths |

## v1 values and palette registry

- version 1.
- header_len 24. A reader skips `header_len - 24` extra bytes (a future minor
  extension) but never reads past the buffer.
- pixel_format 1 is packed 4 bits per pixel, high nibble first.
- palette_id 1 is the Spectra 6 controller nibble codes: 0 black, 1 white,
  2 yellow, 3 red, 5 blue, 6 green. The palette is an id into a registry held
  as constants in the server and the firmware, not RGB values inside each
  image.

## Flags

Bit 0 is reserved for future compression and must be 0 in v1. A reader
rejects any set flag bit. There is no compression in v1 (see Version 2).

## Lengths and checksum

- `payload_len` must equal `ceil(width * height / 2)`. It equals
  `width * height / 2` for even pixel counts; an odd count pads one nibble.
  For 1200x1600 the payload is 960,000 bytes and the whole body 960,024 bytes.
- The whole body length must equal `header_len + payload_len`.
- `crc32` is the standard CRC-32 (`zlib.crc32`, polynomial reflected
  0xEDB88320) of the payload only.
- The CRC detects corruption. It is not authenticity. The SHA-256 of the whole
  served file stays the check the device already performs.

## Legacy raw format

A body with no `SPIM` magic whose length is exactly
`ceil(panel_w * panel_h / 2)` (960,000 bytes for 1200x1600) is the legacy raw
form: the payload alone, palette 1. A body that starts with `SPIM` is never
treated as legacy. This is unambiguous: the bytes `SPIM` are the nibbles
5, 3, 5, 0, 4, 9, 4, 13, and 4, 9 and 13 are not Spectra 6 codes, so no valid
legacy image starts with the magic.

## Reader validation order

The reader takes the received bytes and the panel width and height, returns a
validated view (payload pointer, length, palette id) or an error, and never
touches a display buffer. Checks run in this order; the first failure wins.
Error classes are shared by the Python decoder and the C reader
(`IMGC_ERR_*`):

1. argument: invalid panel size or arguments.
2. If the body starts with `SPIM`:
   1. truncated: shorter than the 24-byte header.
   2. header_len: below 24 or beyond the body length.
   3. version: not 1 (or 2, see Version 2).
   4. flags: any bit set.
   5. reserved: not 0.
   6. pixel_format: not 1.
   7. palette: not 1.
   8. dimensions: width or height differs from the panel.
   9. length: `payload_len` is not the expected size, or the body length is not
      `header_len + payload_len`.
   10. crc: payload checksum mismatch.
3. Otherwise, a body of exactly the legacy size is accepted as legacy.
4. truncated: shorter than the magic.
5. magic: neither a container nor the legacy size.

The C reader performs the length arithmetic in 64 bits so that
`header_len + payload_len` cannot wrap.

## Hash and URL

The advertised `image_hash` and the content-addressed `/img/<sha256>.bin` path
keep their meaning: SHA-256 over the exact bytes served, header included. When
a frame switches format its hash changes, which costs that frame one extra
full refresh once. This is accepted. The canonical artifact the renderer
produces remains the pixel buffer; the container is applied at serve time.

## Version 2: compressed payload

Version 2 is the v1 header with one extension field and the payload sent as a
raw deflate stream (RFC 1951, no zlib or gzip wrapper).

| Offset | Size | Field          | Type | Meaning |
|-------:|-----:|----------------|------|---------|
| 0..23  | 24   | v1 fields      |      | as v1, with the differences below |
| 4      | 1    | version        | u8   | 2 |
| 5      | 1    | header_len     | u8   | 28 |
| 6      | 2    | flags          | u16  | bit 0 set: the payload is a raw deflate stream |
| 24     | 4    | compressed_len | u32  | length of the deflate stream, at most 524288 |

`payload_len` and `crc32` still describe the uncompressed payload, so their
meaning is the same as in v1. The whole body length equals
`header_len + compressed_len`.

Reader rules:

- Allocate an output buffer of exactly `payload_len` bytes (it must equal
  `ceil(width * height / 2)`). Inflating must produce exactly `payload_len`
  bytes and consume exactly `compressed_len` bytes, then the CRC-32 of the
  output must match. Any failure is a verify failure and the image is not
  shown.
- `compressed_len` above 524288, or a body length other than
  `header_len + compressed_len`, is a length failure.
- A reader still rejects any flag bit it does not know, and rejects bit 0 in a
  version 1 header.
- A version 2 header whose flag bit 0 is clear is rejected.

Negotiation: a frame announces `X-Img-Fmt: 2` only if its firmware can read
version 2. The server then serves version 2 only when compression saves at
least a quarter (`compressed_len * 4 <= payload_len * 3`) and the stream fits
the cap of 524288 bytes; otherwise it serves version 1 to that frame. Frames
that announce 1, or nothing, are unaffected.

Hash: `image_hash` is the SHA-256 of the served bytes. The first poll after a
frame starts announcing 2 therefore sees a new hash and redraws once. A change
of the server's deflate output for the same panel would do the same; a test
pins the compressed bytes of a fixture panel so such a change fails CI.

Deflate parameters (deterministic, so the same panel always gives the same
bytes): level 9, window bits -15 (raw), memLevel 8, default strategy, no
preset dictionary.

Frame behaviour (version 2, behind a build switch):

- The Kconfig switch `SKYPANE_IMAGE_V2` is off by default and no board
  defaults file sets it; with it off the frame sends exactly the requests and
  handles every body exactly as described below for version 1.
- With the switch on, the frame announces `X-Img-Fmt: 2` only on the wakes
  where the shared day switch (`SKYPANE_LEVER_ARM`) lets the levers act, and
  only while the version 2 failure flag is clear; otherwise it announces 1.
  The decision is taken once per wake and the request header and the download
  length gate use the same value.
- With 2 announced, the length gate also accepts a body longer than the
  28-byte header and at most 28 + min(524288, `legacy_len * 3 / 4`) bytes,
  which is the server's own limit for sending a compressed body.
- After the radio is off, the frame inflates the stream with the ESP32-S3
  ROM routine into a second PSRAM buffer of exactly the panel size, checks the
  length and the CRC-32, frees the download buffer and only then draws. The
  decompressor state is allocated on the heap, never on the task stack, and a
  failed allocation is a version 2 failure like any other.
- A version 2 body that was fully received and fails any check keeps the last
  image on the glass, reports step `verify` and sets the sticky `imgfmt2_bad`
  flag, so the frame announces 1 from the next wake on (one step down, not to
  the raw image). Only an NVS erase or a later firmware release clears it.
  Version 1 and raw handling, including the existing `imgfmt_bad` flag, are
  unchanged. A network failure or truncated transfer never sets a flag.
- A frame whose announced version changes is served a different body, hence
  a different hash, and redraws once.

## Golden fixtures

`firmware/tests/fixtures/image_container/` holds small binary bodies, one per
decoder outcome, and `manifest.txt` listing the expected result for each. The
generator `generate_fixtures.py` is deterministic and the bytes are committed.
The Python decoder tests and the C host tests read the same files. The
full-size 1200x1600 image is not committed; the manifest carries its payload
CRC-32 and the SHA-256 of the whole container for both sides to compare.

## Firmware adoption (as built)

The reader is linked into the device firmware and runs on every download.
Nothing here has been published or flashed yet; it ships with the next
signed firmware release.

- Download buffer and length gate: the buffer is 960,256 bytes (the raw
  image plus 256 bytes of header room). A body is accepted only when its
  length is exactly the raw size or a plausible container length within that
  cap; anything else is rejected before the hash is compared.
- The SHA-256 covers every received byte, header included, and must match
  the advertised `image_hash`.
- After the radio is off and before any pixel reaches the panel, the frame
  runs the reader over the received body. A reader failure frees the buffer,
  keeps the last image on the glass, leaves the stored hash untouched,
  reports step `verify` and sets the sticky `imgfmt_bad` flag.
- Announcement: the frame sends `X-Img-Fmt: 1` on the display request only,
  and only while the `imgfmt_bad` flag is clear. A fully received body that
  fails the length gate or the hash after the container was announced sets
  the flag too; a network failure or truncated transfer never does. While
  the flag is set the frame sends no `X-Img-Fmt` and receives the raw image.
  Only an NVS erase or a later firmware release clears it.
- Hardware claim: the frame also sends `X-Hw-Type: <key>` (for the EE02
  build, `xiao-ee02-13in3-spectra6`) on the display request only. The server
  treats it as a claim, never as identity: the type always comes from the
  fleet database. A well-formed claim that differs from the assigned type
  withdraws both the firmware offer and the container, so the frame gets the
  raw image and no offer. A missing or malformed header is served exactly as
  before, and the claim is never stored.
- A frame that switches format sees one extra full refresh, on the first
  wake that downloads a container (the hash of the served bytes changes);
  afterwards the hash-skip applies again.
- A refused token or enrolment (`auth`, `enrol`) no longer draws the NO
  CONNECTION screen; the last image stays and the frame backs off.
