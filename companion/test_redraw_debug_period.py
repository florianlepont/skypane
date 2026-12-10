# SPDX-License-Identifier: AGPL-3.0-only
"""The 2 and 5 minute debugging periods of the Image refresh setting: offered
and accepted only for an administrator, stored with a deadline 24 h after the
choice, and not in force once the deadline has passed. Every assertion reads
the served page or the frame's saved settings; the clock is injected, nothing
sleeps.
"""
import os
from datetime import datetime, timezone

import pytest

from companion import device_scope, prefs
from companion.pages import config_page
import fleet_console_support as fx
from companion_app_server import (
    get, http_request, session_cookie_for_state_dir, with_csrf)
from companion_markup import parse_html
from server import device_config, device_dirs, fleet_db, hardware, redraw_policy

FIELD = "redraw_interval_s"
UNTIL = "redraw_debug_until_s"
SELECT = "redraw-period"
BACK_FIELD = "redraw_back_to_default"
NOW = 1_800_000_000.0
DAY = 24 * 3600
ADMIN_VALUES = ["120", "300", "900", "1800", "3600", "7200", "10800", "21600", "43200"]
USER_VALUES = ADMIN_VALUES[2:]


@pytest.fixture(autouse=True)
def _clock_and_prefs(monkeypatch):
    clock = {"now": NOW}
    monkeypatch.setattr(device_scope, "now_epoch", lambda: clock["now"])
    yield clock
    prefs.set_request_prefs(lang="en")
    prefs.set_request_principal(None)


def _as(role, lang="en"):
    prefs.set_request_prefs(lang=lang)
    prefs.set_request_principal(role, role, "someone@example.test" if role else "")


def _device_page(cfg, role="admin", lang="en", submitted=None):
    _as(role, lang)
    ctx = {"device_config": cfg, "wake_interval_env_default": 60}
    return config_page.render(
        ctx, scope=config_page.SCOPE_DEVICE, submitted=submitted)


def _options(markup):
    doc = parse_html(markup)
    return doc, doc.find("select", attrs={"id": SELECT}).find_all("option")


def _selected(options):
    chosen = [o.attrs["value"] for o in options if "selected" in o.attrs]
    assert len(chosen) == 1, chosen
    return chosen[0]


def _row(doc):
    rows = doc.find_all("div", cls="fleet-tile--debug")
    return rows[0] if rows else None


def _post(role, form, state_dir):
    _as(role)
    return config_page.handle_post(
        form, {"state_dir": state_dir, "device_config": device_config.load_device_config(state_dir)})


def _form(**extra):
    form = {"scope": "device", "wake_interval_s": "60"}
    form.update(extra)
    return form


# --- who is offered the debugging periods -----------------------------------

def test_an_administrator_walks_2_and_5_minutes_before_15():
    _doc, options = _options(_device_page({}))
    assert [o.attrs["value"] for o in options] == ADMIN_VALUES
    assert [o.attrs["data-number"] for o in options[:3]] == ["2", "5", "15"]


def test_anyone_who_is_not_an_administrator_keeps_the_usual_list_and_no_row():
    doc, options = _options(_device_page({}, role=None))
    assert [o.attrs["value"] for o in options] == USER_VALUES
    assert _row(doc) is None


def test_a_frame_stored_at_a_debug_period_renders_for_a_viewer_who_is_not_an_administrator():
    cfg = {FIELD: 120, UNTIL: NOW + 3600}
    doc, options = _options(_device_page(cfg, role=None))
    assert [o.attrs["value"] for o in options] == USER_VALUES
    assert _selected(options) == "900"
    assert _row(doc) is None


# --- the post is refused for anyone but an administrator --------------------

@pytest.mark.parametrize("seconds", ["120", "300"])
def test_a_hand_posted_debug_period_from_a_non_administrator_is_refused(tmp_path, seconds):
    state_dir = str(tmp_path)
    flash = _post("user", _form(**{FIELD: seconds}), state_dir)
    assert flash == config_page.FLASH_SAVE_FAILED
    assert device_config.load_device_config(state_dir)[FIELD] is None
    assert device_config.load_device_config(state_dir)[UNTIL] is None


def test_a_post_with_no_principal_is_refused_too(tmp_path):
    state_dir = str(tmp_path)
    prefs.set_request_principal(None)
    assert config_page.handle_post(_form(**{FIELD: "120"}), {"state_dir": state_dir}) \
        == config_page.FLASH_SAVE_FAILED
    assert device_config.load_device_config(state_dir)[FIELD] is None


@pytest.mark.parametrize("bad", ["60", "119", "121", "301", "0", "-120", "2", "1e2"])
def test_an_administrator_still_cannot_post_an_unlisted_period(tmp_path, bad):
    state_dir = str(tmp_path)
    assert _post("admin", _form(**{FIELD: bad}), state_dir) == config_page.FLASH_SAVE_FAILED
    assert device_config.load_device_config(state_dir)[FIELD] is None


def test_the_server_store_refuses_a_debug_period_without_a_deadline(tmp_path):
    with pytest.raises(ValueError):
        device_config.save_device_config(str(tmp_path), redraw_interval_s=120)
    assert not os.path.exists(device_config.device_config_path(str(tmp_path)))


# --- the deadline -----------------------------------------------------------

def test_choosing_a_debug_period_stores_a_deadline_24_hours_later(tmp_path):
    state_dir = str(tmp_path)
    assert _post("admin", _form(**{FIELD: "120"}), state_dir) == config_page.FLASH_SAVED
    stored = device_config.load_device_config(state_dir)
    assert stored[FIELD] == 120
    assert stored[UNTIL] == NOW + DAY


def test_the_effective_period_returns_to_15_minutes_after_the_deadline(tmp_path, _clock_and_prefs):
    state_dir = str(tmp_path)
    _post("admin", _form(**{FIELD: "300"}), state_dir)
    stored = device_config.load_device_config(state_dir)

    def effective(now):
        return redraw_policy.effective_period_s(stored[FIELD], stored[UNTIL], now)

    assert effective(NOW + 1) == 300
    assert effective(NOW + DAY - 1) == 300
    assert effective(NOW + DAY) == 900
    assert effective(NOW + 10 * DAY) == 900


def test_the_poll_decision_uses_the_server_clock_not_the_page(tmp_path):
    state_dir = str(tmp_path)
    _post("admin", _form(**{FIELD: "120"}), state_dir)
    stored = device_config.load_device_config(state_dir)
    in_force = redraw_policy.active_period_s(stored[FIELD], 60, stored[UNTIL], NOW + 60)
    expired = redraw_policy.active_period_s(stored[FIELD], 60, stored[UNTIL], NOW + DAY + 60)
    assert (in_force, expired) == (120, 900)


def test_choosing_a_debug_period_again_restarts_the_24_hours(tmp_path, _clock_and_prefs):
    state_dir = str(tmp_path)
    _post("admin", _form(**{FIELD: "120"}), state_dir)
    _clock_and_prefs["now"] = NOW + 3600
    _post("admin", _form(**{FIELD: "300"}), state_dir)
    assert device_config.load_device_config(state_dir)[UNTIL] == NOW + 3600 + DAY


def test_an_unrelated_save_with_the_same_debug_period_keeps_its_deadline(tmp_path, _clock_and_prefs):
    state_dir = str(tmp_path)
    _post("admin", _form(**{FIELD: "120"}), state_dir)
    _clock_and_prefs["now"] = NOW + 3600
    _post("admin", _form(**{FIELD: "120"}), state_dir)
    assert device_config.load_device_config(state_dir)[UNTIL] == NOW + DAY


def test_the_same_debug_period_chosen_after_it_expired_starts_again(tmp_path, _clock_and_prefs):
    state_dir = str(tmp_path)
    _post("admin", _form(**{FIELD: "120"}), state_dir)
    _clock_and_prefs["now"] = NOW + DAY + 5
    _post("admin", _form(**{FIELD: "120"}), state_dir)
    assert device_config.load_device_config(state_dir)[UNTIL] == NOW + 2 * DAY + 5


@pytest.mark.parametrize("normal", ["900", "1800", "43200"])
def test_choosing_a_normal_period_clears_the_deadline(tmp_path, normal):
    state_dir = str(tmp_path)
    _post("admin", _form(**{FIELD: "120"}), state_dir)
    _post("admin", _form(**{FIELD: normal}), state_dir)
    stored = device_config.load_device_config(state_dir)
    assert stored[UNTIL] is None
    assert stored[FIELD] == (None if normal == "900" else int(normal))
    assert UNTIL.encode() not in open(device_config.device_config_path(state_dir), "rb").read()


def test_the_back_button_returns_to_15_minutes_and_clears_the_deadline(tmp_path):
    state_dir = str(tmp_path)
    _post("admin", _form(**{FIELD: "300"}), state_dir)
    assert _post("admin", _form(**{FIELD: "300", BACK_FIELD: "1"}), state_dir) \
        == config_page.FLASH_SAVED
    stored = device_config.load_device_config(state_dir)
    assert (stored[FIELD], stored[UNTIL]) == (None, None)


def test_a_non_administrator_cannot_use_the_back_button_field_to_change_anything(tmp_path):
    state_dir = str(tmp_path)
    _post("admin", _form(**{FIELD: "300"}), state_dir)
    assert _post("user", _form(**{BACK_FIELD: "1"}), state_dir) == config_page.FLASH_SAVE_FAILED
    assert device_config.load_device_config(state_dir)[FIELD] == 300


def test_a_stored_debug_period_with_a_damaged_deadline_is_not_in_force(tmp_path):
    state_dir = str(tmp_path)
    with open(device_config.device_config_path(state_dir), "w") as handle:
        handle.write('{"redraw_interval_s": 120, "redraw_debug_until_s": "soon"}')
    stored = device_config.load_device_config(state_dir)
    assert stored[UNTIL] is None
    assert redraw_policy.effective_period_s(stored[FIELD], stored[UNTIL], NOW) == 900


# --- the page ---------------------------------------------------------------

@pytest.mark.parametrize("lang,label,words,back", [
    ("en", "Debug mode",
     "An image every 2 min drains the battery and wears the screen much faster. "
     "Back to 15 min automatically on %s.", "Back to 15 min"),
    ("fr", "Mode débogage",
     "Une image toutes les 2 min épuise la batterie et use l’écran beaucoup plus vite. "
     "Retour automatique à 15 min le %s.", "Revenir à 15 min"),
])
def test_the_warning_row_is_served_for_a_debug_period_in_both_languages(lang, label, words, back):
    until = NOW + 5 * 3600
    markup = _device_page({FIELD: 120, UNTIL: until}, lang=lang)
    doc, options = _options(markup)
    assert _selected(options) == "120"
    row = _row(doc)
    assert row is not None and "hidden" not in row.attrs
    text = row.text().replace(" ", " ")
    moment = datetime.fromtimestamp(until, timezone.utc)
    clock = "%d %s %s" % (
        moment.astimezone(prefs_zone()).day, _month(moment, lang),
        moment.astimezone(prefs_zone()).strftime("%H:%M"))
    assert label in text
    assert words.replace(" ", " ") % clock in text
    button = row.find("button")
    assert button.text().replace(" ", " ") == back
    assert button.attrs["name"] == BACK_FIELD and button.attrs["type"] == "submit"


def prefs_zone():
    from companion.ui import time as ui_time
    return ui_time.display_zone()


def _month(moment, lang):
    from companion.ui import time as ui_time
    return ui_time.month_abbr(moment.astimezone(prefs_zone()).month, lang)


def test_the_row_is_drawn_hidden_for_a_normal_period_so_the_script_can_show_it():
    doc, _options_ = _options(_device_page({FIELD: 3600}))
    row = _row(doc)
    assert row is not None and "hidden" in row.attrs
    assert "data-debug" not in doc.find("span", cls="fleet-stepper--choice").attrs


def test_the_field_is_marked_for_the_warning_colour_while_a_debug_period_is_selected():
    doc, _options_ = _options(_device_page({FIELD: 300, UNTIL: NOW + 60}))
    assert "data-debug" in doc.find("span", cls="fleet-stepper--choice").attrs


def test_an_expired_debug_period_renders_as_15_minutes_for_an_administrator():
    doc, options = _options(_device_page({FIELD: 120, UNTIL: NOW - 1}))
    assert _selected(options) == "900"
    assert "hidden" in _row(doc).attrs


def test_the_cost_sentence_stays_truthful_for_a_debug_period():
    markup = _device_page({FIELD: 120, UNTIL: NOW + 60, "wake_interval_s": 60})
    doc = parse_html(markup)
    hint = doc.find("span", attrs={"id": "redraw-period-hint"}).text().replace(" ", " ")
    assert hint == "A new plane appears at most 2 min later; a settings change at most 1 min later."
    slow = parse_html(_device_page({FIELD: 120, UNTIL: NOW + 60, "wake_interval_s": 900}))
    assert "nothing changes" in slow.find("span", attrs={"id": "redraw-period-hint"}).text()


def test_a_rejected_save_shows_the_choice_and_the_row_the_administrator_made():
    markup = _device_page({}, submitted={FIELD: "300"})
    doc, options = _options(markup)
    assert _selected(options) == "300"
    assert "hidden" not in _row(doc).attrs


# --- over HTTP: the hand-posted value never reaches the disk ----------------

@pytest.fixture
def owned_frame(make_app_server):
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
    frame_dir = os.path.join(server.state_dir, "devices", holder["id"])
    return server, "/devices/%s" % holder["id"], frame_dir


def test_a_posted_debug_period_from_a_plain_user_is_not_saved_over_http(owned_frame):
    server, prefix, frame_dir = owned_frame
    cookie = session_cookie_for_state_dir(
        server.state_dir, email=fx.OWNER_EMAIL, role="user")
    for form in (
            {FIELD: "120", "scope": "device", "wake_interval_s": "60"},
            {FIELD: "300", "scope": "all"},
            {FIELD: "120", "theme": "white"}):
        http_request(
            server.base_url() + prefix + "/settings", method="POST", cookie=cookie,
            data=with_csrf(cookie, form))
        stored = device_config.load_device_config(frame_dir)
        assert stored[FIELD] is None and stored[UNTIL] is None


def test_an_administrator_choice_over_http_stores_the_period_and_a_deadline(owned_frame):
    import time
    server, prefix, frame_dir = owned_frame
    cookie = session_cookie_for_state_dir(
        server.state_dir, email=fx.ADMIN_EMAIL, role="admin")
    before = time.time()
    status, _headers, _ = http_request(
        server.base_url() + prefix + "/settings", method="POST", cookie=cookie,
        data=with_csrf(cookie, {
            FIELD: "300", "scope": "device", "wake_interval_s": "60"}))
    after = time.time()
    assert status == 303
    stored = device_config.load_device_config(frame_dir)
    assert stored[FIELD] == 300
    assert before + DAY <= stored[UNTIL] <= after + DAY
    status, _headers, body = get(
        server, "/fleet?frame=%s&tab=settings" % prefix.rsplit("/", 1)[1], cookie=cookie)
    assert status == 200
    doc, options = _options(body.decode("utf-8"))
    assert _selected(options) == "300"
    assert _row(doc) is not None
