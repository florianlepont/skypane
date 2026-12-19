# SPDX-License-Identifier: AGPL-3.0-only
"""The photo path and the plane path load nothing of each other.

Proved by importing each side in a fresh child interpreter and looking at
`sys.modules`, never by reading source: a photo change can then never move
a plane pixel, and the plane never pays for photo code.
"""
from __future__ import annotations

import json
import subprocess
import sys

from skypane_test_support import REPO_ROOT, child_env

# The only server modules the photo path may load.
PHOTO_ALLOWED = {
    "server",
    "server.photo",
    "server.panel_format",
    "server.hardware",
    "server.device_policy",
    "server.frame_window",
    "server.visible_window",
}

_PHOTO_SCRIPT = """
import json, pkgutil, sys, importlib
import server.photo
for info in pkgutil.iter_modules(server.photo.__path__):
    if not info.name.startswith("test_"):
        importlib.import_module("server.photo." + info.name)
print(json.dumps(sorted(name for name in sys.modules
                        if name == "server" or name.startswith("server."))))
"""

_PLANE_SCRIPT = """
import json, pkgutil, sys, importlib
import server.plane
for info in pkgutil.walk_packages(server.plane.__path__, "server.plane."):
    if not info.name.rsplit(".", 1)[-1].startswith("test_"):
        importlib.import_module(info.name)
print(json.dumps(sorted(name for name in sys.modules
                        if name == "server" or name.startswith("server."))))
"""


def _loaded_server_modules(script: str) -> list[str]:
    result = subprocess.run(
        [sys.executable, "-c", script], env=child_env(), cwd=REPO_ROOT,
        capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    loaded: list[str] = json.loads(result.stdout.strip().splitlines()[-1])
    return loaded


def test_photo_modules_load_nothing_from_the_plane() -> None:
    loaded = _loaded_server_modules(_PHOTO_SCRIPT)
    assert "server.photo.render" in loaded
    assert [n for n in loaded if n == "server.plane" or n.startswith("server.plane.")] == []
    outside = [n for n in loaded
               if n not in PHOTO_ALLOWED and not n.startswith("server.photo.")]
    assert outside == []


def test_plane_modules_load_nothing_from_the_photo_path() -> None:
    loaded = _loaded_server_modules(_PLANE_SCRIPT)
    assert "server.plane.detect" in loaded
    assert [n for n in loaded if n == "server.photo" or n.startswith("server.photo.")] == []
