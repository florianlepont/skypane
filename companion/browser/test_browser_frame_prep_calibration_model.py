# SPDX-License-Identifier: AGPL-3.0-only
"""What the calibration step's state model makes of the answers it is given, in a real
Chromium: the served module's pure model, imported by address.

The model has no clock and no network: it is fed the state route's answers, the first
contact, the answers to a start and the administrator's choices, and says one of waiting,
requested, showing, ended or one of the terminal saved, skipped and not_needed. The time
limit of the screen is the server's: an ended screen is one the route no longer reports,
so a browser clock that is wrong cannot make the step say a screen that is still on the
frame has ended.
"""
import json

import pytest

pytestmark = pytest.mark.browser

MODULE = "/static/frame-prep/calibration-step.js"
WINDOW = {"takes_window": True, "mode": "off", "until": None,
          "margins": None, "type_margins": [48, 30, 50, 2]}

_MODULE_JS = """async (arg) => {
  const { createCalibrationModel } = await import(%(module)s);
  const model = createCalibrationModel();
  const seen = [];
  const apply = (steps) => {
    for (const [name, value] of steps) {
      if (name === "snapshot") { seen.push(model.snapshot()); continue; }
      model[name](value);
    }
    return seen;
  };
  return apply(arg);
}"""


@pytest.fixture(scope="module")
def module_server(module_app_server_factory):
    return module_app_server_factory()


@pytest.fixture
def modules(new_context, module_server):
    """A page on which the served module can be imported by URL."""
    page = new_context().new_page()
    page.goto(module_server.url("/static/style.css"))
    return page


def _walk(page, steps):
    """The snapshots taken at each "snapshot" step of `steps`, a list of (method, value)."""
    return page.evaluate(_MODULE_JS % {"module": json.dumps(MODULE)}, steps)


def _states(page, steps):
    return [snapshot["state"] for snapshot in _walk(page, steps)]


def test_a_frame_goes_from_waiting_to_requested_to_showing_to_ended_and_back(modules):
    states = _states(modules, [
        ["read", WINDOW], ["snapshot", None],
        ["started", {"mode": "requested", "until": 5400}], ["snapshot", None],
        ["contact", True], ["snapshot", None],
        ["read", {**WINDOW, "mode": "showing", "until": 1800}], ["snapshot", None],
        ["read", WINDOW], ["snapshot", None],
        ["runAgain", None], ["snapshot", None],
        ["started", {"mode": "requested", "until": 5400}], ["snapshot", None],
        ["read", {**WINDOW, "mode": "showing", "until": 1800}], ["snapshot", None],
    ])

    assert states == [
        "waiting", "waiting", "requested", "showing", "ended", "requested", "requested",
        "showing"]


def test_a_screen_that_lapses_before_the_frame_shows_it_has_ended(modules):
    states = _states(modules, [
        ["read", WINDOW], ["contact", True],
        ["started", {"mode": "requested", "until": 5400}], ["snapshot", None],
        ["read", WINDOW], ["snapshot", None],
    ])

    assert states == ["requested", "ended"]


def test_a_screen_asked_for_elsewhere_counts_as_asked_and_ends_as_ended(modules):
    states = _states(modules, [
        ["read", {**WINDOW, "mode": "showing", "until": 1800}], ["snapshot", None],
        ["read", WINDOW], ["snapshot", None],
    ])

    assert states == ["showing", "ended"]


def test_a_refused_start_ends_the_wait_and_run_again_asks_afresh(modules):
    steps = _walk(modules, [
        ["read", WINDOW], ["refused", None], ["snapshot", None],
        ["runAgain", None], ["snapshot", None],
    ])

    assert [snapshot["state"] for snapshot in steps] == ["ended", "waiting"]
    assert [snapshot["asked"] for snapshot in steps] == [True, False]


@pytest.mark.parametrize("ending, final", [
    (["saved", [40, 20, 44, 6]], "saved"),
    (["skip", None], "skipped"),
    (["notNeeded", None], "not_needed"),
])
def test_saved_skipped_and_not_needed_are_final(modules, ending, final):
    states = _states(modules, [
        ["read", WINDOW], ["contact", True], ending, ["snapshot", None],
        ["read", {**WINDOW, "mode": "showing", "until": 1800}], ["snapshot", None],
        ["started", {"mode": "requested", "until": 5400}], ["snapshot", None],
        ["refused", None], ["runAgain", None], ["snapshot", None],
        ["saved", [1, 2, 3, 4]], ["skip", None], ["snapshot", None],
    ])

    assert states == [final] * 5


def test_a_type_that_draws_on_the_whole_screen_needs_no_calibration(modules):
    snapshots = _walk(modules, [
        ["read", {"takes_window": False, "mode": "off", "until": None,
                  "margins": None, "type_margins": None}], ["snapshot", None],
    ])

    assert snapshots[0]["state"] == "not_needed" and snapshots[0]["takesWindow"] is False


def test_the_saved_numbers_and_the_type_window_are_kept_for_the_fields(modules):
    first, second = _walk(modules, [
        ["read", {**WINDOW, "margins": [10, 11, 12, 13]}], ["snapshot", None],
        ["saved", [40, 20, 44, 6]], ["snapshot", None],
    ])

    assert (first["margins"], first["typeMargins"]) == ([10, 11, 12, 13], [48, 30, 50, 2])
    assert second["margins"] == [40, 20, 44, 6]


def test_an_answer_of_another_shape_is_read_without_trusting_it(modules):
    states = _states(modules, [
        ["read", {"takes_window": True, "mode": "<script>", "until": "soon",
                  "margins": "x", "type_margins": 7}], ["snapshot", None],
        ["started", {"mode": 42}], ["snapshot", None],
    ])

    assert states == ["waiting", "waiting"]
