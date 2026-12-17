/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_masks.h"

#include <stddef.h>

#include "fault_screen.h" /* FP_FAULT_SCREEN_WIDTH/HEIGHT */

#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#include "setup_icon_mask_800x480.h"
#include "setup_title_mask_800x480.h"
#include "setup_fallback_fr_mask_800x480.h"
#include "setup_fallback_en_mask_800x480.h"
#include "setup_lines_fr_mask_800x480.h"
#include "setup_lines_en_mask_800x480.h"
#include "setup_band_fr_mask_800x480.h"
#include "setup_band_en_mask_800x480.h"
#include "setup_retry_fr_mask_800x480.h"
#include "setup_retry_en_mask_800x480.h"
#include "setup_hint_fr_mask_800x480.h"
#include "setup_hint_en_mask_800x480.h"
#include "setup_back_mask_800x480.h"
#include "setup_back_ink_mask_800x480.h"
#include "setup_keys_mask_800x480.h"
#include "setup_first_fr_mask_800x480.h"
#include "setup_first_en_mask_800x480.h"
#include "setup_mark_mask_800x480.h"
#include "setup_head_mask_800x480.h"
#include "setup_steps_ink_mask_800x480.h"
#else
#include "setup_icon_mask.h"
#include "setup_title_mask.h"
#include "setup_fallback_fr_mask.h"
#include "setup_fallback_en_mask.h"
#include "setup_lines_fr_mask.h"
#include "setup_lines_en_mask.h"
#include "setup_band_fr_mask.h"
#include "setup_band_en_mask.h"
#include "setup_retry_fr_mask.h"
#include "setup_retry_en_mask.h"
#include "setup_hint_fr_mask.h"
#include "setup_hint_en_mask.h"
#include "setup_back_mask.h"
#include "setup_back_ink_mask.h"
#include "setup_keys_mask.h"
#include "setup_first_fr_mask.h"
#include "setup_first_en_mask.h"
#include "setup_mark_mask.h"
#include "setup_head_mask.h"
#include "setup_steps_ink_mask.h"
#endif

static const fp_hold_mask_t k_icon = {
    .x = FP_SETUP_ICON_MASK_X, .y = FP_SETUP_ICON_MASK_Y,
    .w = FP_SETUP_ICON_MASK_W, .h = FP_SETUP_ICON_MASK_H,
    .stride = FP_SETUP_ICON_MASK_STRIDE, .bits = fp_setup_icon_mask_bits,
};
_Static_assert(FP_SETUP_ICON_MASK_X + FP_SETUP_ICON_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_ICON_MASK_Y + FP_SETUP_ICON_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup icon mask exceeds the screen");

static const fp_hold_mask_t k_title = {
    .x = FP_SETUP_TITLE_MASK_X, .y = FP_SETUP_TITLE_MASK_Y,
    .w = FP_SETUP_TITLE_MASK_W, .h = FP_SETUP_TITLE_MASK_H,
    .stride = FP_SETUP_TITLE_MASK_STRIDE, .bits = fp_setup_title_mask_bits,
};
_Static_assert(FP_SETUP_TITLE_MASK_X + FP_SETUP_TITLE_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_TITLE_MASK_Y + FP_SETUP_TITLE_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup title mask exceeds the screen");

static const fp_hold_mask_t k_fallback_fr = {
    .x = FP_SETUP_FALLBACK_FR_MASK_X, .y = FP_SETUP_FALLBACK_FR_MASK_Y,
    .w = FP_SETUP_FALLBACK_FR_MASK_W, .h = FP_SETUP_FALLBACK_FR_MASK_H,
    .stride = FP_SETUP_FALLBACK_FR_MASK_STRIDE, .bits = fp_setup_fallback_fr_mask_bits,
};
_Static_assert(FP_SETUP_FALLBACK_FR_MASK_X + FP_SETUP_FALLBACK_FR_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_FALLBACK_FR_MASK_Y + FP_SETUP_FALLBACK_FR_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup fallback_fr mask exceeds the screen");

static const fp_hold_mask_t k_fallback_en = {
    .x = FP_SETUP_FALLBACK_EN_MASK_X, .y = FP_SETUP_FALLBACK_EN_MASK_Y,
    .w = FP_SETUP_FALLBACK_EN_MASK_W, .h = FP_SETUP_FALLBACK_EN_MASK_H,
    .stride = FP_SETUP_FALLBACK_EN_MASK_STRIDE, .bits = fp_setup_fallback_en_mask_bits,
};
_Static_assert(FP_SETUP_FALLBACK_EN_MASK_X + FP_SETUP_FALLBACK_EN_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_FALLBACK_EN_MASK_Y + FP_SETUP_FALLBACK_EN_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup fallback_en mask exceeds the screen");

static const fp_hold_mask_t k_lines_fr = {
    .x = FP_SETUP_LINES_FR_MASK_X, .y = FP_SETUP_LINES_FR_MASK_Y,
    .w = FP_SETUP_LINES_FR_MASK_W, .h = FP_SETUP_LINES_FR_MASK_H,
    .stride = FP_SETUP_LINES_FR_MASK_STRIDE, .bits = fp_setup_lines_fr_mask_bits,
};
_Static_assert(FP_SETUP_LINES_FR_MASK_X + FP_SETUP_LINES_FR_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_LINES_FR_MASK_Y + FP_SETUP_LINES_FR_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup lines_fr mask exceeds the screen");

static const fp_hold_mask_t k_lines_en = {
    .x = FP_SETUP_LINES_EN_MASK_X, .y = FP_SETUP_LINES_EN_MASK_Y,
    .w = FP_SETUP_LINES_EN_MASK_W, .h = FP_SETUP_LINES_EN_MASK_H,
    .stride = FP_SETUP_LINES_EN_MASK_STRIDE, .bits = fp_setup_lines_en_mask_bits,
};
_Static_assert(FP_SETUP_LINES_EN_MASK_X + FP_SETUP_LINES_EN_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_LINES_EN_MASK_Y + FP_SETUP_LINES_EN_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup lines_en mask exceeds the screen");

static const fp_hold_mask_t k_band_fr = {
    .x = FP_SETUP_BAND_FR_MASK_X, .y = FP_SETUP_BAND_FR_MASK_Y,
    .w = FP_SETUP_BAND_FR_MASK_W, .h = FP_SETUP_BAND_FR_MASK_H,
    .stride = FP_SETUP_BAND_FR_MASK_STRIDE, .bits = fp_setup_band_fr_mask_bits,
};
_Static_assert(FP_SETUP_BAND_FR_MASK_X + FP_SETUP_BAND_FR_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_BAND_FR_MASK_Y + FP_SETUP_BAND_FR_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup band_fr mask exceeds the screen");

static const fp_hold_mask_t k_band_en = {
    .x = FP_SETUP_BAND_EN_MASK_X, .y = FP_SETUP_BAND_EN_MASK_Y,
    .w = FP_SETUP_BAND_EN_MASK_W, .h = FP_SETUP_BAND_EN_MASK_H,
    .stride = FP_SETUP_BAND_EN_MASK_STRIDE, .bits = fp_setup_band_en_mask_bits,
};
_Static_assert(FP_SETUP_BAND_EN_MASK_X + FP_SETUP_BAND_EN_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_BAND_EN_MASK_Y + FP_SETUP_BAND_EN_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup band_en mask exceeds the screen");

static const fp_hold_mask_t k_retry_fr = {
    .x = FP_SETUP_RETRY_FR_MASK_X, .y = FP_SETUP_RETRY_FR_MASK_Y,
    .w = FP_SETUP_RETRY_FR_MASK_W, .h = FP_SETUP_RETRY_FR_MASK_H,
    .stride = FP_SETUP_RETRY_FR_MASK_STRIDE, .bits = fp_setup_retry_fr_mask_bits,
};
_Static_assert(FP_SETUP_RETRY_FR_MASK_X + FP_SETUP_RETRY_FR_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_RETRY_FR_MASK_Y + FP_SETUP_RETRY_FR_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup retry_fr mask exceeds the screen");

static const fp_hold_mask_t k_retry_en = {
    .x = FP_SETUP_RETRY_EN_MASK_X, .y = FP_SETUP_RETRY_EN_MASK_Y,
    .w = FP_SETUP_RETRY_EN_MASK_W, .h = FP_SETUP_RETRY_EN_MASK_H,
    .stride = FP_SETUP_RETRY_EN_MASK_STRIDE, .bits = fp_setup_retry_en_mask_bits,
};
_Static_assert(FP_SETUP_RETRY_EN_MASK_X + FP_SETUP_RETRY_EN_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_RETRY_EN_MASK_Y + FP_SETUP_RETRY_EN_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup retry_en mask exceeds the screen");

static const fp_hold_mask_t k_hint_fr = {
    .x = FP_SETUP_HINT_FR_MASK_X, .y = FP_SETUP_HINT_FR_MASK_Y,
    .w = FP_SETUP_HINT_FR_MASK_W, .h = FP_SETUP_HINT_FR_MASK_H,
    .stride = FP_SETUP_HINT_FR_MASK_STRIDE, .bits = fp_setup_hint_fr_mask_bits,
};
_Static_assert(FP_SETUP_HINT_FR_MASK_X + FP_SETUP_HINT_FR_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_HINT_FR_MASK_Y + FP_SETUP_HINT_FR_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup hint_fr mask exceeds the screen");

static const fp_hold_mask_t k_hint_en = {
    .x = FP_SETUP_HINT_EN_MASK_X, .y = FP_SETUP_HINT_EN_MASK_Y,
    .w = FP_SETUP_HINT_EN_MASK_W, .h = FP_SETUP_HINT_EN_MASK_H,
    .stride = FP_SETUP_HINT_EN_MASK_STRIDE, .bits = fp_setup_hint_en_mask_bits,
};
_Static_assert(FP_SETUP_HINT_EN_MASK_X + FP_SETUP_HINT_EN_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_HINT_EN_MASK_Y + FP_SETUP_HINT_EN_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup hint_en mask exceeds the screen");

static const fp_hold_mask_t k_back = {
    .x = FP_SETUP_BACK_MASK_X, .y = FP_SETUP_BACK_MASK_Y,
    .w = FP_SETUP_BACK_MASK_W, .h = FP_SETUP_BACK_MASK_H,
    .stride = FP_SETUP_BACK_MASK_STRIDE, .bits = fp_setup_back_mask_bits,
};
_Static_assert(FP_SETUP_BACK_MASK_X + FP_SETUP_BACK_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_BACK_MASK_Y + FP_SETUP_BACK_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup back mask exceeds the screen");

static const fp_hold_mask_t k_back_ink = {
    .x = FP_SETUP_BACK_INK_MASK_X, .y = FP_SETUP_BACK_INK_MASK_Y,
    .w = FP_SETUP_BACK_INK_MASK_W, .h = FP_SETUP_BACK_INK_MASK_H,
    .stride = FP_SETUP_BACK_INK_MASK_STRIDE, .bits = fp_setup_back_ink_mask_bits,
};
_Static_assert(FP_SETUP_BACK_INK_MASK_X + FP_SETUP_BACK_INK_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_BACK_INK_MASK_Y + FP_SETUP_BACK_INK_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup back_ink mask exceeds the screen");

static const fp_hold_mask_t k_keys = {
    .x = FP_SETUP_KEYS_MASK_X, .y = FP_SETUP_KEYS_MASK_Y,
    .w = FP_SETUP_KEYS_MASK_W, .h = FP_SETUP_KEYS_MASK_H,
    .stride = FP_SETUP_KEYS_MASK_STRIDE, .bits = fp_setup_keys_mask_bits,
};
_Static_assert(FP_SETUP_KEYS_MASK_X + FP_SETUP_KEYS_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_KEYS_MASK_Y + FP_SETUP_KEYS_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup keys mask exceeds the screen");

static const fp_hold_mask_t k_first_fr = {
    .x = FP_SETUP_FIRST_FR_MASK_X, .y = FP_SETUP_FIRST_FR_MASK_Y,
    .w = FP_SETUP_FIRST_FR_MASK_W, .h = FP_SETUP_FIRST_FR_MASK_H,
    .stride = FP_SETUP_FIRST_FR_MASK_STRIDE, .bits = fp_setup_first_fr_mask_bits,
};
_Static_assert(FP_SETUP_FIRST_FR_MASK_X + FP_SETUP_FIRST_FR_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_FIRST_FR_MASK_Y + FP_SETUP_FIRST_FR_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup first_fr mask exceeds the screen");

static const fp_hold_mask_t k_first_en = {
    .x = FP_SETUP_FIRST_EN_MASK_X, .y = FP_SETUP_FIRST_EN_MASK_Y,
    .w = FP_SETUP_FIRST_EN_MASK_W, .h = FP_SETUP_FIRST_EN_MASK_H,
    .stride = FP_SETUP_FIRST_EN_MASK_STRIDE, .bits = fp_setup_first_en_mask_bits,
};
_Static_assert(FP_SETUP_FIRST_EN_MASK_X + FP_SETUP_FIRST_EN_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_FIRST_EN_MASK_Y + FP_SETUP_FIRST_EN_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup first_en mask exceeds the screen");

static const fp_hold_mask_t k_mark = {
    .x = FP_SETUP_MARK_MASK_X, .y = FP_SETUP_MARK_MASK_Y,
    .w = FP_SETUP_MARK_MASK_W, .h = FP_SETUP_MARK_MASK_H,
    .stride = FP_SETUP_MARK_MASK_STRIDE, .bits = fp_setup_mark_mask_bits,
};
_Static_assert(FP_SETUP_MARK_MASK_X + FP_SETUP_MARK_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_MARK_MASK_Y + FP_SETUP_MARK_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup mark mask exceeds the screen");

static const fp_hold_mask_t k_head = {
    .x = FP_SETUP_HEAD_MASK_X, .y = FP_SETUP_HEAD_MASK_Y,
    .w = FP_SETUP_HEAD_MASK_W, .h = FP_SETUP_HEAD_MASK_H,
    .stride = FP_SETUP_HEAD_MASK_STRIDE, .bits = fp_setup_head_mask_bits,
};
_Static_assert(FP_SETUP_HEAD_MASK_X + FP_SETUP_HEAD_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_HEAD_MASK_Y + FP_SETUP_HEAD_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup head mask exceeds the screen");

static const fp_hold_mask_t k_steps_ink = {
    .x = FP_SETUP_STEPS_INK_MASK_X, .y = FP_SETUP_STEPS_INK_MASK_Y,
    .w = FP_SETUP_STEPS_INK_MASK_W, .h = FP_SETUP_STEPS_INK_MASK_H,
    .stride = FP_SETUP_STEPS_INK_MASK_STRIDE, .bits = fp_setup_steps_ink_mask_bits,
};
_Static_assert(FP_SETUP_STEPS_INK_MASK_X + FP_SETUP_STEPS_INK_MASK_W <= FP_FAULT_SCREEN_WIDTH &&
               FP_SETUP_STEPS_INK_MASK_Y + FP_SETUP_STEPS_INK_MASK_H <= FP_FAULT_SCREEN_HEIGHT,
               "setup steps_ink mask exceeds the screen");

/* [part][lang], French first; the shared parts are the same in both. */
static const fp_hold_mask_t *const kMasks[FP_SETUP_PART_COUNT][2] = {
    {&k_icon, &k_icon},
    {&k_title, &k_title},
    {&k_fallback_fr, &k_fallback_en},
    {&k_lines_fr, &k_lines_en},
    {&k_band_fr, &k_band_en},
    {&k_retry_fr, &k_retry_en},
    {&k_hint_fr, &k_hint_en},
    {&k_back, &k_back},
    {&k_back_ink, &k_back_ink},
    {&k_keys, &k_keys},
    {&k_first_fr, &k_first_en},
    {&k_mark, &k_mark},
    {&k_head, &k_head},
    {&k_steps_ink, &k_steps_ink},
};

const fp_hold_mask_t *fp_setup_mask(fp_setup_part_t part, fp_setup_lang_t lang)
{
    if ((unsigned)part >= FP_SETUP_PART_COUNT) {
        part = FP_SETUP_PART_ICON;
    }
    return kMasks[part][lang == FP_SETUP_LANG_EN ? 1 : 0];
}

void fp_setup_mask_stamp(uint8_t *buf, const fp_hold_mask_t *mask, int dy)
{
    fp_setup_mask_stamp_ink(buf, mask, dy, 0x1);
}

void fp_setup_mask_stamp_ink(uint8_t *buf, const fp_hold_mask_t *mask, int dy,
                             uint8_t nibble)
{
    if (!buf || !mask) {
        return;
    }
    nibble &= 0x0F;
    for (int row = 0; row < mask->h; row++) {
        int y = mask->y + row + dy;
        if (y < 0 || y >= FP_FAULT_SCREEN_HEIGHT) {
            continue;
        }
        const uint8_t *bits = mask->bits + (size_t)row * mask->stride;
        uint8_t *line = buf + (size_t)y * (FP_FAULT_SCREEN_WIDTH / 2);
        for (int col = 0; col < mask->w; col++) {
            if (!(bits[col / 8] & (0x80 >> (col % 8)))) {
                continue;
            }
            int x = mask->x + col;
            uint8_t *byte = line + x / 2;
            /* The left pixel is the high nibble. */
            *byte = (x % 2 == 0) ? (uint8_t)((*byte & 0x0F) | (nibble << 4))
                                 : (uint8_t)((*byte & 0xF0) | nibble);
        }
    }
}
