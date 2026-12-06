# SPDX-License-Identifier: AGPL-3.0-only
"""The finished panel of the Prepare a frame page in a real Chromium: the label
link, the prepared-frames list and the first-contact line, polled on a fake
clock against the real companion routes. The real device server (the one a
frame will call once it has a network) stands in for that network: the secret
read from the simulated chip enrols the frame and a display poll makes it
seen, so the line moves exactly as the status route reports.

The claims pinned here: right after the commit the line reads "Not yet" and says
why in plain words; it polls about every five seconds and stops at seen or
paired; it gives up after about ten minutes and still reads "Not yet"; the
label link and the new list row come from the commit answer; and no status or
label request carries the frame's address, a pending id or the secret's hash.
What stays unproven without hardware is a real frame reaching a real network."""
import datetime
import json

import pytest

import frame_prep_browser_support as fp
from companion import auth
from skypane_frame_server import FrameServer
from server import fleet_db, fleet_ops

pytestmark = pytest.mark.browser

STATUS = "/fleet/prepare/status/"
LABEL = "/fleet/prepare/label/"
POLL_MS = 5000
FIRMWARE = "1.2.2"
# Counts the status answers the page has finished reading: the answer is read
# (and the page's own bookkeeping for it done) before this counter moves, so a
# test that waits on it never advances the clock into a poll still in flight.
_COUNT_STATUS_ANSWERS = """
(() => {
  window.__statusAnswers = 0;
  const original = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const result = original(input, init);
    if (!new URL(input, location.href).pathname.startsWith("%s")) return result;
    return result.then((response) => {
      const json = response.json.bind(response);
      response.json = () => json().then((value) => {
        window.__statusAnswers += 1;
        return value;
      });
      return response;
    });
  };
})();
""" % STATUS


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


@pytest.fixture
def device_server(app_server_in_process):
    """The real device server over the state directory the companion reads."""
    server = FrameServer(app_server_in_process.state_dir)
    server.start()
    yield server
    server.stop()


def _prepared(rig, lang="en", mac=fp.CHIP_MAC):
    """Open the page on a fake clock, prepare one frame and pause the clock."""
    page = rig.page
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])
    page.add_init_script(script=_COUNT_STATUS_ANSWERS)
    page.clock.install()
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"
    # The clock is paused two seconds ahead of the commit: well inside the first
    # polling interval, and far enough that a slow runner cannot overtake it.
    page.clock.pause_at(datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=2))
    return page


def _status_requests(page):
    return [entry for entry in fp.trace(page) if entry.startswith("fetch GET " + STATUS)]


def _answers(page):
    return page.evaluate("() => window.__statusAnswers")


def _poll(page):
    """Move the fake clock one polling interval and wait until the page has
    read the answer to the poll that fires."""
    before = _answers(page)
    page.clock.run_for(POLL_MS)
    page.wait_for_function("n => window.__statusAnswers > n", arg=before)


def _contact(page):
    return page.locator("#prepare-contact").get_attribute("data-contact")


def _label_id(page):
    return page.locator("#prepare-label-link").get_attribute("href").rsplit("/", 1)[1]


def _enrol(device_server, page):
    secret = fp.chip_secret_items(page)[0].value
    status, enrolled = device_server.setup(fp.CHIP_MAC, secret)
    assert status == 200
    return enrolled["device_token"]


# ---- the walk, driven by the real device server ---------------------------------


def test_panel_walk_waiting_enrolled_seen_with_the_reported_firmware(start, device_server):
    rig = start()
    page = _prepared(rig)
    assert _text(page, "#prepare-contact") == "Not yet" and _contact(page) == "waiting"

    _poll(page)
    assert _contact(page) == "waiting" and _text(page, "#prepare-contact") == "Not yet"
    assert len(_status_requests(page)) == 1

    token = _enrol(device_server, page)
    _poll(page)
    assert _contact(page) == "enrolled"
    assert "Enrolled" in _text(page, "#prepare-contact")
    assert page.locator("#prepare-contact-hint").is_hidden()
    assert len(_status_requests(page)) == 2

    status, _document = device_server.display(
        token, {"X-Battery-Mv": "3900", "X-Fw-Version": FIRMWARE})
    assert status == 200
    _poll(page)
    assert _contact(page) == "seen"
    assert _text(page, "#prepare-contact") == "Seen, firmware " + FIRMWARE
    asked = len(_status_requests(page))
    assert asked == 3

    page.clock.run_for(10 * POLL_MS)
    assert len(_status_requests(page)) == asked, "polling stops at seen"
    assert rig.watch.page_errors == []


def test_panel_walk_stops_at_paired_and_shows_the_words(start):
    rig = start()
    answers = iter(("waiting", "enrolled", "paired", "waiting"))

    def answer(route):
        route.fulfill(
            status=200, content_type="application/json; charset=utf-8",
            body=json.dumps({"state": next(answers), "fw_version": None, "seen_at": None}))

    rig.page.route("**/fleet/prepare/status/*", answer)
    page = _prepared(rig, lang="fr")

    for expected in ("waiting", "enrolled", "paired"):
        _poll(page)
        assert _contact(page) == expected
    assert _text(page, "#prepare-contact") == "Associé à son propriétaire"
    page.clock.run_for(6 * POLL_MS)
    assert len(_status_requests(page)) == 3, "polling stops at paired"


def test_panel_walk_does_not_poll_before_the_first_interval(start):
    rig = start()
    page = _prepared(rig)

    assert _status_requests(page) == []
    page.clock.run_for(1000)
    assert _status_requests(page) == [], "no poll before about five seconds"
    _poll(page)
    _poll(page)
    assert len(_status_requests(page)) == 2


# ---- right after the commit --------------------------------------------------------


@pytest.mark.parametrize("lang, line, hint_words", (
    ("en", "Not yet", ("no network yet", "owner", "phone")),
    ("fr", "Pas encore", ("pas encore de réseau", "propriétaire", "téléphone")),
))
def test_not_yet_hint_explains_the_missing_network(start, lang, line, hint_words):
    rig = start()
    page = _prepared(rig, lang=lang)

    assert _text(page, "#prepare-contact") == line
    assert _contact(page) == "waiting"
    hint = page.locator("#prepare-contact-hint")
    assert hint.is_visible()
    for word in hint_words:
        assert word in hint.inner_text()
    done = page.locator("#prepare-done").inner_text()
    assert "Reset" not in done and "Réinitialis" not in done
    assert "power" not in done.lower() and "allum" not in done.lower()


def test_give_up_after_about_ten_minutes_keeps_the_line_and_the_hint(start):
    rig = start()
    page = _prepared(rig)
    _poll(page)
    _poll(page)
    asked = len(_status_requests(page))
    assert asked == 2

    # Nine and a half minutes on: the page is still asking.
    before = _answers(page)
    page.clock.fast_forward(9 * 60 * 1000 + 30 * 1000)
    page.wait_for_function("n => window.__statusAnswers > n", arg=before)
    _poll(page)
    assert len(_status_requests(page)) == asked + 2

    # Past ten minutes: no further request, whatever time passes.
    page.clock.fast_forward(60 * 1000)
    page.clock.run_for(10 * 60 * 1000)
    assert len(_status_requests(page)) == asked + 2

    assert _text(page, "#prepare-contact") == "Not yet" and _contact(page) == "waiting"
    assert page.locator("#prepare-contact-hint").is_visible()
    assert "Reset" not in page.locator("#prepare-done").inner_text()


# ---- the label link and the list ----------------------------------------------------


def _recorded_label(state_dir):
    conn = fleet_db.connect(state_dir)
    try:
        return [record.label_id for record in fleet_ops.recent_preparations(conn, 5)]
    finally:
        conn.close()


def test_label_and_list_the_new_frame_has_its_label_link_and_its_state(start, device_server):
    rig = start()
    page = _prepared(rig)
    label = _label_id(page)

    assert _recorded_label(rig.server.state_dir) == [label]
    link = page.locator("#prepare-label-link")
    assert link.is_visible() and link.inner_text() == "Print the label"
    assert link.get_attribute("href") == LABEL + label
    assert link.get_attribute("target") == "_blank" and "noopener" in link.get_attribute("rel")
    assert rig.context.request.get(rig.server.url(LABEL + label)).status == 200
    row = page.locator(".prepare-recent .row", has=page.locator('a[href="%s"]' % (LABEL + label)))
    row.wait_for()
    assert label in row.inner_text()
    assert "First contact: Not yet" in row.inner_text()
    assert row.locator("a").get_attribute("href") == LABEL + label

    token = _enrol(device_server, page)
    device_server.display(token, {"X-Battery-Mv": "3900", "X-Fw-Version": FIRMWARE})
    _poll(page)
    assert "First contact: Seen, firmware " + FIRMWARE in row.inner_text()


def test_label_and_list_a_second_frame_replaces_the_panel_and_joins_the_list(start):
    rig = start()
    page = _prepared(rig)
    first = _label_id(page)
    page.locator('.prepare-recent a[href="%s"]' % (LABEL + first)).wait_for()

    page.clock.resume()
    fp.reconfigure_chip(page, mac="02:aa:bb:cc:dd:02")
    page.click("#prepare-another")
    fp.wait_state(page, "idle")
    assert page.locator("#prepare-done").is_hidden(), "Prepare the next frame clears the panel"
    assert fp.choose_port(rig, "ready") == "ready"
    assert page.locator("#prepare-done").is_hidden(), "the first frame's panel is gone"
    assert fp.click_prepare(rig) == "done"

    second = _label_id(page)
    assert second != first
    page.locator('.prepare-recent a[href="%s"]' % (LABEL + second)).wait_for()
    links = page.locator(".prepare-recent a").evaluate_all(
        "nodes => nodes.map(node => node.getAttribute('href'))")
    # Two frames prepared within one second share a date, so their order is
    # not asserted; both must be there.
    assert {LABEL + first, LABEL + second} <= set(links)
    assert _text(page, "#prepare-contact") == "Not yet"


# ---- what a request may carry ---------------------------------------------------------


def test_no_mac_in_requests_for_the_status_the_label_or_the_list(start, device_server):
    rig = start()
    page = _prepared(rig)
    _poll(page)
    token = _enrol(device_server, page)
    device_server.display(token, {"X-Fw-Version": FIRMWARE})
    _poll(page)
    page.locator(".prepare-recent .row").first.wait_for()
    conn = fleet_db.connect(rig.server.state_dir)
    try:
        pending_id = fleet_db.get_pending_by_mac(conn, fp.CHIP_MAC)["id"]
    finally:
        conn.close()
    secret_hash = fp.pending_rows(rig.server.state_dir, fp.CHIP_MAC)[0]["secret_sha256"]
    forbidden = (
        fp.CHIP_MAC, fp.CHIP_MAC.replace(":", ""), fp.CHIP_MAC.upper(), pending_id, secret_hash)

    later = [request for request in rig.requests if request.method == "GET" and (
        STATUS in request.url or LABEL in request.url or request.url.endswith("/fleet/prepare"))]
    assert any(STATUS in request.url for request in later)
    assert len(later) >= 3
    for request in later:
        for value in forbidden:
            assert value not in request.url, request.url
            assert value not in (request.post_data or "")
            assert value not in json.dumps(request.all_headers())


def _text(page, selector):
    return page.locator(selector).inner_text()
