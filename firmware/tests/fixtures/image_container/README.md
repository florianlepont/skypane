# Image container golden fixtures

Small binary bodies, one per decoder outcome (valid, legacy and every
rejection class), plus `manifest.txt` listing the expected result of each.

Regenerate with:

    python3 firmware/tests/fixtures/image_container/generate_fixtures.py

The generator is deterministic and the bytes are committed, so the Python
decoder tests and the C reader tests read identical files. Each case line in
`manifest.txt` is `<file> <expected> <palette_id> <payload_len>`, optionally
followed by `panel_override <w> <h>`; without an override the panel is the
size on the `panel` line. The full-size 1200x1600 image is not committed:
the manifest carries its payload CRC-32 and the SHA-256 of the whole
container so both sides can regenerate and compare it.

## Version 2 fixtures

`valid_v2_8x4.bin` is made by the server encoder (`encode_container_v2`) and
decodes to the same payload as `valid_v1_8x4.bin`. The five `bad_v2_*` files
are framed by the generator around streams it deflates with the server's
parameters:

- `bad_v2_truncated_stream` the deflate stream is cut short (inflate failure)
- `bad_v2_output_short` the stream inflates to fewer than `payload_len` bytes
- `bad_v2_output_long` the stream would inflate far past `payload_len`
  (decompression bomb); the C test also checks a guard region after the
  output buffer stays untouched
- `bad_v2_crc` right length, wrong CRC-32
- `bad_v2_compressed_len_past_buffer` `compressed_len` beyond the body

In the manifest a v2 case is decoded before its class is compared, so `ok`,
`inflate` and `crc` describe the outcome of parse plus decode. The over-cap
`compressed_len` (above 524288) is built inside the tests instead of being
committed.

`bad_version.bin` now frames version 3: version 2 is a supported version, so
the "unknown version" case moved up.
