/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "diag_state.h"

#include "esp_attr.h"
#include "esp_log.h"
#include "nvs_schema.h"
#include "reset_reason.h"

static const char *TAG = "diag";

/* Not initialised at reset, so it outlives a panic or a watchdog reset; its
 * contents after a power loss are random and fail the checksum. */
static RTC_NOINIT_ATTR fp_diag_crumb_t s_crumb;
static const char *s_previous = "none";

void fp_diag_boot(void)
{
    s_previous = fp_diag_crumb_stage(&s_crumb);
    fp_diag_crumb_set(&s_crumb, fp_diag_stage_index("boot"));
}

const char *fp_diag_previous_stage(void)
{
    return s_previous;
}

void fp_diag_stage_set(const char *stage)
{
    fp_diag_crumb_set(&s_crumb, fp_diag_stage_index(stage));
}

uint32_t fp_diag_reset_count_update(nvs_handle_t nvs, int reset_reason)
{
    uint32_t count = 0;
    esp_err_t err = nvs_get_u32(nvs, FP_NVS_DIAG_RESET_N, &count);
    if (err != ESP_OK && err != ESP_ERR_NVS_NOT_FOUND) {
        ESP_LOGW(TAG, "reset count read failed: %s", esp_err_to_name(err));
        return 0;
    }
    if (!fp_reset_is_abnormal(reset_reason)) {
        return count;
    }
    if (count < UINT32_MAX) {
        count++;
    }
    err = nvs_set_u32(nvs, FP_NVS_DIAG_RESET_N, count);
    if (err == ESP_OK) {
        err = nvs_commit(nvs);
    }
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "reset count write failed: %s", esp_err_to_name(err));
    }
    return count;
}

void fp_diag_ring_load(fp_diag_ring_t *ring)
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
    uint8_t blob[FP_DIAG_RING_BLOB_LEN];
    nvs_handle_t nvs;
    esp_err_t err;
    fp_diag_ring_load(&ring);
    if (!fp_diag_ring_push(&ring, step, backoff)
        || fp_diag_ring_encode(&ring, blob, sizeof blob) == 0) {
        return;
    }
    err = nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "ring open failed: %s", esp_err_to_name(err));
        return;
    }
    err = nvs_set_blob(nvs, FP_NVS_DIAG_RING, blob, sizeof blob);
    if (err == ESP_OK) {
        err = nvs_commit(nvs);
    }
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "ring write failed: %s", esp_err_to_name(err));
    }
    nvs_close(nvs);
}

void fp_diag_ring_clear_stored(void)
{
    fp_diag_ring_t ring;
    nvs_handle_t nvs;
    fp_diag_ring_load(&ring);
    if (ring.count == 0) {
        return;
    }
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs) != ESP_OK) {
        return;
    }
    if (nvs_erase_key(nvs, FP_NVS_DIAG_RING) == ESP_OK) {
        (void)nvs_commit(nvs);
    }
    nvs_close(nvs);
}
