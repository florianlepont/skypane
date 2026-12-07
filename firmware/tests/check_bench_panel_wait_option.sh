#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# The bench-only panel-wait option of build.sh must be refused for a
# production build and for an unknown value, before any container starts, and
# in the dev profile it must write a fragment that selects the whole bench
# bundle. Needs no ESP-IDF and no Docker: the refusals are usage errors raised
# up front, and the dev-profile cases run a copy of build.sh against a stub
# "docker" that only records its arguments.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BUILD="${SCRIPT_DIR}/../build.sh"
WORK=$(mktemp -d)
trap 'rm -rf "${WORK}"' EXIT
fail=0

expect_refused() {
    label="$1"
    shift
    set +e
    out=$(env "$@" sh "${BUILD}" 2>&1)
    status=$?
    set -e
    if [ "${status}" -ne 2 ]; then
        echo "FAIL: ${label}: exit ${status}, expected 2"
        fail=1
    elif ! printf '%s' "${out}" | grep -q 'SKYPANE_BENCH_PANEL_WAIT'; then
        echo "FAIL: ${label}: refusal does not name SKYPANE_BENCH_PANEL_WAIT"
        fail=1
    fi
}

expect_refused "production profile, light sleep" \
    SKYPANE_PROFILE=prod SKYPANE_BENCH_PANEL_WAIT=light-sleep
expect_refused "production profile, reduced clock" \
    SKYPANE_PROFILE=prod SKYPANE_BENCH_PANEL_WAIT=reduced-clock
expect_refused "default profile" SKYPANE_BENCH_PANEL_WAIT=light-sleep
expect_refused "unknown value" SKYPANE_PROFILE=dev SKYPANE_BENCH_PANEL_WAIT=poll
expect_refused "wrong case" SKYPANE_PROFILE=dev SKYPANE_BENCH_PANEL_WAIT=Light-Sleep
expect_refused "underscore spelling" \
    SKYPANE_PROFILE=dev SKYPANE_BENCH_PANEL_WAIT=reduced_clock
expect_refused "value with a suffix" \
    SKYPANE_PROFILE=dev SKYPANE_BENCH_PANEL_WAIT=light-sleep-x

# Dev profile: run a copy of build.sh (its build directory is derived from its
# own location) with a stub docker first on PATH.
mkdir -p "${WORK}/bin" "${WORK}/fw"
cp "${BUILD}" "${WORK}/fw/build.sh"
cat > "${WORK}/bin/docker" <<'STUB'
#!/bin/sh
printf '%s\n' "$@" > "${STUB_DOCKER_ARGS}"
STUB
chmod +x "${WORK}/bin/docker"

expect_fragment() {
    label="$1"
    member="$2"
    board_arg="$3"
    shift 3
    build_dir="build-${board_arg}-dev"
    rm -rf "${WORK}/fw/build-ee02-dev" "${WORK}/fw/build-second-dev"
    set +e
    env PATH="${WORK}/bin:${PATH}" STUB_DOCKER_ARGS="${WORK}/args" \
        SKYPANE_PROFILE=dev SKYPANE_BOARD="${board_arg}" "$@" \
        sh "${WORK}/fw/build.sh" >/dev/null 2>&1
    status=$?
    set -e
    frag="${WORK}/fw/${build_dir}/sdkconfig.panelwait.defaults"
    if [ "${status}" -ne 0 ]; then
        echo "FAIL: ${label}: build.sh exit ${status}, expected 0"
        fail=1
        return
    fi
    want=$(printf '%s\n' \
        "CONFIG_SKYPANE_PANEL_WAIT_${member}=y" \
        "CONFIG_SKYPANE_LEVER_ARM_ALWAYS=y" \
        "CONFIG_SKYPANE_IMAGE_V2=y" \
        "CONFIG_SKYPANE_WIFI_CHANNEL_HINT=y")
    if [ ! -f "${frag}" ] || [ "$(cat "${frag}")" != "${want}" ]; then
        echo "FAIL: ${label}: fragment is not exactly the bench bundle"
        fail=1
    fi
    if ! grep -q "${build_dir}/sdkconfig.panelwait.defaults" "${WORK}/args"; then
        echo "FAIL: ${label}: fragment is not appended to SDKCONFIG_DEFAULTS"
        fail=1
    fi
    if ! grep -q 'sdkconfig.dev.defaults' "${WORK}/args"; then
        echo "FAIL: ${label}: dev defaults are missing from SDKCONFIG_DEFAULTS"
        fail=1
    fi
}

expect_fragment "light sleep on the second board" LIGHT_SLEEP second \
    SKYPANE_BENCH_PANEL_WAIT=light-sleep
expect_fragment "reduced clock on the second board" REDUCED_CLOCK second \
    SKYPANE_BENCH_PANEL_WAIT=reduced-clock

# Without the option no fragment is written and nothing is appended.
rm -rf "${WORK}/fw/build-second-dev"
env PATH="${WORK}/bin:${PATH}" STUB_DOCKER_ARGS="${WORK}/args" \
    SKYPANE_PROFILE=dev SKYPANE_BOARD=second \
    sh "${WORK}/fw/build.sh" >/dev/null 2>&1
if [ -e "${WORK}/fw/build-second-dev/sdkconfig.panelwait.defaults" ] \
    || grep -q 'panelwait' "${WORK}/args"; then
    echo "FAIL: no option set, yet a panel-wait fragment was written or appended"
    fail=1
fi

[ "${fail}" -eq 0 ] || exit 1
echo "PASS: SKYPANE_BENCH_PANEL_WAIT is dev-only, refused for unknown values, and writes the bench bundle fragment"
