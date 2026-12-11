/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Pure validators for the device credentials firmware/provision.sh writes
 * into the "secret" NVS partition (Wi-Fi SSID/password, the API base and
 * the optional static-IP set) — kept apart from enrol_secret.c so each
 * rule is a pure function: no ESP-IDF, no I/O, compiled and asserted on a
 * host by firmware/tests/test_creds.c. enrol_secret.c calls these; it
 * does not re-derive the rules itself. The API base's scheme policy
 * (https-only in production, unless CONFIG_SKYPANE_ALLOW_HTTP) is
 * validated separately, by api_client.c's api_base_get() through
 * fp_url_valid() — not repeated here. fp_net_plan() below orders the
 * networks a wake tries, from the secret partition and from the networks
 * entered on the setup page, with the same validators. */
#pragma once

#include <stdbool.h>
#include <stddef.h>

/* Every credential fp_device_creds_load (enrol_secret.h) reads from the
 * secret NVS partition. has_static is false whenever no static-IP set is
 * provisioned; ip/mask/gw/dns are then left empty. */
typedef struct {
    char ssid[33];  /* up to 32 bytes + NUL — fp_wifi_ssid_valid */
    char pass[65];  /* up to 64 bytes + NUL; "" is a valid open network */
    char api_base[128];
    bool has_static;
    char ip[16];
    char mask[16];
    char gw[16];
    char dns[16];
} fp_device_creds_t;

/* True iff s is 1 to 32 bytes with no control character (0x00-0x1F or
 * 0x7F, which includes '\n'). NULL or the empty string is false. */
bool fp_wifi_ssid_valid(const char *s);

/* True iff s is "" (an open network) or 8 to 63 bytes of printable ASCII
 * (0x20-0x7E). NULL is false. */
bool fp_wifi_pass_valid(const char *s);

/* True iff s is a dotted-quad IPv4 address: four decimal octets 0-255,
 * separated by exactly three dots, each with no leading zero (the
 * literal single digit "0" is fine; "01" is not). NULL, empty, too few
 * or too many segments, and an out-of-range octet are all false. */
bool fp_ipv4_valid(const char *s);

/* True iff ip/mask/gw/dns are all "" (no static IP provisioned) or all
 * four pass fp_ipv4_valid — never a mix of empty and set, since a
 * partially-provisioned static IP is not something the device can act
 * on safely. */
bool fp_static_ip_set_valid(const char *ip, const char *mask, const char *gw,
                            const char *dns);

/* One network the frame may join: ssid NULL means "no such network".
 * Neither pointer is copied by fp_net_plan(); the entries it returns
 * point at the caller's buffers. */
typedef struct {
    const char *ssid;
    const char *pass;
} fp_net_ref_t;

/* Where a network came from. The candidate is the network last entered
 * on the setup page and not yet proven by a check-in; the known-good one
 * is the last phone-entered network that was; the secret one is what
 * firmware/provision.sh wrote, read only, never changed by the
 * application. */
typedef enum {
    FP_NET_SRC_CANDIDATE = 0,
    FP_NET_SRC_KNOWN_GOOD,
    FP_NET_SRC_SECRET,
} fp_net_source_t;

/* What the secret partition holds for the Wi-Fi keys: no wifi_ssid key at
 * all (a frame prepared from the console), a valid SSID and password, or
 * keys present but failing the validators above (a provisioning defect). */
typedef enum {
    FP_SECRET_NET_ABSENT = 0,
    FP_SECRET_NET_VALID,
    FP_SECRET_NET_INVALID,
} fp_secret_net_t;

typedef struct {
    fp_net_source_t source;
    const char *ssid;
    const char *pass;
    bool use_static; /* apply the secret partition's static-IP set */
} fp_net_try_t;

#define FP_NET_MAX_TRIES 3

typedef enum {
    FP_NET_READY = 0,       /* at least one network to try */
    FP_NET_NEEDS_SETUP,     /* nothing to try and nothing provisioned */
    FP_NET_CONFIG_ERROR,    /* nothing to try, provisioned keys invalid */
} fp_net_state_t;

/* Orders the networks one wake tries: the candidate (pass it only on the
 * wake that tests it), then the known-good network, then the secret
 * network. An entry whose SSID or password fails the validators is
 * skipped as if absent. An entry with the same SSID and password as an
 * earlier one is not tried twice; when that duplicate is the secret
 * network, the earlier entry takes its static-IP set, since the set
 * belongs to that network. Writes up to FP_NET_MAX_TRIES entries to out
 * and their count to *n_out. A secret network that is present but invalid
 * does not stop a valid overlay network from being tried. NULL out or
 * n_out gives FP_NET_CONFIG_ERROR with nothing written. */
fp_net_state_t fp_net_plan(const fp_net_ref_t *candidate,
                           const fp_net_ref_t *known_good,
                           fp_secret_net_t secret_state,
                           const fp_net_ref_t *secret, bool secret_static,
                           fp_net_try_t out[FP_NET_MAX_TRIES], size_t *n_out);
