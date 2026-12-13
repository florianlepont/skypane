# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration step's controller, in a real Chromium, on the step's own markup and the
real calibration routes of the preparation page.

The real Prepare a frame page is served to a signed-in administrator, which gives the
step its anti-forgery token and the page's policy. The markup that
`calibration_step_html` renders in Python is inserted into the step list (no page renders it
yet), the served controller is imported by address and begun with a host whose requests
carry the page's token the way the page's own post helper does. The frame is committed
through the real preparation route, so the label id, the pending row and the audit log are
the real ones; the device server's first fetch of the screen is stood for by
`frame_calibration.mark_shown` on the same fleet.db, the exact call it makes.

Claims proven here:

- the controller asks for the calibration screen as soon as it begins, says the frame has
  not made contact, then that it has, then that the rulers are on the frame;
- the four fields start from the type's window, and Save stores what was typed, ends the
  screen, writes one audit line and reports the four numbers.
"""
import json

import pytest

import frame_prep_browser_support as fp
import fleet_console_support as fx
import skypane_frame_set as built
from companion import auth, i18n, prefs
from companion.console import prepare as console_prepare
from companion.console import prepare_calibration as route
from companion.pages import prepare_calibration_step as step
from server import fleet_db, frame_calibration, frame_window, hardware

pytestmark = pytest.mark.browser

SECOND = hardware.EVALUATION_KEY
WHOLE = hardware.LEGACY_KEY
TAG = fp.RELEASE_TAG
SECRET_HASH = "cd" * 32
MAC = "02:00:00:00:00:07"
WHOLE_MAC = "02:00:00:00:00:08"
POLL_MS = 150
WAIT_MS = 5000
M = frame_window.Margins

_RIG_JS = """async (config) => {
  const { createCalibrationStep } = await import("/static/frame-prep/calibration-step.js");
  const csrf = document.querySelector('input[name="csrf_token"]').value;
  const rig = { requests: [], results: [], failures: {}, texts: config.texts };
  const answer = async (response) => {
    let body = null;
    try { body = await response.json(); } catch (error) { body = null; }
    return { status: response.status, body };
  };
  const host = {
    now: () => Date.now(),
    setTimer: (callback, ms) => setTimeout(callback, ms),
    clearTimer: (handle) => clearTimeout(handle),
    async get(url) {
      rig.requests.push({ method: "GET", url });
      const response = await fetch(url, { credentials: "same-origin", cache: "no-store" });
      return answer(response);
    },
    async post(url, fields, options) {
      rig.requests.push({ method: "POST", url, fields: { ...fields } });
      const body = new URLSearchParams(fields);
      body.set("csrf_token", csrf);
      const response = await fetch(url, {
        method: "POST", body, credentials: "same-origin", cache: "no-store", ...options });
      return answer(response);
    },
    result(report) { rig.results.push(JSON.parse(JSON.stringify(report))); },
  };
  rig.step = createCalibrationStep({
    texts: config.texts, urls: config.urls, host, pollMs: config.pollMs });
  window.__rig = rig;
}"""

_VIEW_JS = """() => {
  const id = (name) => document.getElementById("prepare-calibration-" + name);
  const root = document.querySelector('[data-prepare-step="calibration"]');
  const part = (name) => ({ hidden: id(name).hidden, text: id(name).textContent });
  const buttons = {};
  for (const name of ["save", "again", "skip"]) {
    buttons[name] = { hidden: id(name).hidden, disabled: id(name).disabled };
  }
  return {
    state: root.dataset.calibrationState === undefined ? null : root.dataset.calibrationState,
    stepState: root.dataset.stepState, current: root.getAttribute("aria-current"),
    status: part("status"), later: part("later"), notice: part("notice"),
    summary: id("summary").textContent,
    values: Object.fromEntries(["left", "top", "right", "bottom"].map(
      (side) => [side, id(side).value])),
    refusals: Object.fromEntries(["left", "top", "right", "bottom", "window"].map(
      (key) => [key, part(key + "-error")])),
    buttons, stepText: root.textContent,
  };
}"""


@pytest.fixture
def rig_of(new_context, app_server_in_process, tmp_path, monkeypatch):
    """A factory of (page, server, cookie): the real Prepare page with the step's markup
    inserted and the controller built over the real routes, for a server that holds a
    release of the 7.3 inch type and of the whole-screen type."""
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    server = app_server_in_process
    make = fp.new_rig_factory(new_context, server, tmp_path)
    built.publish_with_frame_set(server.state_dir, TAG, SECOND, tmp_path / "second")
    cookie = fx.admin_cookie(server.state_dir)

    def open_step(lang="en", **config):
        prefs.set_request_prefs(lang=lang)
        rig = make()
        rig.context.add_cookies([{
            "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
        fp.open_page(rig, proceed=False)
        texts = {key: i18n.t(message) for key, message in step.SCRIPT_TEXTS.items()}
        rig.page.evaluate(
            "(html) => document.querySelector('.pair-steps').insertAdjacentHTML('beforeend', html)",
            step.calibration_step_html())
        urls = {"calibrationPrefix": route.CALIBRATION_PREFIX,
                "calibrationUrl": route.CALIBRATION_PATH,
                "statusPrefix": console_prepare.STATUS_PREFIX}
        rig.page.evaluate(_RIG_JS, {
            "texts": texts, "urls": urls, "pollMs": config.pop("poll_ms", POLL_MS), **config})
        return rig.page, server, cookie, texts

    return open_step


def _prepare(server, cookie, mac=MAC, hardware_type=SECOND):
    """Commit a frame through the real preparation route; returns its label id."""
    form = {"mac": mac, "hardware_type": hardware_type, "release": TAG,
            "secret_sha256": SECRET_HASH}
    status, _headers, body = fx.post(server, cookie, console_prepare.COMMIT_PATH, form)
    assert status == 200
    return json.loads(body)["label_id"]


def _in_fleet(server, work):
    conn = fleet_db.connect(server.state_dir)
    try:
        return work(conn)
    finally:
        conn.close()


def _mode(server, mac=MAC):
    import time
    return _in_fleet(server, lambda conn: frame_calibration.calibration_mode(
        conn, mac, int(time.time())))


def _wait_mode(page, server, state, mac=MAC, timeout=WAIT_MS):
    """Wait until fleet.db records the calibration screen in `state`. The page's own
    requests are only served while the browser driver is being used, so the wait is made
    through it and not by sleeping."""
    waited = 0
    while _mode(server, mac).state != state:
        assert waited < timeout, "the screen never became %s" % state
        page.wait_for_timeout(50)
        waited += 50


def _stored(server, mac=MAC):
    return _in_fleet(server, lambda conn: frame_calibration.margins_for(conn, mac))


def _contact(server, mac=MAC):
    """What the device server records when the frame first calls."""
    import time

    def touch(conn):
        pending = fleet_db.get_pending_by_mac(conn, mac)
        assert fleet_db.touch_pending(conn, str(pending["id"]), int(time.time()), None, "1.2.2")
        conn.commit()
    _in_fleet(server, touch)


def _shown(server, mac=MAC):
    import time
    assert _in_fleet(server, lambda conn: frame_calibration.mark_shown(
        conn, mac, int(time.time())))


def _view(page):
    return page.evaluate(_VIEW_JS)


def _run(page, body, arg=None):
    return page.evaluate("(arg) => { const rig = window.__rig; " + body + " }", arg)


def _begin(page, label):
    _run(page, "rig.step.begin(arg);", label)


def _wait_status(page, text, timeout=WAIT_MS):
    page.wait_for_function(
        "(text) => document.getElementById('prepare-calibration-status').textContent === text",
        arg=text, timeout=timeout)


def _wait_results(page, count=1, timeout=WAIT_MS):
    page.wait_for_function(
        "(count) => window.__rig.results.length >= count", arg=count, timeout=timeout)


def _requests(page):
    return _run(page, "return rig.requests;")


def _results(page):
    return _run(page, "return rig.results;")


def _type(page, values):
    for side, value in values.items():
        page.fill("#prepare-calibration-" + side, str(value))


def _calibration_audit(server):
    return fx.audit_rows(server.state_dir, frame_calibration.ACTION_CALIBRATION)


# ---- the tracer: ask, see it shown, save ------------------------------------------------


def test_asks_for_the_screen_at_once_and_says_when_the_rulers_are_on_the_frame(rig_of):
    page, server, cookie, texts = rig_of()
    label = _prepare(server, cookie)

    _begin(page, label)
    _wait_status(page, texts["calibration_waiting"])
    view = _view(page)

    assert view["stepState"] == "current" and view["current"] == "step"
    assert view["state"] == "waiting" and not view["later"]["hidden"]
    _wait_mode(page, server, frame_calibration.MODE_REQUESTED)
    start = [r for r in _requests(page) if r["method"] == "POST"]
    assert [r["fields"] for r in start] == [{"label_id": label, "action": "start"}]
    assert list(_view(page)["values"].values()) == [
        str(count) for count in frame_window.default_margins(hardware.REGISTRY[SECOND])]

    _contact(server)
    _wait_status(page, texts["calibration_requested"])
    assert _view(page)["later"]["hidden"]

    _shown(server)
    _wait_status(page, texts["calibration_showing"])
    assert _view(page)["state"] == "showing"


def test_save_stores_the_typed_window_ends_the_screen_and_reports_it(rig_of):
    page, server, cookie, texts = rig_of()
    label = _prepare(server, cookie)
    _begin(page, label)
    _wait_mode(page, server, frame_calibration.MODE_REQUESTED)
    _shown(server)
    _wait_status(page, texts["calibration_showing"])

    _type(page, {"left": 40, "top": 20, "right": 44, "bottom": 6})
    page.click("#prepare-calibration-save")
    _wait_results(page)

    assert _results(page) == [{"outcome": "saved", "margins": [40, 20, 44, 6]}]
    assert _stored(server) == M(40, 20, 44, 6)
    assert _mode(server).state == frame_calibration.MODE_OFF
    (audit,) = _calibration_audit(server)
    assert json.loads(audit["detail"])["new"] == [40, 20, 44, 6]
    view = _view(page)
    assert view["state"] == "saved" and view["stepState"] == "done"
    assert view["summary"] == "Calibrated: left 40, top 20, right 44, bottom 6"
    assert all(button["hidden"] for button in view["buttons"].values())
    saves = [r["fields"] for r in _requests(page)
             if r["method"] == "POST" and r["fields"]["action"] == "save"]
    assert saves == [{"label_id": label, "action": "save",
                      "left": "40", "top": "20", "right": "44", "bottom": "6"}]
