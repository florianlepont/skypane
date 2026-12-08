/* SPDX-FileCopyrightText: 2026 YODE PTE LTD
 * SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modified from FlightPortrait (github.com/flightportrait/frame) for
 * SkyPane; the changes are listed in firmware/VENDOR.md. */
/* Trimmed from flightportrait/frame's `main/wifi.h` (@ ce3335fc). Upstream
 * loads STA credentials from NVS because a BLE provisioning flow put them
 * there; this project loads them from NVS too, but from its own "secret"
 * partition, written by firmware/provision.sh rather than a BLE flow —
 * see enrol_secret.h's fp_device_creds_load().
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

#include <stdint.h>

#include "esp_err.h"

/* Bring up the Wi-Fi/netif/event-loop platform. Idempotent — safe to
 * call more than once during one boot. */
esp_err_t fp_wifi_platform_init(void);

/* Loads the provisioned Wi-Fi SSID/password (and, if set, the static-IP
 * set) from the secret NVS partition, joins that network, and syncs the
 * clock over SNTP (a TLS prerequisite after any power loss, since the
 * device has no RTC battery). Blocks up to timeout_ms. Returns
 * FP_ERR_CONFIG (api_client.h) without any radio activity if the
 * provisioned credentials are missing or invalid. */
esp_err_t fp_wifi_connect(int timeout_ms);

/* Association attempts made by the most recent fp_wifi_connect(): the first
 * attempt plus each retry, at most 4. 0 when no join has been started this
 * boot. Read-only; it changes nothing about the retry behaviour. */
uint32_t fp_wifi_attempts(void);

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
