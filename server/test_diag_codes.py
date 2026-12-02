# SPDX-License-Identifier: AGPL-3.0-only
"""The reset-reason and Wi-Fi disconnect-reason tables and the
classifications built on them."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import diag_codes  # noqa: E402
from server.diag_report import FIELDS  # noqa: E402

# Pinned literally from `esp_reset_reason_t` of the ESP-IDF release the
# firmware is built with, so an edit of the table shows up here.
RESET_NAMES = {
    0: "unknown", 1: "power-on", 2: "external", 3: "software", 4: "panic",
    5: "interrupt-watchdog", 6: "task-watchdog", 7: "other-watchdog",
    8: "deep-sleep", 9: "brownout", 10: "sdio", 11: "usb", 12: "jtag",
    13: "efuse", 14: "power-glitch", 15: "cpu-lockup",
}

WIFI_SAMPLE = {
    2: "auth-expired", 15: "four-way-handshake-timeout",
    200: "beacon-timeout", 201: "no-ap-found", 202: "auth-failed",
    203: "assoc-failed", 204: "handshake-timeout", 205: "connection-failed",
}


def test_every_reset_reason_has_its_pinned_name():
    assert dict(diag_codes.RESET_REASONS) == RESET_NAMES
    for code, name in RESET_NAMES.items():
        assert diag_codes.reset_reason_name(code) == name


def test_listed_wifi_reasons_have_their_pinned_names():
    for code, name in WIFI_SAMPLE.items():
        assert diag_codes.wifi_reason_name(code) == name


def test_the_wifi_table_stays_inside_what_the_header_can_carry():
    bound = next(f.bound for f in FIELDS if f.key == "wr")
    assert max(diag_codes.WIFI_REASONS) <= bound
    assert 0 not in diag_codes.WIFI_REASONS


@pytest.mark.parametrize("code", [31, 99, 255, 16384])
def test_an_unlisted_reset_reason_reads_as_its_number(code):
    assert diag_codes.reset_reason_name(code) == str(code)


@pytest.mark.parametrize("code", [0, 40, 100, 255])
def test_an_unlisted_wifi_reason_reads_as_its_number(code):
    assert diag_codes.wifi_reason_name(code) == str(code)


def test_none_and_non_integers_read_as_nothing():
    assert diag_codes.reset_reason_name(None) == ""
    assert diag_codes.wifi_reason_name(None) == ""
    for value in ("4", 4.0, True, [4], object()):
        assert diag_codes.reset_reason_name(value) == ""
        assert diag_codes.wifi_reason_name(value) == ""
        assert diag_codes.is_unexpected_reset(value) is False
        assert diag_codes.is_power_reset(value) is False
        assert diag_codes.is_association_failure(value) is False


def listed(predicate, codes):
    return sorted(code for code in codes if predicate(code))


def test_unexpected_resets_are_the_crashes_and_watchdogs():
    names = {RESET_NAMES[c] for c in listed(
        diag_codes.is_unexpected_reset, range(0, 32))}
    assert names == {
        "panic", "interrupt-watchdog", "task-watchdog", "other-watchdog",
        "cpu-lockup"}
    for code in (1, 3, 8, 2):
        assert diag_codes.is_unexpected_reset(code) is False
    assert diag_codes.is_unexpected_reset(None) is False


def test_power_resets_are_brownout_and_power_glitch_only():
    names = {RESET_NAMES[c] for c in listed(
        diag_codes.is_power_reset, range(0, 32))}
    assert names == {"brownout", "power-glitch"}
    assert diag_codes.is_power_reset(None) is False


def test_association_failures_are_the_reasons_for_not_joining():
    assert listed(diag_codes.is_association_failure, range(0, 256)) == [
        2, 15, 200, 201, 202, 203, 204, 205, 210, 211, 212]
    for code in (0, 8, 36, 39, 207):
        assert diag_codes.is_association_failure(code) is False
    assert diag_codes.is_association_failure(None) is False


def test_every_association_failure_has_a_name():
    for code in range(0, 256):
        if diag_codes.is_association_failure(code):
            assert diag_codes.wifi_reason_name(code) != str(code)
