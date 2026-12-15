#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# The claim token key the Prepare and Reset pages write into the secret
# partition image (companion/static/frame-prep/nvs-image.js) must be the key
# the firmware reads (firmware/main/nvs_schema.h), and the token length the
# page checks must be the length the firmware expects. Reads each side as
# text and needs no ESP-IDF, no Docker and no browser.
set -eu

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
REPO_ROOT=$(CDPATH='' cd -- "${SCRIPT_DIR}/../.." && pwd)
PAGE="${REPO_ROOT}/companion/static/frame-prep/nvs-image.js"
HEADER="${REPO_ROOT}/firmware/main/nvs_schema.h"

# The NVS key limit: 15 characters plus the terminator.
KEY_LIMIT=15

page_key=$(sed -n 's/^export const KEY_CLAIM = "\([^"]*\)";$/\1/p' "${PAGE}")
page_len=$(sed -n 's/^const CLAIM_PATTERN = \/^\[A-Z2-7\]{\([0-9]*\)}\$\/;$/\1/p' "${PAGE}")
firmware_key=$(sed -n 's/^#define FP_NVS_CLAIM "\([^"]*\)"$/\1/p' "${HEADER}")
firmware_len=$(sed -n 's/^#define FP_NVS_CLAIM_LEN \([0-9]*\)$/\1/p' "${HEADER}")

fail=0
for pair in "page key:${page_key}" "page length:${page_len}" \
    "firmware key:${firmware_key}" "firmware length:${firmware_len}"; do
    if [ -z "${pair#*:}" ]; then
        echo "FAIL: could not read the ${pair%%:*} (nvs-image.js or nvs_schema.h changed shape)"
        fail=1
    fi
done
[ "${fail}" -eq 0 ] || exit 1

if [ "${page_key}" != "${firmware_key}" ]; then
    echo "FAIL: page key '${page_key}' != firmware key '${firmware_key}'"
    fail=1
fi
if [ "${page_len}" != "${firmware_len}" ]; then
    echo "FAIL: page length ${page_len} != firmware length ${firmware_len}"
    fail=1
fi
if [ "${#firmware_key}" -gt "${KEY_LIMIT}" ]; then
    echo "FAIL: key '${firmware_key}' is longer than ${KEY_LIMIT} characters (the NVS limit)"
    fail=1
fi
[ "${fail}" -eq 0 ] || exit 1
echo "PASS: claim token key '${firmware_key}' (${firmware_len} characters) agrees in the page and the firmware"
