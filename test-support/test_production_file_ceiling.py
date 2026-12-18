# SPDX-License-Identifier: AGPL-3.0-only
"""The production file-length ceiling outside the companion: no Python
module of the server, the device server, the deploy tooling, the hardware
tools or the scripts grows past `FILE_LINE_LIMIT` lines unless it is named
below with its reason. The companion's own ceiling, with the same limit,
is companion/test_structure_guards.py.

Counts lines only; it never parses or reads what the code says.
"""
import os
import subprocess

from skypane_test_support import REPO_ROOT

FILE_LINE_LIMIT = 1500

_ROOTS = ("server", "stub-server", "deploy", "hardware", "scripts", "adsb-test")

# Modules allowed over the ceiling, each with the reason a split would cost
# more than it gives. An entry that falls back under the ceiling fails the
# last test below, so the list only shrinks.
TRACKED_FILE_EXCEPTIONS = {
    "hardware/logtools.py": (
        "the bench log tool is one standalone script copied to the bench host; its "
        "subcommands share the parsers, so a split would ship several files"
    ),
    "server/poll_cycle.py": (
        "one poll cycle's ordered steps around one shared context; a split would "
        "scatter the order the cycle relies on"
    ),
    "server/fleet_db.py": (
        "the fleet database's one access module (connection, transactions and every "
        "table's reads and writes); its callers import it as one unit"
    ),
    "stub-server/byos_server.py": (
        "the device protocol's request handler and its entry point; the protocol's "
        "helpers already live in the byos_*.py modules beside it"
    ),
}


def _production_modules():
    listed = subprocess.run(
        ["git", "ls-files", "--", *("%s/*.py" % root for root in _ROOTS)],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.split()
    for path in listed:
        name = os.path.basename(path)
        if name.startswith("test_") or name == "conftest.py" or path.startswith("server/vendor/"):
            continue
        if "/tests/" in path:
            continue
        yield path


def _line_count(path):
    with open(os.path.join(REPO_ROOT, path), "rb") as handle:
        return sum(1 for _ in handle)


def test_no_production_module_outside_the_companion_exceeds_the_line_ceiling():
    over = {path: _line_count(path) for path in _production_modules()}
    over = {path: count for path, count in over.items() if count > FILE_LINE_LIMIT}
    unexpected = sorted(set(over) - set(TRACKED_FILE_EXCEPTIONS))
    assert unexpected == [], (
        "module(s) over the %d-line ceiling, not in TRACKED_FILE_EXCEPTIONS: %s" % (
            FILE_LINE_LIMIT, ", ".join("%s (%d lines)" % (p, over[p]) for p in unexpected)))


def test_every_tracked_exception_is_still_over_the_ceiling_and_has_a_reason():
    for path, reason in TRACKED_FILE_EXCEPTIONS.items():
        assert reason.strip(), path
        assert _line_count(path) > FILE_LINE_LIMIT, (
            "%s is back under the ceiling: drop it from TRACKED_FILE_EXCEPTIONS" % path)
