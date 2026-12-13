/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the stay-awake-on-USB decision: a frame with
 * no USB host sleeps exactly as planned, a frame on a computer waits
 * awake until its planned time, and a host that leaves mid-wait ends
 * the wait with the time that is left.
 *
 *   cc -Wall -Wextra -std=c11 main/usb_hold.c tests/test_usb_hold.c \
 *      -o /tmp/tuh && /tmp/tuh
 */
#include <assert.h>
#include <stdio.h>

#include "../main/usb_hold.h"

static void no_host_sleeps_the_planned_time(void)
{
    fp_usb_hold_step_t step = fp_usb_hold_step(false, 900, 0);
    assert(!step.keep_waiting);
    assert(step.sleep_s == 900);
}

static void host_keeps_the_frame_awake(void)
{
    fp_usb_hold_step_t step = fp_usb_hold_step(true, 900, 0);
    assert(step.keep_waiting);
    step = fp_usb_hold_step(true, 900, 899);
    assert(step.keep_waiting);
}

static void planned_time_over_ends_with_a_short_sleep(void)
{
    fp_usb_hold_step_t step = fp_usb_hold_step(true, 900, 900);
    assert(!step.keep_waiting);
    assert(step.sleep_s == FP_USB_HOLD_MIN_SLEEP_S);
    step = fp_usb_hold_step(true, 900, 5000);
    assert(!step.keep_waiting);
    assert(step.sleep_s == FP_USB_HOLD_MIN_SLEEP_S);
}

static void host_leaving_sleeps_what_is_left(void)
{
    fp_usb_hold_step_t step = fp_usb_hold_step(false, 900, 300);
    assert(!step.keep_waiting);
    assert(step.sleep_s == 600);
}

static void zero_plan_never_sleeps_zero(void)
{
    fp_usb_hold_step_t step = fp_usb_hold_step(false, 0, 0);
    assert(!step.keep_waiting);
    assert(step.sleep_s == FP_USB_HOLD_MIN_SLEEP_S);
    step = fp_usb_hold_step(true, 0, 0);
    assert(!step.keep_waiting);
}

int main(void)
{
    no_host_sleeps_the_planned_time();
    host_keeps_the_frame_awake();
    planned_time_over_ends_with_a_short_sleep();
    host_leaving_sleeps_what_is_left();
    zero_plan_never_sleeps_zero();
    printf("usb_hold: all tests passed\n");
    return 0;
}
