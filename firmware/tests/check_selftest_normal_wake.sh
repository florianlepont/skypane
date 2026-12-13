#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# Structural guard: the first-start self-test cannot reach a normal wake.
# The host tests prove the gate's decision; this proves the code around it is
# wired so that decision comes first. It reads the C sources, with comments
# removed and each rule scoped to one function body, so a name in one function
# cannot satisfy a rule about another. It fails when:
#
#   1. app_main.c holds anything but exactly one call of the run function, or
#      the call is not after the boot counter and the battery read and before
#      the wake checkpoint and the poll;
#   2. the run function's first statement is not the first-stage gate, any
#      flash, ADC, radio or panel stage comes before the second-stage check,
#      the stages are out of order, or selftest.c exports anything but the
#      run function;
#   3. the Wi-Fi scan summary in wifi.c names a network-name field, joins a
#      network or does not stop the radio;
#   4. the request read in enrol_secret.c writes, sets, erases or commits
#      anything, or selftest.c names the secret partition at all;
#   5. any file other than app_main.c and selftest.c includes selftest.h;
#   6. selftest.c holds a battery range, spread limit, sample count or display
#      timeout of its own (any value of the board sets in selftest_format.h),
#      names a board set directly, or does not take the set from the selector;
#   7. the probe of the 13.3-inch driver is called other than once, from the
#      display contact function after the driver's init, under the condition
#      that excludes the 7.3-inch build, with the display contact reached only
#      after the second-stage check; or its name is mentioned in a comment;
#   8. selftest.c prints through anything but one plain printf, logs, or
#      sleeps lightly.
#
# Usage: firmware/tests/check_selftest_normal_wake.sh
# FP_GUARD_MAIN_DIR overrides the directory of the sources (for the guard's
# own mutation proofs); it defaults to firmware/main.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
MAIN="${FP_GUARD_MAIN_DIR:-${SCRIPT_DIR}/../main}"
fail=0

bad() {
    echo "selftest-normal-wake: FAIL: $1" >&2
    fail=1
}

for f in app_main.c selftest.c selftest.h selftest_format.h wifi.c enrol_secret.c; do
    [ -f "${MAIN}/${f}" ] || { echo "selftest-normal-wake: FAIL: missing ${MAIN}/${f}" >&2; exit 1; }
done

WORK=$(mktemp -d)
trap 'rm -rf "${WORK}"' EXIT INT TERM

# Source without comments, the same line numbers (a removed comment leaves
# an empty line behind).
strip() {
    awk '
        BEGIN { inside = 0 }
        {
            line = $0; out = ""; i = 1; n = length(line)
            while (i <= n) {
                two = substr(line, i, 2)
                if (inside) {
                    if (two == "*/") { inside = 0; i += 2 } else { i++ }
                } else if (two == "/*") { inside = 1; i += 2 }
                else if (two == "//") { break }
                else { out = out substr(line, i, 1); i++ }
            }
            print out
        }' "$1"
}

strip "${MAIN}/app_main.c" >"${WORK}/app_main.c"
strip "${MAIN}/selftest.c" >"${WORK}/selftest.c"
strip "${MAIN}/wifi.c" >"${WORK}/wifi.c"
strip "${MAIN}/enrol_secret.c" >"${WORK}/enrol_secret.c"

# body FILE NAME: "<line>:<text>" for the definition of NAME, from its
# signature line to the closing brace in column 0.
body() {
    awk -v name="$2" '
        !started && $0 ~ ("^[A-Za-z_][^;]*[ *]" name "\\(") && $0 !~ /;[ \t]*$/ { started = 1 }
        started { print NR ":" $0; if ($0 == "}") exit }' "$1"
}

# first_line BODY PATTERN: the line number of the first line matching an
# extended regular expression, or empty.
first_line() {
    printf '%s\n' "$1" | grep -E -m1 "^[0-9]+:.*$2" | sed 's/:.*//' || true
}

# 1. The call in app_main.c.
calls=$(grep -c 'fp_selftest_run_if_first_start(' "${WORK}/app_main.c" || true)
if [ "${calls}" != 1 ]; then
    bad "app_main.c must call fp_selftest_run_if_first_start exactly once (found ${calls})"
else
    am=$(body "${WORK}/app_main.c" "app_main")
    l_call=$(first_line "${am}" 'fp_selftest_run_if_first_start\(')
    l_count=$(first_line "${am}" '= nvs_increment_boot_count\(')
    l_batt=$(first_line "${am}" 'fp_battery_mv\(\);')
    l_check=$(first_line "${am}" 'fp_wake_checkpoint\(\);')
    l_poll=$(first_line "${am}" 'fp_poll_once\(')
    if [ -z "${l_call}" ] || [ -z "${l_count}" ] || [ -z "${l_batt}" ] ||
       [ -z "${l_check}" ] || [ -z "${l_poll}" ]; then
        bad "app_main(): could not find the call, the boot counter, the battery read, the wake checkpoint or the poll"
    elif [ "${l_call}" -le "${l_count}" ] || [ "${l_call}" -le "${l_batt}" ] ||
         [ "${l_call}" -ge "${l_check}" ] || [ "${l_call}" -ge "${l_poll}" ]; then
        bad "the self-test call must sit after the boot counter and the battery read and before the wake checkpoint and the poll"
    fi
fi

# 2. The gate in the run function.
run=$(body "${WORK}/selftest.c" "fp_selftest_run_if_first_start")
if [ -z "${run}" ]; then
    bad "selftest.c has no fp_selftest_run_if_first_start definition"
else
    l_gate=$(first_line "${run}" 'fp_selftest_first_start\(boot_count\)')
    first_stmt=$(printf '%s\n' "${run}" | sed -n '3p')
    case "${first_stmt}" in
        *'fp_selftest_first_start(boot_count)'*) ;;
        *) bad "the first statement of fp_selftest_run_if_first_start must be the first-stage gate (got: ${first_stmt:-nothing})" ;;
    esac
    prev=${l_gate:-0}
    for stage in 'second_stage_passes\(' 'fp_selftest_board\(' 'battery_check\(' 'wifi_check\(' 'display_check\(' 'record_done\(' 'print_result\('; do
        l=$(first_line "${run}" "${stage}")
        if [ -z "${l}" ]; then
            bad "fp_selftest_run_if_first_start does not reach ${stage%\\(}"
        elif [ "${l}" -le "${prev}" ]; then
            bad "${stage%\\(} is not after the previous stage in fp_selftest_run_if_first_start (gate, second stage, board, battery, wifi, display, record, print)"
        else
            prev=${l}
        fi
    done
    # Nothing that does I/O may precede the gate.
    if [ -n "${l_gate}" ]; then
        before=$(printf '%s\n' "${run}" | awk -F: -v g="${l_gate}" '$1 < g' | sed 's/^[0-9]*://')
        if printf '%s\n' "${before}" | tail -n +3 | grep -Eq '(nvs_|fp_battery_|fp_wifi_|fp_selftest_request_load|epd_|gpio_|esp_timer|[a-z_]+_check\(|second_stage_passes|display_contact)'; then
            bad "a flash, ADC, radio or panel call precedes the first-stage gate"
        fi
    fi
fi
exports=$(grep -E '^[A-Za-z_][A-Za-z0-9_ *]* [*]?[A-Za-z_0-9]+\(' "${WORK}/selftest.c" |
          grep -v '^static ' | grep -v ';[[:space:]]*$' | grep -v '^#' || true)
if [ "$(printf '%s' "${exports}" | grep -c .)" != 1 ] ||
   ! printf '%s\n' "${exports}" | grep -q 'fp_selftest_run_if_first_start('; then
    bad "selftest.c must define exactly one non-static function, fp_selftest_run_if_first_start (found: ${exports:-none})"
fi

# 3. The scan summary reads no network name.
scan=$(body "${WORK}/wifi.c" "fp_wifi_scan_summary")
if [ -z "${scan}" ]; then
    bad "wifi.c has no fp_wifi_scan_summary definition"
else
    if printf '%s\n' "${scan}" | grep -Eqi 'ssid|bssid|esp_wifi_connect|esp_wifi_set_config|wifi_config_t'; then
        bad "fp_wifi_scan_summary names a network-name field, a configuration or the connect path"
    fi
    printf '%s\n' "${scan}" | grep -q 'fp_wifi_stop(' ||
        bad "fp_wifi_scan_summary must stop the radio with fp_wifi_stop"
fi

# 4. The request read never writes; selftest.c never names the partition.
req=$(body "${WORK}/enrol_secret.c" "fp_selftest_request_load")
if [ -z "${req}" ]; then
    bad "enrol_secret.c has no fp_selftest_request_load definition"
else
    if printf '%s\n' "${req}" | grep -Eq 'nvs_set|nvs_erase|nvs_commit|nvs_flash_erase|fp_nvs_set|fp_nvs_erase|nvs_open|NVS_READWRITE|nvs_write'; then
        bad "fp_selftest_request_load writes, sets, erases, commits or opens the secret partition for writing"
    fi
    printf '%s\n' "${req}" | grep -q 'fp_nvs_get_str_from(' ||
        bad "fp_selftest_request_load must read through fp_nvs_get_str_from"
fi
if grep -Eq 'FP_NVS_SECRET_PARTITION|nvs_flash_erase|nvs_flash_init_partition' "${WORK}/selftest.c"; then
    bad "selftest.c touches the secret partition"
fi

# 5. Who includes the header.
includers=$(grep -rlE '#[[:space:]]*include[[:space:]]+"selftest\.h"' "${MAIN}" "${MAIN}/../tests" 2>/dev/null |
            sed 's|.*/||' | sort | tr '\n' ' ')
if [ "${includers}" != "app_main.c selftest.c " ]; then
    bad "only app_main.c and selftest.c may include selftest.h (found: ${includers:-none})"
fi

# 6. No constants of its own; the set comes from the selector.
values=$(awk '$1 == "#define" &&
        $2 ~ /^FP_SELFTEST_(SECOND|EE02)_(BATTERY_MIN_MV|BATTERY_MAX_MV|SPREAD_LIMIT_MV|MIN_SAMPLES|DISPLAY_TIMEOUT_MS)$/ &&
        $3 ~ /^[0-9]+$/ { print $3 }' "${MAIN}/selftest_format.h" | sort -u)
if [ -z "${values}" ]; then
    bad "could not read the board constants from selftest_format.h"
fi
for v in ${values}; do
    [ "${v}" = 0 ] && continue
    if grep -Eq "(^|[^0-9A-Za-z_.])${v}([^0-9A-Za-z_.]|\$)" "${WORK}/selftest.c"; then
        bad "selftest.c holds the board constant ${v} of its own"
    fi
done
if grep -Eq 'FP_SELFTEST_(SECOND|EE02)_|FP_SELFTEST_BOARD_(SECOND|EE02)' "${WORK}/selftest.c"; then
    bad "selftest.c names a board set directly instead of taking it from fp_selftest_board()"
fi
grep -q 'fp_selftest_board()' "${WORK}/selftest.c" ||
    bad "selftest.c must take the board's constants from fp_selftest_board()"

# 7. The probe.
probes=$(grep -c 'epd_probe' "${WORK}/selftest.c" || true)
raw_probes=$(grep -c 'epd_probe' "${MAIN}/selftest.c" || true)
if [ "${probes}" != 1 ] || [ "${raw_probes}" != 1 ]; then
    bad "epd_probe must appear exactly once in selftest.c and in no comment (code: ${probes}, file: ${raw_probes})"
fi
contact=$(body "${WORK}/selftest.c" "display_contact")
if [ -z "${contact}" ]; then
    bad "selftest.c has no display_contact definition"
else
    l_init=$(first_line "${contact}" '= epd_init\(\)')
    l_probe=$(first_line "${contact}" 'epd_probe\(\)')
    l_if=$(first_line "${contact}" '#if FP_SELFTEST_PROBE_AFTER_INIT')
    l_endif=$(first_line "${contact}" '#endif')
    if [ -z "${l_init}" ] || [ -z "${l_probe}" ] || [ -z "${l_if}" ] || [ -z "${l_endif}" ]; then
        bad "display_contact must call epd_init, then epd_probe inside #if FP_SELFTEST_PROBE_AFTER_INIT ... #endif"
    elif [ "${l_probe}" -le "${l_init}" ] || [ "${l_probe}" -le "${l_if}" ] || [ "${l_probe}" -ge "${l_endif}" ]; then
        bad "epd_probe must follow epd_init and sit inside #if FP_SELFTEST_PROBE_AFTER_INIT ... #endif in display_contact"
    fi
fi
# The macro is 0 where the 7.3-inch panel is configured and 1 in the other
# branch, which is also the only branch that includes the 13.3-inch header.
macro_ok=$(awk '
    /^#if defined\(CONFIG_FP_PANEL_7IN3E\)/ { state = 1; next }
    state == 1 && /^#define FP_SELFTEST_PROBE_AFTER_INIT 0/ { zero = 1; next }
    state == 1 && /^#else/ { state = 2; next }
    state == 2 && /^#define FP_SELFTEST_PROBE_AFTER_INIT 1/ { one = 1; next }
    state == 2 && /^#include "epd13in3e\.h"/ { hdr = 1; next }
    state == 2 && /^#endif/ { state = 3 }
    state == 1 && /^#include "epd13in3e\.h"/ { bad_hdr = 1 }
    END { print (zero && one && hdr && !bad_hdr) ? "yes" : "no" }' "${WORK}/selftest.c")
[ "${macro_ok}" = yes ] ||
    bad "FP_SELFTEST_PROBE_AFTER_INIT must be 0 in the CONFIG_FP_PANEL_7IN3E branch, 1 in the other, and the 13.3-inch header included only in the other"
# The contact is reached from one place, after the second-stage check.
n_contact=$(grep -c 'display_contact(' "${WORK}/selftest.c" || true)
if [ "${n_contact}" != 2 ]; then
    bad "display_contact must be defined once and called once (found ${n_contact} mentions)"
else
    task=$(body "${WORK}/selftest.c" "display_contact_task")
    printf '%s\n' "${task}" | grep -q 'display_contact(' ||
        bad "display_contact must be called from display_contact_task"
    chk=$(body "${WORK}/selftest.c" "display_check")
    printf '%s\n' "${chk}" | grep -q 'xTaskCreate(display_contact_task' ||
        bad "display_check must start display_contact_task, the only way the contact is reached"
    [ "$(grep -c 'display_contact_task' "${WORK}/selftest.c" || true)" = 2 ] ||
        bad "display_contact_task must be defined once and started once, from display_check"
    n_check=$(grep -c 'display_check(' "${WORK}/selftest.c" || true)
    [ "${n_check}" = 2 ] ||
        bad "display_check must be defined once and called once (found ${n_check} mentions)"
fi
others=$(grep -rl 'epd_probe' "${MAIN}" | sed 's|.*/||' | sort | tr '\n' ' ')
if [ "${others}" != "epd13in3e.c epd13in3e.h selftest.c " ]; then
    bad "epd_probe may appear only in epd13in3e.c, epd13in3e.h and selftest.c (found: ${others:-none})"
fi

# 8. Output.
nprintf=$(grep -c 'printf(' "${WORK}/selftest.c" || true)
if [ "${nprintf}" != 1 ] || ! grep -q 'printf("%s", block)' "${WORK}/selftest.c"; then
    bad "selftest.c must print only through one printf of the pure module's block"
fi
if grep -Eq 'ESP_LOG|esp_log|puts\(|putchar|fputs|fwrite|esp_light_sleep|fp_wake_light_sleep|uart_' "${WORK}/selftest.c"; then
    bad "selftest.c must not log, write another way or sleep lightly"
fi

if [ "${fail}" -ne 0 ]; then
    exit 1
fi
echo "selftest-normal-wake: PASS (one call after the boot counter and battery read, gate first, no I/O before it, scan reads no name, request read never writes, board constants from the selector, probe called once from the display contact, one printf)"
