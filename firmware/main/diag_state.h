/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* What the X-Diag header remembers across resets: the stage breadcrumb in
 * RTC memory, the abnormal-reset count and the failed-wake ring in NVS.
 *
 * Flash is written only on rare paths: one write on a boot after an
 * abnormal reset, one on a failed wake, one to clear a non-empty ring after
 * an accepted check-in. A healthy wake writes nothing. Nothing here runs on
 * the panic path; the breadcrumb is a few RTC stores. */
#pragma once
#include <stdint.h>

#include "diag_ring.h"
#include "nvs.h"

/* Call once per boot, before the first fp_diag_stage_set(): keeps the
 * stage the previous boot died in (or "none") and starts the "boot" stage. */
void fp_diag_boot(void);

/* The stage the previous boot was in when it reset; "none" when the
 * breadcrumb did not survive. Never NULL. Valid after fp_diag_boot(). */
const char *fp_diag_previous_stage(void);

/* Marks the stage this wake is in. A token outside FP_DIAG_STAGES is
 * ignored. Safe from any task context; a few RTC stores, no log. */
void fp_diag_stage_set(const char *stage);

/* Increments the abnormal-reset counter in the already-open handle when
 * `reset_reason` is abnormal (fp_reset_is_abnormal), and returns the
 * count (0 on an NVS error). Writes nothing on a healthy boot. */
uint32_t fp_diag_reset_count_update(nvs_handle_t nvs, int reset_reason);

/* Loads the stored ring; an absent or damaged blob gives an empty ring. */
void fp_diag_ring_load(fp_diag_ring_t *ring);

/* Appends one failed wake and stores the ring (one write). */
void fp_diag_ring_record_failure(const char *step, uint32_t backoff);

/* Erases the stored ring if it holds anything (one write, else none). */
void fp_diag_ring_clear_stored(void);
