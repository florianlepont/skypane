/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the welcome screen (welcome_screen.c): the
 * render is deterministic, uses black, white, yellow and red only, has a
 * yellow switch inside a red ring, and differs from the setup hint screen
 * whose back it reuses. With --dump <out.bin> it writes the render on the
 * full panel for server/test_welcome_screen_mask.py.
 *
 *   cc -Wall -Wextra -std=c11 main/welcome_screen.c main/hold_screen.c \
 *      main/fault_screen.c main/setup_masks.c main/setup_window.c \
 *      main/setup_hint.c tests/test_welcome_screen.c -o /tmp/tws && /tmp/tws
 */
/* HOST_TEST_DEPS: hold_screen.c fault_screen.c setup_masks.c setup_window.c setup_hint.c */
/* HOST_TEST_PROFILES: second */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../main/fault_screen.h"
#include "../main/setup_hint.h"
#include "../main/welcome_screen.h"

static uint8_t nibble_at(const uint8_t *buf, int row, int col)
{
    uint8_t byte = buf[(size_t)row * (FP_FAULT_SCREEN_WIDTH / 2) + col / 2];
    return (col & 1) == 0 ? (uint8_t)(byte >> 4) : (uint8_t)(byte & 0x0F);
}

int main(int argc, char **argv)
{
    uint8_t *a = malloc(FP_FAULT_SCREEN_BYTES);
    uint8_t *b = malloc(FP_FAULT_SCREEN_BYTES);
    assert(a && b);
    memset(a, 0x00, FP_FAULT_SCREEN_BYTES);
    memset(b, 0xAA, FP_FAULT_SCREEN_BYTES);
    fp_welcome_screen_render(a, NULL, NULL);
    fp_welcome_screen_render(b, NULL, NULL);
    assert(memcmp(a, b, FP_FAULT_SCREEN_BYTES) == 0);

    long counts[16] = {0};
    long yellow_x = 0;
    long yellow_y = 0;
    long red_x = 0;
    long red_y = 0;
    for (int row = 0; row < FP_FAULT_SCREEN_HEIGHT; row++) {
        for (int col = 0; col < FP_FAULT_SCREEN_WIDTH; col++) {
            uint8_t n = nibble_at(a, row, col);
            assert(n <= 0x3);
            counts[n]++;
            if (n == 0x2) {
                yellow_x += col;
                yellow_y += row;
            } else if (n == 0x3) {
                red_x += col;
                red_y += row;
            }
        }
    }
    assert(counts[0x2] > 50 && counts[0x3] > 200);
    /* The ring is centred on the switch, within two pixels. */
    long dx = red_x / counts[0x3] - yellow_x / counts[0x2];
    long dy = red_y / counts[0x3] - yellow_y / counts[0x2];
    assert(dx >= -2 && dx <= 2 && dy >= -2 && dy <= 2);

    fp_setup_hint_render(b, FP_SETUP_LANG_FR, NULL, NULL);
    assert(memcmp(a, b, FP_FAULT_SCREEN_BYTES) != 0);

    if (argc == 3 && strcmp(argv[1], "--dump") == 0) {
        FILE *f = fopen(argv[2], "wb");
        assert(f);
        assert(fwrite(a, 1, FP_FAULT_SCREEN_BYTES, f) == FP_FAULT_SCREEN_BYTES);
        fclose(f);
    }
    free(a);
    free(b);
    printf("welcome_screen: all tests passed\n");
    return 0;
}
