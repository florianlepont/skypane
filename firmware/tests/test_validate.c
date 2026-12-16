/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for every display-response validation rule and the
 * download gate (image hash, url, sleep_s, led_enabled, token, download
 * verdict). Both CONFIG_SKYPANE_ALLOW_HTTP modes are asserted in this one
 * binary, so a single run proves the validator in both the production
 * (https-only) and dev (http allowed) configurations.
 *
 *   cc -Wall -Wextra -std=c11 main/validate.c tests/test_validate.c \
 *      -o /tmp/tv && /tmp/tv
 */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "../main/validate.h"

static void hex_lower_valid_cases(void)
{
    assert(fp_hex_lower_valid("0123456789abcdef", 16) == true);
    assert(fp_hex_lower_valid("0123456789abcdeF", 17) == false); /* wrong len */
    assert(fp_hex_lower_valid("0123456789abcdeF", 16) == false); /* uppercase F */
    assert(fp_hex_lower_valid("Abcdef0123456789", 16) == false); /* uppercase A */
    assert(fp_hex_lower_valid("012345", 16) == false);           /* too short */
    assert(fp_hex_lower_valid(NULL, 16) == false);
}

static void image_hash_valid_cases(void)
{
    char hash[80] = "sha256:";
    memset(hash + 7, '0', 64);
    hash[7 + 64] = 0;
    assert(fp_image_hash_valid(hash) == true);

    char short_hash[80] = "sha256:";
    memset(short_hash + 7, '0', 63);
    short_hash[7 + 63] = 0;
    assert(fp_image_hash_valid(short_hash) == false); /* 63 hex chars */

    char long_hash[80] = "sha256:";
    memset(long_hash + 7, '0', 65);
    long_hash[7 + 65] = 0;
    assert(fp_image_hash_valid(long_hash) == false); /* 65 hex chars */

    char upper_prefix[80] = "SHA256:";
    memset(upper_prefix + 7, '0', 64);
    upper_prefix[7 + 64] = 0;
    assert(fp_image_hash_valid(upper_prefix) == false); /* "SHA256:" prefix */

    char upper_hex[80] = "sha256:";
    memset(upper_hex + 7, 'A', 64);
    upper_hex[7 + 64] = 0;
    assert(fp_image_hash_valid(upper_hex) == false); /* uppercase hex */

    assert(fp_image_hash_valid(NULL) == false);
}

static void token_valid_cases(void)
{
    char token[65];
    memset(token, '0', 64);
    token[64] = 0;
    assert(fp_token_valid(token) == true);

    token[10] = 'g';
    assert(fp_token_valid(token) == false); /* one bad char */

    assert(fp_token_valid("") == false); /* empty */
}

static void url_scheme_allowed_cases(void)
{
    /* allow_http=false: production shape, https only. */
    assert(fp_url_scheme_allowed("https://h", false) == true);
    assert(fp_url_scheme_allowed("http://h", false) == false);
    /* allow_http=true: dev-build opt-in (CONFIG_SKYPANE_ALLOW_HTTP=y). */
    assert(fp_url_scheme_allowed("http://h", true) == true);
    assert(fp_url_scheme_allowed("ftp://h", true) == false);
    assert(fp_url_scheme_allowed("HTTPS://h", false) == false); /* case-sensitive */
}

static void url_valid_cases(void)
{
    /* allow_http=false throughout this block unless noted otherwise. */
    assert(fp_url_valid(NULL, 32, false) == false);
    assert(fp_url_valid("", 32, false) == false);
    assert(fp_url_valid("https://", 32, false) == false); /* nothing after scheme */
    assert(fp_url_valid("https://h", 9, false) == false); /* length == cap */
    assert(fp_url_valid("https://h", 10, false) == true); /* length cap-1 */

    assert(fp_url_valid("http://h", 32, false) == false); /* http rejected, allow_http=false */
    assert(fp_url_valid("http://h", 32, true) == true);   /* http allowed, allow_http=true */
    assert(fp_url_valid("https://h", 32, true) == true);  /* https fine regardless of allow_http */
}

static void sleep_s_parse_cases(void)
{
    uint32_t out = 999;

    assert(fp_sleep_s_parse(1.0, &out) == true);
    assert(out == 1u);

    /* The getting-started wizard's fast check-ins (server/wizard_fast.py). */
    out = 999;
    assert(fp_sleep_s_parse(15.0, &out) == true);
    assert(out == 15u);

    out = 999;
    assert(fp_sleep_s_parse(86400.0, &out) == true);
    assert(out == 86400u);

    out = 999;
    assert(fp_sleep_s_parse(86401.0, &out) == false);
    assert(out == 999u); /* untouched on rejection */

    out = 999;
    assert(fp_sleep_s_parse(0.0, &out) == false);
    assert(out == 999u);

    out = 999;
    assert(fp_sleep_s_parse(-5.0, &out) == false);
    assert(out == 999u);

    out = 999;
    assert(fp_sleep_s_parse(1.5, &out) == false);
    assert(out == 999u);

    out = 999;
    assert(fp_sleep_s_parse(4294967295.0, &out) == false); /* well past the day cap */
    assert(out == 999u);

    out = 999;
    assert(fp_sleep_s_parse(NAN, &out) == false);
    assert(out == 999u);
}

static void fw_version_valid_cases(void)
{
    assert(fp_fw_version_valid("fw-v1.0.0") == true);
    assert(fp_fw_version_valid("fw-v1.4.0-bench") == true);
    assert(fp_fw_version_valid("a") == true); /* 1 char */

    char max_len[FP_FW_VERSION_BUF];
    memset(max_len, 'a', FP_FW_VERSION_BUF - 1);
    max_len[FP_FW_VERSION_BUF - 1] = 0;
    assert(fp_fw_version_valid(max_len) == true); /* 31 chars, fits */

    char too_long[FP_FW_VERSION_BUF + 1];
    memset(too_long, 'a', FP_FW_VERSION_BUF);
    too_long[FP_FW_VERSION_BUF] = 0;
    assert(fp_fw_version_valid(too_long) == false); /* 32 chars, one too many */

    assert(fp_fw_version_valid(NULL) == false);
    assert(fp_fw_version_valid("") == false);
    assert(fp_fw_version_valid("fw v1") == false);       /* space */
    assert(fp_fw_version_valid("fw-v1.0.0;x") == false); /* semicolon */
    assert(fp_fw_version_valid("fw-v1/0") == false);     /* slash */
}

static void fw_size_parse_cases(void)
{
    uint32_t out = 999;

    assert(fp_fw_size_parse(1.0, &out) == true);
    assert(out == 1u);

    out = 999;
    assert(fp_fw_size_parse((double)FP_FW_MAX_IMAGE_BYTES, &out) == true);
    assert(out == FP_FW_MAX_IMAGE_BYTES);

    out = 999;
    assert(fp_fw_size_parse(0.0, &out) == false);
    assert(out == 999u);

    out = 999;
    assert(fp_fw_size_parse((double)FP_FW_MAX_IMAGE_BYTES + 1.0, &out) == false);
    assert(out == 999u);

    out = 999;
    assert(fp_fw_size_parse(-1.0, &out) == false);
    assert(out == 999u);

    out = 999;
    assert(fp_fw_size_parse(1.5, &out) == false);
    assert(out == 999u);

    out = 999;
    assert(fp_fw_size_parse(NAN, &out) == false);
    assert(out == 999u);
}

static void led_enabled_resolve_cases(void)
{
    assert(fp_led_enabled_resolve(false, false) == true); /* absent -> enabled */
    assert(fp_led_enabled_resolve(false, true) == true);  /* wrong type -> enabled */
    assert(fp_led_enabled_resolve(true, true) == true);
    assert(fp_led_enabled_resolve(true, false) == false); /* only explicit false disables */
}

static void wifi_setup_resolve_cases(void)
{
    assert(fp_wifi_setup_resolve(false, false) == false); /* absent */
    assert(fp_wifi_setup_resolve(false, true) == false);  /* wrong type */
    assert(fp_wifi_setup_resolve(true, false) == false);
    assert(fp_wifi_setup_resolve(true, true) == true); /* only explicit true */
}

static void download_verdict_cases(void)
{
    assert(fp_download_verdict(200, 100, 100, false, "h", "h") == FP_DOWNLOAD_OK);
    assert(fp_download_verdict(404, 100, 100, false, "h", "h")
           == FP_DOWNLOAD_BAD_TRANSFER);
    assert(fp_download_verdict(200, 99, 100, false, "h", "h")
           == FP_DOWNLOAD_BAD_TRANSFER); /* short transfer */
    assert(fp_download_verdict(200, 100, 100, true, "h", "h")
           == FP_DOWNLOAD_BAD_TRANSFER); /* oversize */
    assert(fp_download_verdict(200, 100, 100, false, "h", "j")
           == FP_DOWNLOAD_HASH_MISMATCH); /* hashes differ */
    assert(fp_download_verdict(200, 100, 100, false, NULL, "h")
           == FP_DOWNLOAD_HASH_MISMATCH); /* NULL computed hash fails closed */
    assert(fp_download_verdict(200, 100, 100, false, "h", NULL)
           == FP_DOWNLOAD_HASH_MISMATCH); /* NULL expected hash fails closed */
}

static void sha256_to_image_hash_cases(void)
{
    uint8_t zero_digest[32] = {0};
    char out[FP_IMAGE_HASH_BUF];
    fp_sha256_to_image_hash(zero_digest, out);
    char expected_zero[80] = "sha256:";
    memset(expected_zero + 7, '0', 64);
    expected_zero[7 + 64] = 0;
    assert(strcmp(out, expected_zero) == 0);

    uint8_t ab_digest[32];
    for (int i = 0; i < 32; i++) {
        ab_digest[i] = 0xab;
    }
    fp_sha256_to_image_hash(ab_digest, out);
    char expected_ab[80] = "sha256:";
    for (int i = 0; i < 64; i++) {
        expected_ab[7 + i] = 'a' + (i % 2); /* "abababab..." lowercase */
    }
    expected_ab[7 + 64] = 0;
    assert(strcmp(out, expected_ab) == 0);
}

static void http_status_classify_cases(void)
{
    assert(fp_http_status_classify(200) == FP_HTTP_CLASS_OK);
    assert(fp_http_status_classify(401) == FP_HTTP_CLASS_AUTH);
    assert(fp_http_status_classify(403) == FP_HTTP_CLASS_AUTH);
    assert(fp_http_status_classify(404) == FP_HTTP_CLASS_OTHER);
    assert(fp_http_status_classify(500) == FP_HTTP_CLASS_OTHER);
    assert(fp_http_status_classify(0) == FP_HTTP_CLASS_OTHER);
    assert(fp_http_status_classify(-1) == FP_HTTP_CLASS_OTHER);
    assert(fp_http_status_classify(302) == FP_HTTP_CLASS_OTHER);
}

static void body_len_plausible_cases(void)
{
    assert(fp_body_len_plausible(960000, 960000, 256));
    assert(!fp_body_len_plausible(959999, 960000, 256));
    assert(!fp_body_len_plausible(960001, 960000, 256));
    assert(!fp_body_len_plausible(960023, 960000, 256));
    assert(fp_body_len_plausible(960024, 960000, 256));
    assert(fp_body_len_plausible(960255, 960000, 256));
    assert(!fp_body_len_plausible(960256, 960000, 256));
    assert(!fp_body_len_plausible(0, 960000, 256));
}

static void hw_type_valid_cases(void)
{
    char buf[80];
    assert(fp_hw_type_valid("xiao-ee02-13in3-spectra6"));
    assert(!fp_hw_type_valid(""));
    assert(!fp_hw_type_valid(NULL));
    assert(!fp_hw_type_valid("Xiao"));
    assert(!fp_hw_type_valid("a;b"));
    assert(!fp_hw_type_valid("a b"));
    memset(buf, 'a', 64);
    buf[64] = '\0';
    assert(fp_hw_type_valid(buf));
    buf[64] = 'a';
    buf[65] = '\0';
    assert(!fp_hw_type_valid(buf));
}

static void imgfmt_cases(void)
{
    assert(!fp_imgfmt_announce(true));
    assert(fp_imgfmt_announce(false));
    assert(fp_imgfmt_latch_bad(true, true, 960024, 960000));
    assert(!fp_imgfmt_latch_bad(true, true, 960000, 960000));
    assert(!fp_imgfmt_latch_bad(true, true, 0, 960000));
    assert(!fp_imgfmt_latch_bad(true, false, 960024, 960000));
    assert(!fp_imgfmt_latch_bad(true, false, 500000, 960000));
    assert(!fp_imgfmt_latch_bad(true, false, 0, 960000));
    assert(!fp_imgfmt_latch_bad(false, true, 960024, 960000));
    assert(!fp_imgfmt_latch_bad(false, true, 0, 960000));
}

static void imgfmt_announce_version_cases(void)
{
    /* The sticky version 1 failure flag silences every announcement. */
    assert(fp_imgfmt_announce_version(false, false, true, false) == 0);
    assert(fp_imgfmt_announce_version(true, true, true, false) == 0);
    assert(fp_imgfmt_announce_version(true, true, true, true) == 0);
    /* Switch off: exactly today's behaviour, whatever the other inputs. */
    assert(fp_imgfmt_announce_version(false, false, false, false) == 1);
    assert(fp_imgfmt_announce_version(false, true, false, false) == 1);
    assert(fp_imgfmt_announce_version(false, true, false, true) == 1);
    /* Switch on, day switch off: still 1. */
    assert(fp_imgfmt_announce_version(true, false, false, false) == 1);
    assert(fp_imgfmt_announce_version(true, false, false, true) == 1);
    /* Switch on, day switch on: 2 until the version 2 flag is set. */
    assert(fp_imgfmt_announce_version(true, true, false, false) == 2);
    assert(fp_imgfmt_announce_version(true, true, false, true) == 1);
}

static void body_len_plausible_for_cases(void)
{
    /* Both board profiles: 13.3 inch (cap bound) and 7.3 inch (3/4 bound). */
    const size_t big = 960000, small = 192000;
    for (int announced = 0; announced <= 1; announced++) {
        /* Nothing or 1 announced: exactly today's window. */
        assert(fp_body_len_plausible_for(announced, big, big, 256));
        assert(!fp_body_len_plausible_for(announced, big - 1, big, 256));
        assert(fp_body_len_plausible_for(announced, big + 24, big, 256));
        assert(!fp_body_len_plausible_for(announced, big + 256, big, 256));
        assert(!fp_body_len_plausible_for(announced, 100000, big, 256));
        assert(!fp_body_len_plausible_for(announced, 29, big, 256));
        assert(!fp_body_len_plausible_for(announced, 0, big, 256));
    }
    /* 2 announced keeps today's window and adds the compressed one. */
    assert(fp_body_len_plausible_for(2, big, big, 256));
    assert(fp_body_len_plausible_for(2, big + 24, big, 256));
    assert(!fp_body_len_plausible_for(2, big + 256, big, 256));
    assert(!fp_body_len_plausible_for(2, big - 1, big, 256));
    /* 13.3 inch: 28 + 524288 is the last plausible compressed length. */
    assert(!fp_body_len_plausible_for(2, 0, big, 256));
    assert(!fp_body_len_plausible_for(2, 28, big, 256));
    assert(fp_body_len_plausible_for(2, 29, big, 256));
    assert(fp_body_len_plausible_for(2, 28 + 524288, big, 256));
    assert(!fp_body_len_plausible_for(2, 28 + 524288 + 1, big, 256));
    /* 7.3 inch: 28 + 192000 * 3 / 4 is the last one. */
    assert(fp_body_len_plausible_for(2, 28 + 144000, small, 256));
    assert(!fp_body_len_plausible_for(2, 28 + 144000 + 1, small, 256));
    assert(fp_body_len_plausible_for(2, small, small, 256));
    assert(!fp_body_len_plausible_for(2, small - 1, small, 256));
    /* A tiny legacy size still leaves the header-only body implausible. */
    assert(!fp_body_len_plausible_for(2, 28, 32, 256));
    assert(fp_body_len_plausible_for(2, 29, 40, 256));
}

static void imgfmt_latch_step_cases(void)
{
    /* 2 announced: a fully received rejected body sets the version 2 flag only. */
    assert(fp_imgfmt_latch_for_download(2, true, 300000, 960000) == FP_IMGFMT_LATCH_V2);
    assert(fp_imgfmt_latch_for_download(2, true, 960024, 960000) == FP_IMGFMT_LATCH_V2);
    assert(fp_imgfmt_latch_for_download(2, true, 960000, 960000) == FP_IMGFMT_LATCH_NONE);
    assert(fp_imgfmt_latch_for_download(2, true, 0, 960000) == FP_IMGFMT_LATCH_NONE);
    /* An incomplete transfer never latches, whatever was announced. */
    assert(fp_imgfmt_latch_for_download(2, false, 300000, 960000) == FP_IMGFMT_LATCH_NONE);
    assert(fp_imgfmt_latch_for_download(2, false, 0, 960000) == FP_IMGFMT_LATCH_NONE);
    assert(fp_imgfmt_latch_for_download(1, false, 960024, 960000) == FP_IMGFMT_LATCH_NONE);
    /* 1 announced: the existing rule, unchanged. */
    assert(fp_imgfmt_latch_for_download(1, true, 960024, 960000) == FP_IMGFMT_LATCH_V1);
    assert(fp_imgfmt_latch_for_download(1, true, 960000, 960000) == FP_IMGFMT_LATCH_NONE);
    assert(fp_imgfmt_latch_for_download(1, true, 0, 960000) == FP_IMGFMT_LATCH_NONE);
    /* Nothing announced: nothing to blame on the format. */
    assert(fp_imgfmt_latch_for_download(0, true, 960024, 960000) == FP_IMGFMT_LATCH_NONE);
    /* A received body that fails the container checks: one step down from 2,
     * the existing latch otherwise. */
    assert(fp_imgfmt_latch_for_body(2) == FP_IMGFMT_LATCH_V2);
    assert(fp_imgfmt_latch_for_body(1) == FP_IMGFMT_LATCH_V1);
    assert(fp_imgfmt_latch_for_body(0) == FP_IMGFMT_LATCH_V1);
}

int main(void)
{
    hex_lower_valid_cases();
    image_hash_valid_cases();
    token_valid_cases();
    url_scheme_allowed_cases();
    url_valid_cases();
    sleep_s_parse_cases();
    fw_version_valid_cases();
    fw_size_parse_cases();
    led_enabled_resolve_cases();
    wifi_setup_resolve_cases();
    download_verdict_cases();
    sha256_to_image_hash_cases();
    http_status_classify_cases();
    body_len_plausible_cases();
    hw_type_valid_cases();
    imgfmt_cases();
    imgfmt_announce_version_cases();
    body_len_plausible_for_cases();
    imgfmt_latch_step_cases();
    printf("validate: all cases pass\n");
    return 0;
}
