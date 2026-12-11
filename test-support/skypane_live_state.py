# SPDX-License-Identifier: AGPL-3.0-only
"""Synthetic, production-shaped state directory for migration tests.

Every value generated here is synthetic. The shapes match the files a live
frame leaves in its state directory (registry, token store, device config,
poll state, battery reading, firmware device report, panel image). Real
state files live only on the VPS; an owner may export a sanitised copy and
point SKYPANE_LIVE_STATE_COPY at it to replay against that instead. Unset
(the default, and always in CI) means the synthetic fixture.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
from types import SimpleNamespace

from server import atomic_io, device_config, device_dirs, fleet_db, hardware, fleet_migrate, live_frame_migrate, state_store

COPY_ENV_VAR = "SKYPANE_LIVE_STATE_COPY"

DEFAULT_MAC = "aa:bb:cc:dd:ee:01"
DEFAULT_SECRET_HEX = "0123456789abcdef" * 4
DEFAULT_TOKEN = "tok-" + "f" * 40
OWNER_EMAIL = "owner@example.com"

_PANEL_BYTES = 960000


def secret_hash(secret_hex: str) -> str:
    """The registry stores the SHA-256 hex digest of the enrolment secret."""
    return hashlib.sha256(secret_hex.encode("ascii")).hexdigest()


def _write_json(path: str, doc: object) -> None:
    atomic_io.atomic_write(path, json.dumps(doc, indent=1))


def _copy_identity(src: str, state_dir: str) -> SimpleNamespace:
    shutil.copytree(src, state_dir, dirs_exist_ok=True)
    with open(os.path.join(state_dir, "devices.json"), encoding="utf-8") as fh:
        registry = json.load(fh)
    with open(os.path.join(state_dir, "byos_state.json"), encoding="utf-8") as fh:
        tokens = json.load(fh)["tokens"]
    mac = sorted(registry["devices"])[0]
    return _namespace(state_dir, mac, None, tokens.get(mac))


def _namespace(
    state_dir: str, mac: str, secret_hex: str | None, token: str | None
) -> SimpleNamespace:
    return SimpleNamespace(
        state_dir=state_dir,
        mac=mac,
        secret_hex=secret_hex,
        token=token,
        devices_path=os.path.join(state_dir, "devices.json"),
        state_path=os.path.join(state_dir, "byos_state.json"),
        frame_dir=state_dir,
        device_id=None,
    )


def seed_live_like_state(
    state_dir: str,
    mac: str = DEFAULT_MAC,
    secret_hex: str = DEFAULT_SECRET_HEX,
    token: str = DEFAULT_TOKEN,
    migrated: bool = True,
    moved: bool = True,
) -> SimpleNamespace:
    """Populate `state_dir` like a live frame's state directory.

    The device server reads identity from fleet.db only, so by default the
    legacy files are imported into a migrated fleet.db through the same
    one-time import the deployment runs (the legacy files stay in place).
    The frame ends up where production keeps it: in `devices/<id>/` under
    `state_dir` (the fleet root), with `frame_dir` and `device_id` on the
    result. Pass `migrated=False` for the pre-import legacy layout, or
    `moved=False` for the imported-but-not-yet-moved one; a migration test
    needs those, and there `frame_dir` is `state_dir` itself.
    """
    copy = os.environ.get(COPY_ENV_VAR)
    if copy:
        seeded = _copy_identity(copy, state_dir)
        return _migrate_seeded(seeded, moved) if migrated else seeded
    if migrated and moved:
        return _provision_frame(state_dir, mac, secret_hex, token)
    seeded = _seed_legacy_files(state_dir, mac, secret_hex, token)
    return _migrate_seeded(seeded, moved) if migrated else seeded


def _provision_frame(
    state_dir: str, mac: str, secret_hex: str, token: str
) -> SimpleNamespace:
    """The frame as production keeps it, registered directly: a fleet.db row
    (owned by an administrator) and its own `devices/<id>/` directory with the
    config, poll state, battery reading, firmware report and panel a running
    frame leaves behind."""
    os.makedirs(state_dir, exist_ok=True)
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.meta_set(conn, fleet_db.META_MIGRATED, "1")
        owner = fleet_db.get_user_by_email(conn, OWNER_EMAIL)
        owner_id = (
            fleet_db.add_user(conn, OWNER_EMAIL, "admin") if owner is None
            else int(owner["id"]))
        device_id = fleet_db.add_device(
            conn, mac, secret_hash(secret_hex), hardware.LEGACY_KEY, owner_id, token=token)
    finally:
        conn.close()
    frame_dir = device_dirs.provision_device_dir(state_dir, device_id, 2, 2)
    seeded = _namespace(state_dir, mac, secret_hex, token)
    seeded.device_id = device_id
    seeded.frame_dir = frame_dir
    _write_frame_files(frame_dir, mac)
    return seeded


def _write_frame_files(frame_dir: str, mac: str) -> None:
    device_config.save_device_config(frame_dir, wake_interval_s=1800)
    state_store.save_poll_state(frame_dir, {"hold": None})
    _write_json(
        os.path.join(frame_dir, "battery_state.json"),
        {"battery_mv": 3987, "received_at": 1790000000.0},
    )
    fw_dir = os.path.join(frame_dir, "firmware")
    os.makedirs(fw_dir, exist_ok=True)
    _write_json(
        os.path.join(fw_dir, "device_report.json"),
        {
            "schema": 1,
            "next_seq": 0,
            "devices": {"default": {"events": []}, mac: {"events": []}},
        },
    )
    pattern = bytes(range(1, 251))
    panel = (pattern * (_PANEL_BYTES // len(pattern) + 1))[:_PANEL_BYTES]
    atomic_io.atomic_write(os.path.join(frame_dir, "panel.bin"), panel)


def _migrate_seeded(seeded: SimpleNamespace, moved: bool) -> SimpleNamespace:
    root = seeded.state_dir
    with contextlib.redirect_stdout(io.StringIO()):
        fleet_migrate.migrate(root, OWNER_EMAIL, dry_run=False)
    if not moved:
        return seeded
    with contextlib.redirect_stdout(io.StringIO()):
        live_frame_migrate.migrate(root)
    conn = fleet_db.connect(root)
    try:
        row = fleet_db.get_device_by_mac(conn, seeded.mac)
    finally:
        conn.close()
    assert row is not None
    seeded.device_id = str(row["id"])
    seeded.frame_dir = os.path.join(root, device_dirs.DEVICES_DIRNAME, seeded.device_id)
    _drop_retired_originals(root)
    return seeded


def _drop_retired_originals(root: str) -> None:
    """Remove what the move set aside, so the root holds only fleet-wide
    files, as a fleet that never had a root frame does."""
    shutil.rmtree(os.path.join(root, live_frame_migrate.RETIRED_DIRNAME), ignore_errors=True)
    journal = os.path.join(root, live_frame_migrate.JOURNAL_FILENAME)
    if os.path.exists(journal):
        os.remove(journal)


def _seed_legacy_files(
    state_dir: str, mac: str, secret_hex: str, token: str
) -> SimpleNamespace:
    os.makedirs(state_dir, exist_ok=True)
    _write_json(
        os.path.join(state_dir, "devices.json"),
        {"devices": {mac: {"secret_sha256": secret_hash(secret_hex)}}},
    )
    _write_json(os.path.join(state_dir, "byos_state.json"), {"tokens": {mac: token}})
    _write_json(os.path.join(state_dir, "device_config.json"), {"wake_interval_s": 1800})
    state_store.save_poll_state(state_dir, {"hold": None})
    _write_json(
        os.path.join(state_dir, "battery_state.json"),
        {"battery_mv": 3987, "received_at": 1790000000.0},
    )
    fw_dir = os.path.join(state_dir, "firmware")
    os.makedirs(fw_dir, exist_ok=True)
    _write_json(
        os.path.join(fw_dir, "device_report.json"),
        {
            "schema": 1,
            "next_seq": 0,
            "devices": {"default": {"events": []}, mac: {"events": []}},
        },
    )
    pattern = bytes(range(1, 251))
    panel = (pattern * (_PANEL_BYTES // len(pattern) + 1))[:_PANEL_BYTES]
    atomic_io.atomic_write(os.path.join(state_dir, "panel.bin"), panel)
    return _namespace(state_dir, mac, secret_hex, token)


def snapshot_dir(path: str) -> dict[str, tuple[str, int]]:
    """Relative file path -> (sha256, mtime_ns) for every file under `path`."""
    out: dict[str, tuple[str, int]] = {}
    for root, _dirs, files in os.walk(path):
        for name in files:
            full = os.path.join(root, name)
            with open(full, "rb") as fh:
                digest = hashlib.sha256(fh.read()).hexdigest()
            out[os.path.relpath(full, path)] = (digest, os.stat(full).st_mtime_ns)
    return out
