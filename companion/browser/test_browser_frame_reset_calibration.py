# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration step on the Factory reset page, in a real Chromium: a 7.3 inch frame that
already has margins is factory reset with the simulated chip, and after its self-test the
step opens with those four numbers in its fields.

Claims proven here:

- the reset keeps the frame's window: the step opens prefilled with the stored numbers, has
  asked for the calibration screen, and nothing about the window changed by the reset;
- saving a corrected number replaces the margins with one `frame.calibration` audit line
  holding the old and the new values, and shows the reset page's finished panel;
- Skip keeps the stored margins, writes no audit line and shows the finished panel;
- a frame that had no margins opens the step with its type's window and Skip stores nothing;
- the step is in the same step bar as the other four, after the self-test.

The first fetch of the calibration screen by the frame is stood for by
`frame_calibration.mark_shown` on the same fleet.db.
"""
import json
import re

import pytest

import frame_prep_browser_support as fp
import frame_prep_calibration_support as cal
import skypane_frame_set as built
from server import frame_calibration, hardware

pytestmark = pytest.mark.browser


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path, monkeypatch):
    """`start(margins)` -> rig: a registered, paired 7.3 inch frame holding `margins` (or none)
    and the simulated chip that reports it, with the reset page not yet opened."""
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    server = app_server_in_process
    make = fp.new_rig_factory(new_context, server, tmp_path)
    built.publish_with_frame_set(server.state_dir, cal.TAG, cal.SECOND, tmp_path / "second")

    def start_with(margins):
        cal.register_paired(server, margins=margins)
        return make(cal.MAC, flashMb=cal.flash_mb(server))

    return start_with


def _step_states(page):
    return page.locator(".prepare-step").evaluate_all(
        "nodes => nodes.map(node => node.dataset.stepState)")


# ---- the tracer: reset a calibrated frame, the step opens with its margins ---------------------


def test_a_calibrated_frame_that_is_reset_opens_the_step_with_its_margins(start):
    rig = start(cal.STORED)
    page = cal.reset_to_calibration(rig)

    cal.wait_calibration(page, "waiting", "requested")
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-left').value !== ''")
    assert cal.field_values(page) == {"left": "40", "top": "20", "right": "44", "bottom": "6"}
    assert _step_states(page) == ["done", "done", "done", "done", "current"]
    assert page.locator("#prepare-done").is_hidden()
    assert cal.stored(rig.server) == cal.STORED, "the reset changed nothing about the window"
    assert cal.audit(rig.server) == []
    assert fp.count_in_trace(page, "fetch POST /fleet/reset/commit") == 1


def test_saving_a_corrected_number_after_a_reset_replaces_the_margins_with_one_audit_line(start):
    rig = start(cal.STORED)
    page = cal.reset_to_calibration(rig)
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    cal.shown(rig.server)
    cal.wait_calibration(page, "showing")
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-top').value !== ''")

    cal.fill(page, {"top": 22})
    page.click("#prepare-calibration-save")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)

    assert cal.stored(rig.server) == cal.M(40, 22, 44, 6)
    (line,) = cal.audit(rig.server)
    detail = json.loads(line["detail"])
    assert detail["old"] == [40, 20, 44, 6] and detail["new"] == [40, 22, 44, 6]
    assert cal.mode(rig.server).state == frame_calibration.MODE_OFF
    assert cal.state(page) == "saved"
    assert cal.result(page) == {"outcome": "saved", "margins": [40, 22, 44, 6]}
    assert "Frame reset" in page.locator("#prepare-done").inner_text()
    assert page.locator("#prepare-calibration-summary").inner_text() == (
        "Calibrated: left 40, top 22, right 44, bottom 6")


def test_skipping_after_a_reset_keeps_the_margins_and_writes_no_audit_line(start):
    rig = start(cal.STORED)
    page = cal.reset_to_calibration(rig)
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-left').value !== ''")

    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)

    # The screen is ended on the server by the same Skip; what stays is judged after that.
    cal.wait_mode(rig, frame_calibration.MODE_OFF)
    assert cal.stored(rig.server) == cal.STORED
    assert cal.audit(rig.server) == []
    assert cal.state(page) == "skipped"
    assert cal.result(page) == {"outcome": "skipped"}
    assert page.locator("#prepare-label-link").is_visible()


def test_a_frame_with_no_margins_opens_the_step_with_its_type_window_and_skip_stores_nothing(
        start):
    rig = start(None)
    page = cal.reset_to_calibration(rig)
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-left').value !== ''")
    assert cal.field_values(page) == cal.type_window_values()

    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)

    cal.wait_mode(rig, frame_calibration.MODE_OFF)
    assert cal.stored(rig.server) is None
    assert cal.audit(rig.server) == []


def test_the_next_frame_starts_with_empty_fields_after_a_saved_calibration(start):
    rig = start(cal.STORED)
    page = cal.reset_to_calibration(rig)
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    cal.shown(rig.server)
    cal.wait_calibration(page, "showing")
    cal.fill(page, {"left": 41})
    page.click("#prepare-calibration-save")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)

    page.click("#prepare-another")
    fp.wait_registered(page, "idle")

    assert cal.field_values(page) == {"left": "", "top": "", "right": "", "bottom": ""}
    assert cal.state(page) is None


def test_numbers_typed_when_the_state_could_not_be_read_do_not_reach_the_next_frame(start):
    rig = start(cal.STORED)
    rig.page.route(re.compile(r"/fleet/prepare/calibration"), lambda route: route.abort())
    page = cal.reset_to_calibration(rig)
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-notice').textContent !== ''",
        timeout=cal.WAIT_MS)
    assert cal.field_values(page) == {"left": "", "top": "", "right": "", "bottom": ""}
    cal.fill(page, {"left": 33, "top": 34})
    page.click("#prepare-calibration-skip")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)

    page.click("#prepare-another")
    fp.wait_registered(page, "idle")

    assert cal.field_values(page) == {"left": "", "top": "", "right": "", "bottom": ""}
    assert cal.stored(rig.server) == cal.STORED
