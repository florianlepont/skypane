# SPDX-License-Identifier: AGPL-3.0-only
"""The progress of step 3 of Prepare a frame and Factory reset, in a real
Chromium: the real esptool-js library and the page's own modules against the
simulated ESP32-S3.

One native progress element rises from empty to full by the bytes written and
never moves back; the stage in progress is named at every moment, in the live
status line and in the visible stage line; no byte of the written data is in an
event, the page or the log. A held write (the fake chip withholds one reply
until it is released) lets a test read the page at one exact moment instead of
guessing a delay.
"""
import hashlib
import io
import json
import os
import urllib.parse

import pytest
from PIL import Image

import frame_prep_browser_support as fp
from companion import auth
from server import fleet_db, fleet_ops, hardware

pytestmark = pytest.mark.browser

BAR = "#prepare-progress"
PROGRESS_MODULE = "/static/frame-prep/progress.js"
EVENT_KEYS = {"stage", "region", "written", "total", "attempt", "index", "count"}
APP_ADDRESS = 0x20000

# The regions of a write plan in the order they are written, with addresses
# that do not overlap; the data is generated here, never taken from the page.
PLAN = (
    ("bootloader", 0x0, 4096),
    ("partition_table", 0x8000, 3072),
    ("ota_data", 0xF000, 8192),
    ("app", APP_ADDRESS, 40000),
    ("nvs", 0x9000, 24576),
    ("secret", 0x13000, 12288),
)

_COLLECT_JS = """async (verified) => {
  const events = [];
  const onEvent = (event) => events.push(event);
  if (verified) await window.__flasher.writeVerified(window.__regions, { onEvent });
  else await window.__flasher.writeRegions(window.__regions, { onEvent });
  return events;
}"""

_PURE_JS = """async (arg) => {
  const model = await import(%(module)s);
  %(body)s
}"""

# Records every change of the bar's value with the page state at that moment.
_RECORD_BAR_JS = """
(() => {
  window.__bar = [];
  new MutationObserver((records) => {
    for (const record of records) {
      if (record.target.id !== "prepare-progress") continue;
      const mount = document.getElementById("prepare");
      window.__bar.push([
        Number(record.target.getAttribute("value")), mount ? mount.dataset.state : ""]);
    }
  }).observe(document, { subtree: true, attributes: true, attributeFilter: ["value"] });
})();
"""


# Records every text the status line (the live region) is given.
_RECORD_STATUS_JS = """
(() => {
  window.__status = [];
  new MutationObserver((records) => {
    for (const record of records) {
      if (record.target.id !== "prepare-status") continue;
      window.__status.push(Array.from(record.addedNodes, (node) => node.textContent).join(""));
    }
  }).observe(document, { subtree: true, childList: true });
})();
"""

# The six regions of a write plan in the order they are written, and the words
# the page uses for them in each language.
REGIONS = ("bootloader", "partition_table", "ota_data", "app", "nvs", "secret")
WORDS = {
    "en": {
        "erase": "Erasing: %s", "write": "Writing: %s", "verify": "Verifying: %s",
        "register": "Registering the frame on the server", "restart": "Restarting the frame",
        "regions": ("bootloader", "partition table", "boot data", "application",
                    "settings area", "secret"),
    },
    "fr": {
        "erase": "Effacement\u00a0: %s", "write": "\u00c9criture\u00a0: %s",
        "verify": "V\u00e9rification\u00a0: %s",
        "register": "Enregistrement du cadre sur le serveur",
        "restart": "Red\u00e9marrage du cadre",
        "regions": ("programme de d\u00e9marrage", "table des partitions",
                    "donn\u00e9es de d\u00e9marrage", "application",
                    "zone des r\u00e9glages", "secret"),
    },
}


def _stage_texts(lang, register=None):
    """The status texts of a whole write, in order, in `lang`."""
    words = WORDS[lang]
    names = words["regions"]
    texts = []
    for name in names:
        texts += [words["erase"] % name, words["write"] % name]
    texts += [words["verify"] % name for name in names]
    return texts + [register or words["register"], words["restart"]]


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _observe(rig, lang="en"):
    """Observe the bar and the status line from the first load, in `lang`."""
    rig.page.add_init_script(script=_RECORD_BAR_JS)
    rig.page.add_init_script(script=_RECORD_STATUS_JS)
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])


def _ready_rig(start, lang="en"):
    """A page at step 3 with the chip read and the bar observed."""
    rig = start()
    _observe(rig, lang)
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    return rig


def _status_log(page):
    return page.evaluate("() => window.__status")


def _window(log, texts):
    """The part of `log` that goes from the first of `texts` to the last."""
    start = log.index(texts[0])
    return log[start:log.index(texts[-1], start) + 1]


def _recorded(page):
    return page.evaluate("() => window.__bar")


# ---- the bar, end to end ----------------------------------------------------


def test_bar_rises_from_empty_to_full_for_one_write_and_never_moves_back(start):
    rig = _ready_rig(start)
    page = rig.page
    assert page.locator(BAR).is_hidden()
    assert page.locator(BAR).get_attribute("aria-labelledby") == "prepare-status"

    assert fp.click_prepare(rig) == "done"

    recorded = _recorded(page)
    values = [value for value, _state in recorded]
    top = int(page.locator(BAR).get_attribute("max"))
    assert len(values) >= 3
    assert values == sorted(values), "the bar moved back"
    assert values[0] <= top // 10
    assert values[-1] == top
    assert recorded[-1][1] in ("writing", "verifying", "registering"), recorded[-1]
    assert page.locator(BAR).is_hidden()


def test_bar_is_hidden_before_the_write_and_when_the_next_frame_starts(start):
    rig = _ready_rig(start)
    page = rig.page
    assert page.locator(BAR).count() == 1
    assert page.locator(BAR).is_hidden()
    assert fp.click_prepare(rig) == "done"
    assert page.locator(BAR).is_hidden()
    page.click("#prepare-another")
    assert page.locator(BAR).is_hidden()


# ---- the page at one held moment --------------------------------------------


def _bar(page):
    return int(page.locator(BAR).get_attribute("value")), int(page.locator(BAR).get_attribute("max"))


def _rows(page):
    """The stage list as (stage, state, word) in order."""
    return page.locator("#prepare-stages > li").evaluate_all(
        "items => items.map((item) => [item.dataset.stage, item.dataset.stageState,"
        " item.querySelector('.prepare-stages__state span').textContent])")


def _hold_write(rig, address=fp.APP_ADDRESS):
    rig.page.click("#prepare-go")
    fp.wait_for_chip_event(rig.page, "paused")


def test_pause_the_bar_stands_between_empty_and_full_while_the_application_is_held(start):
    rig = _ready_rig(start)
    page = rig.page
    fp.pause_write(page, fp.APP_ADDRESS, 0)

    _hold_write(rig)

    assert page.locator("#prepare").get_attribute("data-state") == "writing"
    assert page.locator(BAR).is_visible()
    value, top = _bar(page)
    assert 0 < value < top
    fp.resume_write(page)
    assert fp.wait_state(page, "done", "failed") == "done"
    assert _bar(page)[0] == top


def test_pause_the_stage_line_the_status_and_the_list_name_the_application(start):
    rig = _ready_rig(start)
    page = rig.page
    fp.pause_write(page, fp.APP_ADDRESS, 0)

    _hold_write(rig)

    assert page.locator("#prepare-stage").inner_text() == "Writing: application"
    assert page.locator("#prepare-status").text_content() == "Writing: application"
    assert page.locator("#prepare-sub").inner_text() == (
        "Keep this tab in front and the cable plugged in.")
    assert page.locator("#prepare-percent").inner_text().endswith("%")
    rows = _rows(page)
    assert [(stage, state) for stage, state, _word in rows] == [
        ("connect", "done"), ("bootloader", "done"), ("partition_table", "done"),
        ("ota_data", "done"), ("app", "current"), ("nvs", "later"), ("secret", "later"),
        ("verify", "later"), ("register", "later"), ("restart", "later")]
    assert dict((stage, word) for stage, _state, word in rows)["app"].startswith("Writing")
    assert page.locator('#prepare-stages [data-stage="app"]').get_attribute("aria-current") == "step"
    assert page.locator('#prepare-stages [aria-current="step"]').count() == 1
    # The live status was given one text for each stage reached so far, once each.
    log = _status_log(page)
    stages = log[log.index("Erasing: bootloader"):]
    assert stages[-1] == "Writing: application"
    assert len(stages) == len(set(stages))
    fp.resume_write(page)
    assert fp.wait_state(page, "done", "failed") == "done"


def test_erase_hold_names_the_erase_and_the_bar_equals_the_share_already_written(start):
    rig = _ready_rig(start)
    page = rig.page
    fp.hold_erase(page, fp.APP_ADDRESS)

    page.click("#prepare-go")
    fp.wait_for_chip_event(page, "erase-held")

    assert page.locator("#prepare-stage").inner_text() == "Erasing: application"
    assert page.locator("#prepare-status").text_content() == "Erasing: application"
    rows = {stage: (state, word) for stage, state, word in _rows(page)}
    assert rows["app"] == ("current", "Erasing")
    assert rows["bootloader"][0] == "done" and rows["nvs"][0] == "later"
    sizes = {name: len(data) for name, data in rig.files.items()}
    sizes.update(nvs=fp.NVS_SIZE, secret=fp.SECRET_SIZE)
    written = sizes["bootloader"] + sizes["partition_table"] + sizes["ota_data"]
    value, top = _bar(page)
    assert value == written * top // sum(sizes.values())
    assert page.locator("#prepare").get_attribute("data-state") == "writing"
    fp.release_erase(page)
    assert fp.wait_state(page, "done", "failed") == "done"


# ---- the pure model ---------------------------------------------------------


@pytest.fixture(scope="module")
def module_server(module_app_server_factory):
    return module_app_server_factory()


@pytest.fixture
def modules(new_context, module_server):
    """A page on which the served modules can be imported by URL."""
    page = new_context().new_page()
    page.goto(module_server.url("/static/style.css"))
    return page


def _pure(page, body, arg=None):
    """Run `body` (a function body) with the served progress module as `model`
    and `arg`, in the page, and return what it returns."""
    script = _PURE_JS % {"module": json.dumps(PROGRESS_MODULE), "body": body}
    return page.evaluate(script, arg)


_MAKE = """
  const regions = arg.lengths.map(([name, length]) => ({ name, data: new Uint8Array(length) }));
  const progress = model.createProgress(regions);
"""


def test_pure_model_weighs_each_region_by_its_raw_length(modules):
    result = _pure(modules, _MAKE + """
      const out = [];
      out.push(progress.onWrite("a", 50, 100));
      out.push(progress.onWrite("c", 300, 600));
      out.push(progress.onWrite("b", 300, 300));
      out.push(progress.onWrite("c", 600, 600));
      out.push(progress.onWrite("a", 100, 100));
      return out;
    """, {"lengths": [["a", 100], ["b", 300], ["c", 600]]})
    assert result == pytest.approx([0.05, 0.35, 0.65, 0.95, 1.0])


def test_pure_model_never_moves_back_clamps_and_ignores_what_it_does_not_know(modules):
    result = _pure(modules, _MAKE + """
      progress.onWrite("b", 300, 300);
      const full = progress.fraction();
      const again = progress.onWrite("b", 0, 300);
      const clamped = progress.onWrite("a", 5000, 100);
      const unknown = progress.onWrite("nope", 1, 2);
      const garbage = progress.onWrite("c", NaN, -5);
      return { full, again, clamped, unknown, garbage, fraction: progress.fraction() };
    """, {"lengths": [["a", 100], ["b", 300], ["c", 600]]})
    assert result["again"] == pytest.approx(result["full"])
    assert result["clamped"] == pytest.approx(0.4)
    assert result["unknown"] == pytest.approx(0.4)
    assert result["garbage"] >= 0.4
    assert result["fraction"] <= 1.0


def test_pure_model_counts_an_empty_region_as_written_and_ends_at_one(modules):
    result = _pure(modules, _MAKE + """
      const before = progress.regionFraction("x");
      progress.onWrite("x", 0, 0);
      const empty = progress.regionFraction("x");
      const half = progress.onWrite("y", 5, 10);
      const end = progress.complete();
      const nothing = model.createProgress([]).fraction();
      const onlyEmpty = model.createProgress([{ name: "z", data: new Uint8Array(0) }]);
      return { before, empty, half, end, after: progress.fraction(), nothing,
               onlyEmpty: onlyEmpty.onWrite("z", 0, 0) };
    """, {"lengths": [["x", 0], ["y", 10]]})
    assert result["before"] == 0 and result["empty"] == 1
    assert result["half"] == pytest.approx(0.5)
    assert result["end"] == 1 and result["after"] == 1
    assert result["nothing"] == 0
    assert result["onlyEmpty"] == 1


def test_pure_model_does_not_depend_on_the_order_of_the_calls(modules):
    result = _pure(modules, """
      const calls = [["a", 40, 100], ["b", 300, 300], ["c", 100, 600], ["a", 100, 100], ["c", 600, 600]];
      const run = (order) => {
        const regions = [["a", 100], ["b", 300], ["c", 600]].map(
          ([name, length]) => ({ name, data: new Uint8Array(length) }));
        const progress = model.createProgress(regions);
        for (const index of order) progress.onWrite(...calls[index]);
        return progress.fraction();
      };
      return [run([0, 1, 2, 3, 4]), run([4, 2, 1, 3, 0]), run([1, 4, 0, 2, 3])];
    """)
    assert result == pytest.approx([1.0, 1.0, 1.0])


def test_pure_stage_helpers_name_the_row_and_the_state_of_every_row(modules):
    result = _pure(modules, """
      const regions = [{ name: "app", data: new Uint8Array(1) }, { name: "nvs", data: new Uint8Array(1) }];
      const rows = model.stageRows(regions);
      const again = model.describeEvent({ stage: "write", region: "app", attempt: 1 });
      const first = model.describeEvent({ stage: "write", region: "app", attempt: 0 });
      return {
        rows,
        again, first,
        rowOfErase: model.rowOf(model.describeEvent({ stage: "erase", region: "nvs", attempt: 0 })),
        rowOfVerify: model.rowOf(model.describeEvent({ stage: "verify", region: "app", attempt: 0 })),
        rowOfRegister: model.rowOf(model.describeEvent({ stage: "register" })),
        states: model.rowStates(rows, "nvs"),
        statesVerify: model.rowStates(rows, "verify"),
        statesAgain: model.rowStates(rows, "app", (row) => row === "nvs"),
        statesUnknown: model.rowStates(rows, "nowhere"),
        sameKey: model.stageKey(first) === model.stageKey(again),
        sameKeyTwice: model.stageKey(first) === model.stageKey({ ...first }),
      };
    """)
    assert result["rows"] == ["connect", "app", "nvs", "verify", "register", "restart"]
    assert result["again"] == {"stage": "write", "region": "app", "again": True, "attempt": 1}
    assert result["first"]["again"] is False
    assert (result["rowOfErase"], result["rowOfVerify"], result["rowOfRegister"]) == (
        "nvs", "verify", "register")
    assert result["states"] == ["done", "done", "current", "later", "later", "later"]
    assert result["statesVerify"] == ["done", "done", "done", "current", "later", "later"]
    assert result["statesAgain"] == ["done", "current", "done", "later", "later", "later"]
    assert result["statesUnknown"] == ["later"] * 6
    assert result["sameKey"] is False and result["sameKeyTwice"] is True


# ---- the events of the flasher ----------------------------------------------


@pytest.fixture
def chip(new_context, app_server_in_process):
    """A page with the real flasher connected to the simulated chip and the
    regions of PLAN loaded as `window.__regions`."""
    context = new_context()
    fp.install(context)
    page = context.new_page()
    fp.open_login_page(page, app_server_in_process)
    fp.connect(page)
    data = {
        "secret": fp.plant_canary(fp.deterministic_bytes("secret", 12288)),
        "nvs": b"\xff" * 24576,
        "ota_data": b"\xff" * 8192,
    }
    fp.load_regions(page, [
        {"name": name, "address": address,
         "data": data.get(name) or fp.deterministic_bytes(name, length)}
        for name, address, length in PLAN])
    yield page
    context.close()


def _collect(page, verified=True):
    return page.evaluate(_COLLECT_JS, verified)


def _runs(events):
    """The events with consecutive repeats of one (stage, region, attempt) folded."""
    folded = []
    for event in events:
        key = (event["stage"], event["region"], event["attempt"])
        if not folded or folded[-1] != key:
            folded.append(key)
    return folded


def test_event_erase_is_named_before_the_first_byte_of_every_region_in_plan_order(chip):
    events = _collect(chip)

    names = [name for name, _address, _length in PLAN]
    expected = []
    for name in names:
        expected += [("erase", name, 0), ("write", name, 0)]
    expected += [("verify", name, 0) for name in names]
    assert _runs(events) == expected
    assert events[0]["stage"] == "erase" and events[0]["region"] == "bootloader"
    for name in names:
        writes = [e for e in events if e["stage"] == "write" and e["region"] == name]
        assert writes[0]["written"] == 0
        assert writes[-1]["written"] == writes[-1]["total"] > 0
        assert [e["written"] for e in writes] == sorted(e["written"] for e in writes)


def test_event_verify_names_each_region_with_its_index_and_the_count(chip):
    events = _collect(chip)

    verifies = [e for e in events if e["stage"] == "verify"]
    assert [(e["region"], e["index"], e["count"]) for e in verifies] == [
        (name, index, len(PLAN)) for index, (name, _a, _l) in enumerate(PLAN)]
    assert all(e["written"] is None and e["total"] is None for e in verifies)
    snapshot = fp.chip_snapshot(chip)
    assert snapshot["md5Commands"] == len(PLAN)


def test_event_holds_only_counts_and_names_never_a_byte_of_the_data(chip):
    events = _collect(chip)

    assert events
    for event in events:
        assert set(event) == EVENT_KEYS
        assert isinstance(event["region"], str)
        for key in ("written", "total", "attempt", "index", "count"):
            assert event[key] is None or isinstance(event[key], int)
    text = json.dumps(events)
    assert "CANARY" not in text
    assert all(len(str(value)) < 40 for event in events for value in event.values())


def test_event_retry_names_only_the_region_that_is_written_again(chip):
    fp.flip_digest(chip, APP_ADDRESS, 1)

    events = _collect(chip)

    first = [e for e in events if e["attempt"] == 0]
    retry = [e for e in events if e["attempt"] == 1]
    assert {e["region"] for e in first} == {name for name, _a, _l in PLAN}
    assert {e["region"] for e in retry} == {"app"}
    assert _runs(retry) == [("erase", "app", 1), ("write", "app", 1), ("verify", "app", 1)]
    assert all(e["count"] == 1 and e["index"] == 0 for e in retry)
    assert not [e for e in events if e["attempt"] == 2]


def test_event_a_handler_that_throws_does_not_fail_the_write(chip):
    result = chip.evaluate("""async () => {
      let seen = 0;
      await window.__flasher.writeRegions(window.__regions, {
        onEvent: () => { seen += 1; throw new Error("display bug"); } });
      return seen;
    }""")
    assert result > len(PLAN)
    assert len(fp.chip_snapshot(chip)["writes"]) == len(PLAN)


def test_pause_hook_holds_the_write_inside_a_region_and_releases_it_on_request(chip):
    fp.pause_write(chip, APP_ADDRESS, 16384)
    chip.evaluate("""() => {
      window.__events = [];
      window.__done = window.__flasher.writeRegions(window.__regions, {
        onEvent: (event) => window.__events.push(event) }).then(() => true);
    }""")

    fp.wait_for_chip_event(chip, "paused")

    held = chip.evaluate("() => window.__events.filter((e) => e.stage === 'write' && e.region === 'app')")
    assert held and 0 < held[-1]["written"] < held[-1]["total"]
    assert any(e["type"] == "paused" for e in fp.chip_snapshot(chip)["events"])
    assert chip.evaluate("() => window.__events.at(-1).region") == "app"
    fp.resume_write(chip)
    assert chip.evaluate("() => window.__done") is True
    assert any(e["type"] == "resumed" for e in fp.chip_snapshot(chip)["events"])
    written = fp.chip_snapshot(chip)["writes"]
    assert [APP_ADDRESS, 40000] in written


def test_erase_hold_keeps_the_begin_reply_of_a_region_until_it_is_released(chip):
    fp.hold_erase(chip, APP_ADDRESS)
    chip.evaluate("""() => {
      window.__events = [];
      window.__done = window.__flasher.writeRegions(window.__regions, {
        onEvent: (event) => window.__events.push(event) }).then(() => true);
    }""")

    fp.wait_for_chip_event(chip, "erase-held")

    seen = chip.evaluate("() => window.__events.map((e) => e.stage + ':' + e.region)")
    assert seen[-1] == "erase:app"
    assert "write:app" not in seen
    fp.release_erase(chip)
    assert chip.evaluate("() => window.__done") is True
    assert any(e["type"] == "erase-released" for e in fp.chip_snapshot(chip)["events"])


# ---- the stages in two languages, on both pages -----------------------------


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_stage_order_the_status_line_names_every_stage_once_in_plan_order(start, lang):
    rig = start()
    _observe(rig, lang)
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"

    expected = _stage_texts(lang)
    log = _status_log(rig.page)
    assert _window(log, expected) == expected, "one text for each stage, in order, once"


def test_live_region_quiet_one_change_per_stage_and_none_for_the_blocks(start):
    rig = _ready_rig(start)
    page = rig.page
    assert page.locator("#prepare-status").get_attribute("aria-live") == "polite"
    bar_writes = []

    assert fp.click_prepare(rig) == "done"

    stages = _window(_status_log(page), _stage_texts("en"))
    assert len(stages) == len(_stage_texts("en")) == 20
    assert all(a != b for a, b in zip(stages, stages[1:]))
    # The bar itself moves for every block; the status line did not move with it.
    bar_writes = _recorded(page)
    assert len(bar_writes) >= 2


def test_connect_the_connecting_text_is_kept_for_the_connect_stage(start):
    rig = start()
    _observe(rig)
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"

    log = _status_log(rig.page)
    assert log.index("Connecting to the frame\u2026") < log.index(
        "Checking this frame with the server\u2026")


def _prepared_pending(state_dir):
    """A frame the console prepared and nobody has paired, with the pairing
    directory the Reset page expects."""
    conn = fleet_db.connect(state_dir)
    try:
        done = fleet_ops.prepare_commit(
            conn, state_dir, fp.CHIP_MAC, hardware.LEGACY_KEY, fp.RELEASE_TAG,
            hashlib.sha256(b"fake-enrolment-secret-before").hexdigest(),
            fleet_db.AuditActor(None, "test", "127.0.0.1"), profile="plane")
    finally:
        conn.close()
    directory = fleet_ops.pairing_dir(state_dir, done.pending_id)
    os.makedirs(directory)
    with open(os.path.join(directory, "state.json"), "w", encoding="utf-8") as handle:
        handle.write("{}")


def _reset_rig(start, lang):
    rig = start()
    _observe(rig, lang)
    _prepared_pending(rig.server.state_dir)
    fragment = urllib.parse.urlencode({
        "type": hardware.LEGACY_KEY, "release": fp.RELEASE_TAG, "address": fp.CHIP_MAC})
    rig.page.goto(rig.server.url("/fleet/reset#" + fragment))
    fp.wait_state(rig.page, "idle")
    fp.press_continue(rig.page)
    assert fp.choose_port(rig, "ready") == "ready"
    rig.page.fill("#prepare-confirm", fp.CHIP_MAC)
    return rig


@pytest.mark.parametrize("lang, held, register", (
    ("en", "Writing: application", "Replacing the frame's secret on the server\u2026"),
    ("fr", "\u00c9criture\u00a0: application",
     "Remplacement du secret du cadre sur le serveur\u2026"),
))
def test_both_pages_the_reset_page_shows_the_same_bar_and_stage_line(start, lang, held, register):
    rig = _reset_rig(start, lang)
    page = rig.page
    fp.pause_write(page, fp.APP_ADDRESS, 0)

    _hold_write(rig)

    assert page.locator("#prepare-stage").inner_text() == held
    assert page.locator(BAR).is_visible()
    value, top = _bar(page)
    assert 0 < value < top
    states = dict((stage, state) for stage, state, _word in _rows(page))
    assert states["app"] == "current" and states["ota_data"] == "done"
    fp.resume_write(page)
    assert fp.wait_state(page, "done", "failed") == "done"
    log = _status_log(page)
    assert register in log
    assert _bar(page)[0] == top
    assert page.locator(BAR).is_hidden()


# ---- the look ---------------------------------------------------------------

_LOOK_JS = """() => {
  const bar = document.getElementById("prepare-progress");
  const items = Array.from(document.querySelectorAll("#prepare-stages > li"));
  const style = getComputedStyle(bar);
  const root = document.documentElement;
  return {
    barHeight: bar.getBoundingClientRect().height,
    barRadius: style.borderTopLeftRadius,
    box: (() => { const r = bar.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })(),
    first: getComputedStyle(items[0]).backgroundColor,
    second: getComputedStyle(items[1]).backgroundColor,
    rowHeight: items[1].getBoundingClientRect().height,
    pageOverflow: root.scrollWidth - root.clientWidth,
    mountOverflow: document.getElementById("prepare").scrollWidth
      - document.getElementById("prepare").clientWidth,
    rightmost: Math.max(...items.map((item) => item.getBoundingClientRect().right)),
    width: root.clientWidth,
  };
}"""


def _bar_pixels(page, box):
    """The colour of the filled end and of the empty end of the bar, as drawn."""
    x, y, width, height = box
    image = Image.open(io.BytesIO(page.screenshot(
        clip={"x": x, "y": y, "width": width, "height": height}))).convert("RGB")
    middle = image.height // 2
    return image.getpixel((1, middle)), image.getpixel((image.width - 2, middle))


def _look(start, width, scheme):
    rig = start()
    _observe(rig)
    rig.page.set_viewport_size({"width": width, "height": 900})
    rig.page.emulate_media(color_scheme=scheme)
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    fp.pause_write(rig.page, fp.APP_ADDRESS, 0)
    _hold_write(rig)
    look = rig.page.evaluate(_LOOK_JS)
    look["fill"], look["track"] = _bar_pixels(rig.page, look["box"])
    fp.resume_write(rig.page)
    assert fp.wait_state(rig.page, "done", "failed") == "done"
    return look


@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("width", (320, 390))
def test_layout_the_bar_and_the_list_hold_without_horizontal_scroll_on_a_phone(
        start, width, scheme):
    look = _look(start, width, scheme)

    assert look["pageOverflow"] <= 0 and look["mountOverflow"] <= 0
    assert look["rightmost"] <= look["width"]
    assert look["barHeight"] >= 4
    assert look["fill"] != look["track"]
    # The Console draws its stage rows on the zebra tint on a phone as from 960px.
    assert look["second"] != "rgba(0, 0, 0, 0)", "every second stage row is on the zebra tint"


@pytest.mark.parametrize("scheme", ("light", "dark"))
def test_layout_the_console_draws_a_flat_six_pixel_bar_and_zebra_rows(start, scheme):
    look = _look(start, 1280, scheme)

    assert look["barHeight"] == 6 and look["barRadius"] == "3px"
    assert look["fill"] != look["track"]
    assert look["first"] == "rgba(0, 0, 0, 0)" and look["second"] != "rgba(0, 0, 0, 0)"
    assert look["rowHeight"] >= 36
    assert look["pageOverflow"] <= 0
