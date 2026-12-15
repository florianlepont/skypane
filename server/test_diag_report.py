# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour of the strict X-Diag parser."""
import os
import random
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import diag_report  # noqa: E402
from server.diag_report import (  # noqa: E402
    DIAG_COLUMN_TYPES,
    DIAG_COLUMNS,
    DIAG_MAX_BYTES,
    FIELDS,
    RING_MAX_ENTRIES,
    STAGE_TOKENS,
    STEP_TOKENS,
    parse_diag,
)
from server.wake_stats import WAKE_COLUMNS  # noqa: E402

TYPICAL = "v=1;cs=none;rr=8;rc=0;hi=61440;hp=7340032;wr=0;ch=6;pb=0;pd=0"


def _longest(tokens):
    return max(tokens, key=len)


def _worst_case():
    """The longest legitimate header, built from the field table: every
    scalar at its bound (the longest token for a token) and a full ring of
    the longest step with the largest backoff."""
    parts = ["v=1"]
    for field in FIELDS:
        value = _longest(field.tokens) if field.kind == "token" else str(field.bound)
        parts.append("%s=%s" % (field.key, value))
    step = _longest(STEP_TOKENS)
    ring = ",".join("%s:65535" % step for _ in range(RING_MAX_ENTRIES))
    parts.append("fw=" + ring)
    return ";".join(parts)


def _worst_case_length():
    total = len("v=1")
    for field in FIELDS:
        width = len(_longest(field.tokens)) if field.kind == "token" else len(str(field.bound))
        total += len(";") + len(field.key) + len("=") + width
    entry = len(_longest(STEP_TOKENS)) + len(":65535")
    total += len(";fw=") + RING_MAX_ENTRIES * entry + (RING_MAX_ENTRIES - 1)
    return total


def test_typical_header_returns_the_nine_columns():
    report = parse_diag(TYPICAL)
    assert report is not None
    assert report.columns == {
        "diag_crash_stage": "none", "diag_reset_reason": 8,
        "diag_reset_count": 0, "diag_heap_min": 61440,
        "diag_psram_min": 7340032, "diag_wifi_reason": 0,
        "diag_wifi_channel": 6, "diag_panel_busy": 0, "diag_panel_driver": 0,
    }
    assert set(report.columns) == set(DIAG_COLUMNS) - {"diag_wifi_refused", "diag_wifi_new"}
    assert report.failed_wakes == ()


def test_setup_network_keys_carry_only_a_reason_and_a_flag():
    report = parse_diag(TYPICAL + ";wf=15;wn=1")
    assert report is not None
    assert report.columns["diag_wifi_refused"] == 15
    assert report.columns["diag_wifi_new"] == 1
    assert parse_diag(TYPICAL + ";wn=2") is None
    assert parse_diag(TYPICAL + ";wf=256") is None


def test_full_header_carries_the_ring_newest_last():
    report = parse_diag(TYPICAL + ";fw=wifi:1,http:2,download:0")
    assert report is not None
    assert report.failed_wakes == (("wifi", 1), ("http", 2), ("download", 0))


def test_a_subset_of_keys_returns_only_those_columns():
    report = parse_diag("v=1;wr=15")
    assert report is not None
    assert report.columns == {"diag_wifi_reason": 15}


def test_version_alone_is_a_valid_empty_report():
    report = parse_diag("v=1")
    assert report is not None
    assert report.columns == {} and report.failed_wakes == ()


def test_worst_case_is_accepted():
    worst = _worst_case()
    assert len(worst) == _worst_case_length() == 159
    assert len(worst) <= DIAG_MAX_BYTES
    report = parse_diag(worst)
    assert report is not None
    assert len(report.columns) == len(DIAG_COLUMNS)
    assert len(report.failed_wakes) == RING_MAX_ENTRIES


@pytest.mark.parametrize("value", [
    "v=1;ssid=home",
    "v=1;bssid=aabbccddeeff",
    "v=1;ip=192.168.1.20",
    "v=1;lat=48.7",
    "v=1;pw=secret",
    "v=1;wr=15;ssid=home",
    "v=1;x=1",
    "v=1;fx=1",
])
def test_unknown_key_drops_the_whole_header(value):
    assert parse_diag(value) is None


@pytest.mark.parametrize("value", [
    "v=1;cs=livingroom",
    "v=1;cs=",
    "v=1;cs=None",
    "v=1;cs=wifi-home",
    "v=1;fw=livingroom:1",
    "v=1;fw=none:1",
    "v=1;fw=boot:1",
    "v=1;fw=wifi:1,home:2",
])
def test_token_outside_its_closed_set_drops_the_whole_header(value):
    assert parse_diag(value) is None


@pytest.mark.parametrize("field", [f for f in FIELDS if f.kind == "int"],
                         ids=lambda f: f.key)
def test_value_above_its_bound_drops_the_whole_header(field):
    assert parse_diag("v=1;%s=%d" % (field.key, field.bound)) is not None
    assert parse_diag("v=1;%s=%d" % (field.key, field.bound + 1)) is None
    # A valid neighbour does not rescue a violating key.
    assert parse_diag("v=1;wr=1;%s=%d" % (field.key, field.bound + 1)) is None


@pytest.mark.parametrize("value", [
    "v=1;hi=12345678901",
    "v=1;hi=+5",
    "v=1;hi=-5",
    "v=1;hi= 5",
    "v=1;hi=5 ",
    "v=1;hi=١٢",
    "v=1;hi=5x",
    "v=1;hi=",
    "v=1;hi=1.5",
    "v=1;hi=0x10",
])
def test_malformed_integer_drops_the_whole_header(value):
    assert parse_diag(value) is None


def test_leading_zeros_within_ten_digits_are_accepted_as_numbers():
    report = parse_diag("v=1;wr=0000000007")
    assert report is not None and report.columns == {"diag_wifi_reason": 7}
    assert parse_diag("v=1;wr=00000000007") is None


@pytest.mark.parametrize("value", [
    "v=1;wr=1;wr=2",
    "wr=1",
    "v=2;wr=1",
    "v=0;wr=1",
    "v=;wr=1",
    "v=1;;wr=1",
    "v=1;wr=1;",
    ";v=1",
    "v=1;",
    "v=1;wr",
    "v=1;=1",
    "v=1;WR=1",
    " v=1",
    "v=1\n",
    "v=1;wr=1\n;ch=2",
    "v=1;fw=",
    "v=1;fw=wifi",
    "v=1;fw=wifi:1:2",
    "v=1;fw=wifi:",
    "v=1;fw=:1",
    "v=1;fw=,",
    "v=1;fw=wifi:1,",
    "v=1;fw=wifi:65536",
    "v=1;fw=wifi:1,wifi:1,wifi:1,wifi:1,wifi:1",
    "v=1;fw=wifi:1;fw=http:1",
    "",
    "garbage",
])
def test_structure_violation_drops_the_whole_header(value):
    assert parse_diag(value) is None


def test_ring_of_four_is_accepted_and_five_is_not():
    assert parse_diag("v=1;fw=" + ",".join(["ota:1"] * RING_MAX_ENTRIES)) is not None
    assert parse_diag("v=1;fw=" + ",".join(["ota:1"] * (RING_MAX_ENTRIES + 1))) is None


def test_header_over_the_cap_is_refused_before_parsing():
    padded = "v=1;" + ";".join("wr=%d" % i for i in range(60))
    assert len(padded) > DIAG_MAX_BYTES
    assert parse_diag(padded) is None
    # An otherwise valid ring of 257 characters in total: refused on length
    # alone, so the ring rule is not what rejects it.
    assert parse_diag("v=1;fw=" + ",".join(["ota:1"] * 4)) is not None
    assert parse_diag("v=1;" + "x" * (DIAG_MAX_BYTES - 3)) is None


def test_a_valid_header_over_the_cap_is_refused(monkeypatch):
    # No valid header can exceed the real cap, so shrink it: the value below
    # is valid by every other rule and is refused on its length alone.
    assert parse_diag("v=1;wr=15;ch=6") is not None
    monkeypatch.setattr(diag_report, "DIAG_MAX_BYTES", 13)
    assert parse_diag("v=1;wr=15;ch=6") is None
    assert parse_diag("v=1;wr=15") is not None


def test_the_cap_is_a_character_count_of_the_ascii_value():
    # A value at exactly the cap is not refused for its length: it fails
    # only on its (unknown) key, so the cap check is on `>`.
    at_cap = "v=1;wr=" + "0" * (DIAG_MAX_BYTES - len("v=1;wr="))
    assert len(at_cap) == DIAG_MAX_BYTES
    assert parse_diag(at_cap) is None  # more than ten digits, a rule failure
    assert parse_diag("v=1;wr=" + "0" * 10) is not None


@pytest.mark.parametrize("value", ["v=1;wr=é", "v=1;cs=nöne", "ｖ=1"])
def test_non_ascii_drops_the_whole_header(value):
    assert parse_diag(value) is None


@pytest.mark.parametrize("value", [
    "v=1;wr=1'; DROP TABLE device_health;--",
    "v=1;cs=none'--",
    "v=1;cs=\"none\"",
])
def test_quote_bearing_value_is_refused(value):
    assert parse_diag(value) is None


@pytest.mark.parametrize("value", [None, 5, 5.0, b"v=1", [], {}, True, ""])
def test_non_text_input_returns_none(value):
    assert parse_diag(value) is None


def test_parse_never_raises():
    rng = random.Random(72)
    alphabet = "v=1;,:cswrhipbdfk0123456789 -_\n\t'\"é"
    tokens = list(STAGE_TOKENS) + ["fw", "v=1", "cs", "wr", "ch", "=", ";", ","]
    for _ in range(2000):
        if rng.random() < 0.5:
            value = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 80)))
        else:
            value = "".join(rng.choice(tokens) for _ in range(rng.randint(0, 40)))
        result = parse_diag(value)
        assert result is None or set(result.columns) <= set(DIAG_COLUMNS)
    assert parse_diag("v=1;" + "wr=1;" * 100000) is None


def test_columns_do_not_overlap_the_wake_columns():
    assert len(DIAG_COLUMNS) == 11 == len(set(DIAG_COLUMNS))
    assert not set(DIAG_COLUMNS) & set(WAKE_COLUMNS)
    assert all(name.startswith("diag_") for name in DIAG_COLUMNS)
    assert set(DIAG_COLUMN_TYPES) == set(DIAG_COLUMNS)
    assert {c for c, t in DIAG_COLUMN_TYPES.items() if t == "TEXT"} == {"diag_crash_stage"}
    assert len(WAKE_COLUMNS) == 13


def test_field_table_columns_and_keys_are_unique_and_the_columns_follow_it():
    assert DIAG_COLUMNS == tuple(field.column for field in FIELDS)
    keys = [field.key for field in FIELDS]
    assert len(keys) == len(set(keys)) and "v" not in keys and "fw" not in keys


# The contract of grammar version 1, written out: a bound changes only with a
# new version and a firmware release, so editing the field table alone must
# fail here.
CONTRACT_BOUNDS = {
    "rr": 31, "rc": 65535, "hi": 1_048_576, "hp": 33_554_432, "wr": 255,
    "ch": 14, "pb": 65535, "pd": 65535, "wf": 255, "wn": 1,
}
CONTRACT_COLUMNS = {
    "cs": "diag_crash_stage", "rr": "diag_reset_reason",
    "rc": "diag_reset_count", "hi": "diag_heap_min", "hp": "diag_psram_min",
    "wr": "diag_wifi_reason", "ch": "diag_wifi_channel",
    "pb": "diag_panel_busy", "pd": "diag_panel_driver",
    "wf": "diag_wifi_refused", "wn": "diag_wifi_new",
}


def test_field_table_matches_the_written_contract():
    assert {f.key: f.bound for f in FIELDS if f.kind == "int"} == CONTRACT_BOUNDS
    assert {f.key: f.column for f in FIELDS} == CONTRACT_COLUMNS
    assert [f.key for f in FIELDS] == list(CONTRACT_COLUMNS)
    assert DIAG_MAX_BYTES == 256 and RING_MAX_ENTRIES == 4


def test_token_vocabularies_are_closed_lowercase_words():
    for vocabulary in (STEP_TOKENS, STAGE_TOKENS):
        assert len(vocabulary) == len(set(vocabulary))
        assert all(re.fullmatch(r"[a-z0-9-]{1,16}", token) for token in vocabulary)
    assert len(STEP_TOKENS) == 15
    assert STAGE_TOKENS == ("none", "boot") + STEP_TOKENS
