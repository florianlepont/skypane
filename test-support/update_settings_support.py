# SPDX-License-Identifier: AGPL-3.0-only
"""A seeded fleet for the Frame settings page tests: an owner with a frame, a
co-manager of it, a stranger, an administrator, a second frame of the same
hardware type, and releases published and promoted through the registry's own
write path. Every address, token and version is a made-up test value.

No pytest import.
"""
import json
import os

import fleet_console_support as fx
import release_policy_support as rps
from companion_app_server import InProcessAppServer

from companion import device_scope
from server import atomic_io, device_config, fleet_db, hardware
from server.firmware import registry as firmware_registry

CO_EMAIL = "co-manager@example.test"
STRANGER_EMAIL = "stranger@example.test"
LEGACY = hardware.LEGACY_KEY
OLD = "fw-v1.0.0"
NEW = "fw-v1.1.0"
NOW = rps.NOW
SUMMARY_EN = "Clearer Wi-Fi reading"
SUMMARY_FR = "Lecture Wi-Fi plus claire"
# A release whose notes are long, as real ones are: a list of notes where one
# note holds two paragraphs and one carries markup that must show as text.
LONG_NOTES = [
    "Clearer Wi-Fi reading in the health log",
    "The frame now keeps the last good picture while it checks for news.\n\n"
    "If the network drops mid-way, it tries again at the next wake.",
    "Battery estimate shown with one decimal",
    "Quieter fan curve in the sun",
    "Fixed a rare blank screen after a long sleep",
    "Text such as <b>bold</b> and <script>alert(1)</script> shows as plain text",
    "An unbroken token " + "x" * 120,
    "Smaller download for the next update",
]
# The owned frame's address and the other frame's address as the seeded fleet
# registers them: the pages must never show either.
OWNED_MAC = fx.MAC_OWNED
OTHER_MAC = fx.MAC_LIVE


class Rig:
    """The server, the seeded ids and a signed-in cookie per kind of caller."""

    def __init__(self, server, seed, cookies):
        self.server = server
        self.seed = seed
        self.cookies = cookies
        self.state_dir = server.state_dir
        self.device_id = seed.owned_id
        self.frame_dir = {
            d.id: d.state_dir for d in device_scope.load_devices(self.state_dir)
        }[seed.owned_id]
        os.makedirs(self.frame_dir, exist_ok=True)

    def path(self, tail, device_id=None):
        return "/devices/%s%s" % (device_id or self.device_id, tail)

    def get(self, who, path, lang=None):
        cookie = self.cookies[who] + ("; sp_ui_lang=%s" % lang if lang else "")
        return fx.get(self.server, cookie, path)

    def post(self, who, path, form):
        return fx.post(self.server, self.cookies[who], path, form)

    def config(self, device_id=None):
        """The stored settings of a frame (the owned frame by default)."""
        frame_dir = {
            d.id: d.state_dir for d in device_scope.load_devices(self.state_dir)
        }[device_id or self.device_id]
        return device_config.load_device_config(frame_dir)

    def save_config(self, **kwargs):
        device_config.save_device_config(self.frame_dir, **kwargs)

    def registry_path(self):
        return firmware_registry.registry_path(self.state_dir, LEGACY)

    def write_report(self, entries):
        """The device report: `entries` maps an address to (version, events)."""
        devices = {
            mac: {"fw_version": version, "reported_at": NOW, "events": events}
            for mac, (version, events) in entries.items()}
        document = {"schema": 1, "next_seq": 60, "devices": devices}
        path = firmware_registry.device_report_path(self.state_dir)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        atomic_io.atomic_write(path, json.dumps(document))

    def promote(self, version=NEW, critical=False, summary_en=SUMMARY_EN, summary_fr=SUMMARY_FR):
        outcome = firmware_registry.set_recommended(
            self.state_dir, version, now=NOW, hardware_type=LEGACY,
            summary_en=summary_en, summary_fr=summary_fr)
        assert outcome == "recommended", outcome
        if critical:
            firmware_registry.set_critical(self.state_dir, version, True, hardware_type=LEGACY)

    def stored_result(self, kind, version, at="2026-12-01T10:01:00+00:00"):
        """A last installation result in the type document, as the poll
        reconcile writes it."""
        with open(self.registry_path()) as fh:
            document = json.load(fh)
        document["policy"]["last_result"][OWNED_MAC] = {
            "kind": kind, "version": version, "at": at}
        atomic_io.atomic_write(self.registry_path(), json.dumps(document))


def event(seq, token, version):
    return {
        "seq": seq, "at": "2026-12-01T10:%02d:00+00:00" % seq, "kind": "result",
        "schedule_id": None, "token": token, "version": version}


def build(tmp_path, new_notes=None):
    """A running server over a seeded fleet: releases OLD and NEW published
    for the legacy type (NEW with `new_notes`, one short note by default),
    the owned frame running OLD, nothing promoted."""
    state_dir = str(tmp_path / "state")
    server = InProcessAppServer(state_dir)
    seed = fx.seed_fleet(state_dir)
    cookies = {
        "owner": fx.user_cookie(state_dir, email=fx.OWNER_EMAIL),
        "co": fx.user_cookie(state_dir, email=CO_EMAIL),
        "stranger": fx.user_cookie(state_dir, email=STRANGER_EMAIL),
        "admin": fx.admin_cookie(state_dir),
    }
    rig = Rig(server, seed, cookies)
    conn = fleet_db.connect(state_dir)
    try:
        co_user = fleet_db.get_user_by_email(conn, CO_EMAIL)["id"]
        fleet_db.add_co_manager(conn, seed.owned_id, co_user, None)
    finally:
        conn.close()
    rps.publish(state_dir, OLD, notes=["first"], hardware_type=LEGACY)
    rps.publish(
        state_dir, NEW,
        notes=new_notes if new_notes is not None else ["Wi-Fi reading and a clearer health log"],
        hardware_type=LEGACY)
    rig.write_report({OWNED_MAC: (OLD, [])})
    return rig
