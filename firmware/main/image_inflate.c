/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "image_inflate.h"

static int ops_complete(const fp_v2_ops_t *ops)
{
    return ops != NULL && ops->alloc_out != NULL && ops->free_out != NULL &&
           ops->alloc_state != NULL && ops->free_state != NULL &&
           ops->inflate != NULL;
}

static fp_v2_status_t status_from_decode(imgc_status_t st)
{
    switch (st) {
    case IMGC_OK:
        return FP_V2_OK;
    case IMGC_ERR_INFLATE:
        return FP_V2_ERR_INFLATE;
    case IMGC_ERR_CRC:
        return FP_V2_ERR_CRC;
    default:
        return FP_V2_ERR_ARG;
    }
}

fp_v2_status_t fp_v2_decode_run(const fp_v2_ops_t *ops,
                                const imgc_view_t *view, size_t expected_len,
                                uint8_t **out)
{
    if (out == NULL) {
        return FP_V2_ERR_ARG;
    }
    *out = NULL;
    if (!ops_complete(ops) || view == NULL || view->legacy ||
        view->stream == NULL || expected_len == 0 ||
        view->payload_len != expected_len) {
        return FP_V2_ERR_ARG;
    }
    uint8_t *buf = ops->alloc_out(expected_len);
    if (buf == NULL) {
        return FP_V2_ERR_ALLOC_OUT;
    }
    void *state = ops->alloc_state();
    if (state == NULL) {
        ops->free_out(buf);
        return FP_V2_ERR_ALLOC_STATE;
    }
    /* imgc_decode requires exactly expected_len bytes from the inflate and a
     * matching CRC-32 before it answers OK. */
    imgc_status_t st = imgc_decode(view, buf, expected_len, ops->inflate, state);
    ops->free_state(state);
    if (st != IMGC_OK) {
        ops->free_out(buf);
        return status_from_decode(st);
    }
    *out = buf;
    return FP_V2_OK;
}

#if defined(ESP_PLATFORM)
#include "esp_heap_caps.h"
#include "miniz.h"

/* The output buffer is exactly the packed panel size, in PSRAM like the
 * download buffer. */
static uint8_t *device_alloc_out(size_t len)
{
    return heap_caps_malloc(len, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
}

static void device_free_out(uint8_t *buf)
{
    heap_caps_free(buf);
}

/* The decompressor state is large; it lives on the heap, never on the main
 * task stack. A failed allocation is a decode failure, not a crash. */
static void *device_alloc_state(void)
{
    return heap_caps_malloc(sizeof(tinfl_decompressor), MALLOC_CAP_8BIT);
}

static void device_free_state(void *state)
{
    heap_caps_free(state);
}

/* One ROM tinfl_decompress call over the whole raw deflate stream into the
 * whole output (no zlib header, no dictionary window). Returns the byte count
 * only when the stream ended cleanly having consumed every input byte. */
static int64_t device_inflate(void *state, uint8_t *out, size_t out_len,
                              const uint8_t *in, size_t in_len)
{
    tinfl_decompressor *d = state;
    tinfl_init(d);
    size_t in_used = in_len;
    size_t out_used = out_len;
    tinfl_status st = tinfl_decompress(d, in, &in_used, out, out, &out_used,
                                       TINFL_FLAG_USING_NON_WRAPPING_OUTPUT_BUF);
    if (st != TINFL_STATUS_DONE || in_used != in_len) {
        return -1;
    }
    return (int64_t)out_used;
}

const fp_v2_ops_t *fp_v2_device_ops(void)
{
    static const fp_v2_ops_t ops = {
        device_alloc_out, device_free_out, device_alloc_state,
        device_free_state, device_inflate,
    };
    return &ops;
}
#endif /* ESP_PLATFORM */
