/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "creds.h"

#include <string.h>

/* Parses s[0..len) as one dotted-quad octet: 1-3 decimal digits, no
 * leading zero unless the whole segment is the single digit "0", value
 * in 0..255. Never reads past len. */
static bool parse_octet(const char *s, size_t len, int *out)
{
    if (len == 0 || len > 3) {
        return false;
    }
    if (len > 1 && s[0] == '0') {
        return false; /* e.g. "01" */
    }
    int val = 0;
    for (size_t i = 0; i < len; i++) {
        if (s[i] < '0' || s[i] > '9') {
            return false;
        }
        val = val * 10 + (s[i] - '0');
    }
    if (val > 255) {
        return false;
    }
    *out = val;
    return true;
}

bool fp_wifi_ssid_valid(const char *s)
{
    if (!s) {
        return false;
    }
    size_t len = strlen(s);
    if (len < 1 || len > 32) {
        return false;
    }
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x20 || c == 0x7f) {
            return false; /* control character, including '\n' */
        }
    }
    return true;
}

bool fp_wifi_pass_valid(const char *s)
{
    if (!s) {
        return false;
    }
    size_t len = strlen(s);
    if (len == 0) {
        return true; /* open network */
    }
    if (len < 8 || len > 63) {
        return false;
    }
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x20 || c >= 0x7f) {
            return false; /* printable ASCII only */
        }
    }
    return true;
}

bool fp_ipv4_valid(const char *s)
{
    if (!s) {
        return false;
    }
    size_t len = strlen(s);
    if (len == 0 || len > 15) {
        return false; /* "255.255.255.255" is 15 chars, the longest legal form */
    }
    int octets = 0;
    size_t seg_start = 0;
    for (size_t i = 0; i <= len; i++) {
        if (i == len || s[i] == '.') {
            int val;
            if (!parse_octet(s + seg_start, i - seg_start, &val)) {
                return false;
            }
            octets++;
            if (octets > 4) {
                return false;
            }
            seg_start = i + 1;
        }
    }
    return octets == 4;
}

bool fp_static_ip_set_valid(const char *ip, const char *mask, const char *gw,
                            const char *dns)
{
    if (!ip || !mask || !gw || !dns) {
        return false;
    }
    bool all_empty = ip[0] == 0 && mask[0] == 0 && gw[0] == 0 && dns[0] == 0;
    if (all_empty) {
        return true;
    }
    return fp_ipv4_valid(ip) && fp_ipv4_valid(mask) && fp_ipv4_valid(gw) &&
           fp_ipv4_valid(dns);
}

static bool net_ref_usable(const fp_net_ref_t *n)
{
    return n && n->ssid && fp_wifi_ssid_valid(n->ssid) &&
           fp_wifi_pass_valid(n->pass);
}

/* Index of an earlier entry with the same SSID and password, or -1. */
static int find_same(const fp_net_try_t *out, size_t n, const fp_net_ref_t *ref)
{
    for (size_t i = 0; i < n; i++) {
        if (strcmp(out[i].ssid, ref->ssid) == 0 &&
            strcmp(out[i].pass, ref->pass) == 0) {
            return (int)i;
        }
    }
    return -1;
}

static void add_net(fp_net_try_t *out, size_t *n, fp_net_source_t source,
                    const fp_net_ref_t *ref, bool use_static)
{
    int same = find_same(out, *n, ref);
    if (same >= 0) {
        if (use_static) {
            out[same].use_static = true;
        }
        return;
    }
    out[*n].source = source;
    out[*n].ssid = ref->ssid;
    out[*n].pass = ref->pass;
    out[*n].use_static = use_static;
    (*n)++;
}

fp_net_state_t fp_net_plan(const fp_net_ref_t *candidate,
                           const fp_net_ref_t *known_good,
                           fp_secret_net_t secret_state,
                           const fp_net_ref_t *secret, bool secret_static,
                           fp_net_try_t out[FP_NET_MAX_TRIES], size_t *n_out)
{
    if (!out || !n_out) {
        return FP_NET_CONFIG_ERROR;
    }
    size_t n = 0;
    if (net_ref_usable(candidate)) {
        add_net(out, &n, FP_NET_SRC_CANDIDATE, candidate, false);
    }
    if (net_ref_usable(known_good)) {
        add_net(out, &n, FP_NET_SRC_KNOWN_GOOD, known_good, false);
    }
    if (secret_state == FP_SECRET_NET_VALID && net_ref_usable(secret)) {
        add_net(out, &n, FP_NET_SRC_SECRET, secret, secret_static);
    }
    *n_out = n;
    if (n > 0) {
        return FP_NET_READY;
    }
    return secret_state == FP_SECRET_NET_ABSENT ? FP_NET_NEEDS_SETUP
                                                : FP_NET_CONFIG_ERROR;
}
