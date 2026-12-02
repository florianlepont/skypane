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
#
# The partition table and ota_data image must match byte for byte. The
# bootloader embeds its build date and time (the 24 bytes at offset 72 of its
# descriptor), so two builds seconds apart differ there and, as a result, in
# its checksum byte and its trailing SHA-256 digest. Two bootloaders count as
# equal when they differ only in those places and each trailing digest is the
# SHA-256 of its own image: any other byte (header, flash settings, code)
# still makes the files DIFFERENT.
set -eu

# Offset (1-based, as cmp prints it) range of the embedded build date and time.
build_time_first=73
build_time_last=96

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

sha256_of() {
    if command -v sha256sum > /dev/null 2>&1; then
        sha256sum | cut -d' ' -f1
    else
        shasum -a 256 | cut -d' ' -f1
    fi
}

# True when the file ends with the SHA-256 of everything before it.
has_valid_trailing_digest() {
    size=$(wc -c < "$1" | tr -d ' ')
    [ "${size}" -gt 128 ] || return 1
    body=$(head -c $((size - 32)) "$1" | sha256_of)
    tail_hex=$(tail -c 32 "$1" | od -An -tx1 | tr -d ' \n')
    [ "${body}" = "${tail_hex}" ]
}

# True when the two bootloaders differ only in the build time, the checksum
# byte and the trailing digest, and both digests are valid.
bootloaders_differ_only_in_build_time() {
    size_a=$(wc -c < "$1" | tr -d ' ')
    size_b=$(wc -c < "$2" | tr -d ' ')
    [ "${size_a}" = "${size_b}" ] || return 1
    [ "${size_a}" -gt 128 ] || return 1
    other=$(cmp -l "$1" "$2" | awk -v size="${size_a}" \
        -v first="${build_time_first}" -v last="${build_time_last}" \
        '$1 < first || ($1 > last && $1 < size - 32) { count++ } END { print count + 0 }')
    [ "${other}" = "0" ] || return 1
    has_valid_trailing_digest "$1" && has_valid_trailing_digest "$2"
}

status=0
for name in ${files}; do
    if cmp -s "${dir_a}/${name}" "${dir_b}/${name}"; then
        echo "OK ${name}"
    elif [ "${name}" = "bootloader/bootloader.bin" ] \
        && bootloaders_differ_only_in_build_time "${dir_a}/${name}" "${dir_b}/${name}"; then
        echo "OK ${name} (build time ignored)"
    else
        size_a=$(wc -c < "${dir_a}/${name}" | tr -d ' ')
        size_b=$(wc -c < "${dir_b}/${name}" | tr -d ' ')
        echo "DIFFERENT ${name} (${size_a} bytes, ${size_b} bytes)"
        status=1
    fi
done
exit "${status}"
