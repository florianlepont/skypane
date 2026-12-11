#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# The application never writes or erases the `secret` NVS partition: only
# firmware/provision.sh and the console's frame preparation write it, and
# the Wi-Fi networks entered on the setup page live in the default
# partition (main/wifi_overlay.c). This check fails when application code
#   1. erases a named NVS partition (nvs_flash_erase_partition); the
#      default partition's own recovery erase (nvs_flash_erase) is allowed;
#   2. opens a namespace on a named partition anywhere but nvs_util.c's
#      open_handle(), or calls open_handle() with a partition and a mode
#      other than NVS_READONLY;
#   3. names the secret partition in any call other than
#      nvs_flash_init_partition, nvs_flash_deinit_partition and the
#      read-only fp_nvs_get_str_from, or in an error message.
#
# Usage: firmware/tests/check_secret_read_only.sh
set -eu

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
MAIN="${SCRIPT_DIR}/../main"
fail=0

bad=$(grep -nE '\bnvs_flash_erase_partition\s*\(' "${MAIN}"/*.c || true)
if [ -n "${bad}" ]; then
    echo "secret-read-only: application code erases a named NVS partition:" >&2
    echo "${bad}" >&2
    fail=1
fi

bad=$(grep -nE '\bnvs_open_from_partition\s*\(' "${MAIN}"/*.c \
      | grep -v '/nvs_util\.c:' || true)
if [ -n "${bad}" ]; then
    echo "secret-read-only: named-partition open outside nvs_util.c:" >&2
    echo "${bad}" >&2
    fail=1
fi

bad=$(grep -nE '\bopen_handle\s*\(' "${MAIN}/nvs_util.c" \
      | grep -vE 'static esp_err_t open_handle\(' \
      | grep -vE 'open_handle\(NULL,' \
      | grep -vE 'open_handle\(partition, NVS_READONLY,' || true)
if [ -n "${bad}" ]; then
    echo "secret-read-only: nvs_util.c opens a named partition for writing:" >&2
    echo "${bad}" >&2
    fail=1
fi

bad=$(grep -nE 'FP_NVS_SECRET_PARTITION' "${MAIN}"/*.c \
      | grep -vE 'nvs_flash_(de)?init_partition\(FP_NVS_SECRET_PARTITION\)' \
      | grep -vE 'fp_nvs_get_str_from\(FP_NVS_SECRET_PARTITION' || true)
# A line that only continues a log message is allowed: it names the
# partition, it does not touch it.
bad=$(printf '%s\n' "${bad}" | grep -vE '^\S+:[0-9]+:\s+FP_NVS_SECRET_PARTITION\);$' \
      | grep -v '^$' || true)
if [ -n "${bad}" ]; then
    echo "secret-read-only: unexpected use of the secret partition:" >&2
    echo "${bad}" >&2
    fail=1
fi

if [ "${fail}" -ne 0 ]; then
    exit 1
fi
echo "secret-read-only: PASS"
