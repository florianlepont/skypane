/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The welcome screen a frame prepared for the getting-started wizard draws
 * at the end of its preparation, before it is switched off and given: a
 * plane mark, the giant title BIENVENUE, the frame's back with its power
 * switch in yellow inside a red ring, and "Basculez l'interrupteur au dos."
 * No QR code: switching the frame on opens its Wi-Fi setup screen. French
 * only, fitted into the frame's visible window. Committed ink masks
 * stamped on the shared dithered field (hold_screen.h); the back is the
 * setup hint's (setup_masks.h), moved. The same screen as the server's
 * server/plane/render/giant/welcome_screen.py build_welcome(). Pure C11. */
#pragma once

#include <stdint.h>

#include "fault_screen.h" /* FP_FAULT_SCREEN_BYTES */
#include "hold_screen.h"
#include "setup_window.h"

/* Stored in FP_NVS_IMAGE_HASH after this screen is drawn: never shaped
 * like a server hash, so the first healthy poll draws the picture. */
#define FP_WELCOME_SCREEN_HASH "welcome"

/* Renders the welcome screen into buf (FP_FAULT_SCREEN_BYTES). Fully
 * overwrites every byte. tick may be NULL. */
void fp_welcome_screen_render(uint8_t *buf, const fp_setup_window_t *window,
                              fp_hold_screen_tick_fn tick);
