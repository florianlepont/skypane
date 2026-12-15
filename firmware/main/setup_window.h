/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The visible window of a frame (the part of the panel its mat leaves
 * open), for the screens the firmware draws by itself. The server sends a
 * frame its calibrated window with each picture (api_client.c); until then
 * the frame uses its type's default (setup_screen_layout*.h). A setup
 * screen is drawn on the full panel, then shrunk into the window by
 * nearest pixel, the same integer formula as the server's
 * server/plane/render/giant/setup_screen.py fit_window(). Pure C11. */
#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint16_t x;
    uint16_t y;
    uint16_t w;
    uint16_t h;
} fp_setup_window_t;

/* The type's default window for this firmware's panel. */
fp_setup_window_t fp_setup_window_default(void);

/* True iff win lies on the panel and keeps at least half of each side:
 * a window that small is a server bug, not a mat. */
bool fp_setup_window_valid(const fp_setup_window_t *win);

/* Shrinks the whole screen in buf (the packed panel format of
 * hold_screen.h) into win, in place, Black around it. A NULL or invalid
 * window, or the whole panel, leaves buf unchanged. */
void fp_setup_window_fit(uint8_t *buf, const fp_setup_window_t *win);
