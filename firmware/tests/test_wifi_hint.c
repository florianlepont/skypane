/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the Wi-Fi channel hint record: validity, range,
 * clearing and the size bound that keeps the record from holding anything
 * but a validity word and a channel byte.
 *
 *   cc main/wifi_hint.c tests/test_wifi_hint.c -o /tmp/twh && /tmp/twh
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../main/wifi_hint.h"

static int failures;

static void check(int ok, const char *what)
{
    if (!ok) {
        fprintf(stderr, "test_wifi_hint: FAIL %s\n", what);
        failures++;
    }
}

static void test_fresh_record_is_no_hint(void)
{
    fp_wifi_hint_t zeroed;
    memset(&zeroed, 0, sizeof zeroed);
    check(fp_wifi_hint_channel(&zeroed) == 0, "zeroed record gives 0");

    fp_wifi_hint_t ones;
    memset(&ones, 0xFF, sizeof ones);
    check(fp_wifi_hint_channel(&ones) == 0, "all-ones record gives 0");
}

static void test_record_and_read_back(void)
{
    fp_wifi_hint_t h;
    memset(&h, 0, sizeof h);
    fp_wifi_hint_record(&h, 6);
    check(fp_wifi_hint_channel(&h) == 6, "recorded channel 6 reads back");
    fp_wifi_hint_record(&h, 1);
    check(fp_wifi_hint_channel(&h) == 1, "lowest channel 1 accepted");
    fp_wifi_hint_record(&h, 13);
    check(fp_wifi_hint_channel(&h) == 13, "highest channel 13 accepted");
}

static void test_out_of_range_is_refused(void)
{
    static const int bad[] = {-1, 0, 14, 36, 255, 256, 100000};
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        fp_wifi_hint_t h;
        memset(&h, 0, sizeof h);
        fp_wifi_hint_record(&h, 6);
        fp_wifi_hint_record(&h, bad[i]);
        check(fp_wifi_hint_channel(&h) == 0,
              "an out-of-range channel leaves no hint");
    }
}

static void test_wrong_validity_word_gives_no_hint(void)
{
    fp_wifi_hint_t h;
    memset(&h, 0, sizeof h);
    fp_wifi_hint_record(&h, 11);
    h.valid ^= 1u;
    check(fp_wifi_hint_channel(&h) == 0, "corrupted validity word gives 0");
    h.valid = 0;
    check(fp_wifi_hint_channel(&h) == 0, "zero validity word gives 0");
}

static void test_clear_forgets_the_channel(void)
{
    fp_wifi_hint_t h;
    memset(&h, 0, sizeof h);
    fp_wifi_hint_record(&h, 6);
    fp_wifi_hint_clear(&h);
    check(fp_wifi_hint_channel(&h) == 0, "cleared record gives 0");
    check(h.channel == 0, "cleared record holds no channel byte");
    fp_wifi_hint_clear(&h);
    check(fp_wifi_hint_channel(&h) == 0, "clearing twice stays cleared");
    fp_wifi_hint_record(&h, 3);
    check(fp_wifi_hint_channel(&h) == 3, "a cleared record can record again");
}

static void test_validity_word_is_not_a_blank_memory_pattern(void)
{
    check(FP_WIFI_HINT_VALID != 0u, "validity word is not all zeros");
    check(FP_WIFI_HINT_VALID != 0xFFFFFFFFu, "validity word is not all ones");
    check(FP_WIFI_HINT_VALID != 0xA5A5A5A5u && FP_WIFI_HINT_VALID != 0x5A5A5A5Au,
          "validity word is not a common fill pattern");
}

static void test_record_holds_only_a_word_and_a_channel(void)
{
    check(sizeof(fp_wifi_hint_t) <= 8u, "record is at most 8 bytes");
}

int main(void)
{
    test_fresh_record_is_no_hint();
    test_record_and_read_back();
    test_out_of_range_is_refused();
    test_wrong_validity_word_gives_no_hint();
    test_clear_forgets_the_channel();
    test_validity_word_is_not_a_blank_memory_pattern();
    test_record_holds_only_a_word_and_a_channel();
    if (failures != 0) {
        fprintf(stderr, "test_wifi_hint: %d failure(s)\n", failures);
        return 1;
    }
    printf("test_wifi_hint: all checks passed\n");
    return 0;
}
