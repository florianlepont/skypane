# SPDX-License-Identifier: AGPL-3.0-only
"""The independent NVS reader the tests use is itself pinned: every vector
produced by the ESP-IDF NVS partition generator in the pinned container
(companion/testdata/frame_prep/nvs/, regenerated and compared in CI by
firmware/tests/check_nvs_golden.sh) reads back to exactly the items of its
case, and to nothing else.
"""
import json
import os

import pytest

import nvs_decode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "companion", "testdata", "frame_prep")
NAMESPACE = "skypane"


def _cases():
    with open(os.path.join(DATA, "nvs-cases.json")) as handle:
        return json.load(handle)


def _vector(name):
    with open(os.path.join(DATA, "nvs", name + ".bin"), "rb") as handle:
        return handle.read()


@pytest.mark.parametrize("case", _cases()["cases"], ids=lambda case: case["name"])
def test_vector_reads_back_to_the_cases_items(case):
    items = nvs_decode.decode(_vector(case["name"]))
    expected = [nvs_decode.Item(NAMESPACE, key, value) for key, value in case["items"]]
    assert items == expected


def test_every_vector_has_a_case_and_every_case_a_vector():
    cases = {case["name"] for case in _cases()["cases"]}
    vectors = {
        name[: -len(".bin")]
        for name in os.listdir(os.path.join(DATA, "nvs"))
        if name.endswith(".bin")
    }
    assert vectors == cases
    assert len(cases) >= 12


def test_vectors_are_the_size_of_the_secret_partition():
    size = _cases()["partition_size"]
    for case in _cases()["cases"]:
        assert len(_vector(case["name"])) == size


TWO_ITEMS = ["enrol_secret", "api_base"]
THREE_ITEMS = ["enrol_secret", "api_base", "selftest_req"]
CLAIM_ITEMS = ["enrol_secret", "api_base", "claim"]
CLAIM_REQUEST_ITEMS = ["enrol_secret", "api_base", "claim", "selftest_req"]
COMPANION_REQUEST_ITEMS = [
    "enrol_secret", "api_base", "claim", "companion", "selftest_req"]


def test_a_vector_holds_the_secret_and_the_address_and_no_network_key():
    for case in _cases()["cases"]:
        expected = [key for key, _value in case["items"]]
        assert expected in (
            TWO_ITEMS, THREE_ITEMS, CLAIM_ITEMS, CLAIM_REQUEST_ITEMS,
            COMPANION_REQUEST_ITEMS), case["name"]
        keys = [item.key for item in nvs_decode.decode(_vector(case["name"]))]
        assert keys == expected, case["name"]


def test_the_three_item_vectors_carry_the_constant_request_value():
    asked = [case for case in _cases()["cases"]
             if [key for key, _value in case["items"]] == THREE_ITEMS]
    assert [case["name"] for case in asked] == [
        "typical_selftest", "shortest_selftest", "len127_selftest"]
    for case in asked:
        items = nvs_decode.decode(_vector(case["name"]))
        assert (items[2].namespace, items[2].key, items[2].value) == (
            NAMESPACE, "selftest_req", "1")


def test_the_claim_vectors_carry_a_26_character_base32_token_before_the_request():
    claimed = [case for case in _cases()["cases"]
               if [key for key, _value in case["items"]][:3] == CLAIM_ITEMS]
    assert [case["name"] for case in claimed] == [
        "typical_claim", "typical_claim_selftest", "len127_claim_selftest",
        "typical_claim_companion_selftest", "long_companion_selftest"]
    for case in claimed:
        items = nvs_decode.decode(_vector(case["name"]))
        assert items[2].key == "claim"
        assert len(items[2].value) == 26
        assert set(items[2].value) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")


def test_the_companion_vectors_carry_an_https_origin_after_the_claim():
    with_origin = [case for case in _cases()["cases"]
                   if [key for key, _value in case["items"]] == COMPANION_REQUEST_ITEMS]
    assert [case["name"] for case in with_origin] == [
        "typical_claim_companion_selftest", "long_companion_selftest"]
    for case in with_origin:
        items = nvs_decode.decode(_vector(case["name"]))
        assert items[3].key == "companion"
        assert items[3].value.startswith("https://")
        assert len(items[3].value) <= 96
        assert items[4].value == "1"


def test_the_reader_refuses_a_vector_with_a_flipped_byte():
    image = bytearray(_vector("typical"))
    # The first string entry's data starts after the page header, the entry
    # bitmap, the namespace entry and the string's own header entry.
    image[32 + 32 + 32 + 32 + 5] ^= 0x01
    with pytest.raises(nvs_decode.NvsError):
        nvs_decode.decode(bytes(image))


def test_the_reader_refuses_a_first_page_that_is_not_marked_full():
    image = bytearray(_vector("typical"))
    image[0] = 0xFE
    with pytest.raises(nvs_decode.NvsError):
        nvs_decode.decode(bytes(image))


def test_the_reader_refuses_a_missing_or_written_second_page():
    erased = bytearray(_vector("typical"))
    erased[4096:4128] = b"\xff" * 32
    with pytest.raises(nvs_decode.NvsError):
        nvs_decode.decode(bytes(erased))
    written = bytearray(_vector("typical"))
    written[4096 + 100] = 0x00
    with pytest.raises(nvs_decode.NvsError):
        nvs_decode.decode(bytes(written))
