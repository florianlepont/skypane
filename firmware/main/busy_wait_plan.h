/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Pure decisions for how the processor waits while the panel draws, and the
 * loop the reduced-clock mechanism runs. No ESP-IDF include, so every rule
 * here is host-tested (tests/test_busy_wait_plan.c); panel_wait.c performs
 * the chosen action on the device.
 *
 * Three mechanisms exist and are chosen at compile time: poll (the driver's
 * own delay, today's behaviour), light sleep woken by the panel's BUSY line,
 * and a reduced CPU clock. A sleeping mechanism acts only on the wakes where
 * the shared day switch (lever_arm.h) lets the levers act; this module takes
 * that answer as a flag and does not decide it.
 *
 * The 7.3" driver also has a tick wait: its own loop spins in a ROM delay, so
 * the idle task never runs during a refresh. The tick-wait policy says on
 * which wakes the helper yields one RTOS tick there. The 13.3" driver's own
 * 10 ms delay already blocks, so this module never yields for it. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "wake_guard.h"

typedef enum {
    FP_BUSY_MECH_POLL = 0,
    FP_BUSY_MECH_LIGHT_SLEEP = 1,
    FP_BUSY_MECH_REDUCED_CLOCK = 2,
} fp_busy_mechanism_t;

typedef enum {
    FP_BUSY_DRIVER_13IN3E = 0,
    FP_BUSY_DRIVER_7IN3E = 1,
} fp_busy_driver_t;

typedef enum {
    /* Yield on the wakes the levers act on, with a sleeping mechanism. */
    FP_BUSY_TICKWAIT_IN_BUNDLE = 0,
    /* Yield whenever no slice is taken, on every wake. */
    FP_BUSY_TICKWAIT_SAFETY_FIX = 1,
    /* Never yield. */
    FP_BUSY_TICKWAIT_DROPPED = 2,
} fp_busy_tickwait_t;

typedef enum {
    FP_BUSY_ACT_NOTHING = 0,
    FP_BUSY_ACT_YIELD_TICK = 1,
    FP_BUSY_ACT_LIGHT_SLEEP_SLICE = 2,
    FP_BUSY_ACT_REDUCED_CLOCK_SLICE = 3,
} fp_busy_action_kind_t;

typedef struct {
    fp_busy_action_kind_t kind;
    uint32_t ms; /* slice length for the two slice kinds, else 0 */
} fp_busy_action_t;

/* Longest slice: the light-sleep slice of wake_guard.h, so a slice always
 * ends well inside the task watchdog's timeout. */
#define FP_BUSY_SLICE_MAX_MS (FP_WAKE_LIGHT_SLEEP_SLICE_S * 1000u)

/* Shortest slice worth taking: below this the cost of entering and leaving
 * light sleep, or of two clock changes, is more than the wait itself. */
#define FP_BUSY_SLICE_MIN_MS 100u

/* The action for one pass of a driver's wait loop. remaining_ms is the time
 * left before the driver's own busy timeout. */
fp_busy_action_t fp_busy_wait_plan(fp_busy_mechanism_t mechanism,
                                   bool levers_act,
                                   fp_busy_driver_t driver,
                                   fp_busy_tickwait_t tickwait,
                                   uint32_t remaining_ms);

/* Operations the slice runner needs; the device supplies real ones, the host
 * tests supply fakes. */
typedef struct {
    bool (*busy_idle)(void *ctx);   /* true once the panel's BUSY line is idle */
    uint32_t (*wait_tick)(void *ctx); /* waits one tick, returns milliseconds spent */
    void (*feed)(void *ctx);        /* feeds the task watchdog */
} fp_busy_ops_t;

/* Waits in single ticks until BUSY is idle or cap_ms has been spent, feeding
 * the watchdog before every tick. Returns the milliseconds the tick operation
 * reported, so a caller's waited counter stays truthful. Returns 0 at once for
 * a zero cap, an already idle line or missing operations. The total passes the
 * cap by less than one tick; a tick that reports no time cannot loop forever
 * because the number of ticks is bounded by the cap as well. */
uint32_t fp_busy_run_slice(const fp_busy_ops_t *ops, void *ctx, uint32_t cap_ms);
