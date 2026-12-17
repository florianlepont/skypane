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
#include "enrol_secret.h"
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
#include "wizard_portal.h"

static const char *TAG = "fp_setup";

#define SCAN_MAX        20
#define BODY_CAP        512
#define LANG_CAP        64
#define AP_CHANNEL      6     /* when the scan finds nothing */
#define AP_MAX_STATIONS 2
#define PORTAL_URL      "http://192.168.4.1/"
/* After a save the done page and its redirect still have to load before
 * the access point goes, or the phone shows a connection error instead. */
#define SAVED_LINGER_US (5 * 1000000LL)
#define LOOP_TICK_MS    250
/* First setup: the longest a trial join may take. Once joined, the frame
 * shares its home network with the phone for the online wizard, for at
 * most ONLINE_KEEP_S, or until the wizard sends the phone to /fin (the
 * page then gets FIN_LINGER_US to load), or until no phone has been on
 * the access point for ALONE_US. */
#define TRIAL_MAX_US    (30 * 1000000LL)
#define ONLINE_KEEP_S   1200u
#define FIN_LINGER_US   (3 * 1000000LL)
#define ALONE_US        (60 * 1000000LL)
/* Open connections the setup page serves at once. The web server keeps
 * three sockets of its own on top, and the wildcard DNS one more; the sum
 * stays under CONFIG_LWIP_MAX_SOCKETS so a phone that opens many
 * connections gets the oldest one recycled instead of a refused accept. */
#define HTTP_MAX_OPEN   8
#define HTTP_OWN_SOCKS  3
#define DNS_SOCKS       2     /* the wildcard answer, and the relay's own */

_Static_assert(HTTP_MAX_OPEN + HTTP_OWN_SOCKS + DNS_SOCKS < CONFIG_LWIP_MAX_SOCKETS,
               "the setup page's sockets must fit the lwIP socket table");
_Static_assert(SAVED_LINGER_US / 1000000LL < FP_WAKE_STAGE_AP_DOWN_S,
               "the linger after a save must fit the setup wake's stop stage");

typedef struct {
    wifi_ap_record_t scan[SCAN_MAX];
    fp_portal_net_t nets[SCAN_MAX];
    size_t n_nets;
    char page[FP_PORTAL_PAGE_CAP];
    char body[BODY_CAP];
    volatile bool saved;
    volatile int64_t saved_at_us;
    /* First setup (wizard_portal.h): the pages, the trial join and the
     * Continuer link. trial_pass holds the typed password from the save
     * until the main task hands it to the driver, then is zeroed. */
    bool wizard;
    char continue_url[FP_WIZARD_URL_CAP];
    char trial_ssid[33];
    char trial_pass[65];
    volatile bool trial_pending;
    volatile fp_wizard_join_t join;
    int64_t trial_started_us;
    int64_t joined_at_us;
    volatile bool fin;
    volatile int64_t fin_at_us;
    esp_netif_t *ap_netif;
    dns_server_handle_t dns;
    bool sharing;
    int64_t alone_since_us;
} session_t;

/* The pictures of the first-setup pages, embedded by CMakeLists.txt. */
extern const uint8_t portal_a320_start[] asm("_binary_portal_a320_webp_start");
extern const uint8_t portal_a320_end[] asm("_binary_portal_a320_webp_end");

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
static bool draw_screen(const char *suffix, const char *pass, bool first)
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
        .first = first,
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

static esp_err_t send_picture(httpd_req_t *req, const uint8_t *start,
                               const uint8_t *end)
{
    httpd_resp_set_type(req, "image/webp");
    httpd_resp_set_hdr(req, "Cache-Control", "max-age=3600");
    return httpd_resp_send(req, (const char *)start, end - start);
}

static esp_err_t send_status(httpd_req_t *req, session_t *ses)
{
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, ses->page, sizeof(ses->page));
    fp_wizard_status_json(&b, ses->join);
    httpd_resp_set_hdr(req, "Cache-Control", "no-store");
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_send(req, b.p, (ssize_t)b.len);
}

/* The join page shows the network being tried; before any save there is
 * nothing to show and the list comes back. */
static esp_err_t wizard_join_page(httpd_req_t *req, session_t *ses,
                                  fp_portal_buf_t *b)
{
    fp_wizard_join_t join = ses->join;
    if (join == FP_WIZARD_JOIN_NONE) {
        return send_redirect(req, "/wifi");
    }
    fp_wizard_page_join(b, req_lang(req), ses->trial_ssid, join,
                        ses->continue_url);
    return send_page(req, b);
}

/* GET on a first setup: the wizard's pages over the same routes. */
static esp_err_t wizard_get(httpd_req_t *req, session_t *ses)
{
    fp_portal_lang_t lang = req_lang(req);
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, ses->page, sizeof(ses->page));
    const char *q = fp_portal_query(req->uri);
    char ssid[33] = "";
    char o[2] = "";
    switch (fp_portal_route("GET", req->uri)) {
    case FP_PORTAL_LIST:
        fp_wizard_page_welcome(&b, lang);
        break;
    case FP_PORTAL_WIFI:
        fp_wizard_page_wifi(&b, lang, ses->nets, ses->n_nets);
        break;
    case FP_PORTAL_NETWORK:
        if (!fp_portal_param(q, strlen(q), "s", ssid, sizeof(ssid))) {
            return send_redirect(req, "/wifi");
        }
        fp_portal_param(q, strlen(q), "o", o, sizeof(o));
        fp_wizard_page_password(&b, lang, ssid, o[0] == '1', 0);
        break;
    case FP_PORTAL_OTHER:
        fp_wizard_page_other(&b, lang, 0);
        break;
    case FP_PORTAL_JOIN:
    case FP_PORTAL_DONE:
        return wizard_join_page(req, ses, &b);
    case FP_PORTAL_STATUS:
        return send_status(req, ses);
    case FP_PORTAL_PLANE:
        return send_picture(req, portal_a320_start, portal_a320_end);
    case FP_PORTAL_FIN:
        if (ses->join != FP_WIZARD_JOIN_JOINED) {
            return send_redirect(req, "/");
        }
        fp_wizard_page_fin(&b, lang);
        if (!ses->fin) {
            ses->fin_at_us = esp_timer_get_time();
            ses->fin = true;
        }
        break;
    default:
        return send_redirect(req, PORTAL_URL);
    }
    return send_page(req, &b);
}

static esp_err_t on_get(httpd_req_t *req)
{
    session_t *ses = req->user_ctx;
    log_path("GET", req->uri);
    if (ses->wizard) {
        return wizard_get(req, ses);
    }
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
    case FP_PORTAL_WIFI:
        fp_portal_page_list(&b, lang, ses->nets, ses->n_nets);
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
    bool scanned =
        res == FP_PORTAL_SAVE_BAD_PASS && scanned_open(ses, ssid, &open);
    if (scanned && ses->wizard) {
        fp_wizard_page_password(&b, req_lang(req), ssid, open, (int)res);
    } else if (scanned) {
        fp_portal_page_network(&b, req_lang(req), ssid, open, (int)res);
    } else if (ses->wizard) {
        fp_wizard_page_other(&b, req_lang(req), (int)res);
    } else {
        fp_portal_page_other(&b, req_lang(req), (int)res);
    }
    return send_page(req, &b);
}

/* 303 to path followed by ssid percent-encoded. */
static esp_err_t send_see_other(httpd_req_t *req, const char *path,
                                const char *ssid)
{
    fp_portal_buf_t loc;
    char where[16 + 3 * 32 + 1];
    fp_portal_buf_init(&loc, where, sizeof(where));
    fp_portal_put_urlenc(&loc, ssid);
    char location[sizeof(where) + 8];
    snprintf(location, sizeof(location), "%s%s", path, where);
    httpd_resp_set_status(req, "303 See Other");
    httpd_resp_set_hdr(req, "Location", location);
    return httpd_resp_send(req, NULL, 0);
}

/* First setup: the main task tries the staged network while the access
 * point stays up (serve_wizard); the page follows it on /join. A save
 * that arrives while a join runs only goes back to that page. */
static esp_err_t start_trial(httpd_req_t *req, session_t *ses,
                             const char *ssid, const char *pass)
{
    strlcpy(ses->trial_ssid, ssid, sizeof(ses->trial_ssid));
    strlcpy(ses->trial_pass, pass, sizeof(ses->trial_pass));
    ses->join = FP_WIZARD_JOIN_TRYING;
    ses->trial_pending = true;
    ESP_LOGI(TAG, "setup trial join requested");
    return send_see_other(req, "/join?s=", ssid);
}

static esp_err_t on_save(httpd_req_t *req)
{
    session_t *ses = req->user_ctx;
    if (ses->wizard && ses->join == FP_WIZARD_JOIN_TRYING) {
        return send_see_other(req, "/join?s=", ses->trial_ssid);
    }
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
    if (err == ESP_OK && ses->wizard) {
        err = start_trial(req, ses, ssid, pass);
        wipe(pass, sizeof(pass));
        return err;
    }
    wipe(pass, sizeof(pass));
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "setup save failed err=%s", esp_err_to_name(err));
        httpd_resp_set_status(req, "500 Internal Server Error");
        return httpd_resp_send(req, NULL, 0);
    }
    ses->saved_at_us = esp_timer_get_time();
    ses->saved = true;
    ESP_LOGI(TAG, "setup network saved");
    return send_see_other(req, "/done?s=", ssid);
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

/* The channel the scan saw ssid on, 0 when it was not seen (a network
 * typed by name). Joining on a known channel spares the access point the
 * hops of a full scan while the phone is connected to it. */
static uint8_t scanned_channel(const session_t *ses, const char *ssid)
{
    for (size_t i = 0; i < ses->n_nets; i++) {
        uint8_t ch = ses->scan[i].primary;
        if (strcmp(ses->nets[i].ssid, ssid) == 0 && ch >= 1 && ch <= 13) {
            return ch;
        }
    }
    return 0;
}

/* Hands the typed network to the driver and forgets the password. */
static void begin_trial(session_t *ses)
{
    ses->trial_pending = false;
    esp_err_t err =
        fp_wifi_trial_start(ses->trial_ssid, ses->trial_pass,
                            scanned_channel(ses, ses->trial_ssid));
    wipe(ses->trial_pass, sizeof(ses->trial_pass));
    ses->trial_started_us = esp_timer_get_time();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "setup trial join not started err=%s",
                 esp_err_to_name(err));
        fp_wifi_overlay_drop();
        ses->join = FP_WIZARD_JOIN_NOT_FOUND;
    }
}

/* The frame has joined the home network: the phone on its access point
 * now reaches the Internet through it (address translation, and DNS
 * passed to the home network's server), so Continuer opens the online
 * wizard in the same window. The wake budget restarts for that time. */
static void start_sharing(session_t *ses)
{
    esp_netif_dns_info_t dns = { 0 };
    esp_netif_t *sta = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    esp_err_t err = sta ? esp_netif_get_dns_info(sta, ESP_NETIF_DNS_MAIN, &dns)
                        : ESP_ERR_INVALID_STATE;
    if (err == ESP_OK && dns.ip.u_addr.ip4.addr != 0) {
        err = esp_netif_napt_enable(ses->ap_netif);
    } else if (err == ESP_OK) {
        err = ESP_ERR_NOT_FOUND;
    }
    if (err == ESP_OK) {
        dns_server_set_upstream(ses->dns, dns.ip.u_addr.ip4.addr);
        ses->sharing = true;
    }
    ses->alone_since_us = 0;
    fp_wake_guard_rearm(FP_WAKE_SETUP_BUDGET_S(0u, ONLINE_KEEP_S));
    ESP_LOGI(TAG, "setup sharing err=%s", esp_err_to_name(err));
}

static void stop_sharing(session_t *ses)
{
    if (ses->sharing) {
        dns_server_set_upstream(ses->dns, 0);
        esp_netif_napt_disable(ses->ap_netif);
        ses->sharing = false;
    }
}

/* True once no phone has been on the access point for ALONE_US. */
static bool phone_gone(session_t *ses, int64_t now)
{
    wifi_sta_list_t list = { 0 };
    if (esp_wifi_ap_get_sta_list(&list) != ESP_OK || list.num > 0) {
        ses->alone_since_us = 0;
        return false;
    }
    if (ses->alone_since_us == 0) {
        ses->alone_since_us = now;
    }
    return now - ses->alone_since_us >= ALONE_US;
}

/* Reads the running join. A refused network is forgotten and the frame
 * stays in setup mode for Réessayer; a joined one stays staged for the
 * next wake, which proves it with a check-in (wifi_overlay.h). */
static void follow_trial(session_t *ses)
{
    fp_wifi_trial_t st = fp_wifi_trial_state();
    bool late = esp_timer_get_time() - ses->trial_started_us >= TRIAL_MAX_US;
    if (st == FP_WIFI_TRIAL_JOINED) {
        ses->joined_at_us = esp_timer_get_time();
        ses->join = FP_WIZARD_JOIN_JOINED;
        ESP_LOGI(TAG, "setup trial join ok");
        start_sharing(ses);
    } else if (st == FP_WIFI_TRIAL_FAILED || late) {
        fp_wifi_trial_abandon();
        int reason = fp_wifi_last_reason();
        fp_wifi_overlay_drop();
        ses->join = fp_wizard_join_from_reason(reason);
        ESP_LOGW(TAG, "setup trial join failed reason=%d state=%s", reason,
                 fp_wizard_join_token(ses->join));
    }
}

/* True when a joined first setup is over: the wizard sent the phone to
 * /fin and that page had time to load, ONLINE_KEEP_S passed since the
 * join, or the phone left. */
static bool wizard_over(session_t *ses, int64_t now)
{
    return (ses->fin && now - ses->fin_at_us >= FIN_LINGER_US) ||
           now - ses->joined_at_us >= (int64_t)ONLINE_KEEP_S * 1000000LL ||
           phone_gone(ses, now);
}

/* First setup: until the frame joined and the wizard is over
 * (wizard_over), the window ends before a join, or the wake budget runs
 * out. Trial joins run here, in the main task, so the page server keeps
 * answering /status meanwhile. */
static fp_setup_result_t serve_wizard(session_t *ses, uint32_t window_s)
{
    const int64_t end = esp_timer_get_time() + (int64_t)window_s * 1000000LL;
    while ((ses->join == FP_WIZARD_JOIN_JOINED || esp_timer_get_time() < end) &&
           !fp_wake_expired()) {
        int64_t now = esp_timer_get_time();
        if (ses->trial_pending) {
            begin_trial(ses);
        } else if (ses->join == FP_WIZARD_JOIN_TRYING) {
            follow_trial(ses);
        } else if (ses->join == FP_WIZARD_JOIN_JOINED && wizard_over(ses, now)) {
            stop_sharing(ses);
            return FP_SETUP_SAVED;
        }
        vTaskDelay(pdMS_TO_TICKS(LOOP_TICK_MS));
        fp_wake_feed();
    }
    stop_sharing(ses);
    wipe(ses->trial_pass, sizeof(ses->trial_pass));
    if (ses->join == FP_WIZARD_JOIN_JOINED) {
        return FP_SETUP_SAVED;
    }
    /* A join still running when time is up leaves nothing staged. */
    if (ses->join == FP_WIZARD_JOIN_TRYING) {
        fp_wifi_overlay_drop();
    }
    return FP_SETUP_TIMED_OUT;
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
        ses->ap_netif = ap_netif;
        ses->dns = dns;
        http = dns ? start_http(ses) : NULL;
        if (http) {
            fp_wake_feed();
            res = ses->wizard ? serve_wizard(ses, window_s)
                              : serve_window(ses, window_s);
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

/* A first setup: the frame was prepared for the wizard (a claim token
 * and the companion origin in the secret partition) and has no network
 * yet. Writes the Continuer link into url. A frame that already has a
 * network keeps the plain setup pages, as for a change of Wi-Fi. */
static bool first_setup(char *url, size_t cap)
{
    char token[FP_NVS_CLAIM_LEN + 1] = "";
    char origin[FP_NVS_COMPANION_MAX + 1] = "";
    bool ok = fp_claim_load(token, sizeof(token)) == ESP_OK &&
              fp_companion_load(origin, sizeof(origin)) == ESP_OK &&
              fp_wifi_needs_setup() &&
              fp_wizard_continue_url(url, cap, origin, token);
    wipe(token, sizeof(token));
    if (!ok) {
        wipe(url, cap);
    }
    ESP_LOGI(TAG, "setup pages=%s", ok ? "first" : "plain");
    return ok;
}

fp_setup_result_t fp_wifi_setup_run(uint32_t window_s)
{
    fp_wake_guard_rearm(
        FP_WAKE_SETUP_BUDGET_S(CONFIG_FP_MAX_GUARD_WAIT_S, window_s));
    fp_wifi_stop();
    char suffix[5] = "";
    char pass[9] = "";
    fp_setup_result_t res = FP_SETUP_NOT_SHOWN;
    /* Known before the screen is drawn: a first setup is titled for it. */
    char url[FP_WIZARD_URL_CAP] = "";
    bool first = first_setup(url, sizeof(url));
    if (make_secrets(suffix, pass) && draw_screen(suffix, pass, first)) {
        session_t *ses = heap_caps_calloc(1, sizeof(*ses),
                                          MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
        res = FP_SETUP_FAILED;
        if (ses) {
            ses->wizard = first;
            memcpy(ses->continue_url, url, sizeof(url));
            res = run_ap(ses, suffix, pass, window_s);
            wipe(ses, sizeof(*ses));
            heap_caps_free(ses);
        }
        if (res != FP_SETUP_SAVED && !fp_wake_expired()) {
            draw_hint();
        }
    }
    wipe(pass, sizeof(pass));
    wipe(url, sizeof(url));
    ESP_LOGI(TAG, "setup end result=%s", fp_setup_result_token(res));
    return res;
}
