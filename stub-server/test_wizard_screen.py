#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's panel screens through the device server: a pending frame
prepared for the getting-started wizard shows "scan this new code" with a QR
code to its short link (its own pairing code), a classic pending frame keeps
the pairing screen, and once claimed the frame shows "continue on your
phone" with the step bar at the owner's last page and a QR code to the
wizard until its owner reaches the last page, then its picture again (the
first one served is recorded)."""
import hashlib
import os
import sys
import urllib.request

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _p in (REPO_ROOT, HERE, os.path.join(REPO_ROOT, "test-support")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import byos_server  # noqa: E402
import byos_wizard  # noqa: E402
from skypane_frame_server import FrameServer  # noqa: E402
from skypane_live_state import seed_live_like_state  # noqa: E402

from server import fleet_db, fleet_migrate, fleet_ops, hardware, wizard_state  # noqa: E402
from server.pairing import code as pairing_code  # noqa: E402
from server.pairing import image as pairing_image  # noqa: E402

OWNER_EMAIL = "owner@example.com"
MAC = "aa:bb:cc:00:11:33"
SECRET_HEX = "cd" * 32
SECRET_SHA = hashlib.sha256(SECRET_HEX.encode()).hexdigest()
CLAIM_SHA = hashlib.sha256(b"ABCDEFGHIJKLMNOPQRSTUVWXY2").hexdigest()
CODE = "ABCD2345"
ORIGIN = "https://cadre.example.test"
ACTOR = fleet_db.AuditActor(None, "test", None)


def _register(state_dir, wizard):
    seed_live_like_state(state_dir)
    fleet_migrate.migrate(state_dir, OWNER_EMAIL, dry_run=False)
    conn = fleet_db.connect(state_dir, create=False)
    try:
        pending = fleet_ops.register_frame(conn, MAC, SECRET_SHA, hardware.LEGACY_KEY, ACTOR)
        if wizard:
            fleet_db.set_pending_claim(conn, pending, CLAIM_SHA)
            conn.commit()
        owner = int(conn.execute("SELECT id FROM users LIMIT 1").fetchone()["id"])
        return pending, owner, fleet_db.get_pending(conn, pending)
    finally:
        conn.close()


def _profile():
    return hardware.get_profile(hardware.LEGACY_KEY, os.environ)


@pytest.mark.parametrize("wizard", (True, False), ids=("prepared", "classic"))
def test_a_pending_frame_prepared_for_the_wizard_shows_the_scan_screen(
        tmp_path, monkeypatch, wizard):
    state_dir = str(tmp_path)
    _pending, _owner, row = _register(state_dir, wizard)
    monkeypatch.setenv("SKYPANE_COMPANION_HOST", "cadre.example.test")
    monkeypatch.setattr(pairing_code, "generate_code", lambda: CODE)
    image, _sleep = byos_server._pending_panel(state_dir, row, _profile(), 1000, None, None)
    scan_panel = pairing_image.render_scan_image(
        _profile(), ORIGIN + "/c/" + CODE, "cadre.example.test/c/" + CODE, "fr")
    pairing_panel = pairing_image.render_pairing_image(_profile(), CODE)
    assert image == (scan_panel if wizard else pairing_panel)


def test_without_the_companion_address_the_screen_has_no_qr_code(tmp_path, monkeypatch):
    state_dir = str(tmp_path)
    _pending, _owner, row = _register(state_dir, True)
    for name in ("SKYPANE_COMPANION_HOST", "SKYPANE_COMPANION_PUBLIC_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(pairing_code, "generate_code", lambda: CODE)
    image, _sleep = byos_server._pending_panel(state_dir, row, _profile(), 1000, None, None)
    assert image == pairing_image.render_scan_image(_profile(), None, None, "fr")


def test_the_resume_code_opens_only_a_prepared_frame_and_claims_it_into_the_wizard(tmp_path):
    state_dir = str(tmp_path)
    pending, owner, _row = _register(state_dir, True)
    salt = pairing_code.new_salt()
    conn = fleet_db.connect(state_dir, create=False)
    try:
        conn.execute(
            "UPDATE pending_devices SET code_salt = ?, code_hash = ?, code_expires_at = ? "
            "WHERE id = ?", (salt, pairing_code.hash_code(salt, CODE), 4102444800, pending))
        conn.commit()
        assert fleet_ops.resume_code_opens(conn, CODE.lower())
        assert not fleet_ops.resume_code_opens(conn, "ABCD2346")
        conn.execute("UPDATE pending_devices SET claim_sha256 = NULL")
        conn.commit()
        assert not fleet_ops.resume_code_opens(conn, CODE)
        with pytest.raises(fleet_ops.ClaimRefused):
            fleet_ops.claim_resume_code(conn, state_dir, CODE, owner, ACTOR)
        conn.execute("UPDATE pending_devices SET claim_sha256 = ?", (CLAIM_SHA,))
        conn.commit()
        result = fleet_ops.claim_resume_code(conn, state_dir, CODE, owner, ACTOR)
        detail = conn.execute(
            "SELECT detail FROM audit_log WHERE action = 'pairing.claim'").fetchone()["detail"]
    finally:
        conn.close()
    assert '"via": "welcome_resume"' in detail and CODE not in detail
    assert wizard_state.is_open(os.path.join(state_dir, "devices", result.device_id))


def _display(server, token):
    status, doc = server.display(token, {"X-Battery-Mv": "3900", "X-Fw-Version": "1.0.0"})
    assert status == 200
    with urllib.request.urlopen(server.base_url + "/" + doc["image_url"].split("/", 3)[3],
                                timeout=10) as resp:
        return resp.read()


def test_a_claimed_frame_shows_the_continue_screen_until_the_wizard_ends(tmp_path):
    state_dir = str(tmp_path)
    pending, owner, _row = _register(state_dir, True)
    server = FrameServer(state_dir, env_overrides={"SKYPANE_COMPANION_HOST": "cadre.example.test"})
    server.start()
    try:
        status, doc = server.setup(MAC, SECRET_HEX)
        assert status == 200
        token = doc["device_token"]
        conn = fleet_db.connect(state_dir, create=False)
        try:
            result = fleet_ops.claim_by_token(conn, state_dir, CLAIM_SHA, owner, ACTOR)
        finally:
            conn.close()
        device_dir = os.path.join(state_dir, "devices", result.device_id)
        expected = pairing_image.render_continue_image(_profile(), ORIGIN + "/start", 5, "fr")
        assert _display(server, token) == expected
        # The step bar follows the page the owner last opened.
        wizard_state.note_step(device_dir, 7)
        assert _display(server, token) == pairing_image.render_continue_image(
            _profile(), ORIGIN + "/start", 7, "fr")
        assert not wizard_state.first_image_shown(device_dir)
        # Once its owner reached the wizard's last page the frame shows its
        # picture, and the first one served is the wizard's first image.
        wizard_state.mark_choices_done(device_dir)
        with open(os.path.join(device_dir, "panel.bin"), "rb") as fh:
            picture = fh.read()
        assert _display(server, token) == picture
        assert wizard_state.first_image_shown(device_dir)
        wizard_state.finish(device_dir)
        assert _display(server, token) == picture
    finally:
        server.stop()


def test_the_screen_addresses_come_from_configuration_only(monkeypatch):
    monkeypatch.setenv("SKYPANE_COMPANION_PUBLIC_URL", "https://site.example.test/")
    assert byos_wizard.resume_text("abcd-2345") == "https://site.example.test/c/ABCD2345"
    monkeypatch.setenv("SKYPANE_COMPANION_PUBLIC_URL", "http://site.example.test")
    assert byos_wizard.resume_text(CODE) is None
