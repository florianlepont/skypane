/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The stay-awake-on-USB decision. Deep sleep powers down the USB
 * Serial/JTAG peripheral, so a frame that sleeps a second after RESET
 * drops its serial port before a computer can flash or read it. While
 * a USB host is attached (the host sends a start-of-frame packet every
 * millisecond; a charger or power bank never does), app_main.c's sleep
 * exit waits awake instead, and this decides, once per check, whether
 * to keep waiting and how long the deep sleep that ends the wait lasts.
 * Pure, no ESP-IDF: the caller reads the connection state and the
 * clock. A frame on battery, or on a charger, takes the normal path
 * unchanged: not connected on the first check means sleep planned_s. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Shortest deep sleep that ends a wait. Never 0: a zero-second timer
 * would not give the next wake a real deep-sleep boot. One second is
 * enough for the wake after it to boot as an ordinary timer wake. */
#define FP_USB_HOLD_MIN_SLEEP_S 1u

typedef struct {
    bool keep_waiting; /* true: stay awake and check again later */
    uint32_t sleep_s;  /* when keep_waiting is false: deep sleep this long */
} fp_usb_hold_step_t;

/* One check of the wait. host_connected is the USB host state now,
 * planned_s the sleep the wake decided on, waited_s the whole seconds
 * already spent awake waiting. While the host stays and the planned
 * time has not run out, keep waiting: the frame then still wakes on its
 * schedule, through a short deep sleep, so it keeps refreshing while
 * plugged into a computer. Once the host goes, sleep what is left of
 * planned_s, so the total stays what the wake planned (at least
 * FP_USB_HOLD_MIN_SLEEP_S). */
fp_usb_hold_step_t fp_usb_hold_step(bool host_connected, uint32_t planned_s,
                                    uint32_t waited_s);
