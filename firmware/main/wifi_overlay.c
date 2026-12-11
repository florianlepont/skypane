/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "wifi_overlay.h"

#include <string.h>

#include "esp_log.h"
#include "nvs.h"

#include "net_blob.h"
#include "nvs_schema.h"

static const char *TAG = "fp_overlay";

/* Reads one entry; false (and empty buffers) when it is absent or bad. */
static bool read_entry(nvs_handle_t nvs, const char *key, char ssid[33],
                       char pass[65])
{
    uint8_t blob[FP_NET_BLOB_MAX];
    size_t len = sizeof blob;
    bool ok = nvs_get_blob(nvs, key, blob, &len) == ESP_OK &&
              fp_net_blob_decode(blob, len, ssid, 33, pass, 65);
    if (!ok) {
        memset(ssid, 0, 33);
        memset(pass, 0, 65);
    }
    memset(blob, 0, sizeof blob);
    return ok;
}

void fp_wifi_overlay_load(fp_wifi_overlay_t *out)
{
    memset(out, 0, sizeof *out);
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READONLY, &nvs) != ESP_OK) {
        return;
    }
    out->has_try = read_entry(nvs, FP_NVS_WIFI_TRY, out->try_ssid, out->try_pass);
    out->has_ok = read_entry(nvs, FP_NVS_WIFI_OK, out->ok_ssid, out->ok_pass);
    nvs_close(nvs);
}

void fp_wifi_overlay_wipe(fp_wifi_overlay_t *ov)
{
    memset(ov, 0, sizeof *ov);
}

static esp_err_t erase_absent_ok(nvs_handle_t nvs, const char *key)
{
    esp_err_t err = nvs_erase_key(nvs, key);
    return err == ESP_ERR_NVS_NOT_FOUND ? ESP_OK : err;
}

esp_err_t fp_wifi_overlay_stage(const char *ssid, const char *pass)
{
    uint8_t blob[FP_NET_BLOB_MAX];
    size_t len = fp_net_blob_encode(ssid, pass, blob, sizeof blob);
    if (len == 0) {
        return ESP_ERR_INVALID_ARG;
    }
    nvs_handle_t nvs;
    esp_err_t err = nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs);
    if (err == ESP_OK) {
        err = nvs_set_blob(nvs, FP_NVS_WIFI_TRY, blob, len);
        if (err == ESP_OK) {
            err = nvs_commit(nvs);
        }
        nvs_close(nvs);
    }
    memset(blob, 0, sizeof blob);
    ESP_LOGI(TAG, "wifi candidate staged err=%s", esp_err_to_name(err));
    return err;
}

esp_err_t fp_wifi_overlay_commit(void)
{
    nvs_handle_t nvs;
    esp_err_t err = nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs);
    if (err != ESP_OK) {
        return err;
    }
    char ssid[33];
    char pass[65];
    uint8_t blob[FP_NET_BLOB_MAX];
    size_t len = 0;
    if (read_entry(nvs, FP_NVS_WIFI_TRY, ssid, pass)) {
        len = fp_net_blob_encode(ssid, pass, blob, sizeof blob);
    }
    memset(ssid, 0, sizeof ssid);
    memset(pass, 0, sizeof pass);
    if (len == 0) {
        err = ESP_ERR_NOT_FOUND;
    } else {
        /* The known-good entry is written before the candidate is erased:
         * a power cut in between leaves both equal, and the join plan
         * tries a network only once. */
        err = nvs_set_blob(nvs, FP_NVS_WIFI_OK, blob, len);
        if (err == ESP_OK) {
            err = erase_absent_ok(nvs, FP_NVS_WIFI_TRY);
        }
        if (err == ESP_OK) {
            err = nvs_commit(nvs);
        }
    }
    memset(blob, 0, sizeof blob);
    nvs_close(nvs);
    ESP_LOGI(TAG, "wifi candidate committed err=%s", esp_err_to_name(err));
    return err;
}

esp_err_t fp_wifi_overlay_drop(void)
{
    nvs_handle_t nvs;
    esp_err_t err = nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs);
    if (err != ESP_OK) {
        return err;
    }
    err = erase_absent_ok(nvs, FP_NVS_WIFI_TRY);
    if (err == ESP_OK) {
        err = nvs_commit(nvs);
    }
    nvs_close(nvs);
    ESP_LOGI(TAG, "wifi candidate dropped err=%s", esp_err_to_name(err));
    return err;
}
