/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Fail-closed decode of a version 2 image container body.
 *
 * The sequence (allocate the output buffer, allocate the decompressor state,
 * inflate, exact length, CRC, free) is one pure function over injected
 * operations, so every failure path is host-tested with failing fakes. The
 * device operations (PSRAM output buffer, heap decompressor state, the ESP32-S3
 * ROM inflate) sit behind ESP_PLATFORM at the end of image_inflate.c.
 *
 * The decompressor state is about 11 KB and is never placed on a task stack. */
#pragma once
#include <stddef.h>
#include <stdint.h>

#include "image_container.h"

typedef struct {
    /* Output buffer of exactly len bytes, or NULL. */
    uint8_t *(*alloc_out)(size_t len);
    void (*free_out)(uint8_t *buf);
    /* Opaque decompressor state, or NULL; handed to `inflate` as its ctx. */
    void *(*alloc_state)(void);
    void (*free_state)(void *state);
    imgc_inflate_fn inflate;
} fp_v2_ops_t;

typedef enum {
    FP_V2_OK = 0,
    FP_V2_ERR_ARG,          /* bad arguments or a view that is not a framed v2 body */
    FP_V2_ERR_ALLOC_OUT,    /* the output buffer could not be allocated */
    FP_V2_ERR_ALLOC_STATE,  /* the decompressor state could not be allocated */
    FP_V2_ERR_INFLATE,      /* the stream failed or gave other than payload_len bytes */
    FP_V2_ERR_CRC,          /* the decoded payload does not match its CRC-32 */
} fp_v2_status_t;

/* Decodes the framed v2 body `view` (imgc_parse answered IMGC_V2_BODY) into a
 * new buffer of exactly expected_len bytes, which must equal
 * view->payload_len. On FP_V2_OK `*out` is that buffer and the caller owns it
 * (release it with ops->free_out). On every other return `*out` is NULL and
 * everything this function allocated has been freed; the caller's download
 * buffer is not touched. */
fp_v2_status_t fp_v2_decode_run(const fp_v2_ops_t *ops,
                                const imgc_view_t *view, size_t expected_len,
                                uint8_t **out);

#if defined(ESP_PLATFORM)
/* The device operations: output in PSRAM, decompressor state on the heap,
 * inflate by the ROM routine over the whole stream at once. */
const fp_v2_ops_t *fp_v2_device_ops(void);
#endif
