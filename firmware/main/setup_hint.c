/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_hint.h"

#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#include "setup_hint_mask_800x480.h"
#else
#include "setup_hint_mask.h"
#endif

_Static_assert(FP_SETUP_HINT_MASK_X + FP_SETUP_HINT_MASK_W <= FP_FAULT_SCREEN_WIDTH,
               "setup hint mask exceeds screen width");
_Static_assert(FP_SETUP_HINT_MASK_Y + FP_SETUP_HINT_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup hint mask exceeds screen height");

static const fp_hold_mask_t kHintMask = {
    .x = FP_SETUP_HINT_MASK_X,
    .y = FP_SETUP_HINT_MASK_Y,
    .w = FP_SETUP_HINT_MASK_W,
    .h = FP_SETUP_HINT_MASK_H,
    .stride = FP_SETUP_HINT_MASK_STRIDE,
    .bits = fp_setup_hint_mask_bits,
};

void fp_setup_hint_render(uint8_t *buf, fp_hold_screen_tick_fn tick)
{
    fp_hold_screen_render(buf, &kHintMask, tick);
}
