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
- one audit line per self-test is posted, as three result words, when the administrator
  leaves step 4 after a result (Done after a pass, Continue anyway after confirming each
  failed check, Skip from a failed result) and not at Run again; a run with no result, a
  closed tab or a flow that failed before its registration posts nothing, and a refused
  post is invisible;
- nothing a frame prints reaches a request, a storage, a log line or the page's text.

What stays unproven without hardware is a real board's console, its USB
re-enumeration and a real Chrome Web Serial prompt."""
import json
import pathlib
import re
import time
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


# ---- Run the self-test again ---------------------------------------------------------------

OTHER_BOARD = "02:aa:bb:cc:dd:99"
UNKNOWN = {"wifi": "unknown", "battery": "unknown", "display": "unknown"}
CLEARED_NVS = [fp.NVS_ADDRESS, fp.NVS_SIZE]


def _repeat(text):
    return {"fromMs": 150, "everyMs": 400, "text": text}


def _text(page, key):
    """A sentence of the page, in the page's language."""
    return page.evaluate(
        "(key) => JSON.parse(document.getElementById('prepare').dataset.prepare).texts[key]", key)


def _writes(page):
    return fp.chip_snapshot(page)["writes"]


def _alert(page):
    return page.locator("#prepare-selftest-alert-text").inner_text()


def _regions(page):
    """What Run again must leave alone: the app and the secret partition."""
    return (fp.read_flash(page, fp.APP_ADDRESS, 4096),
            fp.read_flash(page, fp.SECRET_ADDRESS, fp.SECRET_SIZE))


def _failed_frame(start, flow, first=BATTERY_FAIL, number=1, **script):
    """A registered frame whose first self-test failed, and that frame's page."""
    rig = _rig(start, flow, number)
    flow(rig, first, **script)
    _wait_selftest(rig.page, "failed")
    return rig


@FLOWS
def test_run_again_rewrites_only_the_settings_area_and_the_second_run_passes(start, flow):
    rig = _failed_frame(start, flow)
    page = rig.page
    fp.prefill(page, fp.NVS_ADDRESS, b"\x5a" * 64)
    fp.queue_console(page, repeat=_repeat(PASS))
    before = _writes(page)
    kept = _regions(page)
    resets = fp.run_resets(page)

    page.click("#prepare-selftest-again")
    _wait_selftest(page, "passed")

    assert _writes(page)[len(before):] == [CLEARED_NVS], "one write, at the settings area, in full"
    assert fp.read_flash(page, fp.NVS_ADDRESS, fp.NVS_SIZE) == b"\xff" * fp.NVS_SIZE
    assert _regions(page) == kept, "the app and the secret partition were not touched"
    assert fp.run_resets(page) == resets + 1, "the board was restarted once"
    assert _verdicts(page) == ["ok", "ok", "ok"]
    assert page.locator("#prepare-done").is_hidden()
    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    assert _result(page)["outcome"] == "passed"


@FLOWS
def test_run_again_never_writes_another_region_and_creates_no_secret_or_image(start, flow):
    rig = _failed_frame(start, flow)
    page = rig.page
    fp.queue_console(page, repeat=_repeat(PASS))
    generated = len(fp.random_log(page))
    posts = fp.count_in_trace(page, "fetch POST /fleet/prepare/commit")
    requests = len([entry for entry in fp.trace(page) if entry.startswith("fetch")])
    before = _writes(page)

    page.click("#prepare-selftest-again")
    _wait_selftest(page, "passed")

    assert {tuple(entry) for entry in _writes(page)[len(before):]} == {tuple(CLEARED_NVS)}
    assert len(fp.random_log(page)) == generated, "no new secret was made for a re-run"
    assert fp.count_in_trace(page, "fetch POST /fleet/prepare/commit") == posts
    assert len([entry for entry in fp.trace(page) if entry.startswith("fetch")]) == requests, (
        "a re-run asks the server for nothing")


@FLOWS
def test_run_again_on_another_board_refuses_with_words_and_writes_nothing(start, flow):
    rig = _failed_frame(start, flow)
    page = rig.page
    fp.prefill(page, fp.NVS_ADDRESS, b"\x5a" * 64)
    before = _writes(page)
    fp.swap_address(page, OTHER_BOARD)

    page.click("#prepare-selftest-again")
    page.locator("#prepare-selftest-alert-text").filter(
        has_text=_text(page, "selftest_wrong_frame")).wait_for()

    assert _writes(page) == before, "not one byte was written"
    assert fp.read_flash(page, fp.NVS_ADDRESS, 64) == b"\x5a" * 64
    assert _state(page) == "failed"
    assert page.locator("#prepare-selftest-again").is_enabled()
    assert page.locator("#prepare-selftest-skip").is_enabled()
    assert fp.port_is_closed(page)

    # The right board again: the same button works.
    fp.swap_address(page, _mac(flow))
    fp.queue_console(page, repeat=_repeat(PASS))
    page.click("#prepare-selftest-again")
    _wait_selftest(page, "passed")
    assert _writes(page)[len(before):] == [CLEARED_NVS]


def _lost_script():
    """The frame's port object is replaced and the board is back a second later."""
    return {"replace_port": True, "lost_at_ms": 700, "back_at_ms": 800}


@FLOWS
def test_run_again_when_the_kept_port_is_gone_uses_the_granted_port_with_the_same_ids(start, flow):
    rig = _failed_frame(start, flow, **_lost_script())
    page = rig.page
    page.wait_for_timeout(1000)
    fp.queue_console(page, repeat=_repeat(PASS))
    before = _writes(page)
    requests = fp.count_in_trace(page, "requestPort")

    page.click("#prepare-selftest-again")
    _wait_selftest(page, "passed")

    assert _writes(page)[len(before):] == [CLEARED_NVS]
    assert fp.count_in_trace(page, "requestPort") == requests, "the chooser was not needed"


@FLOWS
def test_run_again_asks_the_chooser_when_two_granted_ports_could_be_the_frame(start, flow):
    rig = _failed_frame(start, flow, **_lost_script())
    page = rig.page
    page.wait_for_timeout(1000)
    fp.add_lookalike_port(page)
    fp.choose_from(page, "listed")
    fp.queue_console(page, repeat=_repeat(PASS))
    before = _writes(page)
    requests = fp.count_in_trace(page, "requestPort")

    page.click("#prepare-selftest-again")
    _wait_selftest(page, "passed")

    assert fp.count_in_trace(page, "requestPort") == requests + 1, "the chooser was asked once"
    assert _writes(page)[len(before):] == [CLEARED_NVS]


@FLOWS
def test_run_again_with_no_port_to_be_had_ends_in_words_with_a_way_out(start, flow):
    rig = _failed_frame(start, flow, lost_at_ms=700)
    page = rig.page
    page.wait_for_timeout(1000)
    fp.choose_from(page, "listed")
    before = _writes(page)

    page.click("#prepare-selftest-again")
    page.locator("#prepare-selftest-alert-text").filter(
        has_text=_text(page, "selftest_no_port")).wait_for()

    assert _writes(page) == before
    assert _state(page) == "failed"
    assert page.locator("#prepare-selftest-again").is_enabled()
    assert page.locator("#prepare-selftest-skip").is_enabled()
    page.click("#prepare-selftest-skip")
    page.locator("#prepare-done").wait_for(state="visible")
    assert _result(page)["outcome"] == "failed"


@FLOWS
def test_run_again_waiting_on_a_chooser_nobody_answers_ends_in_words(start, flow):
    rig = _rig(start, flow)
    flow(rig, BATTERY_FAIL, clock=True, lost_at_ms=700)
    page = rig.page
    _wait_selftest(page, "failed")
    page.wait_for_timeout(1000)
    fp.choose_from(page, "never")
    before = _writes(page)

    page.click("#prepare-selftest-again")
    assert page.locator("#prepare-selftest-again").is_disabled(), "every button waits"
    sentence = _text(page, "selftest_rewrite_failed")
    for _turn in range(12):
        page.clock.run_for(20000)
        page.wait_for_timeout(50)
        if page.locator("#prepare-selftest-alert-text").filter(has_text=sentence).count():
            break

    page.locator("#prepare-selftest-alert-text").filter(has_text=sentence).wait_for(timeout=5000)
    assert _writes(page) == before
    assert page.locator("#prepare-selftest-again").is_enabled()
    assert page.locator("#prepare-selftest-skip").is_enabled()


@FLOWS
def test_run_again_gives_up_on_a_kept_port_that_never_opens_and_takes_the_granted_one(start, flow):
    rig = _rig(start, flow)
    flow(rig, BATTERY_FAIL, clock=True, **_lost_script())
    page = rig.page
    _wait_selftest(page, "failed")
    page.wait_for_timeout(1000)
    fp.stall_open(page)
    fp.queue_console(page, repeat=_repeat(PASS))
    before = _writes(page)

    page.click("#prepare-selftest-again")
    page.clock.run_for(16000)
    _wait_selftest(page, "passed")

    assert _writes(page)[len(before):] == [CLEARED_NVS]


@FLOWS
def test_run_again_that_hangs_ends_in_words_instead_of_leaving_the_step_stuck(start, flow):
    rig = _rig(start, flow)
    flow(rig, BATTERY_FAIL, clock=True)
    page = rig.page
    _wait_selftest(page, "failed")
    fp.pause_write(page, fp.NVS_ADDRESS)
    before = _writes(page)

    page.click("#prepare-selftest-again")
    fp.wait_for_chip_event(page, "paused")
    assert page.locator("#prepare-selftest-again").is_disabled(), "every button waits"
    page.clock.run_for(130000)
    for _turn in range(10):
        if page.locator("#prepare-selftest-alert-text").filter(
                has_text=_text(page, "selftest_rewrite_failed")).count():
            break
        page.clock.run_for(4000)
        page.wait_for_timeout(100)

    page.locator("#prepare-selftest-alert-text").filter(
        has_text=_text(page, "selftest_rewrite_failed")).wait_for(timeout=5000)
    assert _writes(page) == before, "the held write never completed"
    assert page.locator("#prepare-selftest-again").is_enabled()
    assert page.locator("#prepare-selftest-skip").is_enabled()
    assert fp.port_is_closed(page)


@FLOWS
def test_run_again_can_be_used_repeatedly_and_each_run_starts_with_nothing_confirmed(start, flow):
    rig = _failed_frame(start, flow, first=TWO_FAIL)
    page = rig.page
    fp.queue_console(page, repeat=_repeat(TWO_FAIL))
    fp.queue_console(page, repeat=_repeat(PASS))
    before = _writes(page)
    page.click("#prepare-selftest-anyway")
    page.click('button[data-confirm="battery"]')
    page.click("#prepare-selftest-back")

    page.click("#prepare-selftest-again")
    page.wait_for_function(
        "(count) => window.__fakeChip.snapshot().writes.length > count", arg=len(before))
    page.wait_for_function(
        "() => !document.getElementById('prepare-selftest-again').disabled && "
        "document.getElementById('prepare-selftest-again').offsetParent !== null")
    _wait_selftest(page, "failed")
    page.click("#prepare-selftest-anyway")

    assert page.locator('button[data-confirm="battery"]').is_visible(), "nothing is confirmed any more"
    assert page.locator("#prepare-selftest-continue").is_disabled()
    page.click("#prepare-selftest-back")
    page.click("#prepare-selftest-again")
    _wait_selftest(page, "passed")

    assert _writes(page)[len(before):] == [CLEARED_NVS, CLEARED_NVS]
    assert _verdicts(page) == ["ok", "ok", "ok"]


# ---- Continue anyway ------------------------------------------------------------------------------


def _confirm(page, *checks):
    page.click("#prepare-selftest-anyway")
    for check in checks:
        assert page.locator("#prepare-selftest-continue").is_disabled()
        page.click('button[data-confirm="%s"]' % check)


@FLOWS
def test_continue_anyway_asks_each_failed_check_by_name_and_keeps_the_frame_registered(start, flow):
    rig = _failed_frame(start, flow, first=TWO_FAIL)
    page = rig.page
    page.click("#prepare-selftest-anyway")
    names = page.locator("#prepare-selftest-checks button[data-confirm]").all_inner_texts()
    assert names == ["Confirm: Battery", "Confirm: Display"]
    assert page.locator("#prepare-selftest-continue").is_disabled()

    page.click('button[data-confirm="battery"]')
    assert page.locator("#prepare-selftest-continue").is_disabled(), "one check is still open"
    page.click('button[data-confirm="display"]')
    assert page.locator("#prepare-selftest-continue").is_enabled()
    assert page.locator("#prepare-done").is_hidden()
    page.click("#prepare-selftest-continue")

    page.locator("#prepare-done").wait_for(state="visible")
    assert _result(page) == {
        "outcome": "confirmed",
        "checks": {"wifi": "ok", "battery": "confirmed", "display": "confirmed"}}
    assert page.locator("#prepare-label-link").is_visible()
    assert page.locator("#prepare-contact").get_attribute("data-contact") == "waiting"
    assert fp.pending_rows(rig.server.state_dir, _mac(flow)), "the frame stays registered"


@FLOWS
def test_continue_anyway_confirms_only_what_failed_and_keeps_the_other_words(start, flow):
    rig = _failed_frame(start, flow)
    page = rig.page
    _confirm(page, "battery")
    assert page.locator("button[data-confirm]").evaluate_all(
        "nodes => nodes.map((node) => node.dataset.confirm)") == [], (
        "the battery is confirmed and the display never failed: nothing is left to ask")

    page.click("#prepare-selftest-continue")

    page.locator("#prepare-done").wait_for(state="visible")
    assert _result(page) == {
        "outcome": "confirmed",
        "checks": {"wifi": "ok", "battery": "confirmed", "display": "ok"}}


@FLOWS
def test_leaving_a_failed_step_with_skip_reports_failed_not_passed(start, flow):
    rig = _failed_frame(start, flow)
    page = rig.page

    page.click("#prepare-selftest-skip")

    page.locator("#prepare-done").wait_for(state="visible")
    assert _result(page) == {
        "outcome": "failed", "checks": {"wifi": "ok", "battery": "failed", "display": "ok"}}


@pytest.mark.parametrize("how", ("skip-before-a-result", "no-report-then-done", "lost-then-skip"))
def test_a_run_with_no_result_holds_an_outcome_with_all_three_words_unknown(start, how):
    rig = start()
    if how == "no-report-then-done":
        _prepare(rig, "", clock=True)
        page = rig.page
        page.wait_for_function(
            "() => window.__fakeChip.snapshot().console.events.some((e) => e.type === 'open')")
        page.clock.run_for(16000)
        _wait_selftest(page, "not_reported")
        page.click("#prepare-selftest-done")
        wanted = "not_reported"
    elif how == "lost-then-skip":
        _prepare(rig, START_ONLY, lost_at_ms=900)
        page = rig.page
        _wait_selftest(page, "lost")
        page.click("#prepare-selftest-skip")
        wanted = "lost"
    else:
        _prepare(rig, START_ONLY)
        page = rig.page
        _wait_selftest(page, "running")
        page.click("#prepare-selftest-skip")
        wanted = "skipped"

    page.locator("#prepare-done").wait_for(state="visible")
    assert _result(page) == {"outcome": wanted, "checks": UNKNOWN}


# ---- the audit line of a self-test --------------------------------------------------------------

SELFTEST_ROUTE = "/fleet/prepare/selftest"
WORDS = {"ok", "failed", "confirmed"}
LABEL_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
SELFTEST_FIELDS = {"label_id", "wifi", "battery", "display", "csrf_token"}


def _posts(rig):
    return [request for request in rig.requests
            if request.method == "POST" and request.url.endswith(SELFTEST_ROUTE)]


def _body(request):
    return dict(urllib.parse.parse_qsl(request.post_data, keep_blank_values=True))


def _lines(rig):
    return fx.audit_rows(rig.server.state_dir, "frame.selftest")


def _wait_lines(rig, count, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if len(_lines(rig)) >= count:
            return _lines(rig)
        rig.page.wait_for_timeout(100)
    raise AssertionError("expected %d audit lines, found %d" % (count, len(_lines(rig))))


def _label(page):
    return page.locator("#prepare-label-link").get_attribute("href").rstrip("/").rsplit("/", 1)[-1]


def _words(body):
    return {name: body[name] for name in ("wifi", "battery", "display")}


def _nothing_posted_for_a_while(rig, milliseconds=1500):
    rig.page.wait_for_timeout(milliseconds)
    assert _posts(rig) == [], "no self-test request was made"
    assert _lines(rig) == [], "no audit line was written"


@FLOWS
def test_a_pass_is_posted_once_when_done_is_pressed_as_three_ok_words(start, flow):
    rig = _rig(start, flow)
    flow(rig, PASS)
    page = rig.page
    _wait_selftest(page, "passed")
    _nothing_posted_for_a_while(rig, 800)

    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    (line,) = _wait_lines(rig, 1)

    (request,) = _posts(rig)
    body = _body(request)
    assert set(body) == SELFTEST_FIELDS
    assert body["label_id"] == _label(page) and LABEL_RE.fullmatch(body["label_id"])
    assert _words(body) == {"wifi": "ok", "battery": "ok", "display": "ok"}
    assert _words(body) == _result(page)["checks"], "the held result and the post agree"
    assert (line["outcome"], json.loads(line["detail"])) == ("ok", _words(body))
    page.wait_for_timeout(800)
    assert len(_posts(rig)) == 1 and len(_lines(rig)) == 1


@pytest.mark.parametrize("first, confirm, expected", (
    (BATTERY_FAIL, ("battery",), {"wifi": "ok", "battery": "confirmed", "display": "ok"}),
    (TWO_FAIL, ("battery", "display"),
     {"wifi": "ok", "battery": "confirmed", "display": "confirmed"}),
    (block("wifi ok n=9 best=-55", "battery ok mv=4098", "display fail why=busy"), ("display",),
     {"wifi": "ok", "battery": "ok", "display": "confirmed"}),
    (block("wifi fail n=0", "battery ok mv=4098", "display ok"), ("wifi",),
     {"wifi": "confirmed", "battery": "ok", "display": "ok"}),
), ids=("battery", "battery-and-display", "display-only", "wifi"))
@FLOWS
def test_continue_anyway_posts_confirmed_only_on_a_check_that_was_confirmed(
        start, flow, first, confirm, expected):
    rig = _failed_frame(start, flow, first=first)
    page = rig.page
    _confirm(page, *confirm)
    _nothing_posted_for_a_while(rig, 500)

    page.click("#prepare-selftest-continue")
    page.locator("#prepare-done").wait_for(state="visible")
    (line,) = _wait_lines(rig, 1)

    (request,) = _posts(rig)
    body = _body(request)
    assert set(body) == SELFTEST_FIELDS
    assert _words(body) == expected == _result(page)["checks"]
    assert (line["outcome"], json.loads(line["detail"])) == ("failed", expected)


@FLOWS
def test_a_failed_run_left_with_skip_is_posted_as_failed(start, flow):
    rig = _failed_frame(start, flow)
    page = rig.page
    _nothing_posted_for_a_while(rig, 500)

    page.click("#prepare-selftest-skip")
    page.locator("#prepare-done").wait_for(state="visible")
    (line,) = _wait_lines(rig, 1)

    (request,) = _posts(rig)
    assert _words(_body(request)) == {"wifi": "ok", "battery": "failed", "display": "ok"}
    assert (line["outcome"], json.loads(line["detail"])) == (
        "failed", {"wifi": "ok", "battery": "failed", "display": "ok"})


@FLOWS
def test_run_again_posts_nothing_by_itself_and_the_last_result_is_posted_when_the_step_ends(
        start, flow):
    rig = _failed_frame(start, flow)
    page = rig.page
    fp.queue_console(page, repeat=_repeat(PASS))

    page.click("#prepare-selftest-again")
    _wait_selftest(page, "passed")
    _nothing_posted_for_a_while(rig, 800)

    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    (line,) = _wait_lines(rig, 1)
    assert len(_posts(rig)) == 1
    assert (line["outcome"], json.loads(line["detail"])) == (
        "ok", {"wifi": "ok", "battery": "ok", "display": "ok"})


@pytest.mark.parametrize("how", ("skip-before-a-result", "no-report-then-done", "lost-then-skip"))
@FLOWS
def test_a_run_with_no_result_posts_nothing_whatever_happens_afterwards(start, flow, how):
    rig = _rig(start, flow)
    if how == "no-report-then-done":
        flow(rig, "", clock=True)
        page = rig.page
        page.wait_for_function(
            "() => window.__fakeChip.snapshot().console.events.some((e) => e.type === 'open')")
        page.clock.run_for(16000)
        _wait_selftest(page, "not_reported")
        page.click("#prepare-selftest-done")
    elif how == "lost-then-skip":
        flow(rig, START_ONLY, lost_at_ms=900)
        page = rig.page
        _wait_selftest(page, "lost")
        page.click("#prepare-selftest-skip")
    else:
        flow(rig, START_ONLY)
        page = rig.page
        _wait_selftest(page, "running")
        page.click("#prepare-selftest-skip")
    page.locator("#prepare-done").wait_for(state="visible")

    page.evaluate("() => window.dispatchEvent(new Event('pagehide'))")
    page.click("#prepare-another")
    fp.wait_registered(page, "idle")

    _nothing_posted_for_a_while(rig)


@FLOWS
def test_a_failed_run_whose_page_goes_away_before_the_step_is_left_leaves_no_line(start, flow):
    rig = _failed_frame(start, flow)
    page = rig.page

    page.evaluate("() => window.dispatchEvent(new Event('pagehide'))")

    _nothing_posted_for_a_while(rig)


@pytest.mark.parametrize("breaks", (_write_fails, _verify_fails, _commit_fails),
                         ids=("write", "verify", "commit"))
def test_a_flow_that_failed_before_its_registration_posts_nothing(start, breaks):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    _play(page, PASS)
    assert fp.choose_port(rig, "ready") == "ready"
    breaks(rig)
    assert fp.click_prepare_registered(rig) == "failed"

    page.evaluate("() => window.dispatchEvent(new Event('pagehide'))")

    _nothing_posted_for_a_while(rig)


@FLOWS
def test_the_post_holds_only_the_five_fields_and_nothing_the_frame_printed(start, flow):
    rig = _rig(start, flow)
    canary = "CONSOLE-CANARY-7731-" + "q" * 20
    flow(rig, canary + "\n" + PREFIX + "note " + canary + "\n" + PASS)
    page = rig.page
    _wait_selftest(page, "passed")
    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    _wait_lines(rig, 1)

    for request in _posts(rig):
        body = _body(request)
        assert set(body) == SELFTEST_FIELDS
        assert set(_words(body).values()) <= WORDS
        assert LABEL_RE.fullmatch(body["label_id"])
        assert canary not in request.post_data
        # The label id and the token are random; only the rest is read for numbers.
        rest = "&".join("%s=%s" % pair for pair in body.items()
                        if pair[0] not in ("label_id", "csrf_token"))
        for needle in ("3840", "48", "12", "mv", "dBm", "net"):
            assert needle not in rest
    stored = json.dumps(_lines(rig))
    for needle in (canary, "3840", "-48", "mv=", "dBm"):
        assert needle not in stored


@pytest.mark.parametrize("answer", ("403", "429", "503", "abort"))
@FLOWS
def test_a_refused_or_failed_post_changes_nothing_the_administrator_sees(start, flow, answer):
    rig = _rig(start, flow)
    seen = []

    def refuse(route):
        seen.append(route.request.url)
        if answer == "abort":
            route.abort()
        else:
            route.fulfill(status=int(answer), body="{}", headers={"Retry-After": "30"})

    rig.page.route("**" + SELFTEST_ROUTE, refuse)
    errors = []
    rig.page.on("pageerror", lambda error: errors.append(str(error)))
    flow(rig, PASS)
    page = rig.page
    _wait_selftest(page, "passed")
    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    page.wait_for_timeout(1000)

    assert len(seen) == 1, "one attempt, no retry"
    assert errors == [], "no error is raised in the page"
    assert page.locator("#prepare-alert").is_hidden()
    assert page.locator("#prepare-details").is_hidden()
    assert page.locator("#prepare-status").inner_text() == _text(page, "done")
    assert page.locator("#prepare-label-link").is_visible()
    assert _lines(rig) == []
    page.click("#prepare-another")
    fp.wait_registered(page, "idle")
    assert page.locator("#prepare-connect").is_visible()


def test_a_refused_post_does_not_block_preparing_the_next_frame(start):
    rig = start(_prepare_mac(1))
    page = rig.page
    page.route("**" + SELFTEST_ROUTE, lambda route: route.fulfill(status=403, body="{}"))
    _prepare(rig, PASS)
    _wait_selftest(page, "passed")
    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    page.click("#prepare-another")
    fp.wait_registered(page, "idle")

    page.evaluate("(mac) => window.__fakeChip.configure({mac})", _prepare_mac(2))
    _play(page, PASS)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare_registered(rig) == "done"
    _wait_selftest(page, "passed")
    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    assert len(_posts(rig)) == 2
    assert fp.pending_rows(rig.server.state_dir, _prepare_mac(2))
