/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "usb_hold.h"

fp_usb_hold_step_t fp_usb_hold_step(bool host_connected, uint32_t planned_s,
                                    uint32_t waited_s)
{
    fp_usb_hold_step_t step;
    if (host_connected && waited_s < planned_s) {
        step.keep_waiting = true;
        step.sleep_s = 0;
        return step;
    }
    step.keep_waiting = false;
    uint32_t left = waited_s < planned_s ? planned_s - waited_s : 0;
    step.sleep_s = left < FP_USB_HOLD_MIN_SLEEP_S ? FP_USB_HOLD_MIN_SLEEP_S
                                                  : left;
    return step;
}
