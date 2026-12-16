/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "validate.h"

#include "nvs_schema.h"

#include <stdio.h>
#include <string.h>

bool fp_hex_lower_valid(const char *s, size_t expected_len)
{
    if (!s) {
        return false;
    }
    size_t len = strlen(s);
    if (len != expected_len) {
        return false;
    }
    for (size_t i = 0; i < len; i++) {
        char c = s[i];
        bool lower_hex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
        if (!lower_hex) {
            return false;
        }
    }
    return true;
}

bool fp_image_hash_valid(const char *hash)
{
    if (!hash || strncmp(hash, "sha256:", 7) != 0) {
        return false;
    }
    return fp_hex_lower_valid(hash + 7, 64);
}

bool fp_token_valid(const char *token)
{
    return fp_hex_lower_valid(token, 64);
}

bool fp_url_scheme_allowed(const char *url, bool allow_http)
{
    if (!url) {
        return false;
    }
    if (strncmp(url, "https://", 8) == 0) {
        return true;
    }
    return allow_http && strncmp(url, "http://", 7) == 0;
}

bool fp_url_valid(const char *url, size_t cap, bool allow_http)
{
    if (!url) {
        return false;
    }
    size_t len = strlen(url);
    if (len == 0 || len >= cap) {
        return false;
    }
    if (!fp_url_scheme_allowed(url, allow_http)) {
        return false;
    }
    size_t scheme_len = strncmp(url, "https://", 8) == 0 ? 8 : 7;
    return len > scheme_len;
}

bool fp_sleep_s_parse(double value, uint32_t *out)
{
    if (value != value) {
        return false; /* NaN never equals itself */
    }
    if (value < (double)FP_SLEEP_S_MIN || value > (double)FP_SLEEP_S_MAX) {
        return false;
    }
    if (value != (double)(uint32_t)value) {
        return false; /* not an exact integer */
    }
    if (out) {
        *out = (uint32_t)value;
    }
    return true;
}

bool fp_fw_version_valid(const char *v)
{
    if (!v) {
        return false;
    }
    size_t len = strlen(v);
    if (len < 1 || len > FP_FW_VERSION_BUF - 1) {
        return false;
    }
    for (size_t i = 0; i < len; i++) {
        char c = v[i];
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                  (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
        if (!ok) {
            return false;
        }
    }
    return true;
}

bool fp_fw_size_parse(double value, uint32_t *out)
{
    if (value != value) {
        return false; /* NaN never equals itself */
    }
    if (value < 1.0 || value > (double)FP_FW_MAX_IMAGE_BYTES) {
        return false;
    }
    if (value != (double)(uint32_t)value) {
        return false; /* not an exact integer */
    }
    if (out) {
        *out = (uint32_t)value;
    }
    return true;
}

bool fp_led_enabled_resolve(bool is_bool, bool value)
{
    return !is_bool || value;
}

bool fp_wifi_setup_resolve(bool is_bool, bool value)
{
    return is_bool && value;
}

fp_download_verdict_t fp_download_verdict(int http_status, uint32_t got,
                                          uint32_t expected_len, bool oversize,
                                          const char *computed_hash,
                                          const char *expected_hash)
{
    if (http_status != 200 || got != expected_len || oversize) {
        return FP_DOWNLOAD_BAD_TRANSFER;
    }
    if (!computed_hash || !expected_hash) {
        return FP_DOWNLOAD_HASH_MISMATCH;
    }
    if (strcmp(computed_hash, expected_hash) != 0) {
        return FP_DOWNLOAD_HASH_MISMATCH;
    }
    return FP_DOWNLOAD_OK;
}

void fp_sha256_to_image_hash(const uint8_t digest[32],
                             char out[FP_IMAGE_HASH_BUF])
{
    memcpy(out, "sha256:", 7);
    for (int i = 0; i < 32; i++) {
        snprintf(out + 7 + i * 2, 3, "%02x", digest[i]);
    }
}

fp_http_class_t fp_http_status_classify(int status)
{
    if (status == 200) {
        return FP_HTTP_CLASS_OK;
    }
    if (status == 401 || status == 403) {
        return FP_HTTP_CLASS_AUTH;
    }
    return FP_HTTP_CLASS_OTHER;
}

bool fp_body_len_plausible(size_t got, size_t legacy_len, size_t max_header)
{
    if (got == legacy_len) {
        return true;
    }
    return got >= legacy_len + FP_CONTAINER_MIN_HEADER &&
           got < legacy_len + max_header;
}

bool fp_hw_type_valid(const char *s)
{
    if (s == NULL) {
        return false;
    }
    size_t n = 0;
    for (; s[n] != '\0'; n++) {
        char c = s[n];
        bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-';
        if (!ok || n >= 64) {
            return false;
        }
    }
    return n >= 1;
}

bool fp_imgfmt_announce(bool imgfmt_bad)
{
    return !imgfmt_bad;
}

bool fp_imgfmt_latch_bad(bool announced, bool transport_complete, size_t got,
                         size_t legacy_len)
{
    return announced && transport_complete && got > 0 && got != legacy_len;
}

int fp_imgfmt_announce_version(bool switch_on, bool day_switch_acts,
                               bool v1_bad, bool v2_bad)
{
    if (v1_bad) {
        return 0;
    }
    if (switch_on && day_switch_acts && !v2_bad) {
        return 2;
    }
    return 1;
}

bool fp_body_len_plausible_for(int announced, size_t got, size_t legacy_len,
                               size_t max_header)
{
    if (fp_body_len_plausible(got, legacy_len, max_header)) {
        return true;
    }
    if (announced != 2) {
        return false;
    }
    size_t stream_max = legacy_len / 4 * 3 + legacy_len % 4 * 3 / 4;
    if (stream_max > FP_CONTAINER_V2_STREAM_MAX) {
        stream_max = FP_CONTAINER_V2_STREAM_MAX;
    }
    return got > FP_CONTAINER_V2_HEADER &&
           got <= FP_CONTAINER_V2_HEADER + stream_max;
}

fp_imgfmt_latch_t fp_imgfmt_latch_for_download(int announced,
                                               bool transport_complete,
                                               size_t got, size_t legacy_len)
{
    if (announced < 1 ||
        !fp_imgfmt_latch_bad(true, transport_complete, got, legacy_len)) {
        return FP_IMGFMT_LATCH_NONE;
    }
    return announced == 2 ? FP_IMGFMT_LATCH_V2 : FP_IMGFMT_LATCH_V1;
}

fp_imgfmt_latch_t fp_imgfmt_latch_for_body(int announced)
{
    return announced == 2 ? FP_IMGFMT_LATCH_V2 : FP_IMGFMT_LATCH_V1;
}

bool fp_claim_token_valid(const char *s)
{
    if (!s) {
        return false;
    }
    size_t n = 0;
    for (; s[n]; n++) {
        char c = s[n];
        if (!((c >= 'A' && c <= 'Z') || (c >= '2' && c <= '7'))) {
            return false;
        }
    }
    return n == FP_NVS_CLAIM_LEN;
}

bool fp_companion_origin_valid(const char *s)
{
    static const char scheme[] = "https://";
    if (!s || strlen(s) > FP_NVS_COMPANION_MAX ||
        strncmp(s, scheme, sizeof(scheme) - 1) != 0) {
        return false;
    }
    const char *p = s + sizeof(scheme) - 1;
    size_t host = 0;
    for (; *p && *p != ':'; p++, host++) {
        char c = *p;
        bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                  (c >= '0' && c <= '9') || c == '.' || c == '-';
        if (!ok) {
            return false;
        }
    }
    if (host == 0) {
        return false;
    }
    if (*p == ':') {
        size_t digits = 0;
        for (p++; *p; p++, digits++) {
            if (*p < '0' || *p > '9') {
                return false;
            }
        }
        return digits >= 1 && digits <= 5;
    }
    return true;
}
