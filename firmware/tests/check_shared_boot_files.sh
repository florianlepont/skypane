#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# Two board builds must produce the same bootloader, partition table and
# ota_data image: a release publishes one set of those three files and the
# console flashes it to either board. Usage:
#   check_shared_boot_files.sh <build-dir-a> <build-dir-b>
# Prints OK or DIFFERENT (with both sizes) per file. Exit status: 0 when all
# three are equal, 1 when any differs, 2 for a usage error or a missing file.
set -eu

if [ "$#" -ne 2 ]; then
    echo "usage: check_shared_boot_files.sh <build-dir-a> <build-dir-b>" >&2
    exit 2
fi
dir_a=$1
dir_b=$2
files="bootloader/bootloader.bin partition_table/partition-table.bin ota_data_initial.bin"

for dir in "${dir_a}" "${dir_b}"; do
    for name in ${files}; do
        if [ ! -f "${dir}/${name}" ]; then
            echo "missing file: ${dir}/${name}" >&2
            exit 2
        fi
    done
done

status=0
for name in ${files}; do
    if cmp -s "${dir_a}/${name}" "${dir_b}/${name}"; then
        echo "OK ${name}"
    else
        size_a=$(wc -c < "${dir_a}/${name}" | tr -d ' ')
        size_b=$(wc -c < "${dir_b}/${name}" | tr -d ' ')
        echo "DIFFERENT ${name} (${size_a} bytes, ${size_b} bytes)"
        status=1
    fi
done
exit "${status}"
