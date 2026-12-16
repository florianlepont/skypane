/* SPDX-FileCopyrightText: 2026 YODE PTE LTD
 * SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modified from FlightPortrait (github.com/flightportrait/frame) for
 * SkyPane; the changes are listed in firmware/VENDOR.md. */
/* Trimmed from flightportrait/frame's `main/wifi.h` (@ ce3335fc). Upstream
 * loads STA credentials from NVS because a BLE provisioning flow put them
 * there; this project loads them from NVS too: the network provisioned in its
 * own read-only "secret" partition by firmware/provision.sh or the console
 * (enrol_secret.h fp_secret_net_load), and the networks entered on the
 * setup page, in the default partition (wifi_overlay.h).
 *
 * Upstream's fast-connect hints (a remembered access point and channel kept
 * in NVS) are dropped along with the NVS keys they depended on — see
 * firmware/main/nvs_schema.h. The only hint kept now is the channel number
 * of the last good join, in RTC memory (never flash, lost on power-on),
 * behind the Kconfig switch SKYPANE_WIFI_CHANNEL_HINT and only on wakes the
 * shared day switch allows (lever_arm.h). It is the channel and nothing
 * else on purpose: nothing that identifies the network or its access point
 * is stored, logged or sent, and a wrong channel only costs the normal scan.
 * See wifi_hint.h. */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"

/* Bring up the Wi-Fi/netif/event-loop platform. Idempotent — safe to
 * call more than once during one boot. */
esp_err_t fp_wifi_platform_init(void);

/* Joins one of the frame's networks, in the order of creds.h
 * fp_net_plan(): a candidate entered on the setup page alone, on the wake
 * that tests it (and erased here if it does not associate); otherwise the
 * last known-good phone-entered network, then the network provisioned in
 * the secret partition, with its static-IP set if it has one. Then syncs
 * the clock over SNTP (a TLS prerequisite after any power loss, since the
 * device has no RTC battery). Blocks up to timeout_ms in all. Without any
 * radio activity, returns FP_ERR_NEEDS_SETUP (api_client.h) when there is
 * no network at all, or FP_ERR_CONFIG when the provisioned keys are
 * present but invalid. Never logs an SSID or a password. */
esp_err_t fp_wifi_connect(int timeout_ms);

/* Association attempts made by the most recent fp_wifi_connect(): each
 * network's first attempt plus its retries, at most 4 per network. 0 when
 * no join has been started this boot. Read-only. */
uint32_t fp_wifi_attempts(void);

/* True when the frame has no network to join (fp_wifi_connect() would
 * return FP_ERR_NEEDS_SETUP): none provisioned and none entered on the
 * setup page. Reads NVS only, no radio. */
bool fp_wifi_needs_setup(void);

/* True when the most recent fp_wifi_connect() joined the candidate, so
 * the caller commits it after a 200 or drops it after a failure. */
bool fp_wifi_joined_candidate(void);

/* True when the most recent fp_wifi_connect() failed because no network
 * associated (a wrong password, a network out of range or switched off),
 * and not for a missing network, an SNTP failure or a driver error. Only
 * this kind of failure counts towards opening the setup window. */
bool fp_wifi_assoc_failed(void);

/* Tells the join code the candidate it joined was committed, so the
 * channel hint stays bound to that network under its new name. */
void fp_wifi_network_changed(void);

/* 0 if unknown (not connected, or no AP info available). */
int fp_wifi_rssi(void);

/* For the X-Diag report: the wifi_err_reason_t code of the last disconnect
 * before an IP was obtained, kept across deep sleep (0 for none since the
 * last clear), and the primary channel of the last joined access point
 * (0 unknown). Neither carries the network name or an address. */
int fp_wifi_last_reason(void);
void fp_wifi_clear_last_reason(void);
int fp_wifi_channel(void);

/* Radio off before deep sleep — this is what makes the radio-off-
 * before-sleep guarantee true, and matters directly for battery life. */
void fp_wifi_stop(void);

/* A trial join used by the first-setup pages while the setup access point
 * stays up: the radio must already run in APSTA mode (wifi_setup.c). It
 * joins ssid with pass and the usual retries on channel (0 scans every
 * channel, which moves the access point too), without touching the
 * networks the frame keeps; the password is copied into the driver only.
 * fp_wifi_trial_state() then reads the outcome, and fp_wifi_last_reason()
 * the reason of a failure. fp_wifi_trial_abandon() gives up a join still
 * running. */
typedef enum {
    FP_WIFI_TRIAL_TRYING = 0,
    FP_WIFI_TRIAL_JOINED, /* an IP address is up */
    FP_WIFI_TRIAL_FAILED,
} fp_wifi_trial_t;

esp_err_t fp_wifi_trial_start(const char *ssid, const char *pass,
                               uint8_t channel);
fp_wifi_trial_t fp_wifi_trial_state(void);
void fp_wifi_trial_abandon(void);

/* One blocking scan for the first-start self-test: how many access points
 * were seen and the strongest signal in dBm. The radio starts with no
 * network configured, nothing is joined, and no network name or password is
 * read, copied or kept: only the count and one signal strength leave the
 * function, and the scan records are zeroed. The radio is stopped again
 * with fp_wifi_stop(), so a connect later in the same wake starts from a
 * clean state. On any error both outputs stay 0 and the error code is
 * returned. */
esp_err_t fp_wifi_scan_summary(int *count, int *best_dbm);
