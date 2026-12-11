/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The networks entered from a phone on the setup page, kept in the default
 * `nvs` partition (namespace `skypane`) and never in the read-only `secret`
 * partition: one candidate, staged by the setup page and not yet proven,
 * and one known-good network, the last candidate a check-in proved. A
 * candidate is promoted only after the server answered 200 on the wake
 * that joined it, and erased after any failure on that wake, so a wrong
 * password typed on a working frame never loses the working network. This
 * file is the only writer of both keys. No SSID or password is ever
 * logged. */
#pragma once

#include <stdbool.h>

#include "esp_err.h"

typedef struct {
    bool has_try;
    char try_ssid[33];
    char try_pass[65];
    bool has_ok;
    char ok_ssid[33];
    char ok_pass[65];
} fp_wifi_overlay_t;

/* Reads both entries. A missing or unreadable entry is reported as absent,
 * never as an error: a frame updated from a release without the overlay
 * has neither and keeps joining its secret network. */
void fp_wifi_overlay_load(fp_wifi_overlay_t *out);

/* Zeroes every field. Call once the values have been copied. */
void fp_wifi_overlay_wipe(fp_wifi_overlay_t *ov);

/* Stores ssid and pass as the candidate, replacing any earlier one, after
 * the creds.h validators passed. One commit. */
esp_err_t fp_wifi_overlay_stage(const char *ssid, const char *pass);

/* Makes the candidate the known-good network and erases the candidate,
 * in one commit. ESP_ERR_NOT_FOUND when there is no valid candidate. */
esp_err_t fp_wifi_overlay_commit(void);

/* Erases the candidate. An absent candidate counts as success. */
esp_err_t fp_wifi_overlay_drop(void);
