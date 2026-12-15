/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_hint.h"

void fp_setup_hint_render(uint8_t *buf, fp_setup_lang_t lang,
                          const fp_setup_window_t *window,
                          fp_hold_screen_tick_fn tick)
{
    fp_hold_screen_render(buf, fp_setup_mask(FP_SETUP_PART_ICON, lang), tick);
    fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_TITLE, lang), 0);
    fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_HINT, lang), 0);
    fp_setup_window_fit(buf, window);
}
