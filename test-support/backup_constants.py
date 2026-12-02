# SPDX-License-Identifier: AGPL-3.0-only
"""The nightly backup script's retention constant, read by tests of other
areas that must state it (the frame-data page and its COMPLIANCE.md section).

The script is a deploy-time program outside every package, so it is loaded by
path, once, under a private module name.
"""
import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "deploy" / "backup" / "skypane_backup.py"


def default_keep():
    """`DEFAULT_KEEP` of the backup script: the number of newest archives kept
    on the server."""
    spec = importlib.util.spec_from_file_location("skypane_backup_constants", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.DEFAULT_KEEP
