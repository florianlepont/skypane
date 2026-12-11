/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The stored form of one phone-entered Wi-Fi network: the SSID and the
 * password in a single NVS blob, so a power cut can never leave a new SSID
 * paired with an old password (NVS writes one entry at a time). Layout:
 * version byte, SSID length, SSID bytes, password length, password bytes,
 * no terminators. Pure C11, no ESP-IDF: host-tested by
 * firmware/tests/test_net_blob.c. wifi_overlay.c is the only caller. */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FP_NET_BLOB_VERSION 1u
/* 1 + 1 + 32 + 1 + 63 */
#define FP_NET_BLOB_MAX 98u

/* Writes the blob for ssid and pass to out and returns its length, or 0
 * when either fails its creds.h validator or cap is too small. */
size_t fp_net_blob_encode(const char *ssid, const char *pass, uint8_t *out,
                          size_t cap);

/* Reads a blob into ssid (cap at least 33) and pass (cap at least 65),
 * both NUL-terminated. False, with both buffers emptied, for a wrong
 * version or length, or a value that fails its creds.h validator: a bad
 * entry reads as no network at all. */
bool fp_net_blob_decode(const uint8_t *blob, size_t len, char *ssid,
                        size_t ssid_cap, char *pass, size_t pass_cap);
