#!/bin/sh
# Panel safety check, in two parts, plus a self-test of the check itself.
#
# 13.3" driver: against the last commit before the wake instrumentation, the
# changes to the panel driver (epd13in3e.c) and panel.c may only be added
# timer reads, the SPI time variable and its accessor, an esp_timer.h
# include, the panel_driver.h include that selects the driver at compile
# time, and bare braces or blank lines. In epd13in3e.c only, two more added
# lines are allowed: the panel_wait.h include and the one call of the wait
# helper (fp_panel_wait_step) inside the busy-wait loop, which must appear
# exactly once. Any removed line or any other added line fails, so the
# register sequence, delays, SPI writes, sleep logic and power rails stay
# exactly as they were.
#
# 7.3" driver (epd7in3e.c): against the commit of the last published firmware
# release at the time the wait helper was added, with comments removed from
# both sides, the file may differ only by the panel_wait.h include and the one
# call of the wait helper inside wait_ready's loop (exactly once). No code line
# may be removed or changed; comments may change freely, because the file's
# code is compared without them.
#
# The two allowed helper lines are matched in full, so an edit that changes
# their arguments or adds a statement to them fails like any other edit.
#
# PANEL_DIFF_BASE overrides the 13.3" base commit and PANEL_DIFF_BASE_7IN3E the
# 7.3" one (both must exist in the clone).
# Usage: sh check_panel_diff.sh            check both drivers
#        sh check_panel_diff.sh selftest   prove the check fails on forbidden
#                                          edits (from any working directory)

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPO_DIR="${SCRIPT_DIR}/../.."
BASE="${PANEL_DIFF_BASE:-b404122e0df5f82fdfcd0496297a70bdafdb5e24}"
BASE_7IN3E="${PANEL_DIFF_BASE_7IN3E:-30b5c8cc2cd53f70beb728ed40202c7e3986b80d}"

DRV13=firmware/main/epd13in3e.c
DRV7=firmware/main/epd7in3e.c
PANEL=firmware/main/panel.c

INCLUDE_WAIT='^\+[[:space:]]*#include[[:space:]]+"panel_wait\.h"[[:space:]]*$'
HELPER_13='^\+[[:space:]]*waited \+= fp_panel_wait_step\(PIN_BUSY, timeout_ms - waited, FP_BUSY_DRIVER_13IN3E\);[[:space:]]*$'
HELPER_7='^\+[[:space:]]*fp_panel_wait_step\(s_pins\.busy, BUSY_TIMEOUT_MS - \(int32_t\)\(\(esp_timer_get_time\(\) - start\) / 1000\), FP_BUSY_DRIVER_7IN3E\);[[:space:]]*$'

cd "${REPO_DIR}"

need_base() {
    if ! git cat-file -e "$1^{commit}" 2>/dev/null; then
        echo "panel-diff: FAIL: base commit $1 not in this clone (needs full history)"
        exit 1
    fi
}

# Changed lines of one file against a base, without the diff headers.
changed_lines() {
    git diff -U0 "$1" -- "$2" | grep -E '^[-+]' | grep -Ev '^(\+\+\+|---) ' || true
}

check_13in3e() {
    need_base "${BASE}"
    drv_diff=$(changed_lines "${BASE}" "${DRV13}")
    panel_diff=$(changed_lines "${BASE}" "${PANEL}")
    DIFF=$(printf '%s\n%s\n' "${drv_diff}" "${panel_diff}")

    if [ -z "${drv_diff}${panel_diff}" ]; then
        echo "panel-diff: FAIL: no timer reads found in the panel files"
        exit 1
    fi

    READS=$(printf '%s\n' "${DIFF}" | grep -Ec 'esp_timer_get_time' || true)
    if [ "${READS}" -lt 2 ]; then
        echo "panel-diff: FAIL: fewer than two timer reads (${READS})"
        exit 1
    fi

    HELPERS=$(printf '%s\n' "${drv_diff}" | grep -Ec "${HELPER_13}" || true)
    if [ "${HELPERS}" -ne 1 ]; then
        echo "panel-diff: FAIL: ${DRV13} must call the wait helper exactly once (${HELPERS})"
        exit 1
    fi
    drv_rest=$(printf '%s\n' "${drv_diff}" | grep -Ev "${HELPER_13}" \
        | grep -Ev "${INCLUDE_WAIT}" || true)

    BAD=$(printf '%s\n%s\n' "${drv_rest}" "${panel_diff}" \
        | grep -Ev '^\+.*(esp_timer_get_time|spi_us|spi_ms)|^\+[[:space:]]*#include[[:space:]]+"(esp_timer|panel_driver)\.h"[[:space:]]*$|^\+[[:space:]]*[{}]?[[:space:]]*$' || true)
    BAD=$(printf '%s\n' "${BAD}" | grep -Ev '^$' || true)
    if [ -n "${BAD}" ]; then
        echo "panel-diff: FAIL: panel files changed beyond timer reads and the wait helper call:"
        printf '%s\n' "${BAD}"
        exit 1
    fi
    echo "panel-diff: PASS 13.3 (${READS} timer reads, ${HELPERS} wait helper call, no other panel change)"
}

# Removes C comments and blank lines, keeping every code line as written
# (trailing blanks trimmed), so a comment edit never shows as a code change.
strip_comments() {
    awk '
    BEGIN { in_comment = 0; q = "\047" }
    {
        line = $0; out = ""; n = length(line); in_str = ""
        for (i = 1; i <= n; i++) {
            c = substr(line, i, 1); d = substr(line, i, 2)
            if (in_comment) {
                if (d == "*/") { in_comment = 0; i++ }
                continue
            }
            if (in_str != "") {
                out = out c
                if (c == "\\") { out = out substr(line, i + 1, 1); i++ }
                else if (c == in_str) { in_str = "" }
                continue
            }
            if (d == "/*") { in_comment = 1; i++; continue }
            if (d == "//") { break }
            if (c == "\"" || c == q) { in_str = c }
            out = out c
        }
        sub(/[ \t]+$/, "", out)
        if (out != "") { print out }
    }'
}

check_7in3e() {
    need_base "${BASE_7IN3E}"
    tmp=$(mktemp -d)
    git show "${BASE_7IN3E}:${DRV7}" | strip_comments > "${tmp}/base.c"
    strip_comments < "${DRV7}" > "${tmp}/new.c"
    drv_diff=$(diff -U0 "${tmp}/base.c" "${tmp}/new.c" | tail -n +3 \
        | grep -E '^[-+]' || true)
    rm -rf "${tmp}"

    HELPERS=$(printf '%s\n' "${drv_diff}" | grep -Ec "${HELPER_7}" || true)
    if [ "${HELPERS}" -ne 1 ]; then
        echo "panel-diff: FAIL: ${DRV7} must call the wait helper exactly once (${HELPERS})"
        exit 1
    fi
    BAD=$(printf '%s\n' "${drv_diff}" | grep -Ev "${HELPER_7}" \
        | grep -Ev "${INCLUDE_WAIT}" || true)
    if [ -n "${BAD}" ]; then
        echo "panel-diff: FAIL: epd7in3e.c changed beyond the wait helper:"
        printf '%s\n' "${BAD}"
        exit 1
    fi
    echo "panel-diff: PASS 7.3 (${HELPERS} wait helper call, no other code change)"
}

# Runs the check in a scratch worktree of HEAD (always removed), first untouched
# and expecting a pass, then after each forbidden edit and expecting a failure
# that names the right file.
selftest() {
    need_base "${BASE}"
    need_base "${BASE_7IN3E}"
    root=$(mktemp -d)
    trap 'git worktree remove --force "${root}/wt" >/dev/null 2>&1 || true; git worktree prune; rm -rf "${root}"' EXIT
    git worktree add --detach "${root}/wt" HEAD >/dev/null 2>&1 \
        || { echo "panel-diff selftest: FAIL: cannot create a scratch worktree"; exit 1; }
    wt_check="${root}/wt/firmware/tests/check_panel_diff.sh"

    if ! sh "${wt_check}" >/dev/null 2>&1; then
        echo "panel-diff selftest: FAIL: the untouched worktree does not pass"
        exit 1
    fi

    for drv in "${DRV13}" "${DRV7}"; do
        file="${root}/wt/${drv}"
        for edit in register removal; do
            git -C "${root}/wt" checkout -q -- "${drv}"
            if [ "${edit}" = register ]; then
                # First hex literal on a code line becomes a different value.
                awk '!done && /^[^\/*]*0x[0-9A-Fa-f][0-9A-Fa-f]/ {
                         sub(/0x[0-9A-Fa-f][0-9A-Fa-f]/, "0xA5"); done = 1 }
                     { print }' "${file}" > "${file}.edit"
            else
                # The first gpio_set_level statement line is removed.
                awk '!done && /^[ \t]*gpio_set_level\(/ { done = 1; next }
                     { print }' "${file}" > "${file}.edit"
            fi
            mv "${file}.edit" "${file}"
            if git -C "${root}/wt" diff --quiet -- "${drv}"; then
                echo "panel-diff selftest: FAIL: the ${edit} edit did not change ${drv}"
                exit 1
            fi
            out=$(sh "${wt_check}" 2>&1) && {
                echo "panel-diff selftest: FAIL: the check accepted a ${edit} edit of ${drv}"
                exit 1
            }
            case "${out}" in
                *"panel-diff: FAIL"*) ;;
                *) echo "panel-diff selftest: FAIL: unexpected output for ${drv} ${edit}: ${out}"
                   exit 1 ;;
            esac
        done
        git -C "${root}/wt" checkout -q -- "${drv}"
    done
    echo "panel-diff selftest: PASS (register and removal edits fail in both drivers)"
}

case "${1:-check}" in
    check)
        check_13in3e
        check_7in3e
        ;;
    selftest)
        selftest
        ;;
    *)
        echo "usage: sh check_panel_diff.sh [selftest]" >&2
        exit 1
        ;;
esac
