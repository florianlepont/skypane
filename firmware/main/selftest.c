/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The first-start self-test: battery, Wi-Fi and display checked once on the
 * first start of a frame the preparation page has just written, printed on
 * the USB console for a few seconds, and never again.
 *
 * When it runs. The caller passes the boot counter. The first statement of
 * fp_selftest_run_if_first_start() returns unless the counter is 1, before
 * any flash read, ADC read, radio use or panel call, so every other wake
 * pays one integer compare. Only a counter of 1 goes on to the second stage:
 * the request key the page wrote into the secret partition must be present
 * and the done record in the default namespace must be absent
 * (selftest_format.h holds the decision). The run then records itself, so a
 * restart that finds the counter at 1 again does not repeat it. A power
 * loss during the run leaves the counter at 2 and no result: the page offers
 * to run the self-test again. A frame without the request key, which is every
 * frame prepared by an older flow, prints nothing and behaves as before.
 *
 * What it checks, in this order.
 *  - Battery: a series of readings taken before the radio starts (the radio
 *    sags the pack), judged against the board's constant set: the mean must
 *    lie in the board's range and, where the board has a spread limit, the
 *    readings must not move more than that. The verdict says the voltage is
 *    plausible; it does not claim a battery was detected.
 *  - Wi-Fi: one scan with no network configured. It counts the access points
 *    and keeps the strongest signal; no network name is read or printed.
 *  - Display: the same check on both boards with two outcomes, ok or failed.
 *    It makes contact with the panel without drawing, reads the busy line
 *    (low means busy, high means idle) and puts the panel to sleep.
 *
 * What the display check proves. Neither board shows the picture: each shows
 * that the panel answered on the busy line. The 7.3-inch driver's init sends
 * its init table, ends with power-on and polls the busy line, so a clean,
 * timely init with the line idle means the panel answered. The 13.3-inch
 * driver's init drives the power rail and reset and writes its register
 * sequence over a write-only bus without ever waiting on the busy line, so
 * the contact probe that follows it (power on, wait on the busy line, power
 * off, wait on the busy line) is what makes the panel answer on that line:
 * a clean init, a probe that returned in time and an idle line mean it did.
 * Both depend on the busy line not floating to idle when no panel is
 * connected. The 13.3-inch probe and every constant of that board are
 * unmeasured defaults, covered by host tests only. On the 7.3-inch board an
 * unplugged panel flex makes the init wait on the busy line for up to 60
 * seconds, which the task watchdog does not allow: the board restarts, this
 * file cannot shorten that wait, and the page then sees no result.
 *
 * What it prints. Plain printf, no log macro and no log tag, so a log level
 * cannot silence or colour it. The lines are the fixed lines of
 * selftest_format.h, built from integers and a closed vocabulary; nothing
 * else is printed by this file, in particular no network name, no address
 * and no secret. The block is repeated for a linger window so a reader that
 * opens the port late still catches a whole one, with vTaskDelay (never
 * light sleep: the USB device may vanish in light sleep) and the wake guard
 * fed on every pass. The frame only prints; it never listens.
 *
 * The secret partition is read, never written or erased. */
#include "selftest.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#include "driver/gpio.h"
#include "esp_err.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs.h"
#include "sdkconfig.h"

#include "battery.h"
#include "enrol_secret.h"
#include "nvs_schema.h"
#include "panel_driver.h"
#include "selftest_format.h"
#include "wake_guard.h"
#include "wifi.h"

/* Whether this build's contact with the panel includes the 13.3-inch
 * driver's probe after its init. The 7.3-inch init already waits on the busy
 * line itself, so that build makes no further call. */
#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#define FP_SELFTEST_PROBE_AFTER_INIT 0
#else
#define FP_SELFTEST_PROBE_AFTER_INIT 1
#include "epd13in3e.h"
#endif

/* Pause between two battery readings, in milliseconds. The series is spread
 * over about a second because a single instant can catch a transient; the
 * bench that set the board's spread limit used the same spacing. */
#define FP_SELFTEST_SAMPLE_SPACING_MS 50

/* Room for one series. A board set asking for more readings than this
 * cannot be satisfied and so reads as unknown. */
#define FP_SELFTEST_SAMPLES_CAP 32

/* Second stage of the gate: the request key present and no done record.
 * Reads flash, so it is reached only once the first stage passed. */
static bool second_stage_passes(uint32_t boot_count)
{
    bool requested = false;
    (void)fp_selftest_request_load(&requested);
    if (!requested) {
        return false;
    }
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs) != ESP_OK) {
        return false; /* a run that cannot be recorded would repeat */
    }
    uint8_t value = 0;
    esp_err_t err = nvs_get_u8(nvs, FP_NVS_SELFTEST_DONE, &value);
    nvs_close(nvs);
    /* Absent means not run; an unreadable record is treated as run. */
    bool done = err == ESP_ERR_NVS_NOT_FOUND ? false : (err != ESP_OK || value != 0);
    return fp_selftest_should_run(boot_count, requested, done);
}

static void battery_check(const fp_selftest_board_t *board,
                          fp_selftest_input_t *in)
{
    int samples[FP_SELFTEST_SAMPLES_CAP];
    size_t count = (size_t)board->battery_min_samples;
    if (count > FP_SELFTEST_SAMPLES_CAP) {
        count = FP_SELFTEST_SAMPLES_CAP;
    }
    for (size_t i = 0; i < count; i++) {
        samples[i] = (int)fp_battery_sample_mv();
        fp_wake_feed();
        if (i + 1 < count) {
            vTaskDelay(pdMS_TO_TICKS(FP_SELFTEST_SAMPLE_SPACING_MS));
        }
    }
    int mean = 0;
    int spread = 0;
    (void)fp_selftest_battery_verdict(board, samples, count, &mean, &spread);
    in->battery_mean_mv = mean;
    in->battery_spread_mv = spread;
}

static void wifi_check(fp_selftest_input_t *in)
{
    int count = 0;
    int best = 0;
    fp_wake_feed();
    if (fp_wifi_scan_summary(&count, &best) != ESP_OK) {
        count = 0;
        best = 0;
    }
    fp_wake_feed();
    in->wifi_n = count;
    in->wifi_best_dbm = best;
}

/* The panel contact, without drawing. Returns 0 when it succeeded and
 * nonzero otherwise; *elapsed_ms is the whole contact and *busy_idle is
 * nonzero when the busy line reads idle once it is over. The panel is put to
 * sleep before returning, whatever happened, as a failed draw does. */
static int display_contact(int *busy_idle, int *elapsed_ms)
{
    int64_t start_us = esp_timer_get_time();
    esp_err_t err = epd_init();
#if FP_SELFTEST_PROBE_AFTER_INIT
    if (err == ESP_OK) {
        err = epd_probe();
    }
#endif
    *elapsed_ms = (int)((esp_timer_get_time() - start_us) / 1000);
    *busy_idle = gpio_get_level(CONFIG_FP_PIN_EPD_BUSY) ==
                 FP_SELFTEST_BUSY_IDLE_LEVEL;
    epd_sleep();
    return err == ESP_OK ? 0 : 1;
}

static void display_check(fp_selftest_input_t *in)
{
    fp_wake_feed();
    in->display_err = display_contact(&in->display_busy_idle, &in->display_ms);
    fp_wake_feed();
}

/* Marks the run as done, in normal memory. A failure to write it is not
 * reported: the block still prints, and the boot counter alone keeps a
 * normal wake from running the test. */
static void record_done(void)
{
    nvs_handle_t nvs;
    if (nvs_open(FP_NVS_NAMESPACE, NVS_READWRITE, &nvs) != ESP_OK) {
        return;
    }
    if (nvs_set_u8(nvs, FP_NVS_SELFTEST_DONE, 1) == ESP_OK) {
        (void)nvs_commit(nvs);
    }
    nvs_close(nvs);
}

static void print_result(const fp_selftest_board_t *board,
                         const fp_selftest_input_t *in)
{
    fp_selftest_result_t result = fp_selftest_evaluate(board, in);
    char block[FP_SELFTEST_BLOCK_MAX];
    if (fp_selftest_block(block, sizeof(block), &result) == 0) {
        return;
    }
    for (int shown_ms = 0; shown_ms < FP_SELFTEST_LINGER_MS;
         shown_ms += FP_SELFTEST_REPEAT_INTERVAL_MS) {
        printf("%s", block);
        fflush(stdout);
        fp_wake_feed();
        vTaskDelay(pdMS_TO_TICKS(FP_SELFTEST_REPEAT_INTERVAL_MS));
    }
}

void fp_selftest_run_if_first_start(uint32_t boot_count)
{
    if (!fp_selftest_first_start(boot_count)) {
        return;
    }
    if (!second_stage_passes(boot_count)) {
        return;
    }
    const fp_selftest_board_t *board = fp_selftest_board();
    fp_selftest_input_t input = {0};
    battery_check(board, &input);
    wifi_check(&input);
    display_check(&input);
    record_done();
    print_result(board, &input);
}
