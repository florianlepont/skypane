#!/bin/sh
# Panel safety check, in three parts, plus a self-test of the check itself.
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
# The one allowed addition to the 13.3" driver is the panel contact probe: a
# comment, one define and one function appended at the end of epd13in3e.c,
# with one declaration line in epd13in3e.h. The rule above is applied to
# epd13in3e.c with the probe block removed, so it holds unchanged for every
# other line. The block must be found exactly once, directly after a blank
# line, and must equal tests/fixtures/epd13in3e_probe_block.txt line for
# line (the blank separator is the fixture's first line). The header may gain
# exactly two lines against the base, the epd_spi_ms and the epd_probe
# declarations, each matched in full, and lose none. A reference rule fails if
# any source or header under main/ other than epd13in3e.c, epd13in3e.h and
# selftest.c mentions the probe, so panel.c, panel_driver.h and the wake path
# cannot call it.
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
HDR13=firmware/main/epd13in3e.h
DRV7=firmware/main/epd7in3e.c
PANEL=firmware/main/panel.c
MAIN_DIR=firmware/main
PROBE_FIXTURE=firmware/tests/fixtures/epd13in3e_probe_block.txt

INCLUDE_WAIT='^\+[[:space:]]*#include[[:space:]]+"panel_wait\.h"[[:space:]]*$'
HELPER_13='^\+[[:space:]]*waited \+= fp_panel_wait_step\(PIN_BUSY, timeout_ms - waited, FP_BUSY_DRIVER_13IN3E\);[[:space:]]*$'
# The two declaration lines the 13.3" header may gain, matched in full.
HDR_SPI_MS='+uint32_t epd_spi_ms(void);                  /* last blit'"'"'s SPI transfer, ms */'
HDR_PROBE='+esp_err_t epd_probe(void);                  /* panel contact: power on, power off, no draw */'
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

# Changed lines between two files, without the diff headers.
changed_between() {
    diff -U0 "$1" "$2" | grep -E '^[-+]' | grep -Ev '^(\+\+\+|---) ' || true
}

# Splits the probe block off the driver. mode=block prints the block with the
# one blank line before it; mode=rest prints the driver without it. Exits 2
# unless the block's comment line and its function line each occur exactly
# once, in that order, with a closing brace in column one after the function
# and a blank line before the comment.
probe_split() {
    awk -v mode="$1" '
    { line[NR] = $0 }
    END {
        comments = 0; funcs = 0; start = 0; fn = 0; stop = 0
        for (i = 1; i <= NR; i++) {
            if (line[i] ~ /^\/\* Panel contact probe/) { comments++; start = i }
            if (line[i] ~ /^esp_err_t epd_probe/) { funcs++; fn = i }
        }
        if (comments != 1 || funcs != 1 || fn < start) { exit 2 }
        for (i = fn; i <= NR; i++) {
            if (line[i] ~ /^}/) { stop = i; break }
        }
        if (stop == 0 || start < 2 || line[start - 1] != "") { exit 2 }
        for (i = 1; i <= NR; i++) {
            inside = (i >= start - 1 && i <= stop)
            if ((mode == "block") == inside) { print line[i] }
        }
    }' "$2"
}

# The probe block must be present once and equal to its pinned fixture.
check_probe_block() {
    tmp=$(mktemp -d)
    if ! probe_split block "${DRV13}" > "${tmp}/block.txt"; then
        rm -rf "${tmp}"
        echo "panel-diff: FAIL: ${DRV13} must hold the probe block exactly once (comment line 'Panel contact probe', then 'esp_err_t epd_probe', closing brace in column one, a blank line before the comment)"
        exit 1
    fi
    if ! diff -u "${PROBE_FIXTURE}" "${tmp}/block.txt" > "${tmp}/diff.txt"; then
        echo "panel-diff: FAIL: probe block differs from ${PROBE_FIXTURE}:"
        cat "${tmp}/diff.txt"
        rm -rf "${tmp}"
        exit 1
    fi
    PROBE_LINES=$(grep -c '' "${tmp}/block.txt")
    rm -rf "${tmp}"
}

# The header may gain exactly the two declaration lines and lose none.
check_probe_header() {
    hdr_diff=$(changed_lines "${BASE}" "${HDR13}")
    want=$(printf '%s\n%s' "${HDR_SPI_MS}" "${HDR_PROBE}")
    if [ "${hdr_diff}" != "${want}" ]; then
        echo "panel-diff: FAIL: ${HDR13} header changed beyond the epd_spi_ms and epd_probe declarations:"
        printf '%s\n' "${hdr_diff}"
        exit 1
    fi
}

# No file under main/ but the two driver files and the self-test glue may
# mention the probe.
check_probe_references() {
    refs=$(grep -rlE 'epd_probe' "${MAIN_DIR}" --include='*.c' --include='*.h' || true)
    other=$(printf '%s\n' "${refs}" | grep -Ev '(^|/)(epd13in3e\.c|epd13in3e\.h|selftest\.c)$' | grep -v '^$' || true)
    if [ -n "${other}" ]; then
        echo "panel-diff: FAIL: epd_probe is referenced by files other than epd13in3e.c, epd13in3e.h and selftest.c:"
        printf '%s\n' "${other}"
        exit 1
    fi
    echo "panel-diff: PASS probe references (only the 13.3 driver files and the self-test glue mention the probe)"
}

check_13in3e() {
    need_base "${BASE}"
    check_probe_block
    check_probe_header
    tmp=$(mktemp -d)
    git show "${BASE}:${DRV13}" > "${tmp}/base.c"
    probe_split rest "${DRV13}" > "${tmp}/rest.c"
    drv_diff=$(changed_between "${tmp}/base.c" "${tmp}/rest.c")
    rm -rf "${tmp}"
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
    echo "panel-diff: PASS 13.3 (${READS} timer reads, ${HELPERS} wait helper call, ${PROBE_LINES}-line probe block pinned, header pinned, no other panel change)"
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
# that starts with the usual prefix and names the right part. The working-tree
# versions of the guard, the two 13.3" files, the probe fixture and app_main.c
# are copied in first, so an uncommitted change is tested as well; every edit
# starts again from those copies.
selftest() {
    need_base "${BASE}"
    need_base "${BASE_7IN3E}"
    root=$(mktemp -d)
    trap 'git worktree remove --force "${root}/wt" >/dev/null 2>&1 || true; rm -rf "${root}"' EXIT
    git worktree add --detach "${root}/wt" HEAD >/dev/null 2>&1 \
        || { echo "panel-diff selftest: FAIL: cannot create a scratch worktree"; exit 1; }
    wt_check="${root}/wt/firmware/tests/check_panel_diff.sh"
    APP_MAIN=firmware/main/app_main.c
    mutations=0

    for f in firmware/tests/check_panel_diff.sh "${DRV13}" "${HDR13}" \
             "${PROBE_FIXTURE}" "${APP_MAIN}"; do
        cp "${f}" "${root}/wt/${f}"
    done
    # Puts a file of the scratch worktree back to its working-tree version.
    reset() { cp "${REPO_DIR}/$1" "${root}/wt/$1"; }

    if ! sh "${wt_check}" >/dev/null 2>&1; then
        echo "panel-diff selftest: FAIL: the untouched worktree does not pass"
        sh "${wt_check}" 2>&1 | head -20
        exit 1
    fi

    for drv in "${DRV13}" "${DRV7}"; do
        file="${root}/wt/${drv}"
        for edit in register removal; do
            reset "${drv}"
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
            expect_failure "${drv} ${edit}" "${drv}" "panel-diff: FAIL" "changed beyond"
        done
        reset "${drv}"
    done

    # Edits that only the probe rules can see.
    mutate probe-body "${DRV13}" "probe block differs" \
        sed 's/^#define PROBE_TIMEOUT_MS .*/#define PROBE_TIMEOUT_MS 60000/'
    mutate probe-dup "${DRV13}" "exactly once" \
        sh -c 'cat "$1"; cat "$2"' sh "${DRV13}" "${PROBE_FIXTURE}"
    mutate probe-call "${DRV13}" "changed beyond" \
        awk '{ print } /int64_t t_spi_start/ { print "    (void)epd_probe();" }'
    mutate header-extra "${HDR13}" "header changed beyond" \
        sh -c 'cat "$1"; echo "esp_err_t epd_probe(void);"' sh "${HDR13}"
    mutate reference "${APP_MAIN}" "referenced by files other than" \
        sh -c 'cat "$1"; echo "/* epd_probe */"' sh "${APP_MAIN}"
    reset "${DRV13}"; reset "${HDR13}"; reset "${APP_MAIN}"

    echo "panel-diff selftest: PASS (${mutations} mutations failed as expected: register and removal edits in both drivers, probe-body, probe-dup, probe-call, header-extra, reference)"
}

# Runs one mutation of a scratch-worktree file, given as a command that reads
# the working-tree version and writes the edited text to stdout.
mutate() {
    name="$1"; target="$2"; want="$3"; shift 3
    if ! "$@" < "${REPO_DIR}/${target}" > "${root}/wt/${target}.edit" 2>/dev/null; then
        echo "panel-diff selftest: FAIL: the ${name} edit could not be built"
        exit 1
    fi
    mv "${root}/wt/${target}.edit" "${root}/wt/${target}"
    expect_failure "${name}" "${target}" "panel-diff: FAIL" "${want}"
    cp "${REPO_DIR}/${target}" "${root}/wt/${target}"
}

# The edit just made to ${2} must be seen (the file differs from the
# working-tree copy) and the check must fail, printing the prefix and, when
# given, the text that names the part that caught it.
expect_failure() {
    label="$1"; changed="$2"; prefix="$3"; part="$4"
    if cmp -s "${REPO_DIR}/${changed}" "${root}/wt/${changed}"; then
        echo "panel-diff selftest: FAIL: the ${label} edit did not change ${changed}"
        exit 1
    fi
    out=$(sh "${wt_check}" 2>&1) && {
        echo "panel-diff selftest: FAIL: the check accepted a ${label} edit of ${changed}"
        exit 1
    }
    case "${out}" in
        *"${prefix}"*) ;;
        *) echo "panel-diff selftest: FAIL: unexpected output for ${label}: ${out}"
           exit 1 ;;
    esac
    case "${out}" in
        *"${part}"*) ;;
        *) echo "panel-diff selftest: FAIL: ${label} was caught by the wrong part (wanted '${part}'): ${out}"
           exit 1 ;;
    esac
    mutations=$((mutations + 1))
    first=$(printf '%s\n' "${out}" | grep -m1 'panel-diff: FAIL')
    echo "panel-diff selftest: ${label}: ${first}"
}

case "${1:-check}" in
    check)
        check_13in3e
        check_7in3e
        check_probe_references
        ;;
    selftest)
        selftest
        ;;
    *)
        echo "usage: sh check_panel_diff.sh [selftest]" >&2
        exit 1
        ;;
esac
