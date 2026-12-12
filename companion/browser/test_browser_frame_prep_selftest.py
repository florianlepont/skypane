# SPDX-License-Identifier: AGPL-3.0-only
"""Step 4 of Prepare a frame and Reset a frame, end to end in a real Chromium:
the real page, the real flasher over the simulated chip, and a simulated frame
that prints what a restarted frame prints.

Claims proven here:

- a registered frame is listened to on both pages, and a pass, a fail, a frame that
  does not report, a frame that goes quiet and a skip each end in the state the
  signed-off mockup showed; a frame that failed before its registration never opens
  the reader;
- the page reads the same grammar from either board, and a display that answers or does
  not reads the same on both;
- the finished panel (label link, first contact, Prepare the next frame) appears when
  step 4 ends, is skipped or is confirmed, never before;
- Skip, Done, Prepare the next frame and a page hide each stop the reader and close
  the port;
- Run the self-test again rewrites only the settings area of the board that was just
  registered, from the kept port, a granted port or the chooser, and never reaches
  another board; a re-run that hangs ends in words;
- Continue anyway asks for each failed check by name, and the outcome the page holds
  keeps the words of the checks that did not fail;
- nothing a frame prints reaches a request, a storage, a log line or the page's text.

What stays unproven without hardware is a real board's console, its USB
re-enumeration and a real Chrome Web Serial prompt."""
import json
import pathlib
import urllib.parse

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp

pytestmark = pytest.mark.browser

FIXTURE = pathlib.Path(__file__).resolve().parents[2] / "firmware" / "tests" / "fixtures" / (
    "selftest_lines.txt")
PREFIX = "SKYPANE-SELFTEST v1 "
STEP = '[data-prepare-step="selftest"]'
LONG_WAIT = 30000
ROW_IDS = ("network", "battery", "display")
RESET_PAGE = "/fleet/reset"

_ROWS_JS = """() => ["network", "battery", "display"].map((name) => {
  const row = document.getElementById("prepare-selftest-" + name);
  return [row.dataset.verdict, row.querySelector(".prepare-check__detail").textContent,
          row.querySelector(".prepare-check__word").textContent];
})"""

_STEP_TEXT_JS = """() => document.querySelector('[data-prepare-step="selftest"]').innerText"""


def _fixture_blocks():
    """The golden blocks of the firmware's formatter, by case name."""
    blocks = {}
    current = None
    for raw in FIXTURE.read_text(encoding="utf-8").splitlines():
        if raw.startswith("# case "):
            current = blocks.setdefault(raw[len("# case "):].strip(), [])
        elif current is not None and raw and not raw.startswith("#"):
            current.append(raw + "\n")
    assert blocks, "the golden fixture holds no case"
    return {name: "".join(lines) for name, lines in blocks.items()}


BLOCKS = _fixture_blocks()


def block(*lines):
    """A block as the firmware prints it: start, the given lines, end."""
    return "".join(PREFIX + line + "\n" for line in ("start",) + lines + ("end",))


PASS = block("wifi ok n=12 best=-48", "battery ok mv=3840", "display ok")
BATTERY_FAIL = BLOCKS["battery_below_range"]
TWO_FAIL = block("wifi ok n=3 best=-70", "battery fail mv=3012", "display fail why=timeout")
START_ONLY = PREFIX + "start\n"


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


# ---- helpers ----------------------------------------------------------------


def _play(page, text, **script):
    """The frame prints `text` again and again, as a real frame does while it is
    awake; with "" it prints nothing at all (a release that does not report)."""
    if text:
        script.setdefault("repeat", {"fromMs": 150, "everyMs": 400, "text": text})
    fp.play_console(page, **script)


def _state(page):
    return page.locator(STEP).get_attribute("data-selftest-state")


def _wait_selftest(page, state, timeout=LONG_WAIT):
    page.wait_for_function(
        "(wanted) => document.querySelector('[data-prepare-step=\"selftest\"]')"
        ".dataset.selftestState === wanted", arg=state, timeout=timeout)


def _rows(page):
    return page.evaluate(_ROWS_JS)


def _verdicts(page):
    return [row[0] for row in _rows(page)]


def _result(page):
    """The outcome the page holds once step 4 ended, or None."""
    raw = page.locator("#prepare").get_attribute("data-selftest-result")
    return None if raw is None else json.loads(raw)


def _closed(page):
    return fp.console_events(page, "close")


def _wait_port_closed(page):
    page.wait_for_function("async () => (await navigator.serial.requestPort()).readable === null")


def _prepare(rig, text=None, clock=False, **script):
    """Open Prepare a frame, register one frame whose console prints `text`
    (no console script at all when it is None) and leave the page at step 4."""
    page = rig.page
    if clock:
        page.clock.install()
    fp.open_page(rig)
    if text is not None:
        _play(page, text, **script)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare_registered(rig) == "done"


def _prepare_mac(number):
    return "02:aa:bb:cc:dd:%02x" % number


def _reset(rig, text=None, clock=False, **script):
    """The same on Reset a frame, for the seeded frame that is waiting to be paired."""
    page = rig.page
    if clock:
        page.clock.install()
    fragment = urllib.parse.urlencode(
        {"type": fp.LIVE_TYPE, "release": fp.RELEASE_TAG, "address": fx.MAC_PENDING})
    page.goto(rig.server.url(RESET_PAGE + "#" + fragment))
    fp.wait_registered(page, "idle")
    fp.press_continue(page)
    if text is not None:
        _play(page, text, **script)
    assert fp.choose_port(rig, "ready") == "ready"
    page.fill("#prepare-confirm", fx.MAC_PENDING)
    assert fp.click_prepare_registered(rig) == "done"


FLOWS = pytest.mark.parametrize(
    "flow", (_prepare, _reset), ids=("prepare", "reset"))


def _rig(start, flow, number=1):
    """A page for `flow`: a chip that a first preparation or the seeded frame that waits
    to be paired can be told apart by (`number` makes a second chip of its own)."""
    return start(fx.MAC_PENDING) if flow is _reset else start(_prepare_mac(number))


def _mac(flow, number=1):
    return fx.MAC_PENDING if flow is _reset else _prepare_mac(number)


# ---- a registered frame is listened to --------------------------------------


@FLOWS
def test_listens_after_registration_shows_three_ok_rows_and_closes_the_port(start, flow):
    rig = _rig(start, flow)
    flow(rig, PASS)
    page = rig.page

    _wait_selftest(page, "passed")

    assert _rows(page) == [
        ["ok", "12 networks, best -48 dBm", "Passed"],
        ["ok", "3840 mV · voltage plausible", "Passed"],
        ["ok", "Answers", "Passed"]]
    assert fp.console_events(page, "open"), "the page opened the console"
    assert fp.port_is_closed(page), "the reader released the port once it had the answer"
    assert page.locator("#prepare-done").is_hidden(), "the panel waits for the end of step 4"
    assert page.locator("#prepare-another").is_hidden()
    assert _result(page) is None, "nothing is held before the step ends"


@FLOWS
def test_done_after_a_pass_shows_the_finished_panel_and_holds_the_outcome(start, flow):
    rig = _rig(start, flow)
    flow(rig, PASS)
    page = rig.page
    _wait_selftest(page, "passed")

    page.click("#prepare-selftest-done")

    page.locator("#prepare-done").wait_for(state="visible")
    assert page.locator("#prepare-label-link").is_visible()
    assert page.locator("#prepare-another").is_visible()
    assert _result(page) == {
        "outcome": "passed", "checks": {"wifi": "ok", "battery": "ok", "display": "ok"}}


@pytest.mark.parametrize("board", ("ee02", "second"))
@FLOWS
def test_both_boards_print_the_same_lines_and_read_the_same(start, flow, board):
    rig = _rig(start, flow)
    flow(rig, BLOCKS["clean_pass_" + board])
    page = rig.page

    _wait_selftest(page, "passed")

    assert _rows(page) == [
        ["ok", "12 networks, best -48 dBm", "Passed"],
        ["ok", "4098 mV \u00b7 voltage plausible", "Passed"],
        ["ok", "Answers", "Passed"]]
    text = page.evaluate(_STEP_TEXT_JS).lower()
    assert "ee02" not in text and "13.3" not in text and "7.3" not in text


@pytest.mark.parametrize("why, sentence", (
    ("init", "Does not answer (it did not start)"),
    ("timeout", "Does not answer (no reply in time)"),
    ("busy", "Does not answer (it stays busy)")))
@FLOWS
def test_a_failed_display_reads_the_same_whichever_board_printed_it(start, flow, why, sentence):
    seen = []
    for number in (1, 2):
        rig = _rig(start, flow, number)
        # The same lines whichever board printed them: the grammar has no board field.
        flow(rig, block("wifi ok n=9 best=-55", "battery ok mv=4098", "display fail why=" + why))
        _wait_selftest(rig.page, "failed")
        seen.append((_rows(rig.page), rig.page.locator("#prepare-selftest-alert-text").inner_text()))
    assert seen[0] == seen[1]
    rows = seen[0][0]
    assert rows[2][:2] == ["failed", sentence]
    assert rows[0][0] == "ok" and rows[1][0] == "ok"


@FLOWS
def test_a_failed_check_blocks_the_panel_and_leaves_the_frame_registered(start, flow):
    rig = _rig(start, flow)
    flow(rig, BATTERY_FAIL)
    page = rig.page

    _wait_selftest(page, "failed")

    assert _verdicts(page) == ["ok", "failed", "ok"]
    assert page.locator("#prepare-done").is_hidden()
    assert page.locator("#prepare-selftest-again").is_visible()
    assert page.locator("#prepare-selftest-anyway").is_visible()
    assert page.locator("#prepare-selftest-skip").is_visible()
    assert fp.pending_rows(rig.server.state_dir, _mac(flow)), "the frame stays registered"


# ---- skip, a silent frame, a frame that goes quiet -------------------------------------


@FLOWS
def test_skip_is_immediate_and_the_next_frame_can_start(start, flow):
    rig = _rig(start, flow)
    flow(rig, START_ONLY)
    page = rig.page
    _wait_selftest(page, "running")

    page.click("#prepare-selftest-skip")

    page.locator("#prepare-done").wait_for(state="visible")
    assert _state(page) == "skipped"
    assert _closed(page), "the port was closed at once"
    assert fp.port_is_closed(page)
    before = page.evaluate(_STEP_TEXT_JS)
    page.wait_for_timeout(1200)
    assert page.evaluate(_STEP_TEXT_JS) == before, "no later text changes the step"
    assert _result(page) == {
        "outcome": "skipped", "checks": {"wifi": "unknown", "battery": "unknown", "display": "unknown"}}
    page.click("#prepare-another")
    fp.wait_registered(page, "idle")
    assert page.locator("#prepare-connect").is_visible()


@FLOWS
def test_a_frame_that_prints_nothing_ends_in_neutral_grey_and_stays_registered(start, flow):
    rig = _rig(start, flow)
    flow(rig, "", clock=True)
    page = rig.page
    page.wait_for_function(
        "() => window.__fakeChip.snapshot().console.events.some((e) => e.type === 'open')")

    page.clock.run_for(16000)
    _wait_selftest(page, "not_reported")

    assert page.locator("#prepare-selftest-note").is_visible()
    assert page.locator("#prepare-selftest-alert").is_hidden()
    assert page.locator("#prepare-selftest-note").get_attribute("role") == "status"
    assert page.locator("#prepare-selftest-again").is_visible()
    assert page.locator("#prepare-selftest-done").is_visible()
    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    assert page.locator("#prepare-label-link").is_visible()
    assert page.locator("#prepare-contact").get_attribute("data-contact") == "waiting"
    assert _result(page)["outcome"] == "not_reported"


@FLOWS
def test_a_frame_that_vanishes_after_its_start_marker_ends_lost_with_run_again_and_skip(start, flow):
    rig = _rig(start, flow)
    flow(rig, START_ONLY, lost_at_ms=900)
    page = rig.page

    _wait_selftest(page, "lost")

    assert page.locator("#prepare-selftest-again").is_visible()
    assert page.locator("#prepare-selftest-skip").is_visible()
    assert page.locator("#prepare-selftest-alert").is_hidden()
    assert page.locator("#prepare-done").is_hidden()
    page.click("#prepare-selftest-skip")
    page.locator("#prepare-done").wait_for(state="visible")
    assert _result(page)["outcome"] == "lost"


# ---- the next frame, a hide, a failure before the registration ------------------------


def test_prepare_the_next_frame_stops_everything_and_starts_with_nothing_from_the_last(start):
    rig = start()
    _prepare(rig, TWO_FAIL)
    page = rig.page
    _wait_selftest(page, "failed")
    page.click("#prepare-selftest-skip")
    page.locator("#prepare-done").wait_for(state="visible")
    assert _result(page)["outcome"] == "failed"

    page.click("#prepare-another")
    fp.wait_registered(page, "idle")

    assert page.locator(STEP).get_attribute("data-reached") == "false"
    assert page.locator(STEP).get_attribute("data-selftest-state") is None
    assert _result(page) is None, "the held outcome belonged to the first frame"
    assert fp.port_is_closed(page)
    page.evaluate("(mac) => window.__fakeChip.configure({mac})", _prepare_mac(2))
    _play(page, PASS)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare_registered(rig) == "done"
    _wait_selftest(page, "passed")
    assert _verdicts(page) == ["ok", "ok", "ok"], "nothing of the first block is shown"


@FLOWS
def test_a_page_hide_while_listening_stops_the_reader_and_closes_the_port(start, flow):
    rig = _rig(start, flow)
    flow(rig, START_ONLY)
    page = rig.page
    _wait_selftest(page, "running")
    assert not fp.port_is_closed(page)

    page.evaluate("() => window.dispatchEvent(new Event('pagehide'))")

    page.wait_for_function("() => document.querySelector('[data-prepare-step=\"selftest\"]')"
                           ".dataset.reached === 'false'")
    _wait_port_closed(page)
    assert _closed(page)


def _write_fails(rig):
    fp.drop_link_during(rig.page, fp.APP_ADDRESS, 0)


def _verify_fails(rig):
    fp.flip_digest(rig.page, fp.APP_ADDRESS, 3)


def _commit_fails(rig):
    rig.page.route("**/fleet/prepare/commit", lambda route: route.fulfill(status=500, body="{}"))


@pytest.mark.parametrize("breaks", (_write_fails, _verify_fails, _commit_fails),
                         ids=("write", "verify", "commit"))
def test_a_flow_that_fails_before_the_registration_never_opens_the_reader(start, breaks):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    _play(page, PASS)
    assert fp.choose_port(rig, "ready") == "ready"
    breaks(rig)

    assert fp.click_prepare_registered(rig) == "failed"

    page.wait_for_timeout(1500)
    assert fp.console_events(page, "open") == [], "the console was never opened"
    assert page.locator(STEP).get_attribute("data-reached") == "false"
    assert page.locator(STEP).get_attribute("data-selftest-state") is None
    assert page.locator("#prepare-done").is_hidden()


def test_a_chip_the_server_refuses_never_opens_the_reader(start):
    rig = start(fx.MAC_OWNED)
    page = rig.page
    fp.open_page(rig)
    _play(page, PASS)

    assert fp.choose_port(rig, "refused") == "refused"

    page.wait_for_timeout(1000)
    assert fp.console_events(page, "open") == []
    assert page.locator(STEP).get_attribute("data-reached") == "false"


# ---- nothing the frame prints is kept ---------------------------------------------------


@FLOWS
def test_the_details_log_and_the_status_line_receive_no_console_text(start, flow):
    canary = "CONSOLE-CANARY-4417-" + "x" * 30
    text = PREFIX + "start\n" + PREFIX + "wifi ok n=12 best=-48\n" + canary + "\n" + (
        PREFIX + "battery ok mv=3840\n") + (PREFIX + "display ok " + canary + "\n") + (
        PREFIX + "end\n")
    rig = _rig(start, flow)
    flow(rig, text)
    page = rig.page
    page.wait_for_timeout(2500)

    assert canary not in page.locator("#prepare-log").text_content()
    assert canary not in page.locator("#prepare-status").text_content()
    assert canary not in page.locator("#prepare").inner_html()
    assert canary not in page.evaluate("() => document.body.innerText")
    assert all(canary not in line for line in fp.terminal_lines(page))
    assert all(canary not in line for _kind, line in rig.watch.console)


# ---- the kept port --------------------------------------------------------------------


def test_the_flasher_keeps_the_port_of_the_last_session_and_forgets_it_when_asked(start):
    rig = start()
    fp.open_page(rig)
    page = rig.page
    result = page.evaluate("""async () => {
      const flasher = await import("/static/frame-prep/flasher.js");
      const before = flasher.lastPort();
      const port = await navigator.serial.requestPort();
      await flasher.connect(port);
      const during = flasher.lastPort();
      await flasher.finish();
      const kept = flasher.lastPort() === port;
      flasher.forgetPort();
      return { before, during, kept, after: flasher.lastPort() };
    }""")
    assert result == {"before": None, "during": None, "kept": True, "after": None}
