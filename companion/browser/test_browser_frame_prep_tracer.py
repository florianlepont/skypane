# SPDX-License-Identifier: AGPL-3.0-only
"""The Prepare a frame page end to end in a real Chromium: the real esptool-js
library, the page's own modules and the companion's real routes, against a
simulated ESP32-S3 standing in for the USB port.

The claims pinned here: nothing is written before the administrator clicks
Prepare this frame; a chip the server refuses is reset and left alone; the
secret that ends up on the chip is the one whose SHA-256 the server stored,
and it appears in no request, console line or page state; a frame is
registered only after the chip's MD5 of every region equalled the written
bytes. What stays unproven without hardware is Chrome's own Web Serial
behaviour on the owner's machine.
"""
import collections
import hashlib
import json
import re
import urllib.parse

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
import nvs_decode
import skypane_frame_set as built
from companion import page_policy
from companion.console import prepare as console_prepare
from server import fleet_db, hardware
from server.firmware import frame_set

pytestmark = pytest.mark.browser

LIVE = hardware.LEGACY_KEY
TAG = "fw-v1.2.2"
CHIP_MAC = "02:aa:bb:cc:dd:01"
API_BASE = "https://devices.example.test"
SECRET_ADDRESS = 0x13000
SECRET_SIZE = 0x3000
NVS_ADDRESS = 0x9000
NVS_SIZE = 0x6000
APP_ADDRESS = 0x20000
HEX64 = re.compile(r"^[0-9a-f]{64}$")

# Wraps the browser calls that matter to the order of events: every request
# the page script makes through fetch, and what is done to the serial port.
_TRACE_JS = """
(() => {
  window.__trace = [];
  const originalFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const method = (init && init.method) || "GET";
    window.__trace.push("fetch " + method + " " + new URL(input, location.href).pathname);
    return originalFetch(input, init);
  };
  const serial = navigator.serial;
  const requestPort = serial.requestPort;
  let wrapped = false;
  serial.requestPort = async () => {
    const port = await requestPort.call(serial);
    if (!wrapped) {
      wrapped = true;
      const setSignals = port.setSignals.bind(port);
      port.setSignals = (change) => {
        window.__trace.push("signal " + JSON.stringify(change));
        return setSignals(change);
      };
      const close = port.close.bind(port);
      port.close = () => {
        window.__trace.push("close");
        return close();
      };
    }
    return port;
  };
})();
"""

_STATE_JS = "(states) => states.includes(document.getElementById('prepare').dataset.state)"
_RESET_SIGNAL = 'signal {"requestToSend":false}'

Rig = collections.namedtuple("Rig", "server page watch requests files")


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    """A factory: start(mac) -> Rig, a signed-in administrator's page on a
    server that holds one published release with its frame set and a
    seeded fleet, and a simulated chip reporting `mac`."""
    server = app_server_in_process
    server.apply_env({console_prepare.DEVICE_BASE_URL_ENV: API_BASE})
    fx.seed_fleet(server.state_dir)
    files = built.publish_with_frame_set(server.state_dir, TAG, LIVE, tmp_path / "scratch")

    def make(mac=CHIP_MAC):
        context = new_context(viewport={"width": 1280, "height": 900})
        fp.install(context, mac=mac)
        context.add_init_script(script=_TRACE_JS)
        name, value = fx.admin_cookie(server.state_dir).split("=", 1)
        context.add_cookies([{
            "name": name, "value": value, "url": server.base_url(),
            "httpOnly": True, "sameSite": "Strict"}])
        page = context.new_page()
        watch = fp.PageWatch(page)
        requests = []
        page.on("request", lambda request: requests.append(request))
        return Rig(server, page, watch, requests, files)

    return make


def _wait(page, *states, timeout=30000):
    page.wait_for_function(_STATE_JS, arg=list(states), timeout=timeout)
    reached = page.locator("#prepare").get_attribute("data-state")
    if reached == "done":
        fp.settle_selftest(page, timeout)
    return reached


def _open(rig):
    """Open the page, wait for the release to load, press Continue (step 2)."""
    response = rig.page.goto(rig.server.url("/fleet/prepare"))
    assert _wait(rig.page, "idle") == "idle"
    fp.press_continue(rig.page)
    return response


def _choose_port(rig, *states):
    """Ask for the USB port with Connect the frame, or with Try again once a
    frame was refused or failed at step 3; after a finished frame the next one
    is started first."""
    page = rig.page
    if page.locator("#prepare-another").is_visible():
        page.click("#prepare-another")
    page.click("#prepare-connect" if page.locator("#prepare-connect").is_visible()
               else "#prepare-retry")
    return _wait(page, *states)


def _prepare(rig):
    rig.page.click("#prepare-go")
    return _wait(rig.page, "done", "failed")


def _trace(page):
    return page.evaluate("() => window.__trace")


def _chip_region(page, address, size):
    return fp.read_flash(page, address, size)


def _chip_items(page):
    return nvs_decode.decode(_chip_region(page, SECRET_ADDRESS, SECRET_SIZE))


def _pending_rows(state_dir, mac):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM pending_devices WHERE mac = ?", (mac,))]
    finally:
        conn.close()


def _device_rows(state_dir, mac):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM devices WHERE mac = ?", (mac,))]
    finally:
        conn.close()


def _port_is_closed(page):
    return page.evaluate(
        "async () => (await navigator.serial.requestPort()).readable === null")


# ---- the whole path ---------------------------------------------------------


def test_new_frame_is_flashed_then_registered_with_the_hash_of_the_secret_on_the_chip(start):
    rig = start()
    _open(rig)
    page = rig.page
    # Junk in the main nvs region proves it is erased, not merely left alone.
    page.evaluate("(n) => window.__fakeChip.prefill(%d, new Uint8Array(n).fill(0x5a))" % NVS_ADDRESS,
                  NVS_SIZE)

    assert _choose_port(rig, "ready") == "ready"
    assert page.locator("#prepare-address").inner_text() == CHIP_MAC
    assert page.locator("#prepare-go").is_enabled()
    assert fp.chip_snapshot(page)["writes"] == []

    assert _prepare(rig) == "done"

    manifest = frame_set.manifest(rig.server.state_dir, LIVE, TAG)
    snapshot = fp.chip_snapshot(page)
    offsets = {address for address, _length in snapshot["writes"]}
    assert offsets == {f["offset"] for f in manifest["files"]} | {NVS_ADDRESS, SECRET_ADDRESS}
    for name, data in rig.files.items():
        entry = next(f for f in manifest["files"] if f["name"] == name)
        assert _chip_region(page, entry["offset"], entry["size"]) == data, name
    assert _chip_region(page, NVS_ADDRESS, NVS_SIZE) == b"\xff" * NVS_SIZE
    assert manifest["regions"]["secret"] == {"offset": SECRET_ADDRESS, "size": SECRET_SIZE}
    assert manifest["regions"]["nvs"] == {"offset": NVS_ADDRESS, "size": NVS_SIZE}

    items = _chip_items(page)
    assert [(i.namespace, i.key) for i in items] == [
        ("skypane", "enrol_secret"), ("skypane", "api_base"), ("skypane", "claim"),
        ("skypane", "companion"), ("skypane", "selftest_req")]
    secret = items[0].value
    assert HEX64.match(secret)
    assert items[1].value == API_BASE
    # The request is the constant "1": it changes neither the secret the server
    # keeps a hash of nor the address the frame is registered with.
    assert items[3].value == "https://frame.example.test"
    assert items[4].value == "1"
    claim = items[2].value

    rows = _pending_rows(rig.server.state_dir, CHIP_MAC)
    assert len(rows) == 1
    assert rows[0]["secret_sha256"] == hashlib.sha256(secret.encode("ascii")).hexdigest()
    assert rows[0]["claim_sha256"] == hashlib.sha256(claim.encode("ascii")).hexdigest()
    assert rows[0]["hardware_type"] == LIVE
    commits = [t for t in _trace(page) if t == "fetch POST /fleet/prepare/commit"]
    assert len(commits) == 1
    assert "waiting for its first contact" in page.locator("#prepare-status").inner_text()
    assert rig.watch.page_errors == []


def test_no_trace_leak_the_secret_is_in_no_request_console_line_or_page_state(start, blocked_requests):
    rig = start()
    _open(rig)
    _choose_port(rig, "ready")
    assert _prepare(rig) == "done"
    page = rig.page
    secret = _chip_items(page)[0].value

    for request in rig.requests:
        assert secret not in request.url
        assert secret not in (request.post_data or "")
        assert secret not in json.dumps(request.all_headers())
    assert secret not in rig.watch.console_text()
    assert secret not in page.content()
    assert secret not in page.url
    state = page.evaluate("""() => JSON.stringify({
        local: Object.entries(localStorage), session: Object.entries(sessionStorage),
        history: history.state, name: window.name, cookie: document.cookie,
        log: document.getElementById('prepare-log').textContent})""")
    assert secret not in state
    assert blocked_requests == []


def test_single_origin_no_violation_under_the_default_policy(start):
    rig = start()
    response = _open(rig)
    _choose_port(rig, "ready")
    assert _prepare(rig) == "done"

    assert response.headers["content-security-policy"] == page_policy.CONTENT_SECURITY_POLICY
    assert response.headers["permissions-policy"] == page_policy.PREPARE_PERMISSIONS_POLICY
    origin = urllib.parse.urlsplit(rig.server.base_url()).netloc
    for request in rig.requests:
        assert urllib.parse.urlsplit(request.url).netloc in (origin, ""), request.url
    assert rig.watch.violations() == []
    assert rig.watch.csp_console_errors() == []
    assert rig.watch.page_errors == []


# ---- the failure paths ------------------------------------------------------


def test_no_write_before_prepare_click_and_no_address_is_typed(start):
    rig = start()
    _open(rig)
    page = rig.page
    # Before any chip is read the button cannot be pressed, and nothing is
    # typed: no address and no other field.
    assert page.locator("#prepare-go").is_disabled()
    typed = page.locator(
        "input:not([type=hidden]):not([id^=prepare-calibration-]), textarea")
    assert typed.evaluate_all("nodes => nodes.map(node => node.id)") == []

    assert _choose_port(rig, "ready") == "ready"
    assert page.locator("#prepare-address").inner_text() == CHIP_MAC
    assert page.locator("#prepare-go").is_enabled()
    assert fp.chip_snapshot(page)["writes"] == []
    assert page.locator("#prepare-connect").is_disabled() is False
    assert "fetch POST /fleet/prepare/commit" not in _trace(page)


_REFUSALS = (
    pytest.param(fx.MAC_OWNED, "already registered", id="registered"),
    pytest.param(fx.MAC_PENDING, "already waiting to be paired", id="pending"),
    pytest.param(fx.MAC_RETIRED, "was retired", id="retired"),
    pytest.param(fx.MAC_LIVE, "already registered", id="registered-first-frame"),
)


@pytest.mark.parametrize("mac, wording", _REFUSALS)
def test_refused_mac_resets_chip(start, mac, wording):
    rig = start(mac)
    before_devices = _device_rows(rig.server.state_dir, mac)
    before_pending = _pending_rows(rig.server.state_dir, mac)
    _open(rig)
    page = rig.page

    assert _choose_port(rig, "refused") == "refused"

    assert wording in page.locator("#prepare-alert").inner_text()
    assert page.locator("#prepare-alert").get_attribute("role") == "alert"
    assert page.locator("#prepare-go").is_disabled()
    assert page.locator("#prepare-address-row").is_hidden()
    assert fp.chip_snapshot(page)["writes"] == []
    trace = _trace(page)
    checked = trace.index("fetch POST /fleet/prepare/check")
    assert _RESET_SIGNAL in trace[checked + 1:], "the chip was told to restart after the check"
    assert "close" in trace[checked + 1:]
    assert _port_is_closed(page)
    assert "fetch POST /fleet/prepare/commit" not in trace
    assert _device_rows(rig.server.state_dir, mac) == before_devices
    assert _pending_rows(rig.server.state_dir, mac) == before_pending


def test_bad_digest_registers_nothing(start):
    rig = start()
    _open(rig)
    page = rig.page
    assert _choose_port(rig, "ready") == "ready"
    # A chip digest that differs on every attempt, including the retries.
    fp.flip_digest(page, APP_ADDRESS, 3)

    assert _prepare(rig) == "failed"

    assert page.locator("#prepare").get_attribute("data-step") == "verify"
    alert = page.locator("#prepare-alert")
    assert alert.is_visible()
    assert "(app)" in alert.inner_text()
    assert "fetch POST /fleet/prepare/commit" not in _trace(page)
    assert _pending_rows(rig.server.state_dir, CHIP_MAC) == []
    assert _device_rows(rig.server.state_dir, CHIP_MAC) == []
    assert _port_is_closed(page)
    # The page lets the administrator try again with a fresh secret.
    assert page.locator("#prepare-go").is_disabled()
    assert page.locator("#prepare-connect").is_enabled()


def test_a_lost_cable_during_the_write_registers_nothing(start):
    rig = start()
    _open(rig)
    page = rig.page
    assert _choose_port(rig, "ready") == "ready"
    fp.drop_link_after(page, 200)

    assert _prepare(rig) == "failed"

    assert page.locator("#prepare").get_attribute("data-step") == "write"
    assert "fetch POST /fleet/prepare/commit" not in _trace(page)
    assert _pending_rows(rig.server.state_dir, CHIP_MAC) == []


def test_an_unset_device_address_blocks_the_frame_and_resets_the_chip(start):
    rig = start()
    _open(rig)
    # The setting is removed after the page loaded: the server still refuses.
    rig.server.apply_env({console_prepare.DEVICE_BASE_URL_ENV: None})

    assert _choose_port(rig, "refused") == "refused"

    assert "address that frames call is not set" in rig.page.locator("#prepare-alert").inner_text()
    assert rig.page.locator("#prepare-go").is_disabled()
    assert fp.chip_snapshot(rig.page)["writes"] == []
    assert _RESET_SIGNAL in _trace(rig.page)
    assert _pending_rows(rig.server.state_dir, CHIP_MAC) == []


def test_a_second_frame_in_a_row_gets_its_own_secret(start):
    rig = start()
    _open(rig)
    page = rig.page
    _choose_port(rig, "ready")
    assert _prepare(rig) == "done"
    first = _chip_items(page)[0].value

    page.evaluate("() => window.__fakeChip.configure({mac: '02:aa:bb:cc:dd:02'})")
    assert _choose_port(rig, "ready") == "ready"
    assert page.locator("#prepare-address").inner_text() == "02:aa:bb:cc:dd:02"
    assert _prepare(rig) == "done"

    second = _chip_items(page)[0].value
    assert first != second
    stored = {
        mac: _pending_rows(rig.server.state_dir, mac)[0]["secret_sha256"]
        for mac in (CHIP_MAC, "02:aa:bb:cc:dd:02")}
    assert stored[CHIP_MAC] == hashlib.sha256(first.encode("ascii")).hexdigest()
    assert stored["02:aa:bb:cc:dd:02"] == hashlib.sha256(second.encode("ascii")).hexdigest()
