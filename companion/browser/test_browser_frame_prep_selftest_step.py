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
    result(report) { rig.results.push(JSON.parse(JSON.stringify(report))); },
  };
  rig.step = createSelfTestStep({ texts, host, ...(config.options || {}) });
  rig.pending = () => timers.length;
  rig.advance = (ms) => {
    const end = clock.now + ms;
    for (;;) {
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


def test_markup_a_hostile_run_shows_no_console_text_in_the_log_storage_or_requests(start):
    page = _begun(start)
    requests = []
    page.on("request", lambda request: requests.append(request.url + (request.post_data or "")))
    _say(page, list(_HOSTILE) + _block(wifi="wifi ok n=3 best=-50"))
    page.wait_for_timeout(50)

    stored = page.evaluate("""() => JSON.stringify([
      Object.entries(localStorage), Object.entries(sessionStorage), document.cookie,
      (document.getElementById('prepare-log') || { textContent: '' }).textContent])""")

    assert "ZQX-HOSTILE-7731" not in stored and "SKYPANE-SELFTEST" not in stored
    assert not [item for item in requests if "ZQX" in item or "SELFTEST" in item]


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
