/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* What the X-Diag header remembers across resets and wakes.
 *
 * - The stage breadcrumb, in RTC memory that a panic or watchdog reset
 *   does not clear.
 * - The last abnormal reset (stage it died in, reset reason) and the count
 *   of abnormal resets, in NVS. The wake after an abnormal reset sleeps
 *   without polling (app_main.c), so the crash is reported by a later wake
 *   and kept until a check-in the server answered with 200.
 * - The failed-wake ring, in NVS.
 * - Heap low-water marks, the last Wi-Fi disconnect reason and the last
 *   panel driver fault, in RTC memory across deep sleep.
 *
 * Flash is written only on rare paths: a boot after an abnormal reset, a
 * failed wake, and one clear after a delivered report that carried a crash
 * or a ring. A healthy wake with nothing pending writes nothing. Nothing
 * here runs on the panic path; the breadcrumb is a few RTC stores. */
#pragma once
#include <stdint.h>

#include "diag_ring.h"
#include "esp_err.h"
#include "nvs.h"

/* First call of a boot, before any fp_diag_stage_set(): keeps the stage the
 * previous boot was in and starts the "boot" stage. */
void fp_diag_boot(void);

/* Marks the stage this wake is in (a token of FP_DIAG_STAGES; anything
 * else is ignored). A few RTC stores, no log, safe anywhere. */
void fp_diag_stage_set(const char *stage);

/* With the already-open handle: records this boot's reset reason and, when
 * it is abnormal (fp_reset_is_abnormal), counts it and stores the crash
 * record (previous stage, reason). The caller commits. */
void fp_diag_note_boot(nvs_handle_t nvs, int reset_reason);

/* Appends one failed wake to the stored ring (one write). */
void fp_diag_ring_record_failure(const char *step, uint32_t backoff);

/* A panel draw that failed for a reason other than the panel guard's
 * spacing. The code is kept for the next report. */
void fp_diag_note_panel_fault(esp_err_t err);

/* A network entered on the setup page was refused: keeps its Wi-Fi reason
 * for the next report (one write, overwrites an older one). */
void fp_diag_note_wifi_refused(int reason);

/* True while a refusal waits to be reported: the frame has not reached
 * the server since, so its next setup screen says the password was wrong. */
bool fp_diag_wifi_refused_pending(void);

/* Fills a snapshot for this wake's X-Diag header. */
void fp_diag_snapshot(fp_diag_t *d);

/* The server answered a report with 200: clears what it delivered once
 * (crash record, ring, Wi-Fi reason, refused setup network, panel fault). */
void fp_diag_delivered(void);

/* At the deep-sleep exit: keeps this wake's heap low-water marks in RTC
 * memory for the next report. */
void fp_diag_before_sleep(void);
