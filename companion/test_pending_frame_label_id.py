# SPDX-License-Identifier: AGPL-3.0-only
"""A pending frame shows the label ID printed for it, so the sticker in hand can be matched to
the frame waiting to be paired; one with no label yet says so."""
import fleet_console_support as fx
from companion import layout  # noqa: F401  (import order: layout before ui_shell)
from companion.console import pairing as console_pairing
from server import fleet_db, fleet_ops, hardware

MAC = "aa:bb:cc:00:00:0b"
LABEL = "3f2b6c1e-5a4d-4e8b-9c7a-1d2e3f4a5b6c"


def _pending_row(state_dir, with_label):
    conn = fleet_db.connect(state_dir)
    try:
        pending_id = fleet_ops.register_frame(conn, MAC, fx.SECRET_HASH, hardware.LEGACY_KEY, fx.ACTOR)
        if with_label:
            fleet_db.meta_set(conn, fleet_ops.LABEL_OF_META_PREFIX + MAC, LABEL)
            conn.commit()
    finally:
        conn.close()
    view = console_pairing.build_view(state_dir)
    return [row for row in view.rows if row.mono_id == str(pending_id)][0]


def test_a_pending_frame_carries_the_label_id_printed_for_it(tmp_path):
    state_dir = str(tmp_path)
    fx.seed_users(state_dir)
    row = _pending_row(state_dir, with_label=True)
    assert row.label_id == LABEL and row.mac == MAC


def test_a_pending_frame_without_a_label_has_an_empty_label_id(tmp_path):
    state_dir = str(tmp_path)
    fx.seed_users(state_dir)
    assert _pending_row(state_dir, with_label=False).label_id == ""
