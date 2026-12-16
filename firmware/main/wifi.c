/* SPDX-FileCopyrightText: 2026 YODE PTE LTD
 * SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modified from FlightPortrait (github.com/flightportrait/frame) for
 * SkyPane; the changes are listed in firmware/VENDOR.md. */
#include "wifi.h"

#include <string.h>
#include <time.h>

#include "esp_attr.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"

#include "api_client.h"
#include "creds.h"
#include "diag_state.h"
#include "enrol_secret.h"
#include "lever_arm.h"
#include "wake_deadline.h"
#include "wifi_hint.h"
#include "wifi_overlay.h"

static const char *TAG = "fp_wifi";
static EventGroupHandle_t s_events;
#define CONNECTED_BIT BIT0
#define FAILED_BIT    BIT1
/* Reconnects after a failed association attempt, per network tried. */
#define FP_WIFI_MAX_RETRIES 3
/* The networks that worked before, after a refused candidate
 * (wake_deadline.h FP_WAKE_STAGE_WIFI_FALLBACK_S). */
#define FP_WIFI_FALLBACK_MS 15000
_Static_assert(FP_WIFI_FALLBACK_MS == FP_WAKE_STAGE_WIFI_FALLBACK_S * 1000,
               "the fallback join must match its wake-budget stage");
static int s_retries;
/* Association attempts of the last fp_wifi_connect(), over every network
 * it tried: each first attempt and each retry. */
static uint32_t s_attempts;
static bool s_join_started;
/* Which network this boot's last fp_wifi_connect() joined, and whether it
 * failed for want of an association (rather than for a missing network
 * or a driver error). Never the network itself. */
static bool s_joined;
static fp_net_source_t s_joined_source;
static bool s_assoc_failed;
/* The secret network's static-IP set is on the netif. */
static bool s_static_applied;
static bool s_platform_ready;
static bool s_wifi_started;
static esp_netif_t *s_sta_netif;

/* Compile-time form of the channel-hint switch: the hint lines below are
 * built in every configuration and are no-ops while the switch is off. */
#if defined(CONFIG_SKYPANE_WIFI_CHANNEL_HINT) && CONFIG_SKYPANE_WIFI_CHANNEL_HINT
#define WIFI_HINT_SWITCH true
#else
#define WIFI_HINT_SWITCH false
#endif

/* The channel of the last good join, kept across deep sleep in RTC memory
 * only (never flash) and lost on power-on. See wifi_hint.h for what it may
 * hold. */
RTC_DATA_ATTR static fp_wifi_hint_t s_hint;
/* Which of the frame's networks (fp_net_source_t) the hint was learned on;
 * the hint is used only when the first try is that same network. 0xFF
 * after power-on so a blank record never matches. */
RTC_DATA_ATTR static uint8_t s_hint_source = 0xFF;

/* For the X-Diag report, kept across deep sleep only: the reason code of
 * the last disconnect before an IP was obtained (0 for none since the last
 * delivered report) and the primary channel of the last joined access
 * point (0 unknown). Never the network name or the access point's address. */
RTC_DATA_ATTR static uint8_t s_last_reason;
RTC_DATA_ATTR static uint8_t s_channel;

/* Channel to start the scan on, or 0 to scan as usual. The day switch is
 * consulted only when a hint exists, so a wake without one never fixes the
 * arm before the clock is set. */
static uint8_t hint_start_channel(void)
{
    if (!WIFI_HINT_SWITCH) {
        return 0;
    }
    uint8_t channel = fp_wifi_hint_channel(&s_hint);
    if (channel == 0 || !fp_lever_arm_acts_this_wake()) {
        return 0;
    }
    return channel;
}

/* Forgets the hint after any failed or interrupted join. */
static void hint_forget(void)
{
    if (WIFI_HINT_SWITCH) {
        fp_wifi_hint_clear(&s_hint);
    }
}

/* Remembers the channel the station joined. Only the primary channel field
 * is read from the access-point record, and the record is wiped after. */
static void hint_learn(void)
{
    wifi_ap_record_t ap;
    if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
        s_channel = ap.primary;
        if (WIFI_HINT_SWITCH) {
            fp_wifi_hint_record(&s_hint, ap.primary);
        }
    } else if (WIFI_HINT_SWITCH) {
        fp_wifi_hint_clear(&s_hint);
    }
    memset(&ap, 0, sizeof(ap));
}

/* Optional fallback, applied only when fp_wifi_connect()'s loaded creds
 * carry a static-IP set (creds->has_static): stops the DHCP client on
 * this netif and assigns a fixed address instead, for measuring against
 * CONFIG_LWIP_DHCP_RESTORE_LAST_IP on hardware. With the DHCP client
 * stopped, esp_netif's own esp_netif_action_connected() posts
 * IP_EVENT_STA_GOT_IP itself once the station associates, so
 * fp_wifi_connect()'s existing wait on that event needs no change. A
 * malformed literal here is a defect in fp_static_ip_set_valid, not
 * something this runtime path repairs — creds are already validated by
 * fp_secret_net_load() before this function ever runs. */
static esp_err_t apply_static_ip(esp_netif_t *netif,
                                 const fp_device_creds_t *creds)
{
    esp_err_t err = esp_netif_dhcpc_stop(netif);
    if (err != ESP_OK && err != ESP_ERR_ESP_NETIF_DHCP_ALREADY_STOPPED) {
        ESP_LOGE(TAG, "static IP: dhcpc_stop failed: %s", esp_err_to_name(err));
        return err;
    }

    esp_netif_ip_info_t ip_info = {0};
    if (esp_netif_str_to_ip4(creds->ip, &ip_info.ip) != ESP_OK ||
        esp_netif_str_to_ip4(creds->mask, &ip_info.netmask) != ESP_OK ||
        esp_netif_str_to_ip4(creds->gw, &ip_info.gw) != ESP_OK) {
        ESP_LOGE(TAG, "static IP: malformed address literal");
        return ESP_ERR_INVALID_ARG;
    }
    err = esp_netif_set_ip_info(netif, &ip_info);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "static IP: set_ip_info failed: %s", esp_err_to_name(err));
        return err;
    }

    esp_netif_dns_info_t dns_info = {0};
    dns_info.ip.type = ESP_IPADDR_TYPE_V4;
    if (esp_netif_str_to_ip4(creds->dns, &dns_info.ip.u_addr.ip4) != ESP_OK) {
        ESP_LOGE(TAG, "static IP: malformed DNS literal");
        return ESP_ERR_INVALID_ARG;
    }
    err = esp_netif_set_dns_info(netif, ESP_NETIF_DNS_MAIN, &dns_info);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "static IP: set_dns_info failed: %s", esp_err_to_name(err));
        return err;
    }

    ESP_LOGI(TAG, "static IP configured");
    return ESP_OK;
}

static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        /* Only a disconnect before the IP is obtained distrusts the hint;
         * the one raised by stopping a joined radio at the end of a wake
         * must not wipe a good channel. The retries below keep the
         * configuration they have and rely on the driver's fallback scan.
         * The disconnect abandon_join() causes keeps the reason of the
         * real failure before it. */
        bool abandoning = s_retries > FP_WIFI_MAX_RETRIES;
        if (!abandoning && !(xEventGroupGetBits(s_events) & CONNECTED_BIT)) {
            const wifi_event_sta_disconnected_t *ev = data;
            if (ev) {
                s_last_reason = ev->reason; /* uint8_t in ESP-IDF 5.3.1 */
            }
            hint_forget();
        }
        if (s_retries++ < FP_WIFI_MAX_RETRIES) {
            s_attempts++;
            esp_wifi_connect();
        } else {
            xEventGroupSetBits(s_events, FAILED_BIT);
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        xEventGroupSetBits(s_events, CONNECTED_BIT);
    }
}

esp_err_t fp_wifi_platform_init(void)
{
    if (s_platform_ready) {
        return ESP_OK;
    }
    esp_err_t err = esp_netif_init();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    /* Guarded: fp_wifi_stop() destroys s_sta_netif and resets it to NULL
     * (see below), but this still protects against any future call path
     * that reaches here with a netif already created without going
     * through that reset - esp_netif_create_default_wifi_sta() refuses a
     * second "WIFI_STA_DEF" netif and this driver aborts on the NULL it
     * gets back (esp_netif_lwip.c / wifi_default.c in ESP-IDF v5.3.1). */
    if (!s_sta_netif) {
        s_sta_netif = esp_netif_create_default_wifi_sta();
        if (!s_sta_netif) {
            return ESP_FAIL;
        }
    }
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&init);
    if (err != ESP_OK) {
        return err;
    }
    s_events = xEventGroupCreate();
    if (!s_events) {
        return ESP_ERR_NO_MEM;
    }
    err = esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                     on_event, NULL);
    if (err == ESP_OK) {
        err = esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                         on_event, NULL);
    }
    if (err != ESP_OK) {
        return err;
    }
    s_platform_ready = true;
    return ESP_OK;
}

/* No RTC battery: after any deep power loss the clock reads 1970 and TLS
 * certificate validation rejects everything. Sync before any HTTPS call.
 * RTC keeps time through deep sleep (not power loss), so this is cheap
 * on a normal wake — the sane-clock check below skips the wait. */
static esp_err_t sync_time(void)
{
    time_t now = 0;
    time(&now);
    if (now >= 1600000000) {
        return ESP_OK;
    }
    esp_sntp_config_t sntp = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
    esp_netif_sntp_init(&sntp);
    esp_err_t err = esp_netif_sntp_sync_wait(pdMS_TO_TICKS(10000));
    esp_netif_sntp_deinit();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "SNTP sync failed; TLS unavailable");
        return err;
    }
    ESP_LOGI(TAG, "clock set via SNTP");
    return ESP_OK;
}

/* Turns the static-IP set on for a try that carries it, and back to DHCP
 * for a later try that does not. A wake that never applied the set leaves
 * the netif exactly as fp_wifi_platform_init() made it, as before. */
static esp_err_t apply_addressing(const fp_net_try_t *t,
                                  const fp_device_creds_t *secret)
{
    if (t->use_static) {
        s_static_applied = true;
        return apply_static_ip(s_sta_netif, secret);
    }
    if (!s_static_applied) {
        return ESP_OK;
    }
    s_static_applied = false;
    esp_err_t err = esp_netif_dhcpc_start(s_sta_netif);
    if (err == ESP_ERR_ESP_NETIF_DHCP_ALREADY_STARTED) {
        return ESP_OK;
    }
    return err;
}

/* Ends a join still in progress before the next try. With the retries
 * marked as spent, the handler answers the disconnect this causes with
 * FAILED_BIT instead of another attempt; waiting for it keeps that late
 * event from ending the next network's wait. A join that already gave up
 * has nothing to end. */
static void abandon_join(void)
{
    if (xEventGroupGetBits(s_events) & FAILED_BIT) {
        return;
    }
    s_retries = FP_WIFI_MAX_RETRIES + 1;
    if (esp_wifi_disconnect() == ESP_OK) {
        xEventGroupWaitBits(s_events, FAILED_BIT, pdFALSE, pdFALSE,
                            pdMS_TO_TICKS(1000));
    }
}

/* One association attempt on one network, with the handler's retries,
 * waiting at most wait_ms. True once an IP address is up. */
static bool join_one(const fp_net_try_t *t, const fp_device_creds_t *secret,
                     uint8_t start_channel, int wait_ms, esp_err_t *err_out)
{
    esp_err_t err = apply_addressing(t, secret);
    if (err != ESP_OK) {
        *err_out = err;
        return false;
    }
    wifi_config_t cfg = {0};
    strlcpy((char *)cfg.sta.ssid, t->ssid, sizeof(cfg.sta.ssid));
    strlcpy((char *)cfg.sta.password, t->pass, sizeof(cfg.sta.password));
    cfg.sta.channel = start_channel; /* 0 scans every channel */

    s_retries = 0;
    xEventGroupClearBits(s_events, CONNECTED_BIT | FAILED_BIT);
    err = esp_wifi_set_mode(WIFI_MODE_STA);
    if (err == ESP_OK) {
        err = esp_wifi_set_config(WIFI_IF_STA, &cfg);
    }
    memset(&cfg, 0, sizeof(cfg)); /* password lived on the stack */
    if (err == ESP_OK && !s_wifi_started) {
        err = esp_wifi_start();
        if (err == ESP_OK) {
            s_wifi_started = true;
        }
    }
    if (err == ESP_OK) {
        s_join_started = true;
        s_attempts++;
        err = esp_wifi_connect();
    }
    if (err != ESP_OK) {
        *err_out = err;
        return false;
    }
    EventBits_t bits = xEventGroupWaitBits(
        s_events, CONNECTED_BIT | FAILED_BIT, pdFALSE, pdFALSE,
        pdMS_TO_TICKS(wait_ms));
    *err_out = (bits & CONNECTED_BIT) ? ESP_OK : ESP_FAIL;
    return (bits & CONNECTED_BIT) != 0;
}

/* Builds this wake's join order from the setup-page networks and the
 * secret partition (creds.h fp_net_plan). The candidate is tried alone
 * with the whole budget: a new network must not be judged on a slice of
 * it. Once it is refused, fall_back() plans again without it. */
static esp_err_t plan_tries(fp_wifi_overlay_t *ov, fp_device_creds_t *secret,
                            fp_net_try_t tries[FP_NET_MAX_TRIES], size_t *n)
{
    fp_secret_net_t secret_state = FP_SECRET_NET_ABSENT;
    esp_err_t err = fp_secret_net_load(secret, &secret_state);
    if (err != ESP_OK) {
        return FP_ERR_CONFIG;
    }
    fp_wifi_overlay_load(ov);
    fp_net_ref_t cand = {ov->has_try ? ov->try_ssid : NULL, ov->try_pass};
    fp_net_ref_t good = {ov->has_ok ? ov->ok_ssid : NULL, ov->ok_pass};
    fp_net_ref_t sec = {secret->ssid, secret->pass};
    fp_net_state_t st = fp_net_plan(&cand, &good, secret_state, &sec,
                                    secret->has_static, tries, n);
    if (st == FP_NET_NEEDS_SETUP) {
        return FP_ERR_NEEDS_SETUP;
    }
    if (st != FP_NET_READY) {
        return FP_ERR_CONFIG;
    }
    if (tries[0].source == FP_NET_SRC_CANDIDATE) {
        *n = 1;
    }
    return ESP_OK;
}

/* Tries tries[0..n) in order inside timeout_ms, each network on an even
 * share of what is left. True once one joined; *cand_refused when the
 * candidate failed to associate (it is then erased). A driver error ends
 * the loop through *err. */
static bool try_networks(const fp_net_try_t *tries, size_t n,
                         const fp_device_creds_t *secret, int timeout_ms,
                         esp_err_t *err, bool *cand_refused)
{
    int64_t deadline_us = esp_timer_get_time() + (int64_t)timeout_ms * 1000;
    for (size_t i = 0; *err == ESP_OK && i < n; i++) {
        int64_t left_ms = (deadline_us - esp_timer_get_time()) / 1000;
        if (left_ms <= 0) {
            break;
        }
        int wait_ms = (int)(left_ms / (int64_t)(n - i));
        /* The channel hint belongs to the network it was learned on. */
        uint8_t channel = (uint8_t)tries[i].source == s_hint_source
                              ? hint_start_channel() : 0;
        esp_err_t join_err = ESP_OK;
        if (join_one(&tries[i], secret, channel, wait_ms, &join_err)) {
            s_joined = true;
            s_joined_source = tries[i].source;
            return true;
        }
        if (join_err != ESP_FAIL) {
            *err = join_err; /* a driver error, not a failed association */
        } else {
            abandon_join();
            if (tries[i].source == FP_NET_SRC_CANDIDATE) {
                fp_wifi_overlay_drop();
                *cand_refused = true;
            }
        }
    }
    return false;
}

/* A refused candidate is erased and recorded (its Wi-Fi reason only, for
 * the next report), then the networks that worked before get their own
 * budget in the same wake, so the frame is back on its old network now
 * instead of at the next wake. */
static bool fall_back(fp_wifi_overlay_t *ov, fp_device_creds_t *secret,
                      fp_net_try_t tries[FP_NET_MAX_TRIES], esp_err_t *err)
{
    fp_diag_note_wifi_refused(s_last_reason);
    ESP_LOGW(TAG, "wifi candidate refused reason=%u; trying previous network",
             (unsigned)s_last_reason);
    fp_wifi_overlay_wipe(ov);
    memset(secret, 0, sizeof(*secret));
    size_t n = 0;
    *err = plan_tries(ov, secret, tries, &n);
    bool unused = false;
    return *err == ESP_OK &&
           try_networks(tries, n, secret, FP_WIFI_FALLBACK_MS, err, &unused);
}

bool fp_wifi_needs_setup(void)
{
    fp_wifi_overlay_t ov;
    fp_device_creds_t secret;
    fp_net_try_t tries[FP_NET_MAX_TRIES];
    size_t n = 0;
    esp_err_t err = plan_tries(&ov, &secret, tries, &n);
    fp_wifi_overlay_wipe(&ov);
    memset(&secret, 0, sizeof(secret));
    memset(tries, 0, sizeof(tries));
    return err == FP_ERR_NEEDS_SETUP;
}

esp_err_t fp_wifi_connect(int timeout_ms)
{
    /* Nothing to join fails the wake here, before any radio activity:
     * FP_ERR_NEEDS_SETUP when the frame was prepared without a network and
     * none was entered on the setup page yet, FP_ERR_CONFIG when the
     * provisioned keys are present but invalid. Never a crash and never a
     * join attempt on garbage. */
    s_joined = false;
    s_assoc_failed = false;
    s_attempts = 0;
    fp_wifi_overlay_t ov;
    fp_device_creds_t secret;
    fp_net_try_t tries[FP_NET_MAX_TRIES];
    size_t n = 0;
    esp_err_t err = plan_tries(&ov, &secret, tries, &n);
    if (err == ESP_OK) {
        err = fp_wifi_platform_init();
    }
    bool cand_refused = false;
    bool joined = err == ESP_OK &&
                  try_networks(tries, n, &secret, timeout_ms, &err, &cand_refused);
    if (!joined && cand_refused && err == ESP_OK) {
        joined = fall_back(&ov, &secret, tries, &err);
    }
    fp_wifi_overlay_wipe(&ov);
    memset(&secret, 0, sizeof(secret));
    memset(tries, 0, sizeof(tries));
    if (err != ESP_OK) {
        if (err != FP_ERR_NEEDS_SETUP && err != FP_ERR_CONFIG) {
            hint_forget();
        }
        return err;
    }
    if (!joined) {
        ESP_LOGW(TAG, "join failed/timeout");
        s_assoc_failed = true;
        hint_forget();
        return ESP_FAIL;
    }
    hint_learn();
    s_hint_source = (uint8_t)s_joined_source;

    if (sync_time() != ESP_OK) {
        return ESP_FAIL;
    }
    return ESP_OK;
}

bool fp_wifi_joined_candidate(void)
{
    return s_joined && s_joined_source == FP_NET_SRC_CANDIDATE;
}

bool fp_wifi_assoc_failed(void)
{
    return s_assoc_failed;
}

void fp_wifi_network_changed(void)
{
    if (s_joined && s_joined_source == FP_NET_SRC_CANDIDATE) {
        s_joined_source = FP_NET_SRC_KNOWN_GOOD;
        s_hint_source = FP_NET_SRC_KNOWN_GOOD;
    }
}

uint32_t fp_wifi_attempts(void)
{
    if (!s_join_started) {
        return 0;
    }
    return s_attempts;
}

int fp_wifi_rssi(void)
{
    wifi_ap_record_t ap;
    return esp_wifi_sta_get_ap_info(&ap) == ESP_OK ? ap.rssi : 0;
}

void fp_wifi_stop(void)
{
    if (s_platform_ready) {
        /* Stop unconditionally before deinit; NOT_STARTED is harmless and
         * avoids ESP_ERR_WIFI_NOT_STOPPED on an already-stopped radio. */
        esp_wifi_stop();
        s_wifi_started = false;
        esp_event_handler_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                     on_event);
        esp_event_handler_unregister(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                     on_event);
        esp_wifi_deinit();
        /* Destroy the netif along with the driver it was attached to,
         * mirroring exactly what a fresh boot does (no netif exists
         * until platform_init creates one). Without this, an OTA-path
         * stop -> connect cycle within the same wake left a stale netif
         * behind: fp_wifi_platform_init()'s next
         * esp_netif_create_default_wifi_sta() call would then find
         * "WIFI_STA_DEF" already registered, get NULL back, and abort
         * the device via ESP-IDF's own assert(netif) - the OTA path
         * could never complete a download. */
        if (s_sta_netif) {
            esp_netif_destroy_default_wifi(s_sta_netif);
            s_sta_netif = NULL;
        }
        s_static_applied = false;
        if (s_events) {
            vEventGroupDelete(s_events);
            s_events = NULL;
        }
        s_platform_ready = false;
    }
}

esp_err_t fp_wifi_trial_start(const char *ssid, const char *pass,
                               uint8_t channel)
{
    if (!s_platform_ready || !ssid || !pass) {
        return ESP_ERR_INVALID_STATE;
    }
    wifi_config_t cfg = {0};
    strlcpy((char *)cfg.sta.ssid, ssid, sizeof(cfg.sta.ssid));
    strlcpy((char *)cfg.sta.password, pass, sizeof(cfg.sta.password));
    cfg.sta.channel = channel;
    s_retries = 0;
    s_last_reason = 0;
    xEventGroupClearBits(s_events, CONNECTED_BIT | FAILED_BIT);
    esp_err_t err = esp_wifi_set_config(WIFI_IF_STA, &cfg);
    memset(&cfg, 0, sizeof(cfg)); /* password lived on the stack */
    if (err == ESP_OK) {
        s_join_started = true;
        err = esp_wifi_connect();
    }
    return err;
}

fp_wifi_trial_t fp_wifi_trial_state(void)
{
    EventBits_t bits = s_events ? xEventGroupGetBits(s_events) : FAILED_BIT;
    if (bits & CONNECTED_BIT) {
        return FP_WIFI_TRIAL_JOINED;
    }
    return (bits & FAILED_BIT) ? FP_WIFI_TRIAL_FAILED : FP_WIFI_TRIAL_TRYING;
}

void fp_wifi_trial_abandon(void)
{
    if (s_platform_ready) {
        abandon_join();
    }
}

/* Access-point records kept for one scan summary; more are counted but
 * not read. Records are 80-odd bytes each, kept on the stack. */
#define FP_WIFI_SCAN_RECORDS 24

/* Zeroing that the compiler cannot drop as a dead store. */
static void wipe_records(wifi_ap_record_t *r, size_t n)
{
    volatile uint8_t *p = (volatile uint8_t *)r;
    for (size_t i = 0; i < n * sizeof(*r); i++) {
        p[i] = 0;
    }
}

esp_err_t fp_wifi_scan_summary(int *count, int *best_dbm)
{
    if (!count || !best_dbm) {
        return ESP_ERR_INVALID_ARG;
    }
    *count = 0;
    *best_dbm = 0;

    esp_err_t err = fp_wifi_platform_init();
    if (err == ESP_OK) {
        err = esp_wifi_set_mode(WIFI_MODE_STA);
    }
    if (err == ESP_OK) {
        err = esp_wifi_start();
    }
    if (err == ESP_OK) {
        s_wifi_started = true;
        /* The default configuration: every channel, no filter, blocking. */
        err = esp_wifi_scan_start(NULL, true);
    }
    uint16_t found = 0;
    if (err == ESP_OK) {
        err = esp_wifi_scan_get_ap_num(&found);
    }
    wifi_ap_record_t recs[FP_WIFI_SCAN_RECORDS];
    uint16_t n = FP_WIFI_SCAN_RECORDS;
    if (err == ESP_OK && found > 0) {
        /* Copies up to n records and frees the driver's list. */
        err = esp_wifi_scan_get_ap_records(&n, recs);
    } else {
        n = 0;
        esp_wifi_clear_ap_list();
    }
    if (err == ESP_OK) {
        int best = -127;
        for (uint16_t i = 0; i < n; i++) {
            if (recs[i].rssi > best) {
                best = recs[i].rssi;
            }
        }
        *count = found;
        *best_dbm = n > 0 ? best : 0;
    }
    wipe_records(recs, FP_WIFI_SCAN_RECORDS);
    fp_wifi_stop();
    return err;
}

int fp_wifi_last_reason(void)
{
    return s_last_reason;
}

void fp_wifi_clear_last_reason(void)
{
    s_last_reason = 0;
}

int fp_wifi_channel(void)
{
    return s_channel;
}
