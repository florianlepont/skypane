#!/bin/sh
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
#
# The rule the companion applies to the device address it writes to a frame
# (companion/static/frame-prep/api-base.js) must be the rule firmware/provision.sh
# applies. Every case in companion/testdata/frame_prep/validation-cases.json is
# run through the real `firmware/provision.sh --dry-run`: exit 0 means the
# address is accepted, exit 2 means it is refused, and the table's `valid` flag
# must agree. Any other exit status fails the case. The real script is right:
# when they disagree, fix the table and the page validator, never the script.
#
# provision.sh insists on a network name in every mode, although the console
# never writes one. `bench` below is the one fixed, valid, synthetic value that
# lets the script reach its address check; it is not part of any case. A valid
# case runs the script to its end, which needs python3 and a Docker daemon that
# can pull the pinned image; a refused case exits before Docker is used.
set -eu

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
REPO_ROOT=$(CDPATH='' cd -- "${SCRIPT_DIR}/../.." && pwd)

command -v python3 >/dev/null 2>&1 || { echo "ERROR: python3 not found on PATH" >&2; exit 1; }

exec python3 -I - "${REPO_ROOT}/firmware/provision.sh" \
    "${REPO_ROOT}/companion/testdata/frame_prep/validation-cases.json" <<'PYEOF'
import json
import os
import subprocess
import sys

provision, cases_path = sys.argv[1:3]
MAC = "aa:bb:cc:dd:ee:ff"
FIXED_NETWORK_NAME = "bench"
# Variables that would change what the script does for an unrelated reason.
DROPPED_ENV = ("SKYPANE_WIFI_PASS", "SKYPANE_LIVE_FRAME_MAC", "SKYPANE_LIVE_FRAME_PORT")


def run_case(api_base):
    env = {k: v for k, v in os.environ.items() if k not in DROPPED_ENV}
    # A new random secret is printed in the dry run's CSV; nothing is echoed.
    return subprocess.run(
        ["sh", provision, "--dry-run", MAC, "--wifi-ssid", FIXED_NETWORK_NAME,
         "--api-base", api_base],
        env=env, capture_output=True, text=True, errors="replace", check=False)


def judge(case):
    result = run_case(case["api_base"])
    status = result.returncode
    if status not in (0, 2):
        tail = result.stderr.strip().splitlines()[-1:] or ["(no message)"]
        return "FAIL: %s (provision.sh exited %d: %s)" % (case["name"], status, tail[0])
    if status == 2 and "--api-base" not in result.stderr:
        return "FAIL: %s (refused, but not for the address)" % case["name"]
    if (status == 0) != case["valid"]:
        verdict = "accepted" if status == 0 else "refused"
        return "FAIL: %s (provision.sh %s it; the table says valid=%s)" % (
            case["name"], verdict, str(case["valid"]).lower())
    return "PASS: %s" % case["name"]


with open(cases_path) as handle:
    cases = json.load(handle)["cases"]
lines = [judge(case) for case in cases]
print("\n".join(lines))
failed = [line for line in lines if line.startswith("FAIL")]
if failed:
    sys.exit(1)
print("ok: %d cases judged by the real provision.sh" % len(lines))
PYEOF
