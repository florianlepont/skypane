/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* HOST_TEST_PROFILES: second */
/* Host-side unit test for the whole-wake deadline arithmetic: expiry at
 * the microsecond boundary and the worst-case-wake macro.
 *
 *   cc -Wall -Wextra -std=c11 main/wake_deadline.c tests/test_wake_deadline.c \
 *      -o /tmp/twd && /tmp/twd
 */
#include <assert.h>
#include <stdio.h>

#include "../main/setup_gate.h"
#include "../main/wake_deadline.h"

static void expiry_is_exact_at_the_microsecond_boundary(void)
{
    uint64_t start = 1000000000ULL;
    uint32_t budget_s = 300;
    uint64_t budget_us = (uint64_t)budget_s * 1000000ULL;

    assert(fp_wake_deadline_expired(start + budget_us - 1, start,
                                    budget_s) == false);
    assert(fp_wake_deadline_expired(start + budget_us, start,
                                    budget_s) == true);
}

static void a_clock_that_has_not_advanced_never_expires(void)
{
    assert(fp_wake_deadline_expired(999, 1000, 300) == false);
}

static void a_zero_budget_expires_immediately(void)
{
    /* Zero seconds allowed means no time is allowed - expired at the
     * very start point. */
    assert(fp_wake_deadline_expired(1000, 1000, 0) == true);
}

static void wake_slice_caps_at_the_max_and_passes_through_below_it(void)
{
    assert(fp_wake_slice_s(90, 20) == 20);
    assert(fp_wake_slice_s(15, 20) == 15);
    assert(fp_wake_slice_s(0, 20) == 0);
}

static void a_zero_slice_max_means_unsliced(void)
{
    assert(fp_wake_slice_s(20, 0) == 20);
}

#ifndef CONFIG_FP_PANEL_7IN3E
static void worst_case_macro_matches_the_stacked_stage_budgets(void)
{
    /* 15 + 15 + 10 + 15 + 20 + 30 + 70 = 175, plus the guard wait; the
     * second 15 is the fallback join after a refused setup network. */
    assert(FP_WAKE_WORST_CASE_S(90) == 265);
    assert(FP_WAKE_WORST_CASE_S(0) == 175);
    /* The configured deadline (300 s, see validate.c's FP_SLEEP_S_MAX
     * neighbourhood / app_main.c's deadline constant) must exceed the
     * default-guard worst case with margin. */
    assert(300 > FP_WAKE_WORST_CASE_S(90));
}

static void ota_worst_case_macro_matches_its_own_stacked_stage_budgets(void)
{
    /* An OTA wake either restarts into the trial image or, when the
     * attempt fails, carries on with the normal poll in the same wake so
     * the glass gets the current picture back. The worst legitimate one
     * is that failing wake: Wi-Fi + SNTP + setup + display + guard + the
     * UPDATING-screen blit + a second Wi-Fi join + the firmware image
     * download, then the picture download and its blit. (The panel-guard
     * spacing owed before that second blit is at most
     * CONFIG_FP_MIN_REFRESH_SPACING_S and elapses during the OTA stage,
     * so it adds nothing to the stack.)
     * 15 + 15 + 10 + 15 + 20 + 90 + 70 + 15 + 90 + 30 + 70 = 440 (the
     * second 15 is the fallback join, which only the first join has). */
    assert(FP_WAKE_OTA_WORST_CASE_S(90) == 440);
    /* The successful-restart path is a prefix of the failing one. */
    assert(FP_WAKE_OTA_WORST_CASE_S(90) ==
           15 + 15 + 10 + 15 + 20 + 90 + 70 + 15 + 90 + FP_WAKE_STAGE_DOWNLOAD_S + FP_WAKE_STAGE_BLIT_S);
    /* The configured wake budget (460 s, CONFIG_SKYPANE_WAKE_BUDGET_S's
     * default) must exceed both worst cases - a healthy OTA wake and a
     * healthy normal wake must never trip their own device's deadline. */
    assert(FP_WAKE_OTA_WORST_CASE_S(90) < 460);
    assert(FP_WAKE_WORST_CASE_S(90) < 460);
}
#endif

#ifdef CONFIG_FP_PANEL_7IN3E
/* The 7.3" driver bounds three busy waits at 60 s each, plus an SPI
 * margin (formula-derived, unmeasured): B = 3 * 60 + 10 = 190 s. */
static void second_profile_worst_cases_fit_its_budget(void)
{
    const unsigned second_budget_s = 700; /* sdkconfig.second.defaults */

    assert(FP_WAKE_STAGE_BLIT_S == 190);
    /* normal = 195 + B, OTA = 300 + 2B, with the default guard wait 90. */
    assert(FP_WAKE_WORST_CASE_S(90) == 195 + 190 + 0 + 0);
    assert(FP_WAKE_OTA_WORST_CASE_S(90) == 300 + 2 * 190);
    assert(FP_WAKE_WORST_CASE_S(90) < second_budget_s);
    assert(FP_WAKE_OTA_WORST_CASE_S(90) < second_budget_s);
    assert(second_budget_s <= 900);
    /* Above the legacy values. */
    assert(FP_WAKE_WORST_CASE_S(90) > 250);
    assert(FP_WAKE_OTA_WORST_CASE_S(90) > 425);
}
#endif

/* The setup session's budget counts the guard wait, its own blit, the
 * access point up and down, the whole window and the hint screen's blit,
 * on either panel. */
static void setup_session_budget_covers_the_window_and_its_blit(void)
{
    const unsigned guard = 90, window = FP_SETUP_WINDOW_S;
    unsigned worst = FP_WAKE_SETUP_WORST_CASE_S(guard, window);
    assert(worst == guard + FP_WAKE_STAGE_BLIT_S + FP_WAKE_STAGE_AP_UP_S +
                        window + FP_WAKE_STAGE_AP_DOWN_S + FP_WAKE_STAGE_BLIT_S);
    assert(worst > window + FP_WAKE_STAGE_BLIT_S);
    assert(FP_WAKE_SETUP_BUDGET_S(guard, window) > worst);
#ifdef CONFIG_FP_PANEL_7IN3E
    assert(worst == 90 + 190 + 15 + 600 + 10 + 190);
#else
    assert(worst == 90 + 70 + 15 + 600 + 10 + 70);
#endif
}

int main(void)
{
    setup_session_budget_covers_the_window_and_its_blit();
    expiry_is_exact_at_the_microsecond_boundary();
    a_clock_that_has_not_advanced_never_expires();
    a_zero_budget_expires_immediately();
    wake_slice_caps_at_the_max_and_passes_through_below_it();
    a_zero_slice_max_means_unsliced();
#ifdef CONFIG_FP_PANEL_7IN3E
    second_profile_worst_cases_fit_its_budget();
#else
    assert(FP_WAKE_STAGE_BLIT_S == 70);
    worst_case_macro_matches_the_stacked_stage_budgets();
    ota_worst_case_macro_matches_its_own_stacked_stage_budgets();
#endif
    printf("wake_deadline: all cases pass\n");
    return 0;
}
