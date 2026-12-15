# SPDX-License-Identifier: AGPL-3.0-only
"""How a frame's last Wi-Fi setup ended (server/wifi_setup_result.py)."""
import json
import os

from server import wifi_setup_request, wifi_setup_result as result

NOW = 1_800_000_000


def test_a_refusal_is_kept_with_its_reason_and_language(tmp_path):
    stored = result.note_report(str(tmp_path), {"diag_wifi_refused": 15}, "en", now=NOW)
    assert stored == result.Result(result.REFUSED, NOW, 15, "en", False)
    assert result.read(str(tmp_path)) == stored


def test_a_new_network_wins_over_a_refusal_in_the_same_report(tmp_path):
    stored = result.note_report(
        str(tmp_path), {"diag_wifi_refused": 15, "diag_wifi_new": 1}, None, now=NOW)
    assert stored.kind == result.JOINED and stored.lang == "fr"


def test_a_report_without_setup_keys_writes_nothing(tmp_path):
    assert result.note_report(str(tmp_path), {"diag_wifi_reason": 2}, "fr", now=NOW) is None
    assert not os.listdir(str(tmp_path))


def test_the_red_band_lasts_a_day_and_the_site_row_until_acknowledged(tmp_path):
    stored = result.note_report(str(tmp_path), {"diag_wifi_refused": 2}, "fr", now=NOW)
    assert result.band_due(stored, NOW + 10) == result.REFUSED
    assert result.band_due(stored, NOW + result.REFUSED_BAND_S) is None
    assert result.site_state(stored, NOW + 10 * result.REFUSED_BAND_S) == result.REFUSED
    assert result.clear(str(tmp_path)) is True
    assert result.read(str(tmp_path)) is None


def test_the_green_band_is_served_once_and_the_row_shows_an_hour(tmp_path):
    stored = result.note_report(str(tmp_path), {"diag_wifi_new": 1}, "fr", now=NOW)
    assert result.band_due(stored, NOW) == result.JOINED
    result.mark_banded(str(tmp_path), stored)
    again = result.read(str(tmp_path))
    assert again.banded and result.band_due(again, NOW) is None
    assert result.site_state(again, NOW + 60) == result.JOINED
    assert result.site_state(again, NOW + result.JOINED_SHOWN_S) is None


def test_a_malformed_file_reads_as_none(tmp_path):
    for doc in ({"kind": "x", "at": 1, "reason": None, "lang": "fr", "banded": False},
                {"kind": "refused", "at": True, "reason": 1, "lang": "fr", "banded": False},
                {"kind": "refused", "at": 1, "reason": 300, "lang": "fr", "banded": False},
                {"kind": "refused", "at": 1, "reason": 1, "lang": "de", "banded": False},
                ["refused"]):
        (tmp_path / result.FILE_NAME).write_text(json.dumps(doc))
        assert result.read(str(tmp_path)) is None


def test_the_file_never_holds_a_network_name(tmp_path):
    result.note_report(str(tmp_path), {"diag_wifi_refused": 15}, "fr", now=NOW)
    data = json.loads((tmp_path / result.FILE_NAME).read_text())
    assert set(data) == {"kind", "at", "reason", "lang", "banded"}


def test_a_new_request_forgets_the_last_result_and_keeps_its_language(tmp_path):
    result.note_report(str(tmp_path), {"diag_wifi_refused": 15}, "fr", now=NOW)
    wifi_setup_request.request(str(tmp_path), "owner@example.test", now=NOW, lang="en")
    assert result.read(str(tmp_path)) is None
    assert wifi_setup_request.read(str(tmp_path)).lang == "en"


def test_only_the_green_band_shortens_the_sleep():
    short = result.JOINED_BAND_SLEEP_S
    assert result.band_sleep_s(result.JOINED, 300) == short
    assert result.band_sleep_s(result.JOINED, 30) == 30
    assert result.band_sleep_s(result.REFUSED, 300) == 300
    assert result.band_sleep_s(None, 300) == 300
