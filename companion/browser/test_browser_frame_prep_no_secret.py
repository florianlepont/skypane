# SPDX-License-Identifier: AGPL-3.0-only
"""Where could the enrolment secret of a frame be found after the Prepare a
frame page has done its work? Nowhere: not in a request address, header or
body, not in a response, not in the page (its text, attributes, field values,
storages, cookies, history entry, window name, console or errors), not in the
server's captured output, an audit row, the meta table or the raw bytes of
fleet.db and its write-ahead log. The SHA-256 of the secret is allowed in the
body of the commit request and in the database, and nowhere else.

The pages run against a companion in its own process, so its output and
its database are the real ones. The canary of each frame is its secret as read
back from the simulated chip's flash, and the scan is the one shown, by its
own negative controls, to find a value wherever it is put. What stays unproven
without hardware is a real cable and a real browser's own storage."""
import hashlib

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
import frame_prep_calibration_support as cal
import frame_prep_leak_scan as scan
import nvs_decode
import skypane_frame_set as built
from companion.console import prepare as console_prepare
from server import frame_calibration, hardware

pytestmark = pytest.mark.browser

SECOND_MAC = "02:aa:bb:cc:dd:02"


@pytest.fixture
def prepared_server(new_context, make_app_server, tmp_path):
    """(start, server): `start(mac)` opens a signed-in administrator's page on
    a companion subprocess that holds one release and a seeded fleet."""
    files = {}
    server = make_app_server(
        seed=lambda state_dir: files.update(fp.seed_state(state_dir, tmp_path)),
        env_overrides={console_prepare.DEVICE_BASE_URL_ENV: fp.API_BASE})
    return fp.new_rig_factory(new_context, server, tmp_path, files=files), server


def _hash_of(secret):
    return hashlib.sha256(secret.encode("ascii")).hexdigest()


class Run:
    """A page on the subprocess companion, the scanner recording it, and the
    secrets of every frame or attempt registered as canaries so far."""

    def __init__(self, rig, server):
        self.rig = rig
        self.page = rig.page
        self.server = server
        self.scanner = scan.LeakScanner()
        self.scanner.watch(rig.page)
        self.secrets = []
        self.claims = []

    def canary(self, secret):
        """Register `secret` and its hash and scan the page as it is."""
        if secret not in self.secrets:
            self.secrets.append(secret)
            number = len(self.secrets)
            self.scanner.add_canary("secret-%d" % number, secret)
            self.scanner.add_canary(
                "hash-%d" % number, _hash_of(secret), allow=scan.ALLOW_HASH)
        self.scanner.scan_page(self.page)

    def written_secret(self):
        """The secret on the chip's flash; for an attempt that was generated
        but never reached the chip, the one the page generated last."""
        try:
            return fp.chip_secret_items(self.page)[0].value
        except nvs_decode.NvsError:
            generated = fp.random_log(self.page)
            assert generated, "no secret was generated"
            return generated[-1]

    def chip(self, mac):
        self.page.evaluate("(mac) => window.__fakeChip.configure({mac})", mac)

    def prepare(self, mac):
        """Prepare the chip `mac` and register its secret."""
        self.chip(mac)
        assert fp.choose_port(self.rig, "ready") == "ready"
        assert fp.click_prepare(self.rig) == "done"
        secret = self.written_secret()
        assert secret in fp.random_log(self.page)
        self.canary(secret)
        self.claim_canary(fp.chip_claim(self.page))
        return secret

    def claim_canary(self, claim):
        """Register the frame's claim token and its hash like a secret."""
        assert claim is not None, "the frame got no claim token"
        if claim not in self.claims:
            self.claims.append(claim)
            number = len(self.claims)
            self.scanner.add_canary("claim-%d" % number, claim)
            self.scanner.add_canary(
                "claim-hash-%d" % number, _hash_of(claim), allow=scan.ALLOW_HASH)
        self.scanner.scan_page(self.page)

    def another(self):
        self.page.click("#prepare-another")
        fp.wait_state(self.page, "idle")

    def finish(self):
        """Scan the page, the live server state, then the server's output
        once it has stopped and written everything it holds; fail on a find."""
        self.scanner.scan_page(self.page)
        self.scanner.scan_state(self.server)
        self.server.stop()
        self.scanner.scan_server_output(self.server.read_stdout())
        self.scanner.scan_database(self.server.state_dir)
        self.scanner.assert_clean()


# ---- a whole run -----------------------------------------------------------------


def test_full_flow_two_frames_leave_the_secret_nowhere_and_the_hash_only_where_allowed(
        prepared_server):
    start, server = prepared_server
    run = Run(start(), server)
    fp.open_page(run.rig)

    first = run.prepare(fp.CHIP_MAC)
    run.another()
    second = run.prepare(SECOND_MAC)
    assert first != second
    run.page.goto(server.url(run.page.locator("#prepare-label-link").get_attribute("href")))
    run.canary(second)

    # The scan is live over the real artefacts: with no place allowed, the
    # hash of each frame is found in the commit body and in the database, and
    # in nothing else.
    probe = run.scanner.fork()
    for number, secret in enumerate((first, second), 1):
        probe.add_canary("hash-%d" % number, _hash_of(secret))
    probe.scan_page(run.page)
    probe.scan_state(server)
    found = {(finding.channel, finding.where) for finding in probe.findings}
    assert (scan.REQUEST_BODY, "POST " + scan.COMMIT_PATH) in found, probe.report()
    assert found & {(scan.DATABASE_FILE, ""), (scan.DATABASE_WAL, "")}, probe.report()
    assert {channel for channel, _where in found} <= {
        scan.REQUEST_BODY, scan.DATABASE_FILE, scan.DATABASE_WAL}, probe.report()
    assert [row["secret_sha256"] for row in fp.pending_rows(server.state_dir, SECOND_MAC)] == [
        _hash_of(second)]
    # The claim token travels the same way: its hash in the commit body and
    # the pending row, the token itself on the chip only.
    assert [row["claim_sha256"] for row in fp.pending_rows(server.state_dir, SECOND_MAC)] == [
        _hash_of(run.claims[-1])]
    claim_probe = run.scanner.fork()
    claim_probe.add_canary("claim-hash", _hash_of(run.claims[-1]))
    claim_probe.scan_page(run.page)
    claim_probe.scan_state(server)
    claim_found = {finding.channel for finding in claim_probe.findings}
    assert scan.REQUEST_BODY in claim_found, claim_probe.report()
    assert claim_found <= {
        scan.REQUEST_BODY, scan.DATABASE_FILE, scan.DATABASE_WAL}, claim_probe.report()

    run.finish()


# ---- the ways a run can go wrong -----------------------------------------------------


def _refused_then_good(run):
    """A chip the server refuses, so no secret is ever generated, then a good one."""
    run.chip(fx.MAC_OWNED)
    assert fp.choose_port(run.rig, "refused") == "refused"
    assert fp.random_log(run.page) == [], "no secret exists for a refused chip"
    assert fp.chip_snapshot(run.page)["writes"] == []
    run.scanner.scan_page(run.page)
    run.prepare(fp.CHIP_MAC)


def _failed_then_good(run, make_it_fail, repair=lambda _run: None):
    """An attempt that generated a secret and failed, then Try again."""
    assert fp.choose_port(run.rig, "ready") == "ready"
    make_it_fail(run)
    assert fp.click_prepare(run.rig) == "failed"
    run.canary(run.written_secret())
    repair(run)
    run.page.click("#prepare-retry")
    assert fp.wait_state(run.page, "ready") == "ready"
    assert fp.click_prepare(run.rig) == "done"
    secret = run.written_secret()
    assert len(fp.random_log(run.page)) == 2 and secret == fp.random_log(run.page)[-1]
    run.canary(secret)
    assert len(run.secrets) == 2, "the retry used a new secret"


def _verification_fails(run):
    fp.flip_digest(run.page, fp.APP_ADDRESS, 3)


def _registration_fails(run):
    run.page.route("**/fleet/prepare/commit", lambda route: route.fulfill(status=500, body="{}"))


def _registration_repaired(run):
    run.page.unroute("**/fleet/prepare/commit")


@pytest.mark.parametrize("how", ("refused", "verification", "registration"))
def test_failure_flows_leave_the_secret_nowhere(prepared_server, how):
    start, server = prepared_server
    run = Run(start(), server)
    fp.open_page(run.rig)

    if how == "refused":
        _refused_then_good(run)
    elif how == "verification":
        _failed_then_good(run, _verification_fails)
    else:
        _failed_then_good(run, _registration_fails, _registration_repaired)

    run.finish()


# ---- what a frame prints is no secret, and it goes nowhere either ---------------------------

PRINT_PREFIX = "SKYPANE-SELFTEST v1 "
CONSOLE_CANARY = "CONSOLE-CANARY-7f3a9c1e5b2d4086"


def _noisy_block(battery):
    """A block that reads cleanly and carries the canary three ways: alone on a
    line, behind a valid-looking verdict, and as a lookalike marker."""
    lines = (
        "start", "wifi ok n=3 best=-70", "battery %s mv=3840 %s" % (battery, CONSOLE_CANARY),
        "battery %s mv=3840" % battery, "display ok", "end")
    noise = CONSOLE_CANARY + "\n" + "SKYPANE-SELFTEST v9 start " + CONSOLE_CANARY + "\n"
    return noise + "".join(PRINT_PREFIX + line + "\n" for line in lines)


def test_console_text_reaches_no_request_storage_log_or_page_text_including_a_re_run(
        prepared_server):
    start, server = prepared_server
    run = Run(start(), server)
    page = run.page
    run.scanner.add_canary("console", CONSOLE_CANARY)
    fp.open_page(run.rig)
    repeat = {"fromMs": 150, "everyMs": 400}
    fp.play_console(page, repeat={**repeat, "text": _noisy_block("fail")})
    fp.queue_console(page, repeat={**repeat, "text": _noisy_block("ok")})

    assert fp.choose_port(run.rig, "ready") == "ready"
    assert fp.click_prepare_registered(run.rig) == "done"
    step = '[data-prepare-step="selftest"]'
    page.wait_for_function(
        "() => document.querySelector('%s').dataset.selftestState === 'failed'" % step)
    run.canary(run.written_secret())
    assert fp.console_snapshot(page)["delivered"] > 0, "the frame did print the canary"
    written = len(fp.chip_snapshot(page)["writes"])

    page.click("#prepare-selftest-again")
    page.wait_for_function(
        "(count) => window.__fakeChip.snapshot().writes.length > count", arg=written)
    page.wait_for_function(
        "() => document.querySelector('%s').dataset.selftestState === 'passed'" % step)
    run.scanner.scan_page(page)
    page.click("#prepare-selftest-done")
    page.locator("#prepare-done").wait_for(state="visible")
    run.canary(run.written_secret())

    run.finish()


# ---- the calibration step: no address, secret, pending id or photo ----------------------------

PHOTO_CANARY = "PHOTO-CANARY-9c41e07d5a2b8f36d0"
CALIBRATION_ROUTES = ("/fleet/prepare/calibration", "/fleet/prepare/status")
PHOTO_SELECTOR = "#prepare-calibration-photo"


@pytest.fixture
def calibrating_server(new_context, make_app_server, tmp_path, monkeypatch):
    """(start, server): like `prepared_server`, with the second hardware type switched on and
    one release published for it, so a 7.3 inch frame can be prepared."""
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    files = {}

    def seed(state_dir):
        files.update(fp.seed_state(state_dir, tmp_path))
        built.publish_with_frame_set(state_dir, cal.TAG, cal.SECOND, tmp_path / "second")

    server = make_app_server(seed=seed, env_overrides={
        console_prepare.DEVICE_BASE_URL_ENV: fp.API_BASE, hardware.SECOND_ENV_VAR: "1"})
    return fp.new_rig_factory(new_context, server, tmp_path, files=files), server


def _spellings(mac):
    """Every way a hardware address is written: with colons, in capitals, with hyphens, bare."""
    return {
        "colons": mac, "capitals": mac.upper(), "hyphens": mac.replace(":", "-"),
        "bare": mac.replace(":", "")}


def test_a_seven_inch_flow_through_the_calibration_step_leaves_no_identity_secret_or_photo_anywhere(
        calibrating_server):
    start, server = calibrating_server
    rig = start(cal.MAC, flashMb=cal.flash_mb(server))
    run = Run(rig, server)
    page = run.page
    # The routes the step talks to are watched apart: they are the only requests that must
    # not carry the frame's address, which the check and the commit legitimately do.
    step_scan = scan.LeakScanner(min_chars=10)
    step_scan.watch(page, only=lambda address: any(route in address for route in CALIBRATION_ROUTES))
    for name, spelling in _spellings(cal.MAC).items():
        step_scan.add_canary("address-" + name, spelling)
    run.scanner.add_canary("photo", PHOTO_CANARY)

    fp.open_page(rig, proceed=False)
    page.select_option("#prepare-type", cal.SECOND)
    fp.wait_registered(page, "idle")
    fp.press_continue(page)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare_registered(rig) == "done"
    secret = run.written_secret()
    run.canary(secret)
    for number, value in enumerate((secret, _hash_of(secret)), 1):
        step_scan.add_canary("secret-%d" % number, value)
    (pending,) = fp.pending_rows(server.state_dir, cal.MAC)
    step_scan.add_canary("pending-id", pending["id"])
    # The pending id is a short value: its own scanner watches the rest of the run for it. The
    # finished panel's link to the frame's page is the one place the page names it.
    whole = scan.LeakScanner(min_chars=10)
    whole.watch(page)
    whole.add_canary("pending-id", pending["id"], allow=(scan.DOM_ATTRIBUTE,))

    cal.to_calibration(page)
    cal.wait_mode(rig, frame_calibration.MODE_REQUESTED)
    cal.shown(server)
    cal.wait_calibration(page, "showing")
    page.locator(PHOTO_SELECTOR).set_input_files({
        "name": "frame.jpg", "mimeType": "image/jpeg",
        "buffer": cal.with_comment(cal.good_photo(), PHOTO_CANARY)})
    page.wait_for_function(
        "() => document.getElementById('prepare-calibration-left').value === '40'",
        timeout=cal.WAIT_MS)
    step_scan.scan_page(page, root=cal.STEP)
    page.click("#prepare-calibration-save")
    page.locator("#prepare-done").wait_for(state="visible", timeout=cal.WAIT_MS)
    assert cal.stored(server) == cal.STORED

    assert step_scan.scan_page(page, root=cal.STEP) == [], step_scan.report()
    step_scan.assert_clean()
    # The step's own requests were recorded: the screen was asked for, shown and saved.
    assert len([r for r in step_scan._requests if r.method == "POST"]) >= 2
    (line,) = cal.audit(server)
    for spelling in _spellings(cal.MAC).values():
        assert spelling not in str(dict(line))
    whole.scan_page(page)
    whole.assert_clean()
    run.finish()
