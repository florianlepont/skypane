/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_key.h"

#include <stdint.h>

#include "driver/gpio.h"
#include "driver/rtc_io.h"
#include "esp_log.h"
#include "esp_sleep.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#include "wake_guard.h"

#define KEY_GPIO    ((gpio_num_t)CONFIG_SKYPANE_SETUP_KEY_GPIO)
#define KEY_MASK    (1ULL << CONFIG_SKYPANE_SETUP_KEY_GPIO)
#define POLL_MS     20

_Static_assert(CONFIG_SKYPANE_SETUP_KEY_GPIO <= 21,
               "the setup key must be an RTC GPIO to wake from deep sleep");

static const char *TAG = "fp_setup";

/* Back to a plain input with its pull-up, after deep sleep left the pin
 * under the RTC mux. */
static void key_as_input(void)
{
    rtc_gpio_deinit(KEY_GPIO);
    const gpio_config_t cfg = {
        .pin_bit_mask = KEY_MASK,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&cfg);
}

void fp_setup_key_arm(void)
{
    key_as_input();
    if (gpio_get_level(KEY_GPIO) == 0) {
        ESP_LOGW(TAG, "setup key low at sleep: not armed");
        return;
    }
    rtc_gpio_init(KEY_GPIO);
    rtc_gpio_set_direction(KEY_GPIO, RTC_GPIO_MODE_INPUT_ONLY);
    rtc_gpio_pulldown_dis(KEY_GPIO);
    rtc_gpio_pullup_en(KEY_GPIO);
    /* The RTC pull-up holds only while the RTC peripherals stay powered. */
    esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ESP_PD_OPTION_ON);
    esp_err_t err = esp_sleep_enable_ext1_wakeup_io(KEY_MASK,
                                                    ESP_EXT1_WAKEUP_ANY_LOW);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "setup key not armed err=%s", esp_err_to_name(err));
    }
}

bool fp_setup_key_held(void)
{
    if (esp_sleep_get_wakeup_cause() != ESP_SLEEP_WAKEUP_EXT1 ||
        !(esp_sleep_get_ext1_wakeup_status() & KEY_MASK)) {
        return false;
    }
    key_as_input();
    const int64_t hold_us = (int64_t)CONFIG_SKYPANE_SETUP_KEY_HOLD_MS * 1000;
    while (gpio_get_level(KEY_GPIO) == 0) {
        if (esp_timer_get_time() >= hold_us) {
            ESP_LOGI(TAG, "setup key held");
            return true;
        }
        vTaskDelay(pdMS_TO_TICKS(POLL_MS));
        fp_wake_feed();
    }
    return false;
}
