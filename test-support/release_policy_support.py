# SPDX-License-Identifier: AGPL-3.0-only
"""Seed helpers for the release policy tests: releases published through the
registry's own path with chosen notes, registry bytes, the floor, and the
flash a redirect queued.

No pytest import. Every value is a made-up test value.
"""
import hashlib
import json
import os

from skypane_fw_image import build_image

from server import hardware
from server.firmware import registry as firmware_registry

NOW = "2026-12-01T12:00:00+00:00"


def publish(state_dir, version, notes=(), bench=False, hardware_type=hardware.LEGACY_KEY,
            published_at=NOW, released_at="2026-11-20T09:00:00+00:00"):
    """Publish a structurally valid release of `hardware_type`; its sha256."""
    os.makedirs(state_dir, exist_ok=True)
    image = build_image(version)
    path = os.path.join(state_dir, "%s-%s.bin" % (hardware_type, version))
    with open(path, "wb") as fh:
        fh.write(image)
    sha256 = hashlib.sha256(image).hexdigest()
    manifest = {
        "version": version, "sha256": sha256, "size": len(image),
        "released_at": released_at, "commit": "a" * 40,
        "notes": list(notes), "hardware_type": hardware_type,
    }
    firmware_registry.publish_release(
        state_dir, manifest, path, bench=bench, now=published_at,
        hardware_type=hardware_type)
    return sha256


def registry_bytes(state_dir, hardware_type=hardware.LEGACY_KEY):
    """The raw bytes of the type document (empty when there is none yet)."""
    path = firmware_registry.registry_path(state_dir, hardware_type)
    if not os.path.exists(path):
        return b""
    with open(path, "rb") as fh:
        return fh.read()


def policy_of(state_dir, hardware_type=hardware.LEGACY_KEY):
    return firmware_registry.load_registry(state_dir, hardware_type)["policy"]


def set_floor(state_dir, floor, hardware_type=hardware.LEGACY_KEY):
    path = firmware_registry.registry_path(state_dir, hardware_type)
    with open(path) as fh:
        document = json.load(fh)
    document["floor_version"] = floor
    with open(path, "w") as fh:
        json.dump(document, fh, indent=1, sort_keys=True)


def flash_cookie(headers):
    """The `sp_flash=...` cookie pair a redirect queued, or None."""
    for key, value in headers.items():
        if key.lower() == "set-cookie" and value.startswith("sp_flash="):
            return value.split(";")[0]
    return None
