/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The X-Diag header value: diagnostic counters and codes only.
 *
 * The grammar, bounds and vocabularies are those of server/diag_report.py
 * (`v=1`, then cs rr rc hi hp wr ch pb pd in that order, then `fw=` with the
 * newest failed wakes). server/test_diag_firmware_agreement.py compiles this
 * file with the host compiler and runs its output through the server parser,
 * so a drift between the two languages fails CI.
 *
 * Privacy invariant: the snapshot has no free-text field. Its only strings
 * are tokens, and a token outside the closed vocabularies below is left out,
 * so a network name, an address or a password cannot reach the header.
 *
 * Pure, no ESP-IDF, host-compilable. */
#pragma once
#include <stddef.h>

/* Longest value the server accepts, terminator excluded. */
#define FP_DIAG_MAX_LEN 256
/* Failed wakes sent in one header (newest last). */
#define FP_DIAG_RING_MAX 4
/* Failed wakes a snapshot can hold; only the newest FP_DIAG_RING_MAX go out. */
#define FP_DIAG_RING_IN 8
#define FP_DIAG_COUNT(a) (sizeof(a) / sizeof((a)[0]))

/* The Log Line Contract's step tokens, in the order of the server's
 * STEP_TOKENS; a ring entry names one of them. The crash-stage tokens are
 * "none", "boot", then every step token, in the order of STAGE_TOKENS. */
#define FP_DIAG_STEP_COUNT 15
#define FP_DIAG_STAGE_COUNT 17
extern const char *const FP_DIAG_STEPS[FP_DIAG_STEP_COUNT];
extern const char *const FP_DIAG_STAGES[FP_DIAG_STAGE_COUNT];

/* One wake's diagnostics. A negative number or a NULL token means "not
 * known": its key is left out of the header. Heap figures are bytes. */
typedef struct {
    const char *crash_stage;
    long long reset_reason;  /* esp_reset_reason_t value */
    long long reset_count;   /* abnormal resets counted */
    long long heap_min;      /* internal RAM low-water mark */
    long long psram_min;     /* PSRAM low-water mark */
    long long wifi_reason;   /* wifi_err_reason_t value, 0 = none recorded */
    long long wifi_channel;  /* primary channel of the joined AP */
    long long panel_busy;    /* panel busy-line timeouts counted */
    long long panel_driver;  /* last panel driver fault code, 0 = none */
    long long wifi_refused;  /* wifi_err_reason_t of a refused setup network */
    long long wifi_new;      /* 1 on the wake that joined a new setup network */
    int ring_len;
    const char *ring_step[FP_DIAG_RING_IN];
    long long ring_backoff[FP_DIAG_RING_IN];
} fp_diag_t;

/* A snapshot with every field unknown and an empty ring. */
fp_diag_t fp_diag_unknown(void);

/* Writes the header value into out (cap bytes including the terminator)
 * and returns its length. A key that does not fit is left out whole, so the
 * output is always a valid header prefix; with cap of at least
 * FP_DIAG_MAX_LEN + 1 nothing is ever left out for lack of room. */
size_t fp_diag_format(char *out, size_t cap, const fp_diag_t *d);
