#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# SkyPane — make the ESP-IDF build image available to a CI job.
#
# Docker Hub limits anonymous pulls per address, and GitHub-hosted
# runners share their addresses, so a pull of the image straight from
# Docker Hub fails with "429 Too Many Requests". The image is kept in
# this repository's GitHub container registry instead:
#
#   1. pull ghcr.io/<owner>/skypane-idf:<tag> (no Docker Hub involved);
#   2. on a miss, pull the same Docker Hub image through Google's public
#      Docker Hub cache (mirror.gcr.io), then from Docker Hub itself,
#      each retried with backoff, and push it to the registry so the
#      next job finds it there;
#   3. tag what was pulled with the upstream name, so firmware/build.sh
#      runs it unchanged (docker run uses a local image before pulling).
#
# The image name comes from firmware/build.sh's own IMAGE line, so an
# ESP-IDF upgrade there moves this mirror with it. A job whose token
# cannot write packages still builds: the push is skipped with a warning.
#
# Environment: GITHUB_TOKEN (read packages, and write them to fill the
# mirror), GITHUB_ACTOR, GITHUB_REPOSITORY_OWNER (set by Actions).

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
UPSTREAM=$(sed -n 's/^IMAGE="\(.*\)"$/\1/p' "${SCRIPT_DIR}/build.sh")
if [ -z "${UPSTREAM}" ]; then
    echo "ERROR: no IMAGE=\"...\" line in firmware/build.sh" >&2
    exit 2
fi
OWNER=$(printf '%s' "${GITHUB_REPOSITORY_OWNER:?}" | tr '[:upper:]' '[:lower:]')
MIRROR="ghcr.io/${OWNER}/skypane-idf:${UPSTREAM##*:}"

printf '%s' "${GITHUB_TOKEN:?}" \
    | docker login ghcr.io -u "${GITHUB_ACTOR:?}" --password-stdin >/dev/null

if docker pull --quiet "${MIRROR}"; then
    docker tag "${MIRROR}" "${UPSTREAM}"
    echo "ESP-IDF image: ${UPSTREAM} from ${MIRROR}"
    exit 0
fi

# Pulls $1 with retries and backoff; tags it with the upstream name.
pull_with_retries() {
    delay=20
    attempt=1
    until docker pull --quiet "$1"; do
        if [ "${attempt}" -ge 4 ]; then
            echo "Could not pull $1 after ${attempt} attempts"
            return 1
        fi
        echo "Pull of $1 failed (attempt ${attempt}); retrying in ${delay} s"
        sleep "${delay}"
        attempt=$((attempt + 1))
        delay=$((delay * 2))
    done
    docker tag "$1" "${UPSTREAM}"
}

echo "ESP-IDF image not in ${MIRROR} yet"
if ! pull_with_retries "mirror.gcr.io/${UPSTREAM}" \
        && ! pull_with_retries "${UPSTREAM}"; then
    echo "ERROR: could not pull ${UPSTREAM} from any source" >&2
    exit 1
fi

docker tag "${UPSTREAM}" "${MIRROR}"
if docker push --quiet "${MIRROR}"; then
    echo "ESP-IDF image: ${UPSTREAM}, now mirrored to ${MIRROR}"
else
    echo "::warning::could not push ${MIRROR}; the next job pulls from outside again"
fi
