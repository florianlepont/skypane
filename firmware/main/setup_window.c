/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_window.h"

#include <stddef.h>
#include <string.h>

#include "fault_screen.h" /* FP_FAULT_SCREEN_WIDTH/HEIGHT */
#include "setup_screen.h" /* fp_setup_glyph_t, for the layout header */

#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#include "setup_screen_layout_800x480.h"
#else
#include "setup_screen_layout.h"
#endif

#define W FP_FAULT_SCREEN_WIDTH
#define H FP_FAULT_SCREEN_HEIGHT
#define ROW_BYTES (W / 2)

fp_setup_window_t fp_setup_window_default(void)
{
    fp_setup_window_t win = {FP_SETUP_DEFAULT_WINDOW_X, FP_SETUP_DEFAULT_WINDOW_Y,
                             FP_SETUP_DEFAULT_WINDOW_W, FP_SETUP_DEFAULT_WINDOW_H};
    return win;
}

bool fp_setup_window_valid(const fp_setup_window_t *win)
{
    return win && win->w * 2 >= W && win->h * 2 >= H &&
           (uint32_t)win->x + win->w <= W && (uint32_t)win->y + win->h <= H;
}

/* The source pixel of destination pixel `dest` when `full` pixels shrink
 * into `len` pixels from `origin`: the nearest one to its centre. */
static int source_of(int dest, int origin, int len, int full)
{
    return (int)(((uint32_t)(2 * (dest - origin) + 1) * (uint32_t)full) /
                 (uint32_t)(2 * len));
}

static uint8_t nibble(const uint8_t *row, int x)
{
    return (x % 2 == 0) ? (uint8_t)(row[x / 2] >> 4) : (uint8_t)(row[x / 2] & 0x0F);
}

/* Dest row y from a copy of its source row; Black outside the window. */
static void fit_row(uint8_t *buf, const fp_setup_window_t *win, int y)
{
    uint8_t src[ROW_BYTES];
    memcpy(src, buf + (size_t)source_of(y, win->y, win->h, H) * ROW_BYTES, ROW_BYTES);
    uint8_t *dst = buf + (size_t)y * ROW_BYTES;
    memset(dst, 0x00, ROW_BYTES);
    for (int x = win->x; x < win->x + win->w; x++) {
        uint8_t v = nibble(src, source_of(x, win->x, win->w, W));
        dst[x / 2] |= (x % 2 == 0) ? (uint8_t)(v << 4) : v;
    }
}

void fp_setup_window_fit(uint8_t *buf, const fp_setup_window_t *win)
{
    if (!buf || !fp_setup_window_valid(win) ||
        (win->x == 0 && win->y == 0 && win->w == W && win->h == H)) {
        return;
    }
    /* In place: a shrink maps the window's upper rows to sources above
     * them and its lower rows to sources below them. Rows whose source is
     * at or below them go top-down, the others bottom-up, so no row is
     * read after it was written. */
    int top = win->y, end = win->y + win->h;
    for (int y = top; y < end; y++) {
        if (source_of(y, top, win->h, H) >= y) {
            fit_row(buf, win, y);
        }
    }
    for (int y = end - 1; y >= top; y--) {
        if (source_of(y, top, win->h, H) < y) {
            fit_row(buf, win, y);
        }
    }
    memset(buf, 0x00, (size_t)top * ROW_BYTES);
    memset(buf + (size_t)end * ROW_BYTES, 0x00, (size_t)(H - end) * ROW_BYTES);
}
