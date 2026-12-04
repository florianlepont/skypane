# SPDX-License-Identifier: AGPL-3.0-only
"""Fixtures for the update-policy tests: the live frame plus several frames
of one simulated hardware type, a release published for that type and the
request headers a frame sends.

Simulated hardware types exist only while SKYPANE_SIM_HARDWARE=1. The
helpers here set and restore that variable for their own calls; a
FrameServer that must serve these frames has to be started with the variable
in its environment (`skypane_two_device_fleet.sim_hardware_env` or the
server's `env_overrides`).
"""
from __future__ import annotations

import hashlib
import os
from types import SimpleNamespace

import skypane_live_state as live_state
from skypane_fw_image import build_image
from skypane_two_device_fleet import _simulated_device, sim_hardware_env

from server import device_dirs, fleet_db, hardware
from server.firmware import registry as firmware_registry

_FILL_BASE = 0x50


def seed_same_type_frames(state_dir: str, count: int) -> SimpleNamespace:
    """The live frame plus `count` frames of the simulated clone type, each
    with its own `aa:bb:cc:dd:ee:xx` address, token and directory.

    Returns a namespace with `live` and `frames` (a list, in creation order).
    """
    seeded = live_state.seed_live_like_state(state_dir)
    conn = fleet_db.connect(state_dir)
    try:
        live_row = fleet_db.get_device_by_mac(conn, seeded.mac)
        assert live_row is not None
        owner_id = int(live_row["owner_user_id"])
        live = SimpleNamespace(
            id=str(live_row["id"]), mac=seeded.mac, secret_hex=seeded.secret_hex,
            token=seeded.token, state_dir=state_dir, fill=None,
            hardware_type=hardware.LEGACY_KEY)
        device_dirs.record_live_macs(state_dir, {seeded.mac})
        with sim_hardware_env(), fleet_db.transaction(conn):
            frames = [
                _simulated_device(
                    state_dir, conn, owner_id, index, hardware.SIM_CLONE_KEY,
                    _FILL_BASE + index)
                for index in range(1, count + 1)
            ]
    finally:
        conn.close()
    return SimpleNamespace(live=live, frames=frames)


def publish_for_type(state_dir: str, version: str, hardware_type: str) -> str:
    """Publish a structurally valid image for `hardware_type` through the
    registry's own publish path; returns the image's sha256.
    """
    image_bytes = build_image(version)
    image_path = os.path.join(
        state_dir, "update-fleet-%s-%s.bin" % (hardware_type, version))
    with open(image_path, "wb") as fh:
        fh.write(image_bytes)
    sha256 = hashlib.sha256(image_bytes).hexdigest()
    manifest = {
        "version": version, "sha256": sha256, "size": len(image_bytes),
        "released_at": "2026-01-01T00:00:00Z", "commit": "a" * 40,
        "notes": [], "hardware_type": hardware_type,
    }
    with sim_hardware_env():
        firmware_registry.publish_release(
            state_dir, manifest, image_path, hardware_type=hardware_type)
    return sha256


def frame_headers(
    frame: SimpleNamespace,
    fw_version: str,
    battery_mv: str | None = "3900",
    ota_result: str | None = None,
) -> dict[str, str]:
    """The headers `frame` sends when it polls for its image, without the
    Authorization header (the FrameServer adds the token itself). A
    `battery_mv` of None sends no battery header at all.
    """
    headers = {
        "X-Fw-Version": fw_version,
        "X-Boot-Reason": "timer",
        "X-Rssi": "-60",
    }
    if battery_mv is not None:
        headers["X-Battery-Mv"] = battery_mv
    if ota_result is not None:
        headers["X-Ota-Result"] = ota_result
    return headers
