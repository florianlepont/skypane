/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_screen.h"

#include <stdio.h>
#include <string.h>

#include "fault_screen.h" /* FP_FAULT_SCREEN_WIDTH/HEIGHT */
#include "qrcodegen.h"

#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#include "setup_screen_layout_800x480.h"
#else
#include "setup_screen_layout.h"
#endif

/* The join QR code stays at or below version 4, so its buffers are small
 * enough for the stack. */
#define SETUP_QR_MAX_VERSION 4

_Static_assert(FP_SETUP_JOIN_QR_X + (FP_SETUP_JOIN_QR_MODULES + 8) *
                       FP_SETUP_JOIN_QR_MODULE_PX <= FP_FAULT_SCREEN_WIDTH,
               "join QR exceeds screen width");
_Static_assert(FP_SETUP_JOIN_QR_Y + (FP_SETUP_JOIN_QR_MODULES + 8) *
                       FP_SETUP_JOIN_QR_MODULE_PX <= FP_FAULT_SCREEN_HEIGHT,
               "join QR exceeds screen height");

/* Panel nibbles (PROTOCOL.md section 1): left pixel in the high nibble. */
#define PX_BLACK 0x0u
#define PX_WHITE 0x1u

bool fp_setup_ssid_suffix_valid(const char *suffix)
{
    if (!suffix || strlen(suffix) != FP_SETUP_SSID_SUFFIX_LEN) {
        return false;
    }
    for (size_t i = 0; i < FP_SETUP_SSID_SUFFIX_LEN; i++) {
        char c = suffix[i];
        if (!((c >= '0' && c <= '9') || (c >= 'A' && c <= 'F'))) {
            return false;
        }
    }
    return true;
}

bool fp_setup_pass_valid(const char *pass)
{
    if (!pass || strlen(pass) != FP_SETUP_PASS_LEN) {
        return false;
    }
    for (size_t i = 0; i < FP_SETUP_PASS_LEN; i++) {
        if (!strchr(FP_SETUP_PASS_CHARS, pass[i])) {
            return false;
        }
    }
    return true;
}

bool fp_setup_pass_make(char *out, fp_setup_rand32_fn rand32)
{
    if (!out) {
        return false;
    }
    out[0] = 0;
    if (!rand32) {
        return false;
    }
    const size_t n = sizeof(FP_SETUP_PASS_CHARS) - 1;
    const unsigned limit = 256u - (256u % n);
    size_t got = 0;
    /* 64 words are 256 bytes, for 8 characters that each keep a byte with
     * probability above 0.96: running out means a broken source. */
    for (int word = 0; word < 64 && got < FP_SETUP_PASS_LEN; word++) {
        uint32_t r = rand32();
        for (int k = 0; k < 4 && got < FP_SETUP_PASS_LEN; k++, r >>= 8) {
            unsigned byte = r & 0xFFu;
            if (byte < limit) {
                out[got++] = FP_SETUP_PASS_CHARS[byte % n];
            }
        }
    }
    if (got < FP_SETUP_PASS_LEN) {
        out[0] = 0;
        return false;
    }
    out[got] = 0;
    return true;
}

bool fp_setup_ssid(char *out, size_t cap, const char *suffix)
{
    if (!out || cap == 0) {
        return false;
    }
    out[0] = 0;
    if (!fp_setup_ssid_suffix_valid(suffix)) {
        return false;
    }
    int n = snprintf(out, cap, "%s%s", FP_SETUP_SSID_PREFIX, suffix);
    if (n < 0 || (size_t)n >= cap) {
        out[0] = 0;
        return false;
    }
    return true;
}

bool fp_setup_join_payload(char *out, size_t cap, const char *suffix,
                           const char *pass)
{
    if (!out || cap == 0) {
        return false;
    }
    out[0] = 0;
    if (!fp_setup_ssid_suffix_valid(suffix) || !fp_setup_pass_valid(pass)) {
        return false;
    }
    int n = snprintf(out, cap, "WIFI:T:WPA;S:%s%s;P:%s;;",
                     FP_SETUP_SSID_PREFIX, suffix, pass);
    if (n < 0 || (size_t)n >= cap) {
        out[0] = 0;
        return false;
    }
    return true;
}

static void set_px(uint8_t *buf, int x, int y, uint8_t value)
{
    if (x < 0 || y < 0 || x >= FP_FAULT_SCREEN_WIDTH ||
        y >= FP_FAULT_SCREEN_HEIGHT) {
        return;
    }
    uint8_t *byte = buf + (size_t)y * (FP_FAULT_SCREEN_WIDTH / 2) + x / 2;
    if (x % 2 == 0) {
        *byte = (uint8_t)((*byte & 0x0F) | (value << 4));
    } else {
        *byte = (uint8_t)((*byte & 0xF0) | value);
    }
}

static void fill_rect(uint8_t *buf, int x, int y, int w, int h, uint8_t value)
{
    for (int row = y; row < y + h; row++) {
        for (int col = x; col < x + w; col++) {
            set_px(buf, col, row, value);
        }
    }
}

/* Encodes text as medium error correction, automatic mode and mask, never
 * boosted, the same settings as server/label_qr.py. */
static bool encode_qr(const char *text, uint8_t *qr, int expected_modules)
{
    uint8_t temp[qrcodegen_BUFFER_LEN_FOR_VERSION(SETUP_QR_MAX_VERSION)];
    if (!qrcodegen_encodeText(text, temp, qr, qrcodegen_Ecc_MEDIUM, 1,
                              SETUP_QR_MAX_VERSION, qrcodegen_Mask_AUTO,
                              false)) {
        return false;
    }
    return qrcodegen_getSize(qr) == expected_modules;
}

/* A white square with a four-module quiet zone, then the dark modules. */
static void draw_qr(uint8_t *buf, const uint8_t *qr, int x, int y,
                    int module_px)
{
    int size = qrcodegen_getSize(qr);
    int side = (size + 8) * module_px;
    fill_rect(buf, x, y, side, side, PX_WHITE);
    int q = 4 * module_px;
    for (int my = 0; my < size; my++) {
        for (int mx = 0; mx < size; mx++) {
            if (qrcodegen_getModule(qr, mx, my)) {
                fill_rect(buf, x + q + mx * module_px, y + q + my * module_px,
                          module_px, module_px, PX_BLACK);
            }
        }
    }
}

static const fp_setup_glyph_t *find_glyph(char ch)
{
    for (size_t i = 0; i < FP_SETUP_GLYPH_COUNT; i++) {
        if (fp_setup_glyphs[i].ch == ch) {
            return &fp_setup_glyphs[i];
        }
    }
    return NULL;
}

static void draw_text(uint8_t *buf, int x, int y, const char *text)
{
    for (; *text; text++) {
        const fp_setup_glyph_t *g = find_glyph(*text);
        if (!g) {
            continue; /* unreachable: callers validate against the atlas */
        }
        int stride = (g->w + 7) / 8;
        const uint8_t *bits = fp_setup_glyph_bits + g->bits_at;
        for (int row = 0; row < g->h; row++) {
            for (int col = 0; col < g->w; col++) {
                if (bits[row * stride + col / 8] & (0x80 >> (col % 8))) {
                    set_px(buf, x + g->off_x + col, y + g->off_y + row,
                           PX_WHITE);
                }
            }
        }
        x += g->advance;
    }
}

/* The fixed parts on the field: the mark, the fallback block, the title
 * and the line under the QR code. */
static void draw_fixed(uint8_t *buf, fp_setup_lang_t lang, bool failed,
                       bool first, fp_hold_screen_tick_fn tick)
{
    /* A refused password asks the owner to act: white ink on solid red,
     * titled REFUSÉ; otherwise the plain black field titled WI-FI, or,
     * on a first setup, the getting-started step bar and CONNEXION WI-FI. */
    const fp_hold_mask_t *mark = fp_setup_mask(FP_SETUP_PART_MARK, lang);
    fp_hold_screen_render_solid(buf, mark, failed ? FP_HOLD_FIELD_RED : FP_HOLD_FIELD_BLACK,
                                tick);
    fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_FALLBACK, lang), 0);
    if (failed) {
        fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_BAND, lang), 0);
        fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_RETRY, lang), 0);
        return;
    }
    if (first) {
        fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_FIRST, lang), 0);
        /* The steps still to come: a white checker, grey on the black field. */
        fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_STEPS_INK, lang), 0);
    } else {
        fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_HEAD, lang), 0);
    }
    fp_setup_mask_stamp(buf, fp_setup_mask(FP_SETUP_PART_LINES, lang), 0);
}

/* Left edge of the passphrase: centred on FP_SETUP_PASS_X in portrait. */
static int pass_left(const char *pass)
{
#if FP_SETUP_PASS_CENTRED
    int width = 0;
    for (const char *c = pass; *c; c++) {
        const fp_setup_glyph_t *g = find_glyph(*c);
        width += g ? g->advance : 0;
    }
    return FP_SETUP_PASS_X - width / 2;
#else
    (void)pass;
    return FP_SETUP_PASS_X;
#endif
}

bool fp_setup_screen_render(uint8_t *buf, const fp_setup_screen_t *screen,
                            const char *suffix, const char *pass,
                            fp_hold_screen_tick_fn tick)
{
    char payload[FP_SETUP_JOIN_PAYLOAD_CAP];
    uint8_t join[qrcodegen_BUFFER_LEN_FOR_VERSION(SETUP_QR_MAX_VERSION)];
    bool ok = buf && screen && fp_setup_join_payload(payload, sizeof payload, suffix, pass) &&
              encode_qr(payload, join, FP_SETUP_JOIN_QR_MODULES);
    memset(payload, 0, sizeof payload); /* it held the passphrase */
    if (!ok) {
        memset(join, 0, sizeof join);
        return false;
    }
    draw_fixed(buf, screen->lang, screen->failed, screen->first, tick);
    draw_qr(buf, join, FP_SETUP_JOIN_QR_X, FP_SETUP_JOIN_QR_Y, FP_SETUP_JOIN_QR_MODULE_PX);
    memset(join, 0, sizeof join);
    draw_text(buf, FP_SETUP_SUFFIX_X, FP_SETUP_SUFFIX_Y, suffix);
    draw_text(buf, pass_left(pass), FP_SETUP_PASS_Y, pass);
    fp_setup_window_fit(buf, &screen->window);
    return true;
}
