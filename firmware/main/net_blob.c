/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "net_blob.h"

#include <string.h>

#include "creds.h"

size_t fp_net_blob_encode(const char *ssid, const char *pass, uint8_t *out,
                          size_t cap)
{
    if (!out || !fp_wifi_ssid_valid(ssid) || !fp_wifi_pass_valid(pass)) {
        return 0;
    }
    size_t s = strlen(ssid);
    size_t p = strlen(pass);
    size_t len = 3 + s + p;
    if (cap < len) {
        return 0;
    }
    out[0] = FP_NET_BLOB_VERSION;
    out[1] = (uint8_t)s;
    memcpy(out + 2, ssid, s);
    out[2 + s] = (uint8_t)p;
    memcpy(out + 3 + s, pass, p);
    return len;
}

static bool fail(char *ssid, size_t ssid_cap, char *pass, size_t pass_cap)
{
    if (ssid && ssid_cap) {
        memset(ssid, 0, ssid_cap);
    }
    if (pass && pass_cap) {
        memset(pass, 0, pass_cap);
    }
    return false;
}

bool fp_net_blob_decode(const uint8_t *blob, size_t len, char *ssid,
                        size_t ssid_cap, char *pass, size_t pass_cap)
{
    if (!ssid || !pass || ssid_cap < 33 || pass_cap < 65) {
        return fail(ssid, ssid_cap, pass, pass_cap);
    }
    if (!blob || len < 3 || len > FP_NET_BLOB_MAX ||
        blob[0] != FP_NET_BLOB_VERSION) {
        return fail(ssid, ssid_cap, pass, pass_cap);
    }
    size_t s = blob[1];
    if (s > 32 || 2 + s >= len) {
        return fail(ssid, ssid_cap, pass, pass_cap);
    }
    size_t p = blob[2 + s];
    if (p > 63 || 3 + s + p != len) {
        return fail(ssid, ssid_cap, pass, pass_cap);
    }
    memcpy(ssid, blob + 2, s);
    ssid[s] = 0;
    memcpy(pass, blob + 3 + s, p);
    pass[p] = 0;
    if (!fp_wifi_ssid_valid(ssid) || !fp_wifi_pass_valid(pass)) {
        return fail(ssid, ssid_cap, pass, pass_cap);
    }
    return true;
}
