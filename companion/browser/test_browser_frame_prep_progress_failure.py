# SPDX-License-Identifier: AGPL-3.0-only
"""What step 3 of Prepare a frame shows when the write goes wrong, in a real
Chromium: the real esptool-js library and the page's own modules against the
simulated ESP32-S3.

A failed write names the region that was being written, even when the link is
lost before the first byte of a region. The bar stops where it was (it is not
reset and not completed), the failed stage is marked in the stage line and the
list with an icon and a word as well as the colour, and the stages before it
stay done. A region written again after a differing digest never moves the bar
back. A frame written and verified but refused at registration keeps the bar
full and marks the registration. Try again starts from an empty bar. The text
of the failed state keeps a contrast of at least 4.5:1 in both themes and the
page does not scroll sideways, at the Console widths, just below the Console
floor and at a 320 px sanity width.
"""
import hashlib
import json
import os
import re
import urllib.parse

import pytest

import frame_prep_browser_support as fp
from companion import auth
from server import fleet_db, fleet_ops, hardware
from skypane_contrast_check import WCAG_AA_NORMAL_TEXT, contrast_ratio

pytestmark = pytest.mark.browser

BAR = "#prepare-progress"
BLOCK = "#prepare-progress-block"
APP_ADDRESS = fp.APP_ADDRESS
# The regions of a write plan in the order they are written, with addresses that
# do not overlap; the data is generated here, never taken from the page.
PLAN = (
    ("bootloader", 0x0, 4096),
    ("partition_table", 0x8000, 3072),
    ("ota_data", 0xF000, 8192),
    ("app", APP_ADDRESS, 40000),
    ("nvs", 0x9000, 24576),
    ("secret", 0x13000, 12288),
)
ROW_ORDER = ("connect", "bootloader", "partition_table", "ota_data", "app", "nvs", "secret",
             "verify", "register", "restart")
LONG_TOKEN = re.compile(r"[0-9A-Za-z+/=_-]{24,}")

# Records the bar's values, the stage line's texts and the block's failed mark,
# each with the page state at that moment.
_RECORD_JS = """
(() => {
  window.__bar = [];
  window.__stage = [];
  window.__failedMarks = [];
  const state = () => {
    const mount = document.getElementById("prepare");
    return mount ? mount.dataset.state : "";
  };
  new MutationObserver((records) => {
    for (const record of records) {
      const target = record.target;
      if (target.id === "prepare-progress") {
        window.__bar.push([Number(target.getAttribute("value")), state()]);
      } else if (target.id === "prepare-progress-block") {
        window.__failedMarks.push([target.hasAttribute("data-failed"), state()]);
      }
    }
  }).observe(document, {
    subtree: true, attributes: true, attributeFilter: ["value", "data-failed"] });
  new MutationObserver((records) => {
    for (const record of records) {
      const holder = record.target.id ? record.target : record.target.parentElement;
      if (holder && holder.id === "prepare-stage") {
        window.__stage.push([holder.textContent, state()]);
      }
    }
  }).observe(document, { subtree: true, childList: true, characterData: true });
})();
"""

_THROW_JS = """async () => {
  try {
    await window.__flasher.writeVerified(window.__regions, {});
    return null;
  } catch (error) {
    return { step: error.step, region: error.region, detail: error.detail,
             isStep: error.constructor.name };
  }
}"""

_ROWS_JS = """() => Array.from(document.querySelectorAll("#prepare-stages > li"), (item) => ({
  stage: item.dataset.stage,
  state: item.dataset.stageState,
  word: item.querySelector(".prepare-stages__state span").textContent,
  icon: item.querySelector(".prepare-stages__state svg") !== null,
  current: item.getAttribute("aria-current"),
}))"""


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _rig(start, lang="en", width=1280, scheme=None):
    """A page at step 3 with the chip read, the bar and the stage line observed."""
    rig = start()
    rig.page.add_init_script(script=_RECORD_JS)
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])
    rig.page.set_viewport_size({"width": width, "height": 900})
    if scheme:
        rig.page.emulate_media(color_scheme=scheme)
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    return rig


def _fail_in_the_application(rig):
    fp.drop_link_during(rig.page, APP_ADDRESS, 0)
    assert fp.click_prepare(rig) == "failed"


def _bar(page):
    return int(page.locator(BAR).get_attribute("value")), int(page.locator(BAR).get_attribute("max"))


def _rows(page):
    return page.evaluate(_ROWS_JS)


def _states(page):
    return [(row["stage"], row["state"]) for row in _rows(page)]


def _recorded(page, name="__bar"):
    return page.evaluate("(name) => window[name]", name)


def _fail_registration(rig):
    rig.page.route("**/fleet/prepare/commit", lambda route: route.fulfill(status=500, body="{}"))
    assert fp.click_prepare(rig) == "failed"


# ---- the region of a write that fails ----------------------------------------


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


@pytest.mark.parametrize("region, address", [(name, address) for name, address, _l in PLAN])
def test_write_region_a_link_lost_in_a_region_names_that_region(chip, region, address):
    fp.drop_link_during(chip, address, 0)

    error = chip.evaluate(_THROW_JS)

    assert error["isStep"] == "FlashStepError"
    assert (error["step"], error["region"]) == ("write", region)
    assert error["detail"], "the library's own words stay in the detail"


def test_write_region_a_link_lost_before_the_first_byte_names_the_first_region(chip):
    fp.drop_link_after(chip, 0)

    error = chip.evaluate(_THROW_JS)

    assert (error["step"], error["region"]) == ("write", "bootloader")


def test_write_region_a_retry_that_fails_names_the_region_written_again(chip):
    fp.flip_digest(chip, APP_ADDRESS, 1)
    failure = chip.evaluate("""async (address) => {
      let armed = false;
      try {
        await window.__flasher.writeVerified(window.__regions, { onEvent: (event) => {
          if (event.attempt === 1 && !armed) {
            armed = true;
            window.__fakeChip.dropLinkDuring(address, 0);
          }
        } });
        return null;
      } catch (error) {
        return { step: error.step, region: error.region };
      }
    }""", APP_ADDRESS)

    assert failure == {"step": "write", "region": "app"}


def test_write_region_a_digest_that_stays_wrong_names_the_region_and_the_verify_step(chip):
    fp.flip_digest(chip, APP_ADDRESS, 3)

    error = chip.evaluate(_THROW_JS)

    assert (error["step"], error["region"]) == ("verify", "app")


# ---- the bar stops where it was ---------------------------------------------


def test_bar_stops_a_failed_write_keeps_the_last_value_and_the_block(start):
    rig = _rig(start)
    page = rig.page

    _fail_in_the_application(rig)

    assert page.locator(BLOCK).is_visible() and page.locator(BAR).is_visible()
    value, top = _bar(page)
    writing = [item for item, state in _recorded(page) if state == "writing"]
    assert 0 < value < top, "neither reset nor completed"
    assert value == writing[-1], "the value after the failure is the last value shown before it"
    assert page.locator(BLOCK).get_attribute("data-failed") is not None
    assert [v for v, state in _recorded(page) if state == "failed"] == [], "the bar is not touched"
    assert page.locator("#prepare-alert").is_visible()


def test_bar_stops_the_failed_stage_and_region_are_marked_and_the_earlier_stages_stay_done(start):
    rig = _rig(start)
    page = rig.page

    _fail_in_the_application(rig)

    assert _states(page) == [
        ("connect", "done"), ("bootloader", "done"), ("partition_table", "done"),
        ("ota_data", "done"), ("app", "failed"), ("nvs", "later"), ("secret", "later"),
        ("verify", "later"), ("register", "later"), ("restart", "later")]
    rows = {row["stage"]: row for row in _rows(page)}
    assert rows["app"]["word"] == "Failed" and rows["app"]["icon"]
    assert rows["app"]["current"] is None and not any(
        row["icon"] for name, row in rows.items() if name != "app")
    assert page.locator("#prepare-stage").inner_text() == "Writing: application"
    assert page.locator("#prepare-percent").inner_text().startswith("Failed")
    assert page.locator("#prepare-sub").inner_text() == (
        "The bar stopped where it was. Nothing was hidden or reset.")
    assert page.locator("#prepare-status").text_content() == ""
    assert page.locator(".prepare-progress__line svg").count() == 1


@pytest.mark.parametrize("region, address", (
    ("bootloader", 0x0), ("partition_table", 0x8000), ("nvs", fp.NVS_ADDRESS)))
def test_bar_stops_each_region_that_fails_is_the_one_marked(start, region, address):
    rig = _rig(start)
    fp.drop_link_during(rig.page, address, 0)

    assert fp.click_prepare(rig) == "failed"

    failed = [stage for stage, state in _states(rig.page) if state == "failed"]
    assert failed == [region]
    assert dict(_states(rig.page))["connect"] == "done"


def test_bar_stops_a_link_lost_before_the_first_byte_marks_the_first_region(start):
    rig = _rig(start)
    fp.drop_link_after(rig.page, 0)

    assert fp.click_prepare(rig) == "failed"

    failed = [stage for stage, state in _states(rig.page) if state == "failed"]
    assert failed == ["bootloader"]
    assert rig.page.locator("#prepare-stage").inner_text() == "Writing: bootloader"
    assert _bar(rig.page)[0] < _bar(rig.page)[1]


# ---- verify and register ----------------------------------------------------


def test_verify_failure_marks_the_verify_stage_and_keeps_the_bar_at_write_complete(start):
    rig = _rig(start)
    page = rig.page
    fp.flip_digest(page, APP_ADDRESS, 3)

    assert fp.click_prepare(rig) == "failed"

    value, top = _bar(page)
    assert value == top, "the write is complete: the bar stays where the write left it"
    states = dict(_states(page))
    assert states["verify"] == "failed"
    assert all(states[name] == "done" for name in ROW_ORDER[:7])
    assert states["register"] == "later" and states["restart"] == "later"
    assert page.locator("#prepare-stage").inner_text() == "Verifying: application"
    assert "(app)" in page.locator("#prepare-alert").inner_text()
    assert page.locator(BLOCK).get_attribute("data-failed") is not None


def test_commit_failure_keeps_the_bar_full_and_marks_the_register_stage(start):
    rig = _rig(start)
    page = rig.page

    _fail_registration(rig)

    value, top = _bar(page)
    assert value == top
    states = dict(_states(page))
    assert states["register"] == "failed"
    assert all(states[name] == "done" for name in ROW_ORDER[:8])
    assert states["restart"] == "later"
    assert page.locator("#prepare-stage").inner_text() == "Registering the frame on the server"
    assert "could not be registered" in page.locator("#prepare-alert").inner_text()
    rows = {row["stage"]: row for row in _rows(page)}
    assert rows["register"]["word"] == "Failed" and rows["register"]["icon"]


# ---- a region written again --------------------------------------------------


def test_retry_keeps_the_bar_where_it_was_and_the_stage_line_says_written_again(start):
    rig = _rig(start)
    page = rig.page
    fp.flip_digest(page, APP_ADDRESS, 1)

    assert fp.click_prepare(rig) == "done"

    values = [value for value, _state in _recorded(page)]
    assert values == sorted(values), "the bar moved back across the retry"
    texts = [text for text, _state in _recorded(page, "__stage")]
    assert "Writing again: application" in texts
    again = texts.index("Writing again: application")
    assert "Verifying: application" in texts[again:]
    assert texts.index("Registering the frame on the server") > again
    assert values[-1] == int(page.locator(BAR).get_attribute("max"))


def test_retry_a_second_pass_that_fails_marks_the_region_and_keeps_the_bar_full(start):
    rig = _rig(start)
    page = rig.page
    fp.flip_digest(page, APP_ADDRESS, 3)

    assert fp.click_prepare(rig) == "failed"

    values = [value for value, _state in _recorded(page)]
    assert values == sorted(values), "the bar moved back across the retries"
    texts = [text for text, _state in _recorded(page, "__stage")]
    assert texts.count("Writing again: application") == 2
    assert dict(_states(page))["verify"] == "failed"


# ---- the next run is clean ---------------------------------------------------


def test_clean_next_run_try_again_hides_the_bar_and_clears_every_mark(start):
    rig = _rig(start)
    page = rig.page
    _fail_in_the_application(rig)
    fp.reconnect_cable(page)

    assert fp.choose_port(rig, "ready") == "ready"

    assert page.locator(BLOCK).is_hidden()
    assert page.locator(BLOCK).get_attribute("data-failed") is None
    assert page.locator("#prepare-stages > li").count() == 0
    assert page.locator("#prepare-stage").inner_text() == ""
    assert page.locator("#prepare-sub").inner_text() == ""
    assert int(page.locator(BAR).get_attribute("value")) == 0
    assert page.locator("#prepare-alert").is_hidden()
    marks = _recorded(page, "__failedMarks")
    assert marks and marks[-1][0] is False
    page.evaluate("() => { window.__bar = []; window.__stage = []; }")

    assert fp.click_prepare(rig) == "done"

    values = [value for value, _state in _recorded(page)]
    top = int(page.locator(BAR).get_attribute("max"))
    assert values[0] <= top // 10, "the next run starts from the start"
    assert values == sorted(values) and values[-1] == top
    assert _recorded(page, "__stage")[0][0] == "Erasing: bootloader"


def test_clean_next_run_the_failed_state_survives_until_a_new_run_starts(start):
    rig = _rig(start)
    page = rig.page
    _fail_in_the_application(rig)
    before = (_bar(page), _states(page), page.locator("#prepare-alert").inner_text())

    page.wait_for_timeout(300)

    assert (_bar(page), _states(page), page.locator("#prepare-alert").inner_text()) == before
    assert page.locator(BLOCK).is_visible()


def test_clean_next_run_going_back_to_step_two_hides_the_failed_block(start):
    rig = _rig(start)
    page = rig.page
    _fail_in_the_application(rig)

    page.click("#prepare-back-port")
    fp.wait_state(page, "idle")

    assert page.locator(BLOCK).is_hidden()
    assert page.locator("#prepare-stages > li").count() == 0


# ---- nothing secret in the failed states -------------------------------------


@pytest.mark.parametrize("how", ("write", "verify", "register"))
def test_failed_states_carry_no_secret_and_no_long_token(start, how):
    rig = _rig(start)
    page = rig.page
    if how == "write":
        _fail_in_the_application(rig)
    elif how == "verify":
        fp.flip_digest(page, APP_ADDRESS, 3)
        assert fp.click_prepare(rig) == "failed"
    else:
        _fail_registration(rig)

    visible = page.locator("#prepare").inner_text() + page.locator(BLOCK).inner_html()
    for secret in fp.random_log(page):
        assert secret not in page.content()
        assert secret not in json.dumps(rig.watch.console)
    assert not LONG_TOKEN.search(visible), LONG_TOKEN.search(visible)
    assert rig.watch.page_errors == []


# ---- the alert names the region ----------------------------------------------

WRITE_ALERTS = {
    ("prepare", "en"): (
        "Writing to the frame failed (app). Nothing was registered. Unplug the frame, "
        "plug it in again and try again."),
    ("prepare", "fr"): (
        "L\u2019\u00e9criture sur le cadre a \u00e9chou\u00e9 (app). Rien n\u2019a \u00e9t\u00e9 "
        "enregistr\u00e9. D\u00e9branchez le cadre, rebranchez-le et r\u00e9essayez."),
    ("reset", "en"): (
        "Writing to the frame failed (app). The frame's record on the server was not "
        "changed. Unplug the frame, plug it in again and try again."),
    ("reset", "fr"): (
        "L\u2019\u00e9criture sur le cadre a \u00e9chou\u00e9 (app). L\u2019enregistrement du "
        "cadre sur le serveur n\u2019a pas \u00e9t\u00e9 modifi\u00e9. D\u00e9branchez le cadre, "
        "rebranchez-le et r\u00e9essayez."),
}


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
    """The Reset page at step 3 with the chip read and its address typed back."""
    rig = start()
    rig.page.add_init_script(script=_RECORD_JS)
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])
    _prepared_pending(rig.server.state_dir)
    fragment = urllib.parse.urlencode({
        "type": hardware.LEGACY_KEY, "release": fp.RELEASE_TAG, "address": fp.CHIP_MAC})
    rig.page.goto(rig.server.url("/fleet/reset#" + fragment))
    fp.wait_state(rig.page, "idle")
    fp.press_continue(rig.page)
    assert fp.choose_port(rig, "ready") == "ready"
    rig.page.fill("#prepare-confirm", fp.CHIP_MAC)
    return rig


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("flow", ("prepare", "reset"))
def test_alert_a_failed_write_names_the_region_in_both_languages_on_both_pages(start, flow, lang):
    rig = _rig(start, lang=lang) if flow == "prepare" else _reset_rig(start, lang)

    _fail_in_the_application(rig)

    assert rig.page.locator("#prepare-alert").inner_text().endswith(WRITE_ALERTS[flow, lang])
    assert dict(_states(rig.page))["app"] == "failed"


def test_alert_a_link_lost_before_the_first_byte_names_the_first_region(start):
    rig = _rig(start)
    fp.drop_link_after(rig.page, 0)

    assert fp.click_prepare(rig) == "failed"

    alert = rig.page.locator("#prepare-alert").inner_text()
    assert "Writing to the frame failed (bootloader)." in alert


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_alert_never_shows_a_placeholder_where_a_region_belongs(start, lang):
    rig = _rig(start, lang=lang)
    fp.drop_link_at_verify(rig.page, 1)

    assert fp.click_prepare(rig) == "failed"

    alert = rig.page.locator("#prepare-alert").inner_text()
    assert "(bootloader)" in alert and "(?)" not in alert
    assert dict(_states(rig.page))["verify"] == "failed"


def test_alert_a_digest_that_stays_wrong_keeps_the_short_region_name(start):
    rig = _rig(start)
    fp.flip_digest(rig.page, fp.SECRET_ADDRESS, 3)

    assert fp.click_prepare(rig) == "failed"

    assert "does not match the file that was written (secret)" in rig.page.locator(
        "#prepare-alert").inner_text()
    assert rig.page.locator("#prepare-stage").inner_text() == "Verifying: secret"


# ---- the look of the failed state --------------------------------------------

# The text colour of each element of the failed stage and the ground it is
# drawn on, from the computed styles: the backgrounds from the element up to
# the page are laid over each other from the outermost in.
_GROUND_JS = """(selectors) => {
  const parse = (css) => {
    const numbers = css.match(/-?[0-9.]+(?:e-?[0-9]+)?/g).map(Number);
    const scale = css.startsWith("color(") ? 255 : 1;
    const alpha = numbers.length > 3 ? numbers[3] : 1;
    return [numbers[0] * scale, numbers[1] * scale, numbers[2] * scale, alpha];
  };
  const over = (top, under) => top.slice(0, 3).map(
    (channel, index) => channel * top[3] + under[index] * (1 - top[3]));
  return selectors.map((selector) => {
    const element = document.querySelector(selector);
    let ground = null;
    let image = false;
    for (let node = element; node; node = node.parentElement) {
      const style = getComputedStyle(node);
      image = image || style.backgroundImage !== "none";
      const layer = parse(style.backgroundColor);
      if (layer[3] === 0) continue;
      ground = ground === null ? layer : over(ground, layer).concat([1]);
      if (layer[3] === 1 || ground[3] === 1) break;
    }
    const opaque = ground === null ? [255, 255, 255] : ground.slice(0, 3);
    const text = parse(getComputedStyle(element).color);
    return { selector, image, ground: opaque, ink: over(text, opaque),
             opacity: Number(getComputedStyle(element).opacity) };
  });
}"""

FAILED_INK = (
    "#prepare-percent",
    '#prepare-stages [data-stage-state="failed"] .prepare-stages__name',
    '#prepare-stages [data-stage-state="failed"] .prepare-stages__state span',
)


def _hex(rgb):
    return "#%02X%02X%02X" % tuple(round(channel) for channel in rgb)


@pytest.mark.parametrize("address", (APP_ADDRESS, 0x0), ids=("odd-row", "zebra-row"))
@pytest.mark.parametrize("width", (1440, 800))
@pytest.mark.parametrize("scheme", ("light", "dark"))
def test_progress_contrast_the_failed_stage_text_reaches_4_5_to_1(
        start, scheme, width, address):
    rig = _rig(start, width=width, scheme=scheme)
    fp.drop_link_during(rig.page, address, 0)
    assert fp.click_prepare(rig) == "failed"

    measured = rig.page.evaluate(_GROUND_JS, list(FAILED_INK))

    assert len(measured) == len(FAILED_INK)
    for item in measured:
        assert item["opacity"] == 1, item
        ratio = contrast_ratio(_hex(item["ink"]), _hex(item["ground"]))
        assert ratio >= WCAG_AA_NORMAL_TEXT, (scheme, width, item["selector"], ratio, item)


@pytest.mark.parametrize("scheme", ("light", "dark"))
def test_progress_contrast_the_failed_text_differs_from_the_text_of_a_stage_that_is_done(
        start, scheme):
    rig = _rig(start, scheme=scheme)
    _fail_in_the_application(rig)

    failed, done = rig.page.evaluate(_GROUND_JS, [
        '#prepare-stages [data-stage-state="failed"] .prepare-stages__state span',
        '#prepare-stages [data-stage-state="done"] .prepare-stages__state span'])

    assert failed["ink"] != done["ink"], "the failed word is coloured as a failure"


_WIDTH_JS = """() => {
  const root = document.documentElement;
  const mount = document.getElementById("prepare");
  const box = (selector) => {
    const rect = document.querySelector(selector).getBoundingClientRect();
    return { left: rect.left, right: rect.right, width: rect.width, height: rect.height };
  };
  const items = Array.from(document.querySelectorAll("#prepare-stages > li"));
  return {
    pageOverflow: root.scrollWidth - root.clientWidth,
    mountOverflow: mount.scrollWidth - mount.clientWidth,
    width: root.clientWidth,
    bar: box("#prepare-progress"),
    alert: box("#prepare-alert"),
    line: box(".prepare-progress__line"),
    rightmost: Math.max(...items.map((item) => item.getBoundingClientRect().right)),
    leftmost: Math.min(...items.map((item) => item.getBoundingClientRect().left)),
    alertLines: document.getElementById("prepare-alert").getClientRects().length,
    failedRow: box('#prepare-stages [data-stage-state="failed"]'),
    barVisible: getComputedStyle(document.getElementById("prepare-progress")).visibility,
    barRadius: getComputedStyle(document.getElementById("prepare-progress")).borderTopLeftRadius,
  };
}"""


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("width", (320, 959, 960, 1440))
def test_width_the_failed_state_holds_without_horizontal_scroll(start, width, lang):
    rig = _rig(start, lang=lang, width=width)

    _fail_in_the_application(rig)
    look = rig.page.evaluate(_WIDTH_JS)

    assert look["pageOverflow"] <= 0 and look["mountOverflow"] <= 0, look
    assert look["rightmost"] <= look["width"] and look["leftmost"] >= 0, look
    assert look["alert"]["right"] <= look["width"] and look["alert"]["height"] > 0, look
    assert look["line"]["right"] <= look["width"], look
    assert look["bar"]["height"] >= 4 and look["bar"]["width"] > 0, look
    assert look["failedRow"]["height"] > 0 and look["failedRow"]["right"] <= look["width"], look
    assert rig.page.locator("#prepare-stage").is_visible()
    assert rig.page.locator("#prepare-alert").is_visible()


def test_width_the_console_bar_is_the_same_just_below_and_from_960(start):
    # The phone Console draws the progress bar as the desktop does: one flat 6px bar.
    below = _rig(start, width=959)
    _fail_in_the_application(below)
    at_floor = _rig(start, width=960)
    _fail_in_the_application(at_floor)

    narrow, wide = below.page.evaluate(_WIDTH_JS), at_floor.page.evaluate(_WIDTH_JS)
    assert narrow["barRadius"] == wide["barRadius"]
    assert narrow["bar"]["height"] == wide["bar"]["height"] == 6
