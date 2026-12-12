/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host test of the self-test gate and of the lines the frame prints. The
 * golden lines are read from fixtures/selftest_lines.txt, the file the page
 * parser tests read too, so a drift between the firmware and the page fails
 * a test. The suite runs twice, once with the default profile and once with
 * the macros the second board's build takes from sdkconfig.h.
 * Run by tests/run_host_tests.sh. */
/* HOST_TEST_PROFILES: second */
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../main/selftest_format.h"

/* ------------------------------------------------------------- the gate */

static void the_first_start_is_boot_one_only(void)
{
    assert(!fp_selftest_first_start(0));
    assert(fp_selftest_first_start(1));
    assert(!fp_selftest_first_start(2));
    assert(!fp_selftest_first_start(3));
    assert(!fp_selftest_first_start(UINT32_MAX));
}

static void the_gate_runs_only_for_one_requested_and_not_done(void)
{
    const uint32_t counts[] = {0, 1, 2, UINT32_MAX};
    size_t i;
    int requested, done;
    for (i = 0; i < sizeof counts / sizeof counts[0]; i++) {
        for (requested = 0; requested <= 1; requested++) {
            for (done = 0; done <= 1; done++) {
                int want = counts[i] == 1 && requested && !done;
                assert(fp_selftest_should_run(counts[i], requested != 0,
                                              done != 0) == (want != 0));
            }
        }
    }
}

/* ------------------------------------------------------------ the lines */

static fp_selftest_result_t result(int wifi_ok, int n, int best, int bat_ok,
                                   int mv, int display)
{
    fp_selftest_result_t r;
    memset(&r, 0, sizeof r);
    r.wifi_ok = wifi_ok;
    r.wifi_n = n;
    r.wifi_best_dbm = best;
    r.battery_ok = bat_ok;
    r.battery_mv = mv;
    r.display = display;
    return r;
}

static void line_is(fp_selftest_check_t which, const fp_selftest_result_t *r,
                    const char *want)
{
    char out[FP_SELFTEST_LINE_MAX];
    size_t n = fp_selftest_line(out, sizeof out, which, r);
    assert(strcmp(out, want) == 0);
    assert(n == strlen(want));
}

static void every_line_has_its_exact_bytes(void)
{
    fp_selftest_result_t ok = result(1, 12, -48, 1, 4098, FP_SELFTEST_DISPLAY_OK);
    fp_selftest_result_t bad = result(0, 0, 0, 0, 3012,
                                      FP_SELFTEST_DISPLAY_FAIL_TIMEOUT);
    line_is(FP_SELFTEST_CHECK_START, NULL, "SKYPANE-SELFTEST v1 start\n");
    line_is(FP_SELFTEST_CHECK_WIFI, &ok,
            "SKYPANE-SELFTEST v1 wifi ok n=12 best=-48\n");
    line_is(FP_SELFTEST_CHECK_WIFI, &bad, "SKYPANE-SELFTEST v1 wifi fail n=0\n");
    line_is(FP_SELFTEST_CHECK_BATTERY, &ok,
            "SKYPANE-SELFTEST v1 battery ok mv=4098\n");
    line_is(FP_SELFTEST_CHECK_BATTERY, &bad,
            "SKYPANE-SELFTEST v1 battery fail mv=3012\n");
    line_is(FP_SELFTEST_CHECK_DISPLAY, &ok, "SKYPANE-SELFTEST v1 display ok\n");
    line_is(FP_SELFTEST_CHECK_DISPLAY, &bad,
            "SKYPANE-SELFTEST v1 display fail why=timeout\n");
    bad.display = FP_SELFTEST_DISPLAY_FAIL_INIT;
    line_is(FP_SELFTEST_CHECK_DISPLAY, &bad,
            "SKYPANE-SELFTEST v1 display fail why=init\n");
    bad.display = FP_SELFTEST_DISPLAY_FAIL_BUSY;
    line_is(FP_SELFTEST_CHECK_DISPLAY, &bad,
            "SKYPANE-SELFTEST v1 display fail why=busy\n");
    line_is(FP_SELFTEST_CHECK_END, NULL, "SKYPANE-SELFTEST v1 end\n");
}

static void the_block_is_five_lines_in_order(void)
{
    char out[FP_SELFTEST_BLOCK_MAX];
    fp_selftest_result_t ok = result(1, 12, -48, 1, 4098, FP_SELFTEST_DISPLAY_OK);
    const char *want =
        "SKYPANE-SELFTEST v1 start\n"
        "SKYPANE-SELFTEST v1 wifi ok n=12 best=-48\n"
        "SKYPANE-SELFTEST v1 battery ok mv=4098\n"
        "SKYPANE-SELFTEST v1 display ok\n"
        "SKYPANE-SELFTEST v1 end\n";
    size_t n = fp_selftest_block(out, sizeof out, &ok);
    assert(strcmp(out, want) == 0);
    assert(n == strlen(want));
}

static void numbers_are_clamped_into_their_ranges(void)
{
    fp_selftest_result_t r = result(1, 5000, 10, 0, 123456,
                                    FP_SELFTEST_DISPLAY_OK);
    line_is(FP_SELFTEST_CHECK_WIFI, &r,
            "SKYPANE-SELFTEST v1 wifi ok n=999 best=-1\n");
    line_is(FP_SELFTEST_CHECK_BATTERY, &r,
            "SKYPANE-SELFTEST v1 battery fail mv=99999\n");
    r.wifi_best_dbm = -500;
    line_is(FP_SELFTEST_CHECK_WIFI, &r,
            "SKYPANE-SELFTEST v1 wifi ok n=999 best=-127\n");
    r.wifi_n = -4;
    r.wifi_ok = 0;
    line_is(FP_SELFTEST_CHECK_WIFI, &r, "SKYPANE-SELFTEST v1 wifi fail n=0\n");
    r.battery_mv = -3;
    line_is(FP_SELFTEST_CHECK_BATTERY, &r,
            "SKYPANE-SELFTEST v1 battery fail mv=0\n");
}

static void an_unknown_voltage_prints_zero_and_never_passes(void)
{
    fp_selftest_result_t r = result(1, 1, -50, 1, 0, FP_SELFTEST_DISPLAY_OK);
    line_is(FP_SELFTEST_CHECK_BATTERY, &r,
            "SKYPANE-SELFTEST v1 battery fail mv=0\n");
}

static void a_buffer_too_small_gives_an_empty_string(void)
{
    fp_selftest_result_t ok = result(1, 12, -48, 1, 4098, FP_SELFTEST_DISPLAY_OK);
    const char *want = "SKYPANE-SELFTEST v1 wifi ok n=12 best=-48\n";
    char out[FP_SELFTEST_BLOCK_MAX];
    size_t need = strlen(want) + 1;
    size_t cap;
    memset(out, 'x', sizeof out);
    assert(fp_selftest_line(out, need - 1, FP_SELFTEST_CHECK_WIFI, &ok) == 0);
    assert(out[0] == '\0');
    memset(out, 'x', sizeof out);
    assert(fp_selftest_line(out, need, FP_SELFTEST_CHECK_WIFI, &ok) == need - 1);

    /* The block never leaves half of itself, whatever the room. */
    {
        char full[FP_SELFTEST_BLOCK_MAX];
        size_t total = fp_selftest_block(full, sizeof full, &ok);
        assert(total > 0);
        for (cap = 1; cap <= total; cap++) {
            memset(out, 'x', sizeof out);
            assert(fp_selftest_block(out, cap, &ok) == 0);
            assert(out[0] == '\0');
        }
        memset(out, 'x', sizeof out);
        assert(fp_selftest_block(out, total + 1, &ok) == total);
    }
    /* No room at all, and no buffer, write nothing and report nothing. */
    assert(fp_selftest_line(out, 0, FP_SELFTEST_CHECK_END, NULL) == 0);
    assert(fp_selftest_block(out, 0, &ok) == 0);
    assert(fp_selftest_line(NULL, 10, FP_SELFTEST_CHECK_END, NULL) == 0);
    assert(fp_selftest_block(NULL, 10, &ok) == 0);
    assert(fp_selftest_block(out, sizeof out, NULL) == 0);
    assert(out[0] == '\0');
}

static void the_display_has_two_outcomes_and_no_other_word(void)
{
    char out[FP_SELFTEST_BLOCK_MAX];
    int stray[] = {-1, 4, 5, 99, INT_MIN, INT_MAX};
    size_t i;
    for (i = 0; i < sizeof stray / sizeof stray[0]; i++) {
        fp_selftest_result_t r = result(1, 3, -50, 1, 4000, stray[i]);
        memset(out, 'x', sizeof out);
        assert(fp_selftest_line(out, sizeof out, FP_SELFTEST_CHECK_DISPLAY,
                                &r) == 0);
        assert(out[0] == '\0');
        memset(out, 'x', sizeof out);
        assert(fp_selftest_block(out, sizeof out, &r) == 0);
        assert(out[0] == '\0');
    }
}

static int in_closed_alphabet(const char *s)
{
    for (; *s; s++) {
        char c = *s;
        int ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                 (c >= '0' && c <= '9') || c == ' ' || c == '=' || c == '-' ||
                 c == '\n';
        if (!ok) {
            return 0;
        }
    }
    return 1;
}

static uint32_t rng_state = 12345u;
static uint32_t rng(void)
{
    rng_state = rng_state * 1664525u + 1013904223u;
    return rng_state;
}

static int pick(void)
{
    static const int extremes[] = {INT_MIN, INT_MAX, 0, -1, 1, 999, 1000,
                                   -127, -128, 99999, 100000};
    uint32_t r = rng();
    if (r % 3 == 0) {
        return extremes[(r >> 8) % (sizeof extremes / sizeof extremes[0])];
    }
    return (int)(rng() % 20001u) - 10000;
}

static void the_output_stays_in_the_closed_alphabet(void)
{
    int i;
    for (i = 0; i < 2000; i++) {
        char out[FP_SELFTEST_BLOCK_MAX];
        fp_selftest_result_t r = result(pick() & 1, pick(), pick(), pick() & 1,
                                        pick(), (int)(rng() % 7u) - 1);
        size_t n = fp_selftest_block(out, sizeof out, &r);
        assert(in_closed_alphabet(out));
        assert(n == strlen(out));
        assert(n <= FP_SELFTEST_BLOCK_MAX - 1);
        if (n > 0) {
            assert(out[n - 1] == '\n');
        }
    }
}

/* ------------------------------------------------------- the board sets */

static void each_board_has_its_own_numbers(void)
{
    assert(FP_SELFTEST_BOARD_EE02.battery_min_mv == 3300);
    assert(FP_SELFTEST_BOARD_EE02.battery_max_mv == 4350);
    assert(FP_SELFTEST_BOARD_EE02.battery_spread_limit_mv == 0);
    assert(FP_SELFTEST_BOARD_EE02.battery_min_samples == 20);
    assert(FP_SELFTEST_BOARD_EE02.display_timeout_ms == 3000);

    assert(FP_SELFTEST_BOARD_SECOND.battery_min_mv == 3300);
    assert(FP_SELFTEST_BOARD_SECOND.battery_max_mv == 4350);
    assert(FP_SELFTEST_BOARD_SECOND.battery_spread_limit_mv == 400);
    assert(FP_SELFTEST_BOARD_SECOND.battery_min_samples == 20);
    assert(FP_SELFTEST_BOARD_SECOND.display_timeout_ms == 3000);

    assert(FP_SELFTEST_BUSY_IDLE_LEVEL == 1);
}

static void the_selector_follows_the_build_profile(void)
{
#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
    assert(fp_selftest_board() == &FP_SELFTEST_BOARD_SECOND);
    printf("selftest_format: second profile selects the second board set\n");
#else
    assert(fp_selftest_board() == &FP_SELFTEST_BOARD_EE02);
    printf("selftest_format: default profile selects the EE02 set\n");
#endif
}

/* ------------------------------------------------------- the verdicts */

static void the_wifi_verdict_needs_one_network(void)
{
    assert(fp_selftest_wifi_verdict(1, -80));
    assert(fp_selftest_wifi_verdict(999, -40));
    assert(!fp_selftest_wifi_verdict(0, 0));
    assert(!fp_selftest_wifi_verdict(-1, -40));
    assert(!fp_selftest_wifi_verdict(INT_MIN, INT_MIN));
    assert(fp_selftest_wifi_verdict(INT_MAX, INT_MAX));
}

static void samples_give_a_mean_and_a_spread(void)
{
    int s[20];
    int mean = -1, spread = -1;
    int i;
    for (i = 0; i < 20; i++) {
        s[i] = 4100;
    }
    s[3] = 4000;
    s[7] = 4140;
    assert(fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_SECOND, s, 20, &mean,
                                       &spread));
    assert(mean == 4097);   /* (18 * 4100 + 4000 + 4140) / 20 */
    assert(spread == 140);

    /* Fewer readings than the board's minimum is unknown. */
    mean = spread = -1;
    assert(!fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_SECOND, s, 19, &mean,
                                        &spread));
    assert(mean == 0 && spread == 0);
    assert(!fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_EE02, s, 19, &mean,
                                        &spread));
    /* No samples, no buffer, a zero or a negative reading are unknown. */
    assert(!fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_EE02, s, 0, &mean,
                                        &spread));
    assert(!fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_EE02, NULL, 20, &mean,
                                        &spread));
    s[5] = 0;
    assert(!fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_EE02, s, 20, &mean,
                                        &spread));
    assert(mean == 0 && spread == 0);
    s[5] = -1;
    assert(!fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_EE02, s, 20, &mean,
                                        &spread));
    /* The outputs are optional. */
    s[5] = 4100;
    assert(fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_EE02, s, 20, NULL,
                                       NULL));
}

static void a_floating_input_fails_on_the_second_board(void)
{
    int s[20];
    int i, mean, spread;
    for (i = 0; i < 20; i++) {
        s[i] = 3300 + (i % 2) * 1200;   /* 3300 and 4500: a wide swing */
    }
    assert(!fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_SECOND, s, 20, &mean,
                                        &spread));
    assert(spread == 1200);
    assert(mean == 3900);
    /* The range alone, which is all the EE02 set looks at, accepts it. */
    assert(fp_selftest_battery_verdict(&FP_SELFTEST_BOARD_EE02, s, 20, &mean,
                                       &spread));
}

static void the_second_boards_battery_edges(void)
{
    const fp_selftest_board_t *b = &FP_SELFTEST_BOARD_SECOND;
    assert(!fp_selftest_battery_ok(b, 3299, 0));
    assert(fp_selftest_battery_ok(b, 3300, 0));
    assert(fp_selftest_battery_ok(b, 4350, 0));
    assert(!fp_selftest_battery_ok(b, 4351, 0));
    assert(fp_selftest_battery_ok(b, 4100, 400));
    assert(!fp_selftest_battery_ok(b, 4100, 401));
    assert(!fp_selftest_battery_ok(b, 4100, -1));
    assert(!fp_selftest_battery_ok(b, 0, 0));
    assert(!fp_selftest_battery_ok(b, -4100, 0));
    assert(!fp_selftest_battery_ok(b, INT_MAX, INT_MAX));
    assert(!fp_selftest_battery_ok(b, INT_MIN, INT_MIN));
}

static void the_ee02_battery_edges(void)
{
    const fp_selftest_board_t *b = &FP_SELFTEST_BOARD_EE02;
    assert(!fp_selftest_battery_ok(b, 3299, 0));
    assert(fp_selftest_battery_ok(b, 3300, 0));
    assert(fp_selftest_battery_ok(b, 4350, 0));
    assert(!fp_selftest_battery_ok(b, 4351, 0));
    /* A limit of zero ignores the spread entirely. */
    assert(fp_selftest_battery_ok(b, 4100, 0));
    assert(fp_selftest_battery_ok(b, 4100, 401));
    assert(fp_selftest_battery_ok(b, 4100, INT_MAX));
    assert(!fp_selftest_battery_ok(b, 0, 0));
    assert(!fp_selftest_battery_ok(b, INT_MAX, 0));
    assert(!fp_selftest_battery_ok(b, INT_MIN, 0));
}

static void display_edges(const fp_selftest_board_t *b, int timeout_ms)
{
    assert(fp_selftest_display_verdict(b, 0, 1, 244) == FP_SELFTEST_DISPLAY_OK);
    assert(fp_selftest_display_verdict(b, 0, 1, timeout_ms - 1) ==
           FP_SELFTEST_DISPLAY_OK);
    assert(fp_selftest_display_verdict(b, 0, 1, timeout_ms) ==
           FP_SELFTEST_DISPLAY_FAIL_TIMEOUT);
    assert(fp_selftest_display_verdict(b, 0, 1, timeout_ms + 1) ==
           FP_SELFTEST_DISPLAY_FAIL_TIMEOUT);
    assert(fp_selftest_display_verdict(b, 0, 0, 244) ==
           FP_SELFTEST_DISPLAY_FAIL_BUSY);
    assert(fp_selftest_display_verdict(b, 7, 1, 244) ==
           FP_SELFTEST_DISPLAY_FAIL_INIT);
    /* The order is fixed: a contact error, then the timeout, then busy. */
    assert(fp_selftest_display_verdict(b, 7, 0, timeout_ms + 5000) ==
           FP_SELFTEST_DISPLAY_FAIL_INIT);
    assert(fp_selftest_display_verdict(b, 7, 1, timeout_ms + 5000) ==
           FP_SELFTEST_DISPLAY_FAIL_INIT);
    assert(fp_selftest_display_verdict(b, 0, 0, timeout_ms + 5000) ==
           FP_SELFTEST_DISPLAY_FAIL_TIMEOUT);
    /* An elapsed time that cannot be established never passes. */
    assert(fp_selftest_display_verdict(b, 0, 1, -1) ==
           FP_SELFTEST_DISPLAY_FAIL_TIMEOUT);
    assert(fp_selftest_display_verdict(b, 0, 1, INT_MIN) ==
           FP_SELFTEST_DISPLAY_FAIL_TIMEOUT);
    assert(fp_selftest_display_verdict(b, INT_MIN, 0, INT_MAX) ==
           FP_SELFTEST_DISPLAY_FAIL_INIT);
    assert(fp_selftest_display_verdict(b, 0, 1, INT_MAX) ==
           FP_SELFTEST_DISPLAY_FAIL_TIMEOUT);
}

static void the_display_verdict_of_each_board(void)
{
    display_edges(&FP_SELFTEST_BOARD_EE02, 3000);
    display_edges(&FP_SELFTEST_BOARD_SECOND, 3000);
}

static void the_repeat_constants_are_shared(void)
{
    assert(FP_SELFTEST_REPEAT_INTERVAL_MS == 2000);
    assert(FP_SELFTEST_LINGER_MS == 12000);
}

static void evaluate_turns_readings_into_a_result(void)
{
    fp_selftest_input_t in;
    fp_selftest_result_t r;
    memset(&in, 0, sizeof in);
    in.wifi_n = 12;
    in.wifi_best_dbm = -48;
    in.battery_mean_mv = 4098;
    in.battery_spread_mv = 20;
    in.display_busy_idle = 1;
    in.display_ms = 244;
    r = fp_selftest_evaluate(&FP_SELFTEST_BOARD_SECOND, &in);
    assert(r.wifi_ok && r.wifi_n == 12 && r.wifi_best_dbm == -48);
    assert(r.battery_ok && r.battery_mv == 4098);
    assert(r.display == FP_SELFTEST_DISPLAY_OK);

    in.battery_spread_mv = 1200;
    r = fp_selftest_evaluate(&FP_SELFTEST_BOARD_SECOND, &in);
    assert(!r.battery_ok && r.battery_mv == 4098);
    r = fp_selftest_evaluate(&FP_SELFTEST_BOARD_EE02, &in);
    assert(r.battery_ok);

    /* No board, no input: every check fails and the block prints nothing
     * that could pass. */
    r = fp_selftest_evaluate(NULL, NULL);
    assert(!r.wifi_ok && !r.battery_ok);
    assert(r.display == FP_SELFTEST_DISPLAY_FAIL_INIT);
    assert(r.battery_mv == 0 && r.wifi_n == 0);
}

static void extreme_inputs_never_overflow_or_print_free_text(void)
{
    const int ex[] = {INT_MIN, INT_MIN + 1, -1, 0, 1, INT_MAX - 1, INT_MAX};
    size_t a, b, c;
    for (a = 0; a < sizeof ex / sizeof ex[0]; a++) {
        for (b = 0; b < sizeof ex / sizeof ex[0]; b++) {
            for (c = 0; c < sizeof ex / sizeof ex[0]; c++) {
                char out[FP_SELFTEST_BLOCK_MAX];
                fp_selftest_input_t in;
                fp_selftest_result_t r;
                int board;
                in.wifi_n = ex[a];
                in.wifi_best_dbm = ex[b];
                in.battery_mean_mv = ex[c];
                in.battery_spread_mv = ex[a];
                in.display_err = ex[b];
                in.display_busy_idle = ex[c];
                in.display_ms = ex[a];
                for (board = 0; board < 2; board++) {
                    size_t n;
                    r = fp_selftest_evaluate(board ? &FP_SELFTEST_BOARD_SECOND
                                                   : &FP_SELFTEST_BOARD_EE02,
                                             &in);
                    n = fp_selftest_block(out, sizeof out, &r);
                    assert(n > 0 && n == strlen(out));
                    assert(in_closed_alphabet(out));
                }
            }
        }
    }
}

/* -------------------------------------------------------- the fixture */

typedef struct {
    char name[64];
    char in[256];
    char expect[256];
    char lines[1024];
} fixture_case_t;

static const char *fixture_path(void)
{
    static char path[1024];
    const char *env = getenv("SELFTEST_FIXTURE");
    const char *slash;
    size_t dir;
    if (env != NULL && env[0] != '\0') {
        return env;
    }
    slash = strrchr(__FILE__, '/');
    dir = slash == NULL ? 0 : (size_t)(slash - __FILE__) + 1;
    assert(dir + sizeof "fixtures/selftest_lines.txt" < sizeof path);
    memcpy(path, __FILE__, dir);
    strcpy(path + dir, "fixtures/selftest_lines.txt");
    return path;
}

static int starts_with(const char *s, const char *prefix)
{
    return strncmp(s, prefix, strlen(prefix)) == 0;
}

static void copy_rest(char *dst, size_t cap, const char *src)
{
    size_t n = strcspn(src, "\r\n");
    assert(n < cap);
    memcpy(dst, src, n);
    dst[n] = '\0';
}

/* Value of "key=" inside a space-separated list, or NULL. */
static const char *field(const char *list, const char *key, char *buf,
                         size_t cap)
{
    size_t klen = strlen(key);
    const char *p = list;
    while (*p) {
        size_t n = strcspn(p, " ");
        if (n > klen && strncmp(p, key, klen) == 0 && p[klen] == '=') {
            assert(n - klen - 1 < cap);
            memcpy(buf, p + klen + 1, n - klen - 1);
            buf[n - klen - 1] = '\0';
            return buf;
        }
        p += n;
        while (*p == ' ') {
            p++;
        }
    }
    return NULL;
}

/* The result a reader of the expected verdict words would hold, with the
 * numbers taken from the case's own inputs. */
static fp_selftest_result_t result_from_case(const fixture_case_t *c)
{
    char b1[64], b2[64];
    fp_selftest_result_t r;
    int n = 0, best = 0, mv = 0;
    const char *v;
    memset(&r, 0, sizeof r);
    v = field(c->in, "wifi", b1, sizeof b1);
    assert(v != NULL);
    assert(sscanf(v, "%d,%d", &n, &best) == 2);
    r.wifi_n = n;
    r.wifi_best_dbm = best;
    v = field(c->expect, "wifi", b2, sizeof b2);
    assert(v != NULL);
    r.wifi_ok = strcmp(v, "ok") == 0;
    assert(r.wifi_ok || strcmp(v, "fail") == 0);
    v = field(c->in, "battery", b1, sizeof b1);
    assert(v != NULL);
    assert(sscanf(v, "%d,", &mv) == 1);
    r.battery_mv = mv;
    v = field(c->expect, "battery", b2, sizeof b2);
    assert(v != NULL);
    r.battery_ok = strcmp(v, "ok") == 0;
    assert(r.battery_ok || strcmp(v, "fail") == 0);
    v = field(c->expect, "display", b2, sizeof b2);
    assert(v != NULL);
    if (strcmp(v, "ok") == 0) {
        r.display = FP_SELFTEST_DISPLAY_OK;
    } else if (strcmp(v, "fail:init") == 0) {
        r.display = FP_SELFTEST_DISPLAY_FAIL_INIT;
    } else if (strcmp(v, "fail:timeout") == 0) {
        r.display = FP_SELFTEST_DISPLAY_FAIL_TIMEOUT;
    } else {
        assert(strcmp(v, "fail:busy") == 0);
        r.display = FP_SELFTEST_DISPLAY_FAIL_BUSY;
    }
    return r;
}

static void expect_words(const fp_selftest_result_t *r, char *out, size_t cap)
{
    const char *display = "ok";
    switch (r->display) {
    case FP_SELFTEST_DISPLAY_FAIL_INIT: display = "fail:init"; break;
    case FP_SELFTEST_DISPLAY_FAIL_TIMEOUT: display = "fail:timeout"; break;
    case FP_SELFTEST_DISPLAY_FAIL_BUSY: display = "fail:busy"; break;
    default: break;
    }
    assert((size_t)snprintf(out, cap, "wifi=%s battery=%s display=%s",
                            r->wifi_ok ? "ok" : "fail",
                            r->battery_ok ? "ok" : "fail", display) < cap);
}

static void same_lines(const fixture_case_t *c, const fp_selftest_result_t *r)
{
    char out[FP_SELFTEST_BLOCK_MAX];
    size_t n = fp_selftest_block(out, sizeof out, r);
    if (strcmp(out, c->lines) != 0) {
        fprintf(stderr, "fixture case %s differs\nwant:\n%sgot:\n%s", c->name,
                c->lines, out);
        abort();
    }
    assert(n == strlen(c->lines));
}

/* The inputs of a case, evaluated with the board set its header names. */
static fp_selftest_result_t evaluated(const fixture_case_t *c)
{
    char b1[64];
    fp_selftest_input_t in;
    const fp_selftest_board_t *board;
    const char *v;
    memset(&in, 0, sizeof in);
    v = field(c->in, "board", b1, sizeof b1);
    assert(v != NULL);
    if (strcmp(v, "ee02") == 0) {
        board = &FP_SELFTEST_BOARD_EE02;
    } else {
        assert(strcmp(v, "second") == 0);
        board = &FP_SELFTEST_BOARD_SECOND;
    }
    v = field(c->in, "wifi", b1, sizeof b1);
    assert(v != NULL);
    assert(sscanf(v, "%d,%d", &in.wifi_n, &in.wifi_best_dbm) == 2);
    v = field(c->in, "battery", b1, sizeof b1);
    assert(v != NULL);
    assert(sscanf(v, "%d,%d", &in.battery_mean_mv, &in.battery_spread_mv) == 2);
    v = field(c->in, "display", b1, sizeof b1);
    assert(v != NULL);
    assert(sscanf(v, "%d,%d,%d", &in.display_err, &in.display_busy_idle,
                  &in.display_ms) == 3);
    return fp_selftest_evaluate(board, &in);
}

static void check_case(const fixture_case_t *c)
{
    char words[128];
    fp_selftest_result_t hand = result_from_case(c);
    fp_selftest_result_t computed = evaluated(c);
    /* The lines follow from the verdict words the case lists, and the
     * verdicts the module computes from the readings are those words. */
    same_lines(c, &hand);
    same_lines(c, &computed);
    expect_words(&computed, words, sizeof words);
    if (strcmp(words, c->expect) != 0) {
        fprintf(stderr, "fixture case %s: expected \"%s\", computed \"%s\"\n",
                c->name, c->expect, words);
        abort();
    }
    assert(in_closed_alphabet(c->lines));
}

static int for_each_case(void (*visit)(const fixture_case_t *))
{
    FILE *f = fopen(fixture_path(), "r");
    fixture_case_t *c = calloc(1, sizeof *c);
    char line[512];
    int cases = 0, open_case = 0;
    assert(f != NULL && c != NULL);
    while (fgets(line, sizeof line, f) != NULL) {
        if (starts_with(line, "# case ")) {
            if (open_case) {
                visit(c);
            }
            memset(c, 0, sizeof *c);
            copy_rest(c->name, sizeof c->name, line + 7);
            open_case = 1;
            cases++;
        } else if (starts_with(line, "# in ")) {
            assert(open_case);
            copy_rest(c->in, sizeof c->in, line + 5);
        } else if (starts_with(line, "# expect ")) {
            assert(open_case);
            copy_rest(c->expect, sizeof c->expect, line + 9);
        } else if (starts_with(line, FP_SELFTEST_PREFIX)) {
            assert(open_case);
            assert(strlen(c->lines) + strlen(line) < sizeof c->lines);
            strcat(c->lines, line);
        }
    }
    if (open_case) {
        visit(c);
    }
    fclose(f);
    free(c);
    return cases;
}

static void the_golden_lines_are_what_the_firmware_prints(void)
{
    int cases = for_each_case(check_case);
    assert(cases >= 20);
    printf("selftest_format: %d golden cases\n", cases);
}

int main(void)
{
    the_first_start_is_boot_one_only();
    the_gate_runs_only_for_one_requested_and_not_done();
    every_line_has_its_exact_bytes();
    the_block_is_five_lines_in_order();
    numbers_are_clamped_into_their_ranges();
    an_unknown_voltage_prints_zero_and_never_passes();
    a_buffer_too_small_gives_an_empty_string();
    the_display_has_two_outcomes_and_no_other_word();
    the_output_stays_in_the_closed_alphabet();
    each_board_has_its_own_numbers();
    the_wifi_verdict_needs_one_network();
    samples_give_a_mean_and_a_spread();
    a_floating_input_fails_on_the_second_board();
    the_second_boards_battery_edges();
    the_ee02_battery_edges();
    the_display_verdict_of_each_board();
    the_repeat_constants_are_shared();
    evaluate_turns_readings_into_a_result();
    extreme_inputs_never_overflow_or_print_free_text();
    the_selector_follows_the_build_profile();
    the_golden_lines_are_what_the_firmware_prints();
    printf("test_selftest_format: all passed\n");
    return 0;
}
