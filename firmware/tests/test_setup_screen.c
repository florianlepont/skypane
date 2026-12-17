/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the Wi-Fi setup screen (setup_screen.c): input
 * validation, the join payload, and a render that leaves the plain black
 * field untouched outside the run-time parts. The
 * byte-for-byte agreement of those parts with the server's renderer is
 * server/test_setup_screen_agreement.py, which runs this binary with
 * --dump <dir>: field.bin (the bare black field) and one render per
 * language and variant, full panel, plus a French refused screen fitted
 * into the type's default window.
 *
 *   cc -Wall -Wextra -std=c11 main/setup_screen.c main/hold_screen.c \
 *      main/qrcodegen.c main/setup_masks.c main/setup_window.c \
 *      tests/test_setup_screen.c -o /tmp/tss && /tmp/tss
 */
/* HOST_TEST_DEPS: hold_screen.c qrcodegen.c setup_masks.c setup_window.c */
/* HOST_TEST_PROFILES: second */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../main/fault_screen.h"
#include "../main/setup_screen.h"

#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#include "../main/setup_screen_layout_800x480.h"
#else
#include "../main/setup_screen_layout.h"
#endif

static uint32_t s_seq;
static uint32_t counting_rand(void)
{
    return s_seq++ * 0x9E3779B9u;
}
static uint32_t stuck_rand(void)
{
    return 0xFFFFFFFFu; /* every byte past the alphabet's last multiple */
}

static void pass_make_cases(void)
{
    char pass[9];
    s_seq = 1;
    for (int i = 0; i < 200; i++) {
        assert(fp_setup_pass_make(pass, counting_rand));
        assert(fp_setup_pass_valid(pass));
    }
    char a[9], b[9];
    s_seq = 7;
    assert(fp_setup_pass_make(a, counting_rand));
    assert(fp_setup_pass_make(b, counting_rand));
    assert(strcmp(a, b) != 0);
    strcpy(pass, "XXXXXXXX");
    assert(!fp_setup_pass_make(pass, stuck_rand));
    assert(pass[0] == 0);
    assert(!fp_setup_pass_make(pass, NULL));
    assert(!fp_setup_pass_make(NULL, counting_rand));
}

static void validation_cases(void)
{
    assert(fp_setup_ssid_suffix_valid("A1B2"));
    assert(fp_setup_ssid_suffix_valid("0F9E"));
    assert(!fp_setup_ssid_suffix_valid("a1b2")); /* upper case only */
    assert(!fp_setup_ssid_suffix_valid("A1B"));
    assert(!fp_setup_ssid_suffix_valid("A1B2C"));
    assert(!fp_setup_ssid_suffix_valid("G1B2"));
    assert(!fp_setup_ssid_suffix_valid(NULL));

    assert(fp_setup_pass_valid("KXR7M2QP"));
    assert(!fp_setup_pass_valid("KXR7M2Q0")); /* 0 is not in the alphabet */
    assert(!fp_setup_pass_valid("KXR7M2QI"));
    assert(!fp_setup_pass_valid("KXR7M2QL"));
    assert(!fp_setup_pass_valid("KXR7M2Q"));
    assert(!fp_setup_pass_valid("KXR7M2QPA"));
    assert(!fp_setup_pass_valid("kxr7m2qp"));
    assert(!fp_setup_pass_valid(NULL));
    for (const char *c = FP_SETUP_PASS_CHARS; *c; c++) {
        assert(strchr("0O1IL", *c) == NULL);
    }
}

static void payload_cases(void)
{
    char out[FP_SETUP_JOIN_PAYLOAD_CAP];
    assert(fp_setup_join_payload(out, sizeof out, "A1B2", "KXR7M2QP"));
    assert(strcmp(out, "WIFI:T:WPA;S:SkyPane-A1B2;P:KXR7M2QP;;") == 0);
    assert(!fp_setup_join_payload(out, 20, "A1B2", "KXR7M2QP"));
    assert(out[0] == 0);
    assert(!fp_setup_join_payload(out, sizeof out, "A1B2", "bad"));
    assert(out[0] == 0);

    char ssid[16];
    assert(fp_setup_ssid(ssid, sizeof ssid, "0F9E"));
    assert(strcmp(ssid, "SkyPane-0F9E") == 0);
    assert(!fp_setup_ssid(ssid, 8, "0F9E"));
    assert(!fp_setup_ssid(ssid, sizeof ssid, "zz"));
}

static uint8_t px(const uint8_t *buf, int x, int y)
{
    uint8_t b = buf[(size_t)y * (FP_FAULT_SCREEN_WIDTH / 2) + x / 2];
    return x % 2 == 0 ? (uint8_t)(b >> 4) : (uint8_t)(b & 0x0F);
}

static bool in_box(int x, int y, int bx, int by, int modules, int module_px)
{
    int side = (modules + 8) * module_px;
    return x >= bx && x < bx + side && y >= by && y < by + side;
}

static fp_setup_screen_t full(fp_setup_lang_t lang, bool failed)
{
    fp_setup_screen_t screen = {lang, failed,
                                {0, 0, FP_FAULT_SCREEN_WIDTH, FP_FAULT_SCREEN_HEIGHT}, false};
    return screen;
}

/* The black field alone: the solid hold screen with an empty mask. */
static void render_field(uint8_t *buf)
{
    static const uint8_t none[1] = {0};
    static const fp_hold_mask_t empty = {0, 0, 0, 0, 1, none};
    fp_hold_screen_render_solid(buf, &empty, FP_HOLD_FIELD_BLACK, NULL);
}

static void render_cases(uint8_t *field, uint8_t *setup)
{
    fp_setup_screen_t fr = full(FP_SETUP_LANG_FR, false);
    memset(setup, 0xAA, FP_FAULT_SCREEN_BYTES);
    assert(!fp_setup_screen_render(setup, &fr, "A1B2", "bad", NULL));
    assert(setup[0] == 0xAA); /* untouched on refusal */
    assert(!fp_setup_screen_render(NULL, &fr, "A1B2", "KXR7M2QP", NULL));
    assert(!fp_setup_screen_render(setup, NULL, "A1B2", "KXR7M2QP", NULL));

    render_field(field);
    assert(fp_setup_screen_render(setup, &fr, "A1B2", "KXR7M2QP", NULL));

    /* Outside the QR box the screen only ever gains white ink; every other
     * pixel is the bare field. */
    long changed = 0;
    for (int y = 0; y < FP_FAULT_SCREEN_HEIGHT; y++) {
        for (int x = 0; x < FP_FAULT_SCREEN_WIDTH; x++) {
            uint8_t a = px(field, x, y), b = px(setup, x, y);
            bool qr = in_box(x, y, FP_SETUP_JOIN_QR_X, FP_SETUP_JOIN_QR_Y,
                             FP_SETUP_JOIN_QR_MODULES, FP_SETUP_JOIN_QR_MODULE_PX);
            if (!qr && a != b) {
                assert(b == 0x1);
                changed++;
            }
        }
    }
    assert(changed > 0);
    /* The quiet zone's corner is white; the finder pattern's corner black. */
    assert(px(setup, FP_SETUP_JOIN_QR_X, FP_SETUP_JOIN_QR_Y) == 0x1);
    int q = 4 * FP_SETUP_JOIN_QR_MODULE_PX;
    assert(px(setup, FP_SETUP_JOIN_QR_X + q, FP_SETUP_JOIN_QR_Y + q) == 0x0);

    uint8_t *again = malloc(FP_FAULT_SCREEN_BYTES);
    assert(again);
    memset(again, 0x55, FP_FAULT_SCREEN_BYTES);
    assert(fp_setup_screen_render(again, &fr, "A1B2", "KXR7M2QP", NULL));
    assert(memcmp(again, setup, FP_FAULT_SCREEN_BYTES) == 0); /* deterministic */

    /* The refused screen is a solid red field (bottom-right corner, clear of
     * every part); English differs from French. */
    fp_setup_screen_t failed = full(FP_SETUP_LANG_FR, true);
    assert(fp_setup_screen_render(again, &failed, "A1B2", "KXR7M2QP", NULL));
    assert(px(again, FP_FAULT_SCREEN_WIDTH - 2, FP_FAULT_SCREEN_HEIGHT - 2) == FP_HOLD_FIELD_RED);
    fp_setup_screen_t en = full(FP_SETUP_LANG_EN, false);
    assert(fp_setup_screen_render(again, &en, "A1B2", "KXR7M2QP", NULL));
    assert(memcmp(again, setup, FP_FAULT_SCREEN_BYTES) != 0);
    free(again);
}

static void window_cases(void)
{
    fp_setup_window_t win = fp_setup_window_default();
    assert(fp_setup_window_valid(&win));
    fp_setup_window_t small = {0, 0, FP_FAULT_SCREEN_WIDTH / 2 - 1, FP_FAULT_SCREEN_HEIGHT};
    assert(!fp_setup_window_valid(&small));
    fp_setup_window_t off = {2, 0, FP_FAULT_SCREEN_WIDTH - 1, FP_FAULT_SCREEN_HEIGHT};
    assert(!fp_setup_window_valid(&off));
    assert(!fp_setup_window_valid(NULL));

    /* Fitting a screen into a window leaves black around it. */
    uint8_t *buf = malloc(FP_FAULT_SCREEN_BYTES);
    assert(buf);
    memset(buf, 0x11, FP_FAULT_SCREEN_BYTES);
    fp_setup_window_t inner = {40, 30, FP_FAULT_SCREEN_WIDTH - 100,
                               FP_FAULT_SCREEN_HEIGHT - 70};
    fp_setup_window_fit(buf, &inner);
    assert(px(buf, 0, 0) == 0x0 && px(buf, 39, 100) == 0x0);
    assert(px(buf, 40, 30) == 0x1 && px(buf, 40 + inner.w - 1, 30 + inner.h - 1) == 0x1);
    assert(px(buf, 40 + inner.w, 100) == 0x0);
    free(buf);
}

static void dump(const char *dir, const char *name, const uint8_t *buf)
{
    char path[512];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "wb");
    assert(f);
    assert(fwrite(buf, 1, FP_FAULT_SCREEN_BYTES, f) == FP_FAULT_SCREEN_BYTES);
    fclose(f);
}

static void dump_all(const char *dir, uint8_t *field, uint8_t *buf)
{
    dump(dir, "field.bin", field);
    static const char *const names[2][2] = {{"fr.bin", "fr-failed.bin"},
                                            {"en.bin", "en-failed.bin"}};
    for (int lang = 0; lang < 2; lang++) {
        for (int failed = 0; failed < 2; failed++) {
            fp_setup_screen_t screen = full((fp_setup_lang_t)lang, failed != 0);
            assert(fp_setup_screen_render(buf, &screen, "A1B2", "KXR7M2QP", NULL));
            dump(dir, names[lang][failed], buf);
        }
    }
    fp_setup_screen_t fitted = {FP_SETUP_LANG_FR, true, fp_setup_window_default(), false};
    assert(fp_setup_screen_render(buf, &fitted, "A1B2", "KXR7M2QP", NULL));
    dump(dir, "fr-failed-window.bin", buf);
    static const char *const first_names[2] = {"fr-first.bin", "en-first.bin"};
    for (int lang = 0; lang < 2; lang++) {
        fp_setup_screen_t first = full((fp_setup_lang_t)lang, false);
        first.first = true;
        assert(fp_setup_screen_render(buf, &first, "A1B2", "KXR7M2QP", NULL));
        dump(dir, first_names[lang], buf);
    }
}

int main(int argc, char **argv)
{
    uint8_t *hold = malloc(FP_FAULT_SCREEN_BYTES);
    uint8_t *setup = malloc(FP_FAULT_SCREEN_BYTES);
    assert(hold && setup);
    validation_cases();
    pass_make_cases();
    payload_cases();
    render_cases(hold, setup);
    window_cases();
    if (argc == 3 && strcmp(argv[1], "--dump") == 0) {
        dump_all(argv[2], hold, setup);
    }
    free(hold);
    free(setup);
    printf("setup_screen: all tests passed\n");
    return 0;
}
