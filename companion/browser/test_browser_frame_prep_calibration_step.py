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
  screen, writes one audit line and reports the four numbers;
- Skip ends the screen, writes no audit line and says nothing alarming, whatever state the
  step is in and whatever failed; a type that draws on the whole screen is never asked for
  anything; every refusal of the routes is shown in plain words, by field when it is one;
- the step shows each state with the words the page ships, in both languages, and
  destroy() leaves no timer and no request behind.

The states and the failures are driven through a scripted host (a clock the test advances
and answers it chooses) over the same markup; the claims about fleet.db and the audit log
use the real routes.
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

_SCRIPTED_JS = """async (config) => {
  const { createCalibrationStep } = await import("/static/frame-prep/calibration-step.js");
  const clock = { now: 1000000 };
  let timerId = 0;
  let timers = [];
  const rig = {
    texts: config.texts, clock, requests: [], results: [], gates: {}, opens: {},
    setTimers: 0, clears: 0,
    reply: {
      state: { status: 200, body: { takes_window: true, mode: "off", until: null,
                                    margins: null, type_margins: [48, 30, 50, 2] } },
      contact: { status: 200, body: { state: "waiting" } },
      start: { status: 200, body: { mode: "requested", until: 5400 } },
      finish: { status: 200, body: { mode: "off", until: null } },
      save: { status: 200, body: { margins: [40, 20, 44, 6], mode: "off" } },
    },
  };
  const settle = async () => { for (let turn = 0; turn < 60; turn += 1) await Promise.resolve(); };
  async function answer(kind, request) {
    rig.requests.push({ kind, ...request });
    if (rig.gates[kind]) await rig.gates[kind];
    const reply = rig.reply[kind];
    if (reply.fail) throw new Error("the network failed");
    // The scripted route remembers what it was told, as the real one does.
    const stateBody = rig.reply.state.body;
    if (reply.status === 200 && stateBody && stateBody.takes_window) {
      if (kind === "start") { stateBody.mode = reply.body.mode; stateBody.until = reply.body.until; }
      if (kind === "finish" || kind === "save") { stateBody.mode = "off"; stateBody.until = null; }
    }
    return JSON.parse(JSON.stringify(reply));
  }
  const host = {
    now: () => clock.now,
    setTimer(callback, ms) {
      timerId += 1;
      timers.push({ id: timerId, at: clock.now + ms, callback });
      rig.setTimers += 1;
      return timerId;
    },
    clearTimer(id) {
      rig.clears += 1;
      timers = timers.filter((timer) => timer.id !== id);
    },
    get(url) {
      return answer(url.startsWith(config.urls.calibrationPrefix) ? "state" : "contact", { url });
    },
    post(url, fields, options) {
      return answer(fields.action, { url, fields: { ...fields }, keepalive: !!(options && options.keepalive) });
    },
    result(report) { rig.results.push(JSON.parse(JSON.stringify(report))); },
  };
  rig.step = createCalibrationStep({
    texts: config.texts, urls: config.urls, host, pollMs: config.pollMs });
  rig.hold = (kind) => { rig.gates[kind] = new Promise((resolve) => { rig.opens[kind] = resolve; }); };
  rig.release = (kind) => { const open = rig.opens[kind]; rig.gates[kind] = null; open(); };
  rig.settle = settle;
  rig.pending = () => timers.length;
  rig.advance = async (ms) => {
    const end = clock.now + ms;
    for (let turns = 0; ; turns += 1) {
      if (turns > 1000) throw new Error("a timer keeps firing without moving the deadline");
      await settle();
      const due = timers.filter((timer) => timer.at <= end).sort((a, b) => a.at - b.at)[0];
      if (!due) break;
      clock.now = Math.max(clock.now, due.at);
      timers = timers.filter((timer) => timer !== due);
      due.callback();
    }
    clock.now = end;
    await settle();
  };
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


SCRIPTED_LABEL = "11111111-2222-4333-8444-555555555555"
SCRIPTED_POLL_MS = 5000


@pytest.fixture
def scripted_of(new_context, app_server_in_process, tmp_path):
    """A factory of (page, texts): the real Prepare page with the step's markup inserted and
    the controller built over a scripted host and a clock the test advances."""
    server = app_server_in_process
    make = fp.new_rig_factory(new_context, server, tmp_path)

    def open_step(lang="en"):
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
        rig.page.evaluate(_SCRIPTED_JS, {
            "texts": texts, "urls": urls, "pollMs": SCRIPTED_POLL_MS})
        return rig.page, texts

    return open_step


def _prepare(server, cookie, mac=MAC, hardware_type=SECOND):
    """Commit a frame through the real preparation route; returns its label id."""
    form = {"mac": mac, "hardware_type": hardware_type, "release": TAG,
            "secret_sha256": SECRET_HASH, "profile": "plane"}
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


# ---- the states, over a scripted host -----------------------------------------------------


def _s(page, body, arg=None):
    return _run(page, body, arg)


def _begin_scripted(page):
    _s(page, "rig.step.begin(arg); await rig.settle();", SCRIPTED_LABEL)


def _advance(page, ms):
    page.evaluate("(ms) => window.__rig.advance(ms)", ms)


def _settle(page):
    page.evaluate("() => window.__rig.settle()")


def _reply(page, kind, value):
    _s(page, "rig.reply[arg.kind] = arg.value;", {"kind": kind, "value": value})


def _kinds(page):
    return _s(page, "return rig.requests.map((request) => request.kind);")


def _visible_alerts(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-prepare-step=\"calibration\"] [role=\"alert\"]')]"
        ".filter((element) => !element.hidden).map((element) => element.textContent)")


def _scripted_begun(scripted_of, lang="en"):
    page, texts = scripted_of(lang)
    page.evaluate(
        "async (label) => { window.__rig.step.begin(label); await window.__rig.settle(); }",
        SCRIPTED_LABEL)
    return page, texts


def test_before_the_first_contact_the_step_says_so_and_keeps_skip(scripted_of):
    page, texts = _scripted_begun(scripted_of)
    view = _view(page)

    assert view["state"] == "waiting"
    assert view["status"] == {"hidden": False, "text": texts["calibration_waiting"]}
    assert view["later"] == {"hidden": False, "text": texts["calibration_later"]}
    assert not view["buttons"]["skip"]["hidden"] and not view["buttons"]["skip"]["disabled"]
    assert not view["buttons"]["save"]["hidden"] and view["buttons"]["again"]["hidden"]
    assert view["notice"]["hidden"] and _visible_alerts(page) == []
    assert _kinds(page) == ["state", "contact", "start"]


def test_the_step_follows_contact_showing_and_the_end_and_run_again_asks_again(scripted_of):
    page, texts = _scripted_begun(scripted_of)

    _reply(page, "contact", {"status": 200, "body": {"state": "seen", "fw_version": "1.2.2"}})
    _advance(page, SCRIPTED_POLL_MS)
    view = _view(page)
    assert view["state"] == "requested" and view["later"]["hidden"]
    assert view["status"]["text"] == texts["calibration_requested"]

    _reply(page, "state", {"status": 200, "body": {
        "takes_window": True, "mode": "showing", "until": 1800, "margins": None,
        "type_margins": [48, 30, 50, 2]}})
    _advance(page, SCRIPTED_POLL_MS)
    assert _view(page)["status"]["text"] == texts["calibration_showing"]

    _reply(page, "state", {"status": 200, "body": {
        "takes_window": True, "mode": "off", "until": None, "margins": None,
        "type_margins": [48, 30, 50, 2]}})
    _advance(page, SCRIPTED_POLL_MS)
    view = _view(page)
    assert view["state"] == "ended" and view["status"]["text"] == texts["calibration_ended"]
    assert not view["buttons"]["again"]["hidden"] and not view["buttons"]["skip"]["hidden"]

    asked = len(_kinds(page))
    _advance(page, 10 * SCRIPTED_POLL_MS)
    assert len(_kinds(page)) == asked, "an ended screen is not polled"

    page.click("#prepare-calibration-again")
    _settle(page)
    assert _kinds(page)[asked:] == ["start"]
    assert _view(page)["state"] == "requested"
    _reply(page, "state", {"status": 200, "body": {
        "takes_window": True, "mode": "requested", "until": 5400, "margins": None,
        "type_margins": [48, 30, 50, 2]}})
    _advance(page, SCRIPTED_POLL_MS)
    assert _kinds(page)[asked + 1:].count("state") == 1


def test_skip_posts_finish_and_never_save_and_ends_in_neutral_words(scripted_of):
    page, texts = _scripted_begun(scripted_of)

    page.click("#prepare-calibration-skip")
    _settle(page)
    view = _view(page)

    assert _s(page, "return rig.results;") == [{"outcome": "skipped"}]
    requests = _s(page, "return rig.requests;")
    assert [r["kind"] for r in requests][-1] == "finish" and "save" not in _kinds(page)
    assert requests[-1]["fields"] == {"label_id": SCRIPTED_LABEL, "action": "finish"}
    assert view["state"] == "skipped" and view["stepState"] == "done"
    assert view["summary"] == texts["calibration_skipped"]
    assert _visible_alerts(page) == []
    assert page.evaluate(
        "() => document.getElementById('prepare-calibration-summary').children.length") == 0
    assert all(button["hidden"] for button in view["buttons"].values())


def test_skip_does_not_wait_for_a_start_that_is_still_on_its_way(scripted_of):
    page, _texts = scripted_of()
    _s(page, "rig.hold('start');")
    page.evaluate("(label) => { window.__rig.step.begin(label); }", SCRIPTED_LABEL)
    _settle(page)

    page.click("#prepare-calibration-skip")
    _settle(page)
    assert _s(page, "return rig.results;") == [{"outcome": "skipped"}]
    assert "finish" not in _kinds(page)

    _s(page, "rig.release('start');")
    _settle(page)
    assert _kinds(page)[-2:] == ["start", "finish"]


@pytest.mark.parametrize("code", ["held_off", "held_quiet", "held_battery", "held_photo"])
def test_a_held_frame_shows_its_sentence_and_skip_still_ends_the_step(scripted_of, code):
    page, texts = scripted_of()
    _reply(page, "start", {"status": 409, "body": {"error": code}})
    page.evaluate(
        "async (label) => { window.__rig.step.begin(label); await window.__rig.settle(); }",
        SCRIPTED_LABEL)
    view = _view(page)

    assert view["notice"] == {"hidden": False, "text": texts["calibration_" + code]}
    assert view["state"] == "ended" and view["status"]["hidden"]
    assert not view["buttons"]["again"]["hidden"]
    assert _visible_alerts(page) == [texts["calibration_" + code]]

    _reply(page, "start", {"status": 200, "body": {"mode": "requested", "until": 5400}})
    page.click("#prepare-calibration-again")
    _settle(page)
    assert _view(page)["notice"]["hidden"] and _view(page)["state"] == "waiting"

    page.click("#prepare-calibration-skip")
    _settle(page)
    assert _s(page, "return rig.results;") == [{"outcome": "skipped"}]


@pytest.mark.parametrize("reply, notice", [
    ({"fail": True}, "unavailable"),
    ({"status": 503, "body": {"error": "unavailable"}}, "unavailable"),
    ({"status": 400, "body": {"error": "invalid_request"}}, "unavailable"),
    ({"status": 429, "body": {"error": "throttled"}}, "throttled"),
    ({"status": 404, "body": {"error": "unknown_frame"}}, "unknown_frame"),
])
def test_a_failing_route_says_so_and_skip_still_ends_the_step(scripted_of, reply, notice):
    page, texts = scripted_of()
    _reply(page, "state", reply)
    page.evaluate(
        "async (label) => { window.__rig.step.begin(label); await window.__rig.settle(); }",
        SCRIPTED_LABEL)
    view = _view(page)

    assert view["notice"] == {"hidden": False, "text": texts["calibration_" + notice]}
    assert not view["buttons"]["skip"]["hidden"] and not view["buttons"]["skip"]["disabled"]

    page.click("#prepare-calibration-skip")
    _settle(page)
    assert _s(page, "return rig.results;") == [{"outcome": "skipped"}]


def test_a_route_that_comes_back_clears_the_notice_and_the_screen_is_asked_for(scripted_of):
    page, texts = scripted_of()
    _reply(page, "state", {"fail": True})
    page.evaluate(
        "async (label) => { window.__rig.step.begin(label); await window.__rig.settle(); }",
        SCRIPTED_LABEL)
    assert not _view(page)["notice"]["hidden"] and "start" not in _kinds(page)

    _reply(page, "state", {"status": 200, "body": {
        "takes_window": True, "mode": "off", "until": None, "margins": [40, 20, 44, 6],
        "type_margins": [48, 30, 50, 2]}})
    _advance(page, SCRIPTED_POLL_MS)
    view = _view(page)

    assert view["notice"]["hidden"] and "start" in _kinds(page)
    assert list(view["values"].values()) == ["40", "20", "44", "6"]


def test_a_start_that_could_not_be_reached_is_asked_again_at_the_next_poll(scripted_of):
    page, texts = scripted_of()
    _reply(page, "start", {"status": 503, "body": {"error": "unavailable"}})
    page.evaluate(
        "async (label) => { window.__rig.step.begin(label); await window.__rig.settle(); }",
        SCRIPTED_LABEL)
    assert _view(page)["notice"]["text"] == texts["calibration_unavailable"]

    _reply(page, "start", {"status": 200, "body": {"mode": "requested", "until": 5400}})
    _advance(page, SCRIPTED_POLL_MS)

    assert _kinds(page).count("start") == 2 and _view(page)["notice"]["hidden"]


def test_a_start_answered_whole_screen_settles_to_not_needed(scripted_of):
    page, texts = scripted_of()
    _reply(page, "start", {"status": 409, "body": {"error": "whole_screen"}})
    page.evaluate(
        "async (label) => { window.__rig.step.begin(label); await window.__rig.settle(); }",
        SCRIPTED_LABEL)

    assert _s(page, "return rig.results;") == [{"outcome": "not_needed"}]
    assert _view(page)["summary"] == texts["calibration_not_needed"]


def test_pressing_save_twice_posts_it_once(scripted_of):
    page, _texts = _scripted_begun(scripted_of)
    _s(page, "rig.hold('save');")

    page.evaluate(
        "() => { const save = document.getElementById('prepare-calibration-save');"
        " save.click(); save.click(); }")
    _settle(page)
    assert _kinds(page).count("save") == 1
    assert _view(page)["buttons"]["save"]["disabled"]

    _s(page, "rig.release('save');")
    _settle(page)
    assert _s(page, "return rig.results;") == [{"outcome": "saved", "margins": [40, 20, 44, 6]}]


def test_destroy_stops_every_timer_and_request_and_leaves_the_step_as_it_was(scripted_of):
    page, _texts = _scripted_begun(scripted_of)
    assert _s(page, "return rig.pending();") == 1

    _s(page, "rig.step.destroy();")
    asked = len(_kinds(page))
    assert _s(page, "return rig.pending();") == 0, "destroy cancels the poll timer"
    _advance(page, 60 * SCRIPTED_POLL_MS)
    view = _view(page)

    assert len(_kinds(page)) == asked
    assert _s(page, "return rig.results;") == []
    assert view["state"] is None and view["stepState"] == "later" and view["current"] is None
    assert view["status"]["hidden"] and list(view["values"].values()) == ["", "", "", ""]


def test_destroy_while_a_request_is_in_flight_ignores_its_answer(scripted_of):
    page, _texts = scripted_of()
    _s(page, "rig.hold('state');")
    page.evaluate("(label) => { window.__rig.step.begin(label); }", SCRIPTED_LABEL)
    _s(page, "rig.step.destroy(); rig.release('state');")
    _settle(page)

    assert _kinds(page) == ["state"] and _view(page)["state"] is None


def test_the_step_is_in_french_in_french(scripted_of):
    page, texts = _scripted_begun(scripted_of, lang="fr")
    view = _view(page)

    assert view["status"]["text"] == texts["calibration_waiting"]
    assert view["status"]["text"].startswith("En attente du premier contact")
    assert page.inner_text("#prepare-calibration-skip") == "Passer"

    page.click("#prepare-calibration-skip")
    _settle(page)
    assert _view(page)["summary"] == "Non calibrée : utilise la fenêtre de son type"


# ---- the same step against the real routes -------------------------------------------------


def test_skip_writes_no_audit_line_and_ends_the_screen(rig_of):
    page, server, cookie, texts = rig_of()
    label = _prepare(server, cookie)
    _begin(page, label)
    _wait_mode(page, server, frame_calibration.MODE_REQUESTED)

    page.click("#prepare-calibration-skip")
    _wait_results(page)
    _wait_mode(page, server, frame_calibration.MODE_OFF)

    assert _results(page) == [{"outcome": "skipped"}]
    assert _calibration_audit(server) == [] and _stored(server) is None
    assert _view(page)["summary"] == texts["calibration_skipped"]
    assert [r["fields"]["action"] for r in _requests(page) if r["method"] == "POST"] == [
        "start", "finish"]


def test_a_whole_screen_type_settles_at_once_without_asking_for_anything(rig_of):
    page, server, cookie, texts = rig_of()
    label = _prepare(server, cookie, mac=WHOLE_MAC, hardware_type=WHOLE)

    _begin(page, label)
    _wait_results(page)

    assert _results(page) == [{"outcome": "not_needed"}]
    assert [r for r in _requests(page) if r["method"] == "POST"] == []
    assert _view(page)["summary"] == texts["calibration_not_needed"]
    assert _mode(server, WHOLE_MAC).state == frame_calibration.MODE_OFF
    assert _calibration_audit(server) == []


def test_a_window_that_cannot_be_stored_is_refused_by_field_and_nothing_is_stored(rig_of):
    page, server, cookie, texts = rig_of()
    label = _prepare(server, cookie)
    _begin(page, label)
    _wait_mode(page, server, frame_calibration.MODE_REQUESTED)

    _type(page, {"top": 200, "bottom": 41})
    page.click("#prepare-calibration-save")
    page.wait_for_function(
        "() => !document.getElementById('prepare-calibration-window-error').hidden")
    view = _view(page)

    assert view["refusals"]["window"] == {
        "hidden": False, "text": texts["calibration_refusal_too_small"]}
    assert view["state"] != "saved" and view["stepState"] == "current"
    assert _results(page) == [] and _stored(server) is None and _calibration_audit(server) == []

    _type(page, {"left": 300, "top": 20, "bottom": 6})
    page.click("#prepare-calibration-save")
    page.wait_for_function(
        "() => !document.getElementById('prepare-calibration-left-error').hidden")
    view = _view(page)
    assert view["refusals"]["left"]["text"] == (
        "Left: type a whole number from 0 to 200.")
    assert view["refusals"]["window"]["hidden"]
    assert page.get_attribute("#prepare-calibration-left", "aria-invalid") == "true"
    assert page.get_attribute("#prepare-calibration-left", "aria-describedby") == (
        "prepare-calibration-left-error")

    page.click("#prepare-calibration-skip")
    _wait_results(page)
    assert _results(page) == [{"outcome": "skipped"}]
    assert _stored(server) is None and _calibration_audit(server) == []


def test_a_refused_save_then_a_good_one_leaves_one_audit_line(rig_of):
    page, server, cookie, _texts = rig_of()
    label = _prepare(server, cookie)
    _begin(page, label)
    _wait_mode(page, server, frame_calibration.MODE_REQUESTED)

    _type(page, {"left": 999})
    page.click("#prepare-calibration-save")
    page.wait_for_function(
        "() => !document.getElementById('prepare-calibration-left-error').hidden")
    _type(page, {"left": 40, "top": 20, "right": 44, "bottom": 6})
    page.click("#prepare-calibration-save")
    _wait_results(page)

    assert _stored(server) == M(40, 20, 44, 6)
    assert len(_calibration_audit(server)) == 1
    assert _view(page)["refusals"]["left"]["hidden"]


def test_the_saved_line_is_in_french_in_french(rig_of):
    page, server, cookie, _texts = rig_of(lang="fr")
    label = _prepare(server, cookie)
    _begin(page, label)
    _wait_mode(page, server, frame_calibration.MODE_REQUESTED)
    _type(page, {"left": 40, "top": 20, "right": 44, "bottom": 6})

    page.click("#prepare-calibration-save")
    _wait_results(page)

    assert _view(page)["summary"] == "Calibrée : gauche 40, haut 20, droite 44, bas 6"


def test_no_request_and_no_text_carries_the_frame_address_or_secret(rig_of):
    page, server, cookie, _texts = rig_of()
    label = _prepare(server, cookie)
    pending_id = _in_fleet(server, lambda conn: str(fleet_db.get_pending_by_mac(conn, MAC)["id"]))
    _begin(page, label)
    _wait_mode(page, server, frame_calibration.MODE_REQUESTED)
    _type(page, {"left": 40, "top": 20, "right": 44, "bottom": 6})
    page.click("#prepare-calibration-save")
    _wait_results(page)

    seen = json.dumps(_requests(page)) + _view(page)["stepText"] + json.dumps(_results(page))
    for secret in (MAC, MAC.replace(":", "-"), MAC.replace(":", ""), SECRET_HASH, pending_id):
        assert secret.lower() not in seen.lower()
