# SPDX-License-Identifier: AGPL-3.0-only
"""The fleet Versions page for an administrator: the rollout card with the
fleet progress, the promote form, the release policy rows with their actions,
the breaker and administrator pauses, the chips on a release list, both
languages and the absence of any device address. Served HTML from a real
companion, built from real registry documents and a seeded fleet.
"""
import json
import re

import pytest

import fleet_console_support as fx
import release_policy_support as rps
from skypane_update_fleet import seed_same_type_frames

from companion import auth, page_context, prefs
from companion.pages import release_policy_card as card, update_page
from companion_markup import parse_html
from server import atomic_io, device_config, hardware
from server.firmware import registry as firmware_registry

SIM = hardware.SIM_CLONE_KEY
OLD = "fw-v1.1.0"
NEW = "fw-v1.2.0"
BENCH = "fw-v1.3.0-bench1"
NOTE = "Improve Wi-Fi reading and clearer health log"
T1, T2, T3 = ("2026-11-0%dT09:00:00+00:00" % n for n in (1, 2, 3))


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(None)


def _write_report(state_dir, running):
    """The device report: `running` maps a frame's address to its version."""
    document = {"schema": 1, "next_seq": 40, "devices": {
        mac: {"fw_version": version, "reported_at": rps.NOW, "events": [], "hardware_type": SIM}
        for mac, version in running.items()}}
    atomic_io.atomic_write(
        firmware_registry.device_report_path(state_dir), json.dumps(document))


def _exhaust(state_dir, version, mac):
    """Give the frame `mac` its three counted failures on `version`."""
    path = firmware_registry.registry_path(state_dir, SIM)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["devices"].setdefault(version, {})[mac] = {
        "attempts": 3, "last_token": "fail-hash", "last_at": rps.NOW, "installed_at": None}
    atomic_io.atomic_write(path, json.dumps(document))


@pytest.fixture
def rig(app_server_in_process):
    """Three frames of one simulated type running OLD, NEW and OLD, two
    published releases (and a bench build) and an administrator session."""
    server = app_server_in_process
    state_dir = server.state_dir
    seeded = seed_same_type_frames(state_dir, 3)
    rps.publish(state_dir, OLD, notes=["older"], hardware_type=SIM, published_at=T1)
    rps.publish(state_dir, NEW, notes=[NOTE], hardware_type=SIM, published_at=T2)
    rps.publish(state_dir, BENCH, bench=True, hardware_type=SIM, published_at=T3)
    macs = [frame.mac for frame in seeded.frames]
    _write_report(state_dir, {macs[0]: OLD, macs[1]: NEW, macs[2]: OLD})
    return server, fx.admin_cookie(state_dir), seeded.frames


def _promote(state_dir, critical=False):
    assert firmware_registry.set_recommended(
        state_dir, NEW, now=rps.NOW, hardware_type=SIM, summary_en=NOTE, summary_fr=NOTE,
    ) == "recommended"
    if critical:
        assert firmware_registry.set_critical(state_dir, NEW, True, hardware_type=SIM) == "critical"


def _page(server, cookie, lang=None):
    if lang:
        cookie = "%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang)
    status, _headers, body = fx.get(server, cookie, card.PAGE_ROUTE)
    assert status == 200, body[:300]
    return body


def _root(body):
    return parse_html(body)


def _rollout(root):
    return root.select_one(".update-cta--rollout")


def _forms(root, action):
    return [f for f in root.find_all("form") if f.attrs.get("action") == action]


def _button_texts(node):
    return [b.text() for b in node.find_all("button")]


# --- nothing promoted --------------------------------------------------------------------


def test_with_nothing_promoted_the_page_says_so_and_offers_the_promote_form(rig):
    server, admin, _frames = rig
    root = _root(_page(server, admin))
    assert root.select_one("h1").text() == "Release policy"
    toast = root.select_one(".toast.toast--docked")
    assert "No promoted release" in toast.text()
    assert "Automatic frames get nothing until you promote one" in toast.text()
    assert root.select(".update-cta--rollout") == []
    form = _forms(root, card.RECOMMEND_ROUTE)[0]
    options = [o.attrs["value"] for o in form.find_all("input", attrs={"type": "radio"})]
    assert options == [NEW, OLD]
    assert BENCH not in options
    assert form.find_all("input", attrs={"type": "radio", "name": "version"}) != []
    assert form.find_all("select") == []
    assert "Promote %s" % NEW in _button_texts(form)[0]
    assert form.find("input", attrs={"name": "csrf_token"})
    assert form.find("input", attrs={"name": "hardware_type", "value": SIM})


def test_the_promote_card_has_the_critical_switch_and_no_note_field(rig):
    server, admin, _frames = rig
    form = _forms(_root(_page(server, admin)), card.RECOMMEND_ROUTE)[0]
    assert form.find("input", attrs={"name": "critical", "type": "checkbox"})
    text = form.text()
    assert "Critical release" in text and "never on a low battery or in quiet hours" in text
    assert form.find_all("textarea") == []
    texts = [i for i in form.find_all("input") if i.attrs.get("type") == "text"]
    assert texts == []


def test_a_paused_or_promoted_release_is_not_offered_for_promotion(rig):
    server, admin, _frames = rig
    firmware_registry.pause_release(server.state_dir, OLD, now=rps.NOW, hardware_type=SIM)
    form = _forms(_root(_page(server, admin)), card.RECOMMEND_ROUTE)[0]
    assert form.find_all("input", attrs={"type": "radio"}) == []
    assert form.find("input", attrs={"type": "hidden", "name": "version", "value": NEW})


def test_with_no_release_that_can_be_promoted_the_form_gives_way_to_a_sentence(rig):
    server, admin, _frames = rig
    for version in (NEW, OLD):
        firmware_registry.pause_release(server.state_dir, version, now=rps.NOW, hardware_type=SIM)
    root = _root(_page(server, admin))
    assert _forms(root, card.RECOMMEND_ROUTE) == []
    assert "No release can be promoted yet" in root.text()


def test_a_page_with_no_release_and_no_frame_shows_the_empty_state(app_server_in_process):
    server = app_server_in_process
    body = _page(server, fx.admin_cookie(server.state_dir))
    assert "No releases yet" in body and "Publish a release by pushing a fw-v* tag" in body


# --- promoted: the rollout card -----------------------------------------------------------


def test_a_promoted_release_shows_the_rollout_in_progress_with_fleet_progress(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    _exhaust(server.state_dir, NEW, frames[2].mac)
    root = _root(_page(server, admin))
    cta = _rollout(root)
    assert "Rollout in progress" in cta.text()
    assert NEW in cta.text() and "1/3 frames up to date" in cta.text()
    pills = [p.text() for p in cta.find_all("span", cls="banner__pill")]
    assert pills == ["1 up to date", "1 waiting", "1 in error"]
    assert "rollout--live" in cta.attrs["class"]
    segments = cta.find_all("span", cls="rollout-bar__seg")
    assert [re.search(r"--seg: (\d+)", s.attrs["style"]).group(1) for s in segments] == ["1", "1", "1"]
    bar = cta.find("div", cls="rollout-bar")
    assert bar.attrs["role"] == "img"
    assert bar.attrs["aria-label"] == "Rollout progress: 1 up to date, 1 in error, 1 waiting"


def test_the_rollout_card_is_the_first_block_under_the_title(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    root = _root(_page(server, admin))
    blocks = root.select_one(".release-policy").children
    first = next(c for c in blocks if hasattr(c, "attrs"))
    assert "update-cta--rollout" in first.attrs["class"]


def test_the_rollout_stops_being_live_when_every_frame_is_up_to_date(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    _write_report(server.state_dir, {f.mac: NEW for f in frames})
    cta = _rollout(_root(_page(server, admin)))
    assert "Rollout complete" in cta.text() and "3/3 frames up to date" in cta.text()
    assert "rollout--live" not in cta.attrs["class"]
    assert "update-cta--ok" in cta.attrs["class"]


def test_frames_that_have_not_reported_wait_and_a_type_without_frames_says_so(rig, app_server_in_process):
    server, admin, _frames = rig
    _promote(server.state_dir)
    with open(firmware_registry.device_report_path(server.state_dir), "w") as fh:
        json.dump({"schema": 1, "next_seq": 1, "devices": {}}, fh)
    cta = _rollout(_root(_page(server, admin)))
    pills = [p.text() for p in cta.find_all("span", cls="banner__pill")]
    assert "0/3 frames up to date" in cta.text()
    assert pills == ["0 up to date", "3 waiting", "0 in error"]


def test_a_type_with_no_frame_says_so_instead_of_drawing_a_bar(app_server_in_process):
    server = app_server_in_process
    rps.publish(server.state_dir, NEW, notes=[NOTE], hardware_type=SIM, published_at=T2)
    _promote(server.state_dir)
    cta = _rollout(_root(_page(server, fx.admin_cookie(server.state_dir))))
    assert "No frame of this type yet" in cta.text()
    assert cta.find_all("div", cls="rollout-bar") == []
    assert "rollout--live" not in cta.attrs["class"]


def test_the_policy_rows_show_the_promoted_release_its_note_and_the_breaker(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    root = _root(_page(server, admin))
    rows = {r.select_one(".row__label").text(): r for r in root.select(".release-policy .row")}
    assert set(rows) >= {"Promoted", "Owner note", "Critical release", "Breaker"}
    assert rows["Promoted"].select_one(".row__value").text() == NEW
    note_row = rows["Owner note"]
    assert note_row.select_one(".row__detail").text() == NOTE
    assert note_row.find_all("input") == [] and note_row.find_all("textarea") == []
    assert note_row.find_all("button") == []
    assert re.fullmatch(r"72.h · 0/2 owners failed", rows["Breaker"].select_one(".row__value").text())


def test_the_breaker_row_counts_the_failures_it_has_seen(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    path = firmware_registry.registry_path(server.state_dir, SIM)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["breaker"] = {NEW: {frames[0].mac: {"token": "fail-hash", "at": rps.NOW}}}
    atomic_io.atomic_write(path, json.dumps(document))
    rows = {r.select_one(".row__label").text(): r
            for r in _root(_page(server, admin)).select(".release-policy .row")}
    assert "1/2 owners failed" in rows["Breaker"].select_one(".row__value").text()


def test_the_breaker_row_counts_owners_not_frames(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    path = firmware_registry.registry_path(server.state_dir, SIM)
    with open(path) as fh:
        document = json.load(fh)
    row = {"token": "fail-hash", "at": rps.NOW, "owner": 7}
    document["policy"]["breaker"] = {NEW: {frames[0].mac: row, frames[1].mac: dict(row)}}
    atomic_io.atomic_write(path, json.dumps(document))
    rows = {r.select_one(".row__label").text(): r
            for r in _root(_page(server, admin)).select(".release-policy .row")}
    assert "1/2 owners failed" in rows["Breaker"].select_one(".row__value").text()


def test_the_critical_switch_inside_the_card_flips_the_flag_through_its_own_form(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    root = _root(_page(server, admin))
    form = _forms(root, card.CRITICAL_ROUTE)[0]
    switch = form.find("button", cls="switch")
    assert switch.attrs["role"] == "switch" and switch.attrs["aria-checked"] == "false"
    assert switch.attrs["aria-label"] == "Critical release"
    assert form.find("input", attrs={"name": "critical", "value": "on"})
    assert form.find("input", attrs={"name": "version", "value": NEW})
    assert form.find("input", attrs={"name": "csrf_token"})
    assert "confirm" not in [i.attrs.get("name") for i in form.find_all("input")]
    _promote(server.state_dir, critical=True)
    form = _forms(_root(_page(server, admin)), card.CRITICAL_ROUTE)[0]
    assert form.find("button", cls="switch").attrs["aria-checked"] == "true"
    assert form.find("input", attrs={"name": "critical", "value": "off"})


def test_pause_and_cancel_promotion_are_one_click_forms_with_the_token(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    root = _root(_page(server, admin))
    pause = _forms(root, card.PAUSE_ROUTE)[0]
    clear = _forms(root, card.CLEAR_ROUTE)[0]
    assert _button_texts(pause) == ["Pause"] and _button_texts(clear) == ["Cancel promotion"]
    for form in (pause, clear):
        assert form.find("input", attrs={"name": "csrf_token"})
        assert form.find("input", attrs={"name": "hardware_type", "value": SIM})
        assert form.find_all("input", attrs={"name": "confirm"}) == []
        assert form.attrs["method"] == "post"
    assert pause.find("input", attrs={"name": "version", "value": NEW})
    assert _forms(root, card.RESUME_ROUTE) == []


def test_every_button_is_a_catalogue_button_or_the_switch(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    root = _root(_page(server, admin))
    for button in root.select(".release-policy button"):
        classes = button.attrs["class"].split()
        assert "btn" in classes or "switch" in classes, button.attrs


def test_no_label_of_the_page_is_an_uppercase_voice(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    for node in _root(_page(server, admin)).select(".release-policy .section-label"):
        text = node.text()
        assert text != text.upper()


def test_the_page_never_shows_a_frame_address_or_a_token(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    body = _page(server, admin)
    for frame in frames:
        assert frame.mac not in body and frame.token not in body
    assert not re.search(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}", body)


# --- paused ----------------------------------------------------------------------------


def test_an_administrator_pause_shows_the_pause_and_resume_after_a_confirmation(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    firmware_registry.pause_release(server.state_dir, NEW, now=rps.NOW, hardware_type=SIM)
    root = _root(_page(server, admin))
    cta = _rollout(root)
    assert "Rollout paused" in cta.text() and "update-cta--warn" in cta.attrs["class"]
    assert "rollout--live" not in cta.attrs["class"]
    toast = root.select_one(".toast.toast--docked")
    assert "%s is paused" % NEW in toast.text()
    assert "No more offers, even for frames that already received it" in toast.text()
    resume = _forms(root, card.RESUME_ROUTE)[0]
    assert _button_texts(resume) == ["Resume"]
    assert _forms(root, card.PAUSE_ROUTE) == []
    assert resume.find_all("input", attrs={"name": "confirm"}) == []


def test_a_breaker_pause_says_why_with_the_number_of_owners(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    firmware_registry.pause_release(
        server.state_dir, NEW, now=rps.NOW, hardware_type=SIM, by="breaker",
        reason="early_failures", frames=3)
    root = _root(_page(server, admin))
    cta = _rollout(root)
    assert "Rollout stopped" in cta.text() and "update-cta--error" in cta.attrs["class"]
    toast = root.select_one(".toast.toast--docked")
    assert "Paused automatically" in toast.text()
    assert "3 different owners had a frame fail within 72 h of promotion" in toast.text()
    assert _button_texts(_forms(root, card.RESUME_ROUTE)[0]) == ["Resume and clear the failures"]


def test_a_paused_release_that_is_not_promoted_is_listed_with_its_resume(rig):
    server, admin, _frames = rig
    firmware_registry.pause_release(server.state_dir, OLD, now=rps.NOW, hardware_type=SIM)
    firmware_registry.pause_release(
        server.state_dir, NEW, now=rps.NOW, hardware_type=SIM, by="breaker",
        reason="early_failures", frames=2)
    root = _root(_page(server, admin))
    group = root.select_one(".release-policy-paused")
    rows = {r.select_one(".row__label").text(): r for r in group.select(".row")}
    assert set(rows) == {OLD, NEW}
    assert "Paused by an administrator" in rows[OLD].text()
    assert "Paused automatically after failures for 2 owners" in rows[NEW].text()
    versions = [f.find("input", attrs={"name": "version"}).attrs["value"]
                for f in group.find_all("form")]
    assert sorted(versions) == [OLD, NEW]
    assert all(f.attrs["action"] == card.RESUME_ROUTE for f in group.find_all("form"))


# --- several hardware types ---------------------------------------------------------------


def test_one_hardware_type_shows_no_selector_and_two_show_one_block_and_a_selector(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    root = _root(_page(server, admin))
    assert root.select(".release-policy__type") == []
    assert root.select("nav.release-type-nav") == []
    rps.publish(server.state_dir, OLD, hardware_type=hardware.LEGACY_KEY)
    root = _root(_page(server, admin))
    assert root.select(".release-policy__type") == []
    assert len(root.select(".release-policy")) == 1
    links = root.select("nav.release-type-nav a")
    assert sorted(a.text().split(",")[0] for a in links) == sorted(
        hardware.get_profile(key).label for key in (hardware.LEGACY_KEY, SIM))
    assert sorted(a.attrs["data-type"] for a in links) == sorted((hardware.LEGACY_KEY, SIM))


# --- chips on the release list ---------------------------------------------------------


def _release_list(state_dir):
    ctx = page_context.coerce({"state_dir": state_dir, "root_state_dir": state_dir, "now": rps.NOW})
    registry = firmware_registry.load_registry(state_dir, SIM)
    view = firmware_registry.update_view(
        registry, firmware_registry.load_device_report(state_dir), rps.NOW)
    return parse_html(update_page.update_page(ctx, view, "08:14"))


def _chips(root):
    out = {}
    for item in root.select(".update-item"):
        version = item.select_one(".update-item__version").text()
        out[version] = [p.text() for p in item.select(".update-item__head .banner__pill")]
    return out


def test_release_rows_carry_a_promoted_paused_or_critical_chip_and_nothing_otherwise(rig):
    server, _admin, _frames = rig
    state_dir = server.state_dir
    assert all("Promoted" not in c and "Paused" not in c and "Critical" not in c
               for c in _chips(_release_list(state_dir)).values())
    _promote(state_dir, critical=True)
    firmware_registry.pause_release(state_dir, OLD, now=rps.NOW, hardware_type=SIM)
    chips = _chips(_release_list(state_dir))
    assert "Promoted" in chips[NEW] and "Critical" in chips[NEW]
    assert "Paused" in chips[OLD] and "Promoted" not in chips[OLD]
    assert BENCH not in chips


# --- frames in error ---------------------------------------------------------------------


def _error_group(root):
    groups = [g for g in root.select(".group-block") if "Frames in error" in g.text()]
    assert len(groups) <= 1
    return groups[0] if groups else None


def test_with_no_frame_out_of_attempts_there_is_no_frames_in_error_block(rig):
    server, admin, _frames = rig
    _promote(server.state_dir)
    assert _error_group(_root(_page(server, admin))) is None


def test_a_frame_out_of_attempts_is_listed_with_a_link_to_it_and_a_retry(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    _exhaust(server.state_dir, NEW, frames[2].mac)
    group = _error_group(_root(_page(server, admin)))
    rows = group.select("li.row")
    assert len(rows) == 1
    row = rows[0]
    assert row.select_one(".row__label").text() == "sim-3"
    assert row.select_one("a.row__main").attrs["href"] == (
        "/fleet?frame=%s&view=versions" % frames[2].id)
    assert "%s · 3/3 attempts" % OLD in row.select_one(".row__detail").text()
    forms = _forms(row, card.RETRY_ROUTE)
    assert len(forms) == 1
    form = forms[0]
    assert _button_texts(form) == ["Retry"]
    assert form.find("input", attrs={"name": "frame", "value": frames[2].id})
    assert form.find("input", attrs={"name": "version", "value": NEW})
    assert form.find("input", attrs={"name": "hardware_type", "value": SIM})
    assert form.find("input", attrs={"name": "csrf_token"})
    assert form.find("button").attrs["aria-label"] == "Retry %s" % "sim-3"


def test_only_frames_that_used_their_attempts_are_listed(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    _exhaust(server.state_dir, NEW, frames[2].mac)
    path = firmware_registry.registry_path(server.state_dir, SIM)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["devices"][NEW][frames[0].mac] = {
        "attempts": 2, "last_token": "fail-hash", "last_at": rps.NOW, "installed_at": None}
    atomic_io.atomic_write(path, json.dumps(document))
    group = _error_group(_root(_page(server, admin)))
    assert [r.select_one(".row__label").text() for r in group.select("li.row")] == ["sim-3"]


def test_a_frame_that_caught_up_is_not_in_error_any_more(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    _exhaust(server.state_dir, NEW, frames[2].mac)
    _write_report(server.state_dir, {f.mac: NEW for f in frames})
    assert _error_group(_root(_page(server, admin))) is None


def test_the_block_names_no_address_and_reads_in_french(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    _exhaust(server.state_dir, NEW, frames[2].mac)
    english = _page(server, admin)
    french = _page(server, admin, lang="fr")
    for body in (english, french):
        assert not re.search(r"(?i)\b[0-9a-f]{2}(:[0-9a-f]{2}){5}\b", body)
    group = [g for g in _root(french).select(".group-block") if "Cadres en erreur" in g.text()][0]
    assert "3/3 essais" in group.text()
    assert "Réessayer" in _button_texts(group)
    assert "Frames in error" not in group.text()


# --- French ------------------------------------------------------------------------------


def test_the_french_page_has_no_english_leftover_in_the_card(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    _exhaust(server.state_dir, NEW, frames[2].mac)
    body = _page(server, admin, lang="fr")
    root = _root(body)
    text = root.select_one(".release-policy").text()
    for french in ("Déploiement en cours", "cadres à jour", "à jour", "en attente",
                   "en erreur", "Politique de version", "Promue", "Note pour les propriétaires",
                   "Version critique", "Disjoncteur", "Mettre en pause", "Annuler la promotion"):
        assert french in text, french
    for english in ("Rollout", "frames up to date", "Release policy", "Owner note",
                    "Critical release", "Breaker", "Cancel promotion", "waiting", "in error"):
        assert english not in text, english
    assert re.search(r"72\sh\s·\s0/2\spropriétaires\sen échec", text)
    assert " :" not in text.replace(" :", "")


def test_the_french_promote_form_and_pauses_read_in_french(rig):
    server, admin, _frames = rig
    body = _page(server, admin, lang="fr")
    root = _root(body)
    assert "Aucune version promue" in root.text()
    form = _forms(root, card.RECOMMEND_ROUTE)[0]
    assert "Promouvoir %s" % NEW in _button_texts(form)[0]
    _promote(server.state_dir)
    firmware_registry.pause_release(
        server.state_dir, NEW, now=rps.NOW, hardware_type=SIM, by="breaker",
        reason="early_failures", frames=2)
    text = _root(_page(server, admin, lang="fr")).text()
    for french in ("Déploiement arrêté", "Mise en pause automatique",
                   "Reprendre et effacer les échecs"):
        assert french in text, french
    assert "Paused automatically" not in text


def test_the_french_confirmation_pages_read_in_french(rig):
    server, admin, _frames = rig
    cookie = "%s; %s=fr" % (admin, auth.UI_LANG_COOKIE_NAME)
    page = fx.post(server, cookie, card.RECOMMEND_ROUTE, {"version": NEW, "hardware_type": SIM})[2]
    assert "Promouvoir %s ?" % NEW in page and "Annuler" in page
    assert "Promote" not in page
    firmware_registry.pause_release(
        server.state_dir, NEW, now=rps.NOW, hardware_type=SIM, by="breaker",
        reason="early_failures", frames=2)
    page = fx.post(server, cookie, card.RESUME_ROUTE, {"version": NEW, "hardware_type": SIM})[2]
    assert "Reprendre %s ?" % NEW in page and "efface ces échecs" in page


def test_device_settings_of_a_frame_do_not_change_the_rollout_counts(rig):
    server, admin, frames = rig
    _promote(server.state_dir)
    device_config.save_device_config(frames[0].state_dir, update_mode="ask")
    cta = _rollout(_root(_page(server, admin)))
    assert "1/3 frames up to date" in cta.text()
