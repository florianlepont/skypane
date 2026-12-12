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

static void check_case(const fixture_case_t *c)
{
    char out[FP_SELFTEST_BLOCK_MAX];
    fp_selftest_result_t r = result_from_case(c);
    size_t n = fp_selftest_block(out, sizeof out, &r);
    if (strcmp(out, c->lines) != 0) {
        fprintf(stderr, "fixture case %s differs\nwant:\n%sgot:\n%s", c->name,
                c->lines, out);
        abort();
    }
    assert(n == strlen(c->lines));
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
    assert(cases >= 9);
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
    the_selector_follows_the_build_profile();
    the_golden_lines_are_what_the_firmware_prints();
    printf("test_selftest_format: all passed\n");
    return 0;
}
