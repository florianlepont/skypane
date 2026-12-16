/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "welcome.h"

#include <string.h>

#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "nvs.h"

#include "enrol_secret.h"
#include "nvs_schema.h"
#include "nvs_util.h"
#include "panel.h"
#include "panel_guard.h"
#include "setup_prefs.h"
#include "wake_guard.h"
#include "welcome_gate.h"
#include "welcome_screen.h"
#include "wifi.h"

static const char *TAG = "fp_welcome";

static bool welcome_shown(void)
{
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READONLY, &nvs) != ESP_OK) {
        return true; /* unreadable reads as shown: never draw twice */
    }
    uint8_t value = 0;
    esp_err_t err = nvs_get_u8(nvs, FP_NVS_WELCOME_SHOWN, &value);
    nvs_close(nvs);
    return err == ESP_ERR_NVS_NOT_FOUND ? false : (err != ESP_OK || value != 0);
}

static bool has_claim(void)
{
    char claim[FP_NVS_CLAIM_LEN + 1];
    bool ok = fp_claim_load(claim, sizeof(claim)) == ESP_OK;
    memset(claim, 0, sizeof(claim));
    return ok;
}

bool fp_welcome_due(void)
{
    return fp_welcome_should_draw(has_claim(), fp_wifi_needs_setup(),
                                  welcome_shown());
}

static void set_shown(void)
{
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs) != ESP_OK) {
        return;
    }
    if (nvs_set_u8(nvs, FP_NVS_WELCOME_SHOWN, 1) == ESP_OK) {
        (void)nvs_commit(nvs);
    }
    nvs_close(nvs);
}

void fp_welcome_show(void)
{
    set_shown();
    uint8_t *buf = heap_caps_malloc(FP_FAULT_SCREEN_BYTES,
                                    MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!buf) {
        ESP_LOGW(TAG, "welcome skipped: no PSRAM");
        return;
    }
    fp_setup_window_t window = fp_setup_prefs_window();
    fp_welcome_screen_render(buf, &window, fp_wake_feed);
    /* The self-test of the same first start may have just drawn. */
    fp_panel_guard_skip_spacing_once();
    esp_err_t err = fp_panel_draw(buf);
    heap_caps_free(buf);
    if (err == ESP_OK) {
        fp_nvs_set_str(FP_NVS_IMAGE_HASH, FP_WELCOME_SCREEN_HASH);
        ESP_LOGI(TAG, "welcome drawn");
    } else {
        ESP_LOGW(TAG, "welcome not drawn err=%s", esp_err_to_name(err));
    }
}
