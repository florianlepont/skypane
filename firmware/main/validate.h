/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Every rule a display-response field or a downloaded image must satisfy
 * before it is trusted, kept apart from api_client.c so each rule is a
 * pure function: no ESP-IDF, no I/O, compiled and asserted on a host by
 * firmware/tests/test_validate.c. api_client.c calls these; it does not
 * re-derive the rules itself. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* sleep_s bounds: one day is the longest legitimate sleep a server can
 * hand out. Anything larger is a hostile or buggy response, not a value
 * to honor. */
#define FP_SLEEP_S_MIN 1u
#define FP_SLEEP_S_MAX 86400u

/* "sha256:" (7) + 64 lowercase hex chars + NUL. */
#define FP_IMAGE_HASH_BUF 72

/* esp_app_desc_t.version is char[32]; one byte reserved for the NUL. */
#define FP_FW_VERSION_BUF 32

/* Generous bound for a firmware release image URL. */
#define FP_FW_URL_BUF 256

/* One OTA slot's size (firmware/partitions.csv: ota_0/ota_1 are each
 * 0x250000 bytes) - a firmware offer's size field can never legitimately
 * exceed what a slot can hold. */
#define FP_FW_MAX_IMAGE_BYTES 0x250000u

/* Smallest valid container header, in bytes. */
#define FP_CONTAINER_MIN_HEADER 24u
/* Header of a version 2 container, and the largest compressed stream the
 * server will send and the frame will accept (the server's own cap). */
#define FP_CONTAINER_V2_HEADER 28u
#define FP_CONTAINER_V2_STREAM_MAX 524288u

/* True iff s is exactly expected_len lowercase hex characters (0-9, a-f).
 * NULL, wrong length, or any uppercase/non-hex byte is false. The one
 * hex-shape check every other validator in this module is built from. */
bool fp_hex_lower_valid(const char *s, size_t expected_len);

/* True iff hash is "sha256:" followed by exactly 64 lowercase hex chars. */
bool fp_image_hash_valid(const char *hash);

/* True iff token is exactly 64 lowercase hex chars (the device bearer
 * token and the enrolment secret share this shape). */
bool fp_token_valid(const char *token);

/* True iff url's scheme is allowed: "https://" always; "http://" only
 * when allow_http is set (CONFIG_SKYPANE_ALLOW_HTTP, dev builds only).
 * Case-sensitive - the server and fp_api_base_normalize both emit
 * lowercase schemes, so an uppercase scheme is never legitimate. */
bool fp_url_scheme_allowed(const char *url, bool allow_http);

/* True iff url is non-NULL, fits in cap bytes including the NUL, has an
 * allowed scheme, and has at least one byte of content after the scheme. */
bool fp_url_valid(const char *url, size_t cap, bool allow_http);

/* Parses value as sleep_s: must be an exact integer in
 * FP_SLEEP_S_MIN..FP_SLEEP_S_MAX. Rejects NaN, negatives and fractions.
 * *out is written only on success; left untouched on rejection. */
bool fp_sleep_s_parse(double value, uint32_t *out);

/* True iff v is 1 to (FP_FW_VERSION_BUF - 1) bytes, every byte one of
 * [A-Za-z0-9._-]. NULL, empty, too long, or any other byte (including
 * ';' and '/') is false. The set excludes ';' because the device
 * reports OTA results as "<token>;<version>" and excludes '/' so a
 * version string can never be mistaken for a path. */
bool fp_fw_version_valid(const char *v);

/* True when s is a claim token (nvs_schema.h FP_NVS_CLAIM): exactly
 * FP_NVS_CLAIM_LEN characters of the RFC 4648 base32 alphabet, upper case
 * A-Z and 2-7, no padding. */
bool fp_claim_token_valid(const char *s);

/* True when s is a companion origin (nvs_schema.h FP_NVS_COMPANION):
 * "https://" then a host of letters, digits, dots and hyphens, then
 * optionally ":" and 1 to 5 digits, nothing else, at most
 * FP_NVS_COMPANION_MAX characters. */
bool fp_companion_origin_valid(const char *s);

/* Parses value as a firmware image size in bytes: must be an exact
 * integer in 1..FP_FW_MAX_IMAGE_BYTES. Rejects NaN, zero, negatives,
 * fractions and anything past one OTA slot. *out is written only on
 * success; left untouched on rejection. */
bool fp_fw_size_parse(double value, uint32_t *out);

/* Resolves the led_enabled field. Permissive by design: an absent field
 * or a value of the wrong JSON type is not a boolean, so it resolves to
 * enabled (the LED's prior behavior); only an explicit JSON `false`
 * disables it. A debug LED's preference must never cost a rejected poll. */
bool fp_led_enabled_resolve(bool is_bool, bool value);

/* Resolves the optional wifi_setup field, the site's "Change Wi-Fi"
 * request: only an explicit JSON `true` opens a setup session; absent,
 * null or any other type is no request, never a rejected poll. */
bool fp_wifi_setup_resolve(bool is_bool, bool value);

typedef enum {
    FP_DOWNLOAD_OK,            /* transfer and hash both check out       */
    FP_DOWNLOAD_BAD_TRANSFER,  /* wrong status, wrong length, or oversize */
    FP_DOWNLOAD_HASH_MISMATCH, /* transfer fine, sha256 does not match    */
} fp_download_verdict_t;

/* Gate for a completed image download. Checks the transfer (status,
 * exact byte count, no trailing bytes) before comparing hashes, and
 * fails closed as HASH_MISMATCH if either hash is NULL. */
fp_download_verdict_t fp_download_verdict(int http_status, uint32_t got,
                                          uint32_t expected_len, bool oversize,
                                          const char *computed_hash,
                                          const char *expected_hash);

/* Renders a 32-byte SHA-256 digest as "sha256:" + 64 lowercase hex
 * chars into out (must be at least FP_IMAGE_HASH_BUF bytes). */
void fp_sha256_to_image_hash(const uint8_t digest[32],
                             char out[FP_IMAGE_HASH_BUF]);

typedef enum {
    FP_HTTP_CLASS_OK,    /* 200                                         */
    FP_HTTP_CLASS_AUTH,  /* 401 or 403 - this device's credential is no
                          * longer accepted                             */
    FP_HTTP_CLASS_OTHER, /* any other status                            */
} fp_http_class_t;

/* Classifies an HTTP status code for the caller's retry/erase decision.
 * AUTH is its own class, distinct from every other non-200 status,
 * because only AUTH means "this credential is dead" - a 5xx or 404 says
 * nothing about the credential and must never erase it. */
fp_http_class_t fp_http_status_classify(int status);

/* True iff got is the legacy raw size, or a framed size: legacy_len plus a
 * header of FP_CONTAINER_MIN_HEADER up to (excluding) max_header bytes. */
bool fp_body_len_plausible(size_t got, size_t legacy_len, size_t max_header);

/* True iff s matches [a-z0-9-]{1,64}; NULL is false. */
bool fp_hw_type_valid(const char *s);

/* True iff the frame may announce the container format (the sticky
 * failure flag is clear). */
bool fp_imgfmt_announce(bool imgfmt_bad);

/* True iff the sticky failure flag should latch: the container was
 * announced, the whole transfer completed, and a non-empty body of a size
 * other than legacy_len was rejected. Incomplete transfers never latch. */
bool fp_imgfmt_latch_bad(bool announced, bool transport_complete, size_t got,
                         size_t legacy_len);

/* Container version the display request announces: 0 for none, 1 or 2.
 * The sticky version 1 failure flag silences everything (as before). With
 * the compressed-image switch off the answer is 1. With it on, 2 is chosen
 * only on a wake where the shared day switch lets the levers act and the
 * version 2 failure flag is clear; otherwise 1. */
int fp_imgfmt_announce_version(bool switch_on, bool day_switch_acts,
                               bool v1_bad, bool v2_bad);

/* fp_body_len_plausible for the announced version: with 2 announced a body
 * is also plausible when it is longer than the version 2 header and at most
 * that header plus min(FP_CONTAINER_V2_STREAM_MAX, legacy_len * 3 / 4), the
 * server's own rule for sending a compressed body at all. With 0 or 1
 * announced the window is exactly fp_body_len_plausible's. */
bool fp_body_len_plausible_for(int announced, size_t got, size_t legacy_len,
                               size_t max_header);

/* Which sticky flag a rejected image should set. */
typedef enum {
    FP_IMGFMT_LATCH_NONE = 0,
    FP_IMGFMT_LATCH_V1,  /* stop announcing the container at all          */
    FP_IMGFMT_LATCH_V2,  /* stop announcing version 2, keep announcing 1  */
} fp_imgfmt_latch_t;

/* The download itself was rejected (length gate or hash). With 2 announced a
 * fully received, non-empty body of a size other than legacy_len sets the
 * version 2 flag only; with 1 announced the existing rule
 * (fp_imgfmt_latch_bad) applies; an incomplete transfer, or nothing
 * announced, never latches. */
fp_imgfmt_latch_t fp_imgfmt_latch_for_download(int announced,
                                               bool transport_complete,
                                               size_t got, size_t legacy_len);

/* A fully received, hash-verified body failed the container checks or the
 * decode. One step down from version 2; version 1 and nothing announced keep
 * setting the version 1 flag exactly as before. */
fp_imgfmt_latch_t fp_imgfmt_latch_for_body(int announced);
