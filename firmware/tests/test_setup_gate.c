/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the setup-mode entry rule and its NVS blob.
 *
 *   cc -Wall -Wextra -std=c11 main/setup_gate.c tests/test_setup_gate.c \
 *      -o /tmp/tsg && /tmp/tsg
 */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/setup_gate.h"

#define T0 1796000000LL /* a valid clock, December 2026 */
#define HOUR 3600

static bool same_state(const fp_setup_state_t *a, const fp_setup_state_t *b)
{
    return a->auto_used == b->auto_used && a->assoc_fails == b->assoc_fails &&
           a->last_auto_unix == b->last_auto_unix && a->slept_s == b->slept_s;
}

/* One failing wake every interval_s for duration_s; returns the number of
 * automatic windows opened. Each window takes FP_SETUP_WINDOW_S. */
static int simulate_outage(fp_setup_state_t *st, fp_setup_event_t ev,
                           int64_t start, int64_t duration_s,
                           uint32_t interval_s, bool clock_ok)
{
    int opened = 0;
    for (int64_t t = start; t < start + duration_s; t += interval_s) {
        fp_setup_open_t o = fp_setup_gate_decide(st, ev, clock_ok ? t : 0);
        assert(o != FP_SETUP_OPEN_USER);
        if (o == FP_SETUP_OPEN_AUTO) {
            opened++;
        }
        fp_setup_gate_note_sleep(st, interval_s);
    }
    return opened;
}

static void router_outage_over_five_days_opens_three_windows(void)
{
    fp_setup_state_t st;
    fp_setup_state_init(&st);
    assert(simulate_outage(&st, FP_SETUP_EV_ASSOC_FAILED, T0, 5 * 86400LL,
                           30 * 60, true) == 3);
    assert(st.auto_used == 3);
}

static void windows_are_a_day_apart(void)
{
    fp_setup_state_t st;
    fp_setup_state_init(&st);
    assert(fp_setup_gate_decide(&st, FP_SETUP_EV_ASSOC_FAILED, T0) == FP_SETUP_STAY);
    assert(fp_setup_gate_decide(&st, FP_SETUP_EV_ASSOC_FAILED, T0) == FP_SETUP_STAY);
    assert(fp_setup_gate_decide(&st, FP_SETUP_EV_ASSOC_FAILED, T0) == FP_SETUP_OPEN_AUTO);
    assert(st.assoc_fails == 0 && st.last_auto_unix == T0);
    for (int i = 0; i < 3; i++) {
        assert(fp_setup_gate_decide(&st, FP_SETUP_EV_ASSOC_FAILED,
                                    T0 + 23 * HOUR) == FP_SETUP_STAY);
    }
    assert(fp_setup_gate_decide(&st, FP_SETUP_EV_ASSOC_FAILED,
                                T0 + 24 * HOUR) == FP_SETUP_OPEN_AUTO);
}

static void server_outage_opens_nothing(void)
{
    fp_setup_state_t st;
    fp_setup_state_init(&st);
    assert(simulate_outage(&st, FP_SETUP_EV_OTHER_FAILURE, T0, 5 * 86400LL,
                           30 * 60, true) == 0);
    /* Association failures broken up by a reachable access point never
     * make a streak of three. */
    for (int i = 0; i < 10; i++) {
        assert(fp_setup_gate_decide(&st, FP_SETUP_EV_ASSOC_FAILED, T0) == FP_SETUP_STAY);
        assert(fp_setup_gate_decide(&st, FP_SETUP_EV_ASSOC_FAILED, T0) == FP_SETUP_STAY);
        assert(fp_setup_gate_decide(&st, FP_SETUP_EV_OTHER_FAILURE, T0) == FP_SETUP_STAY);
    }
}

static void unprovisioned_frame_opens_at_once_then_by_budget(void)
{
    fp_setup_state_t st;
    fp_setup_state_init(&st);
    assert(fp_setup_gate_decide(&st, FP_SETUP_EV_UNPROVISIONED, 0) == FP_SETUP_OPEN_AUTO);
    assert(st.last_auto_unix == 0); /* fresh frame: no clock yet */
    assert(fp_setup_gate_decide(&st, FP_SETUP_EV_UNPROVISIONED, 0) == FP_SETUP_STAY);
    assert(simulate_outage(&st, FP_SETUP_EV_UNPROVISIONED, 0, 10 * 86400LL,
                           HOUR, false) == 2);
    assert(st.auto_used == FP_SETUP_AUTO_MAX);
}

static void clock_lost_mid_outage_still_spaces_windows(void)
{
    fp_setup_state_t st;
    fp_setup_state_init(&st);
    assert(simulate_outage(&st, FP_SETUP_EV_ASSOC_FAILED, T0, 2 * HOUR,
                           30 * 60, true) == 1);
    /* Battery swap: the clock reads 1970 from here on. */
    assert(simulate_outage(&st, FP_SETUP_EV_ASSOC_FAILED, 0, 20 * HOUR,
                           30 * 60, false) == 0);
    assert(simulate_outage(&st, FP_SETUP_EV_ASSOC_FAILED, 0, 5 * HOUR,
                           30 * 60, false) == 1);
}

static void key_always_opens_and_changes_nothing(void)
{
    fp_setup_state_t st, before;
    fp_setup_state_init(&st);
    st.auto_used = FP_SETUP_AUTO_MAX;
    st.assoc_fails = 2;
    before = st;
    assert(fp_setup_gate_decide(&st, FP_SETUP_EV_KEY_HELD, T0) == FP_SETUP_OPEN_USER);
    assert(same_state(&st, &before));
    assert(fp_setup_gate_decide(NULL, FP_SETUP_EV_KEY_HELD, T0) == FP_SETUP_STAY);
}

static void checkin_resets_the_budget(void)
{
    fp_setup_state_t st;
    fp_setup_state_init(&st);
    assert(simulate_outage(&st, FP_SETUP_EV_ASSOC_FAILED, T0, 5 * 86400LL,
                           30 * 60, true) == 3);
    assert(fp_setup_gate_decide(&st, FP_SETUP_EV_CHECKIN_OK, T0) == FP_SETUP_STAY);
    assert(st.auto_used == 0 && st.assoc_fails == 0 && st.slept_s == 0);
    assert(simulate_outage(&st, FP_SETUP_EV_ASSOC_FAILED, T0, 2 * HOUR,
                           30 * 60, true) == 1);
}

static void slept_saturates(void)
{
    fp_setup_state_t st;
    fp_setup_state_init(&st);
    fp_setup_gate_note_sleep(&st, UINT32_MAX - 5);
    fp_setup_gate_note_sleep(&st, 100);
    assert(st.slept_s == UINT32_MAX);
    fp_setup_gate_note_sleep(NULL, 1);
}

static void blob_round_trip_and_corruption(void)
{
    fp_setup_state_t a, b;
    uint8_t blob[FP_SETUP_BLOB_LEN];
    fp_setup_state_init(&a);
    a.auto_used = 2;
    a.assoc_fails = 1;
    a.last_auto_unix = T0;
    a.slept_s = 12345;
    assert(fp_setup_state_encode(&a, blob, sizeof blob) == FP_SETUP_BLOB_LEN);
    assert(fp_setup_state_encode(&a, blob, sizeof blob - 1) == 0);
    assert(fp_setup_state_decode(&b, blob, sizeof blob));
    assert(same_state(&a, &b));

    /* Missing key: a frame that never opened a window. */
    assert(fp_setup_state_decode(&b, NULL, 0));
    assert(b.auto_used == 0);

    /* Torn byte, wrong version, wrong length, out-of-range count: spent. */
    uint8_t bad[FP_SETUP_BLOB_LEN];
    memcpy(bad, blob, sizeof bad);
    bad[5] ^= 0x40;
    assert(!fp_setup_state_decode(&b, bad, sizeof bad));
    assert(b.auto_used == FP_SETUP_AUTO_MAX);
    assert(fp_setup_gate_decide(&b, FP_SETUP_EV_UNPROVISIONED, T0) == FP_SETUP_STAY);
    memcpy(bad, blob, sizeof bad);
    bad[0] = 9;
    assert(!fp_setup_state_decode(&b, bad, sizeof bad));
    assert(!fp_setup_state_decode(&b, blob, sizeof blob - 1));
    fp_setup_state_t over = a;
    over.auto_used = FP_SETUP_AUTO_MAX + 1;
    fp_setup_state_encode(&over, bad, sizeof bad);
    assert(!fp_setup_state_decode(&b, bad, sizeof bad));
}

int main(void)
{
    router_outage_over_five_days_opens_three_windows();
    windows_are_a_day_apart();
    server_outage_opens_nothing();
    unprovisioned_frame_opens_at_once_then_by_budget();
    clock_lost_mid_outage_still_spaces_windows();
    key_always_opens_and_changes_nothing();
    checkin_resets_the_budget();
    slept_saturates();
    blob_round_trip_and_corruption();
    printf("setup_gate: all cases pass\n");
    return 0;
}
