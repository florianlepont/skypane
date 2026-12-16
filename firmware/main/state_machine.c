/* SPDX-FileCopyrightText: 2026 YODE PTE LTD
 * SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modified from FlightPortrait (github.com/flightportrait/frame) for
 * SkyPane; the changes are listed in firmware/VENDOR.md. */
#include "state_machine.h"

#include <string.h>

#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "sdkconfig.h"

#include "api_client.h"
#include "battery.h"
#include "diag_state.h"
#include "epd13in3e.h"
#include "fault_inject.h"
#include "image_container.h"
#include "image_inflate.h"
#include "led.h"
#include "nvs_schema.h"
#include "nvs_util.h"
#include "ota.h"
#include "ota_policy.h"
#include "panel.h"
#include "setup_prefs.h"
#include "updating_screen.h"
#include "wake_guard.h"
#include "wifi.h"
#include "wifi_overlay.h"

static const char *TAG = "skypane";

/* Shared failure -> Log Line Contract step-token mapping for both
 * fp_api_setup() and fp_api_get_display(): each FP_ERR_* value maps to
 * exactly one token regardless of which call produced it, so the table
 * exists once. A value neither call can actually return (e.g.
 * FP_ERR_HTTP_AUTH from fp_api_setup(), which only ever returns
 * FP_ERR_ENROL_REJECTED for a 401/403) simply never reaches this
 * function from that call site. */
static const char *step_for(esp_err_t err)
{
    switch (err) {
    case FP_ERR_NO_SECRET:
        return "secret";
    case FP_ERR_ENROL_REJECTED:
        return "enrol";
    case FP_ERR_CONFIG:
        return "config";
    case FP_ERR_HTTP_AUTH:
        return "auth";
    case FP_ERR_HTTP_STATUS:
        return "status";
    case FP_ERR_HTTP_JSON:
        return "json";
    default:
        return "http";
    }
}

/* Settles a network entered on the setup page on the wake that tested it:
 * kept as the known-good network only after the server answered 200, and
 * erased after any failure past the join, so the next wake goes back to
 * the network that worked before. A wake on any other network does
 * nothing here. */
/* The site's "Change Wi-Fi" request carried by this wake's 200. */
static bool s_wifi_setup_requested;

bool fp_poll_wifi_setup_requested(void)
{
    return s_wifi_setup_requested;
}

static void settle_candidate(bool checkin_ok)
{
    if (!fp_wifi_joined_candidate()) {
        return;
    }
    if (checkin_ok) {
        if (fp_wifi_overlay_commit() == ESP_OK) {
            fp_wifi_network_changed();
        }
    } else {
        fp_wifi_overlay_drop();
    }
}

static uint32_t elapsed_ms_since(int64_t start_us)
{
    return (uint32_t)((esp_timer_get_time() - start_us) / 1000);
}

/* Sets the sticky container flag the pure latch decision asked for. */
static void latch_imgfmt(fp_imgfmt_latch_t latch)
{
    if (latch == FP_IMGFMT_LATCH_V2) {
        fp_nvs_set_str(FP_NVS_IMGFMT_V2_BAD, "1");
    } else if (latch == FP_IMGFMT_LATCH_V1) {
        fp_nvs_set_str(FP_NVS_IMGFMT_BAD, "1");
    }
}

/* Inflates a framed version 2 body into a new PSRAM buffer of exactly the
 * panel size, with the radio already off. Returns true and the buffer only
 * when the stream, the exact length and the CRC all checked out; the
 * download buffer is never touched. *ms covers the whole sequence. */
static bool decode_v2_body(const imgc_view_t *view, uint8_t **out, uint32_t *ms)
{
    int64_t t0 = esp_timer_get_time();
    fp_v2_status_t st = fp_v2_decode_run(fp_v2_device_ops(), view,
                                         FP_IMAGE_BYTES, out);
    *ms = elapsed_ms_since(t0);
    if (st != FP_V2_OK) {
        ESP_LOGW("fp_diag", "v2 decode failed status=%d", (int)st);
    }
    return st == FP_V2_OK;
}

/* Draws the on-device UPDATING hold screen for an OTA attempt that is
 * about to start, modelled on app_main.c's maybe_draw_fault_screen():
 * radio down before the panel (fp_api_release() is safe/idempotent with
 * no open session), a PSRAM framebuffer, the shared hold-screen
 * renderer, and the blit itself, which may legitimately wait out the
 * panel guard's spacing - accepted here exactly as it is on the healthy
 * poll path below. The image-hash sentinel is written whatever the draw
 * result (drawn, deferred, or skipped for no PSRAM): this screen is
 * shown regardless of quiet hours or display-off, and writing a
 * sentinel that can never match a real server hash guarantees the next
 * successful poll always redraws the current mode's picture rather than
 * treating this screen as already on glass. */
static void draw_updating_screen(void)
{
    fp_api_release();
    fp_wifi_stop();

    uint8_t *buf = heap_caps_malloc(FP_UPDATING_SCREEN_BYTES,
                                    MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!buf) {
        ESP_LOGW(TAG, "ota updating screen skipped: no PSRAM");
    } else {
        fp_setup_window_t window = fp_setup_prefs_window();
        fp_updating_screen_render(buf, &window, fp_wake_feed);
        esp_err_t err = fp_panel_draw(buf);
        heap_caps_free(buf);
        if (err == ESP_OK) {
            ESP_LOGI(TAG, "ota updating screen drawn");
        } else if (err == ESP_ERR_TIMEOUT || err == ESP_ERR_INVALID_STATE) {
            ESP_LOGI(TAG, "ota updating screen deferred err=%s", esp_err_to_name(err));
        } else {
            ESP_LOGW(TAG, "ota updating screen failed err=%s", esp_err_to_name(err));
        }
    }

    fp_nvs_set_str(FP_NVS_IMAGE_HASH, FP_UPDATING_SCREEN_HASH);
}

fp_poll_result_t fp_poll_once(const char *boot_reason, uint32_t *sleep_s_out,
                              const char **fail_step_out,
                              fp_poll_timing_t *timing_out)
{
    if (!boot_reason || !sleep_s_out || !fail_step_out) {
        return FP_POLL_FAILED;
    }

    if (timing_out) {
        timing_out->boot_ms = fp_wake_elapsed_ms();
    }
    fp_diag_stage_set("wifi");
    int64_t t_wifi = esp_timer_get_time();
    esp_err_t wifi_err = fp_wifi_connect(15000);
    if (timing_out) {
        timing_out->wifi_ms = elapsed_ms_since(t_wifi);
        timing_out->wifi_attempts = fp_wifi_attempts();
    }
    if (wifi_err != ESP_OK) {
        /* fp_wifi_connect() returns, with no radio activity at all,
         * FP_ERR_NEEDS_SETUP when the frame has no network to join yet
         * and FP_ERR_CONFIG when the provisioned keys are invalid
         * (wifi.h). Neither is a radio or access-point problem, and the
         * Log Line Contract's "wifi" token would point an operator at the
         * wrong fix if they were conflated here. */
        if (wifi_err == FP_ERR_NEEDS_SETUP) {
            *fail_step_out = "setup";
        } else {
            *fail_step_out = wifi_err == FP_ERR_CONFIG ? "config" : "wifi";
        }
        return FP_POLL_FAILED;
    }
    fp_wake_checkpoint();
    fp_fault_inject_point();

    if (!fp_api_has_token()) {
        /* First wake ever (or the first wake after a 401/403 erased the
         * token): enrol before any /display poll can carry a bearer
         * token. The enrolment secret is this device's own, read from
         * its dedicated NVS partition by fp_api_setup() itself
         * (enrol_secret.h) — never a value this file supplies. */
        fp_diag_stage_set("enrol");
        int64_t t_setup = esp_timer_get_time();
        esp_err_t setup_err = fp_api_setup();
        if (timing_out) {
            timing_out->setup_ms = elapsed_ms_since(t_setup);
        }
        if (setup_err != ESP_OK) {
            settle_candidate(false);
            *fail_step_out = step_for(setup_err);
            return FP_POLL_FAILED;
        }
        fp_wake_checkpoint();
    }

    fp_display_t disp;
    if (timing_out) {
        fp_wake_current_t cur = {
            .seq = timing_out->seq,
            .boot_ms = timing_out->boot_ms,
            .wifi_ms = timing_out->wifi_ms,
            .wifi_attempts = timing_out->wifi_attempts,
        };
        fp_api_set_wake_current(&cur);
    }
    fp_diag_stage_set("http");
    int64_t t_display = esp_timer_get_time();
    esp_err_t err = fp_api_get_display(boot_reason, &disp);
    if (timing_out) {
        timing_out->display_ms = elapsed_ms_since(t_display);
    }
    settle_candidate(err == ESP_OK);
    if (err != ESP_OK) {
        *fail_step_out = step_for(err);
        return FP_POLL_FAILED;
    }
    *sleep_s_out = disp.sleep_s;
    s_wifi_setup_requested = disp.wifi_setup;
    fp_wake_checkpoint();

    /* The bring-up LED toggle sits here because this is the first point
     * a server answer exists, and it precedes every downstream exit
     * (hash skip, download, blit, deferred-draw, and every failure
     * return below) — so every exit inherits the decision from this one
     * branch. This can only ever extinguish the LED earlier than
     * app_main.c's unconditional pre-sleep call — never a substitute
     * for it. */
    if (!disp.led_enabled) {
        fp_led_off();
    }

    /* OTA before the hash-skip below: an offer must land even on a wake
     * where the picture is unchanged. Every branch either falls through
     * to continue this wake's normal poll (skip/refuse, or a failed
     * attempt - see FP_OTA_START) or ends the wake itself (a real reboot
     * into the trial image, or a failure through the single failure exit
     * with step token "ota" when a failed attempt cannot get the radio
     * back). Neither a battery nor a floor refusal is a failure - both
     * mean "try again later", not backoff-worthy. */
    if (disp.fw.present) {
        fp_ota_decision_t decision = fp_ota_decide(
            disp.fw.version, fp_ota_running_version(),
            CONFIG_SKYPANE_OTA_FLOOR_VERSION, fp_battery_mv(),
            fp_ota_trial_pending());
        switch (decision) {
        case FP_OTA_SKIP_SAME_VERSION:
            break;
        case FP_OTA_REFUSE_TRIAL_PENDING:
            /* Never touch FP_NVS_OTA_RESULT here: fp_ota_boot_check()
             * may have just recorded "trial;<running>" earlier this same
             * wake, still waiting to be reported, and overwriting it
             * with anything else would lose that report. */
            ESP_LOGI(TAG, "ota refused reason=trial_pending");
            break;
        case FP_OTA_REFUSE_BATTERY:
            fp_ota_record_result(FP_OTA_RESULT_DEFERRED_BATTERY, disp.fw.version);
            ESP_LOGI(TAG, "ota refused reason=battery");
            break;
        case FP_OTA_REFUSE_FLOOR:
            fp_ota_record_result(FP_OTA_RESULT_FAIL_FLOOR, disp.fw.version);
            ESP_LOGI(TAG, "ota refused reason=floor");
            break;
        case FP_OTA_START: {
            fp_diag_stage_set("ota");
            fp_ota_mark_try(disp.fw.version);
            draw_updating_screen();
            fp_wake_checkpoint();

            fp_ota_result_t ota_fail = FP_OTA_RESULT_FAIL_DOWNLOAD;
            bool radio_up = fp_wifi_connect(15000) == ESP_OK;
            if (radio_up) {
                fp_wake_checkpoint();
                esp_err_t apply_err = fp_ota_apply(&disp.fw, &ota_fail);
                if (apply_err == ESP_OK) {
                    ESP_LOGI(TAG, "ota switched version=%s restarting", disp.fw.version);
                    /* This restart does not pass through app_main.c's
                     * enter_deep_sleep(), so no previous-wake record is
                     * written for this wake, and the restart reinitialises
                     * the RTC area: the next wake sends no p_ keys. */
                    /* esp_restart() is a soft reset, not deep sleep: ESP-IDF
                     * re-runs the C runtime init for the .rtc.data segment on
                     * this kind of reset, so panel.c's RTC_DATA_ATTR guard
                     * counter always reads back as 0 on the trial wake below,
                     * whatever it holds here. Waiting out any spacing still
                     * owed right now - radio already down
                     * (draw_updating_screen() called fp_wifi_stop()), panel
                     * already powered off after its own blit - means the
                     * spacing is honoured in real elapsed time instead of
                     * relying on a counter that cannot survive this reset. */
                    uint32_t guard_wait_s = fp_panel_wait_seconds();
                    if (guard_wait_s > 0) {
                        fp_wake_light_sleep_s(guard_wait_s);
                    }
                    esp_restart();
                }
            }

            /* The attempt failed (or its Wi-Fi join did). Classify it -
             * reported on the next poll, counted by the server toward its
             * attempt limit - and clear the try marker, exactly as a
             * failure always did. What changed is the rest of this wake:
             * the UPDATING screen is on the glass and its sentinel hash
             * is stored, so the hash check below can never skip and the
             * normal image path puts the current picture back (or defers
             * it behind the panel guard). The wake then counts as
             * healthy, so there is no failure backoff. */
            fp_ota_record_result(ota_fail, disp.fw.version);
            fp_nvs_erase_key(FP_NVS_OTA_TRY); /* attempt fully classified */
            if (!radio_up) {
                /* The picture needs a radio: one more join. */
                radio_up = fp_wifi_connect(15000) == ESP_OK;
            }
            if (fp_ota_after_failure(radio_up) == FP_OTA_AFTER_FAIL_WAKE) {
                *fail_step_out = "ota";
                return FP_POLL_FAILED;
            }
            ESP_LOGI(TAG, "ota failed result=%s continuing poll",
                     fp_ota_result_token(ota_fail));
            fp_wake_checkpoint();
            break;
        }
        }
    }

    /* Hash-skip: if the returned image_hash equals the NVS copy, do not
     * download at all — PROTOCOL.md §2. */
    char last_hash[80] = "";
    fp_nvs_get_str(FP_NVS_IMAGE_HASH, last_hash, sizeof(last_hash));
    if (strcmp(last_hash, disp.image_hash) == 0) {
        ESP_LOGI(TAG, "image unchanged, skipping download");
        fp_api_release();
        return FP_POLL_OK_UNCHANGED;
    }

    uint8_t *buf = heap_caps_malloc(FP_IMAGE_BUF_BYTES,
                                    MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
    if (!buf) {
        ESP_LOGE(TAG, "no PSRAM for framebuffer");
        *fail_step_out = "download";
        return FP_POLL_FAILED;
    }
    /* The container version this wake announced; decided before the
     * request was made and returned unchanged here. */
    int announced = fp_api_imgfmt_announced();
    size_t body_len = 0;
    bool complete = false;
    fp_diag_stage_set("download");
    int64_t t_download = esp_timer_get_time();
    err = fp_api_download(disp.image_url, disp.image_hash, buf,
                          FP_IMAGE_BUF_BYTES, &body_len, &complete);
    if (timing_out) {
        timing_out->download_ms = elapsed_ms_since(t_download);
    }
    if (err != ESP_OK) {
        /* A fully received body that the length gate or hash rejected,
         * after the container was announced, stops further announcing: one
         * step down from version 2, the raw image after version 1. Network
         * failures never latch. */
        latch_imgfmt(fp_imgfmt_latch_for_download(announced, complete,
                                                  body_len, FP_IMAGE_BYTES));
        heap_caps_free(buf);
        *fail_step_out = err == FP_ERR_IMAGE_VERIFY ? "verify" : "download";
        return FP_POLL_FAILED;
    }

    /* Radio down before the panel: the blit (and any wait the panel's
     * refresh spacing imposes) is the longest part of the wake, and
     * holding an association through it buys nothing. This is also the
     * last point at which ending the wake is safe — the panel is not
     * powered yet, so a checkpoint here (unlike anywhere between
     * epd_init() and epd_sleep()) can tear down cleanly through
     * app_main.c's single exit if the budget has expired. */
    fp_api_release();
    fp_wifi_stop();
    fp_wake_checkpoint();

    /* Validate the body (legacy raw or container) before any pixel reaches
     * the panel. A failure keeps the last image on the glass, stops
     * announcing the container, and backs off; the stored hash stays
     * untouched so the same picture is fetched again. */
    fp_diag_stage_set("verify");
    imgc_view_t view;
    int64_t t_parse = esp_timer_get_time();
    imgc_status_t parse_st = imgc_parse(buf, body_len, FP_PANEL_W, FP_PANEL_H, &view);
    uint32_t parse_ms = elapsed_ms_since(t_parse);
    /* A framed version 2 body is only ever decoded when this wake announced
     * version 2; the compressed bytes are never drawn. On success the
     * download buffer is released and the decoded buffer takes its place, so
     * the draw and the free below stay as they are. */
    uint32_t inflate_ms = 0;
    uint8_t *decoded = NULL;
    bool decoded_v2 = false;
    if (parse_st == IMGC_V2_BODY && announced == 2) {
        decoded_v2 = decode_v2_body(&view, &decoded, &inflate_ms);
    }
    /* Read while the download and the decoded buffers are both held: the
     * smallest the largest free PSRAM block gets on this wake. */
    unsigned psram_max_free =
        (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM);
    if (decoded_v2) {
        heap_caps_free(buf);
        buf = decoded;
        view.payload = decoded;
    }
    ESP_LOGI("fp_diag",
             "image format=%s status=%d crc_ms=%u version=%d inflate_ms=%u psram_max_free=%u",
             (parse_st == IMGC_OK || parse_st == IMGC_V2_BODY) ? "container" : "legacy",
             (int)parse_st, (unsigned)parse_ms,
             decoded_v2 ? 2 : (parse_st == IMGC_OK ? 1 : 0), (unsigned)inflate_ms,
             psram_max_free);
    if (!decoded_v2 && parse_st != IMGC_OK && parse_st != IMGC_LEGACY_OK) {
        heap_caps_free(buf);
        latch_imgfmt(fp_imgfmt_latch_for_body(announced));
        *fail_step_out = "verify";
        return FP_POLL_FAILED;
    }

    fp_diag_stage_set("blit");
    int64_t t_draw = esp_timer_get_time();
    err = fp_panel_draw(view.payload);
    if (timing_out) {
        timing_out->draw_ms = elapsed_ms_since(t_draw);
        timing_out->spi_ms = epd_spi_ms();
        timing_out->tls_ms = fp_api_first_connect_ms();
    }
    heap_caps_free(buf);

    /* The panel guard refused on spacing grounds, not because anything
     * is wrong: ESP_ERR_INVALID_STATE means a blit is already running,
     * ESP_ERR_TIMEOUT means the spacing outlasts this wake's awake
     * budget. Neither is a failure (PROTOCOL.md §3, panel_guard.h) — the
     * failure counter stays untouched and the hash is deliberately left
     * unrecorded below, so the next wake fetches this same picture and
     * draws it instead of a healthy panel being punished with backoff. */
    if (err == ESP_ERR_INVALID_STATE || err == ESP_ERR_TIMEOUT) {
        ESP_LOGI(TAG, "draw deferred by the panel guard");
        if (timing_out) {
            timing_out->redraw = 2;
        }
        return FP_POLL_OK_DEFERRED;
    }
    if (err != ESP_OK) {
        fp_diag_note_panel_fault(err);
        *fail_step_out = "blit";
        return FP_POLL_FAILED;
    }

    if (timing_out) {
        timing_out->redraw = 1;
    }
#if CONFIG_FP_PANEL_BUFFER_BYTES == 960000
    ESP_LOGI(TAG, "blit ok bytes=960000 sha256_ok=1");
#else
    ESP_LOGI(TAG, "blit ok bytes=%u sha256_ok=1", (unsigned)FP_IMAGE_BYTES);
#endif

    /* Persist the new hash only after a successful blit — a blit that
     * never happened cannot cause the next wake to skip. */
    fp_nvs_set_str(FP_NVS_IMAGE_HASH, disp.image_hash);
    ESP_LOGI(TAG, "refreshed to %.23s...", disp.image_hash);
    return FP_POLL_OK_REFRESHED;
}
