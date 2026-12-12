/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "selftest_format.h"

#include <limits.h>
#include <stdio.h>

#if defined(__has_include)
#if __has_include("sdkconfig.h")
#include "sdkconfig.h"
#endif
#endif

const fp_selftest_board_t FP_SELFTEST_BOARD_EE02 = {
    .battery_min_mv = FP_SELFTEST_EE02_BATTERY_MIN_MV,
    .battery_max_mv = FP_SELFTEST_EE02_BATTERY_MAX_MV,
    .battery_spread_limit_mv = FP_SELFTEST_EE02_SPREAD_LIMIT_MV,
    .battery_min_samples = FP_SELFTEST_EE02_MIN_SAMPLES,
    .display_timeout_ms = FP_SELFTEST_EE02_DISPLAY_TIMEOUT_MS,
};

const fp_selftest_board_t FP_SELFTEST_BOARD_SECOND = {
    .battery_min_mv = FP_SELFTEST_SECOND_BATTERY_MIN_MV,
    .battery_max_mv = FP_SELFTEST_SECOND_BATTERY_MAX_MV,
    .battery_spread_limit_mv = FP_SELFTEST_SECOND_SPREAD_LIMIT_MV,
    .battery_min_samples = FP_SELFTEST_SECOND_MIN_SAMPLES,
    .display_timeout_ms = FP_SELFTEST_SECOND_DISPLAY_TIMEOUT_MS,
};

const fp_selftest_board_t *fp_selftest_board(void)
{
#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
    return &FP_SELFTEST_BOARD_SECOND;
#else
    return &FP_SELFTEST_BOARD_EE02;
#endif
}

bool fp_selftest_first_start(uint32_t boot_count)
{
    return boot_count == 1;
}

bool fp_selftest_should_run(uint32_t boot_count, bool requested, bool done)
{
    return fp_selftest_first_start(boot_count) && requested && !done;
}

static int clamp_int(int v, int lo, int hi)
{
    if (v < lo) {
        return lo;
    }
    return v > hi ? hi : v;
}

/* The printf-style formatting below only ever receives clamped integers and
 * the fixed words of this file. */
static int format_line(char *out, size_t cap, fp_selftest_check_t which,
                       const fp_selftest_result_t *r)
{
    switch (which) {
    case FP_SELFTEST_CHECK_START:
        return snprintf(out, cap, FP_SELFTEST_PREFIX " start\n");
    case FP_SELFTEST_CHECK_END:
        return snprintf(out, cap, FP_SELFTEST_PREFIX " end\n");
    case FP_SELFTEST_CHECK_WIFI: {
        int n;
        if (r == NULL) {
            return -1;
        }
        n = clamp_int(r->wifi_n, 0, 999);
        if (n == 0) {
            /* No network seen never passes, whatever the flag says. */
            return snprintf(out, cap, FP_SELFTEST_PREFIX " wifi fail n=0\n");
        }
        return snprintf(out, cap, FP_SELFTEST_PREFIX " wifi %s n=%d best=%d\n",
                        r->wifi_ok ? "ok" : "fail", n,
                        clamp_int(r->wifi_best_dbm, -127, -1));
    }
    case FP_SELFTEST_CHECK_BATTERY: {
        int mv;
        if (r == NULL) {
            return -1;
        }
        mv = clamp_int(r->battery_mv, 0, 99999);
        /* An unknown voltage never passes, whatever the flag says. */
        return snprintf(out, cap, FP_SELFTEST_PREFIX " battery %s mv=%d\n",
                        (r->battery_ok && mv > 0) ? "ok" : "fail", mv);
    }
    case FP_SELFTEST_CHECK_DISPLAY:
        if (r == NULL) {
            return -1;
        }
        switch (r->display) {
        case FP_SELFTEST_DISPLAY_OK:
            return snprintf(out, cap, FP_SELFTEST_PREFIX " display ok\n");
        case FP_SELFTEST_DISPLAY_FAIL_INIT:
            return snprintf(out, cap,
                            FP_SELFTEST_PREFIX " display fail why=init\n");
        case FP_SELFTEST_DISPLAY_FAIL_TIMEOUT:
            return snprintf(out, cap,
                            FP_SELFTEST_PREFIX " display fail why=timeout\n");
        case FP_SELFTEST_DISPLAY_FAIL_BUSY:
            return snprintf(out, cap,
                            FP_SELFTEST_PREFIX " display fail why=busy\n");
        default:
            return -1;
        }
    default:
        return -1;
    }
}

size_t fp_selftest_line(char *out, size_t cap, fp_selftest_check_t which,
                        const fp_selftest_result_t *r)
{
    int n;
    if (out == NULL || cap == 0) {
        return 0;
    }
    out[0] = '\0';
    n = format_line(out, cap, which, r);
    if (n <= 0 || (size_t)n >= cap) {
        out[0] = '\0';
        return 0;
    }
    return (size_t)n;
}

size_t fp_selftest_block(char *out, size_t cap, const fp_selftest_result_t *r)
{
    static const fp_selftest_check_t order[] = {
        FP_SELFTEST_CHECK_START, FP_SELFTEST_CHECK_WIFI,
        FP_SELFTEST_CHECK_BATTERY, FP_SELFTEST_CHECK_DISPLAY,
        FP_SELFTEST_CHECK_END,
    };
    size_t used = 0;
    size_t i;
    if (out == NULL || cap == 0) {
        return 0;
    }
    out[0] = '\0';
    if (r == NULL) {
        return 0;
    }
    for (i = 0; i < sizeof order / sizeof order[0]; i++) {
        size_t n = fp_selftest_line(out + used, cap - used, order[i], r);
        if (n == 0) {
            out[0] = '\0';
            return 0;
        }
        used += n;
    }
    return used;
}

bool fp_selftest_wifi_verdict(int network_count, int best_dbm)
{
    (void)best_dbm;
    return network_count >= 1;
}

bool fp_selftest_battery_ok(const fp_selftest_board_t *board, int mean_mv,
                            int spread_mv)
{
    if (board == NULL || mean_mv <= 0) {
        return false;
    }
    if (mean_mv < board->battery_min_mv || mean_mv > board->battery_max_mv) {
        return false;
    }
    if (board->battery_spread_limit_mv > 0 &&
        (spread_mv < 0 || spread_mv > board->battery_spread_limit_mv)) {
        return false;
    }
    return true;
}

bool fp_selftest_battery_verdict(const fp_selftest_board_t *board,
                                 const int *samples_mv, size_t count,
                                 int *mean_mv, int *spread_mv)
{
    int mean = 0;
    int spread = 0;
    bool ok = false;
    if (board != NULL && samples_mv != NULL && count > 0 &&
        count >= (size_t)board->battery_min_samples) {
        long long sum = 0;
        int lo = INT_MAX;
        int hi = INT_MIN;
        size_t i;
        for (i = 0; i < count; i++) {
            int v = samples_mv[i];
            if (v <= 0) {
                break;
            }
            sum += v;
            lo = v < lo ? v : lo;
            hi = v > hi ? v : hi;
        }
        if (i == count) {
            mean = (int)((sum + (long long)(count / 2)) / (long long)count);
            spread = hi - lo;
            ok = fp_selftest_battery_ok(board, mean, spread);
        }
    }
    if (mean_mv != NULL) {
        *mean_mv = mean;
    }
    if (spread_mv != NULL) {
        *spread_mv = spread;
    }
    return ok;
}

fp_selftest_display_t fp_selftest_display_verdict(
    const fp_selftest_board_t *board, int contact_err, int busy_idle,
    int elapsed_ms)
{
    if (contact_err != 0) {
        return FP_SELFTEST_DISPLAY_FAIL_INIT;
    }
    if (board == NULL || elapsed_ms < 0 ||
        elapsed_ms >= board->display_timeout_ms) {
        return FP_SELFTEST_DISPLAY_FAIL_TIMEOUT;
    }
    if (!busy_idle) {
        return FP_SELFTEST_DISPLAY_FAIL_BUSY;
    }
    return FP_SELFTEST_DISPLAY_OK;
}

fp_selftest_result_t fp_selftest_evaluate(const fp_selftest_board_t *board,
                                          const fp_selftest_input_t *in)
{
    fp_selftest_result_t r;
    r.wifi_ok = 0;
    r.wifi_n = 0;
    r.wifi_best_dbm = 0;
    r.battery_ok = 0;
    r.battery_mv = 0;
    r.display = FP_SELFTEST_DISPLAY_FAIL_INIT;
    if (board == NULL || in == NULL) {
        return r;
    }
    r.wifi_ok = fp_selftest_wifi_verdict(in->wifi_n, in->wifi_best_dbm);
    r.wifi_n = in->wifi_n;
    r.wifi_best_dbm = in->wifi_best_dbm;
    r.battery_ok = fp_selftest_battery_ok(board, in->battery_mean_mv,
                                          in->battery_spread_mv);
    r.battery_mv = in->battery_mean_mv;
    r.display = fp_selftest_display_verdict(board, in->display_err,
                                            in->display_busy_idle,
                                            in->display_ms);
    return r;
}
