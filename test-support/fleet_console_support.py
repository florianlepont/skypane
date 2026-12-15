# SPDX-License-Identifier: AGPL-3.0-only
"""Seed and request helpers for the Fleet page and pairing handler tests.

No pytest import. Every code, secret and MAC here is a made-up test value;
no real pairing code or enrolment secret may appear in this file.
"""
import hashlib
import time

from companion_app_server import (
    http_request, http_request_full, session_cookie_for_state_dir, with_csrf)
from server import device_dirs, fleet_db, fleet_ops, hardware
from server.pairing import code as pairing_code

ADMIN_EMAIL = "admin@example.test"
OWNER_EMAIL = "owner@example.test"
SECOND_ADMIN_EMAIL = "admin2@example.test"
USER_EMAIL = "plain@example.test"

SECRET_HASH = hashlib.sha256(b"fake-enrolment-secret").hexdigest()
FAKE_CODE = "ABCD2345"
OTHER_FAKE_CODE = "EFGH6789"
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")

MAC_LIVE = "aa:bb:cc:00:00:01"
MAC_OWNED = "aa:bb:cc:00:00:02"
MAC_PENDING = "aa:bb:cc:00:00:03"
MAC_RETIRED = "aa:bb:cc:00:00:04"
MAC_NEW = "aa:bb:cc:00:00:05"


class Seed:
    """Ids of what `seed_fleet` wrote."""

    def __init__(self, **ids):
        self.__dict__.update(ids)


def seed_users(state_dir):
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.meta_set(conn, fleet_db.META_MIGRATED, "1")
        return Seed(
            admin_id=fleet_db.add_user(conn, ADMIN_EMAIL, "admin"),
            owner_id=fleet_db.add_user(conn, OWNER_EMAIL, "user"),
            admin2_id=fleet_db.add_user(conn, SECOND_ADMIN_EMAIL, "admin"),
            user_id=fleet_db.add_user(conn, USER_EMAIL, "user"))
    finally:
        conn.close()


def seed_fleet(state_dir):
    """Users plus the administrator's frame, an owned frame, a pending frame
    and a retired frame, each registered with its own directory."""
    seed = seed_users(state_dir)
    conn = fleet_db.connect(state_dir)
    try:
        seed.live_id = fleet_db.add_device(
            conn, MAC_LIVE, SECRET_HASH, hardware.LEGACY_KEY, seed.admin_id,
            name="Orly frame", state_path="auto")
        seed.owned_id = fleet_db.add_device(
            conn, MAC_OWNED, SECRET_HASH, hardware.LEGACY_KEY, seed.owner_id,
            name="Kitchen", state_path="auto")
        seed.pending_id = fleet_ops.register_frame(
            conn, MAC_PENDING, SECRET_HASH, hardware.LEGACY_KEY, ACTOR)
        retire_me = fleet_db.add_device(
            conn, MAC_RETIRED, SECRET_HASH, hardware.LEGACY_KEY, seed.owner_id,
            name="Attic", state_path="auto")
        seed.retired_device_id = retire_me
        seed.retired_id = fleet_db.park_retired(conn, retire_me, int(time.time()))
    finally:
        conn.close()
    for device_id in (seed.live_id, seed.owned_id, seed.retired_device_id):
        device_dirs.provision_device_dir(state_dir, device_id, 2, 2)
    return seed


def check_in_now(state_dir, device_id):
    """Give `device_id` a check-in now: a frame that never checked in shows only that on its
    Console page (no State rows beyond Last contact, no Delete history)."""
    import datetime
    make_live_online(state_dir, datetime.datetime.now(
        datetime.timezone.utc).isoformat(timespec="seconds"), device_id)


def make_live_online(state_dir, moment_iso, device_id=None):
    """Give the administrator's frame (`device_id`, default the "Orly frame" row)
    a check-in at `moment_iso` and no quiet hours, so the Fleet list reads it as
    Online and not as Resting or Overdue."""
    from server import device_config, history_db

    if device_id is None:
        conn = fleet_db.connect(state_dir)
        try:
            device_id = [
                row["id"] for row in fleet_db.list_devices(conn)
                if row["name"] == "Orly frame"][0]
        finally:
            conn.close()
    frame_dir = device_dirs.resolve_state_dir(
        state_dir, device_dirs.state_path_for(device_id))
    with history_db.open_db(frame_dir) as conn:
        history_db.record_device_health(
            conn, moment_iso, battery_mv=4100, fw_version="1.0.0", boot_reason="wake",
            rssi="-60")
    device_config.save_device_config(frame_dir, quiet_hours_enabled=False)


def add_frames(state_dir, count, owner_id, prefix="Frame"):
    """`count` more live frames named "<prefix> NN" for `owner_id`; their ids."""
    conn = fleet_db.connect(state_dir)
    try:
        return [
            fleet_db.add_device(
                conn, "aa:bb:cc:09:%02x:%02x" % (n // 256, n % 256), SECRET_HASH,
                hardware.LEGACY_KEY, owner_id, name="%s %02d" % (prefix, n),
                state_path="auto")
            for n in range(count)]
    finally:
        conn.close()


def issue_code(state_dir, pending_id, code=FAKE_CODE, ttl_s=600):
    """Give the pending frame a pairing code expiring `ttl_s` from now
    (negative for an expired one)."""
    conn = fleet_db.connect(state_dir)
    try:
        salt = pairing_code.new_salt()
        fleet_db.issue_pending_code(
            conn, pending_id, salt, pairing_code.hash_code(salt, code),
            int(time.time()) + ttl_s)
    finally:
        conn.close()


def admin_cookie(state_dir, email=ADMIN_EMAIL):
    return session_cookie_for_state_dir(state_dir, email=email, role="admin")


def user_cookie(state_dir, email=USER_EMAIL):
    return session_cookie_for_state_dir(state_dir, email=email, role="user")


def get(server, cookie, path, headers=None):
    status, headers, body = http_request(
        server.url(path), cookie=cookie, extra_headers=headers)
    return status, headers, body.decode("utf-8")


def post(server, cookie, path, form):
    """POST `form` with the session's anti-forgery token."""
    status, headers, body = http_request(
        server.url(path), "POST", data=with_csrf(cookie, form), cookie=cookie)
    return status, headers, body.decode("utf-8")


def post_full(server, cookie, path, form):
    status, headers, body = http_request_full(
        server.url(path), "POST", data=with_csrf(cookie, form), cookie=cookie)
    return status, headers, body.decode("utf-8")


def dump_database_text(state_dir):
    """Every value of every row of `audit_log` and `pending_devices`, as one
    string, for "this value is stored nowhere" assertions."""
    conn = fleet_db.connect(state_dir)
    try:
        parts = []
        for table in ("audit_log", "pending_devices"):
            for row in conn.execute("SELECT * FROM %s" % table):
                parts.extend(str(value) for value in tuple(row))
        return "\n".join(parts)
    finally:
        conn.close()


def audit_rows(state_dir, action=None):
    conn = fleet_db.connect(state_dir)
    try:
        rows = [dict(row) for row in conn.execute("SELECT * FROM audit_log ORDER BY id")]
    finally:
        conn.close()
    return [row for row in rows if action is None or row["action"] == action]
