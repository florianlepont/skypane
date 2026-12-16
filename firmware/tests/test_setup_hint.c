/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the setup hint screen (setup_hint.c): the
 * render is deterministic, uses only black and white, carries every ink
 * pixel of its committed masks, differs between languages and from the NO
 * CONNECTION screen. With --dump <out.bin> it writes the French render on
 * the full panel for server/test_setup_hint_mask.py.
 *
 *   cc -Wall -Wextra -std=c11 main/setup_hint.c main/hold_screen.c \
 *      main/fault_screen.c main/setup_masks.c main/setup_window.c \
 *      tests/test_setup_hint.c -o /tmp/tsh && /tmp/tsh
 */
/* HOST_TEST_DEPS: hold_screen.c fault_screen.c setup_masks.c setup_window.c */
/* HOST_TEST_PROFILES: second */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../main/fault_screen.h"
#include "../main/setup_hint.h"

static uint8_t nibble_at(const uint8_t *buf, int row, int col)
{
    uint8_t byte = buf[(size_t)row * (FP_FAULT_SCREEN_WIDTH / 2) + col / 2];
    return (col & 1) == 0 ? (uint8_t)(byte >> 4) : (uint8_t)(byte & 0x0F);
}

static bool bit_of(const fp_hold_mask_t *m, int col, int row)
{
    int mx = col - m->x;
    int my = row - m->y;
    if (mx < 0 || mx >= m->w || my < 0 || my >= m->h) {
        return false;
    }
    return (m->bits[my * m->stride + mx / 8] & (0x80 >> (mx % 8))) != 0;
}

static bool part_bit(fp_setup_part_t part, int col, int row)
{
    return bit_of(fp_setup_mask(part, FP_SETUP_LANG_FR), col, row);
}

/* The colour the hint screen must have at (col, row) where a part inks
 * it, the later stamps winning; -1 where only the field shows. */
static int expected_nibble(int col, int row)
{
    if (part_bit(FP_SETUP_PART_KEYS, col, row)) {
        return 0x3;
    }
    if (part_bit(FP_SETUP_PART_BACK_INK, col, row)) {
        return 0x0;
    }
    if (part_bit(FP_SETUP_PART_BACK, col, row) || part_bit(FP_SETUP_PART_ICON, col, row) ||
        part_bit(FP_SETUP_PART_HINT, col, row)) {
        return 0x1;
    }
    return -1;
}

int main(int argc, char **argv)
{
    uint8_t *a = malloc(FP_FAULT_SCREEN_BYTES);
    uint8_t *b = malloc(FP_FAULT_SCREEN_BYTES);
    assert(a && b);
    memset(a, 0x00, FP_FAULT_SCREEN_BYTES);
    memset(b, 0xAA, FP_FAULT_SCREEN_BYTES);
    fp_setup_hint_render(a, FP_SETUP_LANG_FR, NULL, NULL);
    fp_setup_hint_render(b, FP_SETUP_LANG_FR, NULL, NULL);
    assert(memcmp(a, b, FP_FAULT_SCREEN_BYTES) == 0);

    long ink = 0;
    long red = 0;
    for (int row = 0; row < FP_FAULT_SCREEN_HEIGHT; row++) {
        for (int col = 0; col < FP_FAULT_SCREEN_WIDTH; col++) {
            uint8_t n = nibble_at(a, row, col);
            assert(n == 0x0 || n == 0x1 || n == 0x3);
            int want = expected_nibble(col, row);
            if (want >= 0) {
                assert(n == (uint8_t)want);
                ink++;
            }
            red += n == 0x3;
        }
    }
    assert(ink > 1000);
    assert(red > 100);

    fp_setup_hint_render(b, FP_SETUP_LANG_EN, NULL, NULL);
    assert(memcmp(a, b, FP_FAULT_SCREEN_BYTES) != 0);
    fp_fault_screen_render(b, NULL, NULL);
    assert(memcmp(a, b, FP_FAULT_SCREEN_BYTES) != 0);

    if (argc == 3 && strcmp(argv[1], "--dump") == 0) {
        FILE *f = fopen(argv[2], "wb");
        assert(f);
        assert(fwrite(a, 1, FP_FAULT_SCREEN_BYTES, f) == FP_FAULT_SCREEN_BYTES);
        fclose(f);
    }
    free(a);
    free(b);
    printf("setup_hint: all tests passed\n");
    return 0;
}
