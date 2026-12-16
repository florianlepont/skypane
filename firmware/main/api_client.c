/* SPDX-FileCopyrightText: 2026 YODE PTE LTD
 * SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modified from FlightPortrait (github.com/flightportrait/frame) for
 * SkyPane; the changes are listed in firmware/VENDOR.md. */
#include "api_client.h"

#include <stdio.h>
#include <string.h>

#include "cJSON.h"
#include "esp_app_desc.h"
#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_timer.h"
#include "esp_transport_ssl.h"
#include "mbedtls/sha256.h"
#include "sdkconfig.h"

#include "api_base.h"
#include "battery.h"
#include "diag_format.h"
#include "diag_state.h"
#include "enrol_secret.h"
#include "lever_arm.h"
#include "nvs_schema.h"
#include "setup_prefs.h"
#include "nvs_util.h"
#include "ota.h"
#include "tls_session.h"
#include "validate.h"
#include "wake_guard.h"
#include "wake_record.h"
#include "wifi.h"

static const char *TAG = "fp_api";

#define RESP_MAX 2048               /* poll responses are <1 KB */
#define API_BASE_MAX FP_API_BASE_MAX
#define URL_MAX (API_BASE_MAX + 24) /* base + "/device/v1/display" */

/* Dev builds only (CONFIG_SKYPANE_ALLOW_HTTP): the laptop stub server
 * has no TLS. Production leaves this option unset, so every URL this
 * file touches must be https. */
#ifdef CONFIG_SKYPANE_ALLOW_HTTP
static const bool s_allow_http = true;
#else
static const bool s_allow_http = false;
#endif

/* ------------------------------------------------------- shared per-wake client
 *
 * One esp_http_client handle (and, when the server allows it, one
 * TCP+TLS connection) is reused for every request of a wake - setup,
 * display, and a same-origin image download - instead of a fresh
 * connection per request; tls_session.c carries the TLS session across
 * deep sleep as a best-effort addition on top of it. s_connects/
 * s_first_connect_ms are read once, in fp_api_release(), for the
 * diagnostic line the hardware session uses to explain the per-cycle
 * overhead. */
static esp_http_client_handle_t s_http;
static esp_transport_handle_t s_tls; /* NULL for the dev http:// path */
static char s_origin[API_BASE_MAX];  /* scheme://host[:port] of s_http */
static unsigned s_connects;
static uint32_t s_first_connect_ms;
static int64_t s_connect_started_us;
static bool s_tls_saved; /* fp_tls_session_save() runs at most once/wake */
static uint32_t s_last_first_connect_ms; /* survives fp_api_release() */
static fp_wake_current_t s_wake_cur;
static bool s_wake_cur_set;

/* Every telemetry/auth header any request on the shared handle can carry.
 * Deleting all of them before setting only what the next request needs
 * is what keeps a bearer token or a battery reading from leaking onto a
 * request it was never meant for - esp_http_client does not
 * clear headers on its own between esp_http_client_set_url() calls. */
static void clear_request_headers(esp_http_client_handle_t http)
{
    esp_http_client_delete_header(http, "Authorization");
    esp_http_client_delete_header(http, "Content-Type");
    esp_http_client_delete_header(http, "X-Rssi");
    esp_http_client_delete_header(http, "X-Battery-Mv");
    esp_http_client_delete_header(http, "X-Fw-Version");
    esp_http_client_delete_header(http, "X-Boot-Reason");
    esp_http_client_delete_header(http, "X-Ota-Result");
    esp_http_client_delete_header(http, "X-Wake-Stats");
    esp_http_client_delete_header(http, "X-Diag");
    esp_http_client_delete_header(http, "X-Img-Fmt");
    esp_http_client_delete_header(http, "X-Hw-Type");
}

/* Extracts "scheme://host[:port]" from url, stopping at the first '/'
 * after the scheme - the part esp_http_client keys a TCP+TLS connection
 * on. Used to decide whether a download URL can share s_http (same
 * origin) or needs its own one-shot client. Truncates rather than
 * overruns if url's origin is implausibly long; a truncated result only
 * ever causes the conservative (one-shot, no shared headers) path to be
 * taken, never a wrong match. */
static void url_origin(const char *url, char *out, size_t cap)
{
    if (!cap) {
        return;
    }
    const char *scheme_end = strstr(url, "://");
    const char *scan = scheme_end ? scheme_end + 3 : url;
    const char *slash = strchr(scan, '/');
    size_t len = slash ? (size_t)(slash - url) : strlen(url);
    if (len >= cap) {
        len = cap - 1;
    }
    memcpy(out, url, len);
    out[len] = 0;
}

static void session_connect_noted(void)
{
    if (s_connects == 0) {
        int64_t elapsed_us = esp_timer_get_time() - s_connect_started_us;
        s_first_connect_ms = elapsed_us > 0 ? (uint32_t)(elapsed_us / 1000) : 0;
    }
    s_connects++;
}

static esp_err_t session_event_handler(esp_http_client_event_t *evt)
{
    if (evt->event_id == HTTP_EVENT_ON_CONNECTED) {
        session_connect_noted();
    }
    return ESP_OK;
}

/* Serializes s_tls's current session into RTC memory for the next wake,
 * once per wake - called right after the first request on s_http this
 * wake has returned any HTTP status (esp_http_client's own
 * save_client_session machinery has already captured the session by the
 * time a connect completes, so this just has to run once to persist
 * it). A no-op on the dev http:// path (s_tls is NULL there) and on
 * every call after the first. */
static void maybe_save_tls_session(void)
{
    if (s_tls && !s_tls_saved) {
        fp_tls_session_save(s_tls, s_origin);
        s_tls_saved = true;
    }
}

/* Replaces http_client_new() for every request that
 * shares s_http: the first call this wake creates the handle (attaching
 * a custom SSL transport for https so tls_session.c has something to
 * offer a saved session to before the first connect); every later call
 * just retargets the existing handle. Never calls esp_http_client_open()
 * itself - callers open, and never close after success, so a server that
 * allows it keeps the connection alive across requests. */
static esp_err_t session_client(const char *url, esp_http_client_method_t method,
                                int timeout_ms, esp_http_client_handle_t *out)
{
    if (!s_http) {
        url_origin(url, s_origin, sizeof(s_origin));
        bool https = strncmp(url, "https://", 8) == 0;
        esp_http_client_config_t cfg = {
            .url = url,
            .method = method,
            .crt_bundle_attach = esp_crt_bundle_attach,
            .timeout_ms = timeout_ms,
            .event_handler = session_event_handler,
            /* The request headers (bearer token, X-Diag, X-Wake-Stats and
             * the rest) outgrow the 512-byte default; below this the client
             * logs "Buffer length is small" and splits the write. */
            .buffer_size_tx = 1024,
        };
        if (https) {
            s_tls = esp_transport_ssl_init();
            if (!s_tls) {
                return ESP_ERR_NO_MEM;
            }
            esp_transport_ssl_crt_bundle_attach(s_tls, esp_crt_bundle_attach);
            esp_transport_set_default_port(s_tls, 443);
#if CONFIG_ESP_TLS_CLIENT_SESSION_TICKETS
            cfg.save_client_session = true;
#endif
#if CONFIG_ESP_HTTP_CLIENT_ENABLE_CUSTOM_TRANSPORT
            cfg.transport = s_tls;
#endif
            /* Offered before the transport's first connect, so a session
             * saved by a previous wake gets a chance to abbreviate this
             * wake's very first handshake, best effort. */
            fp_tls_session_offer(s_tls, s_origin);
        }
        s_http = esp_http_client_init(&cfg);
        if (!s_http) {
            if (s_tls) {
                esp_transport_destroy(s_tls);
                s_tls = NULL;
            }
            return ESP_ERR_NO_MEM;
        }
    } else {
        if (esp_http_client_set_url(s_http, url) != ESP_OK ||
            esp_http_client_set_method(s_http, method) != ESP_OK ||
            esp_http_client_set_timeout_ms(s_http, timeout_ms) != ESP_OK) {
            return FP_ERR_HTTP_TRANSPORT;
        }
    }
    *out = s_http;
    return ESP_OK;
}

bool fp_api_has_token(void)
{
    char token[80];
    return fp_nvs_get_str(FP_NVS_DEVICE_TOKEN, token, sizeof(token)) == ESP_OK;
}

/* Resolves and validates the server base URL: read alone from the
 * provisioned secret partition (fp_api_base_load, enrol_secret.h), so a
 * frame whose network was entered on the setup page needs no Wi-Fi keys
 * there. A dev board is provisioned with its own http:// base and only a
 * dev build (CONFIG_SKYPANE_ALLOW_HTTP) accepts it; normalized
 * (fp_api_base_normalize collapses a trailing slash so callers never build
 * "//device...") and checked against this build's scheme policy. Every
 * caller propagates FP_ERR_CONFIG unchanged rather than attempting a
 * request with a rejected or unprovisioned base. */
static esp_err_t api_base_get(char *out, size_t cap)
{
    char base[128];
    esp_err_t err = fp_api_base_load(base, sizeof base);
    if (err != ESP_OK) {
        return err; /* FP_ERR_CONFIG; enrol_secret.c already logged why */
    }
    if (fp_api_base_normalize(base, out, cap) != 0 || out[0] == 0 ||
        !fp_url_valid(out, cap, s_allow_http)) {
        ESP_LOGE(TAG, "API base URL rejected (this build requires https)");
        memset(base, 0, sizeof base);
        return FP_ERR_CONFIG;
    }
    memset(base, 0, sizeof base);
    return ESP_OK;
}

static void auth_header(esp_http_client_handle_t http)
{
    char token[80], bearer[96];
    if (fp_nvs_get_str(FP_NVS_DEVICE_TOKEN, token, sizeof(token)) == ESP_OK) {
        snprintf(bearer, sizeof(bearer), "Bearer %s", token);
        esp_http_client_set_header(http, "Authorization", bearer);
    }
    memset(token, 0, sizeof(token));
    memset(bearer, 0, sizeof(bearer));
}

/* Every telemetry header PROTOCOL.md §2 names, sent unconditionally on
 * every /display call (upstream sends X-Rssi only when nonzero; this
 * project always sends all four so the stub server's telemetry line -
 * and the battery-life measurement - never has a gap). X-Battery-Mv
 * carries one cached adc_oneshot + adc_cali read per wake, taken off the
 * EE02 driver board's own factory sense divider (battery.h); zero is
 * reported - PROTOCOL.md §2's unknown sentinel - if the read fails,
 * never a fabricated value. */
static void telemetry_headers(esp_http_client_handle_t http,
                              const char *boot_reason)
{
    char buf[16];
    int rssi = fp_wifi_rssi();
    snprintf(buf, sizeof(buf), "%d", rssi);
    esp_http_client_set_header(http, "X-Rssi", buf);

    snprintf(buf, sizeof(buf), "%u", (unsigned)fp_battery_mv());
    esp_http_client_set_header(http, "X-Battery-Mv", buf);

    esp_http_client_set_header(http, "X-Fw-Version",
                               esp_app_get_description()->version);
    esp_http_client_set_header(http, "X-Boot-Reason", boot_reason);

    /* Only present while an OTA outcome is still waiting to be
     * reported (fp_ota_record_result); cleared by
     * fp_api_get_display() once this poll gets back a 200. */
    char ota_result[FP_OTA_RESULT_BUF];
    if (fp_ota_result_pending(ota_result, sizeof(ota_result))) {
        esp_http_client_set_header(http, "X-Ota-Result", ota_result);
    }
}

void fp_api_set_wake_current(const fp_wake_current_t *cur)
{
    if (cur) {
        s_wake_cur = *cur;
        s_wake_cur_set = true;
    }
}

uint32_t fp_api_first_connect_ms(void)
{
    return s_last_first_connect_ms;
}

/* Display request only: counters and durations, no identifier. A
 * formatting failure sends no header; telemetry never blocks a poll. */
static void wake_stats_header(esp_http_client_handle_t http)
{
    if (!s_wake_cur_set) {
        return;
    }
    char buf[FP_WAKE_STATS_MAX_LEN + 1];
    int n = fp_wake_telemetry_format(buf, sizeof(buf), &s_wake_cur,
                                     fp_wake_record_previous(), false);
    if (n > 0) {
        esp_http_client_set_header(http, "X-Wake-Stats", buf);
    }
}

/* Display request only: diagnostic counters and codes (diag_format.h), no
 * identifier and no free text. A formatting failure sends no header. */
static void diag_header(esp_http_client_handle_t http)
{
    fp_diag_t d;
    char buf[FP_DIAG_MAX_LEN + 1];
    fp_diag_snapshot(&d);
    if (fp_diag_format(buf, sizeof(buf), &d) > 0) {
        esp_http_client_set_header(http, "X-Diag", buf);
        /* Serial only, outside the Log Line Contract: the bench capture of
         * exactly what the header carried. */
        ESP_LOGI("fp_diag", "x-diag %s", buf);
    }
}

/* Compile-time form of the compressed-image switch; the code behind it is
 * built in every configuration. */
#if defined(CONFIG_SKYPANE_IMAGE_V2) && CONFIG_SKYPANE_IMAGE_V2
#define IMAGE_V2_SWITCH true
#else
#define IMAGE_V2_SWITCH false
#endif

int fp_api_imgfmt_announced(void)
{
    /* Fixed by the first call: every wake is a fresh boot, and the request
     * headers, the length gate and the latch of the wake must agree. */
    static int announced = -1;
    if (announced < 0) {
        char flag[4] = "";
        bool v1_bad = fp_nvs_get_str(FP_NVS_IMGFMT_BAD, flag, sizeof(flag)) == ESP_OK;
        bool v2_bad = fp_nvs_get_str(FP_NVS_IMGFMT_V2_BAD, flag, sizeof(flag)) == ESP_OK;
        announced = fp_imgfmt_announce_version(
            IMAGE_V2_SWITCH, IMAGE_V2_SWITCH && fp_lever_arm_acts_this_wake(),
            v1_bad, v2_bad);
    }
    return announced;
}

/* Display request only: announces the container image format version this
 * wake chose (none after a version 1 failure) and the compiled-in
 * hardware key. A key that fails the grammar sends no header, so a bad
 * build configuration never puts a malformed value on the wire. */
static void capability_headers(esp_http_client_handle_t http)
{
    int announced = fp_api_imgfmt_announced();
    if (announced == 2) {
        esp_http_client_set_header(http, "X-Img-Fmt", "2");
    } else if (announced == 1) {
        esp_http_client_set_header(http, "X-Img-Fmt", "1");
    }
    if (fp_hw_type_valid(CONFIG_SKYPANE_HW_TYPE)) {
        esp_http_client_set_header(http, "X-Hw-Type", CONFIG_SKYPANE_HW_TYPE);
    }
}

/* One esp_http_client config shape (crt_bundle_attach, timeout) for the
 * one case that still needs a fresh, one-shot handle: a download whose
 * URL is not on s_origin (a presigned CDN URL on a different host, say)
 * - carrying the API handle's keep-alive connection or its headers over
 * to an unrelated origin would be pointless and, for the headers, a
 * credential leak. setup/display/same-origin download all
 * go through session_client() instead. */
static esp_http_client_handle_t http_client_new(const char *url,
                                                 esp_http_client_method_t method,
                                                 int timeout_ms)
{
    esp_http_client_config_t cfg = {
        .url = url,
        .method = method,
        .crt_bundle_attach = esp_crt_bundle_attach,
        .timeout_ms = timeout_ms,
    };
    return esp_http_client_init(&cfg);
}

/* Perform a request whose response body fits in RESP_MAX, on the shared
 * s_http handle. If the connection turns out to have been closed by the
 * peer (an HTTP/1.0 server like the LAN stub closes after every
 * response), retries once on a fresh connection - but only once, and
 * only if s_http has already connected successfully at least once this
 * wake (s_connects > 0): a handle's very first connect failing is a real
 * problem no retry fixes, while a later one failing on a handle that
 * already worked is exactly the "server closed the keep-alive" case.
 * Never retries once a response status has been read
 * (esp_http_client_fetch_headers succeeded) - only a transport-level
 * failure before that point is retried. */
static esp_err_t small_request(esp_http_client_handle_t http,
                               const char *body, char *resp, int *resp_len)
{
    bool retry_ok = s_connects > 0;
    bool retried = false;

open_again:
    s_connect_started_us = esp_timer_get_time();
    esp_err_t err = esp_http_client_open(http, body ? strlen(body) : 0);
    if (err != ESP_OK) {
        if (retry_ok && !retried) {
            retried = true;
            esp_http_client_close(http);
            goto open_again;
        }
        if (s_connects == 0 && fp_tls_session_offered()) {
            fp_tls_session_forget();
        }
        return FP_ERR_HTTP_TRANSPORT;
    }
    if (body) {
        int written = esp_http_client_write(http, body, strlen(body));
        if (written != (int)strlen(body)) {
            esp_http_client_close(http);
            if (retry_ok && !retried) {
                retried = true;
                goto open_again;
            }
            if (s_connects == 0 && fp_tls_session_offered()) {
                fp_tls_session_forget();
            }
            return FP_ERR_HTTP_TRANSPORT;
        }
    }
    if (esp_http_client_fetch_headers(http) < 0) {
        esp_http_client_close(http);
        if (retry_ok && !retried) {
            retried = true;
            goto open_again;
        }
        if (s_connects == 0 && fp_tls_session_offered()) {
            fp_tls_session_forget();
        }
        return FP_ERR_HTTP_TRANSPORT;
    }
    maybe_save_tls_session();
    int n = esp_http_client_read_response(http, resp, RESP_MAX - 1);
    int status = esp_http_client_get_status_code(http);
    /* Never close here on a successful read - that is what forced a
     * fresh TCP+TLS connection per request before this plan. The handle
     * stays open (even on a read failure below, which is never retried)
     * for the wake's next request or for fp_api_release()'s eventual
     * cleanup. */
    if (n < 0) {
        return FP_ERR_HTTP_TRANSPORT;
    }
    resp[n] = 0;
    *resp_len = n;

    fp_http_class_t cls = fp_http_status_classify(status);
    if (cls != FP_HTTP_CLASS_OK) {
        /* Bodies can echo validation inputs; never log setup credentials
         * or bearer tokens. Status + length is enough to diagnose. */
        ESP_LOGW(TAG, "HTTP %d (%d-byte response)", status, n);
        return cls == FP_HTTP_CLASS_AUTH ? FP_ERR_HTTP_AUTH : FP_ERR_HTTP_STATUS;
    }
    return ESP_OK;
}

/* ------------------------------------------------------------------ setup */

esp_err_t fp_api_setup(void)
{
    char secret[65];
    esp_err_t err = fp_enrol_secret_load(secret, sizeof(secret));
    if (err != ESP_OK) {
        ESP_LOGE(TAG,
                 "no enrolment secret in the '%s' partition; provision "
                 "this device with firmware/provision.sh",
                 FP_NVS_SECRET_PARTITION);
        return FP_ERR_NO_SECRET;
    }

    uint8_t mac[6];
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    char mac_text[18];
    snprintf(mac_text, sizeof(mac_text),
             "%02x:%02x:%02x:%02x:%02x:%02x",
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);

    cJSON *request = cJSON_CreateObject();
    if (!request) {
        memset(secret, 0, sizeof(secret));
        return ESP_ERR_NO_MEM;
    }
    cJSON_AddStringToObject(request, "mac", mac_text);
    cJSON_AddStringToObject(request, "hw_rev", CONFIG_FP_HW_REV);
    cJSON_AddStringToObject(request, "provision_secret", secret);
    char *body = cJSON_PrintUnformatted(request);
    cJSON_Delete(request);
    memset(secret, 0, sizeof(secret));
    if (!body) {
        return ESP_ERR_NO_MEM;
    }

    char base[API_BASE_MAX], url[URL_MAX];
    err = api_base_get(base, sizeof(base));
    if (err != ESP_OK) {
        memset(body, 0, strlen(body));
        cJSON_free(body);
        return err;
    }
    snprintf(url, sizeof(url), "%s/device/v1/setup", base);
    esp_http_client_handle_t http;
    err = session_client(url, HTTP_METHOD_POST, 15000, &http);
    if (err != ESP_OK) {
        memset(body, 0, strlen(body));
        cJSON_free(body);
        return err;
    }
    clear_request_headers(http);
    esp_http_client_set_header(http, "Content-Type", "application/json");

    char resp[RESP_MAX];
    int n = 0;
    err = small_request(http, body, resp, &n);
    memset(body, 0, strlen(body));
    cJSON_free(body);
    if (err == FP_ERR_HTTP_AUTH) {
        /* Nothing to erase here: setup never had a token to begin with.
         * The secret itself is not at fault for a retry - it stays put
         * for the next wake, which tries again after normal backoff. */
        ESP_LOGW(TAG, "enrolment refused by the server (secret not "
                      "accepted or device not registered)");
        memset(resp, 0, sizeof(resp));
        return FP_ERR_ENROL_REJECTED;
    }
    if (err != ESP_OK) {
        memset(resp, 0, sizeof(resp));
        return err;
    }

    cJSON *json = cJSON_ParseWithLength(resp, (size_t)n);
    const cJSON *tok = json
        ? cJSON_GetObjectItemCaseSensitive(json, "device_token") : NULL;
    bool token_ok = cJSON_IsString(tok) && tok->valuestring &&
        fp_token_valid(tok->valuestring);
    if (!token_ok) {
        if (cJSON_IsString(tok) && tok->valuestring) {
            memset(tok->valuestring, 0, strlen(tok->valuestring));
        }
        cJSON_Delete(json);
        memset(resp, 0, sizeof(resp));
        return FP_ERR_HTTP_JSON;
    }

    err = fp_nvs_set_str(FP_NVS_DEVICE_TOKEN, tok->valuestring);
    if (err == ESP_OK) {
        ESP_LOGI(TAG, "setup accepted; device credential stored");
    }
    memset(tok->valuestring, 0, strlen(tok->valuestring));
    cJSON_Delete(json);
    memset(resp, 0, sizeof(resp));
    return err;
}

/* Ends the wake's shared connection: logs the diagnostic line the
 * hardware session uses to explain the per-cycle overhead (tls_offered/
 * tls_saved_len come from tls_session.c; both are 0/false whenever the
 * TLS-session-persistence config isn't active), then tears down the
 * handle and, since esp_http_client_cleanup() only destroys its own
 * transport_list and never a custom transport handed in via
 * config.transport (confirmed against esp_http_client.c: the custom
 * transport is kept in a separate client->transport field cleanup()
 * never frees), the custom SSL transport too. Safe to call more than
 * once or when nothing was ever opened. */
void fp_api_release(void)
{
    if (s_http) {
        ESP_LOGI(TAG,
                 "http connects=%u first_connect_ms=%u tls_offered=%d tls_saved_len=%u",
                 s_connects, (unsigned)s_first_connect_ms,
                 (int)fp_tls_session_offered(),
                 (unsigned)fp_tls_session_saved_len());
        s_last_first_connect_ms = s_first_connect_ms;
        esp_http_client_cleanup(s_http);
        s_http = NULL;
    }
    if (s_tls) {
        esp_transport_destroy(s_tls);
        s_tls = NULL;
    }
    s_origin[0] = 0;
    s_connects = 0;
    s_first_connect_ms = 0;
    s_connect_started_us = 0;
    s_tls_saved = false;
}

/* Parses the display response's optional "firmware" object into an
 * fp_fw_offer_t. Absent, JSON null, or any other non-object value is
 * silently treated as no offer (out->present stays false, no log line
 * - that is the normal, expected shape of most polls). A present
 * object that fails validation is also no offer, but logs the first
 * field name that failed, since that case is worth a diagnostic line:
 * either the server has a bug, or a compromised/misbehaving server is
 * sending a malformed offer. Never rejects the whole poll either way -
 * PROTOCOL.md's OTA offer field is exactly as optional as led_enabled. */
/* The optional "panel" object (setup_prefs.h): the language and visible
 * window the frame draws its own setup screens with. Anything missing or
 * malformed leaves that value out (NULL), never rejects the poll. */
typedef struct {
    bool has_lang;
    fp_setup_lang_t lang;
    bool has_window;
    fp_setup_window_t window;
    bool has_refused;
    bool refused;
} panel_prefs_t;

static bool u16_of(const cJSON *item, uint16_t *out)
{
    if (!cJSON_IsNumber(item) || item->valuedouble < 0 || item->valuedouble > 65535 ||
        item->valuedouble != (double)(int)item->valuedouble) {
        return false;
    }
    *out = (uint16_t)item->valuedouble;
    return true;
}

static void parse_panel(const cJSON *json, panel_prefs_t *out)
{
    *out = (panel_prefs_t){0};
    const cJSON *panel = cJSON_GetObjectItem(json, "panel");
    if (!cJSON_IsObject(panel)) {
        return;
    }
    const cJSON *lang = cJSON_GetObjectItem(panel, "lang");
    if (cJSON_IsString(lang) && (strcmp(lang->valuestring, "fr") == 0 ||
                                 strcmp(lang->valuestring, "en") == 0)) {
        out->has_lang = true;
        out->lang = lang->valuestring[0] == 'e' ? FP_SETUP_LANG_EN : FP_SETUP_LANG_FR;
    }
    const cJSON *win = cJSON_GetObjectItem(panel, "window");
    uint16_t v[4];
    if (cJSON_IsArray(win) && cJSON_GetArraySize(win) == 4 &&
        u16_of(cJSON_GetArrayItem(win, 0), &v[0]) && u16_of(cJSON_GetArrayItem(win, 1), &v[1]) &&
        u16_of(cJSON_GetArrayItem(win, 2), &v[2]) && u16_of(cJSON_GetArrayItem(win, 3), &v[3])) {
        out->has_window = true;
        out->window = (fp_setup_window_t){v[0], v[1], v[2], v[3]};
    }
    const cJSON *refused = cJSON_GetObjectItem(panel, "refused");
    if (cJSON_IsBool(refused)) {
        out->has_refused = true;
        out->refused = cJSON_IsTrue(refused);
    }
}

static void parse_fw_offer(const cJSON *json, fp_fw_offer_t *out)
{
    *out = (fp_fw_offer_t){0};
    const cJSON *fw = cJSON_GetObjectItem(json, "firmware");
    if (!fw || cJSON_IsNull(fw)) {
        return;
    }
    if (!cJSON_IsObject(fw)) {
        ESP_LOGW(TAG, "ota offer ignored field=firmware");
        return;
    }

    const cJSON *version = cJSON_GetObjectItem(fw, "version");
    const cJSON *url = cJSON_GetObjectItem(fw, "url");
    const cJSON *sha256 = cJSON_GetObjectItem(fw, "sha256");
    const cJSON *size = cJSON_GetObjectItem(fw, "size");

    uint32_t size_val = 0;
    bool size_ok = cJSON_IsNumber(size) && fp_fw_size_parse(size->valuedouble, &size_val);

    const char *bad_field = NULL;
    if (!cJSON_IsString(version) || !fp_fw_version_valid(version->valuestring)) {
        bad_field = "version";
    } else if (!cJSON_IsString(url) ||
               !fp_url_valid(url->valuestring, sizeof(out->url), s_allow_http)) {
        bad_field = "url";
    } else if (!cJSON_IsString(sha256) || !fp_image_hash_valid(sha256->valuestring)) {
        bad_field = "sha256";
    } else if (!size_ok) {
        bad_field = "size";
    }
    if (bad_field) {
        ESP_LOGW(TAG, "ota offer ignored field=%s", bad_field);
        return;
    }

    strlcpy(out->version, version->valuestring, sizeof(out->version));
    strlcpy(out->url, url->valuestring, sizeof(out->url));
    strlcpy(out->sha256, sha256->valuestring, sizeof(out->sha256));
    out->size = size_val;
    out->present = true;
}

/* ---------------------------------------------------------------- display */

esp_err_t fp_api_get_display(const char *boot_reason, fp_display_t *out)
{
    if (!boot_reason || !out) {
        return ESP_ERR_INVALID_STATE;
    }
    char base[API_BASE_MAX], req_url[URL_MAX];
    esp_err_t err = api_base_get(base, sizeof(base));
    if (err != ESP_OK) {
        return err;
    }
    snprintf(req_url, sizeof(req_url), "%s/device/v1/display", base);
    esp_http_client_handle_t http;
    err = session_client(req_url, HTTP_METHOD_GET, 20000, &http);
    if (err != ESP_OK) {
        return err;
    }
    clear_request_headers(http);
    auth_header(http);
    telemetry_headers(http, boot_reason);
    wake_stats_header(http);
    diag_header(http);
    capability_headers(http);

    char resp[RESP_MAX];
    int n = 0;
    err = small_request(http, NULL, resp, &n);
    if (err == FP_ERR_HTTP_AUTH) {
        fp_nvs_erase_key(FP_NVS_DEVICE_TOKEN);
        ESP_LOGW(TAG, "device token rejected; erased, re-enrolling on "
                      "the next wake");
        return FP_ERR_HTTP_AUTH;
    }
    if (err != ESP_OK) {
        return err;
    }

    cJSON *json = cJSON_ParseWithLength(resp, (size_t)n);
    if (!cJSON_IsObject(json)) {
        cJSON_Delete(json);
        memset(resp, 0, sizeof(resp));
        return FP_ERR_HTTP_JSON;
    }
    const cJSON *url = cJSON_GetObjectItem(json, "image_url");
    const cJSON *hash = cJSON_GetObjectItem(json, "image_hash");
    const cJSON *sleep_s = cJSON_GetObjectItem(json, "sleep_s");
    /* The bring-up LED toggle field - deliberately fetched here, outside
     * the rejection block below, and resolved after it. See its resolve
     * expression further down for why. */
    const cJSON *led = cJSON_GetObjectItem(json, "led_enabled");

    uint32_t sleep_val = 0;
    bool sleep_ok = cJSON_IsNumber(sleep_s) &&
        fp_sleep_s_parse(sleep_s->valuedouble, &sleep_val);

    fp_display_t parsed = {0};
    if (!cJSON_IsString(url) ||
        !fp_url_valid(url->valuestring, sizeof(parsed.image_url), s_allow_http) ||
        !cJSON_IsString(hash) || !fp_image_hash_valid(hash->valuestring) ||
        strlen(hash->valuestring) >= sizeof(parsed.image_hash) ||
        !sleep_ok) {
        cJSON_Delete(json);
        memset(resp, 0, sizeof(resp));
        return FP_ERR_HTTP_JSON;
    }
    strlcpy(parsed.image_url, url->valuestring, sizeof(parsed.image_url));
    strlcpy(parsed.image_hash, hash->valuestring, sizeof(parsed.image_hash));
    parsed.sleep_s = sleep_val;
    /* Permissive by design: a missing key yields NULL, and cJSON's type
     * predicates are NULL-safe and answer false, so an absent field
     * resolves to enabled; a null, string or number value is likewise
     * not a boolean, so a malformed value also resolves to enabled; only
     * an explicit JSON `false` yields disabled. Consequence: a server
     * that predates this field, or one with a future bug in it,
     * degrades to the LED behaving exactly as it always did, rather
     * than to a rejected poll and an exponential backoff - trading the
     * device's actual function for a debug LED's preference would be
     * the wrong failure direction, which is why this field is not
     * validated the way image_url/sleep_s are above. */
    parsed.led_enabled = fp_led_enabled_resolve(cJSON_IsBool(led), cJSON_IsTrue(led));

    parse_fw_offer(json, &parsed.fw);

    const cJSON *ws = cJSON_GetObjectItem(json, "wifi_setup");
    parsed.wifi_setup = fp_wifi_setup_resolve(cJSON_IsBool(ws), cJSON_IsTrue(ws));
    panel_prefs_t panel;
    parse_panel(json, &panel);

    *out = parsed;
    cJSON_Delete(json);
    fp_setup_prefs_note(panel.has_lang ? &panel.lang : NULL,
                        panel.has_window ? &panel.window : NULL,
                        panel.has_refused ? &panel.refused : NULL);
    memset(resp, 0, sizeof(resp));
    /* An OTA result carried by this request's X-Ota-Result header (see
     * telemetry_headers()) has now been delivered in a response the
     * server accepted with 200 - only now is it safe to stop resending
     * it on every subsequent poll. */
    fp_ota_result_clear();
    /* Same rule for the X-Diag report: what it carried once is cleared
     * only after a 200 with a valid body. */
    fp_diag_delivered();
    return ESP_OK;
}

/* --------------------------------------------------------------- download */

esp_err_t fp_api_download(const char *url, const char *expected_hash,
                          uint8_t *buf, size_t cap, size_t *body_len_out,
                          bool *complete_out)
{
    /* Outputs are valid on every return path, including early ones. */
    if (body_len_out) {
        *body_len_out = 0;
    }
    if (complete_out) {
        *complete_out = false;
    }
    /* The legacy body is exactly FP_IMAGE_BYTES, the packed frame size of
     * the selected panel (960000 for the 1200*1600 EE02: two nibble-packed
     * pixels per byte, PROTOCOL.md section 1); a container adds a header of
     * up to FP_IMAGE_MAX_HEADER - 1 bytes. The length gate below refuses
     * anything else before the buffer reaches the parser. */
    if (!buf || !body_len_out || !complete_out || cap < FP_IMAGE_BUF_BYTES ||
        !fp_url_valid(url, sizeof(((fp_display_t *)0)->image_url), s_allow_http) ||
        !fp_image_hash_valid(expected_hash)) {
        return ESP_ERR_INVALID_ARG;
    }

    esp_err_t result = ESP_OK;
    size_t got = 0;
    bool oversize = false;
    bool read_err = false;
    bool complete = false;
    int status = 0;

    char origin[API_BASE_MAX];
    url_origin(url, origin, sizeof(origin));
    bool shared = s_http != NULL && strcmp(origin, s_origin) == 0;

    esp_http_client_handle_t http;
    if (shared) {
        esp_err_t err = session_client(url, HTTP_METHOD_GET, 30000, &http);
        if (err != ESP_OK) {
            return err;
        }
        clear_request_headers(http); /* the image request carries none */
    } else {
        http = http_client_new(url, HTTP_METHOD_GET, 30000);
        if (!http) {
            return ESP_ERR_NO_MEM;
        }
    }

    bool retry_ok = shared && s_connects > 0;
    bool retried = false;

open_again:
    if (shared) {
        s_connect_started_us = esp_timer_get_time();
    }
    esp_err_t err = esp_http_client_open(http, 0);
    if (err != ESP_OK) {
        if (retry_ok && !retried) {
            retried = true;
            esp_http_client_close(http);
            goto open_again;
        }
        if (shared && s_connects == 0 && fp_tls_session_offered()) {
            fp_tls_session_forget();
        }
        if (!shared) {
            esp_http_client_cleanup(http);
        }
        return err;
    }
    if (esp_http_client_fetch_headers(http) < 0) {
        esp_http_client_close(http);
        if (retry_ok && !retried) {
            retried = true;
            goto open_again;
        }
        if (shared && s_connects == 0 && fp_tls_session_offered()) {
            fp_tls_session_forget();
        }
        if (!shared) {
            esp_http_client_cleanup(http);
        }
        return ESP_FAIL; /* maps to step=download */
    }
    if (shared) {
        maybe_save_tls_session();
    }

    while (got < cap) {
        int n = esp_http_client_read(http, (char *)buf + got, cap - got);
        /* Bounds a trickling transfer by the whole-wake budget, not
         * just this read's own per-call timeout - a download that
         * dribbles in a few bytes at a time, just under the timeout on
         * every single read, would otherwise never end. */
        fp_wake_checkpoint();
        if (n < 0) {
            read_err = true;
            break;
        }
        if (n == 0) {
            break;
        }
        got += (size_t)n;
    }
    /* A byte past the buffer capacity is a protocol violation. */
    if (got == cap) {
        char extra;
        oversize = esp_http_client_read(http, &extra, 1) > 0;
    }
    status = esp_http_client_get_status_code(http);
    /* Complete means the server delivered a whole 200 response (an
     * oversize one counts: the network did its job) with no read error or
     * timeout; only then may a rejected body be blamed on the format. */
    complete = status == 200 && !read_err &&
               (oversize || esp_http_client_is_complete_data_received(http));
    if (!shared) {
        esp_http_client_cleanup(http);
    }
    /* shared: never close - this is always the wake's last request, so
     * fp_api_release() tears the connection down at the end of the wake;
     * closing it here early would discard a session tls_session.c is
     * about to spend effort saving for nothing. */

    /* Compute the digest only once the transfer itself checks out -
     * hashing the body is wasted work when the transfer is already
     * going to be rejected. The hash covers every received byte, header
     * included. */
    unsigned char digest[32] = {0};
    char hex[FP_IMAGE_HASH_BUF] = "";
    bool length_ok = fp_body_len_plausible_for(fp_api_imgfmt_announced(), got,
                                               FP_IMAGE_BYTES, FP_IMAGE_MAX_HEADER);
    bool transfer_ok = status == 200 && length_ok && !oversize;
    if (transfer_ok) {
        mbedtls_sha256(buf, got, digest, 0);
        fp_sha256_to_image_hash(digest, hex);
    }
    /* A plausible length is passed for both length arguments so the
     * verdict keeps checking status, oversize and hash; an implausible
     * length is a bad transfer. */
    fp_download_verdict_t verdict = transfer_ok
        ? fp_download_verdict(status, (uint32_t)got, (uint32_t)got, oversize,
                              hex, expected_hash)
        : FP_DOWNLOAD_BAD_TRANSFER;

    if (verdict == FP_DOWNLOAD_BAD_TRANSFER) {
        ESP_LOGW(TAG, "download bad: HTTP %d, %lu bytes%s", status,
                 (unsigned long)got, oversize ? " (oversize)" : "");
        result = ESP_FAIL;
    } else if (verdict == FP_DOWNLOAD_HASH_MISMATCH) {
        ESP_LOGW(TAG, "sha256 MISMATCH, dropping image");
        result = FP_ERR_IMAGE_VERIFY; /* never hand an unverified buffer on */
    }

    *body_len_out = got;
    *complete_out = complete;
    return result;
}
