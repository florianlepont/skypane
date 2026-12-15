/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_prefs.h"

#include <string.h>

#include "esp_log.h"
#include "nvs.h"

#include "nvs_schema.h"

static const char *TAG = "fp_setup";

#define WINDOW_BLOB_LEN 8

static void pack(const fp_setup_window_t *win, uint8_t out[WINDOW_BLOB_LEN])
{
    const uint16_t v[4] = {win->x, win->y, win->w, win->h};
    for (int i = 0; i < 4; i++) {
        out[2 * i] = (uint8_t)(v[i] & 0xFFu);
        out[2 * i + 1] = (uint8_t)(v[i] >> 8);
    }
}

static fp_setup_window_t unpack(const uint8_t in[WINDOW_BLOB_LEN])
{
    uint16_t v[4];
    for (int i = 0; i < 4; i++) {
        v[i] = (uint16_t)(in[2 * i] | (in[2 * i + 1] << 8));
    }
    fp_setup_window_t win = {v[0], v[1], v[2], v[3]};
    return win;
}

fp_setup_lang_t fp_setup_prefs_lang(void)
{
    uint8_t v = 0;
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READONLY, &nvs) == ESP_OK) {
        if (nvs_get_u8(nvs, FP_NVS_PANEL_LANG, &v) != ESP_OK) {
            v = 0;
        }
        nvs_close(nvs);
    }
    return v == FP_SETUP_LANG_EN ? FP_SETUP_LANG_EN : FP_SETUP_LANG_FR;
}

fp_setup_window_t fp_setup_prefs_window(void)
{
    uint8_t blob[WINDOW_BLOB_LEN];
    size_t len = sizeof(blob);
    bool ok = false;
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READONLY, &nvs) == ESP_OK) {
        ok = nvs_get_blob(nvs, FP_NVS_PANEL_WINDOW, blob, &len) == ESP_OK &&
             len == sizeof(blob);
        nvs_close(nvs);
    }
    fp_setup_window_t win = ok ? unpack(blob) : fp_setup_window_default();
    return fp_setup_window_valid(&win) ? win : fp_setup_window_default();
}

bool fp_setup_prefs_refused(void)
{
    uint8_t v = 0;
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READONLY, &nvs) == ESP_OK) {
        if (nvs_get_u8(nvs, FP_NVS_PANEL_REFUSED, &v) != ESP_OK) {
            v = 0;
        }
        nvs_close(nvs);
    }
    return v == 1;
}

void fp_setup_prefs_note(const fp_setup_lang_t *lang, const fp_setup_window_t *window,
                         const bool *refused)
{
    bool new_lang = lang && *lang != fp_setup_prefs_lang();
    fp_setup_window_t stored = fp_setup_prefs_window();
    bool new_window = window && fp_setup_window_valid(window) &&
                      memcmp(window, &stored, sizeof(stored)) != 0;
    bool new_refused = refused && *refused != fp_setup_prefs_refused();
    if (!new_lang && !new_window && !new_refused) {
        return;
    }
    nvs_handle_t nvs;
    esp_err_t err = nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs);
    bool opened = err == ESP_OK;
    if (err == ESP_OK && new_lang) {
        err = nvs_set_u8(nvs, FP_NVS_PANEL_LANG, (uint8_t)*lang);
    }
    if (err == ESP_OK && new_window) {
        uint8_t blob[WINDOW_BLOB_LEN];
        pack(window, blob);
        err = nvs_set_blob(nvs, FP_NVS_PANEL_WINDOW, blob, sizeof(blob));
    }
    if (err == ESP_OK && new_refused) {
        err = nvs_set_u8(nvs, FP_NVS_PANEL_REFUSED, *refused ? 1 : 0);
    }
    if (err == ESP_OK) {
        err = nvs_commit(nvs);
    }
    if (opened) {
        nvs_close(nvs);
    }
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "setup screen prefs not saved err=%s", esp_err_to_name(err));
    }
}
