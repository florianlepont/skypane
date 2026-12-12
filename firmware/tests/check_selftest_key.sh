#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# The self-test request the Prepare and Reset pages write into the secret
# partition image (companion/static/frame-prep/nvs-image.js) must be the key
# and the value the firmware reads (firmware/main/nvs_schema.h): a page that
# spelled the key differently would prepare frames the firmware never runs the
# self-test for, with every other check green. Reads each side as text and
# needs no ESP-IDF, no Docker and no browser.
set -eu

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
REPO_ROOT=$(CDPATH='' cd -- "${SCRIPT_DIR}/../.." && pwd)
PAGE="${REPO_ROOT}/companion/static/frame-prep/nvs-image.js"
HEADER="${REPO_ROOT}/firmware/main/nvs_schema.h"

# The NVS key limit: 15 characters plus the terminator.
KEY_LIMIT=15

page_key=$(sed -n 's/^export const KEY_SELF_TEST_REQUEST = "\([^"]*\)";$/\1/p' "${PAGE}")
page_value=$(sed -n 's/^export const VALUE_SELF_TEST_REQUEST = "\([^"]*\)";$/\1/p' "${PAGE}")
firmware_key=$(sed -n 's/^#define FP_NVS_SELFTEST_REQUEST "\([^"]*\)"$/\1/p' "${HEADER}")
firmware_value=$(sed -n 's/^#define FP_NVS_SELFTEST_REQUEST_VALUE "\([^"]*\)"$/\1/p' "${HEADER}")

fail=0

for pair in "page key:${page_key}" "page value:${page_value}" \
    "firmware key:${firmware_key}" "firmware value:${firmware_value}"; do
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
if [ "${page_value}" != "${firmware_value}" ]; then
    echo "FAIL: page value '${page_value}' != firmware value '${firmware_value}'"
    fail=1
fi
if [ "${#firmware_key}" -gt "${KEY_LIMIT}" ]; then
    echo "FAIL: key '${firmware_key}' is longer than ${KEY_LIMIT} characters (the NVS limit)"
    fail=1
fi
if [ "${firmware_value}" != "1" ]; then
    echo "FAIL: value '${firmware_value}' must be the single character 1"
    fail=1
fi
[ "${fail}" -eq 0 ] || exit 1
echo "PASS: self-test request '${firmware_key}' = '${firmware_value}' agrees in the page and the firmware"
