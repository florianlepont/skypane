# SPDX-License-Identifier: AGPL-3.0-only
"""Seed for the Console release pages: a rollout on the type the seeded frames have, and a
second type no seeded frame has (the Releases page is served for it without a redirect).

No pytest import. Every version, hash and MAC here is a made-up test value. Shared by the
Console release browser tests, the closing sweep and the screenshot tool.
"""
import contextlib
import json
import os

import fleet_console_support as fx
import release_policy_support as rps

from server import atomic_io, hardware
from server.firmware import registry as firmware_registry

OLD = "fw-v1.3.0"
NEW = "fw-v1.4.0"
PAUSED = "fw-v1.5.0"
FRAMELESS_TYPE = hardware.EVALUATION_KEY
FRAMELESS_VERSIONS = ("fw-v0.9.0", "fw-v1.0.0", "fw-v1.1.0")
SECOND_HARDWARE_ENV = {hardware.SECOND_ENV_VAR: "1"}
POLICY_ROUTE = "/console/versions"
RELEASES_ROUTE = "/update?type=%s" % FRAMELESS_TYPE


@contextlib.contextmanager
def second_hardware_env():
    """The second-hardware flag set for the block (the Releases type is usable only then)."""
    old = os.environ.get(hardware.SECOND_ENV_VAR)
    os.environ[hardware.SECOND_ENV_VAR] = "1"
    try:
        yield
    finally:
        if old is None:
            os.environ.pop(hardware.SECOND_ENV_VAR, None)
        else:
            os.environ[hardware.SECOND_ENV_VAR] = old


def seed_release_pages(state_dir):
    """The live frame's type with a promoted critical release, a paused release and an older one
    the frames still run; the owned frame used its three attempts on the promoted release (so
    the Frames in error block shows). A second type with two releases and no frame."""
    kind = hardware.LEGACY_KEY
    for version in (OLD, NEW, PAUSED):
        rps.publish(state_dir, version, notes=["note of %s" % version], hardware_type=kind)
    assert firmware_registry.set_recommended(
        state_dir, NEW, now=rps.NOW, hardware_type=kind, summary_en="note",
        summary_fr="note") == "recommended"
    assert firmware_registry.set_critical(state_dir, NEW, True, hardware_type=kind) == "critical"
    assert firmware_registry.pause_release(
        state_dir, PAUSED, now=rps.NOW, hardware_type=kind) == "paused"
    devices = {
        mac: {"fw_version": OLD, "reported_at": rps.NOW, "events": [], "hardware_type": kind}
        for mac in (fx.MAC_LIVE, fx.MAC_OWNED)}
    atomic_io.atomic_write(
        firmware_registry.device_report_path(state_dir),
        json.dumps({"schema": 1, "next_seq": 40, "devices": devices}))
    path = firmware_registry.registry_path(state_dir, kind)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["devices"].setdefault(NEW, {})[fx.MAC_OWNED] = {
        "attempts": 3, "last_token": "fail-hash", "last_at": rps.NOW, "installed_at": None}
    atomic_io.atomic_write(path, json.dumps(document))
    with second_hardware_env():
        for version in FRAMELESS_VERSIONS:
            rps.publish(state_dir, version, notes=["note of %s" % version],
                        hardware_type=FRAMELESS_TYPE)
