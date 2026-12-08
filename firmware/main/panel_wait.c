/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "panel_wait.h"

#include <stdbool.h>
#include <stdint.h>

#include "driver/gpio.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_pm.h"
#include "esp_sleep.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"

#include "lever_arm.h"
#include "wake_guard.h"

/* Both mechanisms compile in every build; the Kconfig choice maps to one
 * constant. The default member is poll. */
#if defined(CONFIG_SKYPANE_PANEL_WAIT_REDUCED_CLOCK) && CONFIG_SKYPANE_PANEL_WAIT_REDUCED_CLOCK
#define PANEL_WAIT_MECHANISM FP_BUSY_MECH_REDUCED_CLOCK
#define PANEL_WAIT_REDUCED_CLOCK 1
#elif defined(CONFIG_SKYPANE_PANEL_WAIT_LIGHT_SLEEP) && CONFIG_SKYPANE_PANEL_WAIT_LIGHT_SLEEP
#define PANEL_WAIT_MECHANISM FP_BUSY_MECH_LIGHT_SLEEP
#else
#define PANEL_WAIT_MECHANISM FP_BUSY_MECH_POLL
#endif

/* The reduced clock is only safe when power management is on and nothing else
 * scales the clock: it must be switched on by this choice alone, never at
 * boot, and never together with tickless idle. */
#if defined(PANEL_WAIT_REDUCED_CLOCK)
#if !defined(CONFIG_PM_ENABLE) || !CONFIG_PM_ENABLE
#error "The reduced-clock panel wait needs CONFIG_PM_ENABLE"
#endif
#if defined(CONFIG_PM_DFS_INIT_AUTO) && CONFIG_PM_DFS_INIT_AUTO
#error "The reduced-clock panel wait must not run with CONFIG_PM_DFS_INIT_AUTO"
#endif
#if defined(CONFIG_FREERTOS_USE_TICKLESS_IDLE) && CONFIG_FREERTOS_USE_TICKLESS_IDLE
#error "The reduced-clock panel wait must not run with CONFIG_FREERTOS_USE_TICKLESS_IDLE"
#endif
#endif

/* The 7.3" driver's one-tick wait runs inside the bundle's day switch. */
#define PANEL_WAIT_TICKWAIT FP_BUSY_TICKWAIT_IN_BUNDLE

/* 80 MHz keeps the APB clock at 80 MHz, so timers, UART and SPI clocks do not
 * change; a lower minimum would change APB and is not used. */
#define PANEL_WAIT_CPU_MIN_MHZ 80

/* Diagnostic tag outside the log line contract. */
static const char *TAG = "fp_diag";
static bool s_reported;

static void report_once(const char *what, esp_err_t err)
{
    if (!s_reported) {
        s_reported = true;
        ESP_LOGW(TAG, "panel wait: %s failed (%s)", what, esp_err_to_name(err));
    }
}

static int32_t ms_since(int64_t start_us)
{
    int64_t now = esp_timer_get_time();
    return now > start_us ? (int32_t)((now - start_us) / 1000) : 0;
}

static int32_t yield_one_tick(void)
{
    fp_wake_feed();
    vTaskDelay(1);
    return (int32_t)portTICK_PERIOD_MS;
}

/* Light-sleeps until BUSY goes high or cap_ms passes, whichever is first. The
 * cap is at most the slice bound, below the task watchdog; the watchdog is fed
 * on both sides. A rejected sleep means the line is already high, so the
 * driver polls again. Both wake sources are disabled before returning so the
 * deep-sleep path arms its own. */
static int32_t light_sleep_slice(int pin, uint32_t cap_ms)
{
    if (gpio_get_level((gpio_num_t)pin) != 0) {
        return 0;
    }
    int64_t start_us = esp_timer_get_time();
    fp_wake_feed();
    esp_err_t err = gpio_wakeup_enable((gpio_num_t)pin, GPIO_INTR_HIGH_LEVEL);
    if (err == ESP_OK) {
        err = esp_sleep_enable_gpio_wakeup();
    }
    if (err == ESP_OK) {
        err = esp_sleep_enable_timer_wakeup((uint64_t)cap_ms * 1000ULL);
    }
    if (err == ESP_OK) {
        err = esp_light_sleep_start();
    }
    if (err != ESP_OK && err != ESP_ERR_SLEEP_REJECT) {
        report_once("light sleep", err);
    }
    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_GPIO);
    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_TIMER);
    gpio_wakeup_disable((gpio_num_t)pin);
    fp_wake_feed();
    return ms_since(start_us);
}

static bool op_busy_idle(void *ctx)
{
    return gpio_get_level((gpio_num_t)*(const int *)ctx) != 0;
}

static uint32_t op_wait_tick(void *ctx)
{
    (void)ctx;
    vTaskDelay(1);
    return (uint32_t)portTICK_PERIOD_MS;
}

static void op_feed(void *ctx)
{
    (void)ctx;
    fp_wake_feed();
}

static esp_err_t set_clock(int max_mhz, int min_mhz)
{
    esp_pm_config_t cfg = {
        .max_freq_mhz = max_mhz,
        .min_freq_mhz = min_mhz,
        .light_sleep_enable = false,
    };
    return esp_pm_configure(&cfg);
}

/* Lets the processor drop to 80 MHz while one slice of ticks runs, then
 * configures the default clock back before returning. If lowering the clock
 * fails the slice runs at full clock and the failure is reported once. */
static int32_t reduced_clock_slice(int pin, uint32_t cap_ms)
{
    static const fp_busy_ops_t ops = {op_busy_idle, op_wait_tick, op_feed};
    esp_err_t lowered = set_clock(CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,
                                  PANEL_WAIT_CPU_MIN_MHZ);
    if (lowered != ESP_OK) {
        report_once("clock lower", lowered);
    }
    fp_wake_feed();
    uint32_t spent = fp_busy_run_slice(&ops, &pin, cap_ms);
    fp_wake_feed();
    if (lowered == ESP_OK) {
        esp_err_t back = set_clock(CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,
                                   CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ);
        if (back != ESP_OK) {
            report_once("clock restore", back);
        }
    }
    return (int32_t)spent;
}

static int32_t step_action(int busy_pin, int32_t remaining_ms,
                           fp_busy_driver_t driver)
{
    uint32_t remaining = remaining_ms > 0 ? (uint32_t)remaining_ms : 0;
    /* Poll never acts on the day switch, so it does not fix the arm either. */
    bool levers_act =
        PANEL_WAIT_MECHANISM != FP_BUSY_MECH_POLL && fp_lever_arm_acts_this_wake();
    fp_busy_action_t act = fp_busy_wait_plan(PANEL_WAIT_MECHANISM, levers_act,
                                             driver, PANEL_WAIT_TICKWAIT,
                                             remaining);
    switch (act.kind) {
    case FP_BUSY_ACT_YIELD_TICK:
        return yield_one_tick();
    case FP_BUSY_ACT_LIGHT_SLEEP_SLICE:
        return light_sleep_slice(busy_pin, act.ms);
    case FP_BUSY_ACT_REDUCED_CLOCK_SLICE:
        return reduced_clock_slice(busy_pin, act.ms);
    case FP_BUSY_ACT_NOTHING:
    default:
        return 0;
    }
}

/* Busy waits that ran into their driver's timeout, kept across deep sleep
 * for the X-Diag report and cleared once a report is delivered. A wait
 * starts with a full timeout of remaining time; the pass after which less
 * than BUSY_TIMEOUT_NEAR_MS is left is the one after which both drivers
 * give up (13.3": its own 10 ms delay then waited > timeout; 7.3": the
 * next pass's elapsed check), so crossing that line counts one timeout. */
#define BUSY_TIMEOUT_NEAR_MS 10
static RTC_DATA_ATTR uint32_t s_busy_timeouts;
static int32_t s_last_left = INT32_MAX;

int32_t fp_panel_wait_step(int busy_pin, int32_t remaining_ms,
                           fp_busy_driver_t driver)
{
    int32_t spent = step_action(busy_pin, remaining_ms, driver);
    int32_t left = remaining_ms - spent;
    if (left < BUSY_TIMEOUT_NEAR_MS && s_last_left >= BUSY_TIMEOUT_NEAR_MS
        && s_busy_timeouts < UINT32_MAX) {
        s_busy_timeouts++;
    }
    s_last_left = left;
    return spent;
}

uint32_t fp_panel_wait_timeouts(void)
{
    return s_busy_timeouts;
}

void fp_panel_wait_timeouts_clear(void)
{
    s_busy_timeouts = 0;
}
