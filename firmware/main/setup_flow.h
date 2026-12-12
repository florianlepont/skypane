/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The setup gate's state across wakes (setup_gate.h): kept in RTC memory
 * between wakes and written to NVS (FP_NVS_SETUP_AUTO) only when a
 * counter or the last window changes, so an ordinary healthy wake writes
 * nothing. The timer sleep since the last window lives in RTC memory
 * only: losing it with power only makes the next automatic window later. */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "setup_gate.h"

/* Loads the state (RTC copy, else NVS) and, on a timer wake, adds the
 * sleep the previous wake planned. Call once NVS is ready. */
void fp_setup_flow_boot(bool timer_wake);

/* Applies this wake's event and says whether a window opens; persists
 * the state when it changed. */
fp_setup_open_t fp_setup_flow_decide(fp_setup_event_t ev);

/* Records the sleep about to start, for the next wake's
 * fp_setup_flow_boot(). Call from the single deep-sleep exit. */
void fp_setup_flow_before_sleep(uint32_t sleep_s);
