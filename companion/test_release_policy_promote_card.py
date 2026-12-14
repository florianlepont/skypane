# SPDX-License-Identifier: AGPL-3.0-only
"""The promote card of the fleet Versions page, as served HTML: the newest
release leads (large version, date and age, owner note, a Newest mark, the
frames that run it), every release that can be promoted is a radio row of the
same form behind a closed disclosure, the one primary button names the newest
release, and the critical release is a settings row with a switch. Real
registry documents behind a real companion, both languages.
"""
import json
import urllib.parse

import pytest

import fleet_console_support as fx
import release_policy_support as rps
from skypane_update_fleet import seed_same_type_frames

from companion import auth, prefs
from companion.pages import release_policy_card as card
from companion_markup import parse_html
from server import atomic_io, hardware
from server.firmware import registry as firmware_registry

SIM = hardware.SIM_CLONE_KEY
OLD, MID, NEW = "fw-v1.1.0", "fw-v1.2.0", "fw-v1.3.0"
BENCH = "fw-v1.4.0-bench1"
NEW_NOTE = "Improve Wi-Fi reading and clearer health log"
MID_NOTE = "Quieter wake logging"
RELEASED = {OLD: "2026-10-01T09:00:00+00:00", MID: "2026-11-01T09:00:00+00:00",
            NEW: "2026-11-20T09:00:00+00:00"}


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(None)


@pytest.fixture
def rig(app_server_in_process):
    """Three frames of one simulated type running OLD, MID and OLD; three
    releases (oldest first by publication) and a bench build; nothing promoted."""
    server = app_server_in_process
    state_dir = server.state_dir
    seeded = seed_same_type_frames(state_dir, 3)
    for number, (version, notes) in enumerate(
            ((OLD, ["older"]), (MID, [MID_NOTE]), (NEW, [NEW_NOTE])), start=1):
        rps.publish(
            state_dir, version, notes=notes, hardware_type=SIM, released_at=RELEASED[version],
            published_at="2026-11-0%dT09:00:00+00:00" % number)
    rps.publish(state_dir, BENCH, bench=True, hardware_type=SIM,
                published_at="2026-11-09T09:00:00+00:00")
    macs = [frame.mac for frame in seeded.frames]
    running = {macs[0]: OLD, macs[1]: MID, macs[2]: OLD}
    atomic_io.atomic_write(
        firmware_registry.device_report_path(state_dir),
        json.dumps({"schema": 1, "next_seq": 40, "devices": {
            mac: {"fw_version": version, "reported_at": rps.NOW, "events": [],
                  "hardware_type": SIM} for mac, version in running.items()}}))
    return server, fx.admin_cookie(state_dir)


def _root(rig_, query="", lang=None):
    server, cookie = rig_
    if lang:
        cookie = "%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang)
    path = card.PAGE_ROUTE + ("?" + query if query else "")
    status, _headers, body = fx.get(server, cookie, path)
    assert status == 200, body[:300]
    return parse_html(body), body


def _form(root):
    return next(f for f in root.find_all("form") if f.attrs.get("action") == card.RECOMMEND_ROUTE)


def _rows(root):
    return root.select(".promote-row__select option")


def _query():
    return urllib.parse.urlencode([(card.TYPE_QUERY, SIM)])


def _buttons(form):
    return [b.text() for b in form.find_all("button")]


# --- the newest release leads ------------------------------------------------------------


def test_the_newest_release_is_shown_large_with_its_facts(rig):
    root, _body = _root(rig, _query())
    hero = root.select_one(".promote-hero")
    assert hero.select_one(".promote-hero__version").text() == NEW
    assert "mono" in hero.select_one(".promote-hero__version").attrs["class"].split()
    assert hero.select_one(".promote-hero__eyebrow .banner__pill--ok").text() == "Newest"
    facts = hero.select(".promote-hero__facts")
    times = facts[0].select("time")
    assert [("data-relative" in t.attrs) for t in times] == [False, True]
    assert "Released" in facts[0].text()
    assert hero.select_one("blockquote.release-note").text() == NEW_NOTE
    assert "Owner note" in hero.select_one(".promote-hero__note-label").text()
    assert all("text-hint" in fact.attrs["class"].split() for fact in facts)


def test_the_frames_that_run_the_newest_release_are_counted(rig):
    root, _body = _root(rig, _query())
    assert "Frames running it: 0 of 3" in root.select_one(".promote-hero").text()


def test_the_primary_button_names_the_newest_and_the_form_keeps_its_fields(rig):
    root, _body = _root(rig, _query())
    form = _form(root)
    assert form.find("input", attrs={"name": "hardware_type", "value": SIM})
    assert form.find("input", attrs={"name": "csrf_token"})
    submits = form.find_all("button")
    assert len(submits) == 1
    assert "btn--primary" in submits[0].attrs["class"].split()
    assert submits[0].attrs["type"] == "submit"
    assert submits[0].select_one(".promote-btn__named").text() == "Promote %s" % NEW
    assert submits[0].select_one(".promote-btn__other").text() == "Promote the selected version"


def test_a_type_with_no_frame_leaves_out_the_frames_count_and_a_release_without_date_or_note(
        app_server_in_process):
    server = app_server_in_process
    rps.publish(server.state_dir, NEW, hardware_type=SIM, published_at="2026-11-03T09:00:00+00:00")
    status, _headers, body = fx.get(
        server, fx.admin_cookie(server.state_dir), "%s?%s" % (card.PAGE_ROUTE, _query()))
    assert status == 200
    hero = parse_html(body).select_one(".promote-hero")
    assert hero.select_one(".promote-hero__version").text() == NEW
    assert "Frames running it" not in hero.text()
    assert hero.select(".release-note") == []
    assert parse_html(body).select(".promote-effect") == []


def test_the_effect_row_says_how_many_frames_lag_behind_the_newest_release(rig):
    root, _body = _root(rig, _query())
    effect = _form(root).select_one(".promote-effect")
    assert effect.select_one(".promote-row__key").text() == "Effect"
    assert "Frames behind the newest release." in effect.text()


# --- the other releases ------------------------------------------------------------------


def test_the_version_row_opens_a_native_list_of_every_release_that_can_be_promoted(rig):
    root, _body = _root(rig, _query())
    form = _form(root)
    row = form.select_one(".promote-row--choice")
    assert row.select_one(".promote-row__key").text() == "Release"
    assert row.select_one("[data-promote-version]").text() == NEW
    assert row.select_one(".banner__pill--ok").text() == "Newest"
    assert row.select(".promote-row__chevron") != []
    [select] = form.find_all("select")
    assert select.attrs["name"] == "version" and select.attrs["aria-label"] == "Release"
    options = _rows(form)
    assert [o.attrs["value"] for o in options] == [NEW, MID, OLD]
    assert ["selected" in o.attrs for o in options] == [True, False, False]
    assert [o.text() for o in options] == ["%s \u00b7 Newest" % NEW, MID, OLD]
    assert BENCH not in root.text()
    assert form.find_all("input", attrs={"name": "version"}) == []
    assert form.find_all("details") == [] and root.select(".promote-more") == []


def test_a_paused_or_promoted_release_is_not_offered(rig):
    server, _cookie = rig
    firmware_registry.pause_release(server.state_dir, OLD, now=rps.NOW, hardware_type=SIM)
    root, _body = _root(rig, _query())
    assert [o.attrs["value"] for o in _rows(root)] == [NEW, MID]


def test_with_only_one_release_there_is_nothing_else_to_choose(rig):
    server, _cookie = rig
    for version in (MID, OLD):
        firmware_registry.pause_release(
            server.state_dir, version, now=rps.NOW, hardware_type=SIM)
    root, _body = _root(rig, _query())
    form = _form(root)
    assert form.find_all("select") == [] and form.select(".promote-row--choice") == []
    assert form.select(".promote-row__chevron") == []
    assert form.find("input", attrs={"type": "hidden", "name": "version", "value": NEW})
    assert _buttons(form) == ["Promote %s" % NEW]


def test_a_version_in_the_address_changes_nothing(rig):
    root, body = _root(rig, _query() + "&version=%3Cscript%3Ealert(1)%3C/script%3E")
    assert root.select_one(".promote-hero__version").text() == NEW
    assert "alert(1)" not in body


# --- the critical release ----------------------------------------------------------------


def test_the_critical_release_is_a_settings_row_with_a_hint_and_a_switch(rig):
    root, _body = _root(rig, _query())
    row = _form(root).select_one(".promote-critical")
    box = row.select_one('input[type="checkbox"]')
    assert box.attrs["name"] == "critical" and box.attrs["value"] == "on"
    assert "checked" not in box.attrs
    title = next(n for n in row.find_all("span") if n.attrs.get("id") == box.attrs["aria-labelledby"])
    assert title.text() == "Critical release"
    hint = next(n for n in row.find_all("span") if n.attrs.get("id") == box.attrs["aria-describedby"])
    assert "text-hint" in hint.attrs["class"].split()
    assert hint.text() == (
        "Installs even on frames that ask first, never on a low battery or in quiet hours.")
    chip = row.select_one(".promote-critical__badge")
    assert chip.attrs["aria-hidden"] == "true" and chip.select("svg") != []
    assert row.tag == "label" and row.attrs["for"] == box.attrs["id"]
    assert "settings-checkbox" in row.attrs["class"].split()
    assert row.find_all("p") == []


def test_the_confirmation_page_follows_the_form_with_the_chosen_release(rig):
    server, cookie = rig
    status, _headers, body = fx.post(
        server, cookie, card.RECOMMEND_ROUTE,
        {"version": MID, "hardware_type": SIM, "critical": "on"})
    assert status == 200
    assert "Promote %s?" % MID in body
    assert 'name="critical" value="on"' in body


# --- the button names the chosen release when a script runs --------------------------------


def _named_buttons(root):
    return _form(root).select("button[data-promote-template]")


def test_the_button_carries_the_wording_to_name_the_chosen_release(rig):
    root, _body = _root(rig, _query())
    [button] = _named_buttons(root)
    assert button.attrs["data-promote-template"] == "Promote #"
    assert "%" not in button.attrs["data-promote-template"]
    assert button.select_one(".promote-btn__named").text() == "Promote %s" % NEW
    assert button.select_one(".promote-btn__other").text() == "Promote the selected version"


def test_the_wording_is_taken_from_the_page_language(rig):
    root, body = _root(rig, _query(), lang="fr")
    assert [b.attrs["data-promote-template"] for b in _named_buttons(root)] == ["Promouvoir #"]
    assert "%s" not in body


def test_with_one_release_the_button_has_no_wording_to_swap(rig):
    server, _cookie = rig
    for version in (MID, OLD):
        firmware_registry.pause_release(
            server.state_dir, version, now=rps.NOW, hardware_type=SIM)
    root, _body = _root(rig, _query())
    assert _named_buttons(root) == []


def test_only_the_release_policy_page_links_the_script_that_uses_it(rig):
    server, cookie = rig
    src = "/static/promote-label.js"
    _root_html, body = _root(rig, _query())
    assert body.count('<script src="%s' % src) == 1
    status, _headers, confirmation = fx.post(
        server, cookie, card.RECOMMEND_ROUTE, {"version": MID, "hardware_type": SIM})
    assert status == 200 and '<script src="%s' % src not in confirmation
    status, headers, script = fx.get(server, cookie, src)
    assert status == 200 and headers["Content-Type"].startswith("text/javascript")
    assert "data-promote-template" in script and "innerHTML" not in script


# --- French ------------------------------------------------------------------------------


def test_the_card_reads_in_french(rig):
    root, _body = _root(rig, _query(), lang="fr")
    text = root.text()
    for french in ("Version à déployer", "Dernière",
                   "Note pour les propriétaires", "Version critique",
                   "Cadres qui l’utilisent : 0 sur 3", "Promouvoir %s" % NEW,
                   "Promouvoir la version choisie"):
        assert french in text, french
    for english in ("Choose another version", "Owner note", "Critical release",
                    "Frames running it", "Newest", "Promote "):
        assert english not in text, english
