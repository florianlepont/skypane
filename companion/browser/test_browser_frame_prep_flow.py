# SPDX-License-Identifier: AGPL-3.0-only
"""The Prepare a frame page as an administrator moves through it, in a real
Chromium against the real companion routes and a simulated ESP32-S3: a browser
that cannot flash is told so, the three steps follow the flow, one deliberate
click prepares a new frame, a frame the server will not accept is explained and
never touched, the pack capacity is stated, and a failure names its step and offers
a fresh start.

What stays unproven without hardware is Chrome's own Web Serial prompt and a
real USB link."""
import re

import pytest

import fleet_console_support as fx
import frame_prep_browser_support as fp
import skypane_frame_set as built
from companion import auth
from companion.console import prepare as console_prepare
from server import fleet_db, fleet_ops, hardware
from server.firmware import frame_set

pytestmark = pytest.mark.browser

LIVE = hardware.LEGACY_KEY
SECOND = hardware.EVALUATION_KEY
COMMIT = "fetch POST /fleet/prepare/commit"
CHECK = "fetch POST /fleet/prepare/check"
MANIFEST = "fetch GET /fleet/prepare/manifest"
STEPS = ("type", "port", "check")
# The fake port is an own property of navigator; Chromium's is on the prototype.
_REMOVE_SERIAL = "delete navigator.serial; delete Navigator.prototype.serial;"


@pytest.fixture
def start(new_context, app_server_in_process, tmp_path):
    return fp.new_rig_factory(new_context, app_server_in_process, tmp_path)


def _set_language(rig, lang):
    rig.context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": rig.server.base_url()}])


def _active_steps(page):
    return page.locator('.prepare-step[aria-current="step"]').evaluate_all(
        "nodes => nodes.map(node => node.dataset.prepareStep)")


def _step_states(page):
    return page.locator(".prepare-step").evaluate_all(
        "nodes => nodes.map(node => node.dataset.stepState)")


def _text(page, selector):
    return page.locator(selector).inner_text()


def _go_button(page):
    """What the Prepare button is doing, for a failure message that explains itself."""
    return page.evaluate(
        "() => { const go = document.getElementById('prepare-go'); const m = "
        "document.getElementById('prepare'); return [go.hidden, getComputedStyle(go).display, "
        "m.dataset.state, m.dataset.step || '']; }")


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


def _assert_nothing_written(rig):
    page = rig.page
    assert fp.chip_snapshot(page)["writes"] == []
    assert fp.run_resets(page) == 1, "the chip was restarted into its application"
    assert fp.port_is_closed(page)
    assert fp.count_in_trace(page, COMMIT) == 0
    assert page.locator("#prepare-go").is_hidden() or page.locator("#prepare-go").is_disabled()


# ---- a browser that cannot flash ------------------------------------------


@pytest.mark.parametrize("lang, words", (
    ("en", ("cannot flash", "Web Serial", "Chrome", "Edge", "not been tested")),
    ("fr", ("ne peut pas installer", "Web Serial", "Chrome", "Edge", "pas été testés")),
))
def test_unsupported_browser_is_told_plainly_and_nothing_is_attempted(start, lang, words):
    rig = start()
    _set_language(rig, lang)
    rig.context.add_init_script(script=_REMOVE_SERIAL)

    fp.open_page(rig, "unsupported")

    page = rig.page
    alert = _text(page, "#prepare-alert")
    for word in words:
        assert word in alert
    agent = page.evaluate("() => navigator.userAgent")
    assert agent not in page.content()
    assert page.locator("#prepare-alert").get_attribute("role") == "alert"
    assert page.evaluate(
        "() => document.getElementById('prepare-alert').nextElementSibling"
        ".classList.contains('pair-steps')"), "the notice sits above the steps"
    assert _active_steps(page) == ["type"]
    for control in ("#prepare-connect", "#prepare-go", "#prepare-type", "#prepare-release"):
        assert page.locator(control).is_disabled(), control
    asked = [entry for entry in fp.trace(page) if "/fleet/prepare/" in entry or "Port" in entry]
    assert asked == [], "no release file was asked for and no port was requested"
    assert page.locator(".pair-card").count() == 1, "the rest of the page is intact"
    assert rig.watch.page_errors == []


# ---- the three steps ------------------------------------------------------


def test_steps_follow_the_flow(start):
    rig = start()
    page = rig.page
    # The release cannot be loaded: step 1 stays the step in progress.
    page.route("**/fleet/prepare/manifest*", lambda route: route.fulfill(status=500, body="{}"))
    fp.open_page(rig, "failed")
    assert _active_steps(page) == ["type"]
    assert page.locator("#prepare-connect").is_disabled()

    # A type and a release are chosen: Continue still waits for the profile, then step 1
    # stays open until Continue is pressed.
    page.unroute("**/fleet/prepare/manifest*")
    page.select_option("#prepare-release", fp.RELEASE_TAG)
    fp.wait_state(page, "idle")
    assert _active_steps(page) == ["type"]
    assert _step_states(page) == ["current", "later", "later", "later", "later"]
    assert page.locator("#prepare-continue").is_disabled()
    fp.choose_profile(page)
    assert page.locator("#prepare-continue").is_enabled()
    assert page.locator("#prepare-connect").is_hidden()

    # Continue: step 2, with the first step collapsed to its one line and the port control enabled.
    fp.press_continue(page)
    assert _active_steps(page) == ["port"]
    assert _step_states(page) == [
        "done", "current", "later", "later", "later"]
    assert _text(page, "#prepare-summary-type") == "13.3 in frame (EE02), Plane, version %s" % (
        fp.RELEASE_TAG.removeprefix("fw-v"))
    assert page.locator("#prepare-connect").is_enabled()
    assert page.locator("#prepare-go").is_disabled()

    # The chip and the verdict are in: step 3, the first two collapsed.
    assert fp.choose_port(rig, "ready") == "ready"
    assert _active_steps(page) == ["check"]
    assert _step_states(page) == [
        "done", "done", "current", "later", "later"]
    reached = page.locator(".prepare-step").evaluate_all(
        "nodes => nodes.map(node => node.dataset.reached)")
    assert reached == ["true", "true", "true", "false", "false"]
    done_lines = page.locator(".prepare-step__done")
    assert [line.is_visible() for line in done_lines.all()] == [True, True, False, False, False]
    assert _text(page, ".prepare-step[data-prepare-step=port] .prepare-step__done") == (
        "Connection \u00b7 plugged in over USB")
    assert page.locator(".prepare-step[data-prepare-step=check] .pair-step__title").is_visible()
    assert page.locator("#prepare-continue").is_hidden() and page.locator("#prepare-connect").is_hidden()
    assert page.locator("#prepare-facts dt").all_inner_texts() == ["Chip", "Type", "Address"]
    assert page.locator("#prepare-chip").inner_text().startswith("ESP32-S3")

    # A frame is done: the steps stay collapsed and the finished panel takes over.
    assert fp.click_prepare_registered(rig) == "done"
    assert _active_steps(page) == ["selftest"]
    assert _step_states(page) == [
        "done", "done", "done", "current", "later"], "the self-test is listening"
    assert page.locator("#prepare-done").is_hidden(), "the panel waits for the end of step 4"
    page.click("#prepare-selftest-skip")
    page.locator("#prepare-done").wait_for(state="visible")
    assert _step_states(page) == ["done", "done", "done", "done", "done"]
    assert [line.is_visible() for line in done_lines.all()][:3] == [True, True, True]
    assert _text(page, ".prepare-step[data-prepare-step=check] .prepare-step__done") == (
        "Installation \u00b7 version %s written and verified" % fp.RELEASE_TAG.removeprefix("fw-v"))
    assert page.locator("#prepare-done").is_visible()
    assert _text(page, "#prepare-done-title") == "Frame ready"
    assert page.locator("#prepare-label-link").is_visible()
    assert page.locator("#prepare-another").is_visible()
    # Open in Fleet goes to the frame's own Fleet page.
    assert re.fullmatch(r"/fleet\?frame=p_[0-9a-f]+",
                        page.locator("#prepare-open-in-fleet").get_attribute("href"))


def test_back_returns_to_the_previous_step_and_the_flow_runs_again(start):
    rig = start()
    page = rig.page
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    assert _step_states(page) == ["done", "done", "current", "later", "later"]

    # Step 3 back to step 2: the frame is read again from there.
    page.click("#prepare-back-port")
    fp.wait_state(page, "idle")
    assert _step_states(page) == ["done", "current", "later", "later", "later"]
    assert page.locator("#prepare-facts").is_hidden()

    # Step 2 back to step 1: the type and the release can be changed.
    page.click("#prepare-back-type")
    assert _step_states(page) == ["current", "later", "later", "later", "later"]
    assert page.locator("#prepare-release").is_visible()
    assert page.locator("#prepare-continue").is_enabled()

    # Forward again, all the way to a prepared frame.
    fp.press_continue(page)
    assert fp.choose_port(rig, "ready") == "ready"
    assert fp.click_prepare(rig) == "done"


def test_steps_follow_the_flow_try_again_stays_at_step_three_and_keeps_the_release_out_of_reach(start):
    rig = start()
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    assert _active_steps(rig.page) == ["check"]

    # Step 3 has no way to change the release, and a failed frame offers no way back to step 1.
    assert rig.page.locator("#prepare-release").is_hidden()
    fp.flip_digest(rig.page, fp.APP_ADDRESS, 3)
    assert fp.click_prepare(rig) == "failed"
    assert _text(rig.page, "#prepare-alert .pair-alert__title") == "Not prepared"
    assert rig.page.locator("#prepare-retry").is_visible()
    assert rig.page.locator("#prepare-start-over").count() == 0
    assert _active_steps(rig.page) == ["check"]
    assert rig.page.locator("#prepare-release").is_hidden()

    assert fp.choose_port(rig, "ready") == "ready"
    assert _active_steps(rig.page) == ["check"]
    assert rig.page.locator("#prepare-address-row").is_visible()
    assert rig.page.locator("#prepare-alert").is_hidden()
    assert rig.page.locator("#prepare-retry").is_hidden()
    assert rig.page.locator("#prepare-go").is_enabled()


# ---- the address and the one button -----------------------------------------


def test_prepare_button_gate(start):
    rig = start()
    page = rig.page
    # Records the button's state at every change of the page's state.
    page.add_init_script(script="""
      window.addEventListener("DOMContentLoaded", () => {
        const mount = document.getElementById("prepare");
        window.__gate = [];
        new MutationObserver(() => window.__gate.push(
          [mount.dataset.state, document.getElementById("prepare-go").disabled]
        )).observe(mount, { attributes: true, attributeFilter: ["data-state"] });
      });""")
    fp.open_page(rig)
    assert page.locator("#prepare-go").is_disabled(), "no chip has been read"

    assert fp.choose_port(rig, "ready") == "ready"

    assert _text(page, "#prepare-address") == fp.CHIP_MAC
    assert _text(page, "#prepare-type-name") == hardware.REGISTRY[LIVE].label
    buttons = page.get_by_role("button", name="Prepare this frame")
    assert buttons.count() == 1 and buttons.is_enabled()
    typed = page.locator(
        "input:not([type=hidden]):not([id^=prepare-calibration-]), textarea")
    assert typed.evaluate_all("nodes => nodes.map(node => node.id)") == []
    assert fp.chip_snapshot(page)["writes"] == []
    assert fp.count_in_trace(page, COMMIT) == 0

    assert fp.click_prepare(rig) == "done"

    gate = {}
    for state, disabled in page.evaluate("() => window.__gate"):
        gate.setdefault(state, []).append(disabled)
    assert gate["ready"][0] is False, "enabled once the verdict is new"
    for working in ("ready", "writing", "verifying", "registering"):
        assert gate[working][-1] is True, "disabled while a preparation runs: " + working
    for waiting in ("connecting", "checking"):
        assert gate[waiting] == [True] * len(gate[waiting]), waiting
    assert fp.count_in_trace(page, COMMIT) == 1


# ---- frames the server will not accept -----------------------------------------


def _open_second_type(rig_start, server, tmp_path, mac):
    server.apply_env({hardware.SECOND_ENV_VAR: "1"})
    built.publish_with_frame_set(server.state_dir, fp.RELEASE_TAG, SECOND, tmp_path / "second")
    flash = frame_set.manifest(server.state_dir, SECOND, fp.RELEASE_TAG)["chip"]["flash_mb"]
    rig = rig_start(mac, flashMb=flash)
    fp.open_page(rig, proceed=False)
    rig.page.select_option("#prepare-type", SECOND)
    fp.wait_state(rig.page, "idle")
    fp.press_continue(rig.page)
    return rig


@pytest.mark.parametrize("hardware_type", (LIVE, SECOND))
@pytest.mark.parametrize("mac, wording", (
    pytest.param(fx.MAC_PENDING, "already waiting to be paired", id="pending"),
    pytest.param(fx.MAC_OWNED, "already registered", id="owned"),
))
def test_already_registered_alert_offers_no_way_in_only_the_link_to_reset(
        start, app_server_in_process, tmp_path, mac, wording, hardware_type):
    server = app_server_in_process
    if hardware_type == LIVE:
        rig = start(mac)
        fp.open_page(rig)
    else:
        rig = _open_second_type(start, server, tmp_path, mac)
    before = _database(server.state_dir)

    assert fp.choose_port(rig, "refused") == "refused"

    page = rig.page
    alert = page.locator("#prepare-alert")
    assert wording in alert.inner_text() and "Nothing was written" in alert.inner_text()
    assert alert.get_attribute("role") == "alert" and alert.is_visible()
    assert alert.locator("button").count() == 0, "no control in the alert"
    # A pending frame can be reset under any type; a registered frame only
    # under its own, so the link is not offered for it under the other type.
    offered = mac == fx.MAC_PENDING or hardware_type == LIVE
    assert alert.locator("a").count() == (1 if offered else 0)
    page_text = page.locator("main").inner_text()
    assert "Replace" not in page_text and "replace" not in page_text
    assert fx.OWNER_EMAIL not in page.content(), "the owner is never named"
    assert page.locator("#prepare-go").is_hidden(), _go_button(page)
    assert page.locator("#prepare-address-row").is_hidden()
    _assert_nothing_written(rig)
    assert _database(server.state_dir) == before


def test_a_retired_frame_is_refused_in_plain_text_with_no_control(
        start, app_server_in_process):
    """The refusal is words only. An address that is already registered is refused with a link
    to reset it instead (see the already-registered test above)."""
    server = app_server_in_process
    rig = start(fx.MAC_RETIRED)
    fp.open_page(rig)
    before = _database(server.state_dir)

    assert fp.choose_port(rig, "refused") == "refused"

    page = rig.page
    assert "was retired" in _text(page, "#prepare-alert")
    assert page.locator("#prepare-go").is_hidden(), _go_button(page)
    assert page.locator("#prepare-alert").locator("a, button").count() == 0
    _assert_nothing_written(rig)
    assert _database(server.state_dir) == before


def test_refusals_when_the_registry_cannot_be_read_say_nothing_was_written(
        start, monkeypatch):
    def unreadable(*_args, **_kwargs):
        raise fleet_db.FleetDbError("cannot open the registry")

    monkeypatch.setattr(fleet_ops, "prepare_verdict", unreadable)
    rig = start()
    fp.open_page(rig)

    assert fp.choose_port(rig, "failed") == "failed"

    page = rig.page
    check = [r for r in rig.requests if r.url.endswith("/fleet/prepare/check")]
    assert [r.response().status for r in check] == [503]
    alert = _text(page, "#prepare-alert")
    assert "cannot check its registry" in alert and "Nothing was written" in alert
    assert "cannot open" not in page.content()
    assert page.locator("#prepare-retry").is_hidden()
    _assert_nothing_written(rig)


def test_refusals_when_the_session_is_locked_out_show_the_wait(start, monkeypatch):
    monkeypatch.setattr(
        console_prepare, "THROTTLE", console_prepare.RefusalThrottle(1, 300, 40, 900))
    rig = start(fx.MAC_RETIRED)
    fp.open_page(rig)
    assert fp.choose_port(rig, "refused") == "refused"

    assert fp.choose_port(rig, "failed") == "failed"

    page = rig.page
    check = [r for r in rig.requests if r.url.endswith("/fleet/prepare/check")]
    assert [r.response().status for r in check] == [200, 429]
    alert = _text(page, "#prepare-alert")
    wait = int(re.search(r"Wait (\d+) s", alert).group(1))
    assert 0 < wait <= 300 and "Nothing was written" in alert
    assert fp.chip_snapshot(page)["writes"] == []
    assert fp.run_resets(page) == 2
    assert fp.count_in_trace(page, COMMIT) == 0


# ---- the battery pack capacity -----------------------------------------------------


def _expected_capacity(lang):
    capacity = hardware.get_profile(LIVE).pack.nominal_mah
    if lang == "fr":
        return format(capacity, ",").replace(",", "\u202f") + "\u00a0mAh"
    return format(capacity, ",") + " mAh"


@pytest.mark.parametrize("lang", ("en", "fr"))
def test_the_recorded_pack_capacity_is_stated_and_no_note_is_offered(start, lang):
    rig = start()
    _set_language(rig, lang)
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    assert rig.page.locator("#prepare-note").count() == 0

    assert fp.click_prepare(rig) == "done"

    page = rig.page
    assert _expected_capacity(lang) in _text(page, "#prepare-done-pack")
    assert page.locator("#prepare-done-note").count() == 0
    commit = [r for r in rig.requests if r.url.endswith("/fleet/prepare/commit")]
    assert "note=" not in commit[0].post_data
    (record,) = fp.prepared_records(rig.server.state_dir)
    assert record.pack_nominal_mah == hardware.get_profile(LIVE).pack.nominal_mah


# ---- a failure names its step and starts again ----------------------------------

_WRITE, _VERIFY, _COMMIT = "write", "verify", "commit"
_FAILURES = (
    (_WRITE, "en", "Writing to the frame failed"),
    (_WRITE, "fr", "L’écriture sur le cadre a échoué"),
    (_VERIFY, "en", "does not match the file that was written (app)"),
    (_VERIFY, "fr", "ne correspond pas au fichier écrit (app)"),
    (_COMMIT, "en", "could not be registered"),
    (_COMMIT, "fr", "pas pu être enregistré"),
)


def _make_it_fail(rig, how):
    page = rig.page
    if how == _WRITE:
        fp.drop_link_after(page, 200)
    elif how == _VERIFY:
        fp.flip_digest(page, fp.APP_ADDRESS, 3)
    else:
        page.route("**/fleet/prepare/commit", lambda route: route.fulfill(status=500, body="{}"))


def _repair(rig, how):
    if how == _WRITE:
        fp.reconnect_cable(rig.page)
    elif how == _COMMIT:
        rig.page.unroute("**/fleet/prepare/commit")


@pytest.mark.parametrize("how, lang, wording", _FAILURES)
def test_failures_in_words_and_try_again_starts_from_a_fresh_secret(start, how, lang, wording):
    rig = start()
    _set_language(rig, lang)
    fp.open_page(rig)
    assert fp.choose_port(rig, "ready") == "ready"
    _make_it_fail(rig, how)

    assert fp.click_prepare(rig) == "failed"

    page = rig.page
    assert wording in _text(page, "#prepare-alert")
    assert _active_steps(page) == ["check"]
    retry = page.locator("#prepare-retry")
    assert retry.is_visible() and retry.inner_text() == (
        "Try again" if lang == "en" else "Réessayer")
    assert page.locator("#prepare-go").is_disabled()
    assert fp.pending_rows(rig.server.state_dir, fp.CHIP_MAC) == []
    first = fp.random_log(page)[0]

    _repair(rig, how)
    retry.click()
    assert fp.wait_state(page, "ready") == "ready"
    assert page.locator("#prepare-alert").is_hidden()
    assert retry.is_hidden()
    assert fp.click_prepare(rig) == "done"

    second = fp.chip_secret_items(page)[0].value
    assert second != first and second in fp.random_log(page)
    rows = fp.pending_rows(rig.server.state_dir, fp.CHIP_MAC)
    assert len(rows) == 1 and rows[0]["secret_sha256"] == fp.sha256_hex(second.encode("ascii"))
