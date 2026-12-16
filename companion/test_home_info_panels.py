# SPDX-License-Identifier: AGPL-3.0-only
"""Home's three info panels on served markup: the screen-off panel and the
battery panel are always on a signed-in Home (closed), the battery pill opens
the battery panel, the slow-cadence block shows only for a low or very low
battery, a screen-off or quiet-hours flash renders its panel open in place of
the toast, in English and French, and a bare render (no signed-in person)
carries no panel."""
import pytest

import companion.prefs as prefs
from companion import access, auth
from companion.pages import home_info_panels, home_page
from companion_app_server import http_request, login
from companion_markup import parse_html

NOW = "2026-08-27T12:00:00+00:00"


def _ctx(tmp_path, cfg=None, flash_key=None):
    base = {"wake_interval_s": 300, "display_enabled": True,
            "quiet_hours_start": "22:30", "quiet_hours_end": "06:45"}
    base.update(cfg or {})
    return {
        "state_dir": str(tmp_path), "now": NOW, "gallery_entries": [],
        "last_checkin_ts": "2026-08-27T11:55:00+00:00", "device_config": base,
        "battery_critical": False, "flash_key": flash_key,
        "health_state": {"device_state": "ok", "pipeline_state": "ok", "battery_state": "ok"},
    }


@pytest.fixture
def signed_in():
    prefs.set_request_principal(kind="user", role=access.USER, email="a@example.com")
    yield
    prefs.set_request_principal()
    prefs.set_request_prefs(lang="en")


def _tree(tmp_path, lang="en", **kwargs):
    prefs.set_request_prefs(lang=lang)
    return parse_html(home_page.render(_ctx(tmp_path, **kwargs)))


def test_signed_in_home_has_the_screen_and_battery_panels_closed(tmp_path, signed_in):
    tree = _tree(tmp_path)
    screen = tree.select_one("dialog#dlg-screen-off")
    battery = tree.select_one("dialog#dlg-battery")
    assert screen is not None and "open" not in screen.attrs
    assert battery is not None and "open" not in battery.attrs
    assert tree.select("dialog#dlg-quiet-on") == []
    pill = tree.select_one(".home-battery-pill")
    assert pill.tag == "a" and pill.attrs["href"] == "#dlg-battery"
    assert "data-modal-open" in pill.attrs
    switch = tree.select_one(".home-pill--switch")
    assert switch.attrs[home_info_panels.PANEL_OFF_ATTR] == "dlg-screen-off"
    assert "every" in screen.text() and "15 min" in " ".join(screen.text().split())
    assert "15 minutes" in screen.select_one(".modal__body").text()
    assert screen.select_one("a.btn--primary[data-modal-close]").text().strip() == "Got it"


def test_a_bare_render_carries_no_panel(tmp_path):
    tree = _tree(tmp_path)
    assert tree.select("dialog.modal--info") == []


@pytest.mark.parametrize("flash_key, dialog_id", (
    ("display_off", "dlg-screen-off"),
    ("quiet_on", "dlg-quiet-on"),
    ("quiet_window_saved", "dlg-quiet-on"),
))
def test_the_flash_renders_its_panel_open(tmp_path, signed_in, flash_key, dialog_id):
    tree = _tree(tmp_path, flash_key=flash_key)
    dialog = tree.select_one("dialog#" + dialog_id)
    assert "open" in dialog.attrs and dialog.attrs["data-modal-return"] == "/"
    assert home_info_panels.replaces_toast(flash_key)


def test_the_quiet_panel_names_the_window_and_the_back_buttons_in_french(tmp_path, signed_in):
    tree = _tree(tmp_path, lang="fr", flash_key="quiet_window_saved")
    dialog = tree.select_one("dialog#dlg-quiet-on")
    assert dialog.select_one("h2").text().strip() == "Heures calmes activées"
    body = dialog.select_one(".modal__body").text()
    assert "De 22:30 à 06:45" in body
    assert "appuyez sur n’importe quel bouton au dos du cadre" in body
    assert "AU DOS" in dialog.text()
    assert dialog.select_one("a.btn--primary").text().strip() == "Compris"


def test_other_flashes_keep_their_toast(signed_in):
    assert not home_info_panels.replaces_toast("display_on")
    assert not home_info_panels.replaces_toast("quiet_off")
    assert not home_info_panels.replaces_toast(None)


@pytest.mark.parametrize("percent, level, rhythm, note", (
    (82, "ok", None, None),
    (14, "low", "5 min", "every 5 minutes, without speeding up"),
    (3, "critical", "1 h", "only once an hour"),
))
def test_the_battery_panel_adds_the_cadence_only_when_low(percent, level, rhythm, note):
    prefs.set_request_prefs(lang="en")
    tree = parse_html(home_info_panels.battery_panel_html(percent, level, 26, 300))
    block = tree.select(".info-rhythm__value")
    assert (" ".join(block[0].text().split()) if block else None) == rhythm
    body = tree.select_one(".modal__body").text()
    assert "Estimated battery life" in body and "about 26 days" in body
    assert (note in body) if note else len(tree.select(".modal__body p")) == 0
    assert "%d%%" % percent in tree.select_one(".info-gauge__figure").text()
    assert tree.select_one(".modal__done").text().strip() == "Close"


def test_the_battery_panel_says_what_it_does_not_know():
    prefs.set_request_prefs(lang="fr")
    try:
        tree = parse_html(home_info_panels.battery_panel_html(None, "ok", None, 300))
        assert "Aucune mesure" in tree.select_one(".info-gauge__figure").text()
        assert "Pas encore assez de mesures" in tree.select_one(".info-row__value").text()
        assert tree.select(".info-gauge__fill--ok") == []
        assert home_info_panels.life_text(0) == "moins d’un jour"
        assert home_info_panels.life_text(1) == "environ 1 jour"
    finally:
        prefs.set_request_prefs(lang="en")


@pytest.mark.parametrize("flash_key, dialog_id", (
    ("display_off", "dlg-screen-off"), ("quiet_window_saved", "dlg-quiet-on")))
def test_served_home_shows_the_panel_instead_of_the_toast(
        app_server_in_process, monkeypatch, flash_key, dialog_id):
    monkeypatch.setenv(auth.INSECURE_COOKIES_ENV_VAR, "1")
    server = app_server_in_process
    session = login(server)
    status, _h, body = http_request(server.url("/?flash=" + flash_key), cookie=session)
    assert status == 200
    tree = parse_html(body.decode("utf-8"))
    assert "open" in tree.select_one("dialog#" + dialog_id).attrs
    assert "Screen switched off" not in body.decode("utf-8")
    assert "Quiet hours saved" not in body.decode("utf-8")
