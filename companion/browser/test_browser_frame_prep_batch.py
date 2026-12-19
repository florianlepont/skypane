# SPDX-License-Identifier: AGPL-3.0-only
"""Several frames in a row on the Prepare a frame page, in a real Chromium
against the real companion routes and a simulated ESP32-S3: one frame at a
time on one cable, and after each frame the page goes back to step 2 keeping
only the hardware type and release.

The claims pinned here: every frame is read from its own chip and gets its own
secret and label id; nothing of one run (secret, hash, address, label id,
terminal lines) is in the page or in the requests of the next; a chip that is
already registered is refused whatever came before; and the page has no field
for a network name, a password or an address, so the secret partition of every
prepared chip holds the enrolment secret and the API base and nothing else.
What stays unproven without hardware is a real cable swap between two frames."""
import json
import urllib.parse

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
import skypane_frame_set as built
from companion import auth
from server import hardware
from server.firmware import frame_set

pytestmark = pytest.mark.browser

SECOND = hardware.EVALUATION_KEY
SECOND_MAC = "02:aa:bb:cc:dd:02"
THIRD_MAC = "02:aa:bb:cc:dd:03"
COMMIT = "fetch POST /fleet/prepare/commit"
ANOTHER = "#prepare-another"
RETRY = "#prepare-retry"
READY_TO_CONNECT = "Plug in the frame, press its Reset button, then choose the USB port."


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _label_id(page):
    return page.locator("#prepare-label-link").get_attribute("href").rsplit("/", 1)[1]


def _next_chip(page, mac):
    page.evaluate("(mac) => window.__fakeChip.configure({mac})", mac)


def _another(rig):
    """Press Prepare the next frame and wait for the page to be back at step 2."""
    fp.next_frame(rig.page)


def _spellings(value):
    """A value as it could appear in a request: as is, in capitals and
    percent-encoded."""
    return {value, value.upper(), urllib.parse.quote(value, safe=""),
            urllib.parse.quote(value.upper(), safe="")}


def _request_text(request):
    return "\n".join((
        request.url, request.post_data or "", json.dumps(request.all_headers())))


def _carried(requests, needles):
    """The needles found in any of `requests`."""
    texts = [_request_text(request) for request in requests]
    return sorted(
        needle for needle in needles if any(needle in text for text in texts))


def _prepare_one(rig):
    """Read the chip, prepare it, and return its secret and label id."""
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"
    return fp.chip_secret_items(rig.page)[0].value, _label_id(rig.page)


# ---- two frames in a row ------------------------------------------------------


def test_two_frames_in_a_row_each_get_their_own_secret_and_label_and_carry_nothing(start):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    first_secret, first_label = _prepare_one(rig)
    first_hash = fp.sha256_hex(first_secret.encode("ascii"))
    mark = len(rig.requests)

    _another(rig)
    _next_chip(page, SECOND_MAC)
    second_secret, second_label = _prepare_one(rig)

    assert first_secret != second_secret and first_label != second_label
    assert fp.chip_secret_items(page)[0].value == second_secret
    for mac, secret in ((fp.CHIP_MAC, first_secret), (SECOND_MAC, second_secret)):
        rows = fp.pending_rows(rig.server.state_dir, mac)
        assert len(rows) == 1, mac
        assert rows[0]["secret_sha256"] == fp.sha256_hex(secret.encode("ascii"))
    assert fp.count_in_trace(page, COMMIT) == 2
    assert len(set(fp.random_log(page))) == len(fp.random_log(page)), "a secret was reused"

    needles = (_spellings(fp.CHIP_MAC) | {first_secret, first_hash, first_label})
    assert _carried(rig.requests[mark:], needles) == [], "the second run carried the first's"
    assert first_secret not in page.content() and first_hash not in page.content()
    assert rig.watch.page_errors == []


# ---- back to step 2 -------------------------------------------------------------


def _publish_second_type(server, tmp_path):
    """A second hardware type with two releases, so that the choice kept
    across frames differs from what the page offers first."""
    server.apply_env({hardware.SECOND_ENV_VAR: "1"})
    for tag in (fp.RELEASE_TAG, "fw-v1.2.3"):
        built.publish_with_frame_set(server.state_dir, tag, SECOND, tmp_path / ("second-" + tag))
    return frame_set.manifest(server.state_dir, SECOND, fp.RELEASE_TAG)["chip"]["flash_mb"]


def _choose_non_default_release(page):
    """Pick the release the page does not offer first for this type (by
    position: both types offer the same tag); return its tag."""
    offered = page.locator("#prepare-release").evaluate(
        "el => Array.from(el.options).map((o, i) => [i, o.value, o.disabled])"
        ".filter(([, , disabled]) => !disabled)")
    assert len(offered) == 2 and offered[0][1] != offered[1][1]
    index, tag = offered[-1][0], offered[-1][1]
    page.select_option("#prepare-release", index=index)
    fp.wait_state(page, "idle")
    assert page.locator("#prepare-release").input_value() == tag
    return tag


def _fail_registration(rig):
    rig.page.route("**/fleet/prepare/commit", lambda route: route.fulfill(status=500, body="{}"))


def test_back_to_step_two_keeps_only_the_type_and_release(
        start, app_server_in_process, tmp_path):
    flash = _publish_second_type(app_server_in_process, tmp_path)
    rig = start(flashMb=flash)
    page = rig.page
    fp.open_page(rig, proceed=False)
    page.select_option("#prepare-type", SECOND)
    fp.wait_state(page, "idle")
    release = _choose_non_default_release(page)
    fp.press_continue(page)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"
    assert fp.chip_secret_items(page), "the frame was written"
    assert page.locator(ANOTHER).is_visible()
    page.click(ANOTHER)
    fp.wait_state(page, "idle")

    # The next frame opens step 1 again with the type and release kept and no profile.
    assert page.locator('.prepare-step[aria-current="step"]').evaluate_all(
        "nodes => nodes.map(node => node.dataset.prepareStep)") == ["type"]
    assert page.locator("#prepare-profile").input_value() == ""
    assert page.locator("#prepare-continue").is_disabled()
    fp.press_continue(page)

    assert page.locator("#prepare-type").input_value() == SECOND
    assert page.locator("#prepare-release").input_value() == release
    assert page.locator("#prepare-address-row").is_hidden()
    assert page.locator("#prepare-address").text_content() == ""
    assert fp.CHIP_MAC not in page.content(), "the first chip's address is gone"
    assert page.locator("#prepare-alert").is_hidden()
    assert page.locator("#prepare-alert").text_content() == ""
    assert page.locator("#prepare-status").inner_text() == READY_TO_CONNECT
    for hidden in ("#prepare-done", RETRY, ANOTHER):
        assert page.locator(hidden).is_hidden(), hidden
    assert page.locator('.prepare-step[aria-current="step"]').evaluate_all(
        "nodes => nodes.map(node => node.dataset.prepareStep)") == ["port"]
    assert page.locator("#prepare-go").is_disabled()
    assert page.locator("#prepare-connect").is_enabled()
    assert page.locator("#prepare").get_attribute("data-state") == "idle"


def test_a_failed_frame_offers_only_try_again_and_a_retry_starts_a_clean_run(start):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    _fail_registration(rig)
    assert fp.click_prepare(rig) == "failed"
    log_before = page.locator("#prepare-log").text_content().splitlines()
    assert log_before, "the failed attempt left its terminal lines"

    # A frame that failed offers Try again, no way to restart from step 1 and not the next frame.
    assert page.locator(ANOTHER).is_hidden()
    assert page.locator(RETRY).is_visible()
    assert page.locator("#prepare-start-over").count() == 0
    assert page.locator("#prepare-type").is_hidden() and page.locator("#prepare-release").is_hidden()

    page.unroute("**/fleet/prepare/commit")
    fp.reconnect_cable(page)
    page.click(RETRY)
    assert fp.wait_state(page, "ready") == "ready"
    assert page.locator("#prepare-alert").is_hidden()
    assert page.locator("#prepare-alert").text_content() == ""
    assert len(page.locator("#prepare-log").text_content().splitlines()) < len(log_before), (
        "the failed attempt's terminal lines are gone")
    assert fp.click_prepare(rig) == "done"

    first, second = fp.random_log(page)
    assert first != second, "the retry made a new secret"
    assert fp.chip_secret_items(page)[0].value == second
    rows = fp.pending_rows(rig.server.state_dir, fp.CHIP_MAC)
    assert [row["secret_sha256"] for row in rows] == [fp.sha256_hex(second.encode("ascii"))]
    assert fp.count_in_trace(page, COMMIT) == 2, "the failed attempt reached no server row"


def test_back_to_step_two_is_in_french_too(start):
    rig = start()
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": "fr", "url": rig.server.base_url()}])
    fp.open_page(rig)
    _prepare_one(rig)
    another = rig.page.locator(ANOTHER)
    assert another.is_visible() and another.inner_text() == "Préparer le cadre suivant"


def test_prepare_the_next_frame_is_only_offered_once_a_frame_was_registered(start):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    assert page.locator(ANOTHER).is_hidden()
    assert fp.choose_port(rig, "ready") == "ready"
    assert page.locator(ANOTHER).is_hidden()
    assert fp.click_prepare(rig) == "done"
    assert page.locator(ANOTHER).is_visible()


# ---- the address is read from each chip --------------------------------------------


def test_address_read_per_frame_is_the_second_chips_and_never_the_first(start):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    _prepare_one(rig)
    assert page.locator("#prepare-log").text_content().count(fp.CHIP_MAC) >= 1, (
        "control: the terminal names the chip that was read")

    _another(rig)
    assert fp.CHIP_MAC not in page.content()
    _next_chip(page, SECOND_MAC)
    assert fp.choose_port(rig, "ready") == "ready"

    assert page.locator("#prepare-address").inner_text() == SECOND_MAC
    assert fp.CHIP_MAC not in page.content(), "nothing of the first chip is left on the page"
    assert page.locator("#prepare-go").is_enabled()


def test_address_read_per_frame_a_registered_second_chip_is_refused_and_untouched(start):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    _prepare_one(rig)
    _another(rig)
    _next_chip(page, fx.MAC_OWNED)

    assert fp.choose_port(rig, "refused") == "refused"

    assert "already registered" in page.locator("#prepare-alert").inner_text()
    assert page.locator("#prepare-go").is_hidden()
    assert fp.chip_snapshot(page)["writes"] == [], "nothing was written to the second chip"
    assert fp.count_in_trace(page, COMMIT) == 1, "only the first frame was committed"
    assert fp.pending_rows(rig.server.state_dir, fx.MAC_OWNED) == []

    _next_chip(page, THIRD_MAC)
    assert fp.choose_port(rig, "ready") == "ready", "a good chip after a refusal is prepared"
    assert fp.click_prepare(rig) == "done"
    assert fp.pending_rows(rig.server.state_dir, THIRD_MAC)


# ---- nothing network-related is typed or written -------------------------------------


def test_no_network_inputs_the_page_has_only_its_three_selects(start):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    editable = "input:not([type=hidden]), textarea, select, [contenteditable]"
    assert page.locator(editable).evaluate_all("nodes => nodes.map(node => node.id)") == [
        "prepare-type", "prepare-release", "prepare-profile", "prepare-calibration-left",
        "prepare-calibration-top", "prepare-calibration-right", "prepare-calibration-bottom",
        "prepare-calibration-photo"]
    files = page.locator("input[type=file]")
    assert files.evaluate_all("nodes => nodes.map(node => node.getAttribute('name'))") == [None]
    hidden = page.locator("input[type=hidden]").evaluate_all(
        "nodes => nodes.map(node => node.name)")
    assert set(hidden) == {"csrf_token"}
    kinds = page.locator("main input").evaluate_all(
        "nodes => nodes.map(node => node.type + ' ' + node.autocomplete)")
    assert not any("password" in kind for kind in kinds)
    # The self-test names the Wi-Fi it checks, in its step, in its line of the no-script
    # notice and in the script's wording; nowhere else does the page speak of it.
    html = page.evaluate("""() => {
      const copy = document.documentElement.cloneNode(true);
      const mount = copy.querySelector("#prepare");
      mount.setAttribute("data-prepare", mount.getAttribute("data-prepare").replaceAll("Wi-Fi", ""));
      for (const node of copy.querySelectorAll('[data-prepare-step="selftest"], noscript')) {
        node.remove();
      }
      return copy.outerHTML;
    }""").lower()
    for word in ("ssid", "wifi", "wi-fi", "passphrase"):
        assert word not in html, word


def test_no_network_inputs_the_secret_partition_holds_its_five_items_for_every_chip(start):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    for mac in (fp.CHIP_MAC, SECOND_MAC):
        _next_chip(page, mac)
        _prepare_one(rig)
        items = fp.chip_secret_items(page)
        assert [(item.namespace, item.key) for item in items] == [
            ("skypane", "enrol_secret"), ("skypane", "api_base"), ("skypane", "claim"),
            ("skypane", "companion"), ("skypane", "selftest_req")], mac
        assert items[1].value == fp.API_BASE
        assert fp.CLAIM_TOKEN.match(items[2].value), mac
        assert items[3].value == "https://frame.example.test", mac
        assert items[4].value == "1", mac
        _another(rig)
