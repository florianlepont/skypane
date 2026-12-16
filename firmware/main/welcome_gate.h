/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Whether this wake draws the welcome screen (welcome_screen.h) and goes
 * to sleep until the frame is switched on again. Only a frame prepared for
 * the getting-started wizard (it holds a claim token), with no network to
 * join yet, that has not drawn it before: the end of its preparation. Its
 * next power-on finds the flag set and, with no network, opens the Wi-Fi
 * setup screen as any frame with no network does. Pure C11, no ESP-IDF:
 * compiled and asserted on a host by firmware/tests/test_welcome_gate.c. */
#pragma once

#include <stdbool.h>

/* True when the claim token is present and valid, the frame has no network
 * to join and the welcome flag is not set. An unreadable flag reads as set
 * (never draw twice); an unreadable token reads as absent. */
bool fp_welcome_should_draw(bool has_claim, bool needs_setup, bool shown);
