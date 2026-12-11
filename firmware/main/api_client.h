/* SPDX-FileCopyrightText: 2026 YODE PTE LTD
 * SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modified from FlightPortrait (github.com/flightportrait/frame) for
 * SkyPane; the changes are listed in firmware/VENDOR.md. */
/* SkyPane device-protocol client — trimmed from upstream's
 * api_client.c/.h. Upstream implements the full production surface: OTA
 * firmware offers, possession-pairing signed headers, and a versioned
 * target-blob (BYOS override) resolution chain written only by
 * provisioning flows — none of that is compiled here. This project's
 * server base and the per-device enrolment secret are both read from
 * the provisioned secret NVS partition (enrol_secret.h), so the compiled
 * image carries neither. Kept: the two endpoints, all four telemetry
 * headers, and the streamed download with SHA-256 + exact-byte-count
 * verification before any buffer reaches panel.c — PROTOCOL.md §2-3. */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

#include "panel_geometry.h"
#include "validate.h"
#include "wake_telemetry.h"

/* Packed frame size of the selected panel (two nibble-packed pixels per
 * byte, PROTOCOL.md §1): 960000 for the default 1200*1600 panel. */
#define FP_IMAGE_BYTES ((unsigned)FP_PANEL_BYTES)

/* Panel size in pixels, and the room the download buffer keeps for the
 * container header that may precede the pixel payload. */
#define FP_PANEL_W ((unsigned)FP_PANEL_WIDTH)
#define FP_PANEL_H ((unsigned)FP_PANEL_HEIGHT)
#define FP_IMAGE_MAX_HEADER 256u
#define FP_IMAGE_BUF_BYTES (FP_IMAGE_BYTES + FP_IMAGE_MAX_HEADER)
_Static_assert(FP_PANEL_W * FP_PANEL_H / 2 == FP_IMAGE_BYTES,
               "panel size must match the packed image size");

/* Distinct failure classifications the Log Line Contract's step tokens
 * need (firmware/VENDOR.md § Log Line Contract): api_client.c already
 * knows exactly where a request failed, so it reports that here instead
 * of state_machine.c re-deriving it from a single generic esp_err_t.
 * Values are outside every ESP-IDF component's documented error-base
 * range — they are compared for equality only, never passed to
 * ESP_ERROR_CHECK or interpreted by IDF internals. */
#define FP_ERR_HTTP_TRANSPORT  ((esp_err_t)0x00600001) /* couldn't open/connect */
#define FP_ERR_HTTP_STATUS     ((esp_err_t)0x00600002) /* non-200 response */
#define FP_ERR_HTTP_JSON       ((esp_err_t)0x00600003) /* malformed/invalid response body */
#define FP_ERR_IMAGE_VERIFY    ((esp_err_t)0x00600004) /* sha256/size mismatch on download */
#define FP_ERR_HTTP_AUTH       ((esp_err_t)0x00600005) /* server rejected this device's bearer token (401/403); it has been erased */
#define FP_ERR_ENROL_REJECTED  ((esp_err_t)0x00600006) /* setup refused with 401/403: secret wrong or device not registered */
#define FP_ERR_NO_SECRET       ((esp_err_t)0x00600007) /* no valid enrolment secret in the secret partition */
#define FP_ERR_CONFIG          ((esp_err_t)0x00600008) /* API base URL rejected by this build */
#define FP_ERR_NEEDS_SETUP     ((esp_err_t)0x00600009) /* no network to join and none provisioned: Wi-Fi setup needed */

/* One firmware release offer, parsed from the display response's
 * optional "firmware" object. `present` is the only field a caller may
 * read when the object was absent, null, or malformed — every other
 * field is populated only when the whole offer validated (see
 * fp_api_get_display()'s doc comment below). */
typedef struct {
    bool present;
    char version[FP_FW_VERSION_BUF];
    char url[FP_FW_URL_BUF];
    char sha256[FP_IMAGE_HASH_BUF];
    uint32_t size;
} fp_fw_offer_t;

typedef struct {
    char image_url[768];   /* presigned URLs are long */
    char image_hash[80];   /* "sha256:<64 hex>" */
    uint32_t sleep_s;
    /* The bring-up LED toggle. The struct's one *optional* field,
     * unlike the three above it: those three are hard-required and a
     * bad value in any of them rejects the whole response, while this
     * one defaults to true whenever it is absent, null or the wrong JSON
     * type. See fp_api_get_display()'s doc comment below. */
    bool led_enabled;
    /* The OTA offer — likewise optional and permissive: a missing,
     * null, or malformed "firmware" object means fw.present is false
     * and every other field of fw is unspecified. Never rejects the
     * response. */
    fp_fw_offer_t fw;
    /* The site's "Change Wi-Fi" request: true only for an explicit JSON
     * true, then the frame opens a setup session after this wake. Never
     * rejects the response. */
    bool wifi_setup;
} fp_display_t;

/* True once POST /device/v1/setup has stored a bearer token in NVS. */
bool fp_api_has_token(void);

/* POST /device/v1/setup, sending this device's own enrolment secret
 * (read from its dedicated NVS partition — enrol_secret.h). Stores the
 * returned device token in NVS only after validating the complete
 * response (PROTOCOL.md §2: device_token is exactly 64 lowercase hex
 * chars). Returns FP_ERR_NO_SECRET before any network activity if no
 * valid secret is present, or FP_ERR_ENROL_REJECTED if the server
 * refuses the secret with 401/403. */
esp_err_t fp_api_setup(void);

/* Releases any connection kept open between calls in this wake; safe to
 * call when none is open. */
void fp_api_release(void);

/* GET /device/v1/display. Sends the Authorization bearer header, all
 * four telemetry headers, and (whenever one is waiting to be reported)
 * X-Ota-Result, on every call. Rejects the whole response before
 * copying any field if image_hash, sleep_s or image_url fails its
 * PROTOCOL.md §2 validation rule. `led_enabled` and `fw` are
 * deliberately outside that list: both are optional, and no value
 * either can take rejects the response — an absent, null, or malformed
 * "firmware" object simply means out->fw.present is false, never a
 * rejected poll. A result reported via X-Ota-Result is cleared only
 * once this call returns ESP_OK. */
esp_err_t fp_api_get_display(const char *boot_reason, fp_display_t *out);

/* Values of the current wake for the X-Wake-Stats header on the display
 * request. Until this is called no such header is sent. */
void fp_api_set_wake_current(const fp_wake_current_t *cur);

/* Time of the first TLS connect of this wake, kept after fp_api_release()
 * resets its own counter; 0 when no connect was timed. */
uint32_t fp_api_first_connect_ms(void);

/* Container version this wake announces in its display request: 0 for
 * none, 1 or 2. Decided on the first call of a wake and returned unchanged
 * afterwards, so the request headers, the download length gate and the
 * failure latch of one wake all use the same value. */
int fp_api_imgfmt_announced(void);

/* Stream image_url into buf (capacity cap, FP_IMAGE_BUF_BYTES). The body
 * is either the legacy raw image (FP_IMAGE_BYTES) or a container whose
 * length is within the window fp_body_len_plausible_for accepts for the
 * announced version; the SHA-256
 * is computed over every received byte. Returns ESP_OK only when the
 * length gate passes AND the hash matches expected_hash ("sha256:<hex>")
 * - the gate that keeps an unverified buffer from ever reaching the
 * parser or panel.c. *body_len_out is the number of bytes received.
 * *complete_out is true only when the status was 200 and the whole
 * response was received without a read error or timeout; both outputs are
 * set on every return path. */
esp_err_t fp_api_download(const char *url, const char *expected_hash,
                          uint8_t *buf, size_t cap, size_t *body_len_out,
                          bool *complete_out);
