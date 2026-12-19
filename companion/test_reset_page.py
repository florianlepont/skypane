# SPDX-License-Identifier: AGPL-3.0-only
"""The server-rendered half of the Reset a frame page: its four steps, what a
person meets without JavaScript, the missing-device-address error, the warning
and the field the chip's address is typed into, the entry from the Fleet page
and the page's access, caching, policy and wording. Everything is asserted on
the served page over HTTP; the browser flow itself is in companion/browser."""
import html
import json
import re

import pytest

import fleet_console_support as fx
import skypane_frame_set as built
from companion import auth, page_policy, prefs
from companion.console import prepare as console_prepare
from companion.console import reset as console_reset
from companion.i18n_fr import admin_reset as french
from companion.pages import prepare_page, reset_page
from companion_app_server import http_request
from server import fleet_db, hardware

LIVE = hardware.LEGACY_KEY
TAG = "fw-v1.2.2"
API_BASE = "https://devices.example.test"
PAGE = console_reset.RESET_PATH
NBSP = " "


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")


@pytest.fixture
def rig(app_server_in_process, tmp_path, monkeypatch):
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    built.publish_with_frame_set(server.state_dir, TAG, LIVE, tmp_path / "scratch")
    return server, fx.admin_cookie(server.state_dir)


def _page(server, cookie, path=PAGE, lang="en"):
    return fx.get(server, "%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang), path)


def _steps(page):
    return re.findall(
        r'<li class="pair-step prepare-step" data-prepare-step="(\w+)"([^>]*)>(.*?)</li>(?=<li class="pair-step|</ol>)',
        page, re.S)


_CALIBRATION_STEP = re.compile(
    r'<li class="pair-step prepare-step" data-prepare-step="calibration".*?</li>', re.S)


def _inputs(page):
    """The `<input>` elements of the main column that are not hidden and not in the calibration
    step (its four numbers and its photo chooser are checked on their own)."""
    main = _CALIBRATION_STEP.sub("", page[page.index("<main"):])
    return [tag for tag in re.findall(r"<input[^>]*>", main) if 'type="hidden"' not in tag]


def _config(page):
    return json.loads(html.unescape(re.search(r'data-prepare="([^"]*)"', page).group(1)))


# ---- the states a person meets ----------------------------------------------


def test_reset_page_states_scripts_blocked_explain_the_need_and_keep_the_steps_as_text(rig):
    server, cookie = rig
    status, _headers, page = _page(server, cookie)

    assert status == 200
    notice = re.search(r"<noscript>(.*?)</noscript>", page, re.S).group(1)
    assert "needs JavaScript" in notice and "Web Serial" in notice and "Chrome or Edge" in notice
    steps = _steps(page)
    assert [name for name, _attrs, _inner in steps] == [
        "type", "port", "check", "selftest", "calibration"]
    headings = [re.search(r"<h2[^>]*>(.*?)</h2>", inner).group(1) for _n, _a, inner in steps]
    assert headings == [
        "Setup", "Connection", "Reset", "Self-test", "Screen calibration"]
    assert 'id="prepare-type"' in page and 'id="prepare-release"' in page
    for control in ("prepare-connect", "prepare-go", "prepare-confirm"):
        assert re.search(r'id="%s"[^>]*disabled' % control, page), control
    assert "Unplug the live frame first" in steps[1][2]
    assert _steps(page)[0][1].strip() == (
        'aria-current="step" data-reached="true" data-step-state="current"')
    # The same one-step-at-a-time card: Continue, Connect the frame, the chip rows and the
    # Try again button, with the warning and the typed address in the last step.
    assert 'id="prepare-continue"' in steps[0][2] and 'id="prepare-connect"' in steps[1][2]
    assert 'id="prepare-facts"' in steps[2][2] and 'id="prepare-retry"' in steps[2][2]
    assert 'id="prepare-start-over"' not in page
    assert 'data-intent="reset"' in page


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_reset_page_states_a_failed_frame_offers_try_again_and_no_start_over(rig, lang):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie, lang=lang)

    assert 'id="prepare-retry"' in page
    assert "prepare-start-over" not in page
    for words in ("Start over", "start over", "Recommencer", "Recommencez"):
        assert words not in page, words


def test_reset_page_states_the_device_address_error_disables_the_flow(rig, monkeypatch):
    server, cookie = rig
    monkeypatch.delenv(console_prepare.DEVICE_BASE_URL_ENV)

    _status, _headers, page = _page(server, cookie)

    assert "The device address is not set" in page and "SKYPANE_DEVICE_BASE_URL" in page
    assert re.search(r'<select id="prepare-type"[^>]*disabled', page)
    assert re.search(r'id="prepare-go"[^>]*disabled', page)
    assert "/static/frame-prep-boot.js" not in page
    assert [re.search(r'name="(\w+)"', tag).group(1) for tag in _inputs(page)] == ["confirm"]
    assert re.search(r'id="prepare-confirm"[^>]*disabled', page)


def test_reset_page_states_a_valid_address_is_never_rendered(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    assert "prepare-address-error" not in page
    assert "devices.example.test" not in page and API_BASE not in page
    assert "/static/frame-prep-boot.js" in page
    assert "devices.example.test" not in html.unescape(
        re.search(r'data-prepare="([^"]*)"', page).group(1))


def test_reset_page_states_the_script_is_pointed_at_the_reset_routes_and_wording(rig):
    server, cookie = rig
    config = _config(_page(server, cookie)[2])
    prepare_config = _config(_page(server, cookie, console_prepare.PREPARE_PATH)[2])

    assert config["checkUrl"] == console_reset.CHECK_PATH
    assert config["commitUrl"] == console_reset.COMMIT_PATH
    for shared in ("manifestUrl", "filesPrefix", "filesSuffix", "statusPrefix", "labelPrefix"):
        assert config[shared] == prepare_config[shared]
    assert set(config["texts"]) - set(prepare_config["texts"]) == {
        "ready", "refused_new", "refused_type_mismatch", "refused_prefill_mismatch"}
    assert set(prepare_config["texts"]) <= set(config["texts"])
    own = {key for key in prepare_config["texts"] if key.startswith("calibration_")}
    assert {"calibration_waiting", "calibration_saved", "calibration_skipped"} <= own
    assert {key: config["texts"][key] for key in own} == {
        key: prepare_config["texts"][key] for key in own}
    assert config["calibrationPrefix"] == prepare_config["calibrationPrefix"]
    assert config["calibrationUrl"] == prepare_config["calibrationUrl"]
    # Of the self-test's words only the two that say what was just done differ.
    differing = {key for key in prepare_config["texts"]
                 if key.startswith(("selftest_", "res_", "ck_", "check_", "verdict_"))
                 and config["texts"][key] != prepare_config["texts"][key]}
    assert differing == {"selftest_not_reported", "selftest_wrong_frame"}
    assert config["texts"]["done"] != prepare_config["texts"]["done"]
    assert "Frame reset" in config["texts"]["done"]
    assert "data-intent" not in _page(server, cookie, console_prepare.PREPARE_PATH)[2]


# ---- the warning and the typed address --------------------------------------


@pytest.mark.parametrize("lang, words", [
    ("en", ("new secret", "settings are forgotten", "network included", "owner's account",
            "from a phone", "pair it again")),
    ("fr", ("nouveau secret", "réglages sont oubliés", "réseau compris",
            "compte de son propriétaire", "depuis son téléphone", "réassocier")),
])
def test_warning_text_names_what_a_reset_costs_in_both_languages(rig, lang, words):
    server, cookie = rig
    page = _page(server, cookie, lang=lang)[2]
    step = _steps(page)[2][2]
    warning = html.unescape(re.sub(r"\s+", " ", re.search(
        r'id="reset-warning">(.*?)</ul></div>', step, re.S).group(1)))
    for word in words:
        assert word in warning.replace(" ", " "), word


def test_warning_text_the_typed_address_control_starts_empty_and_is_the_only_input(rig):
    server, cookie = rig
    page = _page(server, cookie)[2]

    tags = _inputs(page)
    assert len(tags) == 1
    confirm = tags[0]
    assert 'id="prepare-confirm"' in confirm
    assert 'value=""' in confirm
    for attribute in ('autocomplete="off"', 'autocapitalize="off"', 'spellcheck="false"'):
        assert attribute in confirm
    lowered = page.lower()
    for word in ("password", "ssid", "wifi", "passphrase"):
        assert word not in lowered
    step = _steps(page)[2][2]
    assert "prepare-confirm" in step and "reset-warning" in step
    assert step.index("reset-warning") < step.index("prepare-confirm") < step.index("prepare-go")
    assert 'id="prepare-expected"' in step and "Frame to reset" in step
    assert re.search(r'id="prepare-expected-row"[^>]*hidden', step)


def test_warning_text_the_reset_control_is_the_one_danger_button_in_the_last_step(rig):
    server, cookie = rig
    step = _steps(_page(server, cookie)[2])[2][2]
    assert re.search(r'<button type="button" class="btn btn--danger" id="prepare-go" disabled>'
                     r'Reset this frame</button>', step)
    assert step.count("btn--danger") == 1 and "btn--primary" not in step


def test_warning_text_the_matching_address_line_starts_hidden_beside_the_help(rig):
    server, cookie = rig
    step = _steps(_page(server, cookie)[2])[2][2]
    assert re.search(r'<p class="text-label" id="prepare-confirm-help">Letters in any case', step)
    assert re.search(
        r'<p class="text-label reset-match" id="prepare-confirm-match" hidden>.*?'
        r'This address matches the frame\.</p>', step, re.S)



# ---- the self-test step ------------------------------------------------------


def _selftest_markup(page):
    return next(inner for name, _a, inner in _steps(page) if name == "selftest")


def test_selftest_step_is_the_prepare_pages_own_markup_and_is_inert(rig):
    server, cookie = rig
    reset = _page(server, cookie)[2]
    prepared = _page(server, cookie, console_prepare.PREPARE_PATH)[2]

    steps = _steps(reset)
    attrs = next(attrs for name, attrs, _inner in steps if name == "selftest")
    assert attrs.strip() == 'data-reached="false" data-step-state="later"'
    assert _selftest_markup(reset) == next(
        inner for name, _a, inner in re.findall(
            r'<li class="pair-step prepare-step" data-prepare-step="(\w+)"([^>]*)>(.*?)</li>',
            prepared, re.S) if name == "selftest")
    assert re.search(r'prepare-step__number">4<', _selftest_markup(reset))
    assert "data-selftest-state" not in _selftest_markup(reset)
    assert reset.index('data-prepare-step="selftest"') < reset.index('id="prepare-done"')


def test_selftest_step_is_listed_in_the_no_script_notice_in_both_languages(rig):
    server, cookie = rig
    for lang, title in (("en", "Self-test"), ("fr", "Autotest")):
        page = _page(server, cookie, lang=lang)[2]
        notice = re.search(r"<noscript>(.*?)</noscript>", page, re.S).group(1)
        listing = re.findall(r"<li><strong>(.*?)</strong> (.*?)</li>", notice)
        assert len(listing) == 5 and listing[3][0] == title


# ---- the calibration step ------------------------------------------------------


def _calibration_markup(page):
    return next(inner for name, _a, inner in _steps(page) if name == "calibration")


def test_calibration_step_is_the_prepare_pages_own_markup_and_is_inert(rig):
    server, cookie = rig
    reset = _page(server, cookie)[2]
    prepared = _page(server, cookie, console_prepare.PREPARE_PATH)[2]

    attrs = next(attrs for name, attrs, _inner in _steps(reset) if name == "calibration")
    assert attrs.strip() == 'data-reached="false" data-step-state="later"'
    prepared_step = next(
        inner for name, _a, inner in re.findall(
            r'<li class="pair-step prepare-step" data-prepare-step="(\w+)"([^>]*)>(.*?)</li>',
            prepared, re.S) if name == "calibration")
    assert _calibration_markup(reset) == prepared_step
    assert re.search(r'prepare-step__number">5<', _calibration_markup(reset))
    assert "data-calibration-state" not in reset
    assert reset.index('data-prepare-step="selftest"') < reset.index(
        'data-prepare-step="calibration"') < reset.index('id="prepare-done"')


def test_calibration_step_has_the_four_empty_fields_and_a_photo_chooser_that_is_never_posted(rig):
    server, cookie = rig
    inner = _calibration_markup(_page(server, cookie)[2])

    numbers = re.findall(r'<input[^>]*type="number"[^>]*>', inner)
    assert [re.search(r'name="(\w+)"', tag).group(1) for tag in numbers] == [
        "left", "top", "right", "bottom"]
    assert all('value=""' in tag for tag in numbers)
    (chooser,) = re.findall(r'<input[^>]*type="file"[^>]*>', inner)
    assert "name=" not in chooser and 'accept="image/jpeg,image/png"' in chooser
    assert 'id="prepare-calibration-photo"' in chooser
    block = re.search(r'<div data-calibration-photo="prepare-calibration"[^>]*>', inner).group(0)
    assert " hidden" in block and "data-msg-proposed=" in block
    assert "<form" not in inner
    assert not re.search(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", inner, re.I)


def test_calibration_step_the_photo_block_comes_below_the_fields_and_speaks_both_languages(rig):
    server, cookie = rig
    steps = {}
    for lang in ("en", "fr"):
        steps[lang] = html.unescape(_calibration_markup(_page(server, cookie, lang=lang)[2]))
        inner = steps[lang]
        assert inner.index('id="prepare-calibration-fields"') < inner.index(
            "data-calibration-photo") < inner.index('id="prepare-calibration-save"')
    assert "Read from a photo" in steps["en"] and "never sent" in steps["en"]
    assert "Lire depuis une photo" in steps["fr"]
    assert "Read from a photo" not in steps["fr"]
    formats = {lang: re.search(r'data-msg-format="([^"]*)"', inner).group(1)
               for lang, inner in steps.items()}
    assert formats["en"] and formats["fr"] and formats["en"] != formats["fr"]
    assert "JPEG" in formats["en"] and "JPEG" in formats["fr"]


def test_calibration_step_is_listed_in_the_no_script_notice_in_both_languages(rig):
    server, cookie = rig
    for lang, title in (("en", "Screen calibration"), ("fr", "Calibrage de l\u2019\u00e9cran")):
        notice = re.search(
            r"<noscript>(.*?)</noscript>", _page(server, cookie, lang=lang)[2], re.S).group(1)
        listing = re.findall(r"<li><strong>(.*?)</strong> (.*?)</li>", notice)
        assert listing[4][0] == title and listing[4][1].strip()


@pytest.mark.parametrize("lang, reset_words, prepared_words", [
    ("en", ("reset all the same",), ("prepared and registered all the same",)),
    ("fr", ("réinitialisé",), ("préparé et enregistré",)),
])
def test_selftest_step_the_two_sentences_about_what_was_done_say_reset_not_prepared(
        rig, lang, reset_words, prepared_words):
    server, cookie = rig
    reset = _config(_page(server, cookie, lang=lang)[2])["texts"]
    prepared = _config(_page(server, cookie, console_prepare.PREPARE_PATH, lang)[2])["texts"]

    for word in reset_words:
        assert word in reset["selftest_not_reported"]
    for word in prepared_words:
        assert word in prepared["selftest_not_reported"]
        assert word not in reset["selftest_not_reported"]
    assert "just reset" in reset["selftest_wrong_frame"] or "réinitialisé" in reset[
        "selftest_wrong_frame"]
    assert "just prepared" not in reset["selftest_wrong_frame"]
    assert "préparé" not in reset["selftest_wrong_frame"]


def test_selftest_step_the_page_never_says_wifi_as_an_identifier_or_asks_for_a_network(rig):
    server, cookie = rig
    lowered = _page(server, cookie)[2].lower()
    for word in ("password", "ssid", "wifi", "passphrase"):
        assert word not in lowered, word

# ---- the entry from the Fleet page ------------------------------------------


def test_entry_an_administrator_reaches_the_factory_reset_from_the_frame_page(rig):
    server, cookie = rig
    assert 'href="/fleet/reset"' not in _page(server, cookie, "/fleet")[2]
    conn = fleet_db.connect(server.state_dir)
    try:
        owned = fleet_db.get_device_by_mac(conn, fx.MAC_OWNED)
        frame_id, hardware_type = owned["id"], owned["hardware_type"]
    finally:
        conn.close()
    page = _page(server, cookie, "/fleet?frame=%s" % frame_id)[2]
    link = re.search(r'<a class="btn btn--danger" href="(/fleet/reset#[^"]+)"[^>]*>'
                     r'Continue with the USB cable</a>', page)
    assert link is not None
    assert link.group(1) == "/fleet/reset#type=%s&amp;address=%s" % (
        hardware_type, fx.MAC_OWNED.replace(":", "%3A"))
    french = _page(server, cookie, "/fleet?frame=%s" % frame_id, lang="fr")[2]
    assert "Continuer avec le câble USB" in french and "Réglages d’usine…" in french


def test_entry_link_users_owners_and_co_managers_have_neither_link_nor_page(rig):
    server, _cookie = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        owned = fleet_db.get_device_by_mac(conn, fx.MAC_OWNED)["id"]
        fleet_db.add_co_manager(conn, owned, 4, 1)
    finally:
        conn.close()
    for email in (fx.OWNER_EMAIL, fx.USER_EMAIL):
        cookie = fx.user_cookie(server.state_dir, email)
        unknown = http_request(server.url("/no-such-page-anywhere"), cookie=cookie)
        for path in ("/fleet", PAGE):
            status, _headers, body = http_request(server.url(path), cookie=cookie)
            text = body.decode("utf-8")
            assert "/fleet/reset" not in text and "Factory reset" not in text, (email, path)
            assert "/fleet/prepare" not in text, (email, path)
            if path == PAGE:
                assert status == 404 and body == unknown[2]


# ---- policy, access, caching ------------------------------------------------


def test_policy_pair_is_the_preparation_pages_and_only_this_page_uses_it(rig):
    server, cookie = rig
    _status, headers, _page_html = _page(server, cookie)
    assert headers["Permissions-Policy"] == "geolocation=(), serial=(self)"
    assert headers["Content-Security-Policy"] == page_policy.CONTENT_SECURITY_POLICY
    assert page_policy.PREPARE_PAGE_POLICY.content_security_policy == (
        page_policy.DEFAULT_PAGE_POLICY.content_security_policy)
    _status, headers, _body = _page(server, cookie, "/fleet")
    assert headers["Permissions-Policy"] == "geolocation=()"


def test_page_access_anonymous_goes_to_sign_in_and_the_page_is_never_cached(rig):
    server, cookie = rig
    status, headers, _body = http_request(server.url(PAGE))
    assert status == 303 and "/fleet/reset" not in headers.get("Location", "").split("next=")[0]
    _status, headers, _page_html = _page(server, cookie)
    assert "no-store" in headers["Cache-Control"]


def test_page_access_without_a_release_the_page_says_so(app_server_in_process, monkeypatch):
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    page = _page(server, fx.admin_cookie(server.state_dir))[2]
    assert "No release can be flashed yet." in page and "prepare-go" not in page


# ---- wording ----------------------------------------------------------------


def test_wording_every_string_has_a_french_value_that_differs_and_is_not_blank(rig):
    own = [key for key in reset_page.i18n.REGISTRY if key.startswith("admin_reset.")]
    assert len(own) >= 20
    assert set(own) == set(french.MESSAGES)
    for key in own:
        value = french.MESSAGES[key]
        assert value.strip(), key
        assert value != reset_page.i18n.REGISTRY[key], key


def test_wording_french_uses_typographic_apostrophes_and_no_break_spaces(rig):
    for key, value in french.MESSAGES.items():
        assert "'" not in value, key
        assert not re.search(r"[^\u00a0\u202f\s][:;?!](?:\s|$)", value), key
    page = _page(*rig, lang="fr")[2]
    assert ">Réinitialisation<" in page
    assert "Réinitialiser ce cadre" in page
    assert "Reset this frame" not in page


def test_wording_the_prepare_alert_link_is_in_both_languages(rig):
    server, cookie = rig
    for lang, text in (("en", "Reset this frame…"), ("fr", "Réinitialiser ce cadre…")):
        config = _config(_page(server, cookie, console_prepare.PREPARE_PATH, lang)[2])
        assert config["texts"]["reset_link"] == text
        assert config["resetUrl"] == "/fleet/reset"
    assert prepare_page.SCRIPT_TEXTS["reset_link"]


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_reset_page_states_a_reset_asks_for_no_profile(rig, lang):
    server, cookie = rig
    page = _page(server, cookie, lang=lang)[2]
    assert 'id="prepare-profile"' not in page and 'name="profile"' not in page
    step = _steps(page)[0][2]
    assert 'for="prepare-profile"' not in step
    assert ">Profile<" not in step and ">Profil<" not in step
    assert "profile" not in html.unescape(step).lower()
