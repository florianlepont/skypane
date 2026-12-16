#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# Golden vectors for the secret partition image the companion builds in the
# browser (companion/static/frame-prep/nvs-image.js). Each case in
# companion/testdata/frame_prep/nvs-cases.json is turned into the same
# secret.csv firmware/provision.sh writes for these keys and run through the
# ESP-IDF NVS partition generator in the pinned container with the exact
# command provision.sh uses; the 12288 bytes it produces must equal the
# committed vector companion/testdata/frame_prep/nvs/<case>.bin.
# A case holds enrol_secret then api_base, then optionally claim (the frame's
# claim token) and, with it only, companion (the companion's origin), then
# optionally selftest_req (the first-start self-test request); any other
# shape is refused.
#
# Usage:
#   firmware/tests/check_nvs_golden.sh [--update] [--keep <dir>]
#     --update      rewrite the committed vectors from the real generator
#     --keep <dir>  also copy every regenerated vector into <dir>
#
# Needs python3 and a running Docker daemon that can pull the image.
set -eu

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
REPO_ROOT=$(CDPATH='' cd -- "${SCRIPT_DIR}/../.." && pwd)
CASES="${REPO_ROOT}/companion/testdata/frame_prep/nvs-cases.json"
VECTORS="${REPO_ROOT}/companion/testdata/frame_prep/nvs"
PARTITIONS="${REPO_ROOT}/firmware/partitions.csv"
IMAGE="espressif/idf:v5.3.1"

UPDATE=0
KEEP=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --update)
            UPDATE=1
            shift
            ;;
        --keep)
            [ "$#" -ge 2 ] || { echo "usage: $0 [--update] [--keep <dir>]" >&2; exit 2; }
            KEEP="$2"
            shift 2
            ;;
        *)
            echo "usage: $0 [--update] [--keep <dir>]" >&2
            exit 2
            ;;
    esac
done

command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not found on PATH" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "ERROR: python3 not found on PATH" >&2; exit 1; }

umask 077
WORK=$(mktemp -d)
trap 'rm -rf "${WORK}"' EXIT INT TERM

# One directory per case holding the secret.csv for its items; prints the
# partition size and then the case names.
SIZE_AND_NAMES=$(python3 -I - "${CASES}" "${PARTITIONS}" "${WORK}" <<'PYEOF'
import json
import os
import sys

cases_path, partitions_path, work = sys.argv[1:4]
with open(cases_path) as handle:
    doc = json.load(handle)
size = doc["partition_size"]

# The generator is run for the size partitions.csv gives the secret partition.
with open(partitions_path) as handle:
    for line in handle:
        fields = [part.strip() for part in line.split("#", 1)[0].split(",")]
        if fields[0] == "secret":
            if int(fields[4], 0) != size:
                sys.exit("partitions.csv secret size %s != partition_size %d" % (fields[4], size))
            break
    else:
        sys.exit("no secret partition in partitions.csv")

print(size)
for case in doc["cases"]:
    keys = [key for key, _value in case["items"]]
    if keys not in (["enrol_secret", "api_base"], ["enrol_secret", "api_base", "selftest_req"],
                    ["enrol_secret", "api_base", "claim"],
                    ["enrol_secret", "api_base", "claim", "selftest_req"],
                    ["enrol_secret", "api_base", "claim", "companion"],
                    ["enrol_secret", "api_base", "claim", "companion", "selftest_req"]):
        sys.exit(
            "case %s must hold enrol_secret then api_base, then optionally claim "
            "and companion, then optionally selftest_req" % case["name"])
    directory = os.path.join(work, case["name"])
    os.mkdir(directory)
    with open(os.path.join(directory, "secret.csv"), "w", newline="") as out:
        out.write("key,type,encoding,value\n")
        out.write("skypane,namespace,,\n")
        for key, value in case["items"]:
            out.write("%s,data,string,%s\n" % (key, value))
    print(case["name"])
PYEOF
)
SIZE=$(printf '%s\n' "${SIZE_AND_NAMES}" | sed -n 1p)
NAMES=$(printf '%s\n' "${SIZE_AND_NAMES}" | sed -n '2,$p')

[ -z "${KEEP}" ] || mkdir -p "${KEEP}"
[ "${UPDATE}" -eq 0 ] || mkdir -p "${VECTORS}"

fail=0
passed=0
for name in ${NAMES}; do
    docker run --rm \
        -v "${WORK}/${name}:/work" \
        -u "$(id -u):$(id -g)" \
        -e HOME=/tmp \
        "${IMAGE}" \
        sh -c "python \"\$IDF_PATH/components/nvs_flash/nvs_partition_generator/nvs_partition_gen.py\" generate /work/secret.csv /work/secret.bin ${SIZE}" \
        >/dev/null

    produced="${WORK}/${name}/secret.bin"
    got=$(wc -c < "${produced}" | tr -d ' ')
    if [ "${got}" != "${SIZE}" ]; then
        echo "FAIL: ${name} (generator wrote ${got} bytes, expected ${SIZE})"
        fail=1
        continue
    fi
    if [ -n "${KEEP}" ]; then
        cp "${produced}" "${KEEP}/${name}.bin"
        chmod 644 "${KEEP}/${name}.bin"
    fi
    if [ "${UPDATE}" -eq 1 ]; then
        cp "${produced}" "${VECTORS}/${name}.bin"
        chmod 644 "${VECTORS}/${name}.bin"
    fi
    if [ -f "${VECTORS}/${name}.bin" ] && cmp -s "${produced}" "${VECTORS}/${name}.bin"; then
        echo "PASS: ${name}"
        passed=$((passed + 1))
    else
        echo "FAIL: ${name} (differs from companion/testdata/frame_prep/nvs/${name}.bin)"
        fail=1
    fi
done

# A committed vector that no case describes is stale and would never be compared.
for vector in "${VECTORS}"/*.bin; do
    [ -e "${vector}" ] || continue
    stem=$(basename "${vector}" .bin)
    if ! printf '%s\n' "${NAMES}" | grep -Fxq "${stem}"; then
        echo "FAIL: ${stem}.bin has no case in nvs-cases.json"
        fail=1
    fi
done

[ "${fail}" -eq 0 ] || exit 1
echo "ok: ${passed} vectors equal the real generator's output"
