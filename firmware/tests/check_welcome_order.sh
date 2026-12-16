#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# Structural guard: the welcome screen of a frame prepared for the
# getting-started wizard comes after the first-start self-test and before
# the setup key and the poll, and its wake sleeps with no timer. The host
# test test_welcome_gate.c proves the decision; this proves where app_main.c
# takes it. With comments removed, it fails when app_main.c does not hold,
# in this order, exactly one call each of fp_selftest_run_if_first_start,
# fp_welcome_due, fp_welcome_show, enter_deep_sleep(0), fp_setup_key_held
# and fp_poll_once, with enter_deep_sleep(0) within five lines of the show.
#
# Usage: firmware/tests/check_welcome_order.sh
# FP_GUARD_MAIN_DIR overrides the directory of the sources.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
MAIN="${FP_GUARD_MAIN_DIR:-${SCRIPT_DIR}/../main}"
SRC="${MAIN}/app_main.c"
[ -f "${SRC}" ] || { echo "welcome-order: FAIL: missing ${SRC}" >&2; exit 1; }

# Source without /* */ and // comments, line numbers kept.
STRIPPED=$(awk '
    BEGIN { inside = 0 }
    {
        line = $0; out = ""; i = 1; n = length(line)
        while (i <= n) {
            two = substr(line, i, 2)
            if (inside) {
                if (two == "*/") { inside = 0; i += 2 } else { i++ }
            } else if (two == "/*") { inside = 1; i += 2
            } else if (two == "//") { break
            } else { out = out substr(line, i, 1); i++ }
        }
        print out
    }' "${SRC}")

line_of() {
    count=$(printf '%s\n' "${STRIPPED}" | grep -c -- "$1" || true)
    if [ "${count}" -ne 1 ]; then
        echo "welcome-order: FAIL: expected one '$1' in app_main.c, found ${count}" >&2
        exit 1
    fi
    printf '%s\n' "${STRIPPED}" | grep -n -- "$1" | cut -d: -f1
}

selftest=$(line_of 'fp_selftest_run_if_first_start(')
due=$(line_of 'fp_welcome_due(')
show=$(line_of 'fp_welcome_show(')
sleep0=$(line_of 'enter_deep_sleep(0)')
key=$(line_of 'fp_setup_key_held(')
poll=$(line_of 'fp_poll_once(')

if ! [ "${selftest}" -lt "${due}" ] || ! [ "${due}" -lt "${show}" ] \
    || ! [ "${show}" -lt "${sleep0}" ] || ! [ "${sleep0}" -lt "${key}" ] \
    || ! [ "${key}" -lt "${poll}" ]; then
    echo "welcome-order: FAIL: order self-test ${selftest}, due ${due}, show ${show}," \
        "sleep ${sleep0}, key ${key}, poll ${poll}" >&2
    exit 1
fi
if [ $((sleep0 - show)) -gt 5 ]; then
    echo "welcome-order: FAIL: the welcome wake must sleep right after the show" >&2
    exit 1
fi
echo "welcome-order: PASS (self-test, welcome, no-timer sleep, then key and poll)"
