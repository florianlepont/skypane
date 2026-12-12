/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_flow.h"

#include <string.h>
#include <time.h>

#include "esp_attr.h"
#include "esp_log.h"
#include "nvs.h"

#include "nvs_schema.h"

static const char *TAG = "fp_setup";

/* Survives deep sleep, not a power loss; the magic tells the two apart. */
#define RTC_MAGIC 0x53455455u /* "SETU" */
static RTC_DATA_ATTR uint32_t s_rtc_magic;
static RTC_DATA_ATTR fp_setup_state_t s_rtc_state;
static RTC_DATA_ATTR uint32_t s_rtc_planned_sleep_s;

static fp_setup_state_t s_state;
static bool s_loaded;

static void load_from_nvs(fp_setup_state_t *st)
{
    uint8_t blob[FP_SETUP_BLOB_LEN];
    size_t len = sizeof(blob);
    nvs_handle_t nvs;
    esp_err_t err = nvs_open(FP_NVS_NAMESPACE, NVS_READONLY, &nvs);
    if (err == ESP_OK) {
        err = nvs_get_blob(nvs, FP_NVS_SETUP_AUTO, blob, &len);
        nvs_close(nvs);
    }
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        len = 0; /* never opened a window */
    } else if (err != ESP_OK) {
        len = 1; /* unreadable: decode reads it as a spent budget */
    }
    if (!fp_setup_state_decode(st, blob, len)) {
        ESP_LOGW(TAG, "setup gate state unreadable: key only");
    }
}

/* Only the fields NVS keeps; slept_s stays in RTC memory. */
static bool persisted_differs(const fp_setup_state_t *a,
                              const fp_setup_state_t *b)
{
    return a->auto_used != b->auto_used ||
           a->assoc_fails != b->assoc_fails ||
           a->last_auto_unix != b->last_auto_unix;
}

static void store_to_nvs(const fp_setup_state_t *st)
{
    uint8_t blob[FP_SETUP_BLOB_LEN];
    size_t len = fp_setup_state_encode(st, blob, sizeof(blob));
    nvs_handle_t nvs;
    esp_err_t err = len ? nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs)
                        : ESP_ERR_INVALID_SIZE;
    if (err == ESP_OK) {
        err = nvs_set_blob(nvs, FP_NVS_SETUP_AUTO, blob, len);
        if (err == ESP_OK) {
            err = nvs_commit(nvs);
        }
        nvs_close(nvs);
    }
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "setup gate state not saved err=%s",
                 esp_err_to_name(err));
    }
}

void fp_setup_flow_boot(bool timer_wake)
{
    if (s_rtc_magic == RTC_MAGIC) {
        s_state = s_rtc_state;
        if (timer_wake) {
            fp_setup_gate_note_sleep(&s_state, s_rtc_planned_sleep_s);
        }
    } else {
        load_from_nvs(&s_state);
    }
    s_rtc_planned_sleep_s = 0;
    s_loaded = true;
}

fp_setup_open_t fp_setup_flow_decide(fp_setup_event_t ev)
{
    if (!s_loaded) {
        fp_setup_flow_boot(false);
    }
    fp_setup_state_t before = s_state;
    fp_setup_open_t open =
        fp_setup_gate_decide(&s_state, ev, (int64_t)time(NULL));
    if (persisted_differs(&before, &s_state)) {
        store_to_nvs(&s_state);
    }
    return open;
}

void fp_setup_flow_before_sleep(uint32_t sleep_s)
{
    if (!s_loaded) {
        return;
    }
    s_rtc_state = s_state;
    s_rtc_planned_sleep_s = sleep_s;
    s_rtc_magic = RTC_MAGIC;
}
