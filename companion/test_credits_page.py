# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for the public credits page: the data file validator, the markup,
and (below) the served route.
"""
import copy
import json

import pytest

from companion import credits_page, prefs


def _shipped():
    with open(credits_page.DEFAULT_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def _write(tmp_path, data):
    path = tmp_path / "credits.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def _source(data, source_id):
    return next(s for s in data["sources"] if s["id"] == source_id)


def test_shipped_file_lists_the_nine_sources():
    sources = credits_page.load_credits()
    assert [s["id"] for s in sources] == [
        "adsbfi", "adsblol", "adsbdb", "ourairports", "leaflet", "esptool-js",
        "qrcodegen", "openstreetmap-tiles", "nominatim"]


def _broken_variants():
    def unknown_version(data):
        data["version"] = 2

    def missing_id(data):
        data["sources"] = [s for s in data["sources"] if s["id"] != "adsbdb"]

    def duplicate_id(data):
        data["sources"].append(copy.deepcopy(data["sources"][0]))

    def extra_key(data):
        data["sources"][0]["logo"] = "x.png"

    def http_url(data):
        _source(data, "adsblol")["url"] = "http://adsb.lol"

    def javascript_url(data):
        _source(data, "adsblol")["url"] = "javascript:alert(1)"

    def no_host(data):
        _source(data, "adsblol")["url"] = "https://"

    def no_description_en(data):
        del _source(data, "adsbdb")["description"]["en"]

    def no_description_fr(data):
        del _source(data, "adsbdb")["description"]["fr"]

    def no_description(data):
        del _source(data, "adsbdb")["description"]

    def wrong_adsbfi_host(data):
        _source(data, "adsbfi")["url"] = "https://example.com"

    def extra_top_level(data):
        data["note"] = "x"

    return {
        "unknown_version": unknown_version,
        "missing_id": missing_id,
        "duplicate_id": duplicate_id,
        "extra_key": extra_key,
        "http_url": http_url,
        "javascript_url": javascript_url,
        "no_host": no_host,
        "no_description_en": no_description_en,
        "no_description_fr": no_description_fr,
        "no_description": no_description,
        "wrong_adsbfi_host": wrong_adsbfi_host,
        "extra_top_level": extra_top_level,
    }


@pytest.mark.parametrize("name", sorted(_broken_variants()))
def test_a_malformed_file_is_rejected(tmp_path, name):
    data = _shipped()
    _broken_variants()[name](data)
    with pytest.raises(ValueError):
        credits_page.load_credits(_write(tmp_path, data))


def test_invalid_json_is_rejected(tmp_path):
    path = tmp_path / "credits.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        credits_page.load_credits(str(path))


def _render(lang, sources=None):
    prefs.set_request_prefs(lang=lang)
    try:
        return credits_page.credits_body(sources)
    finally:
        prefs.set_request_prefs(lang="en")


def test_markup_links_adsbfi_and_uses_safe_rel():
    html = _render("en")
    assert 'href="https://adsb.fi"' in html
    assert 'rel="noopener noreferrer"' in html
    for name in ("adsb.fi", "adsb.lol", "adsbdb", "OurAirports"):
        assert name in html
    assert "javascript:" not in html


def test_language_selects_the_description():
    sources = credits_page.load_credits()
    english = _render("en")
    french = _render("fr")
    assert sources[0]["description"]["en"][:30] in english
    assert sources[0]["description"]["fr"][:30] in french
    assert sources[0]["description"]["fr"][:30] not in english


def test_every_licence_line_is_in_the_page_language():
    """a French page names no licence in English (only the licence identifiers, which are the
    same in every language), and the English page keeps the data file's own text"""
    sources = credits_page.load_credits()
    english, french = _render("en"), _render("fr")
    for source in sources:
        assert source["licence"].replace("©", "&copy;") in english or source["licence"] in english
    for phrase in ("Open data", "Free, crowdsourced", "Public domain", "Map data", "Search data",
                   "contributors"):
        assert phrase not in french, phrase
    for phrase in ("Données ouvertes", "domaine public", "contributeurs"):
        assert phrase.lower() in french.lower(), phrase


def test_text_is_escaped(tmp_path):
    data = _shipped()
    _source(data, "adsbdb")["description"]["en"] = "<script>alert(1)</script>"
    _source(data, "adsbdb")["name"] = '"><img src=x onerror=1>'
    sources = credits_page.load_credits(_write(tmp_path, data))
    html = _render("en", sources)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert "<img src=x" not in html


# --- the served route ------------------------------------------------------

def _get(server, path, lang=None):
    from companion_app_server import http_request
    headers = {"Accept-Language": lang} if lang else None
    status, _headers, body = http_request(
        server.url(path), extra_headers=headers)
    return status, body.decode("utf-8")


def test_anonymous_gets_the_english_page(app_server_in_process):
    status, html = _get(app_server_in_process, "/credits", lang="en")
    assert status == 200
    for name in ("adsb.fi", "adsb.lol", "adsbdb", "OurAirports"):
        assert name in html
    assert 'href="https://adsb.fi"' in html
    assert "<h1" in html and "Credits" in html


def test_anonymous_gets_the_french_page(app_server_in_process):
    sources = credits_page.load_credits()
    status, html = _get(app_server_in_process, "/credits", lang="fr")
    assert status == 200
    assert sources[0]["description"]["fr"][:30] in html
    assert sources[0]["description"]["en"][:30] not in html
    assert "Crédits" in html


def test_anonymous_page_carries_no_health_alert_or_device_name(
        app_server_in_process):
    _status, html = _get(app_server_in_process, "/credits")
    assert "toast--docked" not in html


def test_the_device_prefixed_path_is_refused(app_server_in_process):
    status, _html = _get(app_server_in_process, "/devices/d_00000000/credits")
    assert status != 200


@pytest.mark.parametrize("lang, label", [("en", "Credits"), ("fr", "Crédits")])
def test_login_page_links_to_credits(app_server_in_process, lang, label):
    status, html = _get(app_server_in_process, "/login", lang=lang)
    assert status == 200
    assert 'href="/credits"' in html
    assert ">%s</a>" % label in html
