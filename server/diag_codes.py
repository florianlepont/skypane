# SPDX-License-Identifier: AGPL-3.0-only
"""Names and classes of the codes a frame reports in its X-Diag header.

The reset reasons are the values of `esp_reset_reason_t` (`esp_system.h`) and
the Wi-Fi disconnect reasons the values of `wifi_err_reason_t`
(`esp_wifi_types_generic.h`) of ESP-IDF 5.3.1, the release the firmware is
built with. A code outside a table is shown as its number alone: no name is
ever guessed. A firmware built with another ESP-IDF release is read against
these tables until they are updated, so a name is the one of the build the
tables come from.

The classification helpers decide what the admin card and the
plain-language state say about a code; each takes an int or None and never
raises. Pure data and small functions, stdlib only.
"""
from typing import Optional

RESET_REASONS: dict[int, str] = {
    0: "unknown",
    1: "power-on",
    2: "external",
    3: "software",
    4: "panic",
    5: "interrupt-watchdog",
    6: "task-watchdog",
    7: "other-watchdog",
    8: "deep-sleep",
    9: "brownout",
    10: "sdio",
    11: "usb",
    12: "jtag",
    13: "efuse",
    14: "power-glitch",
    15: "cpu-lockup",
}

# Every reason the Wi-Fi driver defines. 0 is not one of them: a frame that
# reports 0 reports that no disconnect was recorded.
WIFI_REASONS: dict[int, str] = {
    1: "unspecified",
    2: "auth-expired",
    3: "auth-leave",
    4: "assoc-expired",
    5: "assoc-too-many",
    6: "not-authenticated",
    7: "not-associated",
    8: "assoc-leave",
    9: "assoc-not-authenticated",
    10: "disassoc-power-capability-bad",
    11: "disassoc-supported-channel-bad",
    12: "bss-transition-disassoc",
    13: "invalid-ie",
    14: "mic-failure",
    15: "four-way-handshake-timeout",
    16: "group-key-update-timeout",
    17: "ie-in-four-way-differs",
    18: "group-cipher-invalid",
    19: "pairwise-cipher-invalid",
    20: "akmp-invalid",
    21: "unsupported-rsn-ie-version",
    22: "invalid-rsn-ie-cap",
    23: "802.1x-auth-failed",
    24: "cipher-suite-rejected",
    25: "tdls-peer-unreachable",
    26: "tdls-unspecified",
    27: "ssp-requested-disassoc",
    28: "no-ssp-roaming-agreement",
    29: "bad-cipher-or-akm",
    30: "not-authorized-this-location",
    31: "service-change-precludes-ts",
    32: "unspecified-qos",
    33: "not-enough-bandwidth",
    34: "missing-acks",
    35: "exceeded-txop",
    36: "sta-leaving",
    37: "end-ba",
    38: "unknown-ba",
    39: "timeout",
    46: "peer-initiated",
    47: "ap-initiated",
    48: "invalid-ft-action-frame-count",
    49: "invalid-pmkid",
    50: "invalid-mde",
    51: "invalid-fte",
    67: "transmission-link-establish-failed",
    68: "alternative-channel-occupied",
    200: "beacon-timeout",
    201: "no-ap-found",
    202: "auth-failed",
    203: "assoc-failed",
    204: "handshake-timeout",
    205: "connection-failed",
    206: "ap-tsf-reset",
    207: "roaming",
    208: "assoc-comeback-time-too-long",
    209: "sa-query-timeout",
    210: "no-ap-found-compatible-security",
    211: "no-ap-found-authmode-threshold",
    212: "no-ap-found-rssi-threshold",
}

# A restart nobody asked for: a crash, a watchdog or a CPU lock-up.
_UNEXPECTED_RESETS = frozenset({4, 5, 6, 7, 15})

# A restart caused by the supply: brownout and power glitch.
_POWER_RESETS = frozenset({9, 14})

# The reasons that mean the frame could not join its network: authentication
# expired or failed, association failed, a handshake timed out, no access
# point was found (also by security, authmode or signal threshold), the
# beacons were lost, or the connection failed.
_ASSOCIATION_FAILURES = frozenset({
    2, 15, 200, 201, 202, 203, 204, 205, 210, 211, 212,
})


def _as_code(code: object) -> Optional[int]:
    """`code` when it is a real integer (a bool is not one), else None."""
    if isinstance(code, int) and not isinstance(code, bool):
        return code
    return None


def _name(table: dict[int, str], code: object) -> str:
    number = _as_code(code)
    if number is None:
        return ""
    return table.get(number, str(number))


def reset_reason_name(code: object) -> str:
    """The name of an ESP-IDF reset reason, its number alone when the table
    does not list it, and an empty string for None."""
    return _name(RESET_REASONS, code)


def wifi_reason_name(code: object) -> str:
    """The name of a Wi-Fi disconnect reason, its number alone when the
    table does not list it (0 included), and an empty string for None."""
    return _name(WIFI_REASONS, code)


def is_unexpected_reset(code: object) -> bool:
    """True for a panic, a watchdog reset or a CPU lock-up; false for a
    power-on, a deep-sleep wake, a software or an external reset and for a
    code that is not an integer."""
    return _as_code(code) in _UNEXPECTED_RESETS


def is_power_reset(code: object) -> bool:
    """True for a brownout or a power glitch only."""
    return _as_code(code) in _POWER_RESETS


def is_association_failure(code: object) -> bool:
    """True for a Wi-Fi reason that means the frame could not join; false
    for 0, for a normal leave and for any other code."""
    return _as_code(code) in _ASSOCIATION_FAILURES
