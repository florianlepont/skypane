/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the welcome gate (welcome_gate.c) and the claim
 * token shape it relies on (validate.c fp_claim_token_valid).
 *
 *   cc -Wall -Wextra -std=c11 main/welcome_gate.c main/validate.c \
 *      tests/test_welcome_gate.c -o /tmp/twg && /tmp/twg
 */
/* HOST_TEST_DEPS: validate.c */
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>

#include "../main/validate.h"
#include "../main/welcome_gate.h"

static void gate_cases(void)
{
    /* End of a wizard frame's preparation: draw. */
    assert(fp_welcome_should_draw(true, true, false));
    /* Already drawn: the power-on goes on to Wi-Fi setup. */
    assert(!fp_welcome_should_draw(true, true, true));
    /* A frame not prepared for the wizard never draws it. */
    assert(!fp_welcome_should_draw(false, true, false));
    /* A frame with a network (prepared with one, or set up) never does. */
    assert(!fp_welcome_should_draw(true, false, false));
    assert(!fp_welcome_should_draw(false, false, true));
}

static void claim_cases(void)
{
    assert(fp_claim_token_valid("ABCDEFGHIJKLMNOPQRSTUVWXY2"));
    assert(fp_claim_token_valid("22222222222222222222222222"));
    assert(!fp_claim_token_valid(NULL));
    assert(!fp_claim_token_valid(""));
    assert(!fp_claim_token_valid("ABCDEFGHIJKLMNOPQRSTUVWXY"));   /* 25 */
    assert(!fp_claim_token_valid("ABCDEFGHIJKLMNOPQRSTUVWXY23")); /* 27 */
    assert(!fp_claim_token_valid("abcdefghijklmnopqrstuvwxy2"));  /* lower case */
    assert(!fp_claim_token_valid("ABCDEFGHIJKLMNOPQRSTUVWXY1"));  /* 1 not base32 */
    assert(!fp_claim_token_valid("ABCDEFGHIJKLMNOPQRSTUVWXY="));  /* padding */
}

int main(void)
{
    gate_cases();
    claim_cases();
    printf("welcome_gate: all tests passed\n");
    return 0;
}
