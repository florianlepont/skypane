/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Reads the per-device enrolment secret firmware/provision.sh writes into
 * its own NVS partition over USB — the image is identical for every
 * device, so nothing here is ever compiled in. */
#pragma once

#include <stdbool.h>
#include <stddef.h>

#include "esp_err.h"

#include "creds.h"

/* Loads the enrolment secret into out (cap must be >= 65: 64 lowercase
 * hex chars + NUL). Never writes or erases the partition it reads from —
 * a device with no valid secret cannot enrol until provisioned, and the
 * application must never "repair" that by wiping the only copy. Returns
 * the underlying NVS-init/read error unchanged on failure, or
 * ESP_ERR_INVALID_RESPONSE (and zeroes out) if the stored value is not
 * 64 lowercase hex characters. Never logs the value. */
esp_err_t fp_enrol_secret_load(char *out, size_t cap);

/* Loads every provisioned device credential (Wi-Fi SSID/password, API
 * base, optional static-IP set) from the same "secret" NVS partition as
 * fp_enrol_secret_load, written there by firmware/provision.sh — so the
 * compiled image carries no credential of its own. Returns ESP_OK
 * only once every required key is present and passes its creds.h
 * validator; any missing or invalid value zeroes *out and returns
 * FP_ERR_CONFIG (api_client.h) without ever writing to the partition.
 * The static-IP set is all-or-nothing: if none of its four keys are
 * present, out->has_static is false and ip/mask/gw/dns stay empty; if
 * any one of the four is present, all four must be present and valid.
 * Never logs a credential value — only which key was missing or
 * invalid. */
esp_err_t fp_device_creds_load(fp_device_creds_t *out);

/* Reads only the Wi-Fi part of the secret partition, so a frame prepared
 * with no network (enrol_secret and api_base only) can still be told
 * apart from a broken one. *state is FP_SECRET_NET_ABSENT when the
 * wifi_ssid key does not exist (out zeroed), FP_SECRET_NET_VALID when the
 * SSID, password and static-IP set all pass their creds.h validators
 * (out->ssid, pass and the static-IP fields filled, api_base left empty),
 * and FP_SECRET_NET_INVALID otherwise (out zeroed). Returns an error only
 * when the partition itself cannot be opened. Never writes the partition
 * and never logs a value, only which key failed. */
esp_err_t fp_secret_net_load(fp_device_creds_t *out, fp_secret_net_t *state);

/* Reads the API base alone from the secret partition into out (cap at
 * least 128): ESP_OK when present and non-empty, FP_ERR_CONFIG otherwise.
 * The scheme policy stays with api_client.c. */
esp_err_t fp_api_base_load(char *out, size_t cap);

/* Reads the first-start self-test request key (nvs_schema.h
 * FP_NVS_SELFTEST_REQUEST) from the secret partition and sets *requested
 * true only when it holds exactly the value FP_NVS_SELFTEST_REQUEST_VALUE.
 * A frame prepared by an older flow has no such key: that is the normal
 * case, it reads as false and returns ESP_OK. A partition that will not
 * initialise or any other read error also leaves *requested false and
 * returns the error. Never writes or erases the partition and never logs
 * the value. */
esp_err_t fp_selftest_request_load(bool *requested);

/* Reads the frame's claim token (nvs_schema.h FP_NVS_CLAIM) from the secret
 * partition into out (cap at least FP_NVS_CLAIM_LEN + 1). ESP_OK with the
 * token when present and valid (validate.h fp_claim_token_valid); out
 * empty and ESP_ERR_NVS_NOT_FOUND when absent, as on a frame not prepared
 * for the wizard; out empty and FP_ERR_CONFIG when malformed; out empty
 * and the error when the partition cannot be read. Never writes the
 * partition and never logs the value. */
esp_err_t fp_claim_load(char *out, size_t cap);

/* Reads the companion origin (nvs_schema.h FP_NVS_COMPANION) from the
 * secret partition into out (cap at least FP_NVS_COMPANION_MAX + 1), with
 * the same answers as fp_claim_load (validate.h
 * fp_companion_origin_valid). */
esp_err_t fp_companion_load(char *out, size_t cap);
