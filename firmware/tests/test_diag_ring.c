/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the failed-wake ring blob and the stage
 * breadcrumb.
 *
 *   cc -Wall -Wextra -std=c11 main/diag_ring.c main/diag_format.c \
 *      tests/test_diag_ring.c -o /tmp/tdr && /tmp/tdr
 */
/* HOST_TEST_DEPS: diag_format.c */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/diag_ring.h"

static void round_trip_keeps_order_and_values(void)
{
    fp_diag_ring_t a, b;
    uint8_t blob[FP_DIAG_RING_BLOB_LEN];
    fp_diag_ring_clear(&a);
    assert(fp_diag_ring_push(&a, "wifi", 1));
    assert(fp_diag_ring_push(&a, "download", 300));
    assert(fp_diag_ring_encode(&a, blob, sizeof blob) == FP_DIAG_RING_BLOB_LEN);
    assert(fp_diag_ring_decode(&b, blob, sizeof blob));
    assert(b.count == 2);
    assert(strcmp(FP_DIAG_STEPS[b.step[0]], "wifi") == 0 && b.backoff[0] == 1);
    assert(strcmp(FP_DIAG_STEPS[b.step[1]], "download") == 0);
    assert(b.backoff[1] == 300);
}

static void a_full_ring_drops_the_oldest(void)
{
    fp_diag_ring_t r;
    int i;
    fp_diag_ring_clear(&r);
    for (i = 0; i < FP_DIAG_RING_IN + 2; i++) {
        assert(fp_diag_ring_push(&r, "http", (uint32_t)i));
    }
    assert(r.count == FP_DIAG_RING_IN);
    assert(r.backoff[0] == 2);
    assert(r.backoff[FP_DIAG_RING_IN - 1] == FP_DIAG_RING_IN + 1);
}

static void unknown_steps_are_refused_and_backoff_is_clamped(void)
{
    fp_diag_ring_t r;
    fp_diag_ring_clear(&r);
    assert(!fp_diag_ring_push(&r, "HomeNetwork", 1));
    assert(!fp_diag_ring_push(&r, NULL, 1));
    assert(r.count == 0);
    assert(fp_diag_ring_push(&r, "ota", 1000000));
    assert(r.backoff[0] == FP_DIAG_BACKOFF_MAX);
}

static void a_damaged_blob_reads_as_an_empty_ring(void)
{
    fp_diag_ring_t r;
    uint8_t blob[FP_DIAG_RING_BLOB_LEN];
    fp_diag_ring_clear(&r);
    fp_diag_ring_push(&r, "verify", 4);
    fp_diag_ring_encode(&r, blob, sizeof blob);

    blob[3] ^= 0x01; /* backoff byte: CRC mismatch */
    assert(!fp_diag_ring_decode(&r, blob, sizeof blob) && r.count == 0);

    fp_diag_ring_push(&r, "verify", 4);
    fp_diag_ring_encode(&r, blob, sizeof blob);
    blob[0] = 2; /* unknown version */
    assert(!fp_diag_ring_decode(&r, blob, sizeof blob) && r.count == 0);

    assert(!fp_diag_ring_decode(&r, blob, sizeof blob - 1));
    assert(!fp_diag_ring_decode(&r, NULL, FP_DIAG_RING_BLOB_LEN));

    memset(blob, 0xFF, sizeof blob); /* erased flash */
    assert(!fp_diag_ring_decode(&r, blob, sizeof blob) && r.count == 0);
}

static void the_ring_fills_a_snapshot_newest_last(void)
{
    fp_diag_ring_t r;
    fp_diag_t d = fp_diag_unknown();
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_ring_clear(&r);
    fp_diag_ring_push(&r, "wifi", 1);
    fp_diag_ring_push(&r, "status", 2);
    fp_diag_ring_to_snapshot(&r, &d);
    fp_diag_format(out, sizeof out, &d);
    assert(strcmp(out, "v=1;fw=wifi:1,status:2") == 0);
}

static void the_breadcrumb_survives_only_when_intact(void)
{
    fp_diag_crumb_t c;
    memset(&c, 0xA7, sizeof c); /* RTC contents after a power loss */
    assert(strcmp(fp_diag_crumb_stage(&c), "none") == 0);

    fp_diag_crumb_set(&c, fp_diag_stage_index("download"));
    assert(strcmp(fp_diag_crumb_stage(&c), "download") == 0);

    c.stage = (uint32_t)fp_diag_stage_index("blit"); /* torn write */
    assert(strcmp(fp_diag_crumb_stage(&c), "none") == 0);

    fp_diag_crumb_set(&c, -1); /* refused, unchanged */
    assert(strcmp(fp_diag_crumb_stage(&c), "none") == 0);
    assert(strcmp(fp_diag_crumb_stage(NULL), "none") == 0);
    assert(fp_diag_stage_index("boot") == 1);
    assert(fp_diag_stage_index("kitchen") == -1);
}

int main(void)
{
    round_trip_keeps_order_and_values();
    a_full_ring_drops_the_oldest();
    unknown_steps_are_refused_and_backoff_is_clamped();
    a_damaged_blob_reads_as_an_empty_ring();
    the_ring_fills_a_snapshot_newest_last();
    the_breadcrumb_survives_only_when_intact();
    printf("test_diag_ring: all passed\n");
    return 0;
}
