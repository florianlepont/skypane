/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The first-start self-test of a frame the preparation page has just
 * written: battery, Wi-Fi and display, checked once and printed on the USB
 * console. See selftest.c. */
#pragma once

#include <stdint.h>

/* Called once per wake, right after the boot counter is taken and the
 * battery is read, with the boot counter. Returns after one integer
 * compare unless the counter is 1; only then does it look further (the
 * request key, the done record) and, when the page asked for it and no
 * earlier run left its record, run the three checks, record the run and
 * print the block for a few seconds. The wake continues as before. */
void fp_selftest_run_if_first_start(uint32_t boot_count);
