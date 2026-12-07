/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The shared day switch of the energy levers.
 *
 * Each lever (compressed image, Wi-Fi channel hint, panel wait) checks its own
 * Kconfig switch first and, when that is on, asks this module whether it acts
 * on this wake. In the default "always" mode the answer is yes on every wake.
 * In the "interleaved" mode the levers act only on odd UTC days, so a global
 * before/after comparison can set ON days against OFF days of the same period.
 * An unset or stale clock never picks the ON arm: the levers then stay off,
 * which is today's behaviour. The analysis derives the same arm from the server
 * timestamp using the same rule, and both sides are tested against
 * tests/fixtures/lever_arm/arm-cases.txt. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef enum {
    FP_LEVER_ARM_ALWAYS = 0,
    FP_LEVER_ARM_INTERLEAVED = 1,
} fp_lever_arm_mode_t;

/* Pure decision: true iff the enabled levers act at unix_time (seconds) in
 * the given mode. Interleaved needs a valid clock (on or after
 * 2026-01-01T00:00:00Z) and an odd floor(unix_time / 86400). */
bool fp_lever_arm_acts(fp_lever_arm_mode_t mode, int64_t unix_time);

#if defined(ESP_PLATFORM)
/* Device accessor: maps the configured mode, reads the clock on its first call
 * of a wake and returns that same result for the rest of the wake, so the
 * levers of one wake never see different arms, even across midnight. Every
 * wake is a boot from deep sleep, so a static holds it for exactly one wake. */
bool fp_lever_arm_acts_this_wake(void);
#endif
