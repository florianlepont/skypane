/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The fixed parts of the Wi-Fi setup screens, one ink mask each, in the
 * frame's companion language. The hint screen's Wi-Fi mark (ICON), giant
 * WI-FI title (TITLE) and line (HINT), and its picture of the frame's
 * back: its white (BACK) and black (BACK_INK) pixels and the red ring
 * round the keys (KEYS). The setup screen's mark (MARK), WI-FI title
 * (HEAD), fallback block, line under the QR code, refused title (BAND)
 * and line (RETRY), and a first setup's step bar, step label and title
 * (FIRST) with the bar's black segments to come (STEPS_INK). Masks
 * are generated together by firmware/tools/gen_fault_screen.py --setup-all
 * from server/plane/render/giant/setup_screen.py part_canvas(). Pure C11,
 * no ESP-IDF. */
#pragma once

#include <stdint.h>

#include "hold_screen.h"

typedef enum {
    FP_SETUP_LANG_FR = 0,
    FP_SETUP_LANG_EN = 1,
} fp_setup_lang_t;

typedef enum {
    FP_SETUP_PART_ICON = 0,
    FP_SETUP_PART_TITLE,
    FP_SETUP_PART_FALLBACK,
    FP_SETUP_PART_LINES,
    FP_SETUP_PART_BAND,
    FP_SETUP_PART_RETRY,
    FP_SETUP_PART_HINT,
    FP_SETUP_PART_BACK,
    FP_SETUP_PART_BACK_INK,
    FP_SETUP_PART_KEYS,
    FP_SETUP_PART_FIRST,
    FP_SETUP_PART_MARK,
    FP_SETUP_PART_HEAD,
    FP_SETUP_PART_STEPS_INK,
    FP_SETUP_PART_COUNT,
} fp_setup_part_t;

/* The mask of `part` in `lang` (any value but FP_SETUP_LANG_EN reads as
 * French, the language of a frame the server never answered). */
const fp_hold_mask_t *fp_setup_mask(fp_setup_part_t part, fp_setup_lang_t lang);

/* Sets White every pixel of buf (the packed panel format of hold_screen.h)
 * under a 1 bit of `mask`, moved down by dy pixels; pixels past the panel
 * are skipped. */
void fp_setup_mask_stamp(uint8_t *buf, const fp_hold_mask_t *mask, int dy);

/* The same in the panel colour `nibble` (0x0 Black, 0x1 White, 0x3 Red). */
void fp_setup_mask_stamp_ink(uint8_t *buf, const fp_hold_mask_t *mask, int dy,
                             uint8_t nibble);
