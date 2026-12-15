# SPDX-License-Identifier: AGPL-3.0-only
"""The last firmware installation result a frame's picture reports
(server/update_result.py)."""
import json
import os

import pytest

from server import update_result


@pytest.mark.parametrize("token, kind", [
    ("installed", update_result.DONE),
    ("rollback", update_result.FAILED),
    ("fail-download", update_result.FAILED),
    ("fail-interrupted", update_result.FAILED),
    ("trial", None),
    ("deferred-battery", None),
])
def test_tokens_map_to_band_kinds(token, kind):
    assert update_result.kind_for(token) == kind


def test_a_result_is_due_once_then_marked(tmp_path):
    state = str(tmp_path)
    result = update_result.note_result(state, "installed", "fw-v1.2.7", now=1000)
    assert update_result.band_due(update_result.read(state), now=1001) == update_result.DONE
    update_result.mark_banded(state, result)
    assert update_result.read(state).banded is True
    assert update_result.band_due(update_result.read(state), now=1002) is None


def test_an_unshown_result_expires_after_a_day(tmp_path):
    state = str(tmp_path)
    update_result.note_result(state, "fail-hash", "fw-v1.2.7", now=1000)
    result = update_result.read(state)
    assert update_result.band_due(result, now=1000 + update_result.BAND_S - 1) is not None
    assert update_result.band_due(result, now=1000 + update_result.BAND_S) is None


def test_a_token_without_band_writes_nothing(tmp_path):
    assert update_result.note_result(str(tmp_path), "trial", "fw-v1.2.7") is None
    assert not os.listdir(tmp_path)


@pytest.mark.parametrize("data", [
    [], {"kind": "update_done", "version": "", "at": 1, "banded": False},
    {"kind": "other", "version": "v", "at": 1, "banded": False},
    {"kind": "update_done", "version": "v", "at": True, "banded": False},
    {"kind": "update_done", "version": "v", "at": 1, "banded": "no"},
])
def test_an_invalid_file_reads_as_none(tmp_path, data):
    with open(os.path.join(tmp_path, update_result.FILE_NAME), "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    assert update_result.read(str(tmp_path)) is None
