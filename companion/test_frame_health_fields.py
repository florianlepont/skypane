# SPDX-License-Identifier: AGPL-3.0-only
"""Every stored telemetry column has a recorded use (a view, an export or
the feedback snapshot) or a recorded reason for being left out."""
from companion import frame_health
from server import diag_report, history_db

STORED = tuple(history_db.DEVICE_HEALTH_COLUMNS) + tuple(diag_report.DIAG_COLUMNS)


def test_every_stored_column_has_a_recorded_use():
    missing, unknown = frame_health.field_use_gaps(STORED)
    assert missing == set()
    assert unknown == set()


def test_a_new_column_without_a_use_is_reported():
    missing, unknown = frame_health.field_use_gaps(STORED + ("diag_new",))
    assert missing == {"diag_new"}
    assert unknown == set()


def test_a_use_for_a_column_that_is_not_stored_is_reported():
    uses = dict(frame_health.FIELD_USE, gone_column="view:fleet")
    missing, unknown = frame_health.field_use_gaps(STORED, uses)
    assert (missing, unknown) == (set(), {"gone_column"})


def test_every_use_is_a_known_destination_or_a_reasoned_omission():
    for column, use in frame_health.FIELD_USE.items():
        if use.startswith(frame_health.LEFT_OUT):
            assert len(use) > len(frame_health.LEFT_OUT) + 10, column
        else:
            assert use in frame_health.FIELD_USE_KINDS, column


def test_the_columns_the_counts_read_are_marked_as_read():
    for column in ("ts", "prev_redraw", "diag_wifi_reason", "diag_crash_stage"):
        assert frame_health.FIELD_USE[column] == "view:diagnostic"
    for column in ("boot_reason", "wake_seq", "prev_seq",
                   "diag_wifi_refused", "diag_wifi_new"):
        assert frame_health.FIELD_USE[column].startswith(frame_health.LEFT_OUT)
