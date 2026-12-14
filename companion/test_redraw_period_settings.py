# SPDX-License-Identifier: AGPL-3.0-only
"""The redraw period on the Device settings page: the list of named choices
inside the wake-interval card, saving and clearing it, the access rule and the
wording in both languages. Every assertion reads the served page or the
frame's saved files, never the source text.
"""
import os

import pytest

from companion import access, prefs, user_view
from companion.pages import config_page
import fleet_console_support as fx
from companion_app_server import (
    get, http_request, login, session_cookie_for_state_dir, with_csrf)
from companion_markup import parse_html
from skypane_default_frame import frame_dir as default_frame_dir
from server import device_config, device_dirs, fleet_db, hardware

FIELD = "redraw_interval_s"
SELECT = "redraw-period"
DEVICE_PAGE = "/fleet?frame=%s&tab=settings"
ENGLISH_CHOICES = ["15 min", "30 min", "1 h", "2 h", "3 h", "6 h", "12 h"]
FRENCH_CHOICES = [
    "15 min", "30 min", "1 h", "2 h", "3 h",
    "6 h", "12 h"]
CHOICE_VALUES = ["900", "1800", "3600", "7200", "10800", "21600", "43200"]


def _render_device(cfg, lang="en", errors=None, submitted=None):
    ctx = {"device_config": cfg, "wake_interval_env_default": 300}
    prefs.set_request_prefs(lang=lang)
    try:
        return config_page.render(
            ctx, scope=config_page.SCOPE_DEVICE, errors=errors, submitted=submitted)
    finally:
        prefs.set_request_prefs(lang="en")


def _redraw_list(markup):
    """The markup of the image refresh list alone."""
    start = markup.index('<select id="%s"' % SELECT)
    return markup[start:markup.index("</select>", start)]


def _plain(text):
    """`text` with each no-break space written as a plain space, the way
    the markup parser reports text."""
    return text.replace("\u00a0", " ")


def _control(markup):
    doc = parse_html(markup)
    select = doc.find("select", attrs={"id": SELECT})
    options = select.find_all("option")
    return doc, select, options


def _selected_value(options):
    chosen = [o.attrs["value"] for o in options if "selected" in o.attrs]
    assert len(chosen) == 1, chosen
    return chosen[0]


def _post(server, cookie, form, path="/settings"):
    return http_request(
        server.url(path), method="POST", cookie=cookie,
        data=with_csrf(cookie, form))


def _config_bytes(state_dir):
    """The frame's saved settings file, `None` while the frame has none."""
    path = os.path.join(state_dir, "device_config.json")
    if not os.path.exists(path):
        return None
    with open(path, "rb") as handle:
        return handle.read()


def _device_form(**extra):
    form = {"scope": "device", "return_to": "/device", "wake_interval_s": "600"}
    form.update(extra)
    return form


@pytest.mark.parametrize("lang,labels", [("en", ENGLISH_CHOICES), ("fr", FRENCH_CHOICES)])
def test_the_control_lists_the_named_choices_with_15_minutes_selected_by_default(lang, labels):
    _doc, select, options = _control(_render_device({}, lang=lang))
    assert select.attrs["name"] == FIELD
    assert [o.text() for o in options] == [_plain(label) for label in labels]
    assert [o.attrs["value"] for o in options] == CHOICE_VALUES
    assert _selected_value(options) == "900"


def test_the_control_has_no_off_choice_in_either_language():
    for lang in ("en", "fr"):
        _doc, _select, options = _control(_render_device({}, lang=lang))
        assert "off" not in [o.attrs["value"] for o in options]
        assert not {"Off", "Désactivé"} & {o.text() for o in options}


def test_the_control_sits_in_its_own_image_refresh_tile_and_has_a_label():
    doc, select, _options = _control(_render_device({}))
    wake_card, image_card = doc.find_all("div", cls="fleet-tile--control")[:2]
    assert select in image_card.find_all("select")
    # The wake tile's only list is the phone's list of intervals, which posts nothing.
    assert [s.attrs.get("class") for s in wake_card.find_all("select")] == ["fleet-minutes-menu"]
    label = doc.find("label", attrs={"for": SELECT})
    assert label in image_card.find_all("label")
    assert label.text() == "Image refresh"


@pytest.mark.parametrize("seconds", [900, 1800, 3600, 7200, 10800, 21600, 43200])
def test_a_saved_period_is_the_selected_choice(seconds):
    _doc, _select, options = _control(_render_device({FIELD: seconds}))
    assert _selected_value(options) == str(seconds)


def test_choosing_a_period_saves_it_and_the_served_page_shows_it(make_app_server):
    server = make_app_server()
    cookie = login(server)
    status, _headers, _ = _post(server, cookie, _device_form(**{FIELD: "7200"}))
    assert status == 303
    assert device_config.load_device_config(server.frame_dir)[FIELD] == 7200
    status, _headers, body = get(server, DEVICE_PAGE % server.frame_id, cookie=cookie)
    assert status == 200
    _doc, _select, options = _control(body.decode("utf-8"))
    assert _selected_value(options) == "7200"


def test_choosing_the_default_removes_the_saved_value(make_app_server):
    def seed(state_dir):
        device_config.save_device_config(default_frame_dir(state_dir), redraw_interval_s=3600)
    server = make_app_server(seed=seed)
    cookie = login(server)
    assert device_config.load_device_config(server.frame_dir)[FIELD] == 3600
    status, _headers, _ = _post(server, cookie, _device_form(**{FIELD: "900"}))
    assert status == 303
    assert device_config.load_device_config(server.frame_dir)[FIELD] is None
    assert FIELD.encode() not in (_config_bytes(server.frame_dir) or b"")
    _doc, _select, options = _control(
        get(server, DEVICE_PAGE % server.frame_id, cookie=cookie)[2].decode("utf-8"))
    assert _selected_value(options) == "900"


def test_a_frame_that_never_chose_a_period_keeps_its_config_bytes(make_app_server):
    def seed(state_dir):
        device_config.save_device_config(default_frame_dir(state_dir), wake_interval_s=600)
    server = make_app_server(seed=seed)
    cookie = login(server)
    before = _config_bytes(server.frame_dir)
    for form in (_device_form(**{FIELD: "900"}), _device_form()):
        status, _headers, _ = _post(server, cookie, form)
        assert status == 303
        assert _config_bytes(server.frame_dir) == before


@pytest.mark.parametrize("seconds", [3600, 43200])
def test_the_form_no_longer_accepts_off(make_app_server, seconds):
    def seed(state_dir):
        device_config.save_device_config(default_frame_dir(state_dir), redraw_interval_s=seconds)
    server = make_app_server(seed=seed)
    cookie = login(server)
    status, _headers, _ = _post(server, cookie, _device_form(**{FIELD: "off"}))
    assert status == 200
    assert device_config.load_device_config(server.frame_dir)[FIELD] == seconds


@pytest.mark.parametrize("bad", ["99", "900.0", "-900", "0", "", "1e3", "<script>alert(1)</script>"])
def test_an_unlisted_value_saves_nothing_and_names_the_field(make_app_server, bad):
    server = make_app_server()
    cookie = login(server)
    before = _config_bytes(server.frame_dir)
    wake_before = device_config.load_device_config(server.frame_dir)["wake_interval_s"]
    status, _headers, body = _post(
        server, cookie, _device_form(wake_interval_s="1200", **{FIELD: bad}))
    assert status == 200
    assert _config_bytes(server.frame_dir) == before
    page = body.decode("utf-8")
    assert "<script>alert(1)</script>" not in page
    doc, select, options = _control(page)
    assert select.attrs.get("aria-invalid") == "true"
    assert doc.find("p", attrs={"id": SELECT + "-error"}).text() == (
        "That is not one of the available choices.")
    assert device_config.load_device_config(server.frame_dir)["wake_interval_s"] == wake_before


def test_a_rejected_period_keeps_the_other_fields_unsaved_too(tmp_path):
    state_dir = str(tmp_path)
    device_config.save_device_config(state_dir, wake_interval_s=600)
    before = _config_bytes(state_dir)
    errors = {}
    flash = config_page.handle_post(
        {"scope": "device", "wake_interval_s": "900", FIELD: "1234"},
        {"state_dir": state_dir}, errors=errors)
    assert flash == config_page.FLASH_SAVE_FAILED
    assert FIELD in errors
    assert _config_bytes(state_dir) == before


def test_the_choice_never_echoes_a_hostile_submission(tmp_path):
    hostile = '"><img src=x onerror=alert(1)>'
    markup = _render_device(
        {}, errors={FIELD: config_page.form_post.ERROR_INVALID_CHOICE},
        submitted={FIELD: hostile})
    assert "onerror" not in markup
    _doc, _select, options = _control(markup)
    assert [o.attrs["value"] for o in options] == CHOICE_VALUES
    assert _selected_value(options) == "900"


# --- the access rule --------------------------------------------------------

def test_the_form_of_a_plain_user_loses_the_redraw_field_an_admin_keeps_it():
    form = {FIELD: "3600", "theme": "white"}
    assert FIELD not in user_view.sanitise_settings_form(form, access.USER)
    assert user_view.sanitise_settings_form(form, access.ADMIN)[FIELD] == "3600"
    assert FIELD in user_view.ADMIN_ONLY_SETTING_FIELDS


def test_the_redraw_field_follows_the_wake_interval_placement(monkeypatch):
    from companion import screens
    monkeypatch.setattr(screens, "WAKE_INTERVAL_PLACEMENT", screens.DISPLAY_ALL)
    cleaned = user_view.sanitise_settings_form({FIELD: "3600"}, access.USER)
    assert cleaned[FIELD] == "3600"


@pytest.fixture
def owned_frame(make_app_server):
    """A server, the plain user who owns a frame on it, that user's session
    and the frame's address prefix and state directory."""
    holder = {}

    def seed(state_dir):
        users = fx.seed_users(state_dir)
        conn = fleet_db.connect(state_dir)
        try:
            device_id = fleet_db.add_device(
                conn, fx.MAC_OWNED, fx.SECRET_HASH, hardware.LEGACY_KEY, users.owner_id,
                name="Kitchen", state_path="auto")
        finally:
            conn.close()
        profile = hardware.get_profile(hardware.LEGACY_KEY)
        device_dirs.provision_device_dir(
            state_dir, device_id, profile.width, profile.height, fill=0x22)
        holder["id"] = device_id

    server = make_app_server(seed=seed)
    cookie = session_cookie_for_state_dir(
        server.state_dir, email=fx.OWNER_EMAIL, role="user")
    frame_dir = os.path.join(server.state_dir, "devices", holder["id"])
    return server, cookie, "/devices/%s" % holder["id"], frame_dir


def test_a_crafted_post_from_a_plain_user_changes_nothing_on_disk(owned_frame):
    server, cookie, prefix, state_dir = owned_frame
    for form in (
            {FIELD: "3600", "theme": "white"},
            {FIELD: "3600", "scope": "device", "wake_interval_s": "1200"},
            {FIELD: "900", "scope": "all"}):
        status, _headers, _ = _post(server, cookie, form, path=prefix + "/settings")
        assert status == 303
        stored = device_config.load_device_config(state_dir)
        assert stored[FIELD] is None
        assert stored["wake_interval_s"] != 1200
    assert FIELD.encode() not in (_config_bytes(state_dir) or b"")
    # The post was handled, not refused: the field a user may change saved.
    assert device_config.load_device_config(state_dir)["theme"] == "white"


def test_a_plain_user_is_never_offered_the_control(owned_frame):
    server, cookie, prefix, _state_dir = owned_frame
    for path in ("/display", "/device", "/fleet?tab=settings"):
        status, _headers, body = get(server, prefix + path, cookie=cookie)
        assert status in (200, 303, 404)
        assert b'name="redraw_interval_s"' not in body
    assert get(server, prefix + "/display", cookie=cookie)[0] == 200


# --- wording ----------------------------------------------------------------

def _hint(markup):
    doc, select, _options = _control(markup)
    hint_id = select.attrs["aria-describedby"].split()[0]
    return doc.find("span", attrs={"id": hint_id}).text()


def test_with_a_period_set_the_card_states_both_delays_in_english():
    markup = _render_device({FIELD: 3600, "wake_interval_s": 300})
    assert _hint(markup) == (
        "A new plane appears at most 1 h later; a settings change at most 5 min later.")


def test_with_a_period_set_the_card_states_both_delays_in_french():
    markup = _render_device({FIELD: 10800, "wake_interval_s": 600}, lang="fr")
    assert _hint(markup) == _plain(
        "Un nouvel avion apparaît au plus tard après 3 h ; un changement de "
        "réglage au plus tard après 10 min.")


def test_with_nothing_saved_the_sentence_is_the_one_of_the_default_period():
    markup = _render_device({"wake_interval_s": 300})
    assert _hint(markup) == (
        "A new plane appears at most 15 min later; a settings change at most 5 min later.")
    fr = _render_device({"wake_interval_s": 300}, lang="fr")
    assert _hint(fr) == _plain(
        "Un nouvel avion apparaît au plus tard après 15 min ; un changement de "
        "réglage au plus tard après 5 min.")


def test_a_period_not_longer_than_the_wake_interval_says_it_changes_nothing():
    markup = _render_device({FIELD: 900, "wake_interval_s": 3600})
    assert _hint(markup) == (
        "This period is not longer than how often the frame connects to the server, "
        "so nothing changes.")


@pytest.mark.parametrize("seconds", [900, 3600, 43200])
def test_no_english_text_leaks_on_the_french_page(seconds):
    english = _render_device({FIELD: seconds, "wake_interval_s": 300})
    french = _render_device({FIELD: seconds, "wake_interval_s": 300}, lang="fr")
    for text in ("Image refresh", "Choose how long a picture", "A new plane", "settings change"):
        assert text in english
        assert text not in french
    # The image refresh list writes its French units with a no-break space.
    assert ">15 min<" in _redraw_list(english) and ">15 min<" not in _redraw_list(french)
    assert "Actualisation" in french and "Rafraîchissement" not in french
    assert "%s" not in french and "%d" not in french


def test_every_choice_is_reachable_by_keyboard_and_named():
    _doc, select, _options = _control(_render_device({}))
    assert "disabled" not in select.attrs
    assert select.attrs.get("tabindex") in (None, "0")


@pytest.mark.parametrize("lang,heading,caption", [
    ("en", "Image refresh", "Choose how long a picture is kept before it is redrawn."),
    ("fr", "Actualisation", "Choisissez au bout de combien de temps"),
])
def test_the_image_refresh_tile_has_its_own_heading_caption_icon_and_sentence(
        lang, heading, caption):
    doc, select, _options = _control(_render_device({FIELD: 3600, "wake_interval_s": 300}, lang=lang))
    image_card = doc.find_all("div", cls="fleet-tile--control")[1]
    assert image_card.attrs[config_page.DIRTY_SECTION_ATTR] == heading
    assert heading in image_card.text() and caption in image_card.text()
    assert image_card.find("span", cls="fleet-tile__icon").find("svg") is not None
    assert image_card.find("span", attrs={"id": "redraw-period-hint"}) is not None
    assert select in image_card.find_all("select")


# --- the unit sits outside the field ----------------------------------------

NUMBERS = ["15", "30", "1", "2", "3", "6", "12"]
UNITS = ["min", "min", "h", "h", "h", "h", "h"]


def _stepper(markup):
    doc = parse_html(markup)
    return doc, doc.find("span", cls="fleet-stepper--choice")


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_each_option_names_its_number_and_unit_for_the_stepper(lang):
    _doc, _select, options = _control(_render_device({}, lang=lang))
    assert [o.attrs["data-number"] for o in options] == NUMBERS
    assert [o.attrs["data-unit"] for o in options] == UNITS
    # The list that posts still reads in full without script.
    assert [o.text() for o in options][2] == _plain("1 h")


@pytest.mark.parametrize("seconds,number,unit", [(None, "15", "min"), (1800, "30", "min"),
                                                  (3600, "1", "h"), (43200, "12", "h")])
def test_the_field_shows_only_the_number_and_the_unit_follows_it(seconds, number, unit):
    cfg = {} if seconds is None else {FIELD: seconds}
    _doc, stepper = _stepper(_render_device(cfg))
    field = stepper.find("input", attrs={"id": "redraw-period-value"})
    assert field.attrs["value"] == number
    unit_el = stepper.find("span", cls="fleet-unit")
    assert unit_el.text() == unit and "data-choice-unit" in unit_el.attrs
    assert unit_el.attrs.get("aria-hidden") == "true"
    markup = _render_device(cfg)
    assert markup.index('id="redraw-period-value"') < markup.index("data-choice-unit")
    assert markup.index("data-choice-unit") < markup.index('data-choice-step="1"')


def test_the_field_still_announces_the_full_value_and_the_seven_positions():
    _doc, stepper = _stepper(_render_device({FIELD: 3600}))
    field = stepper.find("input", attrs={"id": "redraw-period-value"})
    assert field.attrs["aria-valuetext"] == "1 h"
    assert [field.attrs["aria-valuemin"], field.attrs["aria-valuemax"],
            field.attrs["aria-valuenow"]] == ["0", "6", "2"]


def test_the_french_unit_comes_from_the_catalogue():
    _doc, stepper = _stepper(_render_device({FIELD: 3600}, lang="fr"))
    assert stepper.find("span", cls="fleet-unit").text() == "h"
