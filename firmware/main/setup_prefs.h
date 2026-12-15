/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The language and visible window the frame draws its own setup screens
 * with, kept in NVS (FP_NVS_PANEL_LANG, FP_NVS_PANEL_WINDOW) from the
 * optional "panel" object of a display response (PROTOCOL.md section 2):
 *   "panel": {"lang": "fr" | "en", "window": [x, y, w, h],
 *             "refused": true | false}
 * Written only when a value changes, so a normal wake costs no flash
 * write. */
#pragma once

#include "setup_masks.h"
#include "setup_window.h"

/* The stored language, French when none is stored. */
fp_setup_lang_t fp_setup_prefs_lang(void);

/* The stored window, the type's default when none or an invalid one is
 * stored. */
fp_setup_window_t fp_setup_prefs_window(void);

/* True while the server last said a refused network is not acknowledged
 * on the site yet (FP_NVS_PANEL_REFUSED). */
bool fp_setup_prefs_refused(void);

/* Stores what a display response said; NULL leaves that value as it is.
 * An invalid window is ignored. */
void fp_setup_prefs_note(const fp_setup_lang_t *lang, const fp_setup_window_t *window,
                         const bool *refused);
