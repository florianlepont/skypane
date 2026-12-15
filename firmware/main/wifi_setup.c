/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* One Wi-Fi setup session (wifi_setup.h). The access point, the wildcard
 * DNS and the HTTP server are started here and stopped here; what the
 * page says and accepts is setup_portal.c, what is kept is
 * wifi_overlay.c. Handlers run in the HTTP server's own task, one at a
 * time, so the session state they share needs no lock; the main task
 * only reads the saved flag and feeds the watchdog. */
#include "wifi_setup.h"

#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#include "bootloader_random.h"
#include "esp_heap_caps.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#include "diag_state.h"
#include "dns_server.h"
#include "fault_screen.h"
#include "nvs_schema.h"
#include "nvs_util.h"
#include "panel.h"
#include "panel_guard.h"
#include "setup_hint.h"
#include "setup_portal.h"
#include "setup_prefs.h"
#include "setup_screen.h"
#include "wake_deadline.h"
#include "wake_guard.h"
#include "wifi.h"
#include "wifi_overlay.h"

static const char *TAG = "fp_setup";

#define SCAN_MAX        20
#define PAGE_CAP        16384
#define BODY_CAP        512
#define LANG_CAP        64
#define AP_CHANNEL      6     /* when the scan finds nothing */
#define AP_MAX_STATIONS 2
#define PORTAL_URL      "http://192.168.4.1/"
/* After a save the done page and its redirect still have to load before
 * the access point goes, or the phone shows a connection error instead. */
#define SAVED_LINGER_US (5 * 1000000LL)
#define LOOP_TICK_MS    250
/* Open connections the setup page serves at once. The web server keeps
 * three sockets of its own on top, and the wildcard DNS one more; the sum
 * stays under CONFIG_LWIP_MAX_SOCKETS so a phone that opens many
 * connections gets the oldest one recycled instead of a refused accept. */
#define HTTP_MAX_OPEN   8
#define HTTP_OWN_SOCKS  3
#define DNS_SOCKS       1

_Static_assert(HTTP_MAX_OPEN + HTTP_OWN_SOCKS + DNS_SOCKS < CONFIG_LWIP_MAX_SOCKETS,
               "the setup page's sockets must fit the lwIP socket table");
_Static_assert(SAVED_LINGER_US / 1000000LL < FP_WAKE_STAGE_AP_DOWN_S,
               "the linger after a save must fit the setup wake's stop stage");

typedef struct {
    wifi_ap_record_t scan[SCAN_MAX];
    fp_portal_net_t nets[SCAN_MAX];
    size_t n_nets;
    char page[PAGE_CAP];
    char body[BODY_CAP];
    volatile bool saved;
    volatile int64_t saved_at_us;
} session_t;

static void wipe(void *p, size_t n)
{
    volatile uint8_t *v = p;
    while (n--) {
        *v++ = 0;
    }
}

const char *fp_setup_result_token(fp_setup_result_t r)
{
    switch (r) {
    case FP_SETUP_SAVED:
        return "saved";
    case FP_SETUP_TIMED_OUT:
        return "timeout";
    case FP_SETUP_NOT_SHOWN:
        return "not_shown";
    default:
        return "failed";
    }
}

/* The SSID suffix from the access point's own MAC, and a passphrase from
 * the hardware RNG. The radio is still off here (the screen must be drawn
 * first), so the RNG is fed by bootloader_random_enable()'s noise source
 * for the draw and switched back afterwards. */
static bool make_secrets(char suffix[5], char pass[9])
{
    uint8_t mac[6];
    if (esp_read_mac(mac, ESP_MAC_WIFI_SOFTAP) != ESP_OK) {
        return false;
    }
    snprintf(suffix, 5, "%02X%02X", mac[4], mac[5]);
    bootloader_random_enable();
    bool ok = fp_setup_pass_make(pass, esp_random);
    bootloader_random_disable();
    return ok && fp_setup_ssid_suffix_valid(suffix);
}

static esp_err_t draw_without_spacing(const uint8_t *buf)
{
    fp_panel_guard_skip_spacing_once();
    return fp_panel_draw(buf);
}

/* Radio off, panel on, then off again: the two are never powered
 * together. Someone is waiting in front of the frame for this screen, so
 * it skips the refresh spacing. The sentinel hash makes the first healthy poll redraw the
 * real picture. */
static bool draw_screen(const char *suffix, const char *pass)
{
    uint8_t *buf = heap_caps_malloc(FP_FAULT_SCREEN_BYTES,
                                    MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!buf) {
        ESP_LOGW(TAG, "setup screen skipped: no PSRAM");
        return false;
    }
    fp_setup_screen_t screen = {
        .lang = fp_setup_prefs_lang(),
        /* Red from the refusal until the person acknowledges it on the
         * site, not only until the refusal is reported. */
        .failed = fp_diag_wifi_refused_pending() || fp_setup_prefs_refused(),
        .window = fp_setup_prefs_window(),
    };
    bool ok = fp_setup_screen_render(buf, &screen, suffix, pass, fp_wake_feed);
    esp_err_t err = ok ? draw_without_spacing(buf) : ESP_ERR_INVALID_ARG;
    wipe(buf, FP_FAULT_SCREEN_BYTES); /* the passphrase is drawn in it */
    heap_caps_free(buf);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "setup screen not drawn err=%s", esp_err_to_name(err));
        return false;
    }
    fp_nvs_set_str(FP_NVS_IMAGE_HASH, FP_SETUP_SCREEN_HASH);
    return true;
}

/* After a window closed with nothing saved: the QR code on the panel no
 * longer works, so it gives way to the hint to hold a key. The radio is
 * already stopped here. */
static void draw_hint(void)
{
    uint8_t *buf = heap_caps_malloc(FP_FAULT_SCREEN_BYTES,
                                    MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!buf) {
        ESP_LOGW(TAG, "setup hint skipped: no PSRAM");
        return;
    }
    fp_setup_window_t window = fp_setup_prefs_window();
    fp_setup_hint_render(buf, fp_setup_prefs_lang(), &window, fp_wake_feed);
    esp_err_t err = fp_panel_draw(buf);
    heap_caps_free(buf);
    if (err == ESP_OK) {
        fp_nvs_set_str(FP_NVS_IMAGE_HASH, FP_SETUP_HINT_HASH);
    } else {
        ESP_LOGW(TAG, "setup hint not drawn err=%s", esp_err_to_name(err));
    }
}

static void sort_by_rssi(wifi_ap_record_t *r, uint16_t n)
{
    for (uint16_t i = 1; i < n; i++) {
        wifi_ap_record_t cur = r[i];
        uint16_t j = i;
        while (j > 0 && r[j - 1].rssi < cur.rssi) {
            r[j] = r[j - 1];
            j--;
        }
        r[j] = cur;
    }
}

/* One active scan with the station interface, strongest first. Returns
 * the channel the access point should use: the strongest network's, so
 * a phone that joins it sees the channel the frame will later join on. */
static uint8_t scan_networks(session_t *ses)
{
    wifi_scan_config_t cfg = { .show_hidden = false };
    uint16_t n = SCAN_MAX;
    ses->n_nets = 0;
    if (esp_wifi_scan_start(&cfg, true) != ESP_OK ||
        esp_wifi_scan_get_ap_records(&n, ses->scan) != ESP_OK) {
        esp_wifi_clear_ap_list();
        return AP_CHANNEL;
    }
    sort_by_rssi(ses->scan, n);
    for (uint16_t i = 0; i < n; i++) {
        ses->nets[i].ssid = (const char *)ses->scan[i].ssid;
        ses->nets[i].rssi = ses->scan[i].rssi;
        ses->nets[i].open = ses->scan[i].authmode == WIFI_AUTH_OPEN;
    }
    ses->n_nets = n;
    return n > 0 && ses->scan[0].primary >= 1 && ses->scan[0].primary <= 13
               ? ses->scan[0].primary
               : AP_CHANNEL;
}

static esp_err_t start_ap(session_t *ses, const char *suffix,
                          const char *pass, esp_netif_t **ap_netif)
{
    esp_err_t err = esp_netif_init();
    if (err == ESP_OK || err == ESP_ERR_INVALID_STATE) {
        err = esp_event_loop_create_default();
    }
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    *ap_netif = esp_netif_create_default_wifi_ap();
    if (!*ap_netif) {
        return ESP_FAIL;
    }
    err = fp_wifi_platform_init();
    if (err == ESP_OK) {
        err = esp_wifi_set_mode(WIFI_MODE_STA);
    }
    if (err == ESP_OK) {
        err = esp_wifi_start();
    }
    if (err != ESP_OK) {
        return err;
    }
    uint8_t channel = scan_networks(ses);
    wifi_config_t ap = { 0 };
    char ssid[sizeof(ap.ap.ssid)];
    if (!fp_setup_ssid(ssid, sizeof(ssid), suffix)) {
        return ESP_ERR_INVALID_ARG;
    }
    memcpy(ap.ap.ssid, ssid, strlen(ssid));
    ap.ap.ssid_len = (uint8_t)strlen(ssid);
    memcpy(ap.ap.password, pass, strlen(pass));
    ap.ap.channel = channel;
    ap.ap.max_connection = AP_MAX_STATIONS;
    ap.ap.authmode = WIFI_AUTH_WPA2_PSK;
    err = esp_wifi_set_mode(WIFI_MODE_APSTA);
    if (err == ESP_OK) {
        err = esp_wifi_set_config(WIFI_IF_AP, &ap);
    }
    wipe(&ap, sizeof(ap));
    ESP_LOGI(TAG, "setup ap up ch=%u nets=%u err=%s", channel,
             (unsigned)ses->n_nets, esp_err_to_name(err));
    return err;
}

static fp_portal_lang_t req_lang(httpd_req_t *req)
{
    char v[LANG_CAP] = "";
    esp_err_t err =
        httpd_req_get_hdr_value_str(req, "Accept-Language", v, sizeof(v));
    return fp_portal_lang(err == ESP_OK || err == ESP_ERR_HTTPD_RESULT_TRUNC
                              ? v
                              : NULL);
}

static esp_err_t send_page(httpd_req_t *req, const fp_portal_buf_t *b)
{
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    if (b->overflow) {
        httpd_resp_set_status(req, "500 Internal Server Error");
        return httpd_resp_send(req, NULL, 0);
    }
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_send(req, b->p, (ssize_t)b->len);
}

/* Every address the page does not serve, the phones' probe paths
 * included, answers 302 to the page with a small body: that answer is
 * what makes a phone open the page as a sign-in page. */
static esp_err_t send_redirect(httpd_req_t *req, const char *location)
{
    httpd_resp_set_status(req, "302 Found");
    httpd_resp_set_hdr(req, "Location", location);
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_sendstr(req, "<a href=\"" PORTAL_URL "\">SkyPane</a>");
}

static bool scanned_open(const session_t *ses, const char *ssid, bool *open)
{
    for (size_t i = 0; i < ses->n_nets; i++) {
        if (strcmp(ses->nets[i].ssid, ssid) == 0) {
            *open = ses->nets[i].open;
            return true;
        }
    }
    return false;
}

/* The path only: a query can carry a network name. */
static void log_path(const char *method, const char *uri)
{
    size_t n = strcspn(uri, "?");
    ESP_LOGI(TAG, "setup %s %.*s", method, (int)(n > 64 ? 64 : n), uri);
}

static esp_err_t on_get(httpd_req_t *req)
{
    session_t *ses = req->user_ctx;
    log_path("GET", req->uri);
    fp_portal_lang_t lang = req_lang(req);
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, ses->page, sizeof(ses->page));
    const char *q = fp_portal_query(req->uri);
    char ssid[33] = "";
    switch (fp_portal_route("GET", req->uri)) {
    case FP_PORTAL_LIST:
        fp_portal_page_list(&b, lang, ses->nets, ses->n_nets);
        break;
    case FP_PORTAL_NETWORK: {
        char o[2] = "";
        if (!fp_portal_param(q, strlen(q), "s", ssid, sizeof(ssid))) {
            return send_redirect(req, PORTAL_URL);
        }
        fp_portal_param(q, strlen(q), "o", o, sizeof(o));
        fp_portal_page_network(&b, lang, ssid, o[0] == '1', 0);
        break;
    }
    case FP_PORTAL_OTHER:
        fp_portal_page_other(&b, lang, 0);
        break;
    case FP_PORTAL_DONE:
        fp_portal_param(q, strlen(q), "s", ssid, sizeof(ssid));
        fp_portal_page_done(&b, lang, ssid);
        break;
    default:
        return send_redirect(req, PORTAL_URL);
    }
    return send_page(req, &b);
}

static bool read_body(httpd_req_t *req, char *body, size_t cap)
{
    if (req->content_len >= cap) {
        return false;
    }
    size_t got = 0;
    int timeouts = 0;
    while (got < req->content_len) {
        int r = httpd_req_recv(req, body + got, req->content_len - got);
        if (r == HTTPD_SOCK_ERR_TIMEOUT && ++timeouts < 3) {
            continue;
        }
        if (r <= 0) {
            return false;
        }
        got += (size_t)r;
    }
    body[got] = 0;
    return true;
}

/* A bad entry goes back to the page it came from with its message: the
 * password page of a scanned network, otherwise the typed-name page. */
static esp_err_t answer_bad_save(httpd_req_t *req, session_t *ses,
                                 const char *ssid, fp_portal_save_t res)
{
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, ses->page, sizeof(ses->page));
    bool open = false;
    if (res == FP_PORTAL_SAVE_BAD_PASS && scanned_open(ses, ssid, &open)) {
        fp_portal_page_network(&b, req_lang(req), ssid, open, (int)res);
    } else {
        fp_portal_page_other(&b, req_lang(req), (int)res);
    }
    return send_page(req, &b);
}

static esp_err_t on_save(httpd_req_t *req)
{
    session_t *ses = req->user_ctx;
    char ssid[33] = "";
    char pass[65] = "";
    char picked[33] = ""; /* read_save empties ssid on a refusal */
    fp_portal_save_t res = FP_PORTAL_SAVE_BAD_SSID;
    if (read_body(req, ses->body, sizeof(ses->body))) {
        size_t len = strlen(ses->body);
        fp_portal_param(ses->body, len, "ssid", picked, sizeof(picked));
        res = fp_portal_read_save(ses->body, len, ssid, pass);
    }
    wipe(ses->body, sizeof(ses->body));
    if (res != FP_PORTAL_SAVE_OK) {
        return answer_bad_save(req, ses, picked, res);
    }
    esp_err_t err = fp_wifi_overlay_stage(ssid, pass);
    wipe(pass, sizeof(pass));
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "setup save failed err=%s", esp_err_to_name(err));
        httpd_resp_set_status(req, "500 Internal Server Error");
        return httpd_resp_send(req, NULL, 0);
    }
    fp_portal_buf_t loc;
    char where[16 + 3 * 32 + 1];
    fp_portal_buf_init(&loc, where, sizeof(where));
    fp_portal_put_urlenc(&loc, ssid);
    char location[sizeof(where) + 8];
    snprintf(location, sizeof(location), "/done?s=%s", where);
    ses->saved_at_us = esp_timer_get_time();
    ses->saved = true;
    ESP_LOGI(TAG, "setup network saved");
    httpd_resp_set_status(req, "303 See Other");
    httpd_resp_set_hdr(req, "Location", location);
    return httpd_resp_send(req, NULL, 0);
}

static httpd_handle_t start_http(session_t *ses)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.uri_match_fn = httpd_uri_match_wildcard;
    cfg.lru_purge_enable = true;
    cfg.max_open_sockets = HTTP_MAX_OPEN;
    httpd_handle_t h = NULL;
    if (httpd_start(&h, &cfg) != ESP_OK) {
        return NULL;
    }
    const httpd_uri_t save = {
        .uri = "/save", .method = HTTP_POST, .handler = on_save,
        .user_ctx = ses,
    };
    const httpd_uri_t any = {
        .uri = "/*", .method = HTTP_GET, .handler = on_get, .user_ctx = ses,
    };
    if (httpd_register_uri_handler(h, &save) != ESP_OK ||
        httpd_register_uri_handler(h, &any) != ESP_OK) {
        httpd_stop(h);
        return NULL;
    }
    return h;
}

/* Until a save has had time to show the done page, the window ends, or
 * the wake budget runs out. The watchdog is fed on every tick. */
static fp_setup_result_t serve_window(session_t *ses, uint32_t window_s)
{
    const int64_t end = esp_timer_get_time() + (int64_t)window_s * 1000000LL;
    while (esp_timer_get_time() < end && !fp_wake_expired()) {
        if (ses->saved &&
            esp_timer_get_time() - ses->saved_at_us >= SAVED_LINGER_US) {
            return FP_SETUP_SAVED;
        }
        vTaskDelay(pdMS_TO_TICKS(LOOP_TICK_MS));
        fp_wake_feed();
    }
    return ses->saved ? FP_SETUP_SAVED : FP_SETUP_TIMED_OUT;
}

static fp_setup_result_t run_ap(session_t *ses, const char *suffix,
                                const char *pass, uint32_t window_s)
{
    esp_netif_t *ap_netif = NULL;
    dns_server_handle_t dns = NULL;
    httpd_handle_t http = NULL;
    fp_setup_result_t res = FP_SETUP_FAILED;
    if (start_ap(ses, suffix, pass, &ap_netif) == ESP_OK) {
        dns_server_config_t dcfg = {
            .num_of_entries = 1,
            .item = { { .name = "*", .if_key = "WIFI_AP_DEF" } },
        };
        dns = start_dns_server(&dcfg);
        http = dns ? start_http(ses) : NULL;
        if (http) {
            fp_wake_feed();
            res = serve_window(ses, window_s);
        }
    }
    if (http) {
        httpd_stop(http);
    }
    if (dns) {
        stop_dns_server(dns);
    }
    fp_wifi_stop();
    if (ap_netif) {
        esp_netif_destroy_default_wifi(ap_netif);
    }
    return res;
}

fp_setup_result_t fp_wifi_setup_run(uint32_t window_s)
{
    fp_wake_guard_rearm(
        FP_WAKE_SETUP_BUDGET_S(CONFIG_FP_MAX_GUARD_WAIT_S, window_s));
    fp_wifi_stop();
    char suffix[5] = "";
    char pass[9] = "";
    fp_setup_result_t res = FP_SETUP_NOT_SHOWN;
    if (make_secrets(suffix, pass) && draw_screen(suffix, pass)) {
        session_t *ses = heap_caps_calloc(1, sizeof(*ses),
                                          MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
        res = FP_SETUP_FAILED;
        if (ses) {
            res = run_ap(ses, suffix, pass, window_s);
            wipe(ses, sizeof(*ses));
            heap_caps_free(ses);
        }
        if (res != FP_SETUP_SAVED && !fp_wake_expired()) {
            draw_hint();
        }
    }
    wipe(pass, sizeof(pass));
    ESP_LOGI(TAG, "setup end result=%s", fp_setup_result_token(res));
    return res;
}
