# SPDX-License-Identifier: AGPL-3.0-only
"""Browser rig for the frame-preparation flasher tests.

It installs the fake ESP32-S3 (`fake_esp32s3.js`, never served) as
`navigator.serial` before a page loads, records console output and
Content-Security-Policy violations, and wraps the page-side calls a test
makes: connect, write, verify, finish, read a region back, read the chip's
recorded activity, and inject a failure.

Region data is generated here and sent to the page as base64, so the bytes a
test compares against never come from the code under test.

The second half of the module is the rig for tests that drive the whole
Prepare page: a signed-in administrator's page on a server that holds one
published release, a simulated chip, a recorder of every request and serial
operation, and readers for what ended up on the chip and in fleet.db.
"""
import base64
import collections
import datetime
import hashlib
import json
import os
import re

from playwright import sync_api
from server import frame_window, hardware

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE_CHIP_PATH = os.path.join(HERE, "fake_esp32s3.js")
FLASHER_MODULE = "/static/frame-prep/flasher.js"
ESPTOOL_MODULE = "/static/vendor/esptool-js/bundle.js"

# A recognisable marker planted in region data; it must never appear in any
# console message or terminal line.
CANARY = b"CANARY!!"
# Marker offsets with different alignments so at least one copy lies wholly on
# one line of the library's hex dump, which is what the control test searches.
CANARY_OFFSETS = (1024, 2051, 3077, 4104)

_VIOLATION_LISTENER = """
window.__cspViolations = [];
document.addEventListener("securitypolicyviolation", (event) => {
  window.__cspViolations.push(event.violatedDirective + " " + event.blockedURI);
});
"""

_CONNECT_JS = """async () => {
  const flasher = await import(%(flasher)s);
  window.__flasher = flasher;
  window.__lines = [];
  const port = await navigator.serial.requestPort();
  return await flasher.connect(port, { onLine: (text) => window.__lines.push(text) });
}"""

_LOAD_REGIONS_JS = """(regions) => {
  window.__regions = regions.map((region) => ({
    name: region.name,
    address: region.address,
    data: Uint8Array.from(atob(region.data), (c) => c.charCodeAt(0)),
  }));
}"""

# Runs `body` (an async function expression) against a deadline, so a hung
# call is reported as a failure rather than hanging the test.
_BOUNDED_JS = """async (timeoutMs) => {
  const started = performance.now();
  const work = (%(body)s)();
  const timer = new Promise((resolve) => setTimeout(() => resolve({ timedOut: true }), timeoutMs));
  try {
    const result = await Promise.race([work.then((value) => ({ value })), timer]);
    return { ...result, elapsedMs: performance.now() - started };
  } catch (error) {
    return { error: String(error), elapsedMs: performance.now() - started };
  }
}"""


# Remembers every 32-byte random request the page makes, as hex. The secret of
# an attempt is such a request, so a test can name the secret of an attempt
# that never reached the chip.
_RANDOM_SPY = """
(() => {
  window.__randomLog = [];
  const original = crypto.getRandomValues.bind(crypto);
  crypto.getRandomValues = (array) => {
    const result = original(array);
    if (array instanceof Uint8Array && array.length === 32) {
      window.__randomLog.push(Array.from(array, (b) => b.toString(16).padStart(2, "0")).join(""));
    }
    return result;
  };
})();
"""


def deterministic_bytes(label, length):
    """`length` pseudo-random bytes derived from `label`; incompressible, so a
    marker inside them stays byte-for-byte visible in a compressed stream."""
    out = bytearray()
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(("%s-%d" % (label, counter)).encode("ascii")).digest()
        counter += 1
    return bytes(out[:length])


def plant_canary(data):
    out = bytearray(data)
    for offset in CANARY_OFFSETS:
        out[offset:offset + len(CANARY)] = CANARY
    return bytes(out)


def sample_regions():
    """Five regions shaped like a frame image set: a block of random bytes, a
    short table, a region of erased (0xFF) bytes, a marker-bearing region and
    one larger than a single transfer block. Sizes are multiples of 4, the
    unit the library pads writes to."""
    table = (b"\xaa\x50\x01\x02" + b"table--") * 128
    return [
        {"name": "boot", "address": 0x0, "data": deterministic_bytes("boot", 5000)},
        {"name": "table", "address": 0x8000, "data": table[:3072].ljust(3072, b"\x00")},
        {"name": "otadata", "address": 0xF000, "data": b"\xff" * 8192},
        {"name": "secret", "address": 0x13000,
         "data": plant_canary(deterministic_bytes("secret", 12288))},
        {"name": "app", "address": 0x20000, "data": deterministic_bytes("app", 40000)},
    ]


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def md5_hex(data):
    """The digest the chip's own flash check answers with, from the host's hashlib."""
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


class PageWatch:
    """Console messages, page errors and Content-Security-Policy violations
    of one page."""

    def __init__(self, page):
        self.page = page
        self.console = []
        self.page_errors = []
        page.on("console", lambda message: self.console.append(
            (message.type, message.text)))
        page.on("pageerror", lambda error: self.page_errors.append(str(error)))

    def console_text(self):
        return "\n".join(text for _kind, text in self.console)

    def violations(self):
        return self.page.evaluate("() => window.__cspViolations || []")

    def csp_console_errors(self):
        return [text for kind, text in self.console
                if kind == "error" and "Content Security Policy" in text]


def install(target, **chip_options):
    """Install the fake chip and the violation listener into every page the
    browser context (or the one page) `target` loads from now on."""
    with open(FAKE_CHIP_PATH, encoding="utf-8") as handle:
        script = handle.read()
    options = "window.__fakeChipOptions = %s;\n" % json.dumps(chip_options)
    target.add_init_script(script=options + script)
    target.add_init_script(script=_VIOLATION_LISTENER)
    target.add_init_script(script=_RANDOM_SPY)


def open_login_page(page, server):
    """Open the companion's public login page, the page whose default policy
    pair is under test, and return the response."""
    response = page.goto(server.url("/login"))
    page.wait_for_load_state("load")
    return response


def connect(page):
    """Import the served flasher module, request the fake port and connect.
    Returns {"chip": ..., "mac": ...}."""
    return page.evaluate(_CONNECT_JS % {"flasher": json.dumps(FLASHER_MODULE)})


def load_regions(page, regions):
    page.evaluate(_LOAD_REGIONS_JS, [
        {"name": r["name"], "address": r["address"],
         "data": base64.b64encode(r["data"]).decode("ascii")}
        for r in regions])


def bounded(page, body, timeout_ms=20000):
    """Run the async function expression `body` in the page with a deadline.
    Returns {"value": ...}, {"error": ...} or {"timedOut": True}, plus
    "elapsedMs"."""
    return page.evaluate(_BOUNDED_JS % {"body": body}, timeout_ms)


def write_regions(page, timeout_ms=20000):
    return bounded(
        page, "async () => { await window.__flasher.writeRegions(window.__regions); return true; }",
        timeout_ms)


def verify_regions(page, timeout_ms=20000):
    return bounded(
        page, "async () => window.__flasher.verifyRegions(window.__regions)", timeout_ms)


def finish(page, timeout_ms=20000):
    return bounded(page, "async () => { await window.__flasher.finish(); return true; }", timeout_ms)


def terminal_lines(page):
    return page.evaluate("() => window.__lines || []")


def chip_snapshot(page):
    return page.evaluate("() => window.__fakeChip.snapshot()")


def read_flash(page, address, length):
    encoded = page.evaluate(
        "([address, length]) => window.__fakeChip.readFlashBase64(address, length)",
        [address, length])
    return base64.b64decode(encoded)


def drop_link_after(page, payload_bytes):
    page.evaluate("(n) => window.__fakeChip.dropLinkAfter(n)", payload_bytes)


def drop_link_during(page, address, payload_bytes=0):
    """Drop the link once more than `payload_bytes` of the write that starts
    at `address` have arrived."""
    page.evaluate("([a, n]) => window.__fakeChip.dropLinkDuring(a, n)", [address, payload_bytes])


def drop_link_at_verify(page, count):
    """Drop the link when the `count`-th flash digest command (1-based, over
    the whole session) arrives."""
    page.evaluate("(n) => window.__fakeChip.dropLinkAtVerify(n)", count)


def fail_verify_command(page, times=1):
    """Answer the next `times` flash digest commands with the stub's failure status."""
    page.evaluate("(n) => window.__fakeChip.failVerifyCommand(n)", times)


def pause_write(page, address, after_bytes=0):
    """Withhold the reply to the first write block at `address` once more than
    `after_bytes` of its payload have arrived; resume_write sends it."""
    page.evaluate("([a, n]) => window.__fakeChip.pauseWrite(a, n)", [address, after_bytes])


def resume_write(page):
    page.evaluate("() => window.__fakeChip.resumeWrite()")


def hold_erase(page, address):
    """Withhold the reply to the begin command of the region at `address`,
    the interval in which the library erases it; release_erase sends it."""
    page.evaluate("(a) => window.__fakeChip.holdErase(a)", address)


def release_erase(page):
    page.evaluate("() => window.__fakeChip.releaseErase()")


def wait_for_chip_event(page, event_type, timeout=10000):
    """Wait until the chip's recorded events include `event_type` (for example
    "paused" or "erase-held"), so a test reads the page at a state it named."""
    page.wait_for_function(
        "(type) => window.__fakeChip.snapshot().events.some((e) => e.type === type)",
        arg=event_type, timeout=timeout)


def reconnect_cable(page):
    """The cable is plugged in again: the link works, the flash is unchanged."""
    page.evaluate("() => window.__fakeChip.reconnect()")


def prefill(page, address, data):
    page.evaluate(
        "([a, b]) => window.__fakeChip.prefill(a, b)",
        [address, base64.b64encode(data).decode("ascii")])


def flip_digest(page, address, times=1):
    """Make the next `times` digests of the range starting at `address` differ
    from the flash's real digest; the stored bytes stay as written."""
    page.evaluate("([a, t]) => window.__fakeChip.flipDigest(a, t)", [address, times])


def reconfigure_chip(page, **options):
    page.evaluate("(o) => window.__fakeChip.configure(o)", options)


# ---- the console of a restarted chip ----------------------------------------

# Where on the script's timeline (milliseconds after the restart) the page's
# clock stands when a console test takes over: the reader starts here.
CONSOLE_START_MS = 1000

_LISTEN_JS = """async (options) => {
  const view = { texts: [], states: [], failed: null, listener: null, startedAt: Date.now() };
  window.__console = view;
  const { throwingText, ...rest } = options;
  try {
    view.listener = await window.__flasher.listen({
      ...rest,
      onText: (text) => {
        view.texts.push(text);
        if (throwingText) throw new Error("the display handler failed");
      },
      onState: (state) => view.states.push([state, Date.now()]),
    });
  } catch (error) {
    view.failed = String(error);
  }
}"""

_SETTLE_JS = """async () => {
  for (let turn = 0; turn < 50; turn += 1) await Promise.resolve();
}"""


def _script_fields(gap_ms=0, entries=(), lost_at_ms=None, back_at_ms=None,
                   chunk_bytes=0, replace_port=False, repeat=None, open_delay_ms=0):
    return {
        "gapMs": gap_ms, "entries": list(entries), "lostAtMs": lost_at_ms,
        "backAtMs": back_at_ms, "chunkBytes": chunk_bytes,
        "replacePort": replace_port, "repeat": repeat, "openDelayMs": open_delay_ms}


def play_console(page, gap_ms=0, entries=(), lost_at_ms=None, back_at_ms=None,
                 chunk_bytes=0, replace_port=False, repeat=None, open_delay_ms=0):
    """Arm the fake chip's console for its next restart into the application.
    `entries` are {"atMs", "text"} or {"atMs", "bytes": [...]} in milliseconds
    after that restart; during `gap_ms` the port cannot be opened; between
    `lost_at_ms` and `back_at_ms` (None: never) the device is absent; with
    `replace_port` the port object held before the loss never opens again and
    a new object is listed once the device is back; `repeat` is {"fromMs",
    "everyMs", "text"} for a line that repeats without end; an open takes
    `open_delay_ms` to settle."""
    page.evaluate("(script) => window.__fakeChip.playConsole(script)", _script_fields(
        gap_ms=gap_ms, entries=entries, lost_at_ms=lost_at_ms, back_at_ms=back_at_ms,
        chunk_bytes=chunk_bytes, replace_port=replace_port, repeat=repeat,
        open_delay_ms=open_delay_ms))


def queue_console(page, **script):
    """Another console script, for the next restart into the application after
    the one armed by play_console (same fields as play_console)."""
    page.evaluate("(script) => window.__fakeChip.queueConsole(script)", _script_fields(**script))


def swap_address(page, mac):
    """Another board on the cable: the chip reports `mac` from now on, and the
    flash, the port and every record stay as they are."""
    page.evaluate("(mac) => window.__fakeChip.swapAddress(mac)", mac)


def choose_from(page, mode):
    """What the port chooser offers: "primary" (always the one port, the
    default), "listed" (what is plugged in now; a cancelled chooser when
    nothing is) or "never" (the dialog stays open and never answers)."""
    page.evaluate("(mode) => window.__fakeChip.chooseFrom(mode)", mode)


def stall_open(page, on=True):
    """The first port object's open() never settles, as a port that vanished
    with the board's sleep can behave."""
    page.evaluate("(on) => window.__fakeChip.stallOpen(on)", on)


def add_lookalike_port(page):
    """List a second granted port with the same vendor and product."""
    page.evaluate("() => window.__fakeChip.addLookalike()")


def console_snapshot(page):
    """{"runResetAt", "delivered", "events"}: the events are the opens,
    refusals, closes, signal changes and device losses since the restart, each
    with the port's number and the milliseconds after the restart."""
    return chip_snapshot(page)["console"]


def console_events(page, kind=None):
    events = console_snapshot(page)["events"]
    return [event for event in events if kind is None or event["type"] == kind]


def restart_to_console(page, offset_ms=CONSOLE_START_MS):
    """Connect the real library, restart the chip into its application and
    pause the page's clock `offset_ms` after that restart, so the console
    script's timeline is exactly known. The caller armed the script first and
    installed the fake clock before the page loaded."""
    connect(page)
    finish(page)
    started = console_snapshot(page)["runResetAt"]
    when = datetime.datetime.fromtimestamp(
        (started + offset_ms) / 1000, tz=datetime.timezone.utc)
    page.clock.pause_at(when)


def start_listening(page, **options):
    """Call the flasher's console reader; returns nothing, read the outcome
    with console_view."""
    page.evaluate(_LISTEN_JS, options)


def advance(page, milliseconds):
    """Move the page's clock and let what that woke up finish."""
    page.clock.run_for(milliseconds)
    page.evaluate(_SETTLE_JS)


def console_view(page):
    """{"texts", "states", "failed", "startedAt"} of the reader started last;
    each state is [name, clock time in milliseconds]."""
    return page.evaluate(
        "() => { const v = window.__console; return { texts: v.texts, states: v.states,"
        " failed: v.failed, startedAt: v.startedAt }; }")


def stop_listening(page):
    page.evaluate("() => window.__console.listener.stop()")


# ---- the whole page ---------------------------------------------------------

LIVE_TYPE = hardware.LEGACY_KEY
RELEASE_TAG = "fw-v1.2.2"
CHIP_MAC = "02:aa:bb:cc:dd:01"
API_BASE = "https://devices.example.test"
SECRET_ADDRESS = 0x13000
SECRET_SIZE = 0x3000
NVS_ADDRESS = 0x9000
NVS_SIZE = 0x6000
APP_ADDRESS = 0x20000
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CLAIM_TOKEN = re.compile(r"^[A-Z2-7]{26}$")
RESET_SIGNAL = 'signal {"requestToSend":false}'

# Records, in order, every request the page script makes through fetch and
# every operation done to the serial port.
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
    window.__trace.push("requestPort");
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

Rig = collections.namedtuple("Rig", "server page watch requests files context")


def seed_state(state_dir, scratch):
    """Seed the state directory of a server with a fleet and one published
    release with its frame set; return the exact bytes the console serves."""
    import fleet_console_support as fx
    import skypane_frame_set as built

    fx.seed_fleet(state_dir)
    return built.publish_with_frame_set(state_dir, RELEASE_TAG, LIVE_TYPE, scratch / "scratch")


def new_rig_factory(new_context, server, scratch, files=None):
    """A factory `make(mac=CHIP_MAC, **chip_options)` -> Rig: a signed-in
    administrator's page on `server`, which holds one published release with
    its frame set and a seeded fleet, and a simulated chip reporting `mac`.
    The server's device address is set to API_BASE.

    An in-process server is configured and seeded here. A subprocess server
    reads its environment at start, so its owner starts it with
    `{console_prepare.DEVICE_BASE_URL_ENV: API_BASE}` and `seed_state`, and
    passes the bytes `seed_state` returned as `files`."""
    import fleet_console_support as fx
    from companion.console import prepare as console_prepare

    if files is None:
        server.apply_env({console_prepare.DEVICE_BASE_URL_ENV: API_BASE})
        files = seed_state(server.state_dir, scratch)

    def make(mac=CHIP_MAC, **chip_options):
        context = new_context(viewport={"width": 1280, "height": 900})
        install(context, mac=mac, **chip_options)
        context.add_init_script(script=_TRACE_JS)
        name, value = fx.admin_cookie(server.state_dir).split("=", 1)
        context.add_cookies([{
            "name": name, "value": value, "url": server.base_url(),
            "httpOnly": True, "sameSite": "Strict"}])
        page = context.new_page()
        watch = PageWatch(page)
        requests = []
        page.on("request", lambda request: requests.append(request))
        return Rig(server, page, watch, requests, files, context)

    return make


def wait_registered(page, *states, timeout=60000):
    """Wait for the page to reach one of `states` and return the one it
    reached. A timeout is reported with what the page was showing, so a slow
    runner and a page that is stuck can be told apart. A frame that is
    registered is then at step 4, listening to the frame: the finished panel
    appears when that step ends."""
    try:
        page.wait_for_function(_STATE_JS, arg=list(states), timeout=timeout)
    except sync_api.TimeoutError as error:
        shown = page.evaluate(
            "() => { const m = document.getElementById('prepare'); const a = "
            "document.getElementById('prepare-alert'); return m ? [m.dataset.state, "
            "m.dataset.step || '', a ? a.textContent : ''] : null; }")
        raise AssertionError(
            "the page did not reach %s within %d ms; it shows %r" % (states, timeout, shown)
        ) from error
    return page.locator("#prepare").get_attribute("data-state")


def settle_calibration(page, timeout=60000):
    """Leave the calibration step with Skip, when the frame's type takes a window, so the
    finished panel is shown. A type that draws on the whole screen settles the step by
    itself, so for it the panel is simply waited for."""
    chosen = page.evaluate("() => document.getElementById('prepare-type').value")
    profile = hardware.REGISTRY.get(chosen)
    if profile is not None and frame_window.takes_window(profile):
        skip = page.locator("#prepare-calibration-skip")
        skip.wait_for(state="visible", timeout=timeout)
        skip.click()
    page.locator("#prepare-done").wait_for(state="visible", timeout=timeout)


def settle_selftest(page, timeout=60000):
    """Leave step 4 with Skip, when it is still open, then the calibration step after it,
    so the finished panel is shown. For a test that is not about the self-test or the
    calibration: it needs the registered frame, its label and the panel, whatever the
    frame prints."""
    skip = page.locator("#prepare-selftest-skip")
    if skip.is_visible():
        skip.click()
    settle_calibration(page, timeout)


def wait_state(page, *states, timeout=60000):
    """Like wait_registered, and a registered frame ("done") has its step 4 and its
    calibration step skipped so that the finished panel is there to read."""
    reached = wait_registered(page, *states, timeout=timeout)
    if reached == "done":
        settle_selftest(page, timeout)
    return reached


# The profile the Prepare flows choose in step 1 unless a test picks its own.
TEST_PROFILE = "plane"


def choose_profile(page, profile=TEST_PROFILE):
    """On the Prepare page, choose `profile` in step 1 while none is chosen;
    the reset page has no profile and is left as it is."""
    select = page.locator("#prepare-profile")
    if select.count() and select.input_value() == "":
        select.select_option(profile)


def press_continue(page, profile=TEST_PROFILE):
    """Leave step 1 for step 2 (choosing `profile` first on the Prepare page)
    and wait for the port control to be shown."""
    choose_profile(page, profile)
    page.click("#prepare-continue")
    page.locator("#prepare-connect").wait_for(state="visible")


def next_frame(page, profile=TEST_PROFILE):
    """Press Prepare the next frame and come back to step 2: on the Prepare
    page step 1 opens again and wants a profile, on the reset page step 2
    opens at once."""
    page.click("#prepare-another")
    wait_registered(page, "idle")
    if page.locator("#prepare-continue").is_visible():
        press_continue(page, profile)


def open_page(rig, *states, proceed=True):
    """Open the Prepare page and wait for one of `states` (default: idle).
    The page then shows step 1; with `proceed` (the default) Continue is
    pressed when the release has loaded, so the page is at step 2."""
    response = rig.page.goto(rig.server.url("/fleet/prepare"))
    reached = wait_state(rig.page, *(states or ("idle",)))
    if proceed and reached == "idle":
        press_continue(rig.page)
    return response


def choose_port(rig, *states):
    """Ask for the USB port with the control the page offers: Connect the
    frame at step 2, or Try again once a frame was refused or failed at
    step 3 (step 2 is then collapsed)."""
    page = rig.page
    page.click("#prepare-connect" if page.locator("#prepare-connect").is_visible()
               else "#prepare-retry")
    return wait_state(page, *states)


def click_prepare(rig):
    rig.page.click("#prepare-go")
    return wait_state(rig.page, "done", "failed")


def click_prepare_registered(rig):
    """Press Prepare and wait until the frame is registered or the flow failed,
    leaving step 4 as it is."""
    rig.page.click("#prepare-go")
    return wait_registered(rig.page, "done", "failed")


def trace(page):
    return page.evaluate("() => window.__trace")


def random_log(page):
    return page.evaluate("() => window.__randomLog")


def count_in_trace(page, entry):
    return trace(page).count(entry)


def run_resets(page):
    """How many times the chip was restarted into its application."""
    return sum(1 for reset in chip_snapshot(page)["resets"] if reset["kind"] == "run")


def closes(page):
    return count_in_trace(page, "close")


def port_is_closed(page):
    return page.evaluate(
        "async () => (await navigator.serial.requestPort()).readable === null")


def chip_secret_items(page):
    import nvs_decode
    return nvs_decode.decode(read_flash(page, SECRET_ADDRESS, SECRET_SIZE))


def chip_claim(page):
    """The claim token on the chip's flash, or None when none was written."""
    for item in chip_secret_items(page):
        if item.key == "claim":
            return item.value
    return None


def _rows(state_dir, table, mac):
    from server import fleet_db
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM %s WHERE mac = ?" % table, (mac,))]
    finally:
        conn.close()


def prepared_records(state_dir):
    """The preparation records of the frames whose label the fleet database
    still resolves, in no particular order."""
    from server import fleet_db, fleet_ops
    conn = fleet_db.connect_readonly(state_dir)
    try:
        prefix = fleet_ops.LABEL_META_PREFIX
        keys = [row["key"] for row in conn.execute(
            "SELECT key FROM meta WHERE substr(key, 1, ?) = ?", (len(prefix), prefix))]
        found = (fleet_ops.prepared_record(conn, key[len(prefix):]) for key in keys)
        return [record for record in found if record is not None]
    finally:
        conn.close()


def pending_rows(state_dir, mac):
    return _rows(state_dir, "pending_devices", mac)


def device_rows(state_dir, mac):
    return _rows(state_dir, "devices", mac)


def route_manifest(page, change):
    """Serve the manifest of the page with `change(manifest)` applied."""
    def handler(route):
        response = route.fetch()
        manifest = json.loads(response.body())
        change(manifest)
        route.fulfill(response=response, body=json.dumps(manifest),
                      content_type="application/json")
    page.route("**/fleet/prepare/manifest*", handler)


def route_file(page, sha256, data, status=200):
    """Serve `data` (or a failure `status`) in place of the file whose
    published hash is `sha256`."""
    def handler(route):
        route.fulfill(status=status, body=data, content_type="application/octet-stream")
    page.route("**/fleet/prepare/files/%s.bin" % sha256, handler)
