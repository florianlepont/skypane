/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* When the frame may open its setup access point on its own. Setup mode
 * is the most expensive thing the frame does awake (the access point
 * draws far more than a normal wake for up to FP_SETUP_WINDOW_S), so an
 * automatic window opens only for a frame with no network at all or after
 * FP_SETUP_ASSOC_FAILS wakes in a row whose Wi-Fi association failed, at
 * most once per FP_SETUP_SPACING_S and FP_SETUP_AUTO_MAX times between
 * two successful check-ins. Past that only a held key opens it. A DNS,
 * TLS, HTTP or server failure reached the access point and says nothing
 * about the network, so it never counts. Pure C11, no ESP-IDF: compiled
 * and asserted on a host by firmware/tests/test_setup_gate.c. */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FP_SETUP_WINDOW_S    600u   /* one setup window, seconds */
#define FP_SETUP_ASSOC_FAILS 3u     /* association failures in a row */
#define FP_SETUP_SPACING_S   86400u /* between two automatic windows */
#define FP_SETUP_AUTO_MAX    3u     /* automatic windows between check-ins */

/* A unix time earlier than this means the clock was never set or was
 * lost with power (no RTC battery): the spacing then rests on slept_s. */
#define FP_SETUP_CLOCK_VALID_FROM 1767225600LL /* 2026-01-01T00:00:00Z */

typedef struct {
    uint8_t auto_used;      /* automatic windows since the last check-in */
    uint8_t assoc_fails;    /* consecutive association failures */
    int64_t last_auto_unix; /* last automatic window, 0 when unknown */
    uint32_t slept_s;       /* timer sleep since that window, saturating */
} fp_setup_state_t;

typedef enum {
    FP_SETUP_EV_UNPROVISIONED = 0, /* no network to try, nothing provisioned */
    FP_SETUP_EV_ASSOC_FAILED,      /* the Wi-Fi join itself failed */
    FP_SETUP_EV_OTHER_FAILURE,     /* joined, then something else failed */
    FP_SETUP_EV_CHECKIN_OK,        /* the server answered 200 */
    FP_SETUP_EV_KEY_HELD,          /* the setup key was held long enough */
} fp_setup_event_t;

typedef enum {
    FP_SETUP_STAY = 0,  /* no setup window on this wake */
    FP_SETUP_OPEN_AUTO, /* open an automatic window (budget spent here) */
    FP_SETUP_OPEN_USER, /* open a window the user asked for */
} fp_setup_open_t;

/* The state of a frame that has never opened a window. */
void fp_setup_state_init(fp_setup_state_t *st);

/* Applies one wake's event to *st and says whether a window opens. Opening
 * an automatic window records it (count, clock or 0, slept_s reset) and
 * clears the failure streak. A key never changes *st. now_unix is the
 * device clock, possibly invalid. NULL st gives FP_SETUP_STAY. */
fp_setup_open_t fp_setup_gate_decide(fp_setup_state_t *st,
                                     fp_setup_event_t ev, int64_t now_unix);

/* Adds a finished timer sleep to slept_s. Call at boot only when the
 * wake cause is the timer, with the sleep the previous wake planned, so
 * a sleep cut short by the key is not counted. */
void fp_setup_gate_note_sleep(fp_setup_state_t *st, uint32_t sleep_s);

/* Persistent form, one NVS blob: version, auto_used, assoc_fails, a pad
 * byte, last_auto_unix (8 bytes LE), slept_s (4 bytes LE), CRC-32. */
#define FP_SETUP_BLOB_LEN 20u

size_t fp_setup_state_encode(const fp_setup_state_t *st, uint8_t *out,
                             size_t cap);

/* A missing blob (len 0) is a frame that never opened a window. Any other
 * wrong length, version or CRC, or out-of-range field, reads as a spent
 * budget, the safe side: only the key opens setup mode until the next
 * check-in resets it. Returns false in that case. */
bool fp_setup_state_decode(fp_setup_state_t *st, const uint8_t *blob,
                           size_t len);
