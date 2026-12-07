/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "lever_arm.h"

/* 2026-01-01T00:00:00Z: a clock earlier than this was never set (or was lost
 * with power), so it must not choose an arm. Stricter than the sync check in
 * wifi.c on purpose. */
#define LEVER_ARM_CLOCK_VALID_FROM 1767225600LL
#define LEVER_ARM_SECONDS_PER_DAY  86400LL

bool fp_lever_arm_acts(fp_lever_arm_mode_t mode, int64_t unix_time)
{
    if (mode != FP_LEVER_ARM_INTERLEAVED) {
        return true;
    }
    if (unix_time < LEVER_ARM_CLOCK_VALID_FROM) {
        return false;
    }
    return ((unix_time / LEVER_ARM_SECONDS_PER_DAY) % 2) == 1;
}
