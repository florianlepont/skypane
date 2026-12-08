/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* How the processor waits while the panel draws. Each panel driver calls
 * fp_panel_wait_step() once per pass of its busy-wait loop, before its own
 * delay. With the default choice (poll) the call does nothing and the driver
 * waits exactly as it always did. With light sleep or the reduced clock, on the
 * wakes the shared day switch allows, it spends a slice of the wait cheaply.
 * The decisions are pure and host-tested in busy_wait_plan.c; this module
 * performs them. */
#pragma once
#include <stdint.h>

#include "busy_wait_plan.h"

/* One pass of a driver's busy-wait loop. busy_pin is the panel's BUSY line
 * (low while the panel draws), remaining_ms the time left before the driver's
 * own busy timeout. Returns the milliseconds spent here, so the driver can
 * add them to its own waited counter; 0 when nothing was done. The driver's
 * own delay and timeout stay in force after the call. */
int32_t fp_panel_wait_step(int busy_pin, int32_t remaining_ms,
                           fp_busy_driver_t driver);

/* Busy waits that reached their driver's timeout since the last delivered
 * X-Diag report (RTC memory, lost on power-on). */
uint32_t fp_panel_wait_timeouts(void);

/* Called once a report carrying the count was delivered. */
void fp_panel_wait_timeouts_clear(void);
