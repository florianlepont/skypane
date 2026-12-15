/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The screen left on the panel when a Wi-Fi setup window closes with no
 * network saved. The setup screen's QR code would no longer work (each
 * window has its own passphrase), so this one only shows the Wi-Fi mark
 * and says to hold A, B or C (setup_key.h), in the frame's companion
 * language, fitted into its visible window. Fixed text, committed ink
 * masks (setup_masks.h) stamped on the shared dithered field
 * (hold_screen.h), the same screen as the server's
 * server/plane/render/giant/setup_screen.py build_setup_hint(). Pure C11. */
#pragma once

#include <stdint.h>

#include "fault_screen.h" /* FP_FAULT_SCREEN_BYTES */
#include "hold_screen.h"
#include "setup_masks.h"
#include "setup_window.h"

/* Stored in FP_NVS_IMAGE_HASH after this screen is drawn: never shaped
 * like a server hash, so the first healthy poll redraws the picture, and
 * the NO CONNECTION screen leaves it in place (app_main.c). */
#define FP_SETUP_HINT_HASH "setup:hint"

/* Renders the hint screen into buf (FP_FAULT_SCREEN_BYTES). Fully
 * overwrites every byte. tick may be NULL. */
void fp_setup_hint_render(uint8_t *buf, fp_setup_lang_t lang,
                          const fp_setup_window_t *window,
                          fp_hold_screen_tick_fn tick);
