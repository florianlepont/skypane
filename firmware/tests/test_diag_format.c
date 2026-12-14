/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the X-Diag formatter. The cross-check against
 * the server parser is server/test_diag_firmware_agreement.py; this file
 * covers the C-only edges (small buffers, NULL input, ring overflow).
 *
 *   cc -Wall -Wextra -std=c11 main/diag_format.c tests/test_diag_format.c \
 *      -o /tmp/tdf && /tmp/tdf
 */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/diag_format.h"

static void every_field_in_grammar_order(void)
{
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_t d = fp_diag_unknown();
    d.crash_stage = "wifi"; d.reset_reason = 4; d.reset_count = 1;
    d.heap_min = 100; d.psram_min = 200; d.wifi_reason = 201;
    d.wifi_channel = 11; d.panel_busy = 2; d.panel_driver = 3;
    d.wifi_refused = 15; d.wifi_new = 1;
    d.ring_len = 1; d.ring_step[0] = "http"; d.ring_backoff[0] = 5;
    size_t n = fp_diag_format(out, sizeof out, &d);
    assert(strcmp(out, "v=1;cs=wifi;rr=4;rc=1;hi=100;hp=200;wr=201;ch=11;"
                       "pb=2;pd=3;wf=15;wn=1;fw=http:5") == 0);
    assert(n == strlen(out));
}

static void unknown_fields_are_left_out(void)
{
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_t d = fp_diag_unknown();
    d.wifi_channel = 6;
    fp_diag_format(out, sizeof out, &d);
    assert(strcmp(out, "v=1;ch=6") == 0);
}

static void numbers_are_clamped_to_the_server_bounds(void)
{
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_t d = fp_diag_unknown();
    d.reset_reason = 99; d.wifi_channel = 200; d.panel_busy = 1000000;
    fp_diag_format(out, sizeof out, &d);
    assert(strcmp(out, "v=1;rr=31;ch=14;pb=65535") == 0);
}

static void a_full_ring_sends_the_newest_four_oldest_first(void)
{
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_t d = fp_diag_unknown();
    int i;
    d.ring_len = FP_DIAG_RING_IN;
    for (i = 0; i < FP_DIAG_RING_IN; i++) {
        d.ring_step[i] = FP_DIAG_STEPS[i];
        d.ring_backoff[i] = i;
    }
    fp_diag_format(out, sizeof out, &d);
    assert(strcmp(out, "v=1;fw=download:4,verify:5,blit:6,auth:7") == 0);
}

static void an_overlong_ring_length_is_capped(void)
{
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_t d = fp_diag_unknown();
    d.ring_len = 1000;
    d.ring_step[0] = "wifi";
    d.ring_backoff[0] = 1;
    fp_diag_format(out, sizeof out, &d);
    assert(strcmp(out, "v=1;fw=wifi:1") == 0);
}

static void a_token_outside_the_vocabulary_is_never_written(void)
{
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_t d = fp_diag_unknown();
    d.crash_stage = "MyHomeWifi";
    d.ring_len = 1; d.ring_step[0] = "aa:bb:cc:dd:ee:ff"; d.ring_backoff[0] = 1;
    fp_diag_format(out, sizeof out, &d);
    assert(strcmp(out, "v=1") == 0);
}

static void a_small_buffer_keeps_whole_keys_only(void)
{
    char out[12];
    fp_diag_t d = fp_diag_unknown();
    d.reset_reason = 4; d.heap_min = 123456;
    size_t n = fp_diag_format(out, sizeof out, &d);
    assert(strcmp(out, "v=1;rr=4") == 0);
    assert(n == 8);
}

static void null_input_writes_an_empty_string(void)
{
    char out[8] = "junk";
    assert(fp_diag_format(out, sizeof out, NULL) == 0);
    assert(out[0] == '\0');
    assert(fp_diag_format(NULL, 0, NULL) == 0);
}

static void the_worst_case_fits_the_cap(void)
{
    char out[FP_DIAG_MAX_LEN + 1];
    fp_diag_t d = fp_diag_unknown();
    int i;
    d.crash_stage = "deadline";
    d.reset_reason = d.reset_count = d.heap_min = d.psram_min = 1LL << 40;
    d.wifi_reason = d.wifi_channel = d.panel_busy = d.panel_driver = 1LL << 40;
    d.ring_len = FP_DIAG_RING_IN;
    for (i = 0; i < FP_DIAG_RING_IN; i++) {
        d.ring_step[i] = "deadline";
        d.ring_backoff[i] = 1LL << 40;
    }
    assert(fp_diag_format(out, sizeof out, &d) <= FP_DIAG_MAX_LEN);
}

int main(void)
{
    every_field_in_grammar_order();
    unknown_fields_are_left_out();
    numbers_are_clamped_to_the_server_bounds();
    a_full_ring_sends_the_newest_four_oldest_first();
    an_overlong_ring_length_is_capped();
    a_token_outside_the_vocabulary_is_never_written();
    a_small_buffer_keeps_whole_keys_only();
    null_input_writes_an_empty_string();
    the_worst_case_fits_the_cap();
    printf("test_diag_format: all passed\n");
    return 0;
}
