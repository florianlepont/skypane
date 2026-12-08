/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Pure storage formats behind the X-Diag header.
 *
 * - The failed-wake ring: the last FP_DIAG_RING_IN failed wakes (step
 *   token, backoff count), newest last, kept in NVS as one small blob
 *   with a version byte and a CRC-32 so a torn or foreign blob reads as
 *   an empty ring instead of garbage.
 * - The stage breadcrumb: the stage the wake was in, kept in RTC memory
 *   that is not initialised at reset, with a magic and a checksum so the
 *   random contents after a power loss read as "none".
 *
 * No ESP-IDF, no I/O: host-compilable and tested in
 * tests/test_diag_ring.c. The ESP-IDF glue is diag_state.c. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "diag_format.h"

#define FP_DIAG_RING_BLOB_VERSION 1u
/* version, count, FP_DIAG_RING_IN x (step, backoff low, backoff high), CRC-32 */
#define FP_DIAG_RING_BLOB_LEN (2u + 3u * FP_DIAG_RING_IN + 4u)
#define FP_DIAG_BACKOFF_MAX 65535u

typedef struct {
    uint8_t count;
    uint8_t step[FP_DIAG_RING_IN];     /* index into FP_DIAG_STEPS */
    uint16_t backoff[FP_DIAG_RING_IN]; /* consecutive-failure count */
} fp_diag_ring_t;

void fp_diag_ring_clear(fp_diag_ring_t *ring);

/* Appends one failed wake, dropping the oldest when full. A step token
 * outside FP_DIAG_STEPS is refused (false, ring unchanged); the backoff is
 * clamped to FP_DIAG_BACKOFF_MAX. */
bool fp_diag_ring_push(fp_diag_ring_t *ring, const char *step,
                       uint32_t backoff);

/* Writes the blob; returns FP_DIAG_RING_BLOB_LEN, or 0 when cap is short. */
size_t fp_diag_ring_encode(const fp_diag_ring_t *ring, uint8_t *out,
                           size_t cap);

/* Reads a blob. Any wrong length, version, count, CRC or step index gives
 * an empty ring and false. */
bool fp_diag_ring_decode(fp_diag_ring_t *ring, const uint8_t *blob,
                         size_t len);

/* Copies the ring into a snapshot's ring fields (tokens, newest last). */
void fp_diag_ring_to_snapshot(const fp_diag_ring_t *ring, fp_diag_t *d);

/* Index of a token in FP_DIAG_STAGES, or -1. */
int fp_diag_stage_index(const char *stage);

typedef struct {
    uint32_t magic;
    uint32_t stage; /* index into FP_DIAG_STAGES */
    uint32_t checksum;
} fp_diag_crumb_t;

void fp_diag_crumb_set(fp_diag_crumb_t *crumb, int stage_index);

/* The stage token the crumb holds, or "none" when it fails its magic,
 * checksum or range check. Never NULL. */
const char *fp_diag_crumb_stage(const fp_diag_crumb_t *crumb);
