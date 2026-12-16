/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The Wi-Fi setup screen, drawn entirely on the device: the frame shows it
 * exactly when it has no network to fetch anything with. The fixed parts
 * are committed ink masks (setup_masks.h) stamped on the shared dithered
 * field (hold_screen.h);
 * the parts that change each session are drawn on top: the join QR code
 * (WIFI:T:WPA;S:<ssid>;P:<passphrase>;;) and, as the fallback for a phone
 * that does not read it, the access point name's four hex digits and the
 * passphrase, from a committed glyph atlas. The whole screen is then
 * fitted into the frame's visible window (setup_window.h). Masks,
 * positions and glyphs are generated together by
 * firmware/tools/gen_fault_screen.py --setup-all from
 * server/plane/render/giant/setup_screen.py, which also renders the same
 * screen for the byte-for-byte agreement test
 * (server/test_setup_screen_agreement.py). Pure C11, no ESP-IDF. */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "hold_screen.h"
#include "setup_masks.h"
#include "setup_window.h"

/* Stored in FP_NVS_IMAGE_HASH after the setup screen is drawn. Shaped
 * unlike any server hash, so the first healthy poll after setup always
 * redraws the real picture instead of skipping it as unchanged. */
#define FP_SETUP_SCREEN_HASH "setup:wifi"

/* One run-time character of the atlas: its 1-bpp bitmap starts at
 * fp_setup_glyph_bits[bits_at], row stride (w + 7) / 8, drawn at
 * (pen x + off_x, line top + off_y); the pen then moves by advance. */
typedef struct {
    char ch;
    int16_t off_x;
    int16_t off_y;
    uint8_t w;
    uint8_t h;
    uint8_t advance;
    uint16_t bits_at;
} fp_setup_glyph_t;

/* Longest join payload, NUL included: "WIFI:T:WPA;S:" + "SkyPane-" + 4
 * hex digits + ";P:" + 8 characters + ";;". */
#define FP_SETUP_JOIN_PAYLOAD_CAP 48

/* True iff suffix is exactly four characters of 0-9A-F. */
bool fp_setup_ssid_suffix_valid(const char *suffix);

/* True iff pass is exactly eight characters of the passphrase alphabet
 * (no 0/O, 1/I/L). */
bool fp_setup_pass_valid(const char *pass);

/* A random source returning 32 uniform bits per call. */
typedef uint32_t (*fp_setup_rand32_fn)(void);

/* Fills out (at least 9 bytes) with a fresh passphrase of the alphabet
 * above, drawing bytes from rand32 and rejecting those past the largest
 * multiple of the alphabet size, so every character is equally likely
 * (about 39.6 bits for eight). False, with out emptied, when out or
 * rand32 is NULL or the source keeps returning rejected bytes. */
bool fp_setup_pass_make(char *out, fp_setup_rand32_fn rand32);

/* Writes the access point name "SkyPane-<suffix>" into out. False, with
 * out emptied when cap allows, on an invalid suffix or a short buffer. */
bool fp_setup_ssid(char *out, size_t cap, const char *suffix);

/* Writes the join payload the phone camera reads. False on an invalid
 * suffix or passphrase or a short buffer. */
bool fp_setup_join_payload(char *out, size_t cap, const char *suffix,
                           const char *pass);

/* How a setup screen is drawn: in the frame's companion language, with
 * the red "wrong password" band after a refused password, fitted into the
 * frame's visible window, titled DÉMARRAGE instead of WI-FI on a frame's
 * first setup (first). */
typedef struct {
    fp_setup_lang_t lang;
    bool failed;
    fp_setup_window_t window;
    bool first;
} fp_setup_screen_t;

/* Renders the whole setup screen into buf (FP_FAULT_SCREEN_BYTES, the
 * packed panel format of hold_screen.h). False, with buf untouched, when
 * screen is NULL, the suffix or passphrase is invalid or the QR code does
 * not come out at the size the layout reserves. tick may be NULL. */
bool fp_setup_screen_render(uint8_t *buf, const fp_setup_screen_t *screen,
                            const char *suffix, const char *pass,
                            fp_hold_screen_tick_fn tick);
