# SPDX-License-Identifier: AGPL-3.0-only
"""Every credited source has a matching section in COMPLIANCE.md, and the
served credits page carries the OurAirports description in both languages.
"""
import os
import re

from companion import credits_page

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

OURAIRPORTS_EN = (
    "Open airport data: it names airports and places and orients the "
    "runways each frame can follow. Credited as a courtesy.")
OURAIRPORTS_FR = (
    "Données aéroportuaires ouvertes : elles nomment les aéroports et "
    "situent et orientent les pistes que chaque cadre peut suivre. "
    "Citées par courtoisie.")


def _headings(text):
    return [m.group(1).lower()
            for m in re.finditer(r"^## (.+)$", text, re.MULTILINE)]


def sources_without_heading(sources, compliance_text):
    """Names of credited sources that have no '## ' heading in the text."""
    headings = _headings(compliance_text)
    return [s["name"] for s in sources
            if not any(s["name"].lower() in h for h in headings)]


def _compliance_text():
    with open(os.path.join(ROOT, "COMPLIANCE.md"), encoding="utf-8") as handle:
        return handle.read()


def test_every_credited_source_has_a_compliance_heading():
    sources = credits_page.load_credits()
    assert sources_without_heading(sources, _compliance_text()) == []


def test_a_missing_heading_is_reported():
    sources = credits_page.load_credits()
    text = _compliance_text().replace("## OurAirports", "## Something else")
    assert sources_without_heading(sources, text) == ["OurAirports"]


def test_credits_page_shows_the_ourairports_description(app_server_in_process):
    from companion_app_server import http_request
    for lang, expected in (("en", OURAIRPORTS_EN), ("fr", OURAIRPORTS_FR)):
        status, _headers, body = http_request(
            app_server_in_process.url("/credits"),
            extra_headers={"Accept-Language": lang})
        assert status == 200
        assert expected in body.decode("utf-8")


MAP_SOURCES = ("Leaflet", "OpenStreetMap tile server", "Nominatim")
POLICY_PHRASES = (
    "1 request per second", "Referer", "attribution", "prefetch",
    "auto-complete", "stays on SkyPane")


def test_the_map_sources_are_credited_and_have_compliance_sections():
    names = [s["name"] for s in credits_page.load_credits()]
    for name in MAP_SOURCES:
        assert name in names
    text = _compliance_text()
    for name in MAP_SOURCES:
        assert "## " + name in text
    for phrase in POLICY_PHRASES:
        assert phrase in text


def test_the_credits_page_names_the_map_sources_in_both_languages(app_server_in_process):
    from companion_app_server import http_request
    for lang in ("en", "fr"):
        status, _headers, body = http_request(
            app_server_in_process.url("/credits"),
            extra_headers={"Accept-Language": lang})
        page = body.decode("utf-8")
        assert status == 200
        for name in MAP_SOURCES:
            assert name in page
        assert "ODbL" in page and "BSD-2-Clause" in page


ESPTOOL_EN = "writes the firmware to a frame over USB"
ESPTOOL_FR = "écrit le firmware sur un cadre par USB"


def test_credit_listed_esptool_js_in_both_languages(app_server_in_process):
    from companion_app_server import http_request
    for lang, expected in (("en", ESPTOOL_EN), ("fr", ESPTOOL_FR)):
        status, _headers, body = http_request(
            app_server_in_process.url("/credits"),
            extra_headers={"Accept-Language": lang})
        html = body.decode("utf-8")
        assert status == 200
        assert "esptool-js" in html
        assert "Apache-2.0" in html
        assert "https://github.com/espressif/esptool-js" in html
        assert expected in html


def test_compliance_heading_names_esptool_js_and_its_licence():
    text = _compliance_text()
    assert "## esptool-js" in text
    section = text.split("## esptool-js", 1)[1].split("\n## ", 1)[0]
    assert "Apache-2.0" in section
    assert "pako" in section and "atob-lite" in section
