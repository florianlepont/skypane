#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# SkyPane -- run the core test group in the CI's Linux environment.
#
# A plain local run on macOS fails for platform reasons only: BSD `mv`
# has no `-T`, there is no /proc, the usual volume ignores case, and
# Pillow has no libraqm, so rendered text is laid out a pixel off. This
# script runs the same core group CI runs inside a python:3.14 container
# (GNU coreutils, /proc, a case-sensitive file system, libraqm) so every
# failure it reports is a real one. No test is skipped or changed.
#
# Usage: scripts/run-tests-in-ci-image.sh [--dry-run] [pytest-args]
#   --dry-run                      print the container command, run nothing
#   --help                         print this text
#   SKYPANE_CONTAINER_RUNTIME=podman   use another docker-compatible CLI
#   SKYPANE_CI_IMAGE=python:3.14       use another image
#   JOBS=N                         pytest-xdist workers (default: auto)
#
# Needs a running container runtime (Docker Desktop, Colima, Podman). The
# first run pulls the image and installs the hash-locked dev requirements
# and a few apt packages inside a throw-away container; the pip download
# cache is kept in a named volume, so later runs only repeat the install.
# The checkout is never written: tracked and untracked-but-not-ignored
# files are streamed into the container and copied to its own disk.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/.." && pwd)"

IMAGE="${SKYPANE_CI_IMAGE:-python:3.14}"
RUNTIME="${SKYPANE_CONTAINER_RUNTIME:-docker}"
PIP_VOLUME="skypane-ci-pip"

usage() {
    sed -n '3,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
}

dry_run=0
case "${1:-}" in
    --help|-h)
        usage
        exit 0
        ;;
    --dry-run)
        dry_run=1
        shift
        ;;
esac

# Runs as root inside the container: install what CI's runner image
# already has (libraqm, node, systemd-analyze), build the same hash-locked
# venv CI builds, then run the group as an unprivileged user like CI does.
read -r -d '' INNER <<'SCRIPT' || true
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends libraqm0 nodejs systemd > /dev/null
mkdir /work
tar -xf - -C /work
cd /work
python3 -m venv server/.venv
server/.venv/bin/pip install -q --require-hashes -r server/requirements-dev.txt
useradd --create-home ci
chown -R ci:ci /work
runuser -u ci -- bash -c '
    set -euo pipefail
    cd /work
    git init -q
    git add -A
    git -c user.name=ci -c user.email= commit -q -m snapshot
'
exec runuser -u ci -- env CI=true SKYPANE_COVERAGE=off \
    SKYPANE_TEST_GROUP=core SKYPANE_REQUIRE_BROWSER=1 JOBS="${JOBS:-}" \
    ./scripts/run-all-tests.sh "$@"
SCRIPT

run_args=(
    "${RUNTIME}" run --rm -i
    -e "JOBS=${JOBS:-}"
    -v "${PIP_VOLUME}:/root/.cache/pip"
    "${IMAGE}"
    bash -c "${INNER}" ci-image "$@"
)

# Streams the files git would track (including edits not yet committed),
# skipping any path deleted from the working tree.
stream_checkout() {
    cd "${REPO_ROOT}"
    git ls-files -z --cached --others --exclude-standard | {
        while IFS= read -r -d '' path; do
            if [ -e "${path}" ] || [ -L "${path}" ]; then
                printf '%s\0' "${path}"
            fi
        done
    } | COPYFILE_DISABLE=1 tar -cf - --null -T -
}

if [ "${dry_run}" -eq 1 ]; then
    echo "==> Dry run: nothing is executed. The checkout would be streamed as a tar archive to:"
    printf '%q ' "${run_args[@]}"
    printf '\n'
    exit 0
fi

if ! command -v "${RUNTIME}" > /dev/null 2>&1; then
    echo "ERROR: container runtime not found: ${RUNTIME}" >&2
    echo "       Install Docker Desktop, Colima or Podman, or set SKYPANE_CONTAINER_RUNTIME." >&2
    exit 1
fi
if ! "${RUNTIME}" info > /dev/null 2>&1; then
    echo "ERROR: ${RUNTIME} is installed but its daemon is not reachable; start it and retry." >&2
    exit 1
fi

echo "==> Running the core test group in ${IMAGE} (CI environment)"
stream_checkout | "${run_args[@]}"
