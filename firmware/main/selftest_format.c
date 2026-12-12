/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "selftest_format.h"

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
