# SPDX-License-Identifier: AGPL-3.0-only
"""Which firmware versions have a capability (server/firmware/versions.py)."""
from server.firmware import versions


def _since():
    return versions.CAPABILITIES["wifi_setup"]


def _bump(version, minor=0, patch=0):
    major, mi, pa = versions.parse_version(version)
    return "fw-v%d.%d.%d" % (major, mi + minor, pa + patch)


def test_wifi_setup_from_its_first_release_on():
    since = _since()
    assert versions.has_capability(since, "wifi_setup")
    assert versions.has_capability(_bump(since, patch=1), "wifi_setup")
    assert versions.has_capability(_bump(since, minor=1), "wifi_setup")


def test_a_bench_build_of_that_release_has_it():
    assert versions.has_capability(_since() + "-bench1", "wifi_setup")


def test_older_firmware_does_not_have_it():
    assert not versions.has_capability("fw-v1.2.3", "wifi_setup")
    assert not versions.has_capability("fw-v1.0.0", "wifi_setup")


def test_unknown_or_malformed_answers_false():
    assert not versions.has_capability(_since(), "teleport")
    for bad in (None, "", "1.3.0", "fw-v1.3", 130, "fw-v1.3.0;drop"):
        assert not versions.has_capability(bad, "wifi_setup")
