/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the Wi-Fi setup screen (setup_screen.c): input
 * validation, the join payload, and a render that leaves the dithered field
 * of the plain hold screen untouched outside the run-time parts. The
 * byte-for-byte agreement of those parts with the server's renderer is
 * server/test_setup_screen_agreement.py, which runs this binary with
 * --dump <hold.bin> <setup.bin>.
 *
 *   cc -Wall -Wextra -std=c11 main/setup_screen.c main/hold_screen.c \
 *      main/qrcodegen.c tests/test_setup_screen.c -o /tmp/tss && /tmp/tss
 */
/* HOST_TEST_DEPS: hold_screen.c qrcodegen.c */
/* HOST_TEST_PROFILES: second */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../main/fault_screen.h"
#include "../main/setup_screen.h"

#if defined(CONFIG_FP_PANEL_7IN3E) && CONFIG_FP_PANEL_7IN3E
#include "../main/setup_screen_layout_800x480.h"
#include "../main/setup_screen_mask_800x480.h"
#else
#include "../main/setup_screen_layout.h"
#include "../main/setup_screen_mask.h"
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

static void render_cases(uint8_t *hold, uint8_t *setup)
{
    static const fp_hold_mask_t mask = {
        FP_SETUP_MASK_X, FP_SETUP_MASK_Y, FP_SETUP_MASK_W, FP_SETUP_MASK_H,
        FP_SETUP_MASK_STRIDE, fp_setup_mask_bits,
    };
    memset(setup, 0xAA, FP_FAULT_SCREEN_BYTES);
    assert(!fp_setup_screen_render(setup, "A1B2", "bad", NULL));
    assert(setup[0] == 0xAA); /* untouched on refusal */
    assert(!fp_setup_screen_render(NULL, "A1B2", "KXR7M2QP", NULL));

    fp_hold_screen_render(hold, &mask, NULL);
    assert(fp_setup_screen_render(setup, "A1B2", "KXR7M2QP", NULL));

    /* Outside the QR box the screen only ever gains white ink (the
     * run-time characters); every other pixel is the plain hold screen. */
    long changed = 0;
    for (int y = 0; y < FP_FAULT_SCREEN_HEIGHT; y++) {
        for (int x = 0; x < FP_FAULT_SCREEN_WIDTH; x++) {
            uint8_t a = px(hold, x, y), b = px(setup, x, y);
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
    assert(fp_setup_screen_render(again, "A1B2", "KXR7M2QP", NULL));
    assert(memcmp(again, setup, FP_FAULT_SCREEN_BYTES) == 0); /* deterministic */
    free(again);
}

static void dump(const char *path, const uint8_t *buf)
{
    FILE *f = fopen(path, "wb");
    assert(f);
    assert(fwrite(buf, 1, FP_FAULT_SCREEN_BYTES, f) == FP_FAULT_SCREEN_BYTES);
    fclose(f);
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
    if (argc == 4 && strcmp(argv[1], "--dump") == 0) {
        dump(argv[2], hold);
        dump(argv[3], setup);
    }
    free(hold);
    free(setup);
    printf("setup_screen: all tests passed\n");
    return 0;
}
