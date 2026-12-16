# SPDX-License-Identifier: AGPL-3.0-only
"""What the Prepare page does when the write or its verification goes wrong, in
a real Chromium with the real esptool-js against the simulated ESP32-S3.

The claims pinned here: a region whose chip-side MD5 differs from the written
bytes is retried (at most twice) and a persistent difference fails naming the
region; the verification asks the chip for digests and reads no flash back over
the link; a library error met in the write or the verification is named in the
technical details; a link that drops, in the write or in the verification, ends
in a failed state that registers nothing and
leaves a retry that starts from a new secret; stale bytes in the regions the
plan covers are replaced and bytes outside the plan are left alone; every way
out of a preparation, success or failure, restarts the chip once and closes
the port once; and neither the console nor the page's technical details ever
carry the secret or a dump of what was written. What stays unproven without
hardware is how a real USB link fails and how a real chip resets.
"""
import hashlib
import re
import time

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
import nvs_decode
from companion.console import prepare as console_prepare
from server import fleet_db, fleet_ops

pytestmark = pytest.mark.browser

# bootloader, partition table, ota data, app, nvs and secret.
_REGIONS = 6
COMMIT = "fetch POST /fleet/prepare/commit"
CHECK = "fetch POST /fleet/prepare/check"
APP_SLOT_JUNK = b"\x5a" * 0x4000
# Flash outside every region of the plan: the gap after the bootloader, the
# gap after the partition table, phy_init, nvs_keys and the second app slot.
OUTSIDE_THE_PLAN = (
    (0x2000, b"\xc3" * 0x100),
    (0x8C00, b"\xa5" * 0x400),
    (0x11000, b"\x3c" * 0x1000),
    (0x12000, b"\x96" * 0x1000),
    (0x270000, b"\x69" * 0x1000),
)
ESP32_C3_CHIP_ID = 5
BOUNDED_SECONDS = 30
# Two shapes of hex dump: bytes separated by spaces, and the library's own
# trace layout (groups of eight bytes followed by a bar and the text column).
_SPACED_HEX = re.compile(r"(?:\b[0-9a-f]{2}\b[ ,]+){8,}")
_TRACE_DUMP = re.compile(r"\b[0-9a-f]{16}\b[^\n]*\|")
_TRACE_PACKET = re.compile(r"TRACE [\d.]+ (?:Write|Read|Wrote|Received|command)")
# Lifecycle lines the library prints with tracing off: when it closes the port,
# and when the link is lost (the text names the failure, never a byte).
_LIFECYCLE_LINES = re.compile(
    r"TRACE [\d.]+ (?:Serial port done|readLoop exited"
    r"|Unrecoverable serial port error: The device has been lost\.)$")


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _ready(rig, **_ignored):
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    return rig.page


def _writes_at(page, address):
    return [item for item in fp.chip_snapshot(page)["writes"] if item[0] == address]


def _chip_secret(page):
    return fp.chip_secret_items(page)[0].value


def _assert_nothing_registered(rig, mac=fp.CHIP_MAC):
    assert fp.count_in_trace(rig.page, COMMIT) == 0
    assert fp.pending_rows(rig.server.state_dir, mac) == []
    assert fp.device_rows(rig.server.state_dir, mac) == []


def _assert_chip_released(page, restarts=1):
    assert fp.run_resets(page) == restarts, "the chip was restarted into its application"
    assert fp.closes(page) == restarts, "the port was closed"
    if page.locator("#prepare-selftest-skip").is_visible():
        # A registered frame is then listened to: the reader of step 4 holds
        # the port until that step is left.
        fp.settle_selftest(page)
        page.wait_for_function("async () => (await navigator.serial.requestPort()).readable === null")
    assert fp.port_is_closed(page)


# ---- transient and persistent mismatch --------------------------------------


@pytest.mark.parametrize("flips", (1, 2))
def test_transient_mismatch_is_retried_and_the_flow_commits_once(start, flips):
    rig = start()
    page = _ready(rig)
    fp.flip_digest(page, fp.APP_ADDRESS, flips)

    assert fp.click_prepare_registered(rig) == "done"

    manifest_files = {entry["name"]: entry for entry in _published(rig)["files"]}
    for name, data in rig.files.items():
        entry = manifest_files[name]
        assert fp.read_flash(page, entry["offset"], entry["size"]) == data, name
    # Only the region that differed is written again, once per retry.
    assert len(_writes_at(page, fp.APP_ADDRESS)) == 1 + flips
    snapshot = fp.chip_snapshot(page)
    assert snapshot["md5Commands"] == _REGIONS + flips, "one digest per region, one more per retry"
    assert snapshot["readCommands"] == 0
    for address in (fp.NVS_ADDRESS, fp.SECRET_ADDRESS, 0x0, 0x8000, 0xF000):
        assert len(_writes_at(page, address)) == 1, hex(address)
    assert fp.count_in_trace(page, COMMIT) == 1
    secret = _chip_secret(page)
    rows = fp.pending_rows(rig.server.state_dir, fp.CHIP_MAC)
    assert [row["secret_sha256"] for row in rows] == [
        hashlib.sha256(secret.encode("ascii")).hexdigest()]
    assert fp.read_flash(page, fp.NVS_ADDRESS, fp.NVS_SIZE) == b"\xff" * fp.NVS_SIZE
    _assert_chip_released(page)


def _published(rig):
    from server.firmware import frame_set
    return frame_set.manifest(rig.server.state_dir, fp.LIVE_TYPE, fp.RELEASE_TAG)


@pytest.mark.parametrize("region, address", (
    ("app", fp.APP_ADDRESS), ("secret", fp.SECRET_ADDRESS), ("nvs", fp.NVS_ADDRESS)))
def test_persistent_mismatch_fails_naming_the_region_and_registers_nothing(
        start, region, address):
    rig = start()
    page = _ready(rig)
    fp.flip_digest(page, address, 3)

    assert fp.click_prepare(rig) == "failed"

    assert page.locator("#prepare").get_attribute("data-step") == "verify"
    assert "(%s)" % region in page.locator("#prepare-alert").inner_text()
    assert len(_writes_at(page, address)) == 3, "one write and at most two retries"
    _assert_nothing_registered(rig)
    _assert_chip_released(page)
    assert page.locator("#prepare-go").is_disabled()
    assert page.locator("#prepare-connect").is_enabled()
    assert page.locator("#prepare-retry").is_visible()
    assert page.locator("#prepare-start-over").count() == 0


# ---- the chip's own digest, never a read of the flash -------------------------


def test_verification_asks_the_chip_for_digests_and_reads_no_flash_back(start):
    rig = start()
    page = _ready(rig)

    assert fp.click_prepare(rig) == "done"

    snapshot = fp.chip_snapshot(page)
    assert snapshot["readCommands"] == 0, "no flash byte is read back over the link"
    assert snapshot["md5Commands"] == _REGIONS, "one digest command per written region"


@pytest.mark.parametrize("region, address", (("app", fp.APP_ADDRESS), ("secret", fp.SECRET_ADDRESS)))
def test_a_digest_that_differs_in_the_flash_check_blocks_the_registration(start, region, address):
    rig = start()
    page = _ready(rig)
    fp.flip_digest(page, address, 3)

    assert fp.click_prepare(rig) == "failed"

    assert "(%s)" % region in page.locator("#prepare-alert").inner_text()
    assert fp.chip_snapshot(page)["readCommands"] == 0
    _assert_nothing_registered(rig)


def test_an_error_of_the_digest_command_is_named_in_the_details_for_support(start):
    rig = start()
    page = _ready(rig)
    fp.fail_verify_command(page, 1)

    assert fp.click_prepare(rig) == "failed"

    assert page.locator("#prepare").get_attribute("data-step") == "verify"
    details = page.locator("#prepare-log").text_content()
    assert "verify: Failed to calculate md5sum failed with status 1,5" in details
    assert details.rstrip().endswith("status 1,5"), "the cause is the last line"
    _assert_nothing_registered(rig)
    _assert_chip_released(page)
    _assert_no_secret_anywhere(rig, fp.random_log(page))


def test_an_error_of_the_write_is_named_in_the_details_for_support(start):
    rig = start()
    page = _ready(rig)
    fp.drop_link_during(page, fp.APP_ADDRESS, 0)

    assert fp.click_prepare(rig) == "failed"

    assert page.locator("#prepare").get_attribute("data-step") == "write"
    lines = page.locator("#prepare-log").text_content().splitlines()
    assert any(line.startswith("write: ") and len(line) > len("write: ") for line in lines), lines


# ---- a link that drops ------------------------------------------------------


def test_link_drop_during_the_app_write_fails_in_time_and_the_retry_uses_a_new_secret(start):
    rig = start()
    page = _ready(rig)
    fp.drop_link_during(page, fp.APP_ADDRESS, 0)
    started = time.monotonic()

    assert fp.click_prepare(rig) == "failed"

    assert time.monotonic() - started < BOUNDED_SECONDS
    assert page.locator("#prepare").get_attribute("data-step") == "write"
    assert page.locator("#prepare-alert").is_visible()
    assert fp.chip_snapshot(page)["events"][-1]["type"] == "link-dropped"
    assert not _writes_at(page, fp.APP_ADDRESS)
    _assert_nothing_registered(rig)
    _assert_chip_released(page)
    assert page.locator("#prepare-connect").is_enabled(), "the page offers a retry"
    assert page.locator("#prepare-retry").is_visible(), "Try again is shown"
    assert page.locator("#prepare-go").is_disabled()

    fp.reconnect_cable(page)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"

    first, second = fp.random_log(page)
    assert first != second
    assert _chip_secret(page) == second
    rows = fp.pending_rows(rig.server.state_dir, fp.CHIP_MAC)
    assert [row["secret_sha256"] for row in rows] == [
        hashlib.sha256(second.encode("ascii")).hexdigest()]
    assert fp.count_in_trace(page, COMMIT) == 1


def test_link_drop_during_the_verification_leaves_the_written_secret_unregistered(start):
    rig = start()
    page = _ready(rig)
    fp.drop_link_at_verify(page, 1)

    assert fp.click_prepare(rig) == "failed"

    assert page.locator("#prepare").get_attribute("data-step") == "verify"
    stranded = _chip_secret(page)
    _assert_nothing_registered(rig)
    _assert_chip_released(page)

    fp.reconnect_cable(page)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"

    final = _chip_secret(page)
    assert final != stranded, "the retry wrote a new secret over the stranded one"
    rows = fp.pending_rows(rig.server.state_dir, fp.CHIP_MAC)
    assert [row["secret_sha256"] for row in rows] == [
        hashlib.sha256(final.encode("ascii")).hexdigest()]


# ---- a chip with stale content ----------------------------------------------


def test_dirty_chip_has_the_plan_written_over_stale_bytes_and_nothing_else_touched(start):
    rig = start()
    page = _ready(rig)
    fp.prefill(page, fp.NVS_ADDRESS, b"\x5a" * fp.NVS_SIZE)
    fp.prefill(page, fp.SECRET_ADDRESS, b"\x5a" * fp.SECRET_SIZE)
    fp.prefill(page, fp.APP_ADDRESS, APP_SLOT_JUNK)
    for address, junk in OUTSIDE_THE_PLAN:
        fp.prefill(page, address, junk)

    assert fp.click_prepare(rig) == "done"

    manifest = _published(rig)
    for entry in manifest["files"]:
        assert fp.read_flash(page, entry["offset"], entry["size"]) == rig.files[entry["name"]]
    assert fp.read_flash(page, fp.NVS_ADDRESS, fp.NVS_SIZE) == b"\xff" * fp.NVS_SIZE
    region = fp.read_flash(page, fp.SECRET_ADDRESS, fp.SECRET_SIZE)
    items = nvs_decode.decode(region)
    assert [(item.namespace, item.key) for item in items] == [
        ("skypane", "enrol_secret"), ("skypane", "api_base"), ("skypane", "claim"),
        ("skypane", "companion"), ("skypane", "selftest_req")]
    assert items[1].value == fp.API_BASE
    assert fp.CLAIM_TOKEN.match(items[2].value)
    assert items[3].value == "https://frame.example.test"
    assert items[4].value == "1"
    # A single 0x5a can occur by chance in a checksum of the new image, so a
    # leftover is looked for as a run of the stale fill, and as anything but
    # erased flash after the two pages the image occupies.
    assert b"\x5a" * 8 not in region, "no stale fill survives in the secret partition"
    assert set(region[2 * 4096:]) == {0xFF}, "the rest of the secret partition is erased"
    app = _entry(manifest, "app")
    # The app slot beyond the image keeps whatever it held: only the image is written.
    tail = fp.read_flash(page, app["offset"] + app["size"], len(APP_SLOT_JUNK) - app["size"])
    assert tail == APP_SLOT_JUNK[app["size"]:]
    for address, junk in OUTSIDE_THE_PLAN:
        assert fp.read_flash(page, address, len(junk)) == junk, hex(address)


def _entry(manifest, name):
    return next(entry for entry in manifest["files"] if entry["name"] == name)


# ---- every way out resets the chip and closes the port ----------------------


def _succeed(rig):
    _ready(rig)
    # Step 4 is left open: the flow released the port once, and only the
    # self-test's own reader opens it after that.
    assert fp.click_prepare_registered(rig) == "done"


def _fail_verify(rig):
    page = _ready(rig)
    fp.flip_digest(page, fp.APP_ADDRESS, 3)
    assert fp.click_prepare(rig) == "failed"


def _fail_write(rig):
    page = _ready(rig)
    fp.drop_link_during(page, fp.APP_ADDRESS, 0)
    assert fp.click_prepare(rig) == "failed"


def _fail_verification_link(rig):
    page = _ready(rig)
    fp.drop_link_at_verify(page, 1)
    assert fp.click_prepare(rig) == "failed"


def _fail_commit(rig):
    page = _ready(rig)
    conn = fleet_db.connect(rig.server.state_dir)
    try:
        fleet_ops.register_frame(
            conn, fp.CHIP_MAC, fx.SECRET_HASH, fp.LIVE_TYPE, fx.ACTOR)
    finally:
        conn.close()
    assert fp.click_prepare(rig) == "failed"
    assert page.locator("#prepare").get_attribute("data-step") == "commit"


def _refused(rig, *, state="refused"):
    fp.open_page(rig)
    assert fp.choose_port(rig, state) == state


def _unset_address(rig):
    fp.open_page(rig)
    # The setting is removed after the page loaded: the server still refuses.
    rig.server.apply_env({console_prepare.DEVICE_BASE_URL_ENV: None})
    assert fp.choose_port(rig, "refused") == "refused"


_EXITS = (
    pytest.param({}, _succeed, id="success"),
    pytest.param({}, _fail_verify, id="persistent-mismatch"),
    pytest.param({}, _fail_write, id="link-drop-in-the-write"),
    pytest.param({}, _fail_verification_link, id="link-drop-in-the-verification"),
    pytest.param({}, _fail_commit, id="commit-refused"),
    pytest.param({"chipId": ESP32_C3_CHIP_ID}, _refused, id="wrong-chip"),
    pytest.param({"flashMb": 4}, _refused, id="wrong-flash"),
    pytest.param({"mac": fx.MAC_OWNED}, _refused, id="registered-frame"),
    pytest.param({"mac": fx.MAC_LIVE}, _refused, id="live-frame"),
    pytest.param({}, _unset_address, id="device-address-unset"),
)


@pytest.mark.parametrize("chip_options, drive", _EXITS)
def test_every_exit_resets_the_chip_once_and_closes_the_port_once(start, chip_options, drive):
    rig = start(**chip_options)

    drive(rig)

    _assert_chip_released(rig.page)


# ---- the terminal carries progress lines only -------------------------------


def _ascii_hex(secret):
    raw = secret.encode("ascii")
    return raw.hex(), " ".join("%02x" % byte for byte in raw)


def _assert_no_secret_anywhere(rig, secrets):
    page = rig.page
    console = rig.watch.console_text()
    details = page.locator("#prepare-log").text_content()
    visible = page.content()
    for secret in secrets:
        for needle in (secret, *_ascii_hex(secret)):
            for where in (console, details, visible):
                assert needle not in where
    for where in (console, details):
        assert not _SPACED_HEX.search(where), "no hex dump of written bytes"
        assert not _TRACE_DUMP.search(where), "no trace dump of the transfer"
        assert not _TRACE_PACKET.search(where) and "Debug:" not in where
    library_lines = [
        text for kind, text in rig.watch.console
        if kind == "log" and not _LIFECYCLE_LINES.match(text)]
    assert library_lines == []
    assert details.strip(), "the details area did receive progress lines"
    assert rig.watch.page_errors == []


def test_terminal_is_ui_only_after_a_successful_preparation(start):
    rig = start()
    _succeed(rig)
    _assert_no_secret_anywhere(rig, fp.random_log(rig.page))


def test_terminal_is_ui_only_after_a_persistent_mismatch(start):
    rig = start()
    _fail_verify(rig)
    _assert_no_secret_anywhere(rig, fp.random_log(rig.page))


def test_terminal_is_ui_only_after_a_link_drop_in_the_write(start):
    rig = start()
    _fail_write(rig)
    _assert_no_secret_anywhere(rig, fp.random_log(rig.page))


def test_terminal_is_ui_only_after_a_link_drop_in_the_verification(start):
    rig = start()
    _fail_verification_link(rig)
    secrets = fp.random_log(rig.page)
    assert secrets, "the secret of the attempt is known to the test"
    _assert_no_secret_anywhere(rig, secrets)
