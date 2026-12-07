/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "busy_wait_plan.h"

#include <stddef.h>

static fp_busy_action_t action(fp_busy_action_kind_t kind, uint32_t ms)
{
    fp_busy_action_t a = {kind, ms};
    return a;
}

/* Whether the 7.3" driver yields one tick when no slice is taken. */
static bool yields_a_tick(fp_busy_mechanism_t mechanism, bool levers_act,
                          fp_busy_driver_t driver, fp_busy_tickwait_t tickwait)
{
    if (driver != FP_BUSY_DRIVER_7IN3E) {
        return false;
    }
    switch (tickwait) {
    case FP_BUSY_TICKWAIT_SAFETY_FIX:
        return true;
    case FP_BUSY_TICKWAIT_IN_BUNDLE:
        return mechanism != FP_BUSY_MECH_POLL && levers_act;
    case FP_BUSY_TICKWAIT_DROPPED:
    default:
        return false;
    }
}

fp_busy_action_t fp_busy_wait_plan(fp_busy_mechanism_t mechanism,
                                   bool levers_act,
                                   fp_busy_driver_t driver,
                                   fp_busy_tickwait_t tickwait,
                                   uint32_t remaining_ms)
{
    bool sleeps = mechanism != FP_BUSY_MECH_POLL && levers_act;
    if (sleeps && remaining_ms >= FP_BUSY_SLICE_MIN_MS) {
        uint32_t ms = remaining_ms < FP_BUSY_SLICE_MAX_MS ? remaining_ms
                                                          : FP_BUSY_SLICE_MAX_MS;
        return action(mechanism == FP_BUSY_MECH_LIGHT_SLEEP
                          ? FP_BUSY_ACT_LIGHT_SLEEP_SLICE
                          : FP_BUSY_ACT_REDUCED_CLOCK_SLICE,
                      ms);
    }
    if (yields_a_tick(mechanism, levers_act, driver, tickwait)) {
        return action(FP_BUSY_ACT_YIELD_TICK, 0);
    }
    return action(FP_BUSY_ACT_NOTHING, 0);
}

uint32_t fp_busy_run_slice(const fp_busy_ops_t *ops, void *ctx, uint32_t cap_ms)
{
    if (ops == NULL || ops->busy_idle == NULL || ops->wait_tick == NULL ||
        ops->feed == NULL || cap_ms == 0 || ops->busy_idle(ctx)) {
        return 0;
    }
    uint32_t spent = 0;
    /* Each pass counts at least one millisecond against the bound, so a tick
     * that reports no time still ends at the cap. */
    for (uint32_t pass = 0; pass < cap_ms && spent < cap_ms; pass++) {
        ops->feed(ctx);
        spent += ops->wait_tick(ctx);
        if (ops->busy_idle(ctx)) {
            break;
        }
    }
    return spent;
}
