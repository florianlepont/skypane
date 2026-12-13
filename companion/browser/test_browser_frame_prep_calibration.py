# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration step on the Prepare a frame page, in a real Chromium: a frame prepared
with the simulated chip goes through the real routes and reaches the calibration step after
the self-test, in the same step bar and above the finished panel.

The device server's first fetch of the calibration screen is stood for by
`frame_calibration.mark_shown` on the same fleet.db, the exact call it makes.

Claims proven here:

- a 7.3 inch frame prepared on the page reaches the step as the current step with the
  finished panel still hidden, asks for the screen, says when the rulers are on the frame,
  and saving the typed window stores it with one audit line, ends the screen, collapses the
  step and shows the finished panel;
- Skip writes no audit line, ends the screen, leaves the grey "not calibrated" line and
  shows the finished panel; it does so too when the routes fail;
- a type that draws on the whole screen settles the step at once and the panel appears as it
  did before, with no request that asks for a screen;
- a self-test that settles as not reported still leads to the step;
- leaving the page, or preparing the next frame, while the screen is asked for or shown
  ends it on the server;
- the step is written in the language of the page.
"""
import json

import pytest

import frame_prep_browser_support as fp
import fleet_console_support as fx
import skypane_frame_set as built
from companion import auth, i18n, prefs
from companion.pages import prepare_calibration_step as step
from server import fleet_db, frame_calibration, frame_window, hardware
from server.firmware import frame_set

pytestmark = pytest.mark.browser

SECOND = hardware.EVALUATION_KEY
WHOLE = hardware.LEGACY_KEY
TAG = fp.RELEASE_TAG
MAC = fp.CHIP_MAC
CALIBRATION = "fetch POST /fleet/prepare/calibration"
STEP = "[data-prepare-step=calibration]"
# The state route is polled every five seconds by the page, so a wait on it is longer.
WAIT_MS = 20000
M = frame_window.Margins


@pytest.fixture
def prepared(new_context, app_server_in_process, tmp_path, monkeypatch):
    """A factory `prepare(hardware_type, lang="en", clock=False, silent=False, **chip)` -> rig:
    a frame of the type registered through the page with the simulated chip, the page waiting
    at the self-test step. A `silent` frame prints nothing on its console, as a release that
    does not report a self-test."""
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    server = app_server_in_process
    make = fp.new_rig_factory(new_context, server, tmp_path)
    built.publish_with_frame_set(server.state_dir, TAG, SECOND, tmp_path / "second")
    flash = frame_set.manifest(server.state_dir, SECOND, TAG)["chip"]["flash_mb"]

    def prepare(hardware_type, lang="en", clock=False, silent=False, **chip):
        prefs.set_request_prefs(lang=lang)
        rig = make(MAC, flashMb=flash, **chip) if hardware_type == SECOND else make(MAC, **chip)
        rig.context.add_cookies([{
            "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
        page = rig.page
        if clock:
            page.clock.install()
        fp.open_page(rig, proceed=False)
        if hardware_type == SECOND:
            page.select_option("#prepare-type", SECOND)
            fp.wait_state(page, "idle")
        fp.press_continue(page)
        if silent:
            fp.play_console(page)
        assert fp.choose_port(rig, "ready") == "ready"
        assert fp.click_prepare_registered(rig) == "done"
        return rig

    return prepare


def _in_fleet(rig, work):
    conn = fleet_db.connect(rig.server.state_dir)
    try:
        return work(conn)
    finally:
        conn.close()


def _mode(rig):
    import time
    return _in_fleet(rig, lambda conn: frame_calibration.calibration_mode(
        conn, MAC, int(time.time())))


def _wait_mode(rig, state, timeout=WAIT_MS):
    """Wait until fleet.db records the calibration screen in `state`. The page's own
    requests are only served while the browser driver is being used, so the wait goes
    through it and not through sleeping."""
    waited = 0
    while _mode(rig).state != state:
        assert waited < timeout, "the screen never became %s (it is %s)" % (
            state, _mode(rig).state)
        rig.page.wait_for_timeout(50)
        waited += 50


def _shown(rig):
    import time
    assert _in_fleet(rig, lambda conn: frame_calibration.mark_shown(
        conn, MAC, int(time.time())))


def _stored(rig):
    return _in_fleet(rig, lambda conn: frame_calibration.margins_for(conn, MAC))


def _audit(rig):
    return fx.audit_rows(rig.server.state_dir, frame_calibration.ACTION_CALIBRATION)


def _state(page):
    return page.locator(STEP).get_attribute("data-calibration-state")


def _wait_calibration(page, *states, timeout=WAIT_MS):
    page.wait_for_function(
        "(wanted) => wanted.includes(document.querySelector('%s')"
        ".dataset.calibrationState)" % STEP, arg=list(states), timeout=timeout)


def _step_states(page):
    return page.locator(".prepare-step").evaluate_all(
        "nodes => nodes.map(node => node.dataset.stepState)")


def _result(page):
    return json.loads(page.evaluate("() => document.getElementById('prepare').dataset"
                                    ".calibrationResult"))


def _to_calibration(rig):
    """Leave the self-test with Skip, which is what a frame that prints nothing allows."""
    rig.page.click("#prepare-selftest-skip")


def _summary(page):
    return page.locator("#prepare-calibration-summary").inner_text()


def _texts(lang):
    prefs.set_request_prefs(lang=lang)
    return {key: i18n.t(message) for key, message in step.SCRIPT_TEXTS.items()}


# ---- the tracer: reach the step, see the rulers shown, save --------------------------------


def test_a_seven_inch_frame_reaches_the_step_and_saving_the_window_shows_the_panel(prepared):
    rig = prepared(SECOND)
    page = rig.page
    texts = _texts("en")
    _to_calibration(rig)

    # The step is the current one, after the self-test, and the panel waits for its end.
    _wait_calibration(page, "waiting", "requested")
    assert _step_states(page) == ["done", "done", "done", "done", "current"]
    assert page.locator(STEP).get_attribute("aria-current") == "step"
    assert page.locator("#prepare-done").is_hidden()
    _wait_mode(rig, frame_calibration.MODE_REQUESTED)
    assert fp.count_in_trace(page, CALIBRATION) == 1

    _shown(rig)
    page.wait_for_function(
        "(text) => document.getElementById('prepare-calibration-status').textContent === text",
        arg=texts["calibration_showing"], timeout=WAIT_MS)
    assert _state(page) == "showing"
    assert page.locator("#prepare-done").is_hidden()

    for side, value in {"left": 40, "top": 20, "right": 44, "bottom": 6}.items():
        page.fill("#prepare-calibration-" + side, str(value))
    page.click("#prepare-calibration-save")
    page.locator("#prepare-done").wait_for(state="visible", timeout=WAIT_MS)

    assert _stored(rig) == M(40, 20, 44, 6)
    assert _mode(rig).state == frame_calibration.MODE_OFF
    (line,) = _audit(rig)
    assert json.loads(line["detail"])["new"] == [40, 20, 44, 6]
    assert _state(page) == "saved"
    assert _step_states(page) == ["done", "done", "done", "done", "done"]
    assert _summary(page) == "Calibrated: left 40, top 20, right 44, bottom 6"
    assert _result(page) == {"outcome": "saved", "margins": [40, 20, 44, 6]}
    assert page.locator("#prepare-label-link").is_visible()
    assert page.locator("#prepare-another").is_visible()


# ---- skip, the whole-screen type, no self-test, failures -----------------------------------


def test_skip_leaves_the_grey_line_writes_no_audit_line_and_shows_the_panel(prepared):
    rig = prepared(SECOND)
    page = rig.page
    texts = _texts("en")
    _to_calibration(rig)
    _wait_mode(rig, frame_calibration.MODE_REQUESTED)

    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=WAIT_MS)

    assert _state(page) == "skipped"
    assert _summary(page) == texts["calibration_skipped"] == (
        "Not calibrated: uses the window of its type")
    assert _result(page) == {"outcome": "skipped"}
    assert _audit(rig) == [] and _stored(rig) is None
    _wait_mode(rig, frame_calibration.MODE_OFF)
    assert page.locator("#prepare-label-link").is_visible()
    # The next frame is never blocked: its preparation starts from a clean step.
    page.click("#prepare-another")
    fp.wait_registered(page, "idle")
    assert _state(page) is None and page.locator("#prepare-done").is_hidden()


def test_a_whole_screen_type_settles_at_once_and_asks_for_nothing(prepared):
    rig = prepared(WHOLE)
    page = rig.page
    texts = _texts("en")
    _to_calibration(rig)

    page.locator("#prepare-done").wait_for(state="visible", timeout=WAIT_MS)

    assert _state(page) == "not_needed"
    assert _summary(page) == texts["calibration_not_needed"]
    assert _result(page) == {"outcome": "not_needed"}
    assert _step_states(page) == ["done", "done", "done", "done", "done"]
    assert fp.count_in_trace(page, CALIBRATION) == 0, "no screen was asked for"
    assert _mode(rig).state == frame_calibration.MODE_OFF
    assert _audit(rig) == []
    assert page.locator("#prepare-label-link").is_visible()


def test_a_self_test_that_is_not_reported_still_leads_to_the_calibration_step(prepared):
    rig = prepared(SECOND, clock=True, silent=True)
    page = rig.page
    page.wait_for_function(
        "() => window.__fakeChip.snapshot().console.events.some((e) => e.type === 'open')")
    page.clock.run_for(16000)
    page.wait_for_function(
        "() => document.querySelector('[data-prepare-step=\"selftest\"]')"
        ".dataset.selftestState === 'not_reported'", timeout=WAIT_MS)
    assert page.locator("#prepare-done").is_hidden()

    page.click("#prepare-selftest-done")

    _wait_calibration(page, "waiting", "requested")
    assert page.locator("#prepare-done").is_hidden()
    assert json.loads(page.evaluate(
        "() => document.getElementById('prepare').dataset.selftestResult"))[
            "outcome"] == "not_reported"
    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=WAIT_MS)
    assert _state(page) == "skipped"


def test_with_the_routes_failing_skip_still_leads_to_the_panel(prepared):
    rig = prepared(SECOND)
    page = rig.page
    texts = _texts("en")
    page.route("**/fleet/prepare/calibration*", lambda route: route.abort())
    _to_calibration(rig)

    page.wait_for_function(
        "(text) => document.getElementById('prepare-calibration-status').textContent === text"
        " || document.getElementById('prepare-calibration-notice').textContent === text",
        arg=texts["calibration_unavailable"], timeout=WAIT_MS)
    assert page.locator("#prepare-done").is_hidden()
    assert page.locator("#prepare-calibration-skip").is_enabled()

    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=WAIT_MS)

    assert _state(page) == "skipped"
    assert _audit(rig) == [] and _stored(rig) is None


# ---- leaving the page or preparing the next frame ------------------------------------------


def test_preparing_the_next_frame_ends_the_screen_on_the_server_first(prepared):
    rig = prepared(SECOND)
    page = rig.page
    _to_calibration(rig)
    _wait_mode(rig, frame_calibration.MODE_REQUESTED)
    # The next-frame control is behind the finished panel, which this step holds back, so
    # the script's own path is driven directly.
    assert page.locator("#prepare-another").is_hidden()

    page.evaluate("() => document.getElementById('prepare-another').click()")

    _wait_mode(rig, frame_calibration.MODE_OFF)
    fp.wait_registered(page, "idle")
    assert _state(page) is None
    assert page.locator("#prepare-done").is_hidden()
    assert _audit(rig) == [] and _stored(rig) is None


def test_leaving_the_page_while_the_rulers_are_shown_ends_the_screen_on_the_server(prepared):
    rig = prepared(SECOND)
    page = rig.page
    _to_calibration(rig)
    _wait_mode(rig, frame_calibration.MODE_REQUESTED)
    _shown(rig)
    assert _mode(rig).state == frame_calibration.MODE_SHOWING

    page.goto("about:blank")

    _wait_mode(rig, frame_calibration.MODE_OFF)
    assert _audit(rig) == [] and _stored(rig) is None


# ---- French --------------------------------------------------------------------------------


def test_the_step_is_in_french_on_a_french_page(prepared):
    rig = prepared(SECOND, lang="fr")
    page = rig.page
    french = _texts("fr")
    english = _texts("en")
    prefs.set_request_prefs(lang="fr")
    _to_calibration(rig)

    page.wait_for_function(
        "(text) => document.getElementById('prepare-calibration-status').textContent === text",
        arg=french["calibration_waiting"], timeout=WAIT_MS)
    assert french["calibration_waiting"] != english["calibration_waiting"]
    assert page.locator("#prepare-calibration-skip").inner_text() == "Passer"

    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=WAIT_MS)
    assert _summary(page) == french["calibration_skipped"]
    assert french["calibration_skipped"] != english["calibration_skipped"]
