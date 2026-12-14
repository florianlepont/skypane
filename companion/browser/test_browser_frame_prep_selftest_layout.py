# SPDX-License-Identifier: AGPL-3.0-only
"""The look of the self-test step (step 4) of Prepare a frame, in a real Chromium.

The real Prepare page is served and the step is put into each state by script, the
way the controller will: the attribute on the step, the verdict on each row, the
words from the page's own configuration (so the French wording is measured too)
and the buttons a state offers. These tests prove the styles and the markup; the
controller's behaviour is tested apart.

What is asserted for every state: no horizontal scroll at 320, 390 and 1440 px,
every button tall enough (44 px below the Console, the Console control height from
960 px), a visible word and icon for every verdict, text that reads at 4.5:1 and
icons at 3:1 in both themes, a grey no-result state that is neither an alert nor in
the error colour, and an unknown check that can never be read as a pass.
"""
import json

import pytest

import frame_prep_browser_support as fp
from companion import auth
from skypane_contrast_check import WCAG_AA_NORMAL_TEXT, WCAG_AA_UI_COMPONENT, contrast_ratio

pytestmark = pytest.mark.browser

STEP = '[data-prepare-step="selftest"]'
NARROW_BUTTON_PX = 44
CONSOLE_FLOOR_PX = 960
CONSOLE_CONTROL_PX = 30
WIDTHS = (320, 390, 1440)

# What a script shows in each state: the step's own state, the status line, the sentence
# under it, the note or the alert, the rows (verdict, word, detail) and the buttons.
# A text is ("key", argument, ...) of the page's configuration; an argument can be a text.
_BATTERY_OK = ("res_battery_ok", "3840", ("verdict_voltage_plausible",))
_NETWORK_OK = ("res_network_ok", "12", "-48")
_OK_ROWS = (
    ("ok", ("ck_ok",), _NETWORK_OK),
    ("ok", ("ck_ok",), _BATTERY_OK),
    ("ok", ("ck_ok",), ("res_display_ok",)),
)
STATES = {
    "waiting": dict(
        status=("selftest_waiting",), sub=("selftest_waiting_sub",),
        rows=(("pending", ("ck_wait",), ("res_waiting",)),) * 3, buttons=("skip",)),
    "running": dict(
        status=("selftest_running",),
        rows=(_OK_ROWS[0], _OK_ROWS[1], ("pending", ("ck_run",), ("res_pending",))),
        buttons=("skip",)),
    "passed": dict(status=("selftest_passed",), rows=_OK_ROWS, buttons=("done",)),
    "failed": dict(
        status=("selftest_failed",), alert=(("selftest_failed",), ("selftest_failed_text",)),
        rows=(_OK_ROWS[0], ("failed", ("ck_fail",), ("res_battery_fail",)),
              ("failed", ("ck_fail",), ("res_display_timeout",))),
        buttons=("again", "anyway", "skip")),
    "not_reported": dict(
        note=("selftest_not_reported",), buttons=("again", "done")),
    "lost": dict(
        note=("selftest_device_lost",),
        rows=(_OK_ROWS[0], ("unknown", ("ck_none",), ("res_none",)),
              ("unknown", ("ck_none",), ("res_none",))),
        buttons=("again", "skip")),
    "skipped": dict(collapsed=("selftest_skipped",), buttons=()),
}
# The failed state while each failed check is being confirmed: the sentence that asks for
# it, a place for each confirmation and the two buttons that end the confirming.
CONFIRMING = dict(
    state="failed", confirm=True, rows=STATES["failed"]["rows"], buttons=("continue", "back"))

_SHOW_JS = """(spec) => {
  const mount = document.getElementById("prepare");
  const texts = JSON.parse(mount.dataset.prepare).texts;
  const fill = (entry) => {
    let text = texts[entry[0]];
    for (const argument of entry.slice(1)) {
      text = text.replace("%s", Array.isArray(argument) ? fill(argument) : argument);
    }
    return text;
  };
  const byId = (id) => document.getElementById("prepare-selftest-" + id);
  const step = document.querySelector('[data-prepare-step="selftest"]');
  for (const other of document.querySelectorAll(".prepare-step")) {
    if (other !== step) {
      other.dataset.stepState = "done";
      other.dataset.reached = "true";
    }
  }
  const collapsed = spec.collapsed !== undefined;
  step.dataset.reached = "true";
  step.dataset.stepState = collapsed ? "done" : "current";
  if (collapsed) step.removeAttribute("aria-current"); else step.setAttribute("aria-current", "step");
  step.dataset.selftestState = spec.state;
  const set = (element, entry) => { element.textContent = entry ? fill(entry) : ""; };
  const status = byId("status");
  status.hidden = spec.status === undefined;
  set(byId("headline"), spec.status);
  byId("sub").hidden = spec.sub === undefined;
  set(byId("sub"), spec.sub);
  byId("note").hidden = spec.note === undefined;
  set(byId("note-text"), spec.note);
  byId("alert").hidden = spec.alert === undefined;
  set(byId("alert-title"), spec.alert && spec.alert[0]);
  set(byId("alert-text"), spec.alert && spec.alert[1]);
  byId("confirm").hidden = !spec.confirm;
  set(byId("summary"), spec.collapsed);
  const checks = byId("checks");
  checks.hidden = spec.rows === undefined;
  (spec.rows || []).forEach(([verdict, word, detail], index) => {
    const row = checks.children[index];
    row.dataset.verdict = verdict;
    row.querySelector(".prepare-check__word").textContent = fill(word);
    row.querySelector(".prepare-check__detail").textContent = fill(detail);
    const slot = row.querySelector("[data-confirm-slot]");
    slot.textContent = "";
    const done = spec.confirm && verdict === "failed" && index === 1;
    if (done) {
      row.dataset.verdict = "confirmed";
      row.querySelector(".prepare-check__word").textContent = texts.selftest_confirmed;
    }
    slot.hidden = !(spec.confirm && verdict === "failed") || done;
    if (!slot.hidden) {
      const name = row.querySelector(".prepare-check__name").textContent;
      const holder = document.createElement("button");
      holder.className = "btn btn--secondary";
      holder.textContent = fill(["selftest_confirm_btn", name]);
      slot.appendChild(holder);
    }
  });
  for (const name of ["again", "anyway", "skip", "done", "continue", "back"]) {
    byId(name).hidden = !spec.buttons.includes(name);
  }
  document.getElementById("prepare-done").hidden = spec.state !== "skipped";
}"""

_MEASURE_JS = """() => {
  const root = document.documentElement;
  const step = document.querySelector('[data-prepare-step="selftest"]');
  const visible = (element) => element.getClientRects().length > 0
    && getComputedStyle(element).visibility !== "hidden";
  const shown = Array.from(step.querySelectorAll("*")).filter(visible);
  const right = Math.max(...shown.map((element) => element.getBoundingClientRect().right));
  const left = Math.min(...shown.map((element) => element.getBoundingClientRect().left));
  const buttons = Array.from(step.querySelectorAll("button")).filter(visible);
  return {
    pageOverflow: root.scrollWidth - root.clientWidth,
    stepOverflow: step.scrollWidth - step.clientWidth,
    width: root.clientWidth,
    right, left,
    buttons: buttons.map((button) => ({
      id: button.id, height: button.getBoundingClientRect().height,
      width: button.getBoundingClientRect().width,
      right: button.getBoundingClientRect().right })),
    stepHeight: step.getBoundingClientRect().height,
  };
}"""

# The ink of each visible element that matches a selector and the ground it is drawn on,
# from the computed styles: the backgrounds from the element up to the page are laid over
# each other from the outermost in.
_GROUND_JS = """(selectors) => {
  const parse = (css) => {
    const numbers = css.match(/-?[0-9.]+(?:e-?[0-9]+)?/g).map(Number);
    const scale = css.startsWith("color(") ? 255 : 1;
    const alpha = numbers.length > 3 ? numbers[3] : 1;
    return [numbers[0] * scale, numbers[1] * scale, numbers[2] * scale, alpha];
  };
  const over = (top, under) => top.slice(0, 3).map(
    (channel, index) => channel * top[3] + under[index] * (1 - top[3]));
  const found = [];
  for (const selector of selectors) {
    document.querySelectorAll(selector).forEach((element, index) => {
      if (element.getClientRects().length === 0) return;
      let ground = null;
      for (let node = element; node; node = node.parentElement) {
        const layer = parse(getComputedStyle(node).backgroundColor);
        if (layer[3] === 0) continue;
        ground = ground === null ? layer : over(ground, layer).concat([1]);
        if (layer[3] === 1 || ground[3] === 1) break;
      }
      const opaque = ground === null ? [255, 255, 255] : ground.slice(0, 3);
      const text = parse(getComputedStyle(element).color);
      found.push({ selector, index, ground: opaque, ink: over(text, opaque),
                   opacity: Number(getComputedStyle(element).opacity),
                   color: getComputedStyle(element).color,
                   text: element.textContent.trim() });
    });
  }
  return found;
}"""

_TOKENS_JS = """() => {
  const probe = document.createElement("i");
  document.body.appendChild(probe);
  const read = (token) => {
    probe.style.color = "var(" + token + ")";
    return getComputedStyle(probe).color;
  };
  const tokens = { ok: read("--color-status-ok"), okText: read("--color-status-ok-text"),
                   error: read("--color-status-error"), warn: read("--color-status-warn") };
  probe.remove();
  return tokens;
}"""

_LOOK_JS = """() => {
  const step = document.querySelector('[data-prepare-step="selftest"]');
  const visible = (element) => element.getClientRects().length > 0;
  const mark = Array.from(step.querySelectorAll(".prepare-selftest__status .prepare-mark"))
    .find(visible);
  const badge = step.querySelector(".prepare-step__badge");
  const number = step.querySelector(".prepare-step__number");
  const noteMark = Array.from(step.querySelectorAll(".prepare-selftest__note .prepare-mark"))
    .find(visible);
  return {
    mark: mark ? [mark.getAttribute("class").split(" ").pop(), getComputedStyle(mark).color] : null,
    noteMark: noteMark ? [noteMark.getAttribute("class").split(" ").pop(),
                          getComputedStyle(noteMark).color] : null,
    badge: [getComputedStyle(badge).backgroundColor, getComputedStyle(number).display],
    alertShown: visible(step.querySelector(".prepare-selftest__alert")),
    noteShown: visible(step.querySelector(".prepare-selftest__note")),
  };
}"""


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _page(start, state, lang="en", width=1440, scheme="light", spec=None):
    """The real Prepare page with the step in `state` (or `spec`), in a language, at a width."""
    rig = start()
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])
    rig.page.set_viewport_size({"width": width, "height": 1200})
    rig.page.emulate_media(color_scheme=scheme)
    fp.open_page(rig, proceed=False)
    shown = dict(STATES[state], state=state) if spec is None else spec
    rig.page.evaluate(_SHOW_JS, shown)
    return rig.page


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(round(channel) for channel in rgb)


def _ink_ratio(item):
    return contrast_ratio(_hex(item["ink"]), _hex(item["ground"]))


# ---- widths and tap sizes ----------------------------------------------------


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("state", tuple(STATES))
def test_layout_every_state_fits_the_width_and_every_button_is_tall_enough(
        start, state, width, lang):
    page = _page(start, state, lang=lang, width=width)

    look = page.evaluate(_MEASURE_JS)

    assert look["pageOverflow"] <= 0 and look["stepOverflow"] <= 0, look
    assert look["left"] >= 0 and look["right"] <= look["width"], look
    assert look["stepHeight"] > 0
    assert len(look["buttons"]) == len(STATES[state]["buttons"]), look
    for button in look["buttons"]:
        assert button["right"] <= look["width"], button
        if width < CONSOLE_FLOOR_PX:
            assert button["height"] >= NARROW_BUTTON_PX, button
        else:
            assert button["height"] >= CONSOLE_CONTROL_PX, button


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("width", WIDTHS)
def test_layout_confirming_each_failed_check_fits_the_width_and_every_button_is_tall_enough(
        start, width, lang):
    page = _page(start, "failed", lang=lang, width=width, spec=CONFIRMING)

    look = page.evaluate(_MEASURE_JS)

    assert look["pageOverflow"] <= 0 and look["stepOverflow"] <= 0, look
    assert look["right"] <= look["width"] and look["left"] >= 0, look
    # Two confirmations (one pressed, one not) and the two buttons that end the confirming.
    assert len(look["buttons"]) == 3, look
    for button in look["buttons"]:
        assert button["height"] >= (
            NARROW_BUTTON_PX if width < CONSOLE_FLOOR_PX else CONSOLE_CONTROL_PX), button
    assert page.locator("#prepare-selftest-continue").is_disabled()


def test_layout_the_console_look_starts_at_960_and_not_below(start):
    below = _page(start, "failed", width=959).evaluate(_MEASURE_JS)
    at_floor = _page(start, "failed", width=960).evaluate(_MEASURE_JS)

    assert min(b["height"] for b in below["buttons"]) >= NARROW_BUTTON_PX
    assert max(b["height"] for b in at_floor["buttons"]) <= NARROW_BUTTON_PX
    assert min(b["height"] for b in at_floor["buttons"]) >= CONSOLE_CONTROL_PX


# ---- one attribute, one look -------------------------------------------------

_STATUS_MARK = {
    "waiting": "prepare-mark--pending", "running": "prepare-mark--pending",
    "passed": "prepare-mark--ok", "failed": "prepare-mark--failed",
    "not_reported": "prepare-mark--unknown", "lost": "prepare-mark--lost"}


@pytest.mark.parametrize("state", tuple(_STATUS_MARK))
def test_state_the_attribute_alone_chooses_the_icon_of_the_status_line(start, state):
    page = _page(start, "passed")
    page.evaluate(
        "(state) => { document.querySelector('[data-prepare-step=\"selftest\"]')"
        ".dataset.selftestState = state; }", state)

    look = page.evaluate(_LOOK_JS)

    assert look["mark"] is not None and look["mark"][0] == _STATUS_MARK[state], look
    visible_marks = page.evaluate(
        "() => Array.from(document.querySelectorAll('[data-prepare-step=\"selftest\"] "
        ".prepare-selftest__status .prepare-mark')).filter(m => m.getClientRects().length)"
        ".length")
    assert visible_marks == 1


def test_state_each_state_has_its_own_look_and_none_rests_on_colour_alone(start):
    looks = {}
    for state in ("waiting", "passed", "failed", "not_reported", "lost", "skipped"):
        page = _page(start, state)
        look = page.evaluate(_LOOK_JS)
        looks[state] = json.dumps(
            [look["mark"], look["noteMark"], look["badge"], look["alertShown"],
             look["noteShown"]])
    assert len(set(looks.values())) == len(looks), looks
    # A state that is not a pass has an icon of its own beside its words.
    assert json.loads(looks["failed"])[0][0] == "prepare-mark--failed"
    assert json.loads(looks["not_reported"])[1][0] == "prepare-mark--unknown"
    assert json.loads(looks["lost"])[1][0] == "prepare-mark--lost"


@pytest.mark.parametrize("state", ("waiting", "passed", "failed", "lost"))
def test_state_every_row_shows_one_icon_and_a_word(start, state):
    page = _page(start, state)

    rows = page.evaluate("""() => Array.from(
      document.querySelectorAll('[data-prepare-step="selftest"] .prepare-check'), (row) => ({
        verdict: row.dataset.verdict,
        word: row.querySelector(".prepare-check__word").textContent,
        icons: Array.from(row.querySelectorAll(".prepare-mark"))
          .filter((mark) => mark.getClientRects().length > 0)
          .map((mark) => mark.getAttribute("class").split(" ").pop()),
      }))""")

    assert len(rows) == 3
    for row in rows:
        assert row["word"].strip(), row
        assert row["icons"] == ["prepare-mark--" + row["verdict"]], row


def test_state_the_failed_alert_keeps_the_alert_role_and_the_grey_state_has_none(start):
    failed = _page(start, "failed")
    assert failed.locator("#prepare-selftest-alert").get_attribute("role") == "alert"
    assert failed.locator("#prepare-selftest-alert").is_visible()
    grey = _page(start, "not_reported")
    assert grey.locator("#prepare-selftest-alert").is_hidden()
    assert grey.evaluate(
        "() => document.getElementById('prepare-selftest-note').closest('[role=alert]')") is None
    assert grey.locator("#prepare-selftest-note").get_attribute("role") == "status"


def test_state_with_no_result_offers_run_again_as_the_main_button_and_done_quietly(start):
    page = _page(start, "not_reported")
    background = "(id) => getComputedStyle(document.getElementById(id)).backgroundColor"

    again = page.evaluate(background, "prepare-selftest-again")
    done = page.evaluate(background, "prepare-selftest-done")
    passed = _page(start, "passed").evaluate(background, "prepare-selftest-done")

    assert again == passed != done, "Done is the main button after a pass, not after no result"
    assert page.locator("#prepare-selftest-again").is_visible()
    assert page.locator("#prepare-selftest-done").is_visible()


# ---- colours ---------------------------------------------------------------

_WORDS = (
    "#prepare-selftest-headline", ".prepare-check__name", ".prepare-check__detail",
    ".prepare-check__word", "#prepare-selftest-alert-title", "#prepare-selftest-alert-text",
    "#prepare-selftest-note-text", ".prepare-step__done", "#prepare-selftest-confirm")
_ICONS = (".prepare-selftest__status .prepare-mark", ".prepare-check .prepare-mark",
          ".prepare-selftest__note .prepare-mark", ".prepare-selftest__alert .pair-alert__icon")


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("state", tuple(STATES))
def test_contrast_every_word_reads_at_4_5_to_1_and_every_icon_at_3_to_1(
        start, state, scheme, lang):
    page = _page(start, state, lang=lang, scheme=scheme)

    words = page.evaluate(_GROUND_JS, [STEP + " " + selector for selector in _WORDS])
    icons = page.evaluate(_GROUND_JS, [STEP + " " + selector for selector in _ICONS])

    assert words, "no word measured"
    for item in words:
        assert item["opacity"] == 1, item
        assert _ink_ratio(item) >= WCAG_AA_NORMAL_TEXT, (scheme, lang, state, item)
    for item in icons:
        assert _ink_ratio(item) >= WCAG_AA_UI_COMPONENT, (scheme, lang, state, item)


@pytest.mark.parametrize("scheme", ("light", "dark"))
def test_contrast_confirming_each_failed_check_reads_at_4_5_to_1(start, scheme):
    page = _page(start, "failed", scheme=scheme, spec=CONFIRMING)

    words = page.evaluate(_GROUND_JS, [
        STEP + " #prepare-selftest-confirm",
        STEP + ' .prepare-check[data-verdict="confirmed"] .prepare-check__word',
        STEP + " [data-confirm-slot] .btn"])

    assert len(words) == 3
    for item in words:
        assert _ink_ratio(item) >= WCAG_AA_NORMAL_TEXT, (scheme, item)


@pytest.mark.parametrize("scheme", ("light", "dark"))
def test_colour_an_unknown_check_never_uses_the_success_colour(start, scheme):
    page = _page(start, "lost", scheme=scheme)
    tokens = page.evaluate(_TOKENS_JS)

    rows = page.evaluate(_GROUND_JS, [
        STEP + ' .prepare-check[data-verdict="unknown"] .prepare-check__word',
        STEP + ' .prepare-check[data-verdict="unknown"] .prepare-mark--unknown',
        STEP + ' .prepare-check[data-verdict="unknown"] .prepare-check__detail'])

    assert len(rows) == 6
    for item in rows:
        assert item["color"] not in (tokens["ok"], tokens["okText"]), item
        assert item["color"] != tokens["error"], item
        assert _ink_ratio(item) >= WCAG_AA_UI_COMPONENT, item
    words = [item for item in rows if "check__word" in item["selector"]]
    assert [item["text"] for item in words] == ["No result", "No result"]
    ok_page = _page(start, "passed", scheme=scheme)
    passed = ok_page.evaluate(_GROUND_JS, [STEP + ' .prepare-check[data-verdict="ok"] .prepare-check__word'])
    assert {item["color"] for item in passed} == {tokens["okText"]}
    assert {item["color"] for item in passed}.isdisjoint({item["color"] for item in words})


@pytest.mark.parametrize("scheme", ("light", "dark"))
def test_colour_a_failed_check_and_the_failed_alert_use_the_error_colour(start, scheme):
    page = _page(start, "failed", scheme=scheme)
    tokens = page.evaluate(_TOKENS_JS)

    failed = page.evaluate(_GROUND_JS, [
        STEP + ' .prepare-check[data-verdict="failed"] .prepare-check__word',
        STEP + " #prepare-selftest-alert-title",
        STEP + " .prepare-selftest__alert .pair-alert__icon"])

    assert len(failed) == 4
    assert {item["color"] for item in failed} == {tokens["error"]}


@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("state", ("not_reported", "lost"))
def test_colour_a_self_test_with_no_verdict_is_a_quiet_note_and_never_the_error_colour(
        start, state, scheme):
    page = _page(start, state, scheme=scheme)
    tokens = page.evaluate(_TOKENS_JS)

    box = page.evaluate("""() => {
      const note = document.getElementById("prepare-selftest-note");
      const style = getComputedStyle(note);
      return { border: style.borderTopColor, background: style.backgroundColor,
               role: note.getAttribute("role"),
               text: document.getElementById("prepare-selftest-note-text").textContent };
    }""")
    ink = page.evaluate(_GROUND_JS, [STEP + " .prepare-selftest__note .prepare-mark",
                                     STEP + " #prepare-selftest-note-text"])

    assert box["role"] == "status"
    assert tokens["error"] not in (box["border"], box["background"])
    assert {item["color"] for item in ink}.isdisjoint({tokens["error"], tokens["ok"]})
    assert not page.locator("#prepare-selftest-alert").is_visible()
    assert page.locator("#prepare-selftest-note .prepare-mark--failed").count() == 0
    # The sentence says the frame was still prepared and registered, and gives no verdict.
    if state == "not_reported":
        assert "all the same" in box["text"] and "may" in box["text"]


def test_colour_the_grey_note_is_grey_and_the_lost_note_has_an_amber_edge(start):
    grey = _page(start, "not_reported").evaluate(
        "() => getComputedStyle(document.getElementById('prepare-selftest-note')).borderTopColor")
    amber = _page(start, "lost").evaluate(
        "() => getComputedStyle(document.getElementById('prepare-selftest-note')).borderTopColor")
    channels = [float(n) for n in grey.replace("rgb(", "").replace("rgba(", "")
                .replace(")", "").replace("/", " ").replace(",", " ").split()[:3]]

    assert max(channels) - min(channels) < 40, "the no-result border is a grey"
    assert grey != amber


# ---- the collapsed line ------------------------------------------------------


@pytest.mark.parametrize("state", ("skipped", "not_reported", "failed", "lost"))
def test_collapsed_a_step_that_is_not_a_pass_keeps_its_number_and_shows_no_check(start, state):
    page = _page(start, state, spec=dict(
        STATES[state], state=state, collapsed=("selftest_skipped",), buttons=()))
    passed = _page(start, "passed", spec=dict(
        STATES["passed"], state="passed", collapsed=("selftest_passed",), buttons=()))

    badge = "() => { const b = document.querySelector('[data-prepare-step=\"selftest\"] " \
        ".prepare-step__badge'); const s = getComputedStyle(b); " \
        "const n = b.querySelector('.prepare-step__number'); " \
        "const i = b.querySelector('.icon'); " \
        "return [s.backgroundColor, getComputedStyle(n).display, getComputedStyle(i).display]; }"
    not_a_pass, a_pass = page.evaluate(badge), passed.evaluate(badge)

    assert not_a_pass[1] != "none" and not_a_pass[2] == "none"
    assert a_pass[1] == "none" and a_pass[2] != "none"
    assert not_a_pass[0] != a_pass[0]


def test_collapsed_a_skipped_step_is_one_line_and_the_finished_panel_follows(start):
    page = _page(start, "skipped")

    assert page.locator(STEP + " .prepare-step__done").is_visible()
    # The collapsed line is the step's name, then what the step says about itself.
    assert page.locator(STEP + " .prepare-step__done").inner_text() == (
        "Self-test \u00b7 Self-test skipped")
    assert page.locator(STEP + " .prepare-step__body").is_hidden()
    assert page.locator("#prepare-done").is_visible()
    assert page.evaluate(
        "() => document.getElementById('prepare-done').getBoundingClientRect().top >"
        " document.querySelector('[data-prepare-step=\"selftest\"]')"
        ".getBoundingClientRect().bottom - 1")


# ---- quiet -------------------------------------------------------------------


@pytest.mark.parametrize("state", ("waiting", "running", "failed", "lost"))
def test_quiet_nothing_in_the_step_animates_or_transitions(start, state):
    page = _page(start, state)

    moving = page.evaluate("""() => Array.from(
      document.querySelectorAll('[data-prepare-step="selftest"], [data-prepare-step="selftest"] *'))
      .filter((element) => {
        const style = getComputedStyle(element);
        return !element.matches(".btn")
          && (style.animationName !== "none" || parseFloat(style.transitionDuration) > 0);
      }).map((element) => element.className)""")

    assert moving == [], "the step's own rows and marks are still; only the shared buttons ease"
