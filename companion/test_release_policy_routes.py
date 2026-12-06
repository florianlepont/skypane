# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator's release brakes over real HTTP: promote (after a
confirmation page), cancel the promotion, pause, resume and mark critical.
Every route is refused to anyone who is not an administrator, needs the
anti-forgery token, writes one Activity row and answers a bad request with a
named, graceful refusal and no change to the registry.
"""
import json
import os
import re
import urllib.parse

import pytest

import fleet_console_support as fx
import release_policy_support as rps
from skypane_two_device_fleet import seed_two_device_fleet

from companion import prefs
from companion.pages import release_policy_card as card
from companion_app_server import http_request
from server import device_config, hardware
from server.firmware import registry as firmware_registry

LEGACY = hardware.LEGACY_KEY
SIM = hardware.SIM_CLONE_KEY
OLD = "fw-v1.1.0"
NEW = "fw-v1.2.0"
NOTE = "Improve Wi-Fi reading and clearer health log"
ROUTES = (
    card.RECOMMEND_ROUTE, card.CLEAR_ROUTE, card.PAUSE_ROUTE, card.RESUME_ROUTE,
    card.CRITICAL_ROUTE, card.RETRY_ROUTE)


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    rps.publish(server.state_dir, OLD, notes=["older release"])
    rps.publish(server.state_dir, NEW, notes=[NOTE, "second note"])
    return server, fx.admin_cookie(server.state_dir)


def _flash_page(server, cookie, headers):
    """The release policy page as the redirect's flash shows it."""
    pair = rps.flash_cookie(headers)
    assert pair is not None, headers
    return fx.get(server, "%s; %s" % (cookie, pair), card.PAGE_ROUTE)[2]


def _recommend(server, cookie, version=NEW, confirm=True, **extra):
    form = {"version": version, **extra}
    if confirm:
        form["confirm"] = "yes"
    return fx.post(server, cookie, card.RECOMMEND_ROUTE, form)


def _rows(server, action):
    return fx.audit_rows(server.state_dir, action)


# --- access ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", ROUTES)
def test_a_plain_user_changes_nothing_on_any_route(rig, path):
    server, _admin = rig
    before = rps.registry_bytes(server.state_dir)
    user = fx.user_cookie(server.state_dir)
    status, _headers, body = fx.post(
        server, user, path, {"version": NEW, "confirm": "yes", "critical": "on"})
    assert status in (403, 404), body[:200]
    assert rps.registry_bytes(server.state_dir) == before
    assert not [row for row in fx.audit_rows(server.state_dir) if row["action"].startswith("release.")]


@pytest.mark.parametrize("path", ROUTES)
def test_a_post_without_the_token_is_refused_and_changes_nothing(rig, path):
    server, admin = rig
    before = rps.registry_bytes(server.state_dir)
    status, _headers, _body = http_request(
        server.url(path), "POST",
        data=urllib.parse.urlencode({"version": NEW, "confirm": "yes"}).encode(),
        cookie=admin)
    assert status in (400, 403)
    assert rps.registry_bytes(server.state_dir) == before


def test_the_page_is_for_administrators_only(rig):
    server, _admin = rig
    user = fx.user_cookie(server.state_dir)
    assert fx.get(server, user, card.PAGE_ROUTE)[0] in (403, 404)
    assert fx.get(server, None, card.PAGE_ROUTE)[0] == 303


# --- promote ----------------------------------------------------------------------------


def test_promote_without_confirmation_asks_first_and_stores_nothing(rig):
    server, admin = rig
    before = rps.registry_bytes(server.state_dir)
    status, _headers, body = _recommend(server, admin, confirm=False)
    assert status == 200
    assert "Promote %s?" % NEW in body
    assert NOTE in body
    assert 'name="confirm" value="yes"' in body
    assert 'name="csrf_token"' in body
    assert rps.registry_bytes(server.state_dir) == before
    assert _rows(server, "release.recommend") == []


def test_the_confirmation_page_has_no_note_field(rig):
    server, admin = rig
    body = _recommend(server, admin, confirm=False)[2]
    assert "<textarea" not in body
    names = set(re.findall(r'<input[^>]*name="([^"]+)"', body))
    assert names <= {"version", "confirm", "critical", "hardware_type", "csrf_token"}, names


def test_promote_stores_the_pointer_with_the_release_note_and_an_activity_row(rig):
    server, admin = rig
    status, headers, _body = _recommend(server, admin)
    assert status == 303 and headers["Location"] == card.page_route(LEGACY)
    pointer = rps.policy_of(server.state_dir)["recommended"]
    assert pointer["version"] == NEW and pointer["critical"] is False
    assert pointer["summary"] == {"en": NOTE, "fr": NOTE}
    rows = _rows(server, "release.recommend")
    assert len(rows) == 1 and rows[0]["outcome"] == "ok"
    assert rows[0]["target_id"] == LEGACY and NEW in rows[0]["detail"]
    assert "Release promoted" in _flash_page(server, admin, headers)


def test_the_note_is_never_taken_from_the_request(rig):
    server, admin = rig
    _recommend(server, admin, summary_en="typed by hand", summary_fr="saisi à la main",
               note="typed by hand")
    assert rps.policy_of(server.state_dir)["recommended"]["summary"] == {"en": NOTE, "fr": NOTE}


def test_a_long_release_note_is_cut_and_stripped_of_control_characters(app_server_in_process):
    server = app_server_in_process
    rps.publish(server.state_dir, NEW, notes=["a\x07b" + "x" * 400])
    _recommend(server, fx.admin_cookie(server.state_dir))
    stored = rps.policy_of(server.state_dir)["recommended"]["summary"]["en"]
    assert stored.startswith("ab") and "\x07" not in stored and 100 < len(stored) <= 300


def test_promote_as_critical_stores_the_flag_and_the_confirmation_says_what_stays(rig):
    server, admin = rig
    page = _recommend(server, admin, confirm=False, critical="on")[2]
    assert "never on a low battery or in quiet hours" in page
    assert 'name="critical" value="on"' in page
    _recommend(server, admin, critical="on")
    assert rps.policy_of(server.state_dir)["recommended"]["critical"] is True


def test_the_confirmation_counts_frames_by_mode(app_server_in_process, monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    server = app_server_in_process
    fleet = seed_two_device_fleet(server.state_dir, with_landscape=True)
    sim = hardware.SIM_CLONE_KEY
    rps.publish(server.state_dir, NEW, notes=[NOTE], hardware_type=sim)
    report = {fleet.dev_a.mac: "fw-v1.1.0", fleet.dev_b.mac: "fw-v1.1.0"}
    document = {"schema": 1, "next_seq": 3, "devices": {
        mac: {"fw_version": version, "reported_at": rps.NOW, "events": [], "hardware_type": sim}
        for mac, version in report.items()}}
    with open(firmware_registry.device_report_path(server.state_dir), "w") as fh:
        json.dump(document, fh)
    device_config.save_device_config(fleet.dev_b.state_dir, update_mode="ask")
    admin = fx.admin_cookie(server.state_dir)
    page = fx.post(server, admin, card.RECOMMEND_ROUTE, {
        "version": NEW, "hardware_type": sim})[2]
    assert "Install on their own: 1" in page
    assert "Will be asked first: 1" in page
    assert fleet.dev_a.mac not in page and fleet.dev_b.mac not in page


@pytest.mark.parametrize("version", [
    "<script>alert(1)</script>", "fw-v1.2.0" + "0" * 31, "", "not-a-version", "../../etc"])
def test_a_malformed_version_is_refused_before_anything_renders(rig, version):
    server, admin = rig
    before = rps.registry_bytes(server.state_dir)
    for confirm in (False, True):
        status, headers, body = _recommend(server, admin, version=version, confirm=confirm)
        assert status == 303 and headers["Location"] == card.PAGE_ROUTE
        assert "<script>alert" not in body
        page = _flash_page(server, admin, headers)
        assert "That request was not valid" in page and "<script>alert" not in page
    assert rps.registry_bytes(server.state_dir) == before


def test_a_hardware_type_that_is_not_available_is_refused(rig):
    server, admin = rig
    before = rps.registry_bytes(server.state_dir)
    status, headers, _body = _recommend(server, admin, hardware_type=hardware.SIM_CLONE_KEY)
    assert status == 303
    assert "That request was not valid" in _flash_page(server, admin, headers)
    assert rps.registry_bytes(server.state_dir) == before


def _refusal_rig(server, kind):
    state_dir = server.state_dir
    if kind == "bench":
        rps.publish(state_dir, "fw-v1.3.0-bench1", bench=True)
        return "fw-v1.3.0-bench1", "A bench build cannot be promoted"
    if kind == "below_floor":
        rps.set_floor(state_dir, "fw-v1.2.0")
        return OLD, "below the oldest version"
    if kind == "paused":
        firmware_registry.pause_release(state_dir, NEW, now=rps.NOW)
        return NEW, "Resume it before promoting it"
    if kind == "image_missing":
        release = next(
            r for r in firmware_registry.load_registry(state_dir)["releases"]
            if r["version"] == NEW)
        os.remove(firmware_registry.firmware_image_path(state_dir, release["sha256"]))
        return NEW, "is missing on the server"
    return "fw-v1.9.9", "not published for this hardware type"


@pytest.mark.parametrize("kind", ["unknown", "bench", "below_floor", "paused", "image_missing"])
def test_a_refused_promotion_shows_the_named_error_and_stores_nothing(rig, kind):
    server, admin = rig
    version, sentence = _refusal_rig(server, kind)
    before = rps.registry_bytes(server.state_dir)
    status, headers, _body = _recommend(server, admin, version=version)
    assert status == 303 and headers["Location"] == card.page_route(LEGACY)
    assert sentence in _flash_page(server, admin, headers)
    assert rps.registry_bytes(server.state_dir) == before
    rows = _rows(server, "release.recommend")
    assert [row["outcome"] for row in rows] == ["failed"]


@pytest.mark.parametrize("kind", ["unknown", "bench", "below_floor", "paused"])
def test_a_release_that_cannot_be_promoted_gets_no_confirmation_page(rig, kind):
    server, admin = rig
    version, sentence = _refusal_rig(server, kind)
    status, headers, _body = _recommend(server, admin, version=version, confirm=False)
    assert status == 303
    assert sentence in _flash_page(server, admin, headers)


def test_a_summary_longer_than_the_limit_never_reaches_the_registry(rig):
    server, admin = rig
    _recommend(server, admin, summary_en="e" * 301)
    stored = rps.policy_of(server.state_dir)["recommended"]["summary"]
    assert len(stored["en"]) <= 300 and "e" * 301 not in stored["en"]


# --- cancel the promotion -------------------------------------------------------------------


def test_cancelling_the_promotion_clears_it_in_one_click_and_is_audited(rig):
    server, admin = rig
    _recommend(server, admin)
    status, headers, _body = fx.post(server, admin, card.CLEAR_ROUTE, {})
    assert status == 303 and headers["Location"] == card.page_route(LEGACY)
    assert rps.policy_of(server.state_dir)["recommended"] is None
    rows = _rows(server, "release.recommend_clear")
    assert [row["outcome"] for row in rows] == ["ok"]
    assert "Promotion cancelled" in _flash_page(server, admin, headers)


def test_cancelling_when_nothing_is_promoted_is_not_an_error(rig):
    server, admin = rig
    status, headers, _body = fx.post(server, admin, card.CLEAR_ROUTE, {})
    assert status == 303
    assert [row["outcome"] for row in _rows(server, "release.recommend_clear")] == ["ok"]
    assert "Promotion cancelled" in _flash_page(server, admin, headers)


# --- pause ----------------------------------------------------------------------------


def test_pause_is_one_click_while_a_frame_runs_an_older_release(rig):
    server, admin = rig
    _recommend(server, admin)
    document = {"schema": 1, "next_seq": 2, "devices": {"dev1": {
        "fw_version": OLD, "reported_at": rps.NOW, "events": []}}}
    with open(firmware_registry.device_report_path(server.state_dir), "w") as fh:
        json.dump(document, fh)
    status, headers, _body = fx.post(server, admin, card.PAUSE_ROUTE, {"version": NEW})
    assert status == 303 and headers["Location"] == card.page_route(LEGACY)
    paused = rps.policy_of(server.state_dir)["paused"]
    assert paused[NEW]["by"] == "admin" and paused[NEW]["reason"] == "admin"
    rows = _rows(server, "release.pause")
    assert [row["outcome"] for row in rows] == ["ok"] and NEW in rows[0]["detail"]
    assert "Release paused" in _flash_page(server, admin, headers)


def test_pausing_an_unknown_or_already_paused_release_is_named(rig):
    server, admin = rig
    status, headers, _body = fx.post(server, admin, card.PAUSE_ROUTE, {"version": "fw-v1.9.9"})
    assert "not published for this hardware type" in _flash_page(server, admin, headers)
    fx.post(server, admin, card.PAUSE_ROUTE, {"version": NEW})
    status, headers, _body = fx.post(server, admin, card.PAUSE_ROUTE, {"version": NEW})
    assert status == 303 and "Already paused" in _flash_page(server, admin, headers)
    outcomes = [row["outcome"] for row in _rows(server, "release.pause")]
    assert outcomes == ["failed", "ok", "failed"]


# --- resume ----------------------------------------------------------------------------


def _breaker_pause(server):
    firmware_registry.pause_release(
        server.state_dir, NEW, now=rps.NOW, by="breaker", reason="early_failures", frames=3)


def test_resume_asks_first_and_says_what_a_breaker_pause_clears(rig):
    server, admin = rig
    _breaker_pause(server)
    before = rps.registry_bytes(server.state_dir)
    status, _headers, page = fx.post(server, admin, card.RESUME_ROUTE, {"version": NEW})
    assert status == 200
    assert "Resume %s?" % NEW in page
    assert "clears that failure evidence" in page
    assert rps.registry_bytes(server.state_dir) == before
    assert _rows(server, "release.resume") == []


def test_resume_of_an_administrator_pause_does_not_mention_failure_evidence(rig):
    server, admin = rig
    firmware_registry.pause_release(server.state_dir, NEW, now=rps.NOW)
    page = fx.post(server, admin, card.RESUME_ROUTE, {"version": NEW})[2]
    assert "Resume %s?" % NEW in page and "failure evidence" not in page


def test_a_confirmed_resume_lifts_the_pause_and_clears_the_breaker_evidence(rig):
    server, admin = rig
    _breaker_pause(server)
    status, headers, _body = fx.post(
        server, admin, card.RESUME_ROUTE, {"version": NEW, "confirm": "yes"})
    assert status == 303 and headers["Location"] == card.page_route(LEGACY)
    assert rps.policy_of(server.state_dir)["paused"] == {}
    assert [row["outcome"] for row in _rows(server, "release.resume")] == ["ok"]
    assert "Release resumed" in _flash_page(server, admin, headers)


def test_resuming_a_release_that_is_not_paused_is_named_and_audited_as_failed(rig):
    server, admin = rig
    status, headers, _body = fx.post(
        server, admin, card.RESUME_ROUTE, {"version": NEW, "confirm": "yes"})
    assert status == 303 and "Not paused" in _flash_page(server, admin, headers)
    assert [row["outcome"] for row in _rows(server, "release.resume")] == ["failed"]
    status, headers, _body = fx.post(server, admin, card.RESUME_ROUTE, {"version": NEW})
    assert status == 303 and "Not paused" in _flash_page(server, admin, headers)


# --- critical ---------------------------------------------------------------------------


def test_turning_critical_on_asks_first_and_says_battery_and_quiet_hours_still_apply(rig):
    server, admin = rig
    _recommend(server, admin)
    before = rps.registry_bytes(server.state_dir)
    status, _headers, page = fx.post(
        server, admin, card.CRITICAL_ROUTE, {"version": NEW, "critical": "on"})
    assert status == 200
    assert "Mark %s as critical?" % NEW in page
    assert "never on a low battery or in quiet hours" in page
    assert rps.registry_bytes(server.state_dir) == before


def test_a_confirmed_critical_is_stored_and_turning_it_off_needs_no_confirmation(rig):
    server, admin = rig
    _recommend(server, admin)
    status, headers, _body = fx.post(
        server, admin, card.CRITICAL_ROUTE, {"version": NEW, "critical": "on", "confirm": "yes"})
    assert status == 303 and rps.policy_of(server.state_dir)["recommended"]["critical"] is True
    assert "Release marked critical" in _flash_page(server, admin, headers)
    status, headers, _body = fx.post(
        server, admin, card.CRITICAL_ROUTE, {"version": NEW, "critical": "off"})
    assert status == 303 and rps.policy_of(server.state_dir)["recommended"]["critical"] is False
    assert "Release no longer critical" in _flash_page(server, admin, headers)
    rows = _rows(server, "release.critical")
    assert [row["outcome"] for row in rows] == ["ok", "ok"]
    assert '"critical": true' in rows[0]["detail"] and '"critical": false' in rows[1]["detail"]


def test_critical_on_a_release_that_is_not_promoted_is_named(rig):
    server, admin = rig
    _recommend(server, admin)
    status, headers, _body = fx.post(
        server, admin, card.CRITICAL_ROUTE, {"version": OLD, "critical": "on", "confirm": "yes"})
    assert status == 303 and "Only the promoted release" in _flash_page(server, admin, headers)
    assert [row["outcome"] for row in _rows(server, "release.critical")] == ["failed"]
    assert rps.policy_of(server.state_dir)["recommended"]["critical"] is False


# --- a registry that cannot be written ------------------------------------------------------


@pytest.mark.parametrize("path,function,form", [
    (card.RECOMMEND_ROUTE, "set_recommended", {"version": NEW, "confirm": "yes"}),
    (card.CLEAR_ROUTE, "clear_recommended", {}),
    (card.PAUSE_ROUTE, "pause_release", {"version": NEW}),
    (card.RESUME_ROUTE, "resume_release", {"version": NEW, "confirm": "yes"}),
    (card.CRITICAL_ROUTE, "set_critical", {"version": NEW, "critical": "off"}),
    (card.RETRY_ROUTE, "reset_attempts", {"version": NEW, "frame": "{frame}"}),
])
def test_a_registry_failure_shows_the_generic_failure_and_audits_it(rig, monkeypatch, path, function, form):
    server, admin = rig
    if path == card.RETRY_ROUTE:
        server, admin, fleet = _retry_rig(server, monkeypatch)
        form = dict(form, frame=fleet.dev_a.id, hardware_type=SIM)

    def broken(*_args, **_kwargs):
        raise TimeoutError("lock")

    monkeypatch.setattr(firmware_registry, function, broken)
    status, headers, _body = fx.post(server, admin, path, form)
    assert status == 303
    assert "Release change failed" in _flash_page(server, admin, headers)
    action = {
        card.RECOMMEND_ROUTE: "release.recommend", card.CLEAR_ROUTE: "release.recommend_clear",
        card.PAUSE_ROUTE: "release.pause", card.RESUME_ROUTE: "release.resume",
        card.CRITICAL_ROUTE: "release.critical", card.RETRY_ROUTE: "release.retry"}[path]
    assert [row["outcome"] for row in _rows(server, action)] == ["failed"]


# --- retry this frame -------------------------------------------------------------------------


def _write_report(state_dir, running):
    document = {"schema": 1, "next_seq": 40, "devices": {
        mac: {"fw_version": version, "reported_at": rps.NOW, "events": [], "hardware_type": SIM}
        for mac, version in running.items()}}
    with open(firmware_registry.device_report_path(state_dir), "w") as fh:
        json.dump(document, fh)


def _set_attempts(state_dir, version, mac, attempts):
    path = firmware_registry.registry_path(state_dir, SIM)
    with open(path) as fh:
        document = json.load(fh)
    document["policy"]["devices"].setdefault(version, {})[mac] = {
        "attempts": attempts, "last_token": "fail-hash", "last_at": rps.NOW,
        "installed_at": None}
    with open(path, "w") as fh:
        json.dump(document, fh)


def _attempts_of(state_dir, version, mac):
    rows = rps.policy_of(state_dir, SIM)["devices"].get(version, {})
    return rows[mac]["attempts"] if mac in rows else None


def _retry_rig(server, monkeypatch):
    """Two frames of one type that both used their three attempts on the
    promoted release, plus a frame of another type."""
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    fleet = seed_two_device_fleet(server.state_dir, with_landscape=True)
    rps.publish(server.state_dir, OLD, notes=["older"], hardware_type=SIM)
    rps.publish(server.state_dir, NEW, notes=[NOTE], hardware_type=SIM)
    assert firmware_registry.set_recommended(
        server.state_dir, NEW, now=rps.NOW, hardware_type=SIM, summary_en=NOTE,
        summary_fr=NOTE) == "recommended"
    _write_report(server.state_dir, {fleet.dev_a.mac: OLD, fleet.dev_b.mac: OLD})
    _set_attempts(server.state_dir, NEW, fleet.dev_a.mac, 3)
    _set_attempts(server.state_dir, NEW, fleet.dev_b.mac, 3)
    return server, fx.admin_cookie(server.state_dir), fleet


@pytest.fixture
def retry_rig(app_server_in_process, monkeypatch):
    return _retry_rig(app_server_in_process, monkeypatch)


def _retry(server, cookie, frame, version=NEW, hardware_type=SIM):
    return fx.post(server, cookie, card.RETRY_ROUTE, {
        "frame": frame, "version": version, "hardware_type": hardware_type})


def test_retry_gives_that_frame_its_attempts_back_and_nobody_elses(retry_rig):
    server, admin, fleet = retry_rig
    status, headers, _body = _retry(server, admin, fleet.dev_a.id)
    assert status == 303 and headers["Location"] == card.page_route(SIM)
    assert _attempts_of(server.state_dir, NEW, fleet.dev_a.mac) is None
    assert _attempts_of(server.state_dir, NEW, fleet.dev_b.mac) == 3
    page = _flash_page(server, admin, headers)
    assert "Attempts reset" in page
    assert fleet.dev_a.mac not in page and fleet.dev_b.mac not in page


def test_after_a_retry_the_frame_leaves_the_block_and_the_other_stays(retry_rig):
    server, admin, fleet = retry_rig
    _retry(server, admin, fleet.dev_a.id)
    page = fx.get(server, admin, card.PAGE_ROUTE)[2]
    assert "href=\"/fleet?frame=%s&amp;view=versions\"" % fleet.dev_b.id in page
    assert "href=\"/fleet?frame=%s&amp;view=versions\"" % fleet.dev_a.id not in page


def test_retry_writes_one_activity_row_with_the_version_and_the_frame(retry_rig):
    server, admin, fleet = retry_rig
    _retry(server, admin, fleet.dev_a.id)
    rows = _rows(server, "release.retry")
    assert len(rows) == 1 and rows[0]["outcome"] == "ok" and rows[0]["target_id"] == SIM
    detail = json.loads(rows[0]["detail"])
    assert detail == {"version": NEW, "frame": fleet.dev_a.id}
    assert fleet.dev_a.mac not in rows[0]["detail"]


@pytest.mark.parametrize("which", ["unknown", "malformed", "empty", "other_type", "live"])
def test_a_frame_that_is_not_a_frame_of_that_type_is_named_and_nothing_changes(retry_rig, which):
    server, admin, fleet = retry_rig
    frame = {
        "unknown": "d_00000000", "malformed": "../../etc/passwd", "empty": "",
        "other_type": fleet.landscape.id, "live": fleet.live.id}[which]
    before = rps.registry_bytes(server.state_dir, SIM)
    status, headers, _body = _retry(server, admin, frame)
    assert status == 303
    assert "Frame not found" in _flash_page(server, admin, headers)
    assert rps.registry_bytes(server.state_dir, SIM) == before
    rows = _rows(server, "release.retry")
    assert [row["outcome"] for row in rows] == ["failed"]
    assert "passwd" not in rows[0]["detail"]


def test_a_frame_with_attempts_left_has_nothing_to_retry(retry_rig):
    server, admin, fleet = retry_rig
    _set_attempts(server.state_dir, NEW, fleet.dev_a.mac, 2)
    before = rps.registry_bytes(server.state_dir, SIM)
    status, headers, _body = _retry(server, admin, fleet.dev_a.id)
    assert status == 303 and "Nothing to retry" in _flash_page(server, admin, headers)
    assert rps.registry_bytes(server.state_dir, SIM) == before
    assert [row["outcome"] for row in _rows(server, "release.retry")] == ["failed"]


def test_a_retry_on_another_release_than_the_one_used_up_changes_nothing(retry_rig):
    server, admin, fleet = retry_rig
    _set_attempts(server.state_dir, OLD, fleet.dev_a.mac, 1)
    before = rps.registry_bytes(server.state_dir, SIM)
    status, headers, _body = _retry(server, admin, fleet.dev_a.id, version=OLD)
    assert status == 303 and "Nothing to retry" in _flash_page(server, admin, headers)
    assert rps.registry_bytes(server.state_dir, SIM) == before


@pytest.mark.parametrize("version", ["<script>alert(1)</script>", "", "../../x", "fw-v1.2.0" + "0" * 40])
def test_a_malformed_version_on_retry_is_refused_before_anything_renders(retry_rig, version):
    server, admin, fleet = retry_rig
    before = rps.registry_bytes(server.state_dir, SIM)
    status, headers, body = _retry(server, admin, fleet.dev_a.id, version=version)
    assert status == 303 and "<script>alert" not in body
    page = _flash_page(server, admin, headers)
    assert "That request was not valid" in page and "<script>alert" not in page
    assert rps.registry_bytes(server.state_dir, SIM) == before


def test_a_retry_aimed_at_a_type_that_is_not_available_is_refused(retry_rig):
    server, admin, fleet = retry_rig
    before = rps.registry_bytes(server.state_dir, SIM)
    status, headers, _body = _retry(server, admin, fleet.dev_a.id, hardware_type="no-such-type")
    assert status == 303 and "That request was not valid" in _flash_page(server, admin, headers)
    assert rps.registry_bytes(server.state_dir, SIM) == before
