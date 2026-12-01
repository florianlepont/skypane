# SPDX-License-Identifier: AGPL-3.0-only
"""Worker functions the firmware registry's concurrency test runs in child
processes. They live in an importable top-level module because a child
started by spawn or forkserver imports its target by module name, which a
test module inside a package directory cannot offer."""
import hashlib
import os

from server import hardware
from server.firmware import registry
from skypane_fw_image import build_image


def publish_worker(state_dir, count):
    for i in range(count):
        version = "fw-v2.%d.0" % i
        image = build_image(version)
        image_path = os.path.join(state_dir, "src-%d.bin" % i)
        with open(image_path, "wb") as fh:
            fh.write(image)
        manifest = {
            "version": version,
            "sha256": hashlib.sha256(image).hexdigest(),
            "size": len(image),
            "released_at": "2026-09-28",
            "commit": "b" * 40,
            "notes": [],
            "hardware_type": hardware.LEGACY_KEY,
        }
        registry.publish_release(state_dir, manifest, image_path)


def schedule_worker(state_dir, count, running_version):
    versions = ["fw-v1.1.0", "fw-v1.2.0"]
    for i in range(count):
        registry.schedule_release(state_dir, versions[i % 2], running_version)
