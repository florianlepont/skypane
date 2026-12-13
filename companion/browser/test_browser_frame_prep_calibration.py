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
