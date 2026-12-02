# SPDX-License-Identifier: AGPL-3.0-only
"""The vendored esptool-js files: served publicly, the code and licence byte-pinned, free of
dynamic-code, network, worker and storage primitives, and never minified."""
import hashlib
import re

import pytest

from companion_app_server import http_request

_BASE = "/static/vendor/esptool-js/"
_PINNED = {
    "bundle.js": (
        "text/javascript", 315949,
        "d6a4b0b7c9b747a7370cfa976164a962f56332d5faa7c3b45cdb95a2a8b1d456"),
    "LICENSE": (
        "text/plain", 11365,
        "1c25f29242785d63e9adb0be7fdc137551dfbbc0756b622fcd26d9cd7de3a4f3"),
}
_FORBIDDEN = (
    "eval(", "new Function", "XMLHttpRequest", "fetch(", "sendBeacon",
    "WebAssembly", "document.write", "importScripts", "new Worker",
    "localStorage", "sessionStorage", "indexedDB", "navigator.serial")
# The WebUSB transport class is shipped but never constructed by SkyPane code.
_MAX_WEBUSB_MENTIONS = 2
_ALLOWED_URLS = {"https://github.com/nodeca/pako"}


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory()


def _get(server, name):
    return http_request(server.base_url() + _BASE + name)


@pytest.mark.parametrize("name", sorted(_PINNED))
def test_vendored_bytes(server, name):
    content_type, size, digest = _PINNED[name]
    status, headers, body = _get(server, name)
    assert status == 200
    assert headers["Content-Type"].split(";")[0] == content_type
    assert len(body) == size
    assert hashlib.sha256(body).hexdigest() == digest


def test_vendor_notes_are_served_as_plain_text(server):
    status, headers, body = _get(server, "VENDOR.md")
    assert status == 200
    assert headers["Content-Type"].split(";")[0] == "text/plain"
    assert b"esptool-js" in body


def test_vendored_scan(server):
    status, _headers, body = _get(server, "bundle.js")
    assert status == 200
    text = body.decode("utf-8")
    for needle in _FORBIDDEN:
        assert needle not in text, needle
    assert text.count("navigator.usb") <= _MAX_WEBUSB_MENTIONS
    urls = set(re.findall(r"https?://[^\s\"'`)]+", text))
    assert urls <= _ALLOWED_URLS, urls - _ALLOWED_URLS


def test_not_minified(server):
    # A script in a subdirectory is served verbatim: the served payload
    # carries the pinned size, and the minifier would shrink the file.
    status, headers, body = _get(server, "bundle.js")
    assert status == 200
    assert len(body) == _PINNED["bundle.js"][1]
    assert headers["ETag"].strip('"') == hashlib.sha256(body).hexdigest()[:32]
