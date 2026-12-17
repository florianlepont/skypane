/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "welcome_screen.h"

#include <stdbool.h>
#include <stddef.h>

#include "setup_masks.h"

#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#include "welcome_icon_mask_800x480.h"
#include "welcome_title_mask_800x480.h"
#include "welcome_line_mask_800x480.h"
#include "welcome_switch_mask_800x480.h"
#include "welcome_ring_mask_800x480.h"
/* How far the welcome moves the setup hint's back: welcome_screen.py
 * back_shift((800, 480)). */
#define WELCOME_BACK_DX 4
#define WELCOME_BACK_DY 0
/* welcome_screen.py frame_spec((800, 480)): the casing's body on the panel
 * (inclusive corners) and the mat, edge and frame widths around it. */
#define WELCOME_BODY_X0 507
#define WELCOME_BODY_Y0 71
#define WELCOME_BODY_X1 750
#define WELCOME_BODY_Y1 408
#define WELCOME_MAT 10
#define WELCOME_EDGE 2
#define WELCOME_FRAME 14
#else
#include "welcome_icon_mask.h"
#include "welcome_title_mask.h"
#include "welcome_line_mask.h"
#include "welcome_switch_mask.h"
#include "welcome_ring_mask.h"
/* welcome_screen.py back_shift((1200, 1600)). */
#define WELCOME_BACK_DX 260
#define WELCOME_BACK_DY 56
/* welcome_screen.py frame_spec((1200, 1600)). */
#define WELCOME_BODY_X0 396
#define WELCOME_BODY_Y0 765
#define WELCOME_BODY_X1 803
#define WELCOME_BODY_Y1 1326
#define WELCOME_MAT 24
#define WELCOME_EDGE 3
#define WELCOME_FRAME 34
#endif

/* Panel nibbles (PROTOCOL.md section 1). */
#define PX_BLACK 0x0u
#define PX_WHITE 0x1u
#define PX_YELLOW 0x2u
#define PX_RED 0x3u

#define WELCOME_MASK(var, name, NAME)                                    \
    static const fp_hold_mask_t var = {                                  \
        .x = FP_WELCOME_##NAME##_MASK_X, .y = FP_WELCOME_##NAME##_MASK_Y, \
        .w = FP_WELCOME_##NAME##_MASK_W, .h = FP_WELCOME_##NAME##_MASK_H, \
        .stride = FP_WELCOME_##NAME##_MASK_STRIDE,                       \
        .bits = fp_welcome_##name##_mask_bits,                           \
    };                                                                   \
    _Static_assert(FP_WELCOME_##NAME##_MASK_X + FP_WELCOME_##NAME##_MASK_W <= \
                       FP_FAULT_SCREEN_WIDTH &&                          \
                   FP_WELCOME_##NAME##_MASK_Y + FP_WELCOME_##NAME##_MASK_H <= \
                       FP_FAULT_SCREEN_HEIGHT,                           \
                   "welcome " #name " mask exceeds the screen")

WELCOME_MASK(k_icon, icon, ICON);
WELCOME_MASK(k_title, title, TITLE);
WELCOME_MASK(k_line, line, LINE);
WELCOME_MASK(k_switch, switch, SWITCH);
WELCOME_MASK(k_ring, ring, RING);

/* Stamps a setup hint back mask at the welcome's place. Columns pushed
 * past either side of the panel are not drawn. */
static void stamp_back(uint8_t *buf, fp_setup_part_t part, uint8_t nibble)
{
    fp_hold_mask_t moved = *fp_setup_mask(part, FP_SETUP_LANG_FR);
    int x = (int)moved.x + WELCOME_BACK_DX;
    if (x < 0 || x + (int)moved.w > FP_FAULT_SCREEN_WIDTH) {
        return; /* unreachable: the generator places the back on the panel */
    }
    moved.x = (uint16_t)x;
    fp_setup_mask_stamp_ink(buf, &moved, WELCOME_BACK_DY, nibble);
}

static void put_px(uint8_t *buf, int x, int y, uint8_t nibble)
{
    uint8_t *byte = buf + (size_t)y * (FP_FAULT_SCREEN_WIDTH / 2) + x / 2;
    /* The left pixel is the high nibble. */
    *byte = (x % 2 == 0) ? (uint8_t)((*byte & 0x0F) | (nibble << 4))
                         : (uint8_t)((*byte & 0xF0) | nibble);
}

/* The back hangs like a framed photo: from the casing's body outwards a
 * light grey mat (one black pixel in four, on even rows and columns), a
 * black edge, then a white frame. It covers the picture's margin. */
static void draw_frame(uint8_t *buf)
{
    const int pad = WELCOME_MAT + WELCOME_EDGE + WELCOME_FRAME;
    _Static_assert(WELCOME_BODY_X0 - (WELCOME_MAT + WELCOME_EDGE + WELCOME_FRAME) >= 0 &&
                       WELCOME_BODY_Y0 - (WELCOME_MAT + WELCOME_EDGE + WELCOME_FRAME) >= 0 &&
                       WELCOME_BODY_X1 + WELCOME_MAT + WELCOME_EDGE + WELCOME_FRAME <
                           FP_FAULT_SCREEN_WIDTH &&
                       WELCOME_BODY_Y1 + WELCOME_MAT + WELCOME_EDGE + WELCOME_FRAME <
                           FP_FAULT_SCREEN_HEIGHT,
                   "welcome frame exceeds the screen");
    for (int y = WELCOME_BODY_Y0 - pad; y <= WELCOME_BODY_Y1 + pad; y++) {
        for (int x = WELCOME_BODY_X0 - pad; x <= WELCOME_BODY_X1 + pad; x++) {
            int d = WELCOME_BODY_X0 - x;
            d = x - WELCOME_BODY_X1 > d ? x - WELCOME_BODY_X1 : d;
            d = WELCOME_BODY_Y0 - y > d ? WELCOME_BODY_Y0 - y : d;
            d = y - WELCOME_BODY_Y1 > d ? y - WELCOME_BODY_Y1 : d;
            if (d <= 0) {
                continue;
            }
            bool white = d <= WELCOME_MAT ? !(x % 2 == 0 && y % 2 == 0)
                                          : d > WELCOME_MAT + WELCOME_EDGE;
            put_px(buf, x, y, white ? PX_WHITE : PX_BLACK);
        }
    }
}

void fp_welcome_screen_render(uint8_t *buf, const fp_setup_window_t *window,
                              fp_hold_screen_tick_fn tick)
{
    fp_hold_screen_render_solid(buf, &k_icon, FP_HOLD_FIELD_BLACK, tick);
    fp_setup_mask_stamp(buf, &k_title, 0);
    fp_setup_mask_stamp(buf, &k_line, 0);
    stamp_back(buf, FP_SETUP_PART_BACK, 0x1u);
    stamp_back(buf, FP_SETUP_PART_BACK_INK, PX_BLACK);
    draw_frame(buf);
    fp_setup_mask_stamp_ink(buf, &k_switch, 0, PX_YELLOW);
    fp_setup_mask_stamp_ink(buf, &k_ring, 0, PX_RED);
    fp_setup_window_fit(buf, window);
}
