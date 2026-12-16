/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The welcome screen at the end of a wizard frame's preparation
 * (welcome_gate.h decides, welcome_screen.h draws). */
#pragma once

#include <stdbool.h>

/* True when this wake draws the welcome screen: a valid claim token in the
 * secret partition, no network to join, welcome flag not set. Reads NVS
 * only; never logs the token. */
bool fp_welcome_due(void);

/* Draws the welcome screen in the frame's window and sets the welcome flag,
 * even when the panel could not draw it, so a frame never shows it twice.
 * The caller then sleeps with no timer. */
void fp_welcome_show(void);
