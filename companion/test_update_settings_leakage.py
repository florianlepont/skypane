# SPDX-License-Identifier: AGPL-3.0-only
"""What an owner or a co-manager reads about updates and frame settings is their own frame's
and nothing more: no hardware address, no token, no other frame's version and
none of the release policy's administrator words (attempts, the breaker, a
paused release). Another frame of the same type has three failed attempts, a
different running version, and a release is paused by the breaker.
"""
import json
import re

import pytest

import fleet_console_support as fx
import update_settings_support as uss
from server import atomic_io
from server.firmware import registry as firmware_registry

MAC_PATTERN = re.compile(r"(?i)\b[0-9a-f]{2}(?::[0-9a-f]{2}){5}\b")
OTHER_VERSION = "fw-v7.7.7"
PAUSED_VERSION = "fw-v1.1.5"
ADMIN_WORDS = {
    None: ("attempt", "breaker", "paused", "retry this frame", "release policy"),
    "fr": ("essai", "disjoncteur", "en pause", "politique de version", "réessayer ce cadre"),
}


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    uss.rps.publish(built.state_dir, PAUSED_VERSION, hardware_type=uss.LEGACY)
    uss.rps.publish(built.state_dir, OTHER_VERSION, hardware_type=uss.LEGACY)
    built.promote()
    firmware_registry.pause_release(
        built.state_dir, PAUSED_VERSION, now=uss.NOW, hardware_type=uss.LEGACY)
    built.write_report({
        uss.OWNED_MAC: (uss.OLD, []),
        uss.OTHER_MAC: (OTHER_VERSION, [
            uss.event(1, "fail-hash", uss.NEW), uss.event(2, "fail-hash", uss.NEW),
            uss.event(3, "fail-hash", uss.NEW)]),
    })
    path = built.registry_path()
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["devices"].setdefault(uss.NEW, {})[uss.OTHER_MAC] = {
        "attempts": 3, "last_token": "fail-hash", "last_at": uss.NOW, "installed_at": None}
    atomic_io.atomic_write(path, json.dumps(document))
    yield built
    built.server.stop()


def _pages(rig):
    return ("/account", rig.path("/"), rig.path("/frame-settings"))


@pytest.mark.parametrize("who", ["owner", "co"])
@pytest.mark.parametrize("lang", [None, "fr"])
def test_no_address_token_or_other_frame_fact_reaches_an_owner_page(rig, who, lang):
    for path in _pages(rig):
        status, _headers, body = rig.get(who, path, lang=lang)
        assert status == 200, path
        assert not MAC_PATTERN.search(body), path
        for secret in (fx.SECRET_HASH, uss.OWNED_MAC, uss.OTHER_MAC, uss.OTHER_MAC.upper()):
            assert secret not in body, path
        assert OTHER_VERSION not in body, path


@pytest.mark.parametrize("who", ["owner", "co"])
@pytest.mark.parametrize("lang", [None, "fr"])
def test_no_administrator_word_of_the_release_policy_reaches_the_frame_settings_page(rig, who, lang):
    for path in (rig.path("/frame-settings"), "/account"):
        _status, _headers, body = rig.get(who, path, lang=lang)
        text = re.sub(r"<[^>]*>", " ", re.sub(r"<script.*?</script>", "", body, flags=re.S)).lower()
        for word in ADMIN_WORDS[lang]:
            assert word not in text, (path, word)
        assert PAUSED_VERSION not in text


def test_the_frame_settings_page_never_names_the_other_frames_failures(rig):
    for lang in (None, "fr"):
        _status, _headers, body = rig.get("owner", rig.path("/frame-settings"), lang=lang)
        assert "3/3" not in body and "did not complete" not in body


def test_the_other_frames_page_is_closed_to_a_person_without_access(rig):
    unknown = rig.get("owner", "/no-such-page-anywhere")
    other = rig.get("owner", rig.path("/frame-settings", rig.seed.live_id))
    assert (other[0], other[2]) == (unknown[0], unknown[2])


@pytest.mark.parametrize("who", ["owner", "co"])
@pytest.mark.parametrize("lang", [None, "fr"])
def test_the_cancel_state_and_its_replies_leak_nothing(rig, who, lang):
    rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)
    pages = [rig.get(who, rig.path("/frame-settings"), lang=lang)]
    pages.append(rig.post(who, rig.path("/update-settings/cancel"), {"version": uss.NEW}))
    for status, headers, body in pages:
        assert status in (200, 303)
        blob = body + " ".join(headers.values())
        assert not MAC_PATTERN.search(blob)
        for secret in (fx.SECRET_HASH, uss.OWNED_MAC, uss.OTHER_MAC, OTHER_VERSION, PAUSED_VERSION):
            assert secret not in blob
    # A refused cancellation says nothing about any other frame either.
    _status, headers, _body = rig.post(who, rig.path("/update-settings/cancel"), {"version": "fw-v9.9.9"})
    assert not MAC_PATTERN.search(" ".join(headers.values()))
    _status, _headers, page = rig.get(who, rig.path("/frame-settings"), lang=lang)
    text = re.sub(r"<[^>]*>", " ", page).lower()
    for word in ADMIN_WORDS[lang]:
        assert word not in text
