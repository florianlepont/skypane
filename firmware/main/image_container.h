/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Reader for the image container the server sends to the frame, with no
 * ESP-IDF in it so it can be tested on a host.
 *
 * Wire layout (little endian, 24 bytes): "SPIM", version (1), header_len
 * (>= 24, extra bytes are skipped), flags (must be 0), width, height,
 * pixel_format (1 = packed 4 bpp), palette_id (1), reserved (0),
 * payload_len (= ceil(width * height / 2)), crc32 of the payload.
 *
 * A body without the magic whose length is exactly ceil(panel_w * panel_h / 2)
 * is the legacy raw form. A body that starts with the magic is never legacy.
 *
 * Version 2 (header_len 28, flags exactly 1) appends a u32 compressed_len and
 * carries the payload as a raw deflate stream; payload_len and crc32 still
 * describe the uncompressed pixels. imgc_parse only frames such a body and
 * answers IMGC_V2_BODY with payload NULL, so a caller that does not decode
 * can never draw compressed bytes. imgc_decode then inflates it into a
 * caller buffer of exactly payload_len bytes through an injected function
 * (the host test uses zlib, the device the ROM routine).
 *
 * The reader is handed no display buffer: it only validates and returns a
 * view into the caller's body, so validation always precedes any pixel copy.
 * The CRC detects corruption only, it does not authenticate the body. */

typedef enum {
    IMGC_OK = 0,          /* valid container                              */
    IMGC_LEGACY_OK,       /* valid legacy raw body                        */
    IMGC_ERR_ARG,         /* NULL out, zero panel size, NULL body, len > 0 */
    IMGC_ERR_TRUNCATED,   /* shorter than the magic or the fixed header   */
    IMGC_ERR_MAGIC,       /* no magic and not the legacy size             */
    IMGC_ERR_HEADER_LEN,  /* header_len < 24 or past the end of the body  */
    IMGC_ERR_VERSION,
    IMGC_ERR_FLAGS,
    IMGC_ERR_RESERVED,
    IMGC_ERR_FORMAT,      /* pixel_format not supported                   */
    IMGC_ERR_PALETTE,
    IMGC_ERR_DIMENSIONS,  /* header size differs from the panel           */
    IMGC_ERR_LENGTH,      /* payload_len or total length inconsistent     */
    IMGC_ERR_CRC,
    IMGC_V2_BODY,         /* framed v2 body, still to be passed to imgc_decode */
    IMGC_ERR_INFLATE,     /* stream failed, or gave other than payload_len bytes */
} imgc_status_t;

typedef struct {
    const uint8_t *payload; /* points into the body passed to imgc_parse;
                               NULL for a v2 body until it is decoded */
    size_t payload_len;     /* uncompressed length */
    const uint8_t *stream;  /* v2 only: the deflate stream inside the body */
    size_t stream_len;
    uint32_t crc;           /* v2 only: crc32 of the uncompressed payload */
    uint8_t palette_id;
    bool legacy;
} imgc_view_t;

/* Validates `body` for a panel of panel_w x panel_h pixels. `*out` is zeroed
 * on every non-success return (and on success of either kind it is filled).
 * A NULL body is treated as an empty one when len is 0. */
imgc_status_t imgc_parse(const uint8_t *body, size_t len, uint32_t panel_w,
                         uint32_t panel_h, imgc_view_t *out);

/* Inflates the raw deflate stream `in` into `out` of exactly out_len bytes.
 * Must never write past out_len. Returns the number of bytes produced when the
 * stream ended cleanly having consumed all of `in`, or a negative value on
 * any error, on truncated input, or when the output would exceed out_len. */
typedef int64_t (*imgc_inflate_fn)(void *ctx, uint8_t *out, size_t out_len,
                                   const uint8_t *in, size_t in_len);

/* Decodes a view that imgc_parse answered with IMGC_V2_BODY into `out`, whose
 * capacity out_cap must equal view->payload_len. Requires the inflate to give
 * exactly payload_len bytes and the CRC-32 of them to match. Returns IMGC_OK,
 * IMGC_ERR_ARG, IMGC_ERR_INFLATE or IMGC_ERR_CRC; on any failure the content
 * of `out` must be discarded. */
imgc_status_t imgc_decode(const imgc_view_t *view, uint8_t *out, size_t out_cap,
                          imgc_inflate_fn inflate, void *ctx);

/* Reflected CRC-32 (polynomial 0xEDB88320, init and final xor 0xFFFFFFFF),
 * the same value zlib.crc32 produces. */
uint32_t imgc_crc32(const uint8_t *data, size_t len);
