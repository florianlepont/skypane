#!/bin/sh
# Compiles and runs every hardware-free firmware test with the system `cc`,
# discovered by naming convention (test_<name>.c -> main/<name>.c) so a new
# suite needs no edit here - just drop the file in.
#
# A test source that needs more than its one matching main/<name>.c file may
# declare `/* HOST_TEST_DEPS: other.c another.c */` on one line; those extra
# files (resolved against main/) are compiled in alongside it.
#
# Two more opt-in markers, each on one line of the test source and read the
# same way; a suite without them runs exactly as before:
#   HOST_TEST_HEADER_ONLY       the suite tests a header and has no main/<name>.c
#   HOST_TEST_LIBS: -lz         libraries linked after the sources (GNU ld
#                               resolves them left to right), for a suite that
#                               needs a system library such as zlib
#   HOST_TEST_PROFILES: second  after the normal run, compile and run the suite
#                               again with the macros an ESP-IDF build of the
#                               second panel profile takes from sdkconfig.h;
#                               that run is reported as <name>_second and
#                               counted as a suite of its own
#
# No ESP-IDF, no Docker, no hardware required - that property is the whole
# point: it is an automated feedback signal available even without the
# EE02 kit in hand.
#
# Usage: ./run_host_tests.sh   (from any working directory)

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
MAIN_DIR="${SCRIPT_DIR}/../main"
TMP_DIR=$(mktemp -d)
trap 'rm -rf "${TMP_DIR}"' EXIT

CC="${CC:-cc}"
FAIL=0
COUNT=0

run_suite() {
    name="$1"
    test_src="$2"
    shift 2
    bin="${TMP_DIR}/${name}"

    echo "== ${name} =="
    # HOST_LIBS goes after every source: GNU ld resolves libraries left to
    # right, so a library named before the sources that need it is dropped.
    # shellcheck disable=SC2086  # HOST_LIBS is a word-split list
    if ! "${CC}" -Wall -Wextra -std=c11 "$@" "${test_src}" ${HOST_LIBS:-} \
        -o "${bin}"; then
        echo "${name}: COMPILE FAILED"
        FAIL=1
        return
    fi
    if ! "${bin}"; then
        echo "${name}: FAILED"
        FAIL=1
    fi
}

# Directory of golden fixtures shared with the Python tests; suites that
# need them read it from the environment.
FIXTURE_DIR="${SCRIPT_DIR}/fixtures/image_container"
export FIXTURE_DIR

for test_src in "${SCRIPT_DIR}"/test_*.c; do
    [ -e "${test_src}" ] || continue
    COUNT=$((COUNT + 1))
    name=$(basename "${test_src}" .c)
    module=${name#test_}
    impl_src="${MAIN_DIR}/${module}.c"

    header_only=0
    if grep -q 'HOST_TEST_HEADER_ONLY' "${test_src}" 2>/dev/null; then
        header_only=1
    fi
    if [ "${header_only}" -eq 0 ] && [ ! -f "${impl_src}" ]; then
        echo "${name}: MISSING main/${module}.c"
        FAIL=1
        continue
    fi

    extra=""
    deps_line=$(grep -m1 'HOST_TEST_DEPS:' "${test_src}" 2>/dev/null || true)
    if [ -n "${deps_line}" ]; then
        deps=$(printf '%s\n' "${deps_line}" \
            | sed -n 's/.*HOST_TEST_DEPS:\([^*]*\)\*.*/\1/p')
        for dep in ${deps}; do
            extra="${extra} ${MAIN_DIR}/${dep}"
        done
    fi

    libs=""
    libs_line=$(grep -m1 'HOST_TEST_LIBS:' "${test_src}" 2>/dev/null || true)
    if [ -n "${libs_line}" ]; then
        libs=$(printf '%s\n' "${libs_line}" \
            | sed -n 's/.*HOST_TEST_LIBS:\([^*]*\)\*.*/\1/p')
    fi

    impl_args=""
    if [ "${header_only}" -eq 0 ]; then
        impl_args="${impl_src}"
    fi

    # shellcheck disable=SC2086  # $impl_args and $extra are word-split lists
    HOST_LIBS="${libs}" run_suite "${name}" "${test_src}" ${impl_args} ${extra}

    if grep -q 'HOST_TEST_PROFILES:[[:space:]]*second' "${test_src}" 2>/dev/null; then
        COUNT=$((COUNT + 1))
        # shellcheck disable=SC2086
        HOST_LIBS="${libs}" run_suite "${name}_second" "${test_src}" \
            -DCONFIG_FP_PANEL_7IN3E=1 -DCONFIG_FP_PANEL_BUFFER_BYTES=192000 \
            ${impl_args} ${extra}
    fi
done

echo "== check_bench_floor_option =="
if ! sh "${SCRIPT_DIR}/check_bench_floor_option.sh"; then
    FAIL=1
fi

echo "== check_bench_panel_wait_option =="
if ! sh "${SCRIPT_DIR}/check_bench_panel_wait_option.sh"; then
    FAIL=1
fi

echo "== check_provision_guard =="
if ! sh "${SCRIPT_DIR}/check_provision_guard.sh"; then
    FAIL=1
fi

echo "== check_panel_diff =="
if ! sh "${SCRIPT_DIR}/check_panel_diff.sh"; then
    FAIL=1
fi

echo "== check_panel_diff selftest =="
if ! sh "${SCRIPT_DIR}/check_panel_diff.sh" selftest; then
    FAIL=1
fi

echo "== check_selftest_normal_wake =="
if ! sh "${SCRIPT_DIR}/check_selftest_normal_wake.sh"; then
    FAIL=1
fi

echo "== check_welcome_order =="
if ! sh "${SCRIPT_DIR}/check_welcome_order.sh"; then
    FAIL=1
fi

if [ "${COUNT}" -eq 0 ]; then
    echo "== summary: no test_*.c suites found =="
    FAIL=1
elif [ "${FAIL}" -eq 0 ]; then
    echo "== summary: ${COUNT} suites, all hardware-free firmware suites passed =="
else
    echo "== summary: one or more suites FAILED =="
fi

exit "${FAIL}"
