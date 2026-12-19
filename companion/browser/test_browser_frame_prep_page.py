# SPDX-License-Identifier: AGPL-3.0-only
"""The Prepare a frame page's own markup in a real Chromium: it reads and fits
a phone with scripts blocked (the steps are listed as text), the step in
progress is the only one open and its badge shows it, the hardware type's name
among the step-3 rows follows the type that is chosen, and the optional pack
note reaches the commit only when it was filled in.

The flow itself (the chip, the write, the verification) is covered by the other
frame-preparation browser tests."""
import json
import urllib.parse

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
import skypane_frame_set as built
from companion import auth
from server import fleet_db, hardware

pytestmark = pytest.mark.browser

LIVE = hardware.LEGACY_KEY
SECOND = hardware.EVALUATION_KEY
STEP_NAMES = ["type", "port", "check", "selftest", "calibration"]


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _static_page(new_context, server, lang="en", theme="light", viewport=None):
    """The page opened with scripts blocked."""
    context = new_context(
        java_script_enabled=False, color_scheme=theme,
        viewport=viewport or {"width": 1280, "height": 900})
    name, value = fx.admin_cookie(server.state_dir).split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": server.base_url(),
         "httpOnly": True, "sameSite": "Strict"},
        {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    page.goto(server.url("/fleet/prepare"))
    return page


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_works_without_scripts_and_fits_a_phone(new_context, start, lang):
    rig = start()
    page = _static_page(
        new_context, rig.server, lang=lang, viewport={"width": 360, "height": 740})

    # The width check retries until the page has settled (stylesheets applied,
    # entrance motion over) instead of reading one frame; a real overflow
    # never settles and fails after the timeout.
    page.wait_for_function("() => document.documentElement.scrollWidth <= window.innerWidth")
    assert page.locator("noscript").count() == 1
    assert "JavaScript" in page.locator("main").inner_text()
    steps = page.locator(".prepare-step")
    assert steps.evaluate_all("nodes => nodes.map(n => n.dataset.prepareStep)") == STEP_NAMES
    # Only the first step is drawn; the notice lists all five with what each asks.
    assert steps.nth(0).locator("h2").is_visible()
    assert not any(steps.nth(index).is_visible() for index in (1, 2, 3, 4))
    listed = page.locator(".prepare-noscript-steps li")
    assert listed.count() == 5 and all(item.is_visible() for item in listed.all())
    assert page.locator("#prepare-continue").is_disabled()
    assert page.locator("#prepare-connect").is_disabled()
    assert page.locator("#prepare-go").is_disabled()


def test_the_step_in_progress_is_marked_for_assistive_technology_and_for_the_eye(
        new_context, start):
    rig = start()
    page = _static_page(new_context, rig.server)

    marked = page.locator('.prepare-step[aria-current="step"]')
    assert marked.count() == 1 and marked.get_attribute("data-prepare-step") == "type"
    badge = "(sel) => getComputedStyle(document.querySelector(sel)).backgroundColor"
    current = page.evaluate(badge, '.prepare-step[aria-current="step"] .prepare-step__badge')
    later = page.evaluate(badge, '.prepare-step[data-step-state="later"] .prepare-step__badge')
    assert current != later, "the open step's badge is filled"
    display = "(sel) => getComputedStyle(document.querySelector(sel)).display"
    assert page.evaluate(display, '.prepare-step[data-step-state="later"]') == "none"
    assert page.evaluate(display, '.prepare-step[aria-current="step"]') != "none"


def test_the_address_error_disables_the_flow_in_the_browser(new_context, start):
    from companion.console import prepare as console_prepare
    rig = start()
    rig.server.apply_env({console_prepare.DEVICE_BASE_URL_ENV: None})
    page = rig.page
    page.goto(rig.server.url("/fleet/prepare"))

    assert page.locator("#prepare-address-error").is_visible()
    assert page.locator("#prepare-connect").is_disabled()
    assert page.locator("#prepare-go").is_disabled()
    assert page.locator("#prepare-type").is_disabled()
    # The script is not loaded, so nothing ever enables a control.
    page.wait_for_timeout(500)
    assert page.locator("#prepare").get_attribute("data-state") is None
    assert page.locator("#prepare-connect").is_disabled()


def test_the_type_name_among_the_step_three_rows_follows_the_chosen_type(
        start, tmp_path):
    rig = start()
    rig.server.apply_env({hardware.SECOND_ENV_VAR: "1"})
    built.publish_with_frame_set(rig.server.state_dir, "fw-v1.2.2", SECOND, tmp_path / "second")
    fp.open_page(rig, proceed=False)
    page = rig.page
    assert page.locator("#prepare-type-name").inner_text() == hardware.REGISTRY[LIVE].label

    page.select_option("#prepare-type", SECOND)
    fp.wait_state(page, "idle")

    assert page.locator("#prepare-type-name").inner_text() == hardware.REGISTRY[SECOND].label
    assert page.locator("#prepare-type").input_value() == SECOND
    # Step 1 collapses to the chosen type and release; step 3 lists the type.
    fp.press_continue(page)
    assert page.locator("#prepare-summary-type").inner_text() == (
        "7.3 in frame (EE04), Plane, version %s" % fp.RELEASE_TAG.removeprefix("fw-v"))
    assert fp.choose_port(rig, "ready") == "ready"
    assert page.locator("#prepare-type-name").is_visible()
    assert page.locator("#prepare-type-name").inner_text() == hardware.REGISTRY[SECOND].label


def _commit_body(rig):
    commits = [r for r in rig.requests if r.url.endswith("/fleet/prepare/commit")]
    assert len(commits) == 1
    return urllib.parse.parse_qs(commits[0].post_data)


def _stored_record(state_dir):
    (record,) = fp.prepared_records(state_dir)
    conn = fleet_db.connect(state_dir)
    try:
        stored = json.loads(fleet_db.meta_get(conn, "frame_prep:" + record.mac))
        return record, stored
    finally:
        conn.close()


def test_the_commit_carries_no_note_and_the_pack_capacity_is_recorded(start):
    rig = start()
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    assert rig.page.locator("#prepare-note").count() == 0
    assert fp.click_prepare(rig) == "done"

    assert "note" not in _commit_body(rig)
    record, stored = _stored_record(rig.server.state_dir)
    assert "pack_note" not in stored
    assert record.pack_nominal_mah == hardware.get_profile(LIVE).pack.nominal_mah
