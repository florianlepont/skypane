# SPDX-License-Identifier: AGPL-3.0-only
"""The Reset a frame page in a real Chromium against the real companion routes
and a simulated ESP32-S3: the link from the Prepare alert, the address typed
back before anything is written, a chip that is not the frame the administrator
came for, every frame the server refuses, a failed write that leaves the
frame's record exactly as it was, a registered frame taken off its owner's
account with its label kept, and a scan of a whole run that finds the secret
nowhere.

What stays unproven without hardware is Chrome's own Web Serial prompt, a real
USB link and a real bench session."""
import hashlib
import os
import re
import urllib.parse

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
import frame_prep_leak_scan as scan
import skypane_frame_set as built
from companion.console import prepare as console_prepare
from companion.console import reset as console_reset
from server import fleet_db, fleet_ops, hardware
from server.firmware import frame_set

pytestmark = pytest.mark.browser

LIVE = hardware.LEGACY_KEY
SECOND = hardware.EVALUATION_KEY
RESET_PAGE = "/fleet/reset"
CHECK = "fetch POST /fleet/reset/check"
COMMIT = "fetch POST /fleet/reset/commit"
PREPARE_COMMIT = "fetch POST /fleet/prepare/commit"
OLD_HASH = hashlib.sha256(b"fake-enrolment-secret-before").hexdigest()
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


# ---- helpers ----------------------------------------------------------------


def _fragment(address, hardware_type=LIVE, release=fp.RELEASE_TAG):
    return "#" + urllib.parse.urlencode(
        {"type": hardware_type, "release": release, "address": address})


def _open_reset(rig, address=None, proceed=True, **options):
    """Open the Reset page, with the fragment a link from the Prepare alert
    would carry when `address` is given, and wait for the release to load.
    Continue is then pressed (unless `proceed` is false), so the page is at
    step 2."""
    url = RESET_PAGE + (_fragment(address, **options) if address else "")
    rig.page.goto(rig.server.url(url))
    fp.wait_state(rig.page, "idle")
    if proceed:
        fp.press_continue(rig.page)


def _type_back(rig, text):
    rig.page.fill("#prepare-confirm", text)


def _click_reset(rig):
    rig.page.click("#prepare-go")
    return fp.wait_state(rig.page, "done", "failed")


def _database(state_dir):
    """Every row of every table of fleet.db, for "nothing changed" checks."""
    conn = fleet_db.connect_readonly(state_dir)
    try:
        tables = [row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {
            name: sorted(tuple(row) for row in conn.execute("SELECT * FROM %s" % name))
            for name in tables}
    finally:
        conn.close()


def _prepared_pending(state_dir, mac=fp.CHIP_MAC):
    """A frame the console prepared and nobody has paired, with a pairing
    directory of its own; returns the result of the commit."""
    conn = fleet_db.connect(state_dir)
    try:
        done = fleet_ops.prepare_commit(
            conn, state_dir, mac, LIVE, fp.RELEASE_TAG, OLD_HASH, ACTOR, profile="plane")
    finally:
        conn.close()
    directory = fleet_ops.pairing_dir(state_dir, done.pending_id)
    os.makedirs(directory)
    with open(os.path.join(directory, "state.json"), "w", encoding="utf-8") as handle:
        handle.write("{}")
    return done


def _user_id(state_dir, email):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()[0]
    finally:
        conn.close()


def _paired(state_dir, mac=fp.CHIP_MAC):
    """A frame the console prepared and its owner paired, with a co-manager
    and a token; returns (label id, device id)."""
    done = _prepared_pending(state_dir, mac)
    owner = _user_id(state_dir, fx.OWNER_EMAIL)
    fx.issue_code(state_dir, done.pending_id)
    conn = fleet_db.connect(state_dir)
    try:
        claimed = fleet_ops.claim_pairing_code(conn, state_dir, fx.FAKE_CODE, owner, ACTOR)
        fleet_db.add_co_manager(conn, claimed.device_id, _user_id(state_dir, fx.USER_EMAIL), owner)
        fleet_db.set_device_token(conn, mac, "issued-" + "7" * 40)
    finally:
        conn.close()
    return done.label_id, claimed.device_id


def _assert_flashed(rig):
    """The published files are on the chip, the main nvs is erased and the
    secret partition holds the new secret, the address and the self-test
    request, and nothing else; returns the secret."""
    page = rig.page
    manifest = frame_set.manifest(rig.server.state_dir, LIVE, fp.RELEASE_TAG)
    for name, data in rig.files.items():
        entry = next(f for f in manifest["files"] if f["name"] == name)
        assert fp.read_flash(page, entry["offset"], entry["size"]) == data, name
    assert fp.read_flash(page, fp.NVS_ADDRESS, fp.NVS_SIZE) == b"\xff" * fp.NVS_SIZE
    items = fp.chip_secret_items(page)
    assert [(i.namespace, i.key) for i in items] == [
        ("skypane", "enrol_secret"), ("skypane", "api_base"), ("skypane", "claim"),
        ("skypane", "companion"), ("skypane", "selftest_req")]
    assert fp.HEX64.match(items[0].value) and items[1].value == fp.API_BASE
    assert fp.CLAIM_TOKEN.match(items[2].value)
    assert items[3].value == "https://frame.example.test"
    assert items[4].value == "1"
    return items[0].value


def _assert_nothing_written(rig):
    page = rig.page
    assert fp.chip_snapshot(page)["writes"] == []
    assert fp.run_resets(page) == 1, "the chip was restarted into its application"
    assert fp.port_is_closed(page)
    assert fp.count_in_trace(page, COMMIT) == 0
    assert page.locator("#prepare-go").is_hidden() or page.locator("#prepare-go").is_disabled()


def _open_second_type(start, server, tmp_path, mac):
    server.apply_env({hardware.SECOND_ENV_VAR: "1"})
    built.publish_with_frame_set(server.state_dir, fp.RELEASE_TAG, SECOND, tmp_path / "second")
    flash = frame_set.manifest(server.state_dir, SECOND, fp.RELEASE_TAG)["chip"]["flash_mb"]
    rig = start(mac, flashMb=flash)
    fp.open_page(rig, proceed=False)
    rig.page.select_option("#prepare-type", SECOND)
    fp.wait_state(rig.page, "idle")
    fp.press_continue(rig.page)
    return rig


# ---- the link from the Prepare alert ----------------------------------------


@pytest.mark.parametrize("mac", (
    pytest.param(fx.MAC_PENDING, id="pending"),
    pytest.param(fx.MAC_OWNED, id="registered"),
))
def test_link_from_prepare_alert_opens_the_reset_page_prefilled_and_sends_nothing(start, mac):
    rig = start(mac)
    fp.open_page(rig)
    assert fp.choose_port(rig, "refused") == "refused"
    page = rig.page

    link = page.locator("#prepare-alert a")
    assert link.count() == 1 and link.inner_text() == "Reset this frame…"
    href = link.get_attribute("href")
    assert href.startswith(RESET_PAGE + "#")
    assert dict(urllib.parse.parse_qsl(href.split("#", 1)[1])) == {
        "type": LIVE, "release": fp.RELEASE_TAG, "address": mac}
    assert page.locator("#prepare-go").is_hidden(), "the preparation itself stays refused"
    seen = len(rig.requests)

    link.click()
    page.wait_for_selector('#prepare[data-intent="reset"]')
    fp.wait_state(page, "idle")

    assert page.url == rig.server.url(RESET_PAGE), "the fragment is gone from the address bar"
    assert page.locator("#prepare-type").input_value() == LIVE
    assert page.locator("#prepare-release").input_value() == fp.RELEASE_TAG
    assert page.locator("#prepare-expected").inner_text() == mac
    assert page.locator("#prepare-confirm").input_value() == ""
    spellings = {mac, mac.replace(":", ""), mac.upper(), mac.replace(":", "-")}
    for request in rig.requests[seen:]:
        carried = request.url + (request.post_data or "") + str(request.all_headers())
        for spelling in spellings:
            assert spelling not in carried, request.url
    # The address the person came from is shown in step 3, once the chip has been read.
    fp.press_continue(page)
    assert fp.choose_port(rig, "ready") == "ready"
    assert page.locator("#prepare-expected-row").is_visible()
    assert page.locator("#prepare-expected").inner_text() == mac


def test_link_from_prepare_alert_is_not_offered_for_a_frame_that_cannot_be_reset(start):
    rig = start(fx.MAC_RETIRED)
    fp.open_page(rig)

    assert fp.choose_port(rig, "refused") == "refused"

    assert rig.page.locator("#prepare-alert").is_visible()
    assert rig.page.locator("#prepare-alert a").count() == 0


def test_link_from_prepare_alert_is_not_offered_for_a_registered_frame_of_another_type(
        start, app_server_in_process, tmp_path):
    rig = _open_second_type(start, app_server_in_process, tmp_path, fx.MAC_OWNED)

    assert fp.choose_port(rig, "refused") == "refused"

    assert rig.page.locator("#prepare-alert").is_visible()
    assert rig.page.locator("#prepare-alert a").count() == 0


def test_the_factory_reset_row_of_a_frame_page_opens_the_reset_page_with_that_frame(start):
    rig = start()
    conn = fleet_db.connect(rig.server.state_dir)
    try:
        frame_id = fleet_db.get_device_by_mac(conn, fx.MAC_OWNED)["id"]
    finally:
        conn.close()
    assert rig.page.goto(rig.server.url("/fleet")).ok
    assert rig.page.get_by_role("link", name="Reset a frame").count() == 0
    rig.page.goto(rig.server.url("/fleet?frame=%s" % frame_id))
    rig.page.locator(".fleet-option__button", has_text="Factory reset").click()
    rig.page.get_by_role("link", name="Continue with the USB cable").click()
    rig.page.wait_for_selector('#prepare[data-intent="reset"]')
    fp.wait_state(rig.page, "idle")

    assert rig.page.url == rig.server.url(RESET_PAGE), "the fragment is gone from the address bar"
    assert rig.page.locator("#prepare-type").input_value() == LIVE
    assert rig.page.locator("#prepare-expected").inner_text() == fx.MAC_OWNED
    assert rig.page.locator("#prepare-confirm").input_value() == ""


@pytest.mark.parametrize("fragment", (
    "#type=nope&release=fw-v0.0.1&address=not-an-address", "#address=02:aa:bb", "#", "#%zz&&=",
))
def test_a_fragment_that_names_nothing_this_page_knows_is_ignored(start, fragment):
    rig = start()
    rig.page.goto(rig.server.url(RESET_PAGE + fragment))
    fp.wait_state(rig.page, "idle")

    assert rig.page.locator("#prepare-type").input_value() == LIVE
    assert rig.page.locator("#prepare-expected-row").is_hidden()
    assert rig.page.locator("#prepare-expected").inner_text() == ""
    assert rig.page.evaluate("() => window.location.hash") == ""
    assert rig.watch.page_errors == []


# ---- the address typed back, before anything is written ----------------------


def test_typed_address_gate_the_control_stays_off_until_the_address_is_typed_back(start):
    rig = start(fx.MAC_PENDING)
    _open_reset(rig, fx.MAC_PENDING)
    page = rig.page
    assert page.locator("#prepare-go").is_disabled()
    assert page.locator("#prepare-confirm").is_disabled(), "no chip has been read"

    assert fp.choose_port(rig, "ready") == "ready"

    assert page.locator("#prepare-address").inner_text() == fx.MAC_PENDING
    assert page.locator("#prepare-confirm").input_value() == "", "typed text starts empty"
    assert page.locator("#prepare-confirm").is_enabled()
    assert page.locator("#prepare-type-name").inner_text() == hardware.REGISTRY[LIVE].label
    assert page.locator("#reset-warning").is_visible()
    assert "new secret" in page.locator("#reset-warning").inner_text()
    assert page.get_by_role("button", name="Reset this frame").is_disabled()

    for wrong in ("", "aa:bb:cc:00:00", "aa:bb:cc:00:00:0", "aa:bb:cc:00:00:033",
                  "aa:bb:cc:00:00:04", fx.MAC_OWNED, "garbage"):
        _type_back(rig, wrong)
        assert page.locator("#prepare-go").is_disabled(), wrong
        assert page.locator("#prepare-confirm-match").is_hidden(), wrong
        assert page.locator("#prepare-confirm-help").is_visible(), wrong
        assert fp.chip_snapshot(page)["writes"] == [], "nothing is written before it matches"
    for right in (fx.MAC_PENDING, fx.MAC_PENDING.upper(), fx.MAC_PENDING.replace(":", ""),
                  fx.MAC_PENDING.replace(":", "-"), "  %s  " % fx.MAC_PENDING.upper(),
                  fx.MAC_PENDING.replace(":", " ")):
        _type_back(rig, right)
        assert page.locator("#prepare-go").is_enabled(), right
        assert page.locator("#prepare-confirm-match").is_visible(), right
        assert page.locator("#prepare-confirm-help").is_hidden(), right
    _type_back(rig, fx.MAC_PENDING + "0")
    assert page.locator("#prepare-go").is_disabled(), "a wrong character disables it again"
    assert fp.chip_snapshot(page)["writes"] == []
    assert fp.count_in_trace(page, COMMIT) == 0


def test_typed_address_gate_clicking_the_disabled_control_writes_nothing(start):
    rig = start(fx.MAC_PENDING)
    _open_reset(rig)
    assert fp.choose_port(rig, "ready") == "ready"

    rig.page.click("#prepare-go", force=True, timeout=2000)

    assert fp.wait_state(rig.page, "ready") == "ready"
    assert fp.chip_snapshot(rig.page)["writes"] == []
    assert fp.count_in_trace(rig.page, COMMIT) == 0


def test_typed_address_gate_the_typed_field_is_empty_again_for_the_next_frame(start):
    rig = start(fx.MAC_PENDING)
    _open_reset(rig, fx.MAC_PENDING)
    assert fp.choose_port(rig, "ready") == "ready"
    _type_back(rig, fx.MAC_PENDING)
    assert _click_reset(rig) == "done"
    assert rig.page.locator("#prepare-confirm").input_value() == ""

    rig.page.evaluate("(mac) => window.__fakeChip.configure({mac})", fx.MAC_OWNED)
    rig.page.click("#prepare-another")
    fp.wait_state(rig.page, "idle")
    assert fp.choose_port(rig, "ready") == "ready"

    assert rig.page.locator("#prepare-confirm").input_value() == ""
    assert rig.page.locator("#prepare-expected-row").is_hidden(), "it belonged to the first frame"
    assert rig.page.locator("#prepare-go").is_disabled()


def test_prefill_mismatch_refused_before_any_server_check_or_write(start):
    rig = start(fx.MAC_OWNED)
    _open_reset(rig, fx.MAC_PENDING)
    before = _database(rig.server.state_dir)

    assert fp.choose_port(rig, "refused") == "refused"

    page = rig.page
    assert "not the frame you came to reset" in page.locator("#prepare-alert").inner_text()
    assert page.locator("#prepare-alert a").count() == 0
    assert CHECK not in fp.trace(page), "the server was not asked"
    _assert_nothing_written(rig)
    assert page.locator("#prepare-address-row").is_hidden()
    assert _database(rig.server.state_dir) == before


# ---- a whole reset ----------------------------------------------------------


def test_reset_pending_flow_replaces_the_hash_and_keeps_the_label(start, app_server_in_process):
    server = app_server_in_process
    rig = start(fp.CHIP_MAC)
    old = _prepared_pending(server.state_dir)
    old_directory = fleet_ops.pairing_dir(server.state_dir, old.pending_id)
    page = rig.page
    _open_reset(rig, fp.CHIP_MAC)
    page.evaluate("(n) => window.__fakeChip.prefill(%d, new Uint8Array(n).fill(0x5a))" % fp.NVS_ADDRESS,
                  fp.NVS_SIZE)
    assert fp.choose_port(rig, "ready") == "ready"
    _type_back(rig, fp.CHIP_MAC.upper())

    assert _click_reset(rig) == "done"

    secret = _assert_flashed(rig)
    pending = fp.pending_rows(server.state_dir, fp.CHIP_MAC)
    assert [row["secret_sha256"] for row in pending] == [
        hashlib.sha256(secret.encode("ascii")).hexdigest()]
    assert pending[0]["id"] != old.pending_id and pending[0]["code_hash"] is None
    assert not os.path.exists(old_directory), "the old pairing code can no longer be claimed"
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        record = fleet_ops.prepared_record(conn, old.label_id)
        resets = [r["outcome"] for r in conn.execute(
            "SELECT outcome FROM audit_log WHERE action = 'frame.reset'")]
        prepares = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action = 'frame.prepare'").fetchone()[0]
    finally:
        conn.close()
    assert record is not None and record.mac == fp.CHIP_MAC and record.reset_at is not None
    assert resets == ["ok"] and prepares == 1, "one reset row, and the earlier preparation's"
    assert fp.count_in_trace(page, COMMIT) == 1 and fp.count_in_trace(page, PREPARE_COMMIT) == 0
    done = page.locator("#prepare-done")
    assert done.is_visible() and "Frame reset" in done.inner_text()
    assert "no network yet" not in done.inner_text()
    assert page.locator("#prepare-label-link").get_attribute("href").endswith(old.label_id)
    assert page.locator("#prepare-done-pack").inner_text() == ""
    assert rig.watch.page_errors == []


def test_reset_of_a_whole_screen_frame_settles_the_calibration_step_and_asks_for_no_screen(
        start, app_server_in_process):
    server = app_server_in_process
    rig = start(fp.CHIP_MAC)
    _prepared_pending(server.state_dir)
    page = rig.page
    _open_reset(rig, fp.CHIP_MAC)
    assert fp.choose_port(rig, "ready") == "ready"
    _type_back(rig, fp.CHIP_MAC)

    assert _click_reset(rig) == "done"

    step = page.locator("[data-prepare-step=calibration]")
    assert step.get_attribute("data-calibration-state") == "not_needed"
    assert page.locator("#prepare-calibration-summary").inner_text() == (
        "Not needed: this frame type draws on the whole screen")
    assert fp.count_in_trace(page, "fetch POST /fleet/prepare/calibration") == 0
    assert page.locator("#prepare-done").is_visible()
    assert "Frame reset" in page.locator("#prepare-done").inner_text()


def test_reset_registered_flow_takes_the_frame_off_its_owner_and_keeps_its_label(
        start, app_server_in_process):
    server = app_server_in_process
    rig = start(fp.CHIP_MAC)
    label, device_id = _paired(server.state_dir)
    assert fp.device_rows(server.state_dir, fp.CHIP_MAC)[0]["owner_user_id"] == _user_id(
        server.state_dir, fx.OWNER_EMAIL)
    page = rig.page
    _open_reset(rig, fp.CHIP_MAC)
    assert fp.choose_port(rig, "ready") == "ready"
    _type_back(rig, fp.CHIP_MAC)

    assert _click_reset(rig) == "done"

    secret = _assert_flashed(rig)
    assert fp.device_rows(server.state_dir, fp.CHIP_MAC) == [], "the owner link is gone"
    pending = fp.pending_rows(server.state_dir, fp.CHIP_MAC)
    assert [(row["secret_sha256"], row["token"], row["status"]) for row in pending] == [
        (hashlib.sha256(secret.encode("ascii")).hexdigest(), None, "pending")]
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        assert conn.execute("SELECT COUNT(*) FROM device_co_managers").fetchone()[0] == 0
        assert fleet_ops.prepared_record(conn, label) is not None
        detail = conn.execute(
            "SELECT detail FROM audit_log WHERE action = 'frame.reset'").fetchone()[0]
    finally:
        conn.close()
    assert '"detached": true' in detail and device_id in detail
    assert fx.OWNER_EMAIL not in detail and secret not in detail
    page.goto(rig.server.url("/audit"))
    assert "Frame reset" in page.locator("main").inner_text()


# ---- every frame the server refuses -----------------------------------------


def _refusal_cases():
    return (
        pytest.param(fp.CHIP_MAC, "not registered", id="unknown"),
        pytest.param(fx.MAC_RETIRED, "was retired", id="retired"),
    )


@pytest.mark.parametrize("mac, wording", _refusal_cases())
def test_reset_refused_cases_write_nothing_and_say_why(
        start, app_server_in_process, mac, wording):
    server = app_server_in_process
    rig = start(mac)
    _open_reset(rig, mac)
    before = _database(server.state_dir)

    assert fp.choose_port(rig, "refused") == "refused"

    alert = rig.page.locator("#prepare-alert")
    assert wording in alert.inner_text()
    assert "Nothing was written" in alert.inner_text()
    if wording == "not registered":
        assert "Prepare a frame" in alert.inner_text()
    assert alert.get_attribute("role") == "alert" and alert.locator("a, button").count() == 0
    assert CHECK in fp.trace(rig.page)
    _assert_nothing_written(rig)
    assert _database(server.state_dir) == before


def test_reset_refused_cases_a_registered_frame_of_another_hardware_type(
        start, app_server_in_process, tmp_path):
    server = app_server_in_process
    rig = _open_second_type(start, server, tmp_path, fx.MAC_OWNED)
    rig.page.goto(server.url(RESET_PAGE + _fragment(fx.MAC_OWNED, SECOND)))
    fp.wait_state(rig.page, "idle")
    fp.press_continue(rig.page)
    assert rig.page.locator("#prepare-type").input_value() == SECOND
    before = _database(server.state_dir)

    assert fp.choose_port(rig, "refused") == "refused"

    alert = rig.page.locator("#prepare-alert").inner_text()
    assert "another hardware type" in alert and "Nothing was written" in alert
    _assert_nothing_written(rig)
    assert _database(server.state_dir) == before


def test_reset_refused_cases_the_registry_cannot_be_read(start, monkeypatch, app_server_in_process):
    def unreadable(*_args, **_kwargs):
        raise fleet_db.FleetDbError("cannot open the registry")

    monkeypatch.setattr(fleet_ops, "prepare_verdict", unreadable)
    rig = start(fx.MAC_PENDING)
    _open_reset(rig)
    before = _database(app_server_in_process.state_dir)

    assert fp.choose_port(rig, "failed") == "failed"

    alert = rig.page.locator("#prepare-alert").inner_text()
    assert "cannot check its registry" in alert and "Nothing was written" in alert
    assert "cannot open" not in rig.page.content()
    _assert_nothing_written(rig)
    assert _database(app_server_in_process.state_dir) == before


def test_reset_refused_cases_a_locked_session_shows_the_wait(start, monkeypatch):
    monkeypatch.setattr(
        console_reset, "THROTTLE", console_prepare.RefusalThrottle(1, 300, 40, 900))
    rig = start(fx.MAC_RETIRED)
    _open_reset(rig)
    assert fp.choose_port(rig, "refused") == "refused"

    assert fp.choose_port(rig, "failed") == "failed"

    alert = rig.page.locator("#prepare-alert").inner_text()
    wait = int(re.search(r"Wait (\d+) s", alert).group(1))
    assert 0 < wait <= 300 and "Nothing was written" in alert
    assert fp.chip_snapshot(rig.page)["writes"] == []
    assert fp.run_resets(rig.page) == 2
    assert fp.count_in_trace(rig.page, COMMIT) == 0


# ---- a failure leaves the record exactly as it was ---------------------------


def _digest_differs(rig):
    fp.flip_digest(rig.page, fp.APP_ADDRESS, 3)


def _link_drops(rig):
    fp.drop_link_after(rig.page, 200)


def _mend_digest(_rig):
    return None


def _mend_link(rig):
    fp.reconnect_cable(rig.page)


@pytest.mark.parametrize("registered", (False, True), ids=("pending", "registered"))
@pytest.mark.parametrize("break_it, mend, step, wording", (
    pytest.param(_digest_differs, _mend_digest, "verify", "(app)", id="digest"),
    pytest.param(_link_drops, _mend_link, "write", "Writing to the frame failed", id="link-drop"),
))
def test_reset_failure_leaves_record_untouched_and_a_retry_uses_a_new_secret(
        start, app_server_in_process, registered, break_it, mend, step, wording):
    server = app_server_in_process
    rig = start(fp.CHIP_MAC)
    if registered:
        _paired(server.state_dir)
    else:
        _prepared_pending(server.state_dir)
    pairing_root = os.path.dirname(fleet_ops.pairing_dir(server.state_dir, "p_00000000"))
    directories = sorted(os.listdir(pairing_root))
    before = _database(server.state_dir)
    page = rig.page
    _open_reset(rig, fp.CHIP_MAC)
    assert fp.choose_port(rig, "ready") == "ready"
    _type_back(rig, fp.CHIP_MAC)
    break_it(rig)

    assert _click_reset(rig) == "failed"

    assert page.locator("#prepare").get_attribute("data-step") == step
    alert = page.locator("#prepare-alert")
    assert alert.is_visible() and wording in alert.inner_text()
    assert "record on the server was not changed" in alert.inner_text()
    assert page.get_by_role("button", name="Try again").is_visible()
    assert fp.count_in_trace(page, COMMIT) == 0
    assert _database(server.state_dir) == before
    assert sorted(os.listdir(pairing_root)) == directories
    assert page.locator("#prepare-confirm").input_value() == "", "the typed address is dropped"

    mend(rig)
    page.click("#prepare-retry")
    assert fp.wait_state(page, "ready") == "ready"
    assert page.locator("#prepare-go").is_disabled(), "it has to be typed back again"
    _type_back(rig, fp.CHIP_MAC)
    assert _click_reset(rig) == "done"

    generated = fp.random_log(page)
    assert len(generated) == 2 and generated[0] != generated[1]
    assert _assert_flashed(rig) == generated[1]
    assert fp.pending_rows(server.state_dir, fp.CHIP_MAC)[0]["secret_sha256"] == hashlib.sha256(
        generated[1].encode("ascii")).hexdigest()


def test_reset_failure_when_the_commit_is_refused_the_record_stays(start, app_server_in_process):
    server = app_server_in_process
    rig = start(fp.CHIP_MAC)
    _prepared_pending(server.state_dir)
    before = _database(server.state_dir)
    _open_reset(rig, fp.CHIP_MAC)
    assert fp.choose_port(rig, "ready") == "ready"
    _type_back(rig, fp.CHIP_MAC)
    rig.page.route("**/fleet/reset/commit", lambda route: route.fulfill(status=500, body="{}"))

    assert _click_reset(rig) == "failed"

    assert "could not be updated" in rig.page.locator("#prepare-alert").inner_text()
    assert _database(server.state_dir) == before


# ---- the secret stays where it belongs -----------------------------------------


@pytest.fixture
def leak_server(new_context, make_app_server, tmp_path):
    files = {}
    server = make_app_server(
        seed=lambda state_dir: files.update(fp.seed_state(state_dir, tmp_path)),
        env_overrides={console_prepare.DEVICE_BASE_URL_ENV: fp.API_BASE})
    return fp.new_rig_factory(new_context, server, tmp_path, files=files), server


def _reset_frame(rig, scanner, mac, number):
    """Reset the chip `mac` and register its secret and hash as canary
    number `number`."""
    page = rig.page
    page.evaluate("(mac) => window.__fakeChip.configure({mac})", mac)
    page.click("#prepare-another")
    fp.wait_state(page, "idle")
    page.click("#prepare-connect")
    assert fp.wait_state(page, "ready") == "ready"
    _type_back(rig, mac)
    assert _click_reset(rig) == "done"
    secret = fp.chip_secret_items(page)[0].value
    assert secret in fp.random_log(page)
    scanner.add_canary("secret-%d" % number, secret)
    scanner.add_canary(
        "hash-%d" % number, hashlib.sha256(secret.encode("ascii")).hexdigest(),
        allow=scan.ALLOW_HASH_RESET)
    scanner.scan_page(page)
    return secret


def test_reset_no_secret_leak_a_whole_run_finds_the_secret_nowhere(leak_server):
    start, server = leak_server
    rig = start(fx.MAC_PENDING)
    scanner = scan.LeakScanner()
    scanner.watch(rig.page)
    _open_reset(rig, fx.MAC_PENDING)
    assert fp.choose_port(rig, "ready") == "ready"
    _type_back(rig, fx.MAC_PENDING)
    assert _click_reset(rig) == "done"
    first = fp.chip_secret_items(rig.page)[0].value
    scanner.add_canary("secret-1", first)
    scanner.add_canary("hash-1", hashlib.sha256(first.encode("ascii")).hexdigest(),
                       allow=scan.ALLOW_HASH_RESET)
    scanner.scan_page(rig.page)
    second = _reset_frame(rig, scanner, fx.MAC_OWNED, 2)
    assert first != second
    rig.page.goto(server.url(rig.page.locator("#prepare-label-link").get_attribute("href")))
    scanner.scan_page(rig.page)

    # The scan is live over the real artefacts: with no place allowed, each
    # hash is found in the commit body and in the database, and nowhere else.
    probe = scanner.fork()
    for number, secret in enumerate((first, second), 1):
        probe.add_canary("hash-%d" % number, hashlib.sha256(secret.encode("ascii")).hexdigest())
    probe.scan_page(rig.page)
    probe.scan_state(server)
    found = {(finding.channel, finding.where) for finding in probe.findings}
    assert (scan.REQUEST_BODY, "POST " + scan.RESET_COMMIT_PATH) in found, probe.report()
    assert found & {(scan.DATABASE_FILE, ""), (scan.DATABASE_WAL, "")}, probe.report()
    assert {channel for channel, _where in found} <= {
        scan.REQUEST_BODY, scan.DATABASE_FILE, scan.DATABASE_WAL}, probe.report()

    scanner.scan_page(rig.page)
    scanner.scan_state(server)
    server.stop()
    scanner.scan_server_output(server.read_stdout())
    scanner.scan_database(server.state_dir)
    scanner.assert_clean()
    origin = urllib.parse.urlsplit(server.base_url()).netloc
    for request in rig.requests:
        assert urllib.parse.urlsplit(request.url).netloc in (origin, ""), request.url
    assert rig.watch.violations() == [] and rig.watch.csp_console_errors() == []
    assert rig.watch.page_errors == []


# ---- how the reset step looks once the address matches ----------------------

_MATCH_LOOK = """() => {
  const rgb = c => { const k = document.createElement('canvas').getContext('2d');
    k.fillStyle = c; k.fillRect(0, 0, 1, 1); return [...k.getImageData(0, 0, 1, 1).data]; };
  let back = document.querySelector('#prepare-confirm-match'), fill = 'rgba(0, 0, 0, 0)';
  while (back && /rgba\\(.*, 0\\)$/.test(fill)) { fill = getComputedStyle(back).backgroundColor;
    back = back.parentElement; }
  const box = document.getElementById('reset-warning');
  const st = document.getElementById("prepare-status"), status = st.getBoundingClientRect();
  return {text: rgb(getComputedStyle(document.querySelector('#prepare-confirm-match')).color),
          back: rgb(/rgba\\(.*, 0\\)$/.test(fill) ? 'white' : fill),
          boxBorder: rgb(getComputedStyle(box).borderTopColor),
          boxFill: rgb(getComputedStyle(box).backgroundColor),
          icon: box.querySelector('.reset-notice__title svg') !== null,
          statusSize: [status.width, status.height], statusClass: st.className};
}"""


def _luminance(rgb):
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2])


def _contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_the_reset_step_is_drawn_as_a_destructive_step(start):
    rig = start(fx.MAC_PENDING)
    _open_reset(rig, fx.MAC_PENDING)
    page = rig.page
    assert fp.choose_port(rig, "ready") == "ready"
    assert "btn--danger" in page.locator("#prepare-go").get_attribute("class")
    before = page.evaluate(_MATCH_LOOK)
    assert "visually-hidden" not in before["statusClass"], "the status line asks for the address"
    _type_back(rig, fx.MAC_PENDING)
    look = page.evaluate(_MATCH_LOOK)
    assert look["icon"], "the warning box carries the warning sign"
    assert look["boxBorder"][:3] != look["back"][:3] and look["boxFill"][:3] != look["back"][:3]
    assert look["boxFill"][0] > look["boxFill"][2], "the warning box has the warm tint"
    assert _contrast(look["text"][:3], look["back"][:3]) >= 4.5, look
    assert "visually-hidden" in look["statusClass"] and look["statusSize"][1] <= 1, (
        "once the address matches, the status line asks for nothing")
