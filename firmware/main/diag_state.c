/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "diag_state.h"

#include <stdbool.h>

#include "esp_attr.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "nvs_schema.h"
#include "panel_wait.h"
#include "reset_reason.h"
#include "wifi.h"

static const char *TAG = "fp_diag";

/* Not initialised at reset, so it outlives a panic or a watchdog reset; its
 * contents after a power loss are random and fail the checksum. */
static RTC_NOINIT_ATTR fp_diag_crumb_t s_crumb;

/* Kept across deep sleep only (cleared at power-on and after a reset). */
static RTC_DATA_ATTR uint32_t s_heap_min;
static RTC_DATA_ATTR uint32_t s_psram_min;
static RTC_DATA_ATTR bool s_heap_known;
static RTC_DATA_ATTR int32_t s_panel_fault;

static const char *s_previous = "none";
static int s_reset_reason = -1;
static uint32_t s_reset_count;
static int32_t s_crash_stage = -1;  /* index into FP_DIAG_STAGES, -1 none */
static int32_t s_crash_reason = -1;

/* The crash record is one u16: stage index in the high byte, reset reason
 * in the low byte (both bounded well under 256). */
static uint16_t crash_pack(int stage, int reason)
{
    return (uint16_t)(((unsigned)stage & 0xFFu) << 8 | ((unsigned)reason & 0xFFu));
}

void fp_diag_boot(void)
{
    s_previous = fp_diag_crumb_stage(&s_crumb);
    fp_diag_crumb_set(&s_crumb, fp_diag_stage_index("boot"));
}

void fp_diag_stage_set(const char *stage)
{
    fp_diag_crumb_set(&s_crumb, fp_diag_stage_index(stage));
}

static void load_crash(nvs_handle_t nvs)
{
    uint16_t packed = 0;
    if (nvs_get_u16(nvs, FP_NVS_DIAG_CRASH, &packed) != ESP_OK) {
        return;
    }
    if ((packed >> 8) < FP_DIAG_STAGE_COUNT) {
        s_crash_stage = packed >> 8;
        s_crash_reason = packed & 0xFF;
    }
}

void fp_diag_note_boot(nvs_handle_t nvs, int reset_reason)
{
    uint32_t count = 0;
    s_reset_reason = reset_reason;
    (void)nvs_get_u32(nvs, FP_NVS_DIAG_RESET_N, &count);
    if (fp_reset_is_abnormal(reset_reason)) {
        int stage = fp_diag_stage_index(s_previous);
        if (count < UINT32_MAX) {
            count++;
        }
        if (nvs_set_u32(nvs, FP_NVS_DIAG_RESET_N, count) != ESP_OK
            || nvs_set_u16(nvs, FP_NVS_DIAG_CRASH,
                           crash_pack(stage < 0 ? 0 : stage, reset_reason)) != ESP_OK) {
            ESP_LOGW(TAG, "crash record not stored");
        }
    }
    s_reset_count = count;
    load_crash(nvs);
}

static void ring_store(const fp_diag_ring_t *ring)
{
    uint8_t blob[FP_DIAG_RING_BLOB_LEN];
    nvs_handle_t nvs;
    if (fp_diag_ring_encode(ring, blob, sizeof blob) == 0
        || nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs) != ESP_OK) {
        return;
    }
    if (nvs_set_blob(nvs, FP_NVS_DIAG_RING, blob, sizeof blob) == ESP_OK) {
        (void)nvs_commit(nvs);
    }
    nvs_close(nvs);
}

static void ring_load(fp_diag_ring_t *ring)
{
    uint8_t blob[FP_DIAG_RING_BLOB_LEN];
    size_t len = sizeof blob;
    nvs_handle_t nvs;
    fp_diag_ring_clear(ring);
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READONLY, &nvs) != ESP_OK) {
        return;
    }
    if (nvs_get_blob(nvs, FP_NVS_DIAG_RING, blob, &len) == ESP_OK) {
        (void)fp_diag_ring_decode(ring, blob, len);
    }
    nvs_close(nvs);
}

void fp_diag_ring_record_failure(const char *step, uint32_t backoff)
{
    fp_diag_ring_t ring;
    ring_load(&ring);
    if (fp_diag_ring_push(&ring, step, backoff)) {
        ring_store(&ring);
    }
}

void fp_diag_note_panel_fault(esp_err_t err)
{
    /* esp_err_t codes of the drivers fit in 16 bits (ESP_FAIL is -1). */
    s_panel_fault = err == ESP_FAIL ? 0xFFFF : (int32_t)((uint32_t)err & 0xFFFFu);
}

void fp_diag_note_wifi_refused(int reason)
{
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs) != ESP_OK) {
        return;
    }
    if (nvs_set_u8(nvs, FP_NVS_WIFI_REFUSED, (uint8_t)(reason & 0xFF)) == ESP_OK) {
        (void)nvs_commit(nvs);
    }
    nvs_close(nvs);
}

/* -1 when no refusal waits to be reported. */
static int load_wifi_refused(void)
{
    uint8_t reason = 0;
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READONLY, &nvs) != ESP_OK) {
        return -1;
    }
    esp_err_t err = nvs_get_u8(nvs, FP_NVS_WIFI_REFUSED, &reason);
    nvs_close(nvs);
    return err == ESP_OK ? reason : -1;
}

bool fp_diag_wifi_refused_pending(void)
{
    return load_wifi_refused() >= 0;
}

void fp_diag_snapshot(fp_diag_t *d)
{
    static fp_diag_ring_t ring; /* the snapshot points into it */
    *d = fp_diag_unknown();
    if (s_crash_stage >= 0) {
        d->crash_stage = FP_DIAG_STAGES[s_crash_stage];
        d->reset_reason = s_crash_reason;
    } else {
        d->crash_stage = FP_DIAG_STAGES[0];
        d->reset_reason = s_reset_reason;
    }
    d->reset_count = s_reset_count;
    if (s_heap_known) {
        d->heap_min = s_heap_min;
        d->psram_min = s_psram_min;
    }
    d->wifi_reason = fp_wifi_last_reason();
    d->wifi_channel = fp_wifi_channel() > 0 ? fp_wifi_channel() : -1;
    d->panel_busy = fp_panel_wait_timeouts();
    d->panel_driver = s_panel_fault;
    d->wifi_refused = load_wifi_refused();
    d->wifi_new = fp_wifi_joined_candidate() ? 1 : -1;
    ring_load(&ring);
    fp_diag_ring_to_snapshot(&ring, d);
}

void fp_diag_delivered(void)
{
    fp_diag_ring_t ring;
    nvs_handle_t nvs;
    ring_load(&ring);
    fp_wifi_clear_last_reason();
    fp_panel_wait_timeouts_clear();
    s_panel_fault = 0;
    bool refused = load_wifi_refused() >= 0;
    if (ring.count == 0 && s_crash_stage < 0 && !refused) {
        return;
    }
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs) != ESP_OK) {
        return;
    }
    if (ring.count > 0) {
        (void)nvs_erase_key(nvs, FP_NVS_DIAG_RING);
    }
    if (refused) {
        (void)nvs_erase_key(nvs, FP_NVS_WIFI_REFUSED);
    }
    if (s_crash_stage >= 0) {
        (void)nvs_erase_key(nvs, FP_NVS_DIAG_CRASH);
        s_crash_stage = -1;
        s_crash_reason = -1;
    }
    (void)nvs_commit(nvs);
    nvs_close(nvs);
}

void fp_diag_before_sleep(void)
{
    s_heap_min = (uint32_t)heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL);
    s_psram_min = (uint32_t)heap_caps_get_minimum_free_size(MALLOC_CAP_SPIRAM);
    s_heap_known = true;
}
