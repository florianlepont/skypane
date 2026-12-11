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
import pytest

import frame_prep_browser_support as fp

pytestmark = pytest.mark.browser

BAR = "#prepare-progress"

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


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _ready_rig(start):
    """A page at step 3 with the chip read and the bar observed."""
    rig = start()
    rig.page.add_init_script(script=_RECORD_BAR_JS)
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    return rig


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
