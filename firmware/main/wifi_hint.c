/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "wifi_hint.h"

uint8_t fp_wifi_hint_channel(const fp_wifi_hint_t *hint)
{
    if (hint == 0 || hint->valid != FP_WIFI_HINT_VALID) {
        return 0;
    }
    if (hint->channel < FP_WIFI_HINT_CHANNEL_MIN ||
        hint->channel > FP_WIFI_HINT_CHANNEL_MAX) {
        return 0;
    }
    return hint->channel;
}

void fp_wifi_hint_clear(fp_wifi_hint_t *hint)
{
    hint->valid = 0;
    hint->channel = 0;
}

void fp_wifi_hint_record(fp_wifi_hint_t *hint, int channel)
{
    if (channel < FP_WIFI_HINT_CHANNEL_MIN ||
        channel > FP_WIFI_HINT_CHANNEL_MAX) {
        fp_wifi_hint_clear(hint);
        return;
    }
    hint->valid = FP_WIFI_HINT_VALID;
    hint->channel = (uint8_t)channel;
}
