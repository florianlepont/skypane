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
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"

#include "api_client.h"
#include "enrol_secret.h"
#include "lever_arm.h"
#include "wifi_hint.h"

static const char *TAG = "fp_wifi";
static EventGroupHandle_t s_events;
#define CONNECTED_BIT BIT0
#define FAILED_BIT    BIT1
static int s_retries;
static bool s_join_started;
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
 * fp_device_creds_load() before this function ever runs. */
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
         * configuration they have and rely on the driver's fallback scan. */
        if (!(xEventGroupGetBits(s_events) & CONNECTED_BIT)) {
            const wifi_event_sta_disconnected_t *ev = data;
            if (ev) {
                s_last_reason = ev->reason; /* uint8_t in ESP-IDF 5.3.1 */
            }
            hint_forget();
        }
        if (s_retries++ < 3) {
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

esp_err_t fp_wifi_connect(int timeout_ms)
{
    /* Missing or invalid provisioned credentials fail the wake here,
     * before any radio activity, with the same FP_ERR_CONFIG the caller
     * already maps to the "config" step and the normal backoff — never
     * a crash and never a join attempt on garbage. */
    fp_device_creds_t creds;
    esp_err_t err = fp_device_creds_load(&creds);
    if (err != ESP_OK) {
        return err;
    }

    err = fp_wifi_platform_init();
    if (err != ESP_OK) {
        memset(&creds, 0, sizeof(creds));
        return err;
    }

    if (creds.has_static) {
        err = apply_static_ip(s_sta_netif, &creds);
        if (err != ESP_OK) {
            memset(&creds, 0, sizeof(creds));
            return err;
        }
    }

    wifi_config_t cfg = {0};
    strlcpy((char *)cfg.sta.ssid, creds.ssid, sizeof(cfg.sta.ssid));
    strlcpy((char *)cfg.sta.password, creds.pass, sizeof(cfg.sta.password));
    memset(&creds, 0, sizeof(creds)); /* SSID/password copied into cfg above */
    cfg.sta.channel = hint_start_channel(); /* 0 scans every channel */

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
        err = esp_wifi_connect();
    }
    if (err != ESP_OK) {
        hint_forget();
        return err;
    }

    EventBits_t bits = xEventGroupWaitBits(
        s_events, CONNECTED_BIT | FAILED_BIT, pdFALSE, pdFALSE,
        pdMS_TO_TICKS(timeout_ms));
    if (!(bits & CONNECTED_BIT)) {
        ESP_LOGW(TAG, "join failed/timeout");
        hint_forget();
        return ESP_FAIL;
    }
    hint_learn();

    if (sync_time() != ESP_OK) {
        return ESP_FAIL;
    }
    return ESP_OK;
}

uint32_t fp_wifi_attempts(void)
{
    if (!s_join_started) {
        return 0;
    }
    /* s_retries counts disconnects: one attempt, plus one per retry. It
     * stops at 4 when the retries run out. */
    int attempts = s_retries + 1;
    return (uint32_t)(attempts > 4 ? 4 : attempts);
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
        if (s_events) {
            vEventGroupDelete(s_events);
            s_events = NULL;
        }
        s_platform_ready = false;
    }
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
