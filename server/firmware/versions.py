# SPDX-License-Identifier: AGPL-3.0-only
"""Release version helpers and the result-token vocabulary shared by the
firmware offer code: the floor version, the attempt cap, the release tag
pattern, the device result tokens and the version parser. A typed leaf
with no imports beyond the standard library, so the typed offer policy
and the untyped registry code can both depend on it.
`server/firmware/offer.py` and `server/firmware/registry.py` re-export
every name defined here, so existing callers keep one import.
"""
import re

# The default floor version, and how many counted failures a scheduled
# release survives before it is no longer offered.
FLOOR_VERSION = "fw-v1.0.0"
MAX_ATTEMPTS = 3

# The release tag pattern (RELEASE_TAG_RE in the registry module) plus an
# optional bench-build suffix ("-<slug>"), e.g. "fw-v1.3.0-bench1". Total
# length is capped separately at 31 (the ESP-IDF app descriptor's version
# field) by every caller that matches against this pattern -- the pattern
# itself cannot express a length bound on the whole string.
VERSION_RE = re.compile(
    r"\Afw-v(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})"
    r"(?:-[a-z0-9][a-z0-9.-]{0,23})?\Z"
)
VERSION_MAX_LEN = 31

RESULT_TOKENS = (
    "trial", "installed", "rollback", "deferred-battery",
    "fail-download", "fail-size", "fail-hash", "fail-image",
    "fail-floor", "fail-interrupted",
)
# The tokens that count toward MAX_ATTEMPTS: a rollback and every
# fail-* outcome. "trial" and "deferred-battery" never count.
COUNTED_FAILURES = frozenset(
    token for token in RESULT_TOKENS
    if token == "rollback" or token.startswith("fail-")
)


# --- Version helpers ---------------------------------------------------
#
# Versions are ordered on (major, minor, patch) only: the bench suffix is
# ignored, so a bench build ties with the release of the same number. The
# explicit schedule offers any release that differs from the running one
# (a voluntary downgrade is allowed); the recommended path additionally
# requires the running version to order strictly below the target.

def parse_version(text: object) -> tuple[int, int, int] | None:
    """(major, minor, patch) for a VERSION_RE match at most
    VERSION_MAX_LEN characters long (the suffix is ignored for
    ordering), else None. Never raises.
    """
    if not isinstance(text, str) or len(text) > VERSION_MAX_LEN:
        return None
    match = VERSION_RE.match(text)
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


# What a firmware can do, by the first release that does it. The server
# sends a device field or shows a hint only to a firmware at or above the
# version named here (bench builds of the same number included).
# wifi_setup: the frame opens its own access point and setup page, and
# answers the display response's `wifi_setup` request.
# setup_panel: the frame draws its setup screens in the language and
# visible window of the display response's `panel` object.
CAPABILITIES = {
    "wifi_setup": "fw-v1.2.6",
    "setup_panel": "fw-v1.2.7",
}


def has_capability(fw_version: object, name: str) -> bool:
    """True when `fw_version` is at or above the first release with
    capability `name`. False for an unknown capability or an unparsable
    version -- never raises."""
    since = CAPABILITIES.get(name)
    return since is not None and at_or_above_floor(fw_version, since)


def at_or_above_floor(version: object, floor: object) -> bool:
    """False for anything unparsable on either side -- never raises."""
    parsed_version = parse_version(version)
    parsed_floor = parse_version(floor)
    if parsed_version is None or parsed_floor is None:
        return False
    return parsed_version >= parsed_floor
