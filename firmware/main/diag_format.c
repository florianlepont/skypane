/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "diag_format.h"

#include <stdio.h>
#include <string.h>

/* The vocabularies; the agreement test reads these literals. */
const char *const FP_DIAG_STEPS[FP_DIAG_STEP_COUNT] = {
    "wifi", "http", "status", "json", "download", "verify", "blit", "auth",
    "enrol", "secret", "config", "reset", "deadline", "nvs", "ota",
};
const char *const FP_DIAG_STAGES[FP_DIAG_STAGE_COUNT] = {
    "none", "boot",
    "wifi", "http", "status", "json", "download", "verify", "blit", "auth",
    "enrol", "secret", "config", "reset", "deadline", "nvs", "ota",
};

typedef struct {
    char *out;
    size_t cap;
    size_t len;
} fp_buf_t;

fp_diag_t fp_diag_unknown(void)
{
    fp_diag_t d;
    memset(&d, 0, sizeof d);
    d.crash_stage = NULL;
    d.reset_reason = d.reset_count = d.heap_min = d.psram_min = -1;
    d.wifi_reason = d.wifi_channel = d.panel_busy = d.panel_driver = -1;
    d.wifi_refused = d.wifi_new = -1;
    d.ring_len = 0;
    return d;
}

static int fp_diag_in(const char *const *set, size_t n, const char *s)
{
    size_t i;
    if (s == NULL) {
        return 0;
    }
    for (i = 0; i < n; i++) {
        if (strcmp(set[i], s) == 0) {
            return 1;
        }
    }
    return 0;
}

static unsigned long long fp_diag_clamp(long long v, unsigned long long bound)
{
    unsigned long long u = (unsigned long long)v;
    return u > bound ? bound : u;
}

/* Keeps what snprintf wrote only when it fit whole; otherwise cuts the
 * buffer back to the previous key. */
static void fp_diag_commit(fp_buf_t *b, int n)
{
    if (n > 0 && b->len + (size_t)n < b->cap) {
        b->len += (size_t)n;
    } else {
        b->out[b->len] = '\0';
    }
}

static void fp_diag_uint(fp_buf_t *b, const char *key, long long v,
                         unsigned long long bound)
{
    int n;
    if (v < 0) {
        return;
    }
    n = snprintf(b->out + b->len, b->cap - b->len, ";%s=%llu", key,
                 fp_diag_clamp(v, bound));
    fp_diag_commit(b, n);
}

static void fp_diag_token(fp_buf_t *b, const char *key, const char *token,
                          const char *const *set, size_t n_set)
{
    int n;
    if (!fp_diag_in(set, n_set, token)) {
        return;
    }
    n = snprintf(b->out + b->len, b->cap - b->len, ";%s=%s", key, token);
    fp_diag_commit(b, n);
}

/* The newest FP_DIAG_RING_MAX valid entries, oldest first. */
static void fp_diag_ring(fp_buf_t *b, const fp_diag_t *d)
{
    int pick[FP_DIAG_RING_MAX];
    int count = 0;
    int i, k;
    int len = d->ring_len > FP_DIAG_RING_IN ? FP_DIAG_RING_IN : d->ring_len;
    for (i = len - 1; i >= 0 && count < FP_DIAG_RING_MAX; i--) {
        if (fp_diag_in(FP_DIAG_STEPS, FP_DIAG_COUNT(FP_DIAG_STEPS),
                       d->ring_step[i]) && d->ring_backoff[i] >= 0) {
            pick[count++] = i;
        }
    }
    for (k = count - 1; k >= 0; k--) {
        const char *lead = (k == count - 1) ? ";fw=" : ",";
        int n = snprintf(b->out + b->len, b->cap - b->len, "%s%s:%llu", lead,
                         d->ring_step[pick[k]],
                         fp_diag_clamp(d->ring_backoff[pick[k]], 65535ULL));
        fp_diag_commit(b, n);
    }
}

size_t fp_diag_format(char *out, size_t cap, const fp_diag_t *d)
{
    fp_buf_t b;
    int n;
    if (out == NULL || cap == 0) {
        return 0;
    }
    out[0] = '\0';
    if (d == NULL) {
        return 0;
    }
    b.out = out;
    b.cap = cap;
    b.len = 0;
    n = snprintf(out, cap, "v=1");
    fp_diag_commit(&b, n);
    /* Bounds: the inclusive maxima of server/diag_report.py FIELDS. */
    fp_diag_token(&b, "cs", d->crash_stage, FP_DIAG_STAGES,
                  FP_DIAG_COUNT(FP_DIAG_STAGES));
    fp_diag_uint(&b, "rr", d->reset_reason, 31ULL);
    fp_diag_uint(&b, "rc", d->reset_count, 65535ULL);
    fp_diag_uint(&b, "hi", d->heap_min, 1048576ULL);
    fp_diag_uint(&b, "hp", d->psram_min, 33554432ULL);
    fp_diag_uint(&b, "wr", d->wifi_reason, 255ULL);
    fp_diag_uint(&b, "ch", d->wifi_channel, 14ULL);
    fp_diag_uint(&b, "pb", d->panel_busy, 65535ULL);
    fp_diag_uint(&b, "pd", d->panel_driver, 65535ULL);
    fp_diag_uint(&b, "wf", d->wifi_refused, 255ULL);
    fp_diag_uint(&b, "wn", d->wifi_new, 1ULL);
    fp_diag_ring(&b, d);
    return b.len;
}
