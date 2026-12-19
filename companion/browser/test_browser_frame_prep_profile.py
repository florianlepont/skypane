# SPDX-License-Identifier: AGPL-3.0-only
"""The frame's profile on the Prepare a frame page, in a real Chromium against the
real companion routes and a simulated ESP32-S3: Continue waits for a profile
someone picked, the collapsed first step names it, Back keeps it, the commit
carries it and the server stores it, the next frame starts with none chosen,
and a refusal for a missing profile says what to do. The reset page has no
profile and sends none."""
import json
import urllib.parse

import pytest

import frame_prep_browser_support as fp
from companion import auth
from server import fleet_db, frame_profile

pytestmark = pytest.mark.browser

PROFILE = "#prepare-profile"
CONTINUE = "#prepare-continue"
COMMIT_ROUTE = "**/fleet/prepare/commit"
VERSION = fp.RELEASE_TAG.removeprefix("fw-v")
# The fake port is an own property of navigator; Chromium's is on the prototype.
_REMOVE_SERIAL = "delete navigator.serial; delete Navigator.prototype.serial;"


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _active_steps(page):
    return page.locator('.prepare-step[aria-current="step"]').evaluate_all(
        "nodes => nodes.map(node => node.dataset.prepareStep)")


def _stored_profile(state_dir, mac):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return fleet_db.meta_get(conn, frame_profile.PROFILE_META_PREFIX + mac)
    finally:
        conn.close()


def _commit_forms(rig):
    return [dict(urllib.parse.parse_qsl(r.post_data or ""))
            for r in rig.requests if r.url.endswith("/fleet/prepare/commit")]


def test_continue_waits_for_a_profile_someone_picked(start):
    rig = start()
    page = rig.page
    fp.open_page(rig, proceed=False)
    assert page.locator(PROFILE).input_value() == ""
    assert page.locator(PROFILE).is_enabled()
    assert page.locator(CONTINUE).is_disabled()
    page.select_option(PROFILE, "plane")
    assert page.locator(CONTINUE).is_enabled()
    assert rig.watch.page_errors == []


def test_the_profile_is_off_with_the_pickers_in_a_browser_that_cannot_flash(start):
    rig = start()
    rig.context.add_init_script(script=_REMOVE_SERIAL)
    fp.open_page(rig, "unsupported", proceed=False)
    page = rig.page
    assert page.locator("#prepare-type").is_disabled()
    assert page.locator(PROFILE).is_disabled()
    assert page.locator(CONTINUE).is_disabled()


@pytest.mark.parametrize("profile, lang, line", [
    ("both", "en", "Setup · 13.3 in frame (EE02), Both, version %s" % VERSION),
    ("plane", "fr", "Configuration · Cadre 13,3 pouces (EE02), Avion, version %s" % VERSION),
    ("photo", "en", "Setup · 13.3 in frame (EE02), Photo, version %s" % VERSION),
])
def test_the_collapsed_first_step_names_the_profile_without_the_testers_words(
        start, profile, lang, line):
    rig = start()
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])
    fp.open_page(rig, proceed=False)
    fp.press_continue(rig.page, profile)
    done = rig.page.locator(".prepare-step[data-prepare-step=type] .prepare-step__done")
    assert " ".join(done.inner_text().split()) == line


def test_back_to_the_first_step_keeps_the_chosen_profile(start):
    rig = start()
    page = rig.page
    fp.open_page(rig, proceed=False)
    fp.press_continue(page, "photo")
    page.click("#prepare-back-type")
    assert _active_steps(page) == ["type"]
    assert page.locator(PROFILE).input_value() == "photo"
    assert page.locator(CONTINUE).is_enabled()


def test_the_commit_carries_the_profile_and_the_server_stores_it(start):
    rig = start()
    page = rig.page
    fp.open_page(rig, proceed=False)
    fp.press_continue(page, "photo")
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"
    (form,) = _commit_forms(rig)
    assert form["profile"] == "photo"
    assert _stored_profile(rig.server.state_dir, fp.CHIP_MAC) == "photo"


def test_the_next_frame_starts_with_no_profile_chosen(start):
    rig = start()
    page = rig.page
    fp.open_page(rig, proceed=False)
    fp.press_continue(page, "both")
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"
    page.click("#prepare-another")
    fp.wait_state(page, "idle")

    assert _active_steps(page) == ["type"]
    assert page.locator(PROFILE).input_value() == ""
    assert page.locator(PROFILE).is_enabled()
    assert page.locator(CONTINUE).is_disabled()
    assert page.locator("#prepare-done").is_hidden()
    assert page.locator("#prepare-type").input_value() == fp.LIVE_TYPE
    assert page.locator("#prepare-release").input_value() == fp.RELEASE_TAG


@pytest.mark.parametrize("lang, title, sentence", [
    ("en", "Not prepared", "Choose the frame's profile, then try again."),
    ("fr", "Non préparé", "Choisissez le profil du cadre, puis réessayez."),
])
def test_a_refusal_for_the_profile_says_what_to_do(start, lang, title, sentence):
    rig = start()
    page = rig.page
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])
    fp.open_page(rig, proceed=False)
    fp.press_continue(page)
    assert fp.choose_port(rig, "ready") == "ready"
    page.route(COMMIT_ROUTE, lambda route: route.fulfill(
        status=400, content_type="application/json", body=json.dumps({"error": "profile"})))
    assert fp.click_prepare(rig) == "failed"
    alert = page.locator("#prepare-alert")
    assert alert.is_visible()
    text = alert.inner_text()
    assert title in text and sentence in text


def test_the_reset_page_has_no_profile_and_its_continue_needs_none(start):
    rig = start()
    page = rig.page
    page.goto(rig.server.url("/fleet/reset"))
    fp.wait_state(page, "idle")
    assert page.locator(PROFILE).count() == 0
    assert page.locator(CONTINUE).is_enabled()
    fp.press_continue(page)
    assert _active_steps(page) == ["port"]
