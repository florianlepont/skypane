/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for every provisioned-credential validator
 * (firmware/main/creds.c): Wi-Fi SSID/password, dotted-quad IPv4, and the
 * all-or-nothing static-IP set.
 *
 *   cc -Wall -Wextra -std=c11 main/creds.c tests/test_creds.c \
 *      -o /tmp/tc && /tmp/tc
 */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/creds.h"

static void wifi_ssid_valid_cases(void)
{
    assert(fp_wifi_ssid_valid("home") == true);

    char max_ssid[33];
    memset(max_ssid, 'a', 32);
    max_ssid[32] = 0;
    assert(fp_wifi_ssid_valid(max_ssid) == true); /* 32 bytes, fits */

    char too_long[34];
    memset(too_long, 'a', 33);
    too_long[33] = 0;
    assert(fp_wifi_ssid_valid(too_long) == false); /* 33 bytes, one too many */

    assert(fp_wifi_ssid_valid("") == false);
    assert(fp_wifi_ssid_valid("bad\nname") == false); /* control char */
    assert(fp_wifi_ssid_valid(NULL) == false);
}

static void wifi_pass_valid_cases(void)
{
    assert(fp_wifi_pass_valid("") == true); /* open network */
    assert(fp_wifi_pass_valid("12345678") == true); /* 8 chars, the floor */

    char max_pass[64];
    memset(max_pass, 'a', 63);
    max_pass[63] = 0;
    assert(fp_wifi_pass_valid(max_pass) == true); /* 63 bytes, fits */

    assert(fp_wifi_pass_valid("1234567") == false); /* 7 chars, too short */

    char too_long[65];
    memset(too_long, 'a', 64);
    too_long[64] = 0;
    assert(fp_wifi_pass_valid(too_long) == false); /* 64 bytes, one too many */

    char high_byte[9] = "1234567";
    high_byte[7] = (char)0x7f;
    high_byte[8] = 0;
    assert(fp_wifi_pass_valid(high_byte) == false); /* byte >= 0x7f */

    assert(fp_wifi_pass_valid(NULL) == false);
}

static void ipv4_valid_cases(void)
{
    assert(fp_ipv4_valid("192.168.1.50") == true);
    assert(fp_ipv4_valid("0.0.0.0") == true);       /* the one legal leading zero */
    assert(fp_ipv4_valid("255.255.255.255") == true);

    assert(fp_ipv4_valid("256.1.1.1") == false);    /* octet out of range */
    assert(fp_ipv4_valid("1.2.3") == false);        /* too few segments */
    assert(fp_ipv4_valid("01.2.3.4") == false);      /* leading zero */
    assert(fp_ipv4_valid("1.2.3.4.5") == false);     /* too many segments */
    assert(fp_ipv4_valid("") == false);
    assert(fp_ipv4_valid(NULL) == false);
}

static void static_ip_set_valid_cases(void)
{
    assert(fp_static_ip_set_valid("", "", "", "") == true); /* no static IP */
    assert(fp_static_ip_set_valid("192.168.1.50", "255.255.255.0",
                                  "192.168.1.1", "192.168.1.1") == true);

    assert(fp_static_ip_set_valid("192.168.1.50", "", "", "") == false); /* mixed */
    assert(fp_static_ip_set_valid("192.168.1.50", "255.255.255.0",
                                  "192.168.1.1", "") == false); /* mixed */
    assert(fp_static_ip_set_valid("not-an-ip", "255.255.255.0",
                                  "192.168.1.1", "192.168.1.1") == false); /* invalid */
    assert(fp_static_ip_set_valid(NULL, "255.255.255.0", "192.168.1.1",
                                  "192.168.1.1") == false);
}

static fp_net_ref_t net(const char *ssid, const char *pass)
{
    fp_net_ref_t r = {ssid, pass};
    return r;
}

static void net_plan_orders_candidate_known_good_secret(void)
{
    fp_net_ref_t cand = net("newbox", "password-new");
    fp_net_ref_t good = net("oldbox", "password-old");
    fp_net_ref_t sec = net("provbox", "password-prov");
    fp_net_try_t out[FP_NET_MAX_TRIES];
    size_t n = 99;
    assert(fp_net_plan(&cand, &good, FP_SECRET_NET_VALID, &sec, true, out,
                       &n) == FP_NET_READY);
    assert(n == 3);
    assert(out[0].source == FP_NET_SRC_CANDIDATE && !out[0].use_static);
    assert(strcmp(out[0].ssid, "newbox") == 0);
    assert(out[1].source == FP_NET_SRC_KNOWN_GOOD && !out[1].use_static);
    assert(out[2].source == FP_NET_SRC_SECRET && out[2].use_static);
}

static void net_plan_secret_only_is_the_frame_of_today(void)
{
    fp_net_ref_t sec = net("provbox", "");
    fp_net_try_t out[FP_NET_MAX_TRIES];
    size_t n = 0;
    assert(fp_net_plan(NULL, NULL, FP_SECRET_NET_VALID, &sec, false, out,
                       &n) == FP_NET_READY);
    assert(n == 1 && out[0].source == FP_NET_SRC_SECRET);
    assert(strcmp(out[0].pass, "") == 0 && !out[0].use_static);
}

static void net_plan_states_with_nothing_to_try(void)
{
    fp_net_try_t out[FP_NET_MAX_TRIES];
    size_t n = 99;
    assert(fp_net_plan(NULL, NULL, FP_SECRET_NET_ABSENT, NULL, false, out,
                       &n) == FP_NET_NEEDS_SETUP);
    assert(n == 0);
    fp_net_ref_t bad = net("provbox", "short");
    assert(fp_net_plan(NULL, NULL, FP_SECRET_NET_INVALID, &bad, false, out,
                       &n) == FP_NET_CONFIG_ERROR);
    assert(n == 0);
    /* A valid-looking secret reported VALID but failing the validators
     * is not tried either. */
    assert(fp_net_plan(NULL, NULL, FP_SECRET_NET_VALID, &bad, false, out,
                       &n) == FP_NET_CONFIG_ERROR);
    assert(fp_net_plan(NULL, NULL, FP_SECRET_NET_VALID, NULL, false, NULL,
                       &n) == FP_NET_CONFIG_ERROR);
}

static void net_plan_overlay_beats_a_broken_secret(void)
{
    fp_net_ref_t good = net("oldbox", "password-old");
    fp_net_try_t out[FP_NET_MAX_TRIES];
    size_t n = 0;
    assert(fp_net_plan(NULL, &good, FP_SECRET_NET_INVALID, NULL, false, out,
                       &n) == FP_NET_READY);
    assert(n == 1 && out[0].source == FP_NET_SRC_KNOWN_GOOD);
    assert(fp_net_plan(NULL, &good, FP_SECRET_NET_ABSENT, NULL, false, out,
                       &n) == FP_NET_READY);
    assert(n == 1);
}

static void net_plan_skips_corrupt_overlay_entries(void)
{
    fp_net_ref_t cand = net("bad\nname", "password-new");
    fp_net_ref_t good = net("oldbox", NULL);
    fp_net_ref_t sec = net("provbox", "password-prov");
    fp_net_try_t out[FP_NET_MAX_TRIES];
    size_t n = 0;
    assert(fp_net_plan(&cand, &good, FP_SECRET_NET_VALID, &sec, false, out,
                       &n) == FP_NET_READY);
    assert(n == 1 && out[0].source == FP_NET_SRC_SECRET);
    fp_net_ref_t none = net(NULL, "password-new");
    assert(fp_net_plan(&none, NULL, FP_SECRET_NET_ABSENT, NULL, false, out,
                       &n) == FP_NET_NEEDS_SETUP);
}

static void net_plan_tries_a_duplicate_once(void)
{
    fp_net_ref_t good = net("provbox", "password-prov");
    fp_net_ref_t sec = net("provbox", "password-prov");
    fp_net_try_t out[FP_NET_MAX_TRIES];
    size_t n = 0;
    assert(fp_net_plan(&good, &good, FP_SECRET_NET_VALID, &sec, true, out,
                       &n) == FP_NET_READY);
    assert(n == 1);
    assert(out[0].source == FP_NET_SRC_CANDIDATE);
    assert(out[0].use_static); /* the static set follows its network */
    /* Same SSID, other password: two different networks to try. */
    fp_net_ref_t other = net("provbox", "password-new");
    assert(fp_net_plan(&other, NULL, FP_SECRET_NET_VALID, &sec, true, out,
                       &n) == FP_NET_READY);
    assert(n == 2 && !out[0].use_static && out[1].use_static);
}

int main(void)
{
    wifi_ssid_valid_cases();
    wifi_pass_valid_cases();
    ipv4_valid_cases();
    static_ip_set_valid_cases();
    net_plan_orders_candidate_known_good_secret();
    net_plan_secret_only_is_the_frame_of_today();
    net_plan_states_with_nothing_to_try();
    net_plan_overlay_beats_a_broken_secret();
    net_plan_skips_corrupt_overlay_entries();
    net_plan_tries_a_duplicate_once();
    printf("creds: all cases pass\n");
    return 0;
}
