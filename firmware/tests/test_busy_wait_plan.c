/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* HOST_TEST_PROFILES: second */
/* Host-side unit test for the panel-wait decisions and the reduced-clock slice
 * runner: which action each mechanism takes on which wake, how long a slice is,
 * the tick-wait rule of the 7.3" driver, and the runner's bound and
 * accounting. No ESP-IDF, no hardware.
 *
 *   cc -Wall -Wextra -std=c11 main/busy_wait_plan.c tests/test_busy_wait_plan.c \
 *      -o /tmp/tbw && /tmp/tbw
 */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#include "../main/busy_wait_plan.h"

/* The driver kind the profile under test builds in, so the second-profile run
 * checks the rules through the driver that profile actually ships. */
#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#define BOARD_DRIVER FP_BUSY_DRIVER_7IN3E
#else
#define BOARD_DRIVER FP_BUSY_DRIVER_13IN3E
#endif

#define ALL_REMAINING_MS 60000u

static fp_busy_action_t plan(fp_busy_mechanism_t m, bool acts,
                             fp_busy_driver_t d, fp_busy_tickwait_t t,
                             uint32_t remaining_ms)
{
    return fp_busy_wait_plan(m, acts, d, t, remaining_ms);
}

static void poll_does_nothing_whatever_the_day_switch_says(void)
{
    for (int acts = 0; acts <= 1; acts++) {
        for (int d = 0; d <= 1; d++) {
            for (int t = FP_BUSY_TICKWAIT_IN_BUNDLE;
                 t <= FP_BUSY_TICKWAIT_DROPPED; t++) {
                if (t == FP_BUSY_TICKWAIT_SAFETY_FIX && d == FP_BUSY_DRIVER_7IN3E) {
                    continue;
                }
                fp_busy_action_t a = plan(FP_BUSY_MECH_POLL, acts != 0,
                                          (fp_busy_driver_t)d,
                                          (fp_busy_tickwait_t)t, ALL_REMAINING_MS);
                assert(a.kind == FP_BUSY_ACT_NOTHING);
                assert(a.ms == 0);
            }
        }
    }
}

static void the_safety_fix_yields_even_on_poll_for_the_7in3_driver_only(void)
{
    fp_busy_action_t a = plan(FP_BUSY_MECH_POLL, false, FP_BUSY_DRIVER_7IN3E,
                              FP_BUSY_TICKWAIT_SAFETY_FIX, ALL_REMAINING_MS);
    assert(a.kind == FP_BUSY_ACT_YIELD_TICK);
    a = plan(FP_BUSY_MECH_POLL, true, FP_BUSY_DRIVER_7IN3E,
             FP_BUSY_TICKWAIT_SAFETY_FIX, ALL_REMAINING_MS);
    assert(a.kind == FP_BUSY_ACT_YIELD_TICK);
    a = plan(FP_BUSY_MECH_POLL, true, FP_BUSY_DRIVER_13IN3E,
             FP_BUSY_TICKWAIT_SAFETY_FIX, ALL_REMAINING_MS);
    assert(a.kind == FP_BUSY_ACT_NOTHING);
}

static void a_sleeping_mechanism_slices_when_the_levers_act(void)
{
    fp_busy_action_t a = plan(FP_BUSY_MECH_LIGHT_SLEEP, true, BOARD_DRIVER,
                              FP_BUSY_TICKWAIT_IN_BUNDLE, ALL_REMAINING_MS);
    assert(a.kind == FP_BUSY_ACT_LIGHT_SLEEP_SLICE);
    assert(a.ms == FP_BUSY_SLICE_MAX_MS);

    a = plan(FP_BUSY_MECH_REDUCED_CLOCK, true, BOARD_DRIVER,
             FP_BUSY_TICKWAIT_IN_BUNDLE, ALL_REMAINING_MS);
    assert(a.kind == FP_BUSY_ACT_REDUCED_CLOCK_SLICE);
    assert(a.ms == FP_BUSY_SLICE_MAX_MS);
}

static void the_slice_bound_is_the_light_sleep_slice_below_the_watchdog(void)
{
    assert(FP_BUSY_SLICE_MAX_MS == 20000u);
    assert(FP_BUSY_SLICE_MAX_MS < 60000u);
}

static void a_slice_never_exceeds_the_remaining_time(void)
{
    fp_busy_action_t a = plan(FP_BUSY_MECH_LIGHT_SLEEP, true, BOARD_DRIVER,
                              FP_BUSY_TICKWAIT_IN_BUNDLE, 3000);
    assert(a.kind == FP_BUSY_ACT_LIGHT_SLEEP_SLICE && a.ms == 3000);
    a = plan(FP_BUSY_MECH_REDUCED_CLOCK, true, BOARD_DRIVER,
             FP_BUSY_TICKWAIT_IN_BUNDLE, FP_BUSY_SLICE_MAX_MS);
    assert(a.kind == FP_BUSY_ACT_REDUCED_CLOCK_SLICE && a.ms == FP_BUSY_SLICE_MAX_MS);
    a = plan(FP_BUSY_MECH_REDUCED_CLOCK, true, BOARD_DRIVER,
             FP_BUSY_TICKWAIT_IN_BUNDLE, FP_BUSY_SLICE_MAX_MS + 1);
    assert(a.ms == FP_BUSY_SLICE_MAX_MS);
    a = plan(FP_BUSY_MECH_LIGHT_SLEEP, true, BOARD_DRIVER,
             FP_BUSY_TICKWAIT_IN_BUNDLE, FP_BUSY_SLICE_MIN_MS);
    assert(a.kind == FP_BUSY_ACT_LIGHT_SLEEP_SLICE && a.ms == FP_BUSY_SLICE_MIN_MS);
}

static void a_remaining_time_below_the_minimum_gives_no_slice(void)
{
    for (int m = FP_BUSY_MECH_LIGHT_SLEEP; m <= FP_BUSY_MECH_REDUCED_CLOCK; m++) {
        fp_busy_action_t a = plan((fp_busy_mechanism_t)m, true,
                                  FP_BUSY_DRIVER_13IN3E,
                                  FP_BUSY_TICKWAIT_IN_BUNDLE,
                                  FP_BUSY_SLICE_MIN_MS - 1);
        assert(a.kind == FP_BUSY_ACT_NOTHING);
        a = plan((fp_busy_mechanism_t)m, true, FP_BUSY_DRIVER_13IN3E,
                 FP_BUSY_TICKWAIT_IN_BUNDLE, 0);
        assert(a.kind == FP_BUSY_ACT_NOTHING);
        /* 7.3": the yield of the in-bundle rule replaces the missing slice. */
        a = plan((fp_busy_mechanism_t)m, true, FP_BUSY_DRIVER_7IN3E,
                 FP_BUSY_TICKWAIT_IN_BUNDLE, FP_BUSY_SLICE_MIN_MS - 1);
        assert(a.kind == FP_BUSY_ACT_YIELD_TICK);
    }
}

static void the_levers_not_acting_leaves_a_sleeping_mechanism_idle(void)
{
    for (int m = FP_BUSY_MECH_LIGHT_SLEEP; m <= FP_BUSY_MECH_REDUCED_CLOCK; m++) {
        fp_busy_action_t a = plan((fp_busy_mechanism_t)m, false,
                                  FP_BUSY_DRIVER_13IN3E,
                                  FP_BUSY_TICKWAIT_IN_BUNDLE, ALL_REMAINING_MS);
        assert(a.kind == FP_BUSY_ACT_NOTHING && a.ms == 0);
        a = plan((fp_busy_mechanism_t)m, false, FP_BUSY_DRIVER_7IN3E,
                 FP_BUSY_TICKWAIT_IN_BUNDLE, ALL_REMAINING_MS);
        assert(a.kind == FP_BUSY_ACT_NOTHING && a.ms == 0);
        a = plan((fp_busy_mechanism_t)m, false, FP_BUSY_DRIVER_7IN3E,
                 FP_BUSY_TICKWAIT_SAFETY_FIX, ALL_REMAINING_MS);
        assert(a.kind == FP_BUSY_ACT_YIELD_TICK);
        a = plan((fp_busy_mechanism_t)m, false, FP_BUSY_DRIVER_7IN3E,
                 FP_BUSY_TICKWAIT_DROPPED, ALL_REMAINING_MS);
        assert(a.kind == FP_BUSY_ACT_NOTHING);
    }
}

static void the_dropped_tick_wait_never_yields(void)
{
    for (int m = FP_BUSY_MECH_POLL; m <= FP_BUSY_MECH_REDUCED_CLOCK; m++) {
        for (int acts = 0; acts <= 1; acts++) {
            fp_busy_action_t a = plan((fp_busy_mechanism_t)m, acts != 0,
                                      FP_BUSY_DRIVER_7IN3E,
                                      FP_BUSY_TICKWAIT_DROPPED, 5);
            assert(a.kind == FP_BUSY_ACT_NOTHING);
        }
    }
}

static void the_13in3_driver_never_yields_from_this_module(void)
{
    for (int m = FP_BUSY_MECH_POLL; m <= FP_BUSY_MECH_REDUCED_CLOCK; m++) {
        for (int t = FP_BUSY_TICKWAIT_IN_BUNDLE; t <= FP_BUSY_TICKWAIT_DROPPED;
             t++) {
            for (int acts = 0; acts <= 1; acts++) {
                fp_busy_action_t a = plan((fp_busy_mechanism_t)m, acts != 0,
                                          FP_BUSY_DRIVER_13IN3E,
                                          (fp_busy_tickwait_t)t, 5);
                assert(a.kind != FP_BUSY_ACT_YIELD_TICK);
            }
        }
    }
}

static void the_in_bundle_yield_needs_a_sleeping_mechanism_and_the_levers(void)
{
    fp_busy_action_t a = plan(FP_BUSY_MECH_POLL, true, FP_BUSY_DRIVER_7IN3E,
                              FP_BUSY_TICKWAIT_IN_BUNDLE, 5);
    assert(a.kind == FP_BUSY_ACT_NOTHING);
    a = plan(FP_BUSY_MECH_LIGHT_SLEEP, true, FP_BUSY_DRIVER_7IN3E,
             FP_BUSY_TICKWAIT_IN_BUNDLE, 5);
    assert(a.kind == FP_BUSY_ACT_YIELD_TICK);
    a = plan(FP_BUSY_MECH_LIGHT_SLEEP, false, FP_BUSY_DRIVER_7IN3E,
             FP_BUSY_TICKWAIT_IN_BUNDLE, 5);
    assert(a.kind == FP_BUSY_ACT_NOTHING);
}

/* Fake operations: BUSY goes idle once busy_after_ticks ticks have passed
 * (a negative value: never). Every tick reports tick_ms milliseconds. */
typedef struct {
    int ticks;
    int feeds;
    int busy_after_ticks;
    uint32_t tick_ms;
    uint32_t reported_ms;
} fake_t;

static bool fake_idle(void *ctx)
{
    fake_t *f = ctx;
    return f->busy_after_ticks >= 0 && f->ticks >= f->busy_after_ticks;
}

static uint32_t fake_tick(void *ctx)
{
    fake_t *f = ctx;
    f->ticks++;
    f->reported_ms += f->tick_ms;
    return f->tick_ms;
}

static void fake_feed(void *ctx)
{
    ((fake_t *)ctx)->feeds++;
}

static const fp_busy_ops_t OPS = {fake_idle, fake_tick, fake_feed};

static void the_runner_returns_when_busy_goes_idle_and_feeds_each_tick(void)
{
    fake_t f = {0, 0, 7, 10, 0};
    uint32_t spent = fp_busy_run_slice(&OPS, &f, 20000);
    assert(f.ticks == 7);
    assert(spent == 70);
    assert(f.feeds == 7);
}

static void the_runner_stops_at_the_cap_and_never_passes_it_by_a_tick(void)
{
    fake_t f = {0, 0, -1, 10, 0};
    uint32_t spent = fp_busy_run_slice(&OPS, &f, 1000);
    assert(spent == 1000);
    assert(f.ticks == 100);
    assert(f.feeds == 100);

    fake_t g = {0, 0, -1, 10, 0};
    spent = fp_busy_run_slice(&OPS, &g, 995);
    assert(spent >= 995 && spent < 995 + 10);
    assert(g.ticks == 100);
}

static void a_zero_cap_or_an_idle_line_at_entry_returns_zero_without_waiting(void)
{
    fake_t f = {0, 0, -1, 10, 0};
    assert(fp_busy_run_slice(&OPS, &f, 0) == 0);
    assert(f.ticks == 0 && f.feeds == 0);

    fake_t g = {0, 0, 0, 10, 0};
    assert(fp_busy_run_slice(&OPS, &g, 20000) == 0);
    assert(g.ticks == 0 && g.feeds == 0);
}

static void the_returned_time_is_the_sum_the_tick_operation_reported(void)
{
    fake_t f = {0, 0, 13, 7, 0};
    uint32_t spent = fp_busy_run_slice(&OPS, &f, 20000);
    assert(spent == f.reported_ms);
    assert(spent == 13u * 7u);

    fake_t g = {0, 0, -1, 7, 0};
    spent = fp_busy_run_slice(&OPS, &g, 100);
    assert(spent == g.reported_ms);
}

static void a_tick_that_reports_no_time_still_ends_at_the_cap(void)
{
    fake_t f = {0, 0, -1, 0, 0};
    uint32_t spent = fp_busy_run_slice(&OPS, &f, 50);
    assert(spent == 0);
    assert(f.ticks <= 50);
}

static void the_runner_tolerates_missing_operations(void)
{
    fp_busy_ops_t none = {NULL, NULL, NULL};
    assert(fp_busy_run_slice(&none, NULL, 1000) == 0);
    assert(fp_busy_run_slice(NULL, NULL, 1000) == 0);
}

int main(void)
{
    poll_does_nothing_whatever_the_day_switch_says();
    the_safety_fix_yields_even_on_poll_for_the_7in3_driver_only();
    a_sleeping_mechanism_slices_when_the_levers_act();
    the_slice_bound_is_the_light_sleep_slice_below_the_watchdog();
    a_slice_never_exceeds_the_remaining_time();
    a_remaining_time_below_the_minimum_gives_no_slice();
    the_levers_not_acting_leaves_a_sleeping_mechanism_idle();
    the_dropped_tick_wait_never_yields();
    the_13in3_driver_never_yields_from_this_module();
    the_in_bundle_yield_needs_a_sleeping_mechanism_and_the_levers();
    the_runner_returns_when_busy_goes_idle_and_feeds_each_tick();
    the_runner_stops_at_the_cap_and_never_passes_it_by_a_tick();
    a_zero_cap_or_an_idle_line_at_entry_returns_zero_without_waiting();
    the_returned_time_is_the_sum_the_tick_operation_reported();
    a_tick_that_reports_no_time_still_ends_at_the_cap();
    the_runner_tolerates_missing_operations();
    printf("test_busy_wait_plan: all tests passed\n");
    return 0;
}
