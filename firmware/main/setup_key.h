/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The keys that open Wi-Fi setup, any of the three under the enclosure's
 * A, B and C (FP_PIN_KEY0..2): armed as a deep-sleep wake source, active
 * low, and read at boot to tell a long hold (a setup session) from a
 * short press (an early poll). */
#pragma once

#include <stdbool.h>

/* Arms the keys as an EXT1 wake source with the RTC pull-up held through
 * deep sleep. Left unarmed while any key reads low (held, or a pin
 * pulled low by a fault), so a stuck key can never wake the frame in a
 * loop; the timer wake stays the way back. Call just before deep sleep. */
void fp_setup_key_arm(void);

/* True when this wake came from a key and one was still held when
 * CONFIG_SKYPANE_SETUP_KEY_HOLD_MS had passed since boot. Waits while
 * a key is held, at most that long, feeding the watchdog. False at
 * once for any other wake cause. */
bool fp_setup_key_held(void);
