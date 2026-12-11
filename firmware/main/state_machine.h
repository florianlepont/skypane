/* SPDX-FileCopyrightText: 2026 YODE PTE LTD
 * SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modified from FlightPortrait (github.com/flightportrait/frame) for
 * SkyPane; the changes are listed in firmware/VENDOR.md. */
/* Trimmed from upstream's state_machine.c/.h. Upstream's state machine
 * dispatches boot -> provision | pair | poll across BLE provisioning,
 * possession-pairing re-registration, remote reset, and button-driven
 * branches — none of which is compiled into this project (see
 * firmware/VENDOR.md). Connect Wi-Fi, ensure a bearer token exists,
 * poll the display endpoint, apply an OTA offer before the hash-skip
 * (ota.c/ota_policy.c own every OTA decision; this file only calls
 * them), hash-skip or download+verify+blit, persist the new hash only
 * after a successful blit. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"

typedef enum {
    FP_POLL_OK_REFRESHED, /* new image on glass                        */
    FP_POLL_OK_UNCHANGED, /* hash matched, nothing downloaded          */
    FP_POLL_OK_DEFERRED,  /* fetched fine; the panel could not draw yet
                            * (refresh spacing). NOT a failure — see
                            * PROTOCOL.md §3 and panel_guard.h.         */
    FP_POLL_FAILED,       /* any failure — caller applies backoff      */
} fp_poll_result_t;

/* Per-stage wall-clock timings for the diagnostic `wake timing` line
 * (fp_diag tag, app_main.c) and the previous-wake record written at sleep
 * entry — milliseconds, 0 for a stage this wake never reached. Outside the
 * Log Line Contract. */
typedef struct {
    uint32_t wifi_ms;
    uint32_t setup_ms;
    uint32_t display_ms;
    uint32_t download_ms;
    uint32_t draw_ms;
    uint32_t boot_ms;       /* wake start to the Wi-Fi connect call        */
    uint32_t wifi_attempts; /* association attempts of that connect        */
    uint32_t redraw;        /* 0 no draw, 1 drawn, 2 deferred by the guard */
    uint32_t spi_ms;        /* SPI transfer inside the draw; 0 until measured */
    uint32_t tls_ms;        /* first TLS connect; 0 until measured         */
    uint32_t seq;           /* NVS boot counter of this wake, set by the caller */
} fp_poll_timing_t;

/* One wake's poll attempt: connect Wi-Fi, ensure a bearer token exists
 * (calls POST /device/v1/setup on the very first wake, or after a
 * 401/403 erased it), GET /device/v1/display, hash-skip or
 * download+verify+blit, and persist the new image hash only after a
 * successful blit — so a blit that never happened cannot cause the next
 * wake to skip. `boot_reason` feeds the X-Boot-Reason telemetry header.
 * On any FP_POLL_OK_* result, *sleep_s_out carries the server's sleep_s
 * value; on FP_POLL_FAILED, *fail_step_out is set to one of the Log
 * Line Contract's step tokens (firmware/VENDOR.md) and *sleep_s_out is
 * left untouched. `timing_out`, if non-NULL, is written to as each
 * stage completes, so a checkpoint expiring mid-stage still leaves the
 * fields completed so far intact. */
/* True when this wake's display response asked for a setup session (the
 * site's "Change Wi-Fi" button, api_client.h fp_display_t.wifi_setup). */
bool fp_poll_wifi_setup_requested(void);

fp_poll_result_t fp_poll_once(const char *boot_reason, uint32_t *sleep_s_out,
                              const char **fail_step_out,
                              fp_poll_timing_t *timing_out);
