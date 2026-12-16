#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# SkyPane — make the ESP-IDF build image available to a CI job.
#
# Docker Hub limits anonymous pulls per address, and GitHub-hosted
# runners share their addresses, so a pull of the image straight from
# Docker Hub can fail with "429 Too Many Requests". The image is kept in
# this repository's GitHub container registry instead:
#
#   1. pull ghcr.io/<owner>/skypane-idf:<tag> (no Docker Hub involved);
#   2. on a miss, pull the image from Docker Hub, retrying with backoff,
#      and push it to the registry so the next job finds it there;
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

echo "ESP-IDF image not in ${MIRROR} yet; pulling ${UPSTREAM} from Docker Hub"
delay=20
attempt=1
until docker pull --quiet "${UPSTREAM}"; do
    if [ "${attempt}" -ge 6 ]; then
        echo "ERROR: could not pull ${UPSTREAM} after ${attempt} attempts" >&2
        exit 1
    fi
    echo "Pull failed (attempt ${attempt}); retrying in ${delay} s"
    sleep "${delay}"
    attempt=$((attempt + 1))
    delay=$((delay * 2))
done

docker tag "${UPSTREAM}" "${MIRROR}"
if docker push --quiet "${MIRROR}"; then
    echo "ESP-IDF image: ${UPSTREAM} from Docker Hub, now mirrored to ${MIRROR}"
else
    echo "::warning::could not push ${MIRROR}; this job used Docker Hub directly"
fi
