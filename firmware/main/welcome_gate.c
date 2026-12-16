/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "welcome_gate.h"

bool fp_welcome_should_draw(bool has_claim, bool needs_setup, bool shown)
{
    return has_claim && needs_setup && !shown;
}
