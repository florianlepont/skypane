/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_key.h"

#include <stddef.h>
#include <stdint.h>

#include "driver/gpio.h"
#include "driver/rtc_io.h"
#include "esp_log.h"
#include "esp_sleep.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#include "led.h"
#include "wake_guard.h"

/* The three keys under the enclosure's A, B and C: any of them opens
 * setup, so the screen and the gift card need not say which letter sits
 * over which key. None of them has another role yet. */
static const gpio_num_t KEYS[] = {
    (gpio_num_t)CONFIG_FP_PIN_KEY0,
    (gpio_num_t)CONFIG_FP_PIN_KEY1,
    (gpio_num_t)CONFIG_FP_PIN_KEY2,
};
#define KEY_COUNT (sizeof(KEYS) / sizeof(KEYS[0]))
#define KEY_MASK ((1ULL << CONFIG_FP_PIN_KEY0) | (1ULL << CONFIG_FP_PIN_KEY1) | \
                  (1ULL << CONFIG_FP_PIN_KEY2))
#define POLL_MS 20
#define BLINKS 3
#define BLINK_MS 120

_Static_assert(CONFIG_FP_PIN_KEY0 <= 21 && CONFIG_FP_PIN_KEY1 <= 21 &&
                   CONFIG_FP_PIN_KEY2 <= 21,
               "the setup keys must be RTC GPIOs to wake from deep sleep");

static const char *TAG = "fp_setup";

/* Back to plain inputs with their pull-ups, after deep sleep left the
 * pins under the RTC mux. */
static void keys_as_inputs(void)
{
    for (size_t i = 0; i < KEY_COUNT; i++) {
        rtc_gpio_deinit(KEYS[i]);
    }
    const gpio_config_t cfg = {
        .pin_bit_mask = KEY_MASK,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&cfg);
}

/* True while any key reads low. */
static bool any_key_low(void)
{
    for (size_t i = 0; i < KEY_COUNT; i++) {
        if (gpio_get_level(KEYS[i]) == 0) {
            return true;
        }
    }
    return false;
}

void fp_setup_key_arm(void)
{
    keys_as_inputs();
    if (any_key_low()) {
        ESP_LOGW(TAG, "setup key low at sleep: not armed");
        return;
    }
    for (size_t i = 0; i < KEY_COUNT; i++) {
        rtc_gpio_init(KEYS[i]);
        rtc_gpio_set_direction(KEYS[i], RTC_GPIO_MODE_INPUT_ONLY);
        rtc_gpio_pulldown_dis(KEYS[i]);
        rtc_gpio_pullup_en(KEYS[i]);
    }
    /* The RTC pull-up holds only while the RTC peripherals stay powered. */
    esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ESP_PD_OPTION_ON);
    esp_err_t err = esp_sleep_enable_ext1_wakeup_io(KEY_MASK,
                                                    ESP_EXT1_WAKEUP_ANY_LOW);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "setup key not armed err=%s", esp_err_to_name(err));
    }
}

/* Tells the person holding the key that they can let go: the setup
 * screen takes a refresh to appear. Ends lit, as the wake started. */
static void blink(void)
{
    for (int i = 0; i < BLINKS; i++) {
        fp_led_off();
        vTaskDelay(pdMS_TO_TICKS(BLINK_MS));
        fp_led_on();
        vTaskDelay(pdMS_TO_TICKS(BLINK_MS));
    }
}

bool fp_setup_key_held(void)
{
    if (esp_sleep_get_wakeup_cause() != ESP_SLEEP_WAKEUP_EXT1 ||
        !(esp_sleep_get_ext1_wakeup_status() & KEY_MASK)) {
        return false;
    }
    keys_as_inputs();
    const int64_t hold_us = (int64_t)CONFIG_SKYPANE_SETUP_KEY_HOLD_MS * 1000;
    while (any_key_low()) {
        if (esp_timer_get_time() >= hold_us) {
            ESP_LOGI(TAG, "setup key held");
            blink();
            return true;
        }
        vTaskDelay(pdMS_TO_TICKS(POLL_MS));
        fp_wake_feed();
    }
    return false;
}
