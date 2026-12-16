# SPDX-License-Identifier: AGPL-3.0-only
"""The secret partition image and the device-address rule the Prepare page
ships, proven in a real Chromium against the project's real tools.

The expected bytes are the vectors the ESP-IDF NVS partition generator
produced in the pinned container (companion/testdata/frame_prep/nvs/, compared
again in CI by firmware/tests/check_nvs_golden.sh), and the expected verdicts
are the ones the real firmware/provision.sh gave (validation-cases.json,
compared again in CI by firmware/tests/check_prepare_validation_parity.sh).
The tests pass each case into the served modules with `page.evaluate`; none
reads JavaScript source.
"""
import hashlib
import json
import os
import re

import pytest

import nvs_decode

pytestmark = pytest.mark.browser

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "testdata", "frame_prep")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX_PATTERN = "0123456789abcdef"
ENROL_HEX = HEX_PATTERN * 4
BASE = "https://frames.example.org"
REQUEST_KEY = "selftest_req"
CLAIM_KEY = "claim"
COMPANION_KEY = "companion"
BASE32_26 = re.compile(r"^[A-Z2-7]{26}$")
REQUEST_VALUE = "1"
REFUSAL_CODES = {"base_scheme", "base_length", "no_comma", "no_newline"}

_BUILD_JS = """async ({ items, size }) => {
  const nvs = await import("/static/frame-prep/nvs-image.js");
  const out = {};
  for (const item of items) {
    out[item.name] = Array.from(nvs.buildSecretImage(item.args, size));
  }
  return out;
}"""

_VALIDATE_JS = """async (bases) => {
  const api = await import("/static/frame-prep/api-base.js");
  return bases.map((base) => api.validateApiBase(base));
}"""

_REFUSED_JS = """async ({ args, size }) => {
  const nvs = await import("/static/frame-prep/nvs-image.js");
  try {
    nvs.buildSecretImage(args, size);
  } catch (error) {
    return { threw: true, message: String(error.message) };
  }
  return { threw: false };
}"""

_HASH_JS = """async (texts) => {
  const nvs = await import("/static/frame-prep/nvs-image.js");
  return await Promise.all(texts.map((text) => nvs.sha256Hex(text)));
}"""

_SECRETS_JS = """async () => {
  const nvs = await import("/static/frame-prep/nvs-image.js");
  return [nvs.newSecretHex(), nvs.newSecretHex()];
}"""

_CRC_JS = """async (inputs) => {
  const nvs = await import("/static/frame-prep/nvs-image.js");
  return inputs.map(({ text, start }) => nvs.crc32(new TextEncoder().encode(text), start));
}"""


def _json(name):
    with open(os.path.join(DATA, name)) as handle:
        return json.load(handle)


def _vector(name):
    with open(os.path.join(DATA, "nvs", name + ".bin"), "rb") as handle:
        return handle.read()


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory()


@pytest.fixture
def page(new_context, server):
    context = new_context()
    page = context.new_page()
    # Any same-origin document will do: the modules are imported by URL.
    page.goto(server.url("/static/style.css"))
    return page


def _case_args(case):
    values = dict(case["items"])
    args = {"secret": values["enrol_secret"], "apiBase": values["api_base"]}
    if CLAIM_KEY in values:
        args["claim"] = values[CLAIM_KEY]
    if COMPANION_KEY in values:
        args["companion"] = values[COMPANION_KEY]
    if REQUEST_KEY in values:
        args["selfTest"] = True
    return args


def test_golden_equality_with_the_real_generators_vectors(page):
    doc = _json("nvs-cases.json")
    built = page.evaluate(_BUILD_JS, {
        "items": [{"name": c["name"], "args": _case_args(c)} for c in doc["cases"]],
        "size": doc["partition_size"],
    })
    differing = [
        name for name, produced in built.items() if bytes(produced) != _vector(name)]
    assert differing == []
    assert sorted(built) == sorted(c["name"] for c in doc["cases"])
    assert len(doc["cases"]) >= 15
    requested = [c["name"] for c in doc["cases"] if REQUEST_KEY in dict(c["items"])]
    assert sorted(requested) == [
        "len127_claim_selftest", "len127_selftest", "long_companion_selftest",
        "shortest_selftest", "typical_claim_companion_selftest",
        "typical_claim_selftest", "typical_selftest"]
    claimed = [c["name"] for c in doc["cases"] if CLAIM_KEY in dict(c["items"])]
    assert sorted(claimed) == [
        "len127_claim_selftest", "long_companion_selftest", "typical_claim",
        "typical_claim_companion_selftest", "typical_claim_selftest"]
    with_companion = [c["name"] for c in doc["cases"] if COMPANION_KEY in dict(c["items"])]
    assert sorted(with_companion) == [
        "long_companion_selftest", "typical_claim_companion_selftest"]


def test_golden_case_images_read_back_with_the_independent_reader(page):
    doc = _json("nvs-cases.json")
    built = page.evaluate(_BUILD_JS, {
        "items": [{"name": c["name"], "args": _case_args(c)} for c in doc["cases"]],
        "size": doc["partition_size"],
    })
    for case in doc["cases"]:
        items = nvs_decode.decode(bytes(built[case["name"]]))
        assert [(i.namespace, i.key, i.value) for i in items] == [
            ("skypane", key, value) for key, value in case["items"]]


def test_validator_parity_with_the_real_provision_script(page):
    cases = _json("validation-cases.json")["cases"]
    verdicts = page.evaluate(_VALIDATE_JS, [c["api_base"] for c in cases])
    disagreeing = [
        c["name"] for c, verdict in zip(cases, verdicts) if verdict["ok"] != c["valid"]]
    assert disagreeing == []
    for case, verdict in zip(cases, verdicts):
        if case["valid"]:
            assert verdict == {"ok": True}, case["name"]
        else:
            assert verdict == {"ok": False, "code": case["code"]}, case["name"]
            assert verdict["code"] in REFUSAL_CODES


def test_a_refused_base_throws_its_code_and_no_byte_is_built(page):
    for case in _json("validation-cases.json")["cases"]:
        if case["valid"]:
            continue
        result = page.evaluate(
            _REFUSED_JS, {"args": {"secret": ENROL_HEX, "apiBase": case["api_base"]}, "size": 12288})
        assert result == {"threw": True, "message": case["code"]}, case["name"]


def test_hash_and_secret_contract(page):
    texts = [ENROL_HEX, "fedcba9876543210" * 4, ""]
    hashes = page.evaluate(_HASH_JS, texts)
    assert hashes == [hashlib.sha256(t.encode("ascii")).hexdigest() for t in texts]
    # The hash is of the 64 hex characters, not of the 32 bytes they spell.
    assert hashes[0] != hashlib.sha256(bytes.fromhex(ENROL_HEX)).hexdigest()
    first, second = page.evaluate(_SECRETS_JS)
    assert HEX64.match(first) and HEX64.match(second)
    assert first != second


_CLAIMS_JS = """async () => {
  const nvs = await import("/static/frame-prep/nvs-image.js");
  return Array.from({ length: 64 }, () => nvs.newClaimToken());
}"""


def test_claim_tokens_are_26_base32_characters_and_all_differ(page):
    tokens = page.evaluate(_CLAIMS_JS)
    assert all(BASE32_26.match(t) for t in tokens)
    assert len(set(tokens)) == len(tokens)
    # 16 bytes = 128 bits: the last character carries 3 bits, so its two low
    # bits are always zero (base32 values 0, 4, 8, ... 28).
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
    assert {alphabet.index(t[-1]) % 4 for t in tokens} == {0}


@pytest.mark.parametrize("claim", [
    "", "abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXY", "ABCDEFGHIJKLMNOPQRSTUVWXYZ2",
    "ABCDEFGHIJKLMNOPQRSTUVWXY1", "ABCDEFGHIJKLMNOPQRSTUVWXY=", None, 7])
def test_a_malformed_claim_is_refused(page, claim):
    args = {"secret": ENROL_HEX, "apiBase": BASE, "claim": claim}
    result = page.evaluate(_REFUSED_JS, {"args": args, "size": 12288})
    assert result == {"threw": True, "message": "bad_claim"}


CLAIM = "ABCDEFGHIJKLMNOPQRSTUVWXY2"


@pytest.mark.parametrize("companion, claim", [
    ("https://cadre.example.org", None),  # only with a claim token
    ("http://cadre.example.org", CLAIM), ("https://cadre.example.org/", CLAIM),
    ("https://cadre.example.org/x", CLAIM), ("cadre.example.org", CLAIM), ("", CLAIM),
    ("https://" + "c" * 89, CLAIM), ('https://a"b.example', CLAIM), (None, CLAIM), (7, CLAIM)])
def test_a_malformed_or_lone_companion_is_refused(page, companion, claim):
    args = {"secret": ENROL_HEX, "apiBase": BASE, "companion": companion}
    if claim is not None:
        args["claim"] = claim
    result = page.evaluate(_REFUSED_JS, {"args": args, "size": 12288})
    assert result == {"threw": True, "message": "bad_companion"}


def test_crc32_has_the_contract_of_python_zlib(page):
    import zlib

    inputs = [("", 0), ("123456789", 0), ("skypane", 0xFFFFFFFF), ("a" * 200, 0xFFFFFFFF)]
    got = page.evaluate(_CRC_JS, [{"text": t, "start": s} for t, s in inputs])
    assert got == [zlib.crc32(t.encode("ascii"), s) for t, s in inputs]


@pytest.mark.parametrize("extra", [
    {"wifi_ssid": "bench"},
    {"wifiSsid": "bench"},
    {"wifi_pass": "password-1"},
    {"ssid": "bench"},
    {"password": "password-1"},
    {"static_ip": "192.0.2.10"},
    {"staticIp": "192.0.2.10"},
    {"anything": "x"},
])
def test_no_network_keys_any_other_key_is_refused(page, extra):
    args = {"secret": ENROL_HEX, "apiBase": BASE, **extra}
    result = page.evaluate(_REFUSED_JS, {"args": args, "size": 12288})
    assert result == {"threw": True, "message": "unknown_key"}


def test_no_network_keys_the_image_holds_the_secret_then_the_address_only(page):
    built = page.evaluate(_BUILD_JS, {
        "items": [
            {"name": "absent", "args": {"secret": ENROL_HEX, "apiBase": BASE}},
            {"name": "false", "args": {"secret": ENROL_HEX, "apiBase": BASE, "selfTest": False}},
        ],
        "size": 12288})
    for name in ("absent", "false"):
        items = nvs_decode.decode(bytes(built[name]))
        assert [(i.key, i.value) for i in items] == [
            ("enrol_secret", ENROL_HEX), ("api_base", BASE)]
    assert built["absent"] == built["false"]


def test_a_requested_self_test_adds_the_third_item_after_the_two_first(page):
    built = page.evaluate(_BUILD_JS, {
        "items": [
            {"name": "plain", "args": {"secret": ENROL_HEX, "apiBase": BASE}},
            {"name": "asked", "args": {"secret": ENROL_HEX, "apiBase": BASE, "selfTest": True}},
        ],
        "size": 12288})
    items = nvs_decode.decode(bytes(built["asked"]))
    assert [(i.namespace, i.key, i.value) for i in items] == [
        ("skypane", "enrol_secret", ENROL_HEX),
        ("skypane", "api_base", BASE),
        ("skypane", REQUEST_KEY, REQUEST_VALUE),
    ]
    assert len(built["asked"]) == len(built["plain"]) == 12288
    assert built["asked"] != built["plain"]


def test_an_older_reader_finds_the_same_secret_and_address_in_either_image(page):
    built = page.evaluate(_BUILD_JS, {
        "items": [
            {"name": "plain", "args": {"secret": ENROL_HEX, "apiBase": BASE}},
            {"name": "asked", "args": {"secret": ENROL_HEX, "apiBase": BASE, "selfTest": True}},
        ],
        "size": 12288})

    def by_name(image):
        return {i.key: i.value for i in nvs_decode.decode(bytes(image))}

    older = ("enrol_secret", "api_base")
    plain, asked = by_name(built["plain"]), by_name(built["asked"])
    assert [asked[k] for k in older] == [plain[k] for k in older]
    assert set(asked) - set(plain) == {REQUEST_KEY}


@pytest.mark.parametrize("value", ["1", 1, "true", None, 0, {}, []])
def test_a_self_test_that_is_not_a_boolean_is_refused_with_its_own_code(page, value):
    args = {"secret": ENROL_HEX, "apiBase": BASE, "selfTest": value}
    result = page.evaluate(_REFUSED_JS, {"args": args, "size": 12288})
    assert result == {"threw": True, "message": "bad_self_test"}


@pytest.mark.parametrize("args, code", [
    ({"apiBase": BASE}, "bad_secret"),
    ({"secret": ENROL_HEX}, "base_scheme"),
    ({"secret": "A" * 64, "apiBase": BASE}, "bad_secret"),
    ({"secret": ENROL_HEX[:63], "apiBase": BASE}, "bad_secret"),
    ({"secret": ENROL_HEX + "0", "apiBase": BASE}, "bad_secret"),
])
def test_a_bad_secret_or_missing_item_throws_a_code(page, args, code):
    result = page.evaluate(_REFUSED_JS, {"args": args, "size": 12288})
    assert result == {"threw": True, "message": code}


def test_an_error_never_echoes_the_value(page):
    oddly_shaped = "z" * 40
    args = {"secret": oddly_shaped, "apiBase": BASE}
    result = page.evaluate(_REFUSED_JS, {"args": args, "size": 12288})
    assert result["threw"] is True
    assert oddly_shaped not in result["message"] and BASE not in result["message"]
