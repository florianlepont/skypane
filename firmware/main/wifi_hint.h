/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The Wi-Fi channel hint: the one number a wake keeps so the next wake can
 * start its scan on the channel the last good join used.
 *
 * The record is deliberately too small to hold anything else: a validity word
 * and the channel byte, bounded by the size assertion below. Nothing that
 * identifies the network or its access point is kept, logged or sent, because
 * the repository is public and the telemetry rules forbid it. The hint only
 * chooses where the scan starts; the network name and password still decide
 * what is joined, and a wrong channel costs only the normal scan. No ESP-IDF
 * include, so the rules are host-tested; wifi.c owns the RTC-memory instance. */
#pragma once
#include <stdint.h>

/* Not the all-zero and not the all-one pattern: blank or freshly powered RTC
 * memory must never read as a valid hint. */
#define FP_WIFI_HINT_VALID 0x57464348u

#define FP_WIFI_HINT_CHANNEL_MIN 1
#define FP_WIFI_HINT_CHANNEL_MAX 13

typedef struct {
    uint32_t valid;   /* FP_WIFI_HINT_VALID while channel is meaningful */
    uint8_t channel;  /* 1 to 13, or 0 for none */
} fp_wifi_hint_t;

_Static_assert(sizeof(fp_wifi_hint_t) <= 8,
               "the hint record must hold only a validity word and a channel");

/* The channel to start the scan on, or 0 for no hint (blank, cleared,
 * corrupted or out-of-range record). */
uint8_t fp_wifi_hint_channel(const fp_wifi_hint_t *hint);

/* Remembers the channel of a good join. A value outside 1 to 13 leaves no
 * hint rather than a wrong one. */
void fp_wifi_hint_record(fp_wifi_hint_t *hint, int channel);

/* Forgets the channel. */
void fp_wifi_hint_clear(fp_wifi_hint_t *hint);
