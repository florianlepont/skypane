# SPDX-License-Identifier: AGPL-3.0-only
"""The server-rendered half of the Prepare a frame page: the four steps (the
fourth is the self-test, inert until a script drives it), the
states a person meets without JavaScript, the missing-device-address error,
the battery pack each hardware type records, the regions the page script
fills, the absence of any list of prepared frames, the entry from the Fleet page and the
page's own response policy. Everything is asserted on the served page over
HTTP; the browser flow itself is in companion/browser."""
import html
import json
import re

import pytest

import fleet_console_support as fx
import skypane_frame_set as built
from companion import auth, page_policy, prefs
from companion.console import prepare as console_prepare
from companion.console import prepare_label
from companion.i18n_fr import admin_prepare as french
from companion.pages import prepare_page
from companion_app_server import http_request
from companion_markup import parse_html
from server import fleet_db, fleet_ops, hardware

LIVE = hardware.LEGACY_KEY
SECOND = hardware.EVALUATION_KEY
TAG = "fw-v1.2.2"
API_BASE = "https://devices.example.test"
SECRET_HASH = "ab" * 32
PAGE = console_prepare.PREPARE_PATH
NARROW_NBSP = " "


@pytest.fixture(autouse=True)
def _english_and_fresh_throttle():
    prefs.set_request_prefs(lang="en")
    console_prepare.THROTTLE.reset()
    yield
    console_prepare.THROTTLE.reset()


@pytest.fixture
def rig(app_server_in_process, tmp_path, monkeypatch):
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    built.publish_with_frame_set(server.state_dir, TAG, LIVE, tmp_path / "scratch")
    return server, fx.admin_cookie(server.state_dir)


def _page(server, cookie, path=PAGE, lang="en"):
    status, headers, body = fx.get(
        server, "%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang), path)
    return status, headers, body


def _steps(page):
    """[(name, attributes after the name, inner markup)] of the page's steps."""
    return re.findall(
        r'<li class="pair-step prepare-step" data-prepare-step="(\w+)"([^>]*)>(.*?)</li>',
        page, re.S)


def _headings(page):
    return [re.search(r"<h2[^>]*>(.*?)</h2>", inner).group(1) for _n, _a, inner in _steps(page)]


_CALIBRATION_STEP = re.compile(
    r'<li class="pair-step prepare-step" data-prepare-step="calibration".*?</li>', re.S)


def _inputs(page):
    """The `<input>` elements of the page's main column that are not hidden and not the
    four number fields of the calibration step (see `_calibration`)."""
    main = _CALIBRATION_STEP.sub("", page[page.index('<main'):])
    return [tag for tag in re.findall(r"<input[^>]*>", main) if 'type="hidden"' not in tag]


def _without_selftest_words(page):
    """The page with the word Wi-Fi taken out of the three places the self-test
    uses it: its step, its line in the no-script listing and the script's wording."""
    def clean(match):
        return match.group(0).replace("Wi-Fi", "")
    page = re.sub(r'<li class="pair-step prepare-step" data-prepare-step="selftest".*?</li>',
                  clean, page, flags=re.S)
    page = re.sub(r"<li><strong>Self-test</strong>.*?</li>", clean, page, flags=re.S)
    return re.sub(r'data-prepare="[^"]*"', clean, page)


def _selftest(page):
    """The markup inside the self-test step, and the attributes of the step."""
    return next((attrs, inner) for name, attrs, inner in _steps(page) if name == "selftest")


def _calibration(page):
    """The markup inside the calibration step, and the attributes of the step."""
    return next(
        (attrs, inner) for name, attrs, inner in _steps(page) if name == "calibration")


def _texts(page):
    return json.loads(html.unescape(re.search(r'data-prepare="([^"]*)"', page).group(1)))["texts"]


def _prepare_frame(state_dir, mac, hardware_type=LIVE, now=1_700_000_000):
    conn = fleet_db.connect(state_dir)
    try:
        return fleet_ops.prepare_commit(
            conn, state_dir, mac, hardware_type, TAG, SECRET_HASH, fx.ACTOR, now=now,
            profile="plane").label_id
    finally:
        conn.close()


def _mac(index):
    return "02:00:00:00:%02x:%02x" % (index // 256, index % 256)


# ---- the steps ---------------------------------------------------------------


def test_steps_present_in_order_and_the_first_is_the_active_one(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    steps = _steps(page)
    assert [name for name, _a, _i in steps] == [
        "type", "port", "check", "selftest", "calibration"]
    assert _headings(page) == [
        "Setup", "Connection", "Installation", "Self-test", "Screen calibration"]
    assert '<ol class="pair-steps">' in page
    # Each step has a numbered badge; one attribute marks the step in progress and
    # the others are not yet reached and not shown.
    assert [re.search(r'prepare-step__number">(\d)<', inner).group(1)
            for _n, _a, inner in steps] == ["1", "2", "3", "4", "5"]
    assert page.count('aria-current="step"') == 1
    reached = {name: ('aria-current="step"' in attrs, 'data-reached="true"' in attrs)
               for name, attrs, _inner in steps}
    assert reached == {
        "type": (True, True), "port": (False, False), "check": (False, False),
        "selftest": (False, False), "calibration": (False, False)}
    assert [re.search(r'data-step-state="(\w+)"', attrs).group(1)
            for _n, attrs, _i in steps] == ["current", "later", "later", "later", "later"]
    assert 'data-reached="false"' in steps[1][1] and 'data-reached="false"' in steps[2][1]


def test_steps_present_a_finished_step_has_a_line_to_collapse_to(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    first, second, third, fourth, _fifth = (inner for _n, _a, inner in _steps(page))

    def line(name, detail):
        return ('<p class="prepare-step__done"><span><strong class="prepare-step__name">%s'
                '</strong><span class="prepare-step__detail"> \u00b7 %s</span></span></p>'
                % (name, detail))
    assert line("Setup", '<span id="prepare-summary-type"></span>') in first
    assert line("Connection", "plugged in over USB") in second
    assert line("Installation", '<span id="prepare-summary-check"></span>') in third
    assert line("Self-test", '<span id="prepare-selftest-summary"></span>') in fourth


def test_steps_present_step_one_ends_with_a_primary_continue_button(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    first, second, third, _fourth, _fifth = (inner for _n, _a, inner in _steps(page))

    assert re.search(r'<button type="button" class="btn btn--primary" id="prepare-continue" '
                     r'disabled>Continue</button>', first)
    assert re.search(r'<button type="button" class="btn btn--primary" id="prepare-connect" '
                     r'disabled>Connect the frame</button>', second)
    assert "Choose the USB port" not in page
    assert "Continue" not in second + third


def test_steps_present_the_release_pill_is_only_marked_for_a_recommended_release(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    assert re.search(r'<span class="banner__pill banner__pill--ok" id="prepare-recommended" '
                     r'hidden>Recommended</span>', page)
    assert "data-recommended" not in page

    from server.firmware import registry
    assert registry.set_recommended(server.state_dir, TAG, hardware_type=LIVE) == "recommended"
    page = _page(server, cookie)[2]
    assert re.search(r'<option value="%s" data-type="%s" data-recommended>%s</option>' % (
        TAG, LIVE, TAG), page)
    assert "Recommandée" in _page(server, cookie, lang="fr")[2]


def test_steps_present_each_step_holds_its_own_controls(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    first, second, third, _fourth, _fifth = (inner for _n, _a, inner in _steps(page))

    assert 'id="prepare-type"' in first and 'id="prepare-release"' in first
    assert 'id="prepare-connect"' in second and 'id="prepare-go"' not in second
    assert 'id="prepare-go"' in third and 'id="prepare-address"' in third
    assert 'id="prepare-alert"' in third
    # Step 3 repeats the hardware type's name beside the controls.
    assert re.search(r'<span id="prepare-type-name">XIAO ePaper EE02 13.3in Spectra 6</span>',
                     third)
    # Step 3 lists what was read from the chip as plain rows, hidden until a chip is read.
    facts = re.search(r'<dl class="prepare-facts" id="prepare-facts" hidden>(.*?)</dl>', third, re.S)
    assert re.findall(r"<dt>(.*?)</dt>", facts.group(1)) == ["Chip", "Type", "Address"]
    assert 'id="prepare-chip"' in facts.group(1)
    # Try again is in step 3, hidden until a frame fails, and is the only way back.
    assert re.search(r'id="prepare-retry" hidden>Try again<', third)
    assert 'id="prepare-start-over"' not in third
    assert 'id="prepare-another"' not in third


def test_steps_present_headings_and_help_are_in_french_on_request(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie, lang="fr")

    assert _headings(page) == [
        "Configuration", "Branchement", "Installation", "Autotest", "Calibrage de l\u2019\u00e9cran"]
    assert "Pr\u00e9parer ce cadre" in page and "Connecter le cadre" in page
    assert "Continuer" in page and "R\u00e9essayer" in page and "Puce" in page
    assert ">Setup<" not in page and "Prepare this frame" not in page


def test_steps_present_the_page_carries_no_network_notice_and_no_ready_line(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    assert "it shows an error screen and does not reach the server" not in page
    assert "Check the address, then prepare the frame" not in page
    assert "prepare-no-network" not in page


# ---- with scripts blocked ----------------------------------------------------


def test_noscript_state_explains_the_need_and_keeps_the_steps_as_text(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    notice = re.search(r"<noscript>(.*?)</noscript>", page, re.S).group(1)
    assert "needs JavaScript" in notice and "Web Serial" in notice
    assert "Chrome or Edge" in notice
    # The picker and the five steps are in the markup, the controls are off.
    assert len(_steps(page)) == 5
    # The steps are also listed as text inside the notice, with what each asks.
    listing = re.findall(r"<li><strong>(.*?)</strong> (.*?)</li>", notice)
    assert [title for title, _text in listing] == [
        "Setup", "Connection", "Installation", "Self-test", "Screen calibration"]
    assert "press its Reset button" in listing[1][1] and "address is read" in listing[2][1]
    assert 'id="prepare-type"' in page and 'id="prepare-release"' in page
    assert re.search(r'id="prepare-connect"[^>]*disabled', page)
    assert re.search(r'id="prepare-go"[^>]*disabled', page)
    assert "/static/frame-prep-boot.js" in page


def test_noscript_state_is_in_french_on_request(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie, lang="fr")
    notice = re.search(r"<noscript>(.*?)</noscript>", page, re.S).group(1)
    assert "JavaScript" in notice and "Web Serial" in notice
    assert "needs JavaScript" not in notice
    assert "<strong>Branchement</strong>" in notice



# ---- the self-test step ------------------------------------------------------

_CHECK_ORDER = ["network", "battery", "display"]
_SELFTEST_TEXT_KEYS = (
    "selftest_waiting", "selftest_waiting_sub", "selftest_running", "selftest_passed",
    "selftest_failed", "selftest_skipped", "selftest_failed_text", "selftest_not_reported",
    "selftest_device_lost", "selftest_wrong_frame", "selftest_no_port",
    "selftest_rewrite_failed", "check_network", "check_battery", "check_display",
    "res_network_ok", "res_network_one", "res_network_fail", "res_battery_ok",
    "verdict_voltage_plausible", "res_battery_fail", "res_display_ok", "res_display_fail",
    "res_display_init", "res_display_timeout", "res_display_busy", "res_pending",
    "res_waiting", "res_none", "ck_ok", "ck_fail", "ck_wait", "ck_run", "ck_none",
    "selftest_confirm_btn", "selftest_confirmed")


def test_selftest_step_is_the_fourth_step_above_the_finished_panel_and_not_yet_reached(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    attrs, inner = _selftest(page)
    assert page.count('data-prepare-step="selftest"') == 1
    assert attrs.strip() == 'data-reached="false" data-step-state="later"'
    assert "aria-current" not in attrs
    assert re.search(r'prepare-step__number">4<', inner)
    assert re.search(r'<h2 class="pair-step__title">Self-test</h2>', inner)
    # The calibration step follows the self-test and the finished panel follows the list,
    # so the panel is below both.
    assert page.index('data-prepare-step="selftest"') < page.index(
        'data-prepare-step="calibration"') < page.index('id="prepare-done"')


def test_selftest_step_has_no_state_before_a_script_gives_it_one(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    attrs, inner = _selftest(page)
    assert "data-selftest-state" not in attrs and "data-selftest-state" not in inner
    for word in ("passed", "failed"):
        assert 'data-verdict="%s"' % word not in inner
    assert inner.count('data-verdict="pending"') == 3
    # Nothing a script writes is there before it: the words are empty.
    assert re.search(r'<span class="prepare-selftest__headline" id="prepare-selftest-headline">'
                     r'</span>', inner)
    assert inner.count('<span class="prepare-check__word"></span>') == 3


def test_selftest_step_has_three_check_rows_in_a_fixed_order_each_with_a_detail(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    _attrs, inner = _selftest(page)

    rows = re.findall(r'<div class="prepare-check" id="(prepare-selftest-\w+)" '
                      r'data-check="(\w+)" data-verdict="(\w+)">(.*?)</div>', inner, re.S)
    assert [check for _id, check, _v, _body in rows] == _CHECK_ORDER
    assert [verdict for _id, _c, verdict, _body in rows] == ["pending"] * 3
    for row_id, check, _verdict, body in rows:
        assert row_id == "prepare-selftest-" + check
        assert 'class="prepare-check__name"' in body and 'class="prepare-check__detail"' in body
        assert 'class="prepare-check__word"' in body
        assert body.count("<svg") == 4, "one icon for each of pending, ok, failed and unknown"
    names = re.findall(r'<span class="prepare-check__name">(.*?)</span>', inner)
    assert names == ["Wi-Fi", "Battery", "Display"]


def test_selftest_step_has_a_status_line_an_alert_a_note_and_a_place_for_confirmations(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    _attrs, inner = _selftest(page)

    assert re.search(r'<p class="prepare-selftest__status" id="prepare-selftest-status" '
                     r'role="status">', inner)
    assert re.search(r'<div class="pair-alert prepare-selftest__alert" id="prepare-selftest-alert" '
                     r'role="alert" hidden>', inner)
    # The grey state has a box of its own, a status and never an alert.
    note = re.search(r'<div class="prepare-selftest__note" id="prepare-selftest-note"([^>]*)>', inner)
    assert note and "hidden" in note.group(1) and 'role="status"' in note.group(1)
    assert 'role="alert"' not in note.group(0)
    assert inner.count('role="alert"') == 1
    assert re.search(r'<p class="text-label" id="prepare-selftest-confirm" hidden>'
                     r'Confirm each failed check to continue\.</p>', inner)
    # One empty, hidden place under each check row for its own confirmation.
    assert inner.count('<dd class="prepare-check__confirm" data-confirm-slot hidden></dd>') == 3


def test_selftest_step_has_its_buttons_and_only_skip_is_shown_at_first(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    _attrs, inner = _selftest(page)

    buttons = re.findall(r'<button type="button" class="btn btn--(\w+)" id="(prepare-selftest-\w+)"'
                         r'([^>]*)>(.*?)</button>', inner)
    by_id = {ident: (variant, extra, label) for variant, ident, extra, label in buttons}
    assert by_id["prepare-selftest-again"] == ("primary", " hidden", "Run the self-test again")
    assert by_id["prepare-selftest-anyway"] == ("secondary", " hidden", "Continue anyway")
    assert by_id["prepare-selftest-skip"] == ("secondary", "", "Skip")
    assert by_id["prepare-selftest-done"] == ("primary", " hidden", "Done")
    assert by_id["prepare-selftest-continue"] == ("primary", " hidden disabled", "Continue")
    assert by_id["prepare-selftest-back"] == ("ghost", " hidden", "Back")
    assert len(buttons) == 6
    assert inner.count("<input") == 0 and inner.count("<textarea") == 0


def test_selftest_step_collapses_to_a_line_a_script_writes(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    _attrs, inner = _selftest(page)
    assert ('<span class="prepare-step__detail"> \u00b7 <span id="prepare-selftest-summary">'
            '</span></span>') in inner


def test_selftest_step_wording_is_board_neutral_and_makes_no_hardware_claim(rig):
    server, cookie = rig
    for lang in ("en", "fr"):
        _status, _headers, page = _page(server, cookie, lang=lang)
        _attrs, inner = _selftest(page)
        texts = _texts(page)
        said = " ".join([inner] + [texts[key] for key in _SELFTEST_TEXT_KEYS]).lower()
        # The network line may say what was seen; only the battery must not claim a cell.
        for word in ("ee02", "ee04", "13.3", "7.3", "esp32", "xiao", "seeed", "measured",
                     "mesuré", "unchecked", "non vérifié", "battery detected",
                     "battery connected", "connected battery", "batterie détectée",
                     "batterie connectée", "batterie branchée"):
            assert word not in said, (lang, word)
        assert "detected" not in said
    english = _texts(_page(server, cookie)[2])
    assert english["res_display_ok"] == "Answers"
    assert english["res_display_fail"] == "Does not answer"
    assert english["verdict_voltage_plausible"] == "voltage plausible"
    french = _texts(_page(server, cookie, lang="fr")[2])
    assert french["verdict_voltage_plausible"] == "tension plausible"
    assert french["res_display_ok"] == "R\u00e9pond" and french["res_display_fail"] == "Ne r\u00e9pond pas"


def test_selftest_step_the_display_has_only_two_outcomes_and_three_reasons(rig):
    server, cookie = rig
    texts = _texts(_page(server, cookie)[2])

    assert {key for key in texts if key.startswith("res_display_")} == {
        "res_display_ok", "res_display_fail", "res_display_init", "res_display_timeout",
        "res_display_busy"}
    for key in ("res_display_init", "res_display_timeout", "res_display_busy"):
        assert texts[key].startswith(texts["res_display_fail"]), key


def test_selftest_step_the_script_gets_every_word_it_shows_in_both_languages(rig):
    server, cookie = rig
    english = _texts(_page(server, cookie)[2])
    french = _texts(_page(server, cookie, lang="fr")[2])

    for key in _SELFTEST_TEXT_KEYS:
        assert english[key].strip() and french[key].strip(), key
    assert english["ck_ok"] == "Passed" and english["ck_fail"] == "Failed"
    assert english["ck_none"] == "No result"
    assert french["ck_ok"] == "R\u00e9ussi" and french["ck_none"] == "Pas de r\u00e9sultat"
    # Words that are the same in both languages: names of the checks that are the same word.
    differing = [key for key in _SELFTEST_TEXT_KEYS
                 if english[key] == french[key] and key not in {"check_network"}]
    assert differing == []
    assert english["selftest_confirm_btn"] % "Battery" == "Confirm: Battery"


def test_selftest_step_the_no_result_wording_is_true_for_every_cause(rig):
    server, cookie = rig
    for lang in ("en", "fr"):
        text = _texts(_page(server, cookie, lang=lang)[2])["selftest_not_reported"].lower()
        # A restart, a board that is not fully connected and a release that does not report
        # are all said; no single cause is stated as the fact.
        if lang == "en":
            for part in ("no self-test result", "restarted", "fully connected", "may"):
                assert part in text, part
        else:
            for part in ("aucun r\u00e9sultat", "red\u00e9marr\u00e9", "peut-\u00eatre"):
                assert part in text, part
        assert "does not report a self-test, so there is nothing" not in text


def test_selftest_step_is_listed_in_the_no_script_notice_in_both_languages(rig):
    server, cookie = rig
    for lang, title in (("en", "Self-test"), ("fr", "Autotest")):
        page = _page(server, cookie, lang=lang)[2]
        notice = re.search(r"<noscript>(.*?)</noscript>", page, re.S).group(1)
        listing = re.findall(r"<li><strong>(.*?)</strong> (.*?)</li>", notice)
        assert len(listing) == 5 and listing[3][0] == title
        assert listing[3][1].strip()


def test_selftest_step_every_new_string_has_a_french_value_that_is_not_the_english(rig):
    own = [key for key in prepare_page.i18n.REGISTRY if key.startswith("admin_prepare.")]
    new = [key for key in own if "selftest" in key or ".res_" in key or ".ck_" in key
           or ".verdict_" in key or ".check_" in key]
    assert len(new) >= 30
    for key in new:
        assert french.MESSAGES.get(key), key
        assert french.MESSAGES[key] != prepare_page.i18n.REGISTRY[key], key


def test_selftest_step_the_markup_is_static_nothing_from_the_frame_is_in_it(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    _attrs, inner = _selftest(page)

    assert "SKYPANE-SELFTEST" not in page
    assert not re.search(r"\d+ ?mV|dBm", inner), "no number is in the markup"
    assert "<script" not in inner and not re.search(r"\son\w+=", inner)

# ---- the calibration step ----------------------------------------------------

_CALIBRATION_IDS = ("save", "again", "skip", "status", "later", "notice", "summary", "fields")


def test_calibration_step_is_the_fifth_step_above_the_finished_panel_and_not_yet_reached(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    attrs, inner = _calibration(page)
    assert page.count('data-prepare-step="calibration"') == 1
    assert attrs.strip() == 'data-reached="false" data-step-state="later"'
    assert "data-calibration-state" not in page
    assert re.search(r'prepare-step__number">5<', inner)
    for name in _CALIBRATION_IDS:
        assert 'id="prepare-calibration-%s"' % name in inner, name
    assert "<form" not in inner


def test_calibration_step_has_four_empty_number_fields_and_no_frame_address(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    _attrs, inner = _calibration(page)
    fields = re.findall(r'<input[^>]*type="number"[^>]*>', inner)
    assert [re.search(r'name="(\w+)"', tag).group(1) for tag in fields] == [
        "left", "top", "right", "bottom"]
    for tag in fields:
        assert 'value=""' in tag
        assert 'min="0"' in tag and 'max="200"' in tag
    # The only other input is the photo chooser: it has no name, so no form can post a photo.
    (chooser,) = re.findall(r'<input[^>]*type="file"[^>]*>', inner)
    assert "name=" not in chooser and 'accept="image/jpeg,image/png"' in chooser
    assert len(re.findall(r"<input[^>]*>", inner)) == 5
    assert inner.index('id="prepare-calibration-fields"') < inner.index("data-calibration-photo")
    assert not re.search(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", page, re.I)


def test_calibration_step_is_listed_in_the_no_script_notice_in_both_languages(rig):
    server, cookie = rig
    for lang, title in (("en", "Screen calibration"), ("fr", "Calibrage de l\u2019\u00e9cran")):
        page = _page(server, cookie, lang=lang)[2]
        notice = re.search(r"<noscript>(.*?)</noscript>", page, re.S).group(1)
        listing = re.findall(r"<li><strong>(.*?)</strong> (.*?)</li>", notice)
        assert [name for name, _text in listing][3:] == [
            "Self-test" if lang == "en" else "Autotest", title]
        assert listing[4][1].strip()


def test_calibration_step_the_script_gets_its_words_and_routes_in_both_languages(rig):
    server, cookie = rig
    english = _texts(_page(server, cookie)[2])
    french = _texts(_page(server, cookie, lang="fr")[2])

    own = {key for key in english if key.startswith("calibration_")}
    assert {"calibration_waiting", "calibration_saved", "calibration_skipped",
            "calibration_not_needed", "calibration_unavailable", "calibration_left"} <= own
    assert own == {key for key in french if key.startswith("calibration_")}
    for key in own:
        assert english[key].strip() and french[key].strip(), key
    assert english["calibration_skipped"] != french["calibration_skipped"]


# ---- the device address ------------------------------------------------------

_BAD_ADDRESSES = [
    None, "", "http://devices.example.test", "https://" + "a" * 120,
    "https://a,b.example.test", '"https://a.example.test', "devices.example.test",
    "https://a b.example.test",
]


@pytest.mark.parametrize("value", _BAD_ADDRESSES)
def test_address_state_unset_or_invalid_shows_an_error_and_disables_the_flow(
        rig, monkeypatch, value):
    server, cookie = rig
    if value is None:
        monkeypatch.delenv(console_prepare.DEVICE_BASE_URL_ENV)
    else:
        monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, value)
    status, _headers, page = _page(server, cookie)

    assert status == 200
    alert = re.search(r'<div class="pair-alert" id="prepare-address-error"[^>]*>(.*?)</div></div>',
                      page, re.S).group(1)
    assert "The device address is not set" in alert
    assert "SKYPANE_DEVICE_BASE_URL" in alert
    # Every flashing control is off and the script that could enable one is not loaded.
    assert re.search(r'id="prepare-connect"[^>]*disabled', page)
    assert re.search(r'id="prepare-go"[^>]*disabled', page)
    assert re.search(r'<select id="prepare-type"[^>]*disabled', page)
    assert re.search(r'<select id="prepare-release"[^>]*disabled', page)
    assert "/static/frame-prep-boot.js" not in page
    # There is no way to type an address.
    assert [re.search(r'name="(\w+)"', tag).group(1) for tag in _inputs(page)] == []
    if value:
        assert html.escape(value) not in page and value not in page


def test_address_state_unset_is_reported_in_french(rig, monkeypatch):
    server, cookie = rig
    monkeypatch.delenv(console_prepare.DEVICE_BASE_URL_ENV)
    _status, _headers, page = _page(server, cookie, lang="fr")
    assert "L’adresse des cadres n’est pas définie" in page
    assert "The device address is not set" not in page


def test_address_state_a_valid_address_is_never_rendered_or_confirmed(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    assert "prepare-address-error" not in page
    assert API_BASE not in page and "devices.example.test" not in page
    assert "/static/frame-prep-boot.js" in page
    assert [re.search(r'name="(\w+)"', tag).group(1) for tag in _inputs(page)] == []
    # The script's config names routes and wording only, never the address.
    attribute = html.unescape(re.search(r'data-prepare="([^"]*)"', page).group(1))
    assert "devices.example.test" not in attribute


def test_address_state_the_public_host_setting_is_not_a_device_address(rig, monkeypatch):
    server, cookie = rig
    monkeypatch.delenv(console_prepare.DEVICE_BASE_URL_ENV)
    monkeypatch.setenv("SKYPANE_PUBLIC_HOST", "https://public.example.test")
    _status, _headers, page = _page(server, cookie)
    assert "prepare-address-error" in page
    assert "public.example.test" not in page


def test_address_state_a_setting_changed_between_requests_is_read_again(rig, monkeypatch):
    server, cookie = rig
    assert "prepare-address-error" not in _page(server, cookie)[2]
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, "http://not-https.example.test")
    assert "prepare-address-error" in _page(server, cookie)[2]


# ---- the battery pack --------------------------------------------------------


def test_pack_identity_each_type_states_the_pack_that_is_recorded(
        rig, monkeypatch, tmp_path):
    server, cookie = rig
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    built.publish_with_frame_set(server.state_dir, TAG, SECOND, tmp_path / "second")
    _status, _headers, page = _page(server, cookie)

    options = {
        key: (mah, text) for key, _name, mah, text in re.findall(
            r'<option value="([^"]+)" data-name="([^"]*)" data-short="[^"]*" '
            r'data-pack-mah="(\d*)">([^<]*)</option>',
            page)}
    assert options[LIVE] == (
        str(hardware.REGISTRY[LIVE].pack.nominal_mah),
        "XIAO ePaper EE02 13.3in Spectra 6 – 10,000 mAh battery pack")
    assert options[SECOND] == (
        str(hardware.REGISTRY[SECOND].pack.nominal_mah),
        "Seeed EE04 7.3in Spectra 6 (800x480) – 3,000 mAh battery pack")


def test_pack_identity_the_page_carries_no_sentence_about_the_recorded_pack(rig):
    server, cookie = rig
    for lang, sentence in (
            ("en", "Each type shows the battery pack that is recorded with the frame."),
            ("fr", "Chaque type indique la batterie qui est enregistrée avec le cadre.")):
        _status, _headers, page = _page(server, cookie, lang=lang)
        assert "that is recorded with the frame" not in page
        assert sentence not in page
        assert "enregistrée avec le cadre" not in page
    assert "admin_prepare.pack_hint" not in prepare_page.i18n.REGISTRY
    assert "admin_prepare.pack_hint" not in french.MESSAGES
    # The option text still names the pack.
    assert "mAh battery pack</option>" in _page(server, cookie)[2]


def test_pack_identity_capacity_is_written_for_the_language(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie, lang="fr")
    assert "batterie de 10%s000 mAh" % NARROW_NBSP in page
    assert "battery pack" not in page


def test_pack_identity_the_page_has_no_battery_note_field(rig):
    server, cookie = rig
    for lang in ("en", "fr"):
        _status, _headers, page = _page(server, cookie, lang=lang)
        assert _inputs(page) == []
        assert 'name="note"' not in page and "prepare-note" not in page
        assert "prepare-done-note" not in page
    english = _page(server, cookie)[2]
    assert "Battery pack note" not in english
    assert "Only if this frame" not in english
    assert "Note sur la batterie" not in _page(server, cookie, lang="fr")[2]


def test_pack_identity_the_page_types_nothing_by_default(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    assert "value=" not in "".join(_inputs(page))
    assert "<textarea" not in page


# ---- no list of prepared frames ----------------------------------------------

_LIST_TEXTS = {
    "en": ("Recently prepared frames", "No frame has been prepared yet.", "prepare-recent"),
    "fr": ("Cadres préparés récemment", "Aucun cadre n’a encore été préparé.", "prepare-recent"),
}


def test_no_list_the_page_shows_no_prepared_frames_in_either_language(rig):
    server, cookie = rig
    label_id = _prepare_frame(server.state_dir, _mac(1))
    for lang, texts in _LIST_TEXTS.items():
        _status, _headers, page = _page(server, cookie, lang=lang)
        for text in texts:
            assert text not in page, (lang, text)
        assert label_id not in page
        assert 'href="%s' % prepare_label.LABEL_PREFIX not in page
        assert len(_steps(page)) == 5


def test_no_list_the_empty_fleet_page_has_no_empty_state_either(rig):
    server, cookie = rig
    for lang, texts in _LIST_TEXTS.items():
        _status, _headers, page = _page(server, cookie, lang=lang)
        assert all(text not in page for text in texts), lang


def test_no_list_the_page_without_a_release_only_says_so(
        app_server_in_process, monkeypatch):
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    label_id = _prepare_frame(server.state_dir, _mac(1))
    _status, _headers, page = _page(server, fx.admin_cookie(server.state_dir))
    assert "No release can be flashed yet." in page
    assert _steps(page) == []
    assert label_id not in page
    assert "Recently prepared frames" not in page
    assert "/static/frame-prep-boot.js" not in page


def test_no_list_the_label_page_of_a_prepared_frame_still_opens(rig):
    server, cookie = rig
    label_id = _prepare_frame(server.state_dir, _mac(1))
    status, _headers, page = _page(server, cookie, path=prepare_label.LABEL_PREFIX + label_id)
    assert status == 200
    assert label_id in page


def test_render_escapes_every_value(monkeypatch):
    hostile = '"><script>alert(1)</script>'
    view = prepare_page.PrepareView(
        releases={hostile: [{"version": hostile}]}, labels={hostile: hostile},
        packs={hostile: 1}, urls={}, address_set=True)
    page = prepare_page.render(view)
    assert "<script" not in page and "alert(1)</script>" not in page
    assert page.count("&lt;script&gt;") >= 4


# ---- the regions the script fills -------------------------------------------


def test_regions_present_hidden_until_the_script_needs_them(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    assert re.search(r'<div class="prepare-facts__row" id="prepare-address-row" hidden>', page)
    assert '<output id="prepare-address"' in page
    assert re.search(r'<div class="pair-alert" id="prepare-alert" role="alert" hidden></div>', page)
    assert re.search(r'<p class="text-label" id="prepare-status" role="status" '
                     r'aria-live="polite"></p>', page)
    assert 'id="prepare-log"' in page
    done = re.search(r'<section class="prepare-done" id="prepare-done"[^>]*hidden>(.*?)</section>',
                     page, re.S).group(1)
    assert re.search(r'<a class="btn btn--primary" href="#" id="prepare-label-link" '
                     r'target="_blank" rel="noopener" hidden>Print the label</a>', done)
    assert re.search(r'<button type="button" class="btn btn--secondary" id="prepare-another">'
                     r'Prepare the next frame</button>', done)
    assert re.search(r'<a class="btn btn--secondary" href="/fleet" id="prepare-open-in-fleet">'
                     r'Open in Fleet</a>', done)
    assert re.search(r'<h2 class="pair-step__title" id="prepare-done-title">Frame ready</h2>', done)
    assert re.search(r'<details class="prepare-details" id="prepare-details" hidden><summary>'
                     r'Details for support</summary>', page)
    assert 'id="prepare-contact" data-contact="waiting">Waiting<' in done
    assert '<i class="dot dot--warn" id="prepare-contact-dot" aria-hidden="true"></i>' in done
    assert re.search(r'<div class="prepare-facts__row" id="prepare-done-pack-row" hidden>'
                     r'<dt>Battery</dt>', done)
    assert "text-hint" not in done
    assert "no network yet" not in done and "prepare-contact-hint" not in done
    assert 'id="prepare-done-pack"' in done and 'id="prepare-done-note"' not in done


def test_regions_present_the_page_has_no_address_network_or_confirmation_input(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    assert [re.search(r'name="(\w+)"', tag).group(1) for tag in _inputs(page)] == []
    # The self-test names the Wi-Fi it checks, as a word in its step, its listing in the
    # no-script notice and the script's wording; the rest of the page never does.
    lowered = _without_selftest_words(page).lower()
    for word in ("ssid", "password", "passphrase", "wifi", "wi-fi", "type the address",
                 "type it back", "confirm the address"):
        assert word not in lowered
    lowered = page.lower()
    flow = lowered[lowered.index('id="prepare"'):lowered.index("</main>")]
    assert "<textarea" not in flow and "<form" not in flow


def test_regions_present_carries_no_inline_script_and_the_script_gets_data_attributes(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    assert all(' src="' in tag for tag in re.findall(r"<script[^>]*>", page))
    config = html.unescape(re.search(r'data-prepare="([^"]*)"', page).group(1))
    assert console_prepare.MANIFEST_PATH in config
    assert prepare_page.LABEL_ROUTE_PREFIX in config
    assert prepare_page.STATUS_ROUTE_PREFIX in config


def test_regions_present_carry_no_secret_mac_or_hash(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    for text in (fx.MAC_LIVE, fx.MAC_OWNED, fx.MAC_PENDING, fx.SECRET_HASH):
        assert text not in page


def test_picker_block_depends_on_its_arguments_only():
    releases = {LIVE: [{"version": TAG}, {"version": "fw-v1.2.1"}]}
    block = prepare_page.picker_html(
        releases, {LIVE: "A frame"}, {LIVE: 4200})
    assert block.count("<select") == 2 and block.count("<option") == 3
    assert 'data-pack-mah="4200"' in block and "4,200 mAh battery pack" in block
    assert " disabled" not in block
    assert block.count(" disabled>") == 0
    off = prepare_page.picker_html(releases, {LIVE: "A frame"}, {LIVE: 4200}, disabled=True)
    assert off.count("<select id=") == off.count(' disabled>') == 2
    assert "No release can be flashed yet." in prepare_page.picker_html({LIVE: []}, {}, {})
    # A type with no pack on record is listed by its name alone.
    bare = prepare_page.picker_html(releases, {LIVE: "A frame"}, {})
    assert ">A frame</option>" in bare and "mAh" not in bare


def test_label_and_status_prefixes_match_the_routes():
    assert prepare_page.LABEL_ROUTE_PREFIX == prepare_label.LABEL_PREFIX
    assert prepare_page.STATUS_ROUTE_PREFIX == console_prepare.STATUS_PREFIX


# ---- strings and caching -----------------------------------------------------

# Words of a frame write that are spelled the same in French.
_SAME_IN_FRENCH = frozenset({
    "admin_prepare.region_app", "admin_prepare.region_secret", "admin_prepare.step_check",
    "admin_prepare.summary_type", "admin_prepare.summary_type_profile"})


def test_strings_every_string_of_the_page_has_a_french_value(rig):
    server, cookie = rig
    english = _page(server, cookie)[2]
    french_page = _page(server, cookie, lang="fr")[2]
    own = [key for key in prepare_page.i18n.REGISTRY if key.startswith("admin_prepare.")]
    assert own
    for key in own:
        assert french.MESSAGES.get(key), key
        if key not in _SAME_IN_FRENCH:
            assert french.MESSAGES[key] != prepare_page.i18n.REGISTRY[key], key
    assert ">Connection<" in english and ">Branchement<" in french_page
    for text in ("First contact", "Print the label",
                 "Details for support", "Prepare the next frame"):
        assert text in english and text not in french_page, text
    assert ">Continue</button>" in english and ">Continue</button>" not in french_page


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_strings_a_failed_frame_offers_try_again_and_no_start_over(rig, lang):
    server, cookie = rig
    page = _page(server, cookie, lang=lang)[2]

    assert 'id="prepare-retry"' in page
    assert "prepare-start-over" not in page
    for words in ("Start over", "start over", "Recommencer", "Recommencez"):
        assert words not in page, words


def test_strings_the_page_is_never_cached(rig):
    server, cookie = rig
    _status, headers, _page_html = _page(server, cookie)
    assert "no-store" in headers["Cache-Control"]


# ---- the entry from the Fleet page ------------------------------------------


def test_entry_link_an_administrator_finds_the_flow_from_the_fleet_page(rig):
    server, cookie = rig
    status, _headers, page = _page(server, cookie, "/fleet")
    assert status == 200
    title = re.search(r'<div class="fleet-list__title">.*?</div>', page, re.S).group(0)
    # Prepare a frame is the list header's one primary button, beside the title.
    assert re.search(r'<a class="fleet-prepare-button" href="/fleet/prepare">.*?'
                     r'<span>Prepare a frame</span></a>', title, re.S)
    assert page.count('class="fleet-prepare-button"') == 1
    french_fleet = _page(server, cookie, "/fleet", lang="fr")[2]
    assert "<span>Préparer un cadre</span>" in french_fleet


def test_entry_link_an_administrator_no_longer_has_add_a_frame_in_the_fleet_header(rig):
    server, cookie = rig
    for lang, word in (("en", "Add a frame"), ("fr", "Ajouter un cadre")):
        page = _page(server, cookie, "/fleet", lang=lang)[2]
        head = re.search(r'<div class="fleet-list__head">.*?<div class="fleet-list__body">',
                         page, re.S).group(0)
        assert "fleet-add-button" not in page and word not in head
        assert 'href="/pair-frame"' not in head


@pytest.mark.parametrize("email", [fx.OWNER_EMAIL, fx.USER_EMAIL])
def test_entry_link_a_person_who_is_not_an_administrator_finds_no_pairing_or_prepare(rig, email):
    server, _cookie = rig
    cookie = fx.user_cookie(server.state_dir, email)
    status, _headers, page = http_request(server.url("/account"), cookie=cookie)
    body = page.decode("utf-8")
    assert status == 200
    # Pairing by code is the administrator's tool: nobody else gets its link.
    assert 'href="/pair-frame"' not in body
    assert "fleet-prepare-button" not in body and "/fleet/prepare" not in body
    assert "Prepare a frame" not in body


@pytest.mark.parametrize("email", [fx.OWNER_EMAIL, fx.USER_EMAIL])
def test_entry_link_is_shown_to_administrators_only(rig, email):
    server, _cookie = rig
    cookie = fx.user_cookie(server.state_dir, email)
    for path in ("/fleet", PAGE):
        status, _headers, page = http_request(server.url(path), cookie=cookie)
        body = page.decode("utf-8")
        assert "/fleet/prepare" not in body, path
        assert "Prepare a frame" not in body, path
        if path == PAGE:
            assert status == 404


def test_entry_link_an_anonymous_visitor_is_sent_to_sign_in(rig):
    server, _cookie = rig
    status, headers, _body = http_request(server.url(PAGE))
    assert status == 303 and "/fleet/prepare" not in headers.get("Location", "").split("next=")[0]


# ---- the page's own response policy -----------------------------------------


def test_policy_pair_names_serial_beside_geolocation_with_the_default_policy(rig):
    server, cookie = rig
    status, headers, _page_html = _page(server, cookie)
    assert status == 200
    assert headers["Permissions-Policy"] == "geolocation=(), serial=(self)"
    assert headers["Content-Security-Policy"] == page_policy.CONTENT_SECURITY_POLICY
    assert page_policy.PREPARE_PAGE_POLICY.content_security_policy == (
        page_policy.DEFAULT_PAGE_POLICY.content_security_policy)


def test_policy_pair_is_sent_whether_or_not_the_flow_can_run(rig, monkeypatch):
    server, cookie = rig
    monkeypatch.delenv(console_prepare.DEVICE_BASE_URL_ENV)
    _status, headers, _page_html = _page(server, cookie)
    assert headers["Permissions-Policy"] == "geolocation=(), serial=(self)"


def test_policy_pair_the_label_and_the_fleet_pages_keep_the_default(rig):
    server, cookie = rig
    label_id = _prepare_frame(server.state_dir, _mac(1))
    for path in ("/fleet", prepare_label.LABEL_PREFIX + label_id, console_prepare.MANIFEST_PATH):
        _status, headers, _body = _page(server, cookie, path)
        assert headers["Permissions-Policy"] == page_policy.PERMISSIONS_POLICY, path


# ---- the frame's profile -----------------------------------------------------

_PROFILE_TEXTS = {
    "en": ("Profile", "Choose…", ["Photo", "Plane", "Both – early testers only"],
           ["Photo", "Plane", "Both"],
           "Choose the hardware type, the release to write and the frame's profile."),
    "fr": ("Profil", "Choisir…", ["Photo", "Avion", "Les deux – premiers testeurs uniquement"],
           ["Photo", "Avion", "Les deux"],
           "Choisissez le type de matériel, la version à écrire et le profil du cadre."),
}


def _type_step(page):
    return next(inner for name, _attrs, inner in _steps(page) if name == "type")


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_profile_step_one_asks_for_the_profile_with_no_choice_made(rig, lang):
    server, cookie = rig
    page = _page(server, cookie, lang=lang)[2]
    label, placeholder, options, shorts, help_text = _PROFILE_TEXTS[lang]
    assert page.count('id="prepare-profile"') == 1
    step = parse_html(_type_step(page))
    select = step.select_one("select#prepare-profile")
    assert select.attrs["name"] == "profile"
    assert "required" in select.attrs and "disabled" not in select.attrs
    assert step.select_one('label[for="prepare-profile"]').text() == label
    found = select.select("option")
    assert [o.attrs["value"] for o in found] == ["", "photo", "plane", "both"]
    assert [o.text() for o in found] == [placeholder] + options
    assert [o.attrs.get("data-short") for o in found[1:]] == shorts
    assert "selected" in found[0].attrs and "disabled" in found[0].attrs
    assert not any("selected" in o.attrs for o in found[1:])
    assert step.select("p.text-label")[0].text() == help_text
    # Hardware type, then release, then profile, then Continue.
    markup = _type_step(page)
    positions = [markup.index('id="%s"' % name) for name in (
        "prepare-type", "prepare-release", "prepare-profile", "prepare-continue")]
    assert positions == sorted(positions)
    noscript = parse_html(page[page.index("<noscript>"):]).select("ol.prepare-noscript-steps li")
    assert help_text in noscript[0].text()


def test_profile_the_choice_is_off_with_the_pickers_when_the_address_is_missing(
        rig, monkeypatch):
    server, cookie = rig
    monkeypatch.delenv(console_prepare.DEVICE_BASE_URL_ENV)
    step = parse_html(_type_step(_page(server, cookie)[2]))
    assert "disabled" in step.select_one("#prepare-type").attrs
    assert "disabled" in step.select_one("#prepare-profile").attrs


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_profile_the_script_has_the_profile_line_and_refusal_wording(rig, lang):
    server, cookie = rig
    page = _page(server, cookie, lang=lang)[2]
    config = json.loads(html.unescape(re.search(r'data-prepare="([^"]*)"', page).group(1)))
    expected = {
        "en": ("%s, %s, version %s", "Choose the frame's profile, then try again."),
        "fr": ("%s, %s, version %s", "Choisissez le profil du cadre, puis réessayez."),
    }[lang]
    assert (config["texts"]["summary_type_profile"], config["texts"]["profile_refused"]) == expected
