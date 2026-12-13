# SPDX-License-Identifier: AGPL-3.0-only
"""The self-test step's controller, in a real Chromium, over a stub host.

The real Prepare page is served, so the controller finds the step by the ids the
page builder defines. A stub host stands in for the page's flasher: a clock the test
advances, a console reader whose text and state the test pushes, a rewrite of the
frame's settings area with scripted answers, and a recorder for what the controller
reports. The real state model runs underneath; the tests feed it the lines a frame
prints.

Claims proven here:

- every state of the self-test is drawn with the words the page ships, in both
  languages, and the display row has the same two outcomes whichever board printed it;
- the status line is quiet: a frame that repeats its block changes nothing in the DOM;
- nothing a frame prints reaches the markup;
- Run again, Continue anyway and Skip behave as the owner decided, every way out stops
  the reader and the timers, and a re-run is refused, writing nothing, for any board
  but the one just registered;
- the controller reports its outcome in a closed set of words and nothing else.
"""
import json
import re

import pytest

import frame_prep_browser_support as fp
from companion import auth

pytestmark = pytest.mark.browser

PREFIX = "SKYPANE-SELFTEST v1 "
ADDRESS = "AA:BB:CC:DD:EE:01"
OTHER_ADDRESS = "AA:BB:CC:DD:EE:02"
NO_MARKER_WAIT_MS = 15000
COMPLETION_WAIT_MS = 8000

_RIG_JS = """async (config) => {
  const { createSelfTestStep } = await import("/static/frame-prep/selftest-step.js");
  const mount = document.getElementById("prepare");
  const texts = JSON.parse(mount.dataset.prepare).texts;
  const clock = { now: 100000 };
  let timerId = 0;
  let timers = [];
  const rig = {
    texts, clock, results: [], listens: [], stops: [], rewriteCalls: [], writes: [],
    listenAs: config.listenAs || "function", setTimers: 0, clears: 0, throwOnListen: false,
    rewrite: { chip: config.chip || "AA:BB:CC:DD:EE:01", noPort: false, throws: false,
               writeAnswer: "done", hold: false },
  };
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
    listen(options) {
      if (rig.throwOnListen) throw new Error("no port to listen on");
      const index = rig.listens.length;
      rig.listens.push(options);
      const stop = () => { rig.stops.push(index); };
      if (rig.listenAs === "object") return { stop };
      if (rig.listenAs === "promise") {
        return new Promise((resolve) => { rig.resolveListen = () => resolve({ stop }); });
      }
      return stop;
    },
    async rewriteNvs(address, accept) {
      rig.rewriteCalls.push({ address, stopped: rig.stops.length, timers: timers.length });
      if (rig.rewrite.hold) await new Promise((resolve) => { rig.release = resolve; });
      if (rig.rewrite.throws) throw new Error("boom");
      if (rig.rewrite.noPort) return "no_port";
      if (!accept(rig.rewrite.chip)) return "wrong_frame";
      rig.writes.push(rig.rewrite.chip);
      return rig.rewrite.writeAnswer;
    },
    result(report) {
      rig.results.push(JSON.parse(JSON.stringify(report)));
      if (rig.resultThrows) throw new Error("the host failed");
    },
  };
  rig.step = createSelfTestStep({ texts, host, ...(config.options || {}) });
  rig.pending = () => timers.length;
  rig.advance = (ms) => {
    const end = clock.now + ms;
    for (let turns = 0; ; turns += 1) {
      if (turns > 1000) throw new Error("a timer keeps firing without moving the deadline");
      const due = timers.filter((timer) => timer.at <= end).sort((a, b) => a.at - b.at)[0];
      if (!due) break;
      clock.now = Math.max(clock.now, due.at);
      timers = timers.filter((timer) => timer !== due);
      due.callback();
    }
    clock.now = end;
  };
  rig.last = () => rig.listens[rig.listens.length - 1];
  rig.say = (lines) => rig.last().onText(lines.join("\\n") + "\\n");
  rig.report = (state) => rig.last().onState(state);
  window.__rig = rig;
}"""

_VIEW_JS = """() => {
  const id = (name) => document.getElementById("prepare-selftest-" + name);
  const step = document.querySelector('[data-prepare-step="selftest"]');
  const rows = ["network", "battery", "display"].map((name) => {
    const row = id(name);
    const slot = row.querySelector("[data-confirm-slot]");
    return {
      verdict: row.dataset.verdict,
      word: row.querySelector(".prepare-check__word").textContent,
      detail: row.querySelector(".prepare-check__detail").textContent,
      slotHidden: slot.hidden, slot: slot.textContent,
      slotButtons: slot.querySelectorAll("button").length,
    };
  });
  const buttons = {};
  for (const name of ["again", "anyway", "skip", "done", "continue", "back"]) {
    buttons[name] = { hidden: id(name).hidden, disabled: id(name).disabled };
  }
  const part = (name) => ({ hidden: id(name).hidden, text: id(name).textContent });
  return {
    state: step.dataset.selftestState === undefined ? null : step.dataset.selftestState,
    stepState: step.dataset.stepState, reached: step.dataset.reached,
    current: step.getAttribute("aria-current"),
    status: part("status"), headline: id("headline").textContent, sub: part("sub"),
    note: { hidden: id("note").hidden, text: id("note-text").textContent },
    alert: { hidden: id("alert").hidden, title: id("alert-title").textContent,
             text: id("alert-text").textContent },
    confirm: part("confirm"), checksHidden: id("checks").hidden, summary: id("summary").textContent,
    rows, buttons, stepText: step.textContent,
  };
}"""


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _open(start, lang="en", width=1440, **config):
    """The real Prepare page with the stub host and a controller over its step."""
    rig = start()
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])
    rig.page.set_viewport_size({"width": width, "height": 1400})
    fp.open_page(rig, proceed=False)
    rig.page.evaluate(_RIG_JS, config)
    return rig.page


def _begun(start, address=ADDRESS, lang="en", **config):
    """The step begun for a frame and its console reader open."""
    page = _open(start, lang=lang, **config)
    page.evaluate("(address) => window.__rig.step.begin(address)", address)
    page.evaluate("() => window.__rig.report('open')")
    return page


def _run(page, body, arg=None):
    return page.evaluate("(arg) => { const rig = window.__rig; " + body + " }", arg)


def _view(page):
    return page.evaluate(_VIEW_JS)


def _texts(page):
    return _run(page, "return rig.texts;")


def _fill(template, *values):
    parts = template.split("%s")
    out = parts[0]
    for index, part in enumerate(parts[1:]):
        out += (values[index] if index < len(values) else "") + part
    return out


def _block(wifi="wifi ok n=12 best=-48", battery="battery ok mv=3840", display="display ok"):
    return [PREFIX + word for word in ("start", wifi, battery, display, "end")]


def _say(page, lines):
    _run(page, "rig.say(arg);", lines)


def _shown(view):
    return [name for name, button in view["buttons"].items() if not button["hidden"]]


def _passed(start, **kwargs):
    page = _begun(start, **kwargs)
    _say(page, _block())
    return page


def _failed(start, **kwargs):
    """Battery and display failed, Wi-Fi ok."""
    page = _begun(start, **kwargs)
    _say(page, _block(battery="battery fail mv=0", display="display fail why=timeout"))
    return page


def _results(page):
    return _run(page, "return rig.results;")


# ---- the nvs helper is exercised in the flasher tests; the states are here ------


def test_render_the_step_is_untouched_until_begin_and_then_shows_waiting(start):
    page = _open(start)
    before = _view(page)

    assert before["state"] is None and before["stepState"] == "later"
    assert _run(page, "return rig.listens.length;") == 0

    page.evaluate("() => window.__rig.step.begin('" + ADDRESS + "')")
    view = _view(page)
    texts = _texts(page)

    assert view["state"] == "waiting"
    assert view["stepState"] == "current" and view["reached"] == "true"
    assert view["current"] == "step"
    assert view["headline"] == texts["selftest_waiting"] and not view["status"]["hidden"]
    assert view["sub"] == {"hidden": False, "text": texts["selftest_waiting_sub"]}
    assert [row["verdict"] for row in view["rows"]] == ["pending"] * 3
    assert [row["word"] for row in view["rows"]] == [texts["ck_wait"]] * 3
    assert [row["detail"] for row in view["rows"]] == [texts["res_waiting"]] * 3
    assert view["note"]["hidden"] and view["alert"]["hidden"] and view["confirm"]["hidden"]
    assert _shown(view) == ["skip"]
    assert _run(page, "return rig.listens.length;") == 1


def test_render_running_after_the_start_marker(start):
    page = _begun(start)
    _say(page, [PREFIX + "start"])
    view, texts = _view(page), _texts(page)

    assert view["state"] == "running" and view["headline"] == texts["selftest_running"]
    assert view["sub"]["hidden"]
    assert [row["verdict"] for row in view["rows"]] == ["pending"] * 3
    assert [row["word"] for row in view["rows"]] == [texts["ck_run"]] * 3
    assert [row["detail"] for row in view["rows"]] == [texts["res_pending"]] * 3
    assert _shown(view) == ["skip"]


def test_render_passed_shows_three_ok_rows_and_done_only(start):
    page = _passed(start)
    view, texts = _view(page), _texts(page)

    assert view["state"] == "passed" and view["headline"] == texts["selftest_passed"]
    assert [row["verdict"] for row in view["rows"]] == ["ok"] * 3
    assert [row["word"] for row in view["rows"]] == [texts["ck_ok"]] * 3
    assert view["alert"]["hidden"] and view["note"]["hidden"] and view["confirm"]["hidden"]
    assert _shown(view) == ["done"]
    assert not view["buttons"]["done"]["disabled"]


def test_render_failed_shows_the_failed_rows_the_alert_and_three_buttons(start):
    page = _failed(start)
    view, texts = _view(page), _texts(page)

    assert view["state"] == "failed" and view["headline"] == texts["selftest_failed"]
    assert [row["verdict"] for row in view["rows"]] == ["ok", "failed", "failed"]
    assert [row["word"] for row in view["rows"]] == [
        texts["ck_ok"], texts["ck_fail"], texts["ck_fail"]]
    assert not view["alert"]["hidden"]
    assert view["alert"]["title"] == texts["selftest_failed"]
    assert view["alert"]["text"] == texts["selftest_failed_text"]
    assert _shown(view) == ["again", "anyway", "skip"]
    assert view["confirm"]["hidden"]


def test_render_not_reported_is_grey_with_the_neutral_sentence_and_two_buttons(start):
    page = _begun(start)
    _run(page, "rig.advance(15000);")
    view, texts = _view(page), _texts(page)

    assert view["state"] == "not_reported"
    assert not view["note"]["hidden"] and view["note"]["text"] == texts["selftest_not_reported"]
    assert view["alert"]["hidden"] and view["checksHidden"] and view["status"]["hidden"]
    assert _shown(view) == ["again", "done"]


def test_render_a_release_of_another_version_is_also_no_result(start):
    page = _begun(start)
    _say(page, ["SKYPANE-SELFTEST v2 start"])
    view = _view(page)

    assert view["state"] == "not_reported"
    assert _shown(view) == ["again", "done"]


def test_render_lost_shows_the_amber_note_no_result_rows_and_two_buttons(start):
    page = _begun(start)
    _say(page, [PREFIX + "start"])
    _run(page, "rig.report('lost');")
    view, texts = _view(page), _texts(page)

    assert view["state"] == "lost"
    assert view["note"]["text"] == texts["selftest_device_lost"]
    assert [row["verdict"] for row in view["rows"]] == ["unknown"] * 3
    assert [row["word"] for row in view["rows"]] == [texts["ck_none"]] * 3
    assert [row["detail"] for row in view["rows"]] == [texts["res_none"]] * 3
    assert _shown(view) == ["again", "skip"]


# ---- rows: the words and the bounded numbers -------------------------------------

_ROW_CASES = (
    (0, dict(wifi="wifi ok n=12 best=-48"), "ok", "ck_ok", ("res_network_ok", "12", "-48")),
    (0, dict(wifi="wifi ok n=2 best=-127"), "ok", "ck_ok", ("res_network_ok", "2", "-127")),
    (0, dict(wifi="wifi ok n=1 best=-70"), "ok", "ck_ok", ("res_network_one", "-70")),
    (0, dict(wifi="wifi fail n=0"), "failed", "ck_fail", ("res_network_fail",)),
    (1, dict(battery="battery ok mv=3840"), "ok", "ck_ok",
     ("res_battery_ok", "3840", "verdict_voltage_plausible")),
    (1, dict(battery="battery fail mv=0"), "failed", "ck_fail", ("res_battery_fail",)),
    (1, dict(battery="battery fail mv=2100"), "failed", "ck_fail", ("res_battery_fail",)),
    (2, dict(display="display ok"), "ok", "ck_ok", ("res_display_ok",)),
    (2, dict(display="display fail why=init"), "failed", "ck_fail", ("res_display_init",)),
    (2, dict(display="display fail why=timeout"), "failed", "ck_fail", ("res_display_timeout",)),
    (2, dict(display="display fail why=busy"), "failed", "ck_fail", ("res_display_busy",)),
)


def _expected_detail(texts, spec):
    key, *rest = spec
    values = [texts[value] if value in texts else value for value in rest]
    return _fill(texts[key], *values)


@pytest.mark.parametrize("index, record, verdict, word, detail", _ROW_CASES)
def test_rows_each_check_shows_its_word_and_its_detail_from_the_bounded_numbers(
        start, index, record, verdict, word, detail):
    page = _begun(start)
    _say(page, _block(**record))
    view, texts = _view(page), _texts(page)
    row = view["rows"][index]

    assert row["verdict"] == verdict
    assert row["word"] == texts[word]
    assert row["detail"] == _expected_detail(texts, detail)


def test_rows_the_wifi_check_is_the_page_row_called_network(start):
    page = _begun(start)
    _say(page, _block(wifi="wifi ok n=9 best=-61"))
    detail = _run(page, "return document.getElementById('prepare-selftest-network')"
                  ".querySelector('.prepare-check__detail').textContent;")

    assert "9" in detail and "-61" in detail


# ---- the display row: the same two outcomes whichever board printed it ----------


def test_display_same_a_passed_run_names_no_board(start):
    page = _passed(start)
    view = _view(page)

    assert view["rows"][2]["verdict"] == "ok"
    assert not re.search(r"EE0\d|7\.3|13\.3|inch|pouce|spectra", view["stepText"], re.I)


@pytest.mark.parametrize("why", ("init", "timeout", "busy"))
def test_display_same_a_failed_display_never_shows_the_ok_word(start, why):
    page = _begun(start)
    _say(page, _block(display="display fail why=" + why))
    view, texts = _view(page), _texts(page)
    row = view["rows"][2]

    assert view["state"] == "failed"
    assert row["verdict"] == "failed"
    assert row["word"] == texts["ck_fail"] and row["word"] != texts["ck_ok"]
    assert row["detail"] == texts["res_display_" + why] and row["detail"] != texts["res_display_ok"]
    assert [item["verdict"] for item in view["rows"]] == ["ok", "ok", "failed"]
    assert not re.search(r"EE0\d|7\.3|13\.3|inch|pouce|spectra", view["stepText"], re.I)


def test_display_same_the_two_outcomes_are_all_the_display_has(start):
    seen = set()
    for line in ("display ok", "display fail why=init", "display fail why=busy"):
        page = _begun(start)
        _say(page, _block(display=line))
        seen.add(_view(page)["rows"][2]["verdict"])
    assert seen == {"ok", "failed"}


# ---- quiet ---------------------------------------------------------------------

_OBSERVE_JS = """() => {
  const step = document.querySelector('[data-prepare-step="selftest"]');
  window.__mutations = [];
  const observer = new MutationObserver((records) => window.__mutations.push(...records));
  observer.observe(step, { subtree: true, childList: true, attributes: true,
                           characterData: true });
  window.__observer = observer;
}"""
_MUTATIONS_JS = """() => {
  window.__mutations.push(...window.__observer.takeRecords());
  const found = window.__mutations.length;
  window.__mutations = [];
  return found;
}"""


def test_quiet_a_frame_that_repeats_its_block_changes_nothing_in_the_dom(start):
    page = _begun(start)
    _say(page, [PREFIX + "start"])
    page.evaluate(_OBSERVE_JS)

    for _ in range(5):
        _say(page, [PREFIX + "start"])
        _say(page, [PREFIX + "start", PREFIX + "wifi ok n=12 best=-48",
                    PREFIX + "battery ok mv=3840"])
    assert page.evaluate(_MUTATIONS_JS) == 0

    _say(page, _block()[3:])
    assert page.evaluate(_MUTATIONS_JS) > 0
    for _ in range(5):
        _say(page, _block())
    assert page.evaluate(_MUTATIONS_JS) == 0


def test_quiet_the_status_line_is_written_only_when_the_state_changes(start):
    page = _begun(start)
    page.evaluate("""() => {
      window.__headline = [];
      new MutationObserver((records) => window.__headline.push(...records)).observe(
        document.getElementById('prepare-selftest-headline'),
        { subtree: true, childList: true, characterData: true });
    }""")

    _say(page, ["noise", "more noise"])
    _say(page, [PREFIX + "start"])
    _say(page, [PREFIX + "start"])
    _say(page, _block(battery="battery fail mv=0"))
    _say(page, _block(battery="battery fail mv=0"))
    page.wait_for_timeout(50)

    # waiting stays unchanged through noise, then running, then failed: two writes.
    assert page.evaluate("() => window.__headline.length") == 2


def test_quiet_noise_and_lines_outside_the_grammar_change_nothing(start):
    page = _begun(start)
    page.evaluate(_OBSERVE_JS)
    _say(page, ["boot: rst:0x1 (POWERON)", "I (123) main: hello", "SKYPANE-SELFTEST v1 bogus"])

    assert page.evaluate(_MUTATIONS_JS) == 0


# ---- nothing a frame prints reaches the markup ---------------------------------

_HOSTILE = (
    "<img src=x onerror=window.__pwned=1>ZQX-HOSTILE-7731",
    "SKYPANE-SELFTEST v1 start ZQX-HOSTILE-7731",
    "SKYPANE-SELFTEST v1 wifi ok n=12 best=-48 <script>window.__pwned=1</script>",
    "SKYPANE-SELFTEST v1 battery ok mv=<b>ZQX-HOSTILE-7731</b>",
    "SKYPANE-SELFTEST v1 display fail why=<svg onload=window.__pwned=1>",
)


def test_markup_a_hostile_console_leaves_no_character_of_it_in_the_page(start):
    page = _begun(start)
    before = page.evaluate("() => document.querySelectorAll('[data-prepare-step=\"selftest\"] *')"
                           ".length")
    _say(page, list(_HOSTILE))
    _say(page, [PREFIX + "start"] + list(_HOSTILE))
    _say(page, _block()[:3] + list(_HOSTILE) + _block()[3:])
    page.wait_for_timeout(50)

    found = page.evaluate("""(before) => ({
      html: document.body.innerHTML.includes('ZQX-HOSTILE-7731'),
      text: document.body.textContent.includes('ZQX-HOSTILE-7731'),
      pwned: window.__pwned === undefined,
      injected: document.querySelectorAll('[data-prepare-step="selftest"] img, '
        + '[data-prepare-step="selftest"] script, [data-prepare-step="selftest"] svg[onload]').length,
      grown: document.querySelectorAll('[data-prepare-step="selftest"] *').length - before,
      attributes: Array.from(document.querySelectorAll('[data-prepare-step="selftest"] *'))
        .some((element) => Array.from(element.attributes)
          .some((attribute) => attribute.value.includes('ZQX') || attribute.name.startsWith('on'))),
    })""", before)

    assert found == {"html": False, "text": False, "pwned": True, "injected": 0,
                     "grown": 0, "attributes": False}


def test_markup_a_hostile_run_puts_no_console_text_in_the_log_storage_requests_or_console(start):
    page = _begun(start)
    requests, console = [], []
    page.on("request", lambda request: requests.append(request.url + (request.post_data or "")))
    page.on("console", lambda message: console.append(message.text))
    _say(page, list(_HOSTILE) + _block(wifi="wifi ok n=3 best=-50"))
    page.wait_for_timeout(50)

    stored = page.evaluate("""() => JSON.stringify([
      Object.entries(localStorage), Object.entries(sessionStorage), document.cookie,
      (document.getElementById('prepare-log') || { textContent: '' }).textContent])""")

    assert "ZQX-HOSTILE-7731" not in stored and "SKYPANE-SELFTEST" not in stored
    assert not [item for item in requests if "ZQX" in item or "SELFTEST" in item]
    assert not [item for item in console if "ZQX" in item or "SELFTEST" in item]


# ---- both languages ------------------------------------------------------------


def test_lang_french_rows_and_status_use_the_french_texts(start):
    page = _begun(start, lang="fr")
    _say(page, _block(wifi="wifi ok n=12 best=-48", battery="battery fail mv=0",
                      display="display fail why=busy"))
    view, texts = _view(page), _texts(page)

    assert texts["selftest_failed"] == "Autotest échoué"
    assert view["headline"] == texts["selftest_failed"]
    assert view["rows"][0]["detail"] == _fill(texts["res_network_ok"], "12", "-48")
    assert view["rows"][0]["detail"] == "12 r\u00e9seaux, meilleur signal -48\u00a0dBm"
    assert view["rows"][1]["detail"] == texts["res_battery_fail"] == "Pas de batterie ou lecture invalide"
    assert view["rows"][2]["detail"] == texts["res_display_busy"]
    assert view["alert"]["text"] == texts["selftest_failed_text"]


def test_lang_french_a_pass_shows_the_voltage_with_its_french_verdict_word(start):
    page = _passed(start, lang="fr")
    view, texts = _view(page), _texts(page)

    assert texts["verdict_voltage_plausible"] == "tension plausible"
    assert view["rows"][1]["detail"] == "3840\u00a0mV \u00b7 tension plausible"
    assert view["headline"] == "Autotest réussi"


# ---- the actions ---------------------------------------------------------------

UNKNOWN = {"wifi": "unknown", "battery": "unknown", "display": "unknown"}
OK_WORDS = {"wifi": "ok", "battery": "ok", "display": "ok"}
OUTCOMES = {"passed", "confirmed", "failed", "skipped", "not_reported", "lost"}
WORDS = {"ok", "failed", "confirmed", "unknown"}


def _click(page, name):
    page.click("#prepare-selftest-" + name)


def _confirm(page, check):
    page.click('[data-confirm="%s"]' % check)


def _live_state(page):
    return _view(page)["state"]


def _only_battery_failed(start, **kwargs):
    page = _begun(start, **kwargs)
    _say(page, _block(battery="battery fail mv=0"))
    return page


def _lost(start, **kwargs):
    page = _begun(start, **kwargs)
    _say(page, [PREFIX + "start"])
    _run(page, "rig.report('lost');")
    return page


def _not_reported(start, **kwargs):
    page = _begun(start, **kwargs)
    _run(page, "rig.advance(15000);")
    return page


def _stops(page):
    return _run(page, "return rig.stops;")


# skip


@pytest.mark.parametrize("running", (False, True))
def test_skip_stops_the_reader_clears_the_timer_and_reports_skipped_once(start, running):
    page = _begun(start)
    if running:
        _say(page, [PREFIX + "start"])
    assert _run(page, "return rig.pending();") == 1

    _click(page, "skip")
    view, texts = _view(page), _texts(page)

    assert _stops(page) == [0]
    assert _run(page, "return rig.pending();") == 0
    assert _results(page) == [{"outcome": "skipped", "checks": UNKNOWN}]
    assert view["state"] == "skipped" and view["stepState"] == "done"
    assert view["summary"] == texts["selftest_skipped"]
    assert _shown(view) == []
    _run(page, "rig.step.skip(); rig.step.done(); rig.step.destroy(); rig.step.skip();")
    assert _stops(page) == [0] and len(_results(page)) == 1


def test_skip_drops_the_remembered_address_so_the_next_frame_cannot_reuse_it(start):
    page = _begun(start)
    _click(page, "skip")
    _run(page, "rig.step.begin(); rig.report('open');")
    _say(page, _block(battery="battery fail mv=0"))

    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")

    assert _run(page, "return rig.rewriteCalls[0].address;") == ""
    assert _run(page, "return rig.writes;") == []


def test_skip_leaves_at_once_so_the_next_frame_can_be_prepared(start):
    page = _begun(start)
    _click(page, "skip")
    _run(page, "rig.step.destroy(); rig.step.begin('" + OTHER_ADDRESS + "');")
    view = _view(page)

    assert view["state"] == "waiting" and view["stepState"] == "current"
    assert _run(page, "return rig.listens.length;") == 2


# done


def test_done_after_a_pass_finishes_with_the_same_cleanup_and_reports_passed(start):
    page = _passed(start)
    assert _stops(page) == [0]

    _click(page, "done")
    view, texts = _view(page), _texts(page)

    assert _results(page) == [{"outcome": "passed", "checks": OK_WORDS}]
    assert view["stepState"] == "done" and view["summary"] == texts["selftest_passed"]
    assert _stops(page) == [0] and _run(page, "return rig.pending();") == 0
    _run(page, "rig.step.done();")
    assert len(_results(page)) == 1


def test_done_with_no_result_reports_not_reported_and_no_word(start):
    page = _not_reported(start)

    _click(page, "done")

    assert _results(page) == [{"outcome": "not_reported", "checks": UNKNOWN}]
    assert _view(page)["stepState"] == "done"
    assert _view(page)["summary"] == _texts(page)["res_none"]


def test_done_after_skip_changes_nothing(start):
    page = _begun(start)
    _click(page, "skip")

    _run(page, "rig.step.done();")

    assert _results(page) == [{"outcome": "skipped", "checks": UNKNOWN}]


# run again


def test_run_again_ok_rewrites_the_settings_area_and_listens_again_from_scratch(start):
    page = _only_battery_failed(start)
    stops_before = _stops(page)

    _click(page, "again")
    page.wait_for_function("() => window.__rig.listens.length === 2")
    view, texts = _view(page), _texts(page)

    assert stops_before == [0]
    calls = _run(page, "return rig.rewriteCalls;")
    assert calls == [{"address": "aabbccddee01", "stopped": 1, "timers": 0}]
    assert _run(page, "return rig.writes;") == [ADDRESS]
    assert view["state"] == "waiting" and view["headline"] == texts["selftest_waiting"]
    assert [row["verdict"] for row in view["rows"]] == ["pending"] * 3
    assert view["alert"]["hidden"] and _shown(view) == ["skip"]
    assert _results(page) == []
    _run(page, "rig.report('open');")
    _say(page, _block())
    assert _live_state(page) == "passed"
    assert _results(page) == []


@pytest.mark.parametrize("kind", ("lost", "not_reported"))
def test_run_again_is_offered_without_a_result_and_works_the_same(start, kind):
    page = _lost(start) if kind == "lost" else _not_reported(start)

    _click(page, "again")
    page.wait_for_function("() => window.__rig.listens.length === 2")

    assert _live_state(page) == "waiting"
    assert _run(page, "return rig.writes;") == [ADDRESS]
    assert _results(page) == []


@pytest.mark.parametrize("chip", (ADDRESS, ADDRESS.lower(), ADDRESS.replace(":", "-"),
                                  ADDRESS.replace(":", "")))
def test_run_again_accepts_the_same_address_written_any_usual_way(start, chip):
    page = _begun(start, chip=chip)
    _say(page, _block(battery="battery fail mv=0"))

    _click(page, "again")
    page.wait_for_function("() => window.__rig.listens.length === 2")

    assert len(_run(page, "return rig.writes;")) == 1


def test_run_again_wrong_board_writes_nothing_and_keeps_the_failed_result(start):
    page = _begun(start, chip=OTHER_ADDRESS)
    _say(page, _block(battery="battery fail mv=0", display="display fail why=busy"))

    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")
    page.wait_for_function(
        "() => !document.getElementById('prepare-selftest-again').disabled")
    view, texts = _view(page), _texts(page)

    assert _run(page, "return rig.writes;") == []
    assert _run(page, "return rig.listens.length;") == 1
    assert view["state"] == "failed"
    assert [row["verdict"] for row in view["rows"]] == ["ok", "failed", "failed"]
    assert view["alert"]["text"] == texts["selftest_wrong_frame"]
    assert _shown(view) == ["again", "anyway", "skip"]
    assert not any(view["buttons"][name]["disabled"] for name in _shown(view))
    assert _results(page) == []
    _click(page, "skip")
    assert _results(page) == [{"outcome": "failed", "checks": {
        "wifi": "ok", "battery": "failed", "display": "failed"}}]


def test_run_again_wrong_board_without_a_remembered_address_writes_nothing(start):
    page = _open(start)
    _run(page, "rig.step.begin(); rig.report('open');")
    _say(page, _block(battery="battery fail mv=0"))

    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")

    assert _run(page, "return rig.writes;") == []


def test_run_again_wrong_board_on_a_lost_frame_says_so_in_the_note(start):
    page = _begun(start, chip=OTHER_ADDRESS)
    _say(page, [PREFIX + "start"])
    _run(page, "rig.report('lost');")

    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")
    page.wait_for_function("() => !document.getElementById('prepare-selftest-again').disabled")
    view = _view(page)

    assert view["state"] == "lost"
    assert view["note"]["text"] == _texts(page)["selftest_wrong_frame"]
    assert _shown(view) == ["again", "skip"]


def test_run_again_no_port_says_so_and_offers_run_again_and_skip_again(start):
    page = _only_battery_failed(start)
    _run(page, "rig.rewrite.noPort = true;")

    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")
    page.wait_for_function("() => !document.getElementById('prepare-selftest-again').disabled")
    view, texts = _view(page), _texts(page)

    assert view["state"] == "failed" and view["alert"]["text"] == texts["selftest_no_port"]
    assert _shown(view) == ["again", "anyway", "skip"]
    assert _run(page, "return rig.writes;") == []

    _run(page, "rig.rewrite.noPort = false;")
    _click(page, "again")
    page.wait_for_function("() => window.__rig.listens.length === 2")
    assert _live_state(page) == "waiting"
    assert _view(page)["alert"]["hidden"]


@pytest.mark.parametrize("how", ("answer", "throw"))
def test_run_again_a_failed_write_says_so_and_can_be_tried_again(start, how):
    page = _only_battery_failed(start)
    _run(page, "if (arg === 'throw') rig.rewrite.throws = true; "
         "else rig.rewrite.writeAnswer = 'write_failed';", how)

    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")
    page.wait_for_function("() => !document.getElementById('prepare-selftest-again').disabled")
    view, texts = _view(page), _texts(page)

    assert view["alert"]["text"] == texts["selftest_rewrite_failed"]
    assert _shown(view) == ["again", "anyway", "skip"]
    assert _run(page, "return rig.listens.length;") == 1


def test_run_again_disables_every_button_while_it_works_and_a_late_answer_after_an_exit_is_ignored(
        start):
    page = _only_battery_failed(start)
    _run(page, "rig.rewrite.hold = true;")

    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")
    view = _view(page)

    assert all(view["buttons"][name]["disabled"] for name in _shown(view))
    assert _shown(view) == ["again", "anyway", "skip"]
    _run(page, "rig.step.destroy(); rig.release();")
    page.wait_for_timeout(100)

    assert _run(page, "return rig.listens.length;") == 1
    assert _results(page) == []


def test_run_again_a_skip_during_the_rewrite_leaves_and_the_late_answer_changes_nothing(start):
    page = _only_battery_failed(start)
    _run(page, "rig.rewrite.hold = true;")
    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")

    _run(page, "rig.step.skip(); rig.release();")
    page.wait_for_timeout(100)

    assert _results(page) == [{"outcome": "failed", "checks": {
        "wifi": "ok", "battery": "failed", "display": "ok"}}]
    assert _run(page, "return rig.listens.length;") == 1
    assert _view(page)["stepState"] == "done"


def test_run_again_twice_in_a_row_writes_once(start):
    page = _only_battery_failed(start)
    _run(page, "rig.rewrite.hold = true;")
    _click(page, "again")
    page.wait_for_function("() => window.__rig.rewriteCalls.length === 1")

    page.evaluate("() => document.getElementById('prepare-selftest-again').click()")
    _run(page, "rig.release();")
    page.wait_for_function("() => window.__rig.listens.length === 2")

    assert len(_run(page, "return rig.rewriteCalls;")) == 1


# continue anyway


def test_continue_anyway_asks_for_each_failed_check_by_name_and_enables_only_when_all_are_confirmed(
        start):
    page = _failed(start)
    _click(page, "anyway")
    view, texts = _view(page), _texts(page)

    assert not view["confirm"]["hidden"] and view["confirm"]["text"]
    assert view["status"]["hidden"] and view["alert"]["hidden"]
    assert [row["slotHidden"] for row in view["rows"]] == [True, False, False]
    assert [row["slot"] for row in view["rows"]][1:] == [
        _fill(texts["selftest_confirm_btn"], texts["check_battery"]),
        _fill(texts["selftest_confirm_btn"], texts["check_display"])]
    assert _shown(view) == ["continue", "back"]
    assert view["buttons"]["continue"]["disabled"]

    _confirm(page, "battery")
    view = _view(page)
    assert page.locator("#prepare-selftest-continue").is_disabled()
    assert view["rows"][1]["slot"] == "" and view["rows"][1]["slotHidden"]
    assert view["rows"][1]["verdict"] == "confirmed"
    assert view["rows"][1]["word"] == texts["selftest_confirmed"]
    assert view["rows"][1]["slotButtons"] == 0 and view["rows"][2]["slotButtons"] == 1
    assert _results(page) == []

    _confirm(page, "display")
    assert page.locator("#prepare-selftest-continue").is_enabled()
    _click(page, "continue")

    assert _results(page) == [{"outcome": "confirmed", "checks": {
        "wifi": "ok", "battery": "confirmed", "display": "confirmed"}}]
    assert _stops(page) == [0] and _run(page, "return rig.pending();") == 0
    assert _view(page)["stepState"] == "done"


def test_continue_anyway_the_final_button_refuses_when_forced_with_a_check_unconfirmed(start):
    page = _failed(start)
    _click(page, "anyway")
    _confirm(page, "battery")

    page.evaluate("""() => {
      const button = document.getElementById('prepare-selftest-continue');
      button.disabled = false;
      button.click();
    }""")

    assert _results(page) == []
    assert _live_state(page) == "failed"


def test_continue_anyway_confirmations_may_come_in_any_order(start):
    page = _failed(start)
    _click(page, "anyway")
    _confirm(page, "display")
    assert page.locator("#prepare-selftest-continue").is_disabled()
    _confirm(page, "battery")
    _click(page, "continue")

    assert _results(page)[0]["outcome"] == "confirmed"


def test_continue_anyway_with_one_failed_check_asks_for_one_confirmation(start):
    page = _only_battery_failed(start)
    _click(page, "anyway")
    view = _view(page)

    assert [row["slotButtons"] for row in view["rows"]] == [0, 1, 0]
    _confirm(page, "battery")
    _click(page, "continue")
    assert _results(page) == [{"outcome": "confirmed", "checks": {
        "wifi": "ok", "battery": "confirmed", "display": "ok"}}]


def test_continue_anyway_moves_the_focus_to_the_next_thing_to_press(start):
    page = _failed(start)
    _click(page, "anyway")
    first = page.evaluate("() => document.activeElement.dataset.confirm")
    _confirm(page, "battery")
    second = page.evaluate("() => document.activeElement.dataset.confirm")
    _confirm(page, "display")
    last = page.evaluate("() => document.activeElement.id")

    assert (first, second, last) == ("battery", "display", "prepare-selftest-continue")


def test_continue_anyway_names_each_check_in_french(start):
    page = _failed(start, lang="fr")
    _click(page, "anyway")
    view = _view(page)

    assert [row["slot"] for row in view["rows"]][1:] == [
        "Confirmer : Batterie", "Confirmer : Écran"]


# the words the controller holds and reports


def test_verdicts_kept_continue_anyway_confirms_only_the_failed_check(start):
    page = _only_battery_failed(start)
    _click(page, "anyway")
    _confirm(page, "battery")
    _click(page, "continue")

    assert _results(page) == [{"outcome": "confirmed", "checks": {
        "wifi": "ok", "battery": "confirmed", "display": "ok"}}]


def test_verdicts_kept_a_display_alone_failed_is_confirmed_and_the_rest_stay_ok(start):
    page = _begun(start)
    _say(page, _block(display="display fail why=init"))
    _click(page, "anyway")
    _confirm(page, "display")
    _click(page, "continue")

    assert _results(page)[0]["checks"] == {
        "wifi": "ok", "battery": "ok", "display": "confirmed"}


def test_verdicts_kept_skip_from_a_failed_result_passes_the_held_words_unchanged(start):
    page = _failed(start)

    _click(page, "skip")

    assert _results(page) == [{"outcome": "failed", "checks": {
        "wifi": "ok", "battery": "failed", "display": "failed"}}]


def test_verdicts_kept_skip_while_confirming_does_not_turn_a_failure_into_confirmed(start):
    page = _failed(start)
    _click(page, "anyway")
    _confirm(page, "battery")

    _run(page, "rig.step.skip();")

    assert _results(page)[0]["checks"] == {
        "wifi": "ok", "battery": "failed", "display": "failed"}


def test_confirm_reset_backing_out_and_coming_back_starts_with_nothing_confirmed(start):
    page = _failed(start)
    _click(page, "anyway")
    _confirm(page, "battery")
    _click(page, "back")
    view = _view(page)

    assert view["confirm"]["hidden"] and _shown(view) == ["again", "anyway", "skip"]
    assert not view["alert"]["hidden"]
    _click(page, "anyway")
    view = _view(page)
    assert [row["slotButtons"] for row in view["rows"]] == [0, 1, 1]
    assert page.locator("#prepare-selftest-continue").is_disabled()


def test_confirm_reset_a_new_run_starts_with_nothing_confirmed(start):
    page = _failed(start)
    _click(page, "anyway")
    _confirm(page, "battery")
    _click(page, "back")
    _click(page, "again")
    page.wait_for_function("() => window.__rig.listens.length === 2")
    _run(page, "rig.report('open');")
    _say(page, _block(battery="battery fail mv=0", display="display fail why=timeout"))

    _click(page, "anyway")

    assert [row["slotButtons"] for row in _view(page)["rows"]] == [0, 1, 1]
    assert page.locator("#prepare-selftest-continue").is_disabled()


# exits


def _exit_by(page, how):
    if how == "skip":
        _click(page, "skip")
    elif how == "done":
        _click(page, "done")
    elif how == "continue":
        _click(page, "anyway")
        _confirm(page, "battery")
        _click(page, "continue")
    elif how == "destroy":
        _run(page, "rig.step.destroy();")
    else:
        _run(page, "window.dispatchEvent(new Event('pagehide'));")


@pytest.mark.parametrize("how", ("skip", "done", "continue", "destroy", "pagehide"))
def test_exits_each_stops_the_reader_and_clears_the_timers_and_a_second_exit_does_nothing(
        start, how):
    if how == "done":
        page = _passed(start)
    elif how == "continue":
        page = _only_battery_failed(start)
    else:
        page = _begun(start)
        _say(page, [PREFIX + "start"])

    _exit_by(page, how)

    assert _stops(page) == [0]
    assert _run(page, "return rig.pending();") == 0
    reported = len(_results(page))
    assert reported == (0 if how in ("destroy", "pagehide") else 1)
    thrown = page.evaluate("""() => {
      const rig = window.__rig;
      try { for (const name of ['skip', 'done', 'destroy']) rig.step[name](); }
      catch (error) { return String(error); }
      window.dispatchEvent(new Event('pagehide'));
      return null;
    }""")
    assert thrown is None
    assert _stops(page) == [0] and len(_results(page)) == reported


def test_exits_a_reader_that_goes_on_talking_after_an_exit_changes_nothing(start):
    page = _begun(start)
    _click(page, "skip")
    page.evaluate(_OBSERVE_JS)

    _run(page, "rig.listens[0].onText(arg.join('\\n') + '\\n'); rig.listens[0].onState('lost');",
         _block())

    assert page.evaluate(_MUTATIONS_JS) == 0
    assert len(_results(page)) == 1 and _view(page)["state"] == "skipped"


def test_exits_destroy_puts_the_step_back_as_it_was_and_the_controller_begins_again(start):
    page = _failed(start)
    page.evaluate(_OBSERVE_JS)
    inert = _view(_open(start))

    _run(page, "rig.step.destroy();")
    view = _view(page)

    assert {key: view[key] for key in ("state", "stepState", "reached", "current")} == {
        key: inert[key] for key in ("state", "stepState", "reached", "current")}
    assert view["rows"] == inert["rows"] and view["buttons"] == inert["buttons"]
    assert view["alert"] == inert["alert"] and view["headline"] == inert["headline"]
    _run(page, "rig.step.begin(arg); rig.report('open');", OTHER_ADDRESS)
    assert _live_state(page) == "waiting" and _run(page, "return rig.listens.length;") == 2


def test_exits_a_reader_stopped_before_its_promise_resolves_is_stopped_when_it_does(start):
    page = _open(start, listenAs="promise")
    _run(page, "rig.step.begin(arg);", ADDRESS)
    _click(page, "skip")
    assert _stops(page) == []

    _run(page, "rig.resolveListen();")
    page.wait_for_function("() => window.__rig.stops.length === 1")

    assert _stops(page) == [0]


@pytest.mark.parametrize("shape", ("object", "promise"))
def test_exits_the_reader_may_be_an_object_with_stop_or_a_promise_of_one(start, shape):
    page = _open(start, listenAs=shape)
    _run(page, "rig.step.begin(arg);", ADDRESS)
    if shape == "promise":
        _run(page, "rig.resolveListen();")
        page.wait_for_timeout(50)

    _click(page, "skip")
    page.wait_for_function("() => window.__rig.stops.length === 1")

    assert _stops(page) == [0]


def test_exits_a_host_that_fails_to_take_the_report_does_not_stop_the_step_ending(start):
    page = _passed(start)
    _run(page, "rig.resultThrows = true;")

    _click(page, "done")

    assert _view(page)["stepState"] == "done" and len(_results(page)) == 1


# what the reader reports


def test_reader_a_port_that_never_comes_back_is_a_lost_frame_with_run_again_and_skip(start):
    page = _begun(start)

    _run(page, "rig.report('gone');")
    view = _view(page)

    assert view["state"] == "lost" and _shown(view) == ["again", "skip"]
    assert _stops(page) == [0]
    _click(page, "skip")
    assert _results(page) == [{"outcome": "lost", "checks": UNKNOWN}]


def test_reader_no_port_to_listen_on_is_a_lost_frame_never_a_hang(start):
    page = _open(start)
    _run(page, "rig.throwOnListen = true; rig.step.begin(arg);", ADDRESS)
    view = _view(page)

    assert view["state"] == "lost"
    assert view["note"]["text"] == _texts(page)["selftest_device_lost"]
    assert _shown(view) == ["again", "skip"]


def test_reader_a_device_lost_before_any_start_marker_is_no_result_not_a_failure(start):
    page = _begun(start)

    _run(page, "rig.report('lost');")

    assert _live_state(page) == "not_reported"
    assert _stops(page) == [0]


def test_reader_the_window_and_interval_are_passed_on_only_when_given(start):
    given = _open(start, options={"listenWindowMs": 1234, "listenIntervalMs": 56})
    _run(given, "rig.step.begin(arg);", ADDRESS)
    plain = _open(start)
    _run(plain, "rig.step.begin(arg);", ADDRESS)

    def keys(page):
        return _run(page, "const { windowMs, intervalMs } = rig.listens[0];"
                    " return { windowMs, intervalMs, onText: typeof rig.listens[0].onText,"
                    " onState: typeof rig.listens[0].onState };")

    assert keys(given) == {"windowMs": 1234, "intervalMs": 56, "onText": "function",
                           "onState": "function"}
    assert keys(plain) == {"windowMs": None, "intervalMs": None, "onText": "function",
                           "onState": "function"}


# timers


def test_timer_no_marker_is_called_at_the_deadline_from_the_moment_the_reader_opens(start):
    page = _open(start)
    _run(page, "rig.step.begin(arg);", ADDRESS)
    assert _run(page, "return rig.pending();") == 0
    _run(page, "rig.advance(4000); rig.report('open');")
    assert _run(page, "return rig.pending();") == 1

    _run(page, "rig.advance(arg - 1);", NO_MARKER_WAIT_MS)
    assert _live_state(page) == "waiting"
    _run(page, "rig.advance(1);")

    assert _live_state(page) == "not_reported"
    assert _run(page, "return rig.pending();") == 0
    assert _stops(page) == [0]


def test_timer_the_completion_wait_runs_from_the_first_start_marker(start):
    page = _begun(start)
    _run(page, "rig.advance(3000);")
    _say(page, [PREFIX + "start"])
    _run(page, "rig.advance(arg - 1);", COMPLETION_WAIT_MS)
    assert _live_state(page) == "running"
    _run(page, "rig.advance(1);")

    view = _view(page)
    assert view["state"] == "lost" and _shown(view) == ["again", "skip"]
    assert _run(page, "return rig.pending();") == 0


def test_timer_one_timer_follows_the_deadline_and_a_result_leaves_none(start):
    page = _begun(start)
    _say(page, [PREFIX + "start"])
    assert _run(page, "return rig.pending();") == 1
    _say(page, _block())

    assert _run(page, "return rig.pending();") == 0
    _run(page, "rig.advance(60000);")
    assert _live_state(page) == "passed"


def test_timer_a_chatty_frame_does_not_start_a_timer_for_every_chunk(start):
    page = _begun(start)
    _say(page, [PREFIX + "start"])
    before = _run(page, "return rig.setTimers;")

    for _ in range(10):
        _say(page, [PREFIX + "start"])

    assert _run(page, "return rig.setTimers;") == before


# what is shown, state by state, and what is reported


def _scenario(start, name):
    page = {
        "passed": lambda: _passed(start),
        "failed": lambda: _failed(start),
        "confirmed": lambda: _only_battery_failed(start),
        "waiting": lambda: _begun(start),
        "running": lambda: _begun(start),
        "not_reported": lambda: _not_reported(start),
        "lost": lambda: _lost(start),
    }[name]()
    if name == "running":
        _say(page, [PREFIX + "start"])
    return page


_BUTTONS = (
    ("waiting", ["skip"]), ("running", ["skip"]), ("passed", ["done"]),
    ("failed", ["again", "anyway", "skip"]), ("not_reported", ["again", "done"]),
    ("lost", ["again", "skip"]))


@pytest.mark.parametrize("name, buttons", _BUTTONS)
def test_labels_each_state_shows_only_the_buttons_the_mockup_shows(start, name, buttons):
    page = _scenario(start, name)
    view = _view(page)

    assert _shown(view) == buttons
    for button in buttons:
        assert page.locator("#prepare-selftest-" + button).is_visible()


def test_labels_confirming_shows_continue_and_back_only(start):
    page = _failed(start)
    _click(page, "anyway")

    assert _shown(_view(page)) == ["continue", "back"]


_RESULT_RULE = (
    # (how the step is brought to its end, outcome, checks)
    ("passed", "done", "passed", OK_WORDS),
    ("failed", "skip", "failed", {"wifi": "ok", "battery": "failed", "display": "failed"}),
    ("confirmed", "continue", "confirmed",
     {"wifi": "ok", "battery": "confirmed", "display": "ok"}),
    ("waiting", "skip", "skipped", UNKNOWN),
    ("running", "skip", "skipped", UNKNOWN),
    ("not_reported", "done", "not_reported", UNKNOWN),
    ("lost", "skip", "lost", UNKNOWN),
)


@pytest.mark.parametrize("name, how, outcome, checks", _RESULT_RULE)
def test_result_rule_a_complete_result_has_no_unknown_word_and_no_result_has_only_unknown(
        start, name, how, outcome, checks):
    page = _scenario(start, name)
    if how == "continue":
        _exit_by(page, "continue")
    else:
        _click(page, how)

    report = _results(page)

    assert report == [{"outcome": outcome, "checks": checks}]
    words = set(report[0]["checks"].values())
    if outcome in ("passed", "confirmed", "failed"):
        assert "unknown" not in words
    else:
        assert words == {"unknown"}
    if outcome != "confirmed":
        assert "confirmed" not in words


def test_result_words_every_value_of_every_report_is_in_the_closed_set_and_none_is_text(start):
    page = _open(start)
    scenarios = (
        (_block(), "done"), (_block(battery="battery fail mv=3"), "skip"),
        ([PREFIX + "start"], "skip"), (["SKYPANE-SELFTEST v2 start"], "done"),
        (list(_HOSTILE), "skip"))
    for lines, how in scenarios:
        _run(page, "rig.step.begin(arg); rig.report('open');", ADDRESS)
        _say(page, lines)
        _run(page, "rig.step[arg]();", how)
    _run(page, "rig.step.begin(arg); rig.report('open');", ADDRESS)
    _say(page, _block(battery="battery fail mv=0"))
    _click(page, "anyway")
    _confirm(page, "battery")
    _click(page, "continue")

    reports = _results(page)

    assert len(reports) == 6
    for report in reports:
        assert sorted(report) == ["checks", "outcome"]
        assert report["outcome"] in OUTCOMES
        assert sorted(report["checks"]) == ["battery", "display", "wifi"]
        assert set(report["checks"].values()) <= WORDS
    text = json.dumps(reports)
    assert not re.search(r"[0-9]", text) and "ZQX" not in text and "SELFTEST" not in text
    assert ADDRESS.lower().replace(":", "") not in text.lower()
