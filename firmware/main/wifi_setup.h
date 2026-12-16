/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* One Wi-Fi setup session, the frame's own access point: draws the setup
 * screen (setup_screen.h) with the radio off, then, with the panel off,
 * starts the WPA2 access point SkyPane-XXXX with a fresh passphrase, a
 * wildcard DNS (dns_server.h) and the setup page (setup_portal.h), for at
 * most window_s seconds. A network typed on the page is staged as the
 * candidate (wifi_overlay.h); the session then lets the done page load
 * and stops. The candidate is tested by the next wake, a normal one. The
 * passphrase lives in this session's memory only and is zeroed at the
 * end; no SSID or password is logged or sent anywhere. A window that
 * closes with nothing saved leaves the hint to hold a key on the panel
 * (setup_hint.h) instead of a QR code that no longer works.
 *
 * A frame prepared for the getting-started wizard (claim token and
 * companion origin in the secret partition) that has no network yet gets
 * the first-setup pages instead (wizard_portal.h): the typed network is
 * staged and tried at once with the access point kept up; a refusal
 * forgets it and the pages offer Réessayer, a join keeps it staged and
 * the session ends once the phone left with Continuer or after a while. */
#pragma once

#include <stdint.h>

typedef enum {
    FP_SETUP_SAVED = 0, /* a network was staged as the candidate */
    FP_SETUP_TIMED_OUT, /* the window or the wake budget ran out */
    FP_SETUP_NOT_SHOWN, /* the screen could not be drawn: no session */
    FP_SETUP_FAILED,    /* the access point or the page server failed */
} fp_setup_result_t;

/* Runs one session. Re-arms the wake budget for a setup wake
 * (wake_deadline.h FP_WAKE_SETUP_BUDGET_S) before the screen is drawn.
 * Leaves the radio stopped whatever the result. */
fp_setup_result_t fp_wifi_setup_run(uint32_t window_s);

/* "saved", "timeout", "not_shown" or "failed". */
const char *fp_setup_result_token(fp_setup_result_t r);
