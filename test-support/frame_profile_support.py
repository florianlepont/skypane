# SPDX-License-Identifier: AGPL-3.0-only
"""Test seeding of a frame's profile (what it shows): store or clear the
`frame_profile:<mac>` row of a registered (`d_…`) or pending (`p_…`) frame
in a state root's fleet.db, with no audit row. Production changes go through
`server.frame_profile.set_profile`, which audits them."""
from server import fleet_db, frame_profile


def _mac_of(conn, frame_id):
    """The MAC of the registered or pending frame `frame_id`."""
    row = fleet_db.get_device(conn, frame_id)
    if row is None:
        row = fleet_db.get_pending(conn, frame_id)
    if row is None:
        raise LookupError("no frame %r in fleet.db" % (frame_id,))
    return str(row["mac"])


def set_frame_profile(root, frame_id, profile):
    """Store `profile` (photo, plane or both) for the frame `frame_id`."""
    conn = fleet_db.connect(root)
    try:
        with fleet_db.transaction(conn):
            frame_profile.write_profile(conn, _mac_of(conn, frame_id), profile)
    finally:
        conn.close()


def clear_frame_profile(root, frame_id):
    """Remove the frame's stored profile, so it reads as plane again."""
    conn = fleet_db.connect(root)
    try:
        with fleet_db.transaction(conn):
            conn.execute(
                "DELETE FROM meta WHERE key = ?",
                (frame_profile.PROFILE_META_PREFIX + _mac_of(conn, frame_id),))
    finally:
        conn.close()
