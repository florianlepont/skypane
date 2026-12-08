/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "diag_ring.h"

#include <string.h>

#define CRUMB_MAGIC 0x44494147u /* "DIAG" */

void fp_diag_ring_clear(fp_diag_ring_t *ring)
{
    if (ring) {
        memset(ring, 0, sizeof *ring);
    }
}

static int step_index(const char *step)
{
    size_t i;
    if (step == NULL) {
        return -1;
    }
    for (i = 0; i < FP_DIAG_STEP_COUNT; i++) {
        if (strcmp(FP_DIAG_STEPS[i], step) == 0) {
            return (int)i;
        }
    }
    return -1;
}

bool fp_diag_ring_push(fp_diag_ring_t *ring, const char *step,
                       uint32_t backoff)
{
    int idx = step_index(step);
    if (ring == NULL || idx < 0) {
        return false;
    }
    if (ring->count >= FP_DIAG_RING_IN) {
        memmove(&ring->step[0], &ring->step[1], FP_DIAG_RING_IN - 1);
        memmove(&ring->backoff[0], &ring->backoff[1],
                (FP_DIAG_RING_IN - 1) * sizeof ring->backoff[0]);
        ring->count = FP_DIAG_RING_IN - 1;
    }
    ring->step[ring->count] = (uint8_t)idx;
    ring->backoff[ring->count] =
        (uint16_t)(backoff > FP_DIAG_BACKOFF_MAX ? FP_DIAG_BACKOFF_MAX : backoff);
    ring->count++;
    return true;
}

/* CRC-32 (IEEE 802.3, reflected, init and final xor 0xFFFFFFFF), bitwise:
 * the blob is 30 bytes, so no table is worth its flash. */
static uint32_t crc32(const uint8_t *p, size_t n)
{
    uint32_t crc = 0xFFFFFFFFu;
    size_t i;
    int b;
    for (i = 0; i < n; i++) {
        crc ^= p[i];
        for (b = 0; b < 8; b++) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

size_t fp_diag_ring_encode(const fp_diag_ring_t *ring, uint8_t *out,
                           size_t cap)
{
    size_t i, pos = 2;
    uint32_t crc;
    if (ring == NULL || out == NULL || cap < FP_DIAG_RING_BLOB_LEN) {
        return 0;
    }
    memset(out, 0, FP_DIAG_RING_BLOB_LEN);
    out[0] = FP_DIAG_RING_BLOB_VERSION;
    out[1] = ring->count > FP_DIAG_RING_IN ? FP_DIAG_RING_IN : ring->count;
    for (i = 0; i < out[1]; i++) {
        out[pos++] = ring->step[i];
        out[pos++] = (uint8_t)(ring->backoff[i] & 0xFFu);
        out[pos++] = (uint8_t)(ring->backoff[i] >> 8);
    }
    pos = FP_DIAG_RING_BLOB_LEN - 4u;
    crc = crc32(out, pos);
    for (i = 0; i < 4; i++) {
        out[pos + i] = (uint8_t)(crc >> (8u * i));
    }
    return FP_DIAG_RING_BLOB_LEN;
}

bool fp_diag_ring_decode(fp_diag_ring_t *ring, const uint8_t *blob,
                         size_t len)
{
    size_t i, pos = 2;
    uint32_t stored = 0;
    if (ring == NULL) {
        return false;
    }
    fp_diag_ring_clear(ring);
    if (blob == NULL || len != FP_DIAG_RING_BLOB_LEN
        || blob[0] != FP_DIAG_RING_BLOB_VERSION || blob[1] > FP_DIAG_RING_IN) {
        return false;
    }
    for (i = 0; i < 4; i++) {
        stored |= (uint32_t)blob[FP_DIAG_RING_BLOB_LEN - 4u + i] << (8u * i);
    }
    if (stored != crc32(blob, FP_DIAG_RING_BLOB_LEN - 4u)) {
        return false;
    }
    for (i = 0; i < blob[1]; i++) {
        if (blob[pos] >= FP_DIAG_STEP_COUNT) {
            fp_diag_ring_clear(ring);
            return false;
        }
        ring->step[i] = blob[pos];
        ring->backoff[i] = (uint16_t)(blob[pos + 1] | (blob[pos + 2] << 8));
        pos += 3;
    }
    ring->count = blob[1];
    return true;
}

void fp_diag_ring_to_snapshot(const fp_diag_ring_t *ring, fp_diag_t *d)
{
    int i;
    if (ring == NULL || d == NULL) {
        return;
    }
    d->ring_len = ring->count > FP_DIAG_RING_IN ? FP_DIAG_RING_IN : ring->count;
    for (i = 0; i < d->ring_len; i++) {
        d->ring_step[i] = FP_DIAG_STEPS[ring->step[i] % FP_DIAG_STEP_COUNT];
        d->ring_backoff[i] = ring->backoff[i];
    }
}

int fp_diag_stage_index(const char *stage)
{
    size_t i;
    if (stage == NULL) {
        return -1;
    }
    for (i = 0; i < FP_DIAG_STAGE_COUNT; i++) {
        if (strcmp(FP_DIAG_STAGES[i], stage) == 0) {
            return (int)i;
        }
    }
    return -1;
}

static uint32_t crumb_checksum(uint32_t stage)
{
    return (CRUMB_MAGIC ^ 0x5A17C3E9u) ^ (stage * 0x9E3779B1u);
}

void fp_diag_crumb_set(fp_diag_crumb_t *crumb, int stage_index)
{
    if (crumb == NULL || stage_index < 0
        || stage_index >= (int)FP_DIAG_STAGE_COUNT) {
        return;
    }
    crumb->stage = (uint32_t)stage_index;
    crumb->checksum = crumb_checksum(crumb->stage);
    crumb->magic = CRUMB_MAGIC;
}

const char *fp_diag_crumb_stage(const fp_diag_crumb_t *crumb)
{
    if (crumb == NULL || crumb->magic != CRUMB_MAGIC
        || crumb->stage >= FP_DIAG_STAGE_COUNT
        || crumb->checksum != crumb_checksum(crumb->stage)) {
        return FP_DIAG_STAGES[0];
    }
    return FP_DIAG_STAGES[crumb->stage];
}
