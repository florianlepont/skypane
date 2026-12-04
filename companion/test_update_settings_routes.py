# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's Updates settings over real HTTP (the Frame settings page, its two
actions and the retired Update page address): who may open
the page, who may switch a frame's automatic updates or accept the offered
release, that each action changes only the frame named in the address, and
that a refused value changes nothing.
"""
import pytest

import update_settings_support as uss

PAGE = "/frame-settings"
RETIRED_PAGE = "/update-settings"
MODE = "/update-settings/mode"
ACCEPT = "/update-settings/accept"
CANCEL = "/update-settings/cancel"


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    yield built
    built.server.stop()


# --- the page ----------------------------------------------------------------------------


@pytest.mark.parametrize("who", ["owner", "co", "admin"])
def test_the_page_opens_for_everyone_who_can_reach_the_frame(rig, who):
    status, _headers, body = rig.get(who, rig.path(PAGE))
    assert status == 200
    assert "Update" in body


def test_a_person_without_access_to_the_frame_gets_the_unknown_page_answer(rig):
    unknown = rig.get("stranger", "/no-such-page-anywhere")
    status, _headers, body = rig.get("stranger", rig.path(PAGE))
    assert (status, body) == (unknown[0], unknown[2])


def test_an_anonymous_visitor_is_sent_to_sign_in(rig):
    import companion_app_server as cas
    status, headers, _body = cas.http_request(rig.server.url(rig.path(PAGE)))
    assert status == 303
    assert headers["Location"].startswith("/login")


def test_the_retired_update_page_address_sends_each_person_to_the_frames_settings(rig):
    for who in ("owner", "co", "admin"):
        status, headers, _body = rig.get(who, rig.path(RETIRED_PAGE))
        assert (status, headers["Location"]) == (303, rig.path(PAGE)), who
    unknown = rig.get("stranger", "/no-such-page-anywhere")
    status, _headers, body = rig.get("stranger", rig.path(RETIRED_PAGE))
    assert (status, body) == (unknown[0], unknown[2])


# --- the mode switch ---------------------------------------------------------------------


def test_switching_automatic_updates_off_stores_ask_for_that_frame_only(rig):
    status, headers, _body = rig.post("owner", rig.path(MODE), {"mode": "ask"})
    assert status == 303
    assert headers["Location"].startswith(rig.path(PAGE))
    assert rig.config()["update_mode"] == "ask"
    assert rig.config(rig.seed.live_id)["update_mode"] == "auto"


def test_switching_automatic_updates_on_clears_the_acceptance(rig):
    rig.promote()
    rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)
    status, _headers, _body = rig.post("owner", rig.path(MODE), {"mode": "auto"})
    assert status == 303
    cfg = rig.config()
    assert cfg["update_mode"] == "auto" and cfg["update_accepted_version"] is None


def test_a_co_manager_and_an_administrator_may_switch_the_mode(rig):
    assert rig.post("co", rig.path(MODE), {"mode": "ask"})[0] == 303
    assert rig.config()["update_mode"] == "ask"
    assert rig.post("admin", rig.path(MODE), {"mode": "auto"})[0] == 303
    assert rig.config()["update_mode"] == "auto"


@pytest.mark.parametrize("value", ["never", "", "ASK", "ask ", "auto,ask"])
def test_a_mode_outside_the_two_values_is_refused_and_nothing_is_saved(rig, value):
    rig.save_config(update_mode="ask")
    before = rig.config()
    status, headers, _body = rig.post("owner", rig.path(MODE), {"mode": value})
    assert status == 303
    assert "flash=" in headers["Location"]
    assert rig.config() == before


def test_a_missing_mode_is_refused_and_nothing_is_saved(rig):
    status, _headers, _body = rig.post("owner", rig.path(MODE), {})
    assert status == 303
    assert rig.config()["update_mode"] == "auto"


def test_the_mode_post_needs_the_anti_forgery_token(rig):
    import companion_app_server as cas
    cookie = rig.cookies["owner"]
    status, _headers, _body = cas.http_request(
        rig.server.url(rig.path(MODE)), "POST", data=b"mode=ask", cookie=cookie,
        extra_headers={"Origin": rig.server.base_url()})
    assert status in (400, 403)
    assert rig.config()["update_mode"] == "auto"


def test_a_stranger_cannot_change_the_mode_of_someone_elses_frame(rig):
    status, _headers, _body = rig.post("stranger", rig.path(MODE), {"mode": "ask"})
    assert status == 404
    assert rig.config()["update_mode"] == "auto"


def test_the_address_names_the_frame_that_changes(rig):
    rig.post("admin", rig.path(MODE, rig.seed.live_id), {"mode": "ask"})
    assert rig.config(rig.seed.live_id)["update_mode"] == "ask"
    assert rig.config()["update_mode"] == "auto"


def test_an_administrator_coming_from_the_versions_view_returns_there(rig):
    status, headers, _body = rig.post(
        "admin", rig.path(MODE), {"mode": "ask", "view": "versions"})
    assert status == 303
    assert headers["Location"].startswith("/fleet?frame=%s&view=versions" % rig.device_id)


def test_a_person_who_is_not_an_administrator_never_lands_on_the_console(rig):
    status, headers, _body = rig.post("owner", rig.path(MODE), {"mode": "ask", "view": "versions"})
    assert status == 303
    assert headers["Location"].startswith(rig.path(PAGE))


# --- accepting the offered release -------------------------------------------------------


def _ask_with_offer(rig):
    rig.promote()
    rig.save_config(update_mode="ask")


def test_accepting_the_offered_release_stores_it_for_that_frame(rig):
    _ask_with_offer(rig)
    status, headers, _body = rig.post("owner", rig.path(ACCEPT), {"version": uss.NEW})
    assert status == 303
    assert headers["Location"].startswith(rig.path(PAGE))
    assert rig.config()["update_accepted_version"] == uss.NEW
    assert rig.config()["update_mode"] == "ask"
    assert rig.config(rig.seed.live_id)["update_accepted_version"] is None


def test_a_co_manager_may_accept(rig):
    _ask_with_offer(rig)
    assert rig.post("co", rig.path(ACCEPT), {"version": uss.NEW})[0] == 303
    assert rig.config()["update_accepted_version"] == uss.NEW


@pytest.mark.parametrize("version", [
    uss.OLD, "fw-v9.9.9", "<b>", "fw-v1.1.0 ", "", "x" * 40, "fw-v1.1.0\nfw-v1.0.0"])
def test_a_version_that_is_not_the_offered_release_stores_nothing(rig, version):
    _ask_with_offer(rig)
    status, headers, _body = rig.post("owner", rig.path(ACCEPT), {"version": version})
    assert status == 303
    assert "flash=" in headers["Location"]
    assert rig.config()["update_accepted_version"] is None


def test_a_stale_version_after_the_pointer_moved_stores_nothing(rig):
    _ask_with_offer(rig)
    uss.rps.publish(rig.state_dir, "fw-v1.2.0", hardware_type=uss.LEGACY)
    rig.promote("fw-v1.2.0")
    rig.post("owner", rig.path(ACCEPT), {"version": uss.NEW})
    assert rig.config()["update_accepted_version"] is None


def test_nothing_is_accepted_while_no_release_is_promoted(rig):
    rig.save_config(update_mode="ask")
    rig.post("owner", rig.path(ACCEPT), {"version": uss.NEW})
    assert rig.config()["update_accepted_version"] is None


def test_nothing_is_stored_when_the_frame_already_runs_the_release(rig):
    _ask_with_offer(rig)
    rig.write_report({uss.OWNED_MAC: (uss.NEW, [])})
    rig.post("owner", rig.path(ACCEPT), {"version": uss.NEW})
    assert rig.config()["update_accepted_version"] is None


def test_the_accept_post_needs_the_anti_forgery_token(rig):
    import companion_app_server as cas
    _ask_with_offer(rig)
    status, _headers, _body = cas.http_request(
        rig.server.url(rig.path(ACCEPT)), "POST", data=b"version=" + uss.NEW.encode(),
        cookie=rig.cookies["owner"], extra_headers={"Origin": rig.server.base_url()})
    assert status in (400, 403)
    assert rig.config()["update_accepted_version"] is None


def test_a_stranger_cannot_accept_for_someone_elses_frame(rig):
    _ask_with_offer(rig)
    status, _headers, _body = rig.post("stranger", rig.path(ACCEPT), {"version": uss.NEW})
    assert status == 404
    assert rig.config()["update_accepted_version"] is None


def test_the_address_names_the_frame_that_accepts(rig):
    _ask_with_offer(rig)
    rig.write_report({uss.OWNED_MAC: (uss.OLD, []), uss.OTHER_MAC: (uss.OLD, [])})
    rig.save_config(update_mode="ask")
    live_dir = {d.id: d.state_dir for d in uss.device_scope.load_devices(rig.state_dir)}[
        rig.seed.live_id]
    uss.device_config.save_device_config(live_dir, update_mode="ask")
    rig.post("admin", rig.path(ACCEPT, rig.seed.live_id), {"version": uss.NEW})
    assert rig.config(rig.seed.live_id)["update_accepted_version"] == uss.NEW
    assert rig.config()["update_accepted_version"] is None


# --- cancelling an accepted update ---------------------------------------------------------


def _accepted(rig, **extra):
    rig.promote(**extra)
    rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)


def test_cancelling_an_accepted_update_clears_the_acceptance_for_that_frame_only(rig):
    _accepted(rig)
    live_dir = {d.id: d.state_dir for d in uss.device_scope.load_devices(rig.state_dir)}[
        rig.seed.live_id]
    uss.device_config.save_device_config(
        live_dir, update_mode="ask", update_accepted_version=uss.NEW)
    status, headers, _body = rig.post("owner", rig.path(CANCEL), {"version": uss.NEW})
    assert status == 303
    assert headers["Location"].startswith(rig.path(PAGE))
    assert "flash=update_cancelled" in headers["Location"]
    cfg = rig.config()
    assert cfg["update_accepted_version"] is None and cfg["update_mode"] == "ask"
    assert rig.config(rig.seed.live_id)["update_accepted_version"] == uss.NEW


def test_the_offer_is_back_after_a_cancellation(rig):
    _accepted(rig)
    rig.post("owner", rig.path(CANCEL), {"version": uss.NEW})
    _status, _headers, body = rig.get("owner", rig.path(PAGE))
    assert "Update available" in body and "Update on its way" not in body


@pytest.mark.parametrize("who", ["co", "admin"])
def test_a_co_manager_and_an_administrator_may_cancel(rig, who):
    _accepted(rig)
    assert rig.post(who, rig.path(CANCEL), {"version": uss.NEW})[0] == 303
    assert rig.config()["update_accepted_version"] is None


@pytest.mark.parametrize("version", [
    uss.OLD, "fw-v9.9.9", "<b>", "fw-v1.1.0 ", "", "x" * 40, "fw-v1.1.0\nfw-v1.0.0"])
def test_a_version_that_is_not_the_accepted_one_cancels_nothing(rig, version):
    _accepted(rig)
    before = rig.config()
    status, headers, _body = rig.post("owner", rig.path(CANCEL), {"version": version})
    assert status == 303
    assert "flash=update_cancel_unavailable" in headers["Location"]
    assert rig.config() == before


def test_a_missing_version_cancels_nothing(rig):
    _accepted(rig)
    before = rig.config()
    assert rig.post("owner", rig.path(CANCEL), {})[0] == 303
    assert rig.config() == before


def test_cancelling_when_nothing_was_accepted_changes_nothing(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    before = rig.config()
    status, headers, _body = rig.post("owner", rig.path(CANCEL), {"version": uss.NEW})
    assert status == 303
    assert "flash=update_cancel_unavailable" in headers["Location"]
    assert rig.config() == before


def test_an_automatic_frame_has_nothing_to_cancel(rig):
    rig.promote()
    before = rig.config()
    rig.post("owner", rig.path(CANCEL), {"version": uss.NEW})
    assert rig.config() == before


def test_an_important_update_cannot_be_cancelled(rig):
    _accepted(rig, critical=True)
    before = rig.config()
    rig.post("owner", rig.path(CANCEL), {"version": uss.NEW})
    assert rig.config() == before


def test_a_stale_acceptance_after_the_pointer_moved_is_not_a_cancellation(rig):
    _accepted(rig)
    uss.rps.publish(rig.state_dir, "fw-v1.2.0", hardware_type=uss.LEGACY)
    rig.promote("fw-v1.2.0")
    before = rig.config()
    rig.post("owner", rig.path(CANCEL), {"version": uss.NEW})
    assert rig.config() == before


def test_nothing_is_cancelled_once_the_frame_runs_the_release(rig):
    _accepted(rig)
    rig.write_report({uss.OWNED_MAC: (uss.NEW, [])})
    before = rig.config()
    rig.post("owner", rig.path(CANCEL), {"version": uss.NEW})
    assert rig.config() == before


def test_the_cancel_post_needs_the_anti_forgery_token(rig):
    import companion_app_server as cas
    _accepted(rig)
    status, _headers, _body = cas.http_request(
        rig.server.url(rig.path(CANCEL)), "POST", data=b"version=" + uss.NEW.encode(),
        cookie=rig.cookies["owner"], extra_headers={"Origin": rig.server.base_url()})
    assert status in (400, 403)
    assert rig.config()["update_accepted_version"] == uss.NEW


def test_a_stranger_cannot_cancel_for_someone_elses_frame(rig):
    _accepted(rig)
    status, _headers, _body = rig.post("stranger", rig.path(CANCEL), {"version": uss.NEW})
    assert status == 404
    assert rig.config()["update_accepted_version"] == uss.NEW


def test_the_address_names_the_frame_that_is_cancelled(rig):
    _accepted(rig)
    rig.write_report({uss.OWNED_MAC: (uss.OLD, []), uss.OTHER_MAC: (uss.OLD, [])})
    live_dir = {d.id: d.state_dir for d in uss.device_scope.load_devices(rig.state_dir)}[
        rig.seed.live_id]
    uss.device_config.save_device_config(
        live_dir, update_mode="ask", update_accepted_version=uss.NEW)
    rig.post("admin", rig.path(CANCEL, rig.seed.live_id), {"version": uss.NEW})
    assert rig.config(rig.seed.live_id)["update_accepted_version"] is None
    assert rig.config()["update_accepted_version"] == uss.NEW


# --- a store that cannot be written ---------------------------------------------------------


def _unwritable(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise OSError("read-only")
    monkeypatch.setattr(uss.device_config, "save_device_config", refuse)


def test_a_mode_that_cannot_be_stored_says_so_and_changes_nothing(rig, monkeypatch):
    _unwritable(monkeypatch)
    status, headers, _body = rig.post("owner", rig.path(MODE), {"mode": "ask"})
    assert status == 303
    assert "flash=update_mode_failed" in headers["Location"]


def test_an_acceptance_that_cannot_be_stored_says_so(rig, monkeypatch):
    _ask_with_offer(rig)
    _unwritable(monkeypatch)
    status, headers, _body = rig.post("owner", rig.path(ACCEPT), {"version": uss.NEW})
    assert status == 303
    assert "flash=update_mode_failed" in headers["Location"]


def test_a_cancellation_that_cannot_be_stored_says_so(rig, monkeypatch):
    _accepted(rig)
    _unwritable(monkeypatch)
    status, headers, _body = rig.post("owner", rig.path(CANCEL), {"version": uss.NEW})
    assert status == 303
    assert "flash=update_mode_failed" in headers["Location"]
