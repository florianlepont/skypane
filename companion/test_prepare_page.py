# SPDX-License-Identifier: AGPL-3.0-only
"""The server-rendered half of the Prepare a frame page: the three steps, the
states a person meets without JavaScript, the missing-device-address error,
the battery pack each hardware type records, the regions the page script
fills, the absence of any list of prepared frames, the entry from the Fleet page and the
page's own response policy. Everything is asserted on the served page over
HTTP; the browser flow itself is in companion/browser."""
import html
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


def _inputs(page):
    """The `<input>` elements of the page's main column that are not hidden."""
    main = page[page.index('<main'):]
    return [tag for tag in re.findall(r"<input[^>]*>", main) if 'type="hidden"' not in tag]


def _prepare_frame(state_dir, mac, hardware_type=LIVE, now=1_700_000_000):
    conn = fleet_db.connect(state_dir)
    try:
        return fleet_ops.prepare_commit(
            conn, state_dir, mac, hardware_type, TAG, SECRET_HASH, fx.ACTOR, now=now).label_id
    finally:
        conn.close()


def _mac(index):
    return "02:00:00:00:%02x:%02x" % (index // 256, index % 256)


# ---- the three steps ---------------------------------------------------------


def test_steps_present_in_order_and_the_first_is_the_active_one(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    steps = _steps(page)
    assert [name for name, _a, _i in steps] == ["type", "port", "check"]
    assert _headings(page) == ["Hardware type and release", "Plug in the frame", "Check and prepare"]
    assert '<ol class="pair-steps">' in page
    # Each step has a numbered badge; one attribute marks the step in progress and
    # the others are not yet reached and not shown.
    assert [re.search(r'prepare-step__number">(\d)<', inner).group(1)
            for _n, _a, inner in steps] == ["1", "2", "3"]
    assert page.count('aria-current="step"') == 1
    reached = {name: ('aria-current="step"' in attrs, 'data-reached="true"' in attrs)
               for name, attrs, _inner in steps}
    assert reached == {"type": (True, True), "port": (False, False), "check": (False, False)}
    assert [re.search(r'data-step-state="(\w+)"', attrs).group(1)
            for _n, attrs, _i in steps] == ["current", "later", "later"]
    assert 'data-reached="false"' in steps[1][1] and 'data-reached="false"' in steps[2][1]


def test_steps_present_a_finished_step_has_a_line_to_collapse_to(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    first, second, third = (inner for _n, _a, inner in _steps(page))

    assert re.search(r'<p class="prepare-step__done"><span id="prepare-summary-type"></span></p>',
                     first)
    assert '<p class="prepare-step__done">Frame connected</p>' in second
    assert '<p class="prepare-step__done"></p>' in third


def test_steps_present_step_one_ends_with_a_primary_continue_button(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)
    first, second, third = (inner for _n, _a, inner in _steps(page))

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
    first, second, third = (inner for _n, _a, inner in _steps(page))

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
        "Type de mat\u00e9riel et version", "Branchez le cadre", "V\u00e9rifiez et pr\u00e9parez"]
    assert "Pr\u00e9parer ce cadre" in page and "Connecter le cadre" in page
    assert "Continuer" in page and "R\u00e9essayer" in page and "Puce" in page
    assert "Hardware type and release" not in page and "Prepare this frame" not in page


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
    # The picker and the three steps are in the markup, the controls are off.
    assert len(_steps(page)) == 3
    # The steps are also listed as text inside the notice, with what each asks.
    listing = re.findall(r"<li><strong>(.*?)</strong> (.*?)</li>", notice)
    assert [title for title, _text in listing] == [
        "Hardware type and release", "Plug in the frame", "Check and prepare"]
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
    assert "<strong>Branchez le cadre</strong>" in notice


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
            r'<option value="([^"]+)" data-name="([^"]*)" data-pack-mah="(\d*)">([^<]*)</option>',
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
        assert len(_steps(page)) == 3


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
    assert re.search(r'<a class="btn btn--secondary" href="/fleet">Back to the fleet</a>', done)
    assert re.search(r'<h2 class="pair-step__title" id="prepare-done-title">Frame ready</h2>', done)
    assert re.search(r'<details class="prepare-details" id="prepare-details" hidden><summary>'
                     r'Details for support</summary>', page)
    assert 'id="prepare-contact" data-contact="waiting">Not yet<' in done
    assert "no network yet" not in done and "prepare-contact-hint" not in done
    assert 'id="prepare-done-pack"' in done and 'id="prepare-done-note"' not in done


@pytest.mark.parametrize("lang,words", [
    ("en", "At its first wake, the frame shows a QR code: its Wi-Fi is set from a phone."),
    ("fr", "Au premier réveil, le cadre affiche un QR code\u00a0: son Wi-Fi se règle depuis "
           "un téléphone."),
])
def test_the_phone_setup_hint_waits_hidden_under_the_first_contact_line(rig, lang, words):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie, lang=lang)
    done = re.search(r'<section class="prepare-done" id="prepare-done"[^>]*hidden>(.*?)</section>',
                     page, re.S).group(1)
    hint = '<p class="text-hint prepare-phone-setup" id="prepare-phone-setup" hidden>%s</p>' % words
    assert hint in done
    assert done.index('id="prepare-contact"') < done.index(hint)


def test_regions_present_the_page_has_no_address_network_or_confirmation_input(rig):
    server, cookie = rig
    _status, _headers, page = _page(server, cookie)

    assert [re.search(r'name="(\w+)"', tag).group(1) for tag in _inputs(page)] == []
    # The one mention of Wi-Fi is the hint that the network is set from a phone.
    lowered = re.sub(r'<p class="text-hint prepare-phone-setup"[^>]*>[^<]*</p>', "", page).lower()
    for word in ("ssid", "password", "passphrase", "wifi", "wi-fi", "type the address",
                 "type it back", "confirm the address"):
        assert word not in lowered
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
_SAME_IN_FRENCH = frozenset({"admin_prepare.region_app", "admin_prepare.region_secret"})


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
    assert "Plug in the frame" in english and "Branchez le cadre" in french_page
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
def test_entry_link_a_person_who_is_not_an_administrator_still_finds_add_a_frame(rig, email):
    server, _cookie = rig
    cookie = fx.user_cookie(server.state_dir, email)
    status, _headers, page = http_request(server.url("/account"), cookie=cookie)
    body = page.decode("utf-8")
    assert status == 200
    # An owner's frame list ends with Add a frame; a person with no frame yet gets Add your frame.
    assert re.search(r'href="/pair-frame"[^>]*>', body)
    assert re.search(r"Add (a|your) frame", body)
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
