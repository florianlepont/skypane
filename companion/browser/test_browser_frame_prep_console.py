# SPDX-License-Identifier: AGPL-3.0-only
"""The console reader of the frame-preparation flasher, in a real Chromium
against the simulated ESP32-S3, with time driven by the page's fake clock.

After the restart the chip's USB port re-enumerates, so the page cannot keep
reading the handle it flashed over: it reopens the port, retrying while the
board comes back, releases DTR and RTS, and forwards what the board prints as
decoded text to one callback. The claims pinned here: the reopen retries and
gives up at a fixed time; lines printed before the open are lost and the
repeats are read; a lost device, a board that never returns and a flood each
end in a named state with the port closed; every exit (stop, a new connection,
finish, leaving the page) cancels the read and closes the port, twice over
harmlessly; and no console text reaches the terminal sink, the page console,
the DOM, storage or a request. What stays unproven without hardware is the
timing of a real board's re-enumeration and a reader that opens late in an
awake window.
"""
import pytest

import frame_prep_browser_support as fp

pytestmark = pytest.mark.browser

START = fp.CONSOLE_START_MS
INTERVAL = 250
# The bench's figures: a board back from deep sleep after about 20 s, and
# the page allowing 25 s.
DEEP_SLEEP_BACK_MS = 24000
NEVER = 10 ** 9


@pytest.fixture
def chip(new_context, app_server_in_process):
    """A page on a fake clock with the real flasher module loaded."""
    context = new_context()
    fp.install(context)
    page = context.new_page()
    page.clock.install()
    fp.open_login_page(page, app_server_in_process)
    page.watch = fp.PageWatch(page)
    page.requests = []
    page.on("request", lambda request: page.requests.append(request.url))
    yield page
    context.close()


def _restart(page, **script):
    fp.play_console(page, **script)
    fp.restart_to_console(page)


def _listen(page, **options):
    options.setdefault("intervalMs", INTERVAL)
    fp.start_listening(page, **options)
    assert fp.console_view(page)["failed"] is None


def _texts(page):
    return "".join(fp.console_view(page)["texts"])


def _states(page):
    return [name for name, _at in fp.console_view(page)["states"]]


def _state_time(page, name):
    """Milliseconds after the reader started at which it reported `name`."""
    view = fp.console_view(page)
    return next(at for state, at in view["states"] if state == name) - view["startedAt"]


def _kinds(page, kind):
    """The reader's events of this kind: those from START on, so the port the
    restart itself closed is not counted."""
    return [event for event in fp.console_events(page, kind) if event["at"] >= START]


# ---- reopen -----------------------------------------------------------------


def test_reopen_retries_every_interval_until_the_chip_is_back(chip):
    _restart(chip, gap_ms=3000, entries=[{"atMs": 3500, "text": "block\n"}])

    _listen(chip)
    assert _states(chip) == ["opening"]
    fp.advance(chip, 1500)
    refused = _kinds(chip, "reject")
    assert _states(chip) == ["opening"] and len(refused) == 7
    assert [event["at"] for event in refused] == [START + n * INTERVAL for n in range(7)]

    fp.advance(chip, 1100)
    assert _states(chip) == ["opening", "open"]
    opened = _kinds(chip, "open")
    assert [event["at"] for event in opened] == [3000]
    assert _texts(chip) == "block\n"


def test_reopen_gives_up_exactly_at_the_end_of_the_window(chip):
    _restart(chip, gap_ms=NEVER)

    _listen(chip, windowMs=3000)
    fp.advance(chip, 2999)
    assert _states(chip) == ["opening"]
    fp.advance(chip, 1)

    assert _states(chip) == ["opening", "gone"]
    assert _state_time(chip, "gone") == 3000
    attempts = len(_kinds(chip, "reject"))
    fp.advance(chip, 20000)
    assert len(_kinds(chip, "reject")) == attempts, "no retry after the window"
    assert _states(chip) == ["opening", "gone"] and fp.port_is_closed(chip)


def test_reopen_default_window_allows_the_bench_deep_sleep_return(chip):
    _restart(chip, gap_ms=DEEP_SLEEP_BACK_MS, entries=[{"atMs": 25000, "text": "up\n"}])

    fp.start_listening(chip)
    fp.advance(chip, DEEP_SLEEP_BACK_MS - START + 1500)

    assert _states(chip) == ["opening", "open"]
    assert _texts(chip) == "up\n"


def test_reopen_default_window_ends_at_twenty_five_seconds(chip):
    _restart(chip, gap_ms=NEVER)

    fp.start_listening(chip)
    fp.advance(chip, 24999)
    assert _states(chip) == ["opening"]
    fp.advance(chip, 1)

    assert _states(chip) == ["opening", "gone"]
    assert _state_time(chip, "gone") == 25000


def test_reopen_releases_dtr_and_rts_right_after_the_open(chip):
    _restart(chip, entries=[{"atMs": 1500, "text": "block\n"}])

    _listen(chip)
    fp.advance(chip, 1000)

    events = fp.console_events(chip)
    opened = next(n for n, event in enumerate(events) if event["type"] == "open")
    after = [event["detail"] for event in events[opened + 1:] if event["type"] == "signals"]
    assert after == [{"dataTerminalReady": False, "requestToSend": False}]
    assert _texts(chip) == "block\n", "a port left with its lines asserted yields nothing"


# ---- the text ---------------------------------------------------------------


def test_forwards_text_in_order_split_across_chunks_and_characters(chip):
    text = "héllo wörld ✓ 日本\n"
    _restart(chip, chunk_bytes=3, entries=[
        {"atMs": 1500, "text": "one " + text}, {"atMs": 2500, "text": "two\n"}])

    _listen(chip)
    fp.advance(chip, 2000)

    assert _texts(chip) == "one " + text + "two\n"
    assert len(fp.console_view(chip)["texts"]) > 2, "the stream was split into several chunks"


def test_early_lines_are_lost_and_the_repeats_arrive(chip):
    _restart(chip, gap_ms=2000, entries=[
        {"atMs": 1500, "text": "early\n"}, {"atMs": 4500, "text": "repeat\n"}])

    _listen(chip)
    fp.advance(chip, 4000)

    assert _texts(chip) == "repeat\n"


def test_no_reader_by_default_the_port_is_never_opened(chip):
    _restart(chip, entries=[{"atMs": 1500, "text": "block\n"}])

    fp.advance(chip, 30000)

    assert _kinds(chip, "open") == [] and fp.console_snapshot(chip)["delivered"] == 0
    assert fp.port_is_closed(chip)


# ---- stopping ---------------------------------------------------------------


def test_stop_cancels_the_read_closes_the_port_and_twice_is_harmless(chip):
    _restart(chip, repeat={"fromMs": 0, "everyMs": 500, "text": "tick\n"})
    _listen(chip)
    fp.advance(chip, 2000)
    delivered = _texts(chip)
    assert delivered and _states(chip) == ["opening", "open"]

    fp.stop_listening(chip)
    fp.stop_listening(chip)

    assert _states(chip) == ["opening", "open", "closed"]
    assert len(_kinds(chip, "close")) == 1 and fp.port_is_closed(chip)
    ended = [event["type"] for event in fp.console_events(chip)
             if event["type"] in ("cancel", "close") and event["at"] >= START]
    assert ended == ["cancel", "close"], "the stream was cancelled before the port was closed"
    fp.advance(chip, 5000)
    assert _texts(chip) == delivered, "nothing is forwarded after stop"
    assert _states(chip) == ["opening", "open", "closed"]


def test_stop_while_the_port_is_still_being_retried_ends_the_retries(chip):
    _restart(chip, gap_ms=NEVER)
    _listen(chip)
    fp.advance(chip, 1000)

    fp.stop_listening(chip)
    attempts = len(_kinds(chip, "reject"))
    fp.advance(chip, 5000)

    assert _states(chip) == ["opening", "closed"]
    assert len(_kinds(chip, "reject")) == attempts


def test_a_port_that_opens_after_the_window_ended_is_closed_again(chip):
    _restart(chip, open_delay_ms=5000)
    _listen(chip, windowMs=3000)

    fp.advance(chip, 3000)
    assert _states(chip) == ["opening", "gone"] and _kinds(chip, "open") == []
    fp.advance(chip, 3000)

    ordered = [event["type"] for event in fp.console_events(chip)
               if event["type"] in ("open", "close") and event["at"] >= START]
    assert ordered == ["open", "close"]
    assert _states(chip) == ["opening", "gone"] and fp.port_is_closed(chip)


def test_leaving_the_page_closes_the_port(chip):
    _restart(chip, repeat={"fromMs": 0, "everyMs": 500, "text": "tick\n"})
    _listen(chip)
    fp.advance(chip, 1000)

    chip.evaluate("() => window.dispatchEvent(new Event('pagehide'))")
    fp.advance(chip, 10)

    assert _states(chip)[-1] == "closed" and fp.port_is_closed(chip)
    assert len(_kinds(chip, "close")) == 1


# ---- loss -------------------------------------------------------------------


def test_a_device_lost_after_the_block_is_reported_at_once_and_text_is_kept(chip):
    _restart(chip, lost_at_ms=3000, entries=[{"atMs": 1500, "text": "block\n"}])
    _listen(chip)

    fp.advance(chip, 1999)
    assert _states(chip) == ["opening", "open"]
    fp.advance(chip, 1)

    assert _states(chip) == ["opening", "open", "lost"]
    assert _state_time(chip, "lost") == 2000
    assert _texts(chip) == "block\n"
    assert len(_kinds(chip, "close")) == 1 and fp.port_is_closed(chip)
    opens = len(_kinds(chip, "open"))
    fp.advance(chip, 60000)
    assert len(_kinds(chip, "open")) == opens, "a lost device is not reopened"
    assert _states(chip) == ["opening", "open", "lost"]


def test_a_board_that_left_before_the_reader_started_is_gone_not_lost(chip):
    _restart(chip, lost_at_ms=500)

    fp.start_listening(chip)
    fp.advance(chip, 25000)

    assert _states(chip) == ["opening", "gone"] and _state_time(chip, "gone") == 25000
    assert fp.port_is_closed(chip)


def test_a_flood_is_cut_at_the_byte_budget_and_the_port_closed(chip):
    _restart(chip, repeat={"fromMs": 0, "everyMs": 10, "text": "x" * 1000})
    budget = chip.evaluate("() => window.__flasher.CONSOLE_BYTE_BUDGET")
    _listen(chip)

    fp.advance(chip, 3000)

    assert _states(chip) == ["opening", "open", "lost"]
    assert len(_texts(chip).encode("utf-8")) == budget
    assert fp.console_snapshot(chip)["delivered"] > budget
    assert len(_kinds(chip, "close")) == 1 and fp.port_is_closed(chip)
    delivered = fp.console_snapshot(chip)["delivered"]
    fp.advance(chip, 3000)
    assert fp.console_snapshot(chip)["delivered"] == delivered
    assert len(_texts(chip).encode("utf-8")) == budget


# ---- finding the port again -------------------------------------------------


def test_after_a_loss_the_reader_takes_the_granted_port_with_the_same_ids(chip):
    _restart(chip, lost_at_ms=500, back_at_ms=3000, replace_port=True,
             entries=[{"atMs": 4000, "text": "block\n"}])

    _listen(chip)
    fp.advance(chip, 3500)

    assert _states(chip) == ["opening", "open"]
    assert [event["port"] for event in _kinds(chip, "open")] == [1]
    assert _texts(chip) == "block\n"


def test_a_lookalike_is_never_opened_while_the_known_port_is_listed(chip):
    _restart(chip, gap_ms=3000, entries=[{"atMs": 4000, "text": "block\n"}])
    fp.add_lookalike_port(chip)

    _listen(chip)
    fp.advance(chip, 3500)

    assert [event["port"] for event in _kinds(chip, "open")] == [0]
    assert _texts(chip) == "block\n"


def test_two_matching_ports_are_not_guessed_between(chip):
    _restart(chip, lost_at_ms=500, back_at_ms=2000, replace_port=True,
             entries=[{"atMs": 4000, "text": "block\n"}])
    fp.add_lookalike_port(chip)

    _listen(chip, windowMs=6000)
    fp.advance(chip, 6000)

    assert _states(chip) == ["opening", "gone"]
    assert _kinds(chip, "open") == []


def test_a_stale_port_and_no_granted_port_ends_in_gone(chip):
    _restart(chip, lost_at_ms=500, replace_port=True)

    _listen(chip, windowMs=4000)
    fp.advance(chip, 4000)

    assert _states(chip) == ["opening", "gone"]
    assert _kinds(chip, "open") == []


# ---- the next connection ----------------------------------------------------


def test_a_new_connection_stops_the_reader_before_the_library_takes_the_port(chip):
    _restart(chip, repeat={"fromMs": 0, "everyMs": 500, "text": "tick\n"})
    _listen(chip)
    fp.advance(chip, 1000)

    chip.clock.resume()

    assert fp.connect(chip)["mac"]

    assert _states(chip) == ["opening", "open", "closed"]
    order = [event["type"] for event in fp.console_events(chip)
             if event["type"] in ("open", "close") and event["at"] >= START]
    assert order == ["open", "close", "open"], "the reader's port was closed before the library's open"


def test_finish_stops_the_reader_and_is_safe_twice(chip):
    _restart(chip, repeat={"fromMs": 0, "everyMs": 500, "text": "tick\n"})
    _listen(chip)
    fp.advance(chip, 1000)

    assert fp.finish(chip)["value"] is True
    assert fp.finish(chip)["value"] is True

    assert _states(chip) == ["opening", "open", "closed"]
    assert len(_kinds(chip, "close")) == 1 and fp.port_is_closed(chip)


def test_listening_again_after_stopping_reads_again(chip):
    _restart(chip, repeat={"fromMs": 0, "everyMs": 500, "text": "tick\n"})
    _listen(chip)
    fp.advance(chip, 1000)
    fp.stop_listening(chip)

    _listen(chip)
    fp.advance(chip, 1500)

    assert _states(chip) == ["opening", "open"]
    assert "tick" in _texts(chip)


def test_a_second_reader_replaces_the_first(chip):
    _restart(chip, repeat={"fromMs": 0, "everyMs": 500, "text": "tick\n"})
    _listen(chip)
    fp.advance(chip, 1000)

    _listen(chip)
    fp.advance(chip, 1000)

    order = [event["type"] for event in fp.console_events(chip)
             if event["type"] in ("open", "close") and event["at"] >= START]
    assert order == ["open", "close", "open"], "the first reader's port was closed first"
    assert _states(chip) == ["opening", "open"]


# ---- what may leave the reader ---------------------------------------------


def test_no_console_text_reaches_the_log_the_page_or_the_network(chip):
    marker = "MARKER-CONSOLE-7731"
    _restart(chip, repeat={"fromMs": 0, "everyMs": 500, "text": marker + "\n"})
    lines_before = fp.terminal_lines(chip)
    requests_before = len(chip.requests)
    _listen(chip)

    fp.advance(chip, 3000)

    assert marker in _texts(chip)
    assert fp.terminal_lines(chip) == lines_before
    assert marker not in chip.watch.console_text()
    assert marker not in chip.evaluate("() => document.documentElement.outerHTML")
    stored = chip.evaluate("() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.cookie])")
    assert marker not in stored
    assert chip.requests[requests_before:] == []
    assert chip.watch.page_errors == []


def test_odd_bytes_arrive_without_an_error(chip):
    _restart(chip, chunk_bytes=1, entries=[
        {"atMs": 1500, "text": "tick ✓\r\n"},
        {"atMs": 2000, "bytes": [0xff, 0xfe, 0xe2, 0x9c]},
        {"atMs": 2500, "text": "end\r\n"}])

    _listen(chip)
    fp.advance(chip, 2000)

    text = _texts(chip)
    assert "tick ✓\r\n" in text and "�" in text and text.endswith("end\r\n")
    assert chip.watch.page_errors == []


def test_a_failing_text_handler_does_not_stop_the_reader(chip):
    _restart(chip, repeat={"fromMs": 0, "everyMs": 500, "text": "tick\n"})

    _listen(chip, throwingText=True)
    fp.advance(chip, 2500)

    assert len(fp.console_view(chip)["texts"]) >= 3 and _states(chip) == ["opening", "open"]
    assert chip.watch.page_errors == []
