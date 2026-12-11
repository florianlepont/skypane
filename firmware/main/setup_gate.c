/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_gate.h"

#include <string.h>

#define SETUP_BLOB_VERSION 1u

void fp_setup_state_init(fp_setup_state_t *st)
{
    if (st) {
        memset(st, 0, sizeof(*st));
    }
}

static bool clock_valid(int64_t unix_time)
{
    return unix_time >= FP_SETUP_CLOCK_VALID_FROM;
}

/* Either evidence of a full spacing is enough: the clock when it is valid
 * on both ends, or the timer sleep counted since the last window, which
 * survives a power loss that resets the clock. */
static bool spacing_elapsed(const fp_setup_state_t *st, int64_t now_unix)
{
    if (st->auto_used == 0) {
        return true;
    }
    if (st->slept_s >= FP_SETUP_SPACING_S) {
        return true;
    }
    return clock_valid(now_unix) && clock_valid(st->last_auto_unix) &&
           now_unix - st->last_auto_unix >= (int64_t)FP_SETUP_SPACING_S;
}

static fp_setup_open_t try_auto(fp_setup_state_t *st, int64_t now_unix)
{
    if (st->auto_used >= FP_SETUP_AUTO_MAX || !spacing_elapsed(st, now_unix)) {
        return FP_SETUP_STAY;
    }
    st->auto_used++;
    st->assoc_fails = 0;
    st->last_auto_unix = clock_valid(now_unix) ? now_unix : 0;
    st->slept_s = 0;
    return FP_SETUP_OPEN_AUTO;
}

fp_setup_open_t fp_setup_gate_decide(fp_setup_state_t *st,
                                     fp_setup_event_t ev, int64_t now_unix)
{
    if (!st) {
        return FP_SETUP_STAY;
    }
    switch (ev) {
    case FP_SETUP_EV_UNPROVISIONED:
        return try_auto(st, now_unix);
    case FP_SETUP_EV_ASSOC_FAILED:
        if (st->assoc_fails < UINT8_MAX) {
            st->assoc_fails++;
        }
        if (st->assoc_fails < FP_SETUP_ASSOC_FAILS) {
            return FP_SETUP_STAY;
        }
        return try_auto(st, now_unix);
    case FP_SETUP_EV_OTHER_FAILURE:
        st->assoc_fails = 0;
        return FP_SETUP_STAY;
    case FP_SETUP_EV_CHECKIN_OK:
        fp_setup_state_init(st);
        return FP_SETUP_STAY;
    case FP_SETUP_EV_KEY_HELD:
        return FP_SETUP_OPEN_USER;
    }
    return FP_SETUP_STAY;
}

void fp_setup_gate_note_sleep(fp_setup_state_t *st, uint32_t sleep_s)
{
    if (!st) {
        return;
    }
    uint32_t room = UINT32_MAX - st->slept_s;
    st->slept_s += sleep_s < room ? sleep_s : room;
}

/* CRC-32 (IEEE 802.3, reflected, init and final xor 0xFFFFFFFF), the same
 * as diag_ring.c's. */
static uint32_t crc32(const uint8_t *p, size_t n)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < n; i++) {
        crc ^= p[i];
        for (int b = 0; b < 8; b++) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

static void put_le(uint8_t *p, uint64_t v, int n)
{
    for (int i = 0; i < n; i++) {
        p[i] = (uint8_t)(v >> (8 * i));
    }
}

static uint64_t get_le(const uint8_t *p, int n)
{
    uint64_t v = 0;
    for (int i = 0; i < n; i++) {
        v |= (uint64_t)p[i] << (8 * i);
    }
    return v;
}

size_t fp_setup_state_encode(const fp_setup_state_t *st, uint8_t *out,
                             size_t cap)
{
    if (!st || !out || cap < FP_SETUP_BLOB_LEN) {
        return 0;
    }
    out[0] = SETUP_BLOB_VERSION;
    out[1] = st->auto_used;
    out[2] = st->assoc_fails;
    out[3] = 0;
    put_le(out + 4, (uint64_t)st->last_auto_unix, 8);
    put_le(out + 12, st->slept_s, 4);
    put_le(out + 16, crc32(out, 16), 4);
    return FP_SETUP_BLOB_LEN;
}

static void spent(fp_setup_state_t *st)
{
    fp_setup_state_init(st);
    st->auto_used = FP_SETUP_AUTO_MAX;
}

bool fp_setup_state_decode(fp_setup_state_t *st, const uint8_t *blob,
                           size_t len)
{
    if (!st) {
        return false;
    }
    if (len == 0) {
        fp_setup_state_init(st);
        return true;
    }
    if (!blob || len != FP_SETUP_BLOB_LEN || blob[0] != SETUP_BLOB_VERSION ||
        get_le(blob + 16, 4) != crc32(blob, 16) ||
        blob[1] > FP_SETUP_AUTO_MAX) {
        spent(st);
        return false;
    }
    st->auto_used = blob[1];
    st->assoc_fails = blob[2];
    st->last_auto_unix = (int64_t)get_le(blob + 4, 8);
    st->slept_s = (uint32_t)get_le(blob + 12, 4);
    return true;
}
