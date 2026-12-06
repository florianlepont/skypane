# SPDX-License-Identifier: AGPL-3.0-only
"""The hardware-type selector of the fleet Versions page: one type's section
at a time, the choice carried in the address (`?type=`), the default and the
unknown-type fallback, no selector for a single type, a status hint on a type
that needs attention, and every redirect after a POST returning to the type
that was open. Served HTML from a real companion over seeded registries.
"""
import urllib.parse

import pytest

import fleet_console_support as fx
import release_policy_support as rps
from skypane_update_fleet import seed_same_type_frames

from companion import auth, prefs
from companion.pages import release_policy_card as card
from companion_markup import parse_html
from server import hardware
from server.firmware import registry as firmware_registry

LEGACY = hardware.LEGACY_KEY
SIM = hardware.SIM_CLONE_KEY
OLD = "fw-v1.1.0"
NEW = "fw-v1.2.0"
NOTE = "Improve Wi-Fi reading and clearer health log"


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(None)


def _section(hardware_type, frames=0, recommended=None, paused=()):
    """A `Section` with `frames` rows and nothing else worth reading."""
    return card.Section(
        hardware_type, hardware.get_profile(hardware_type).label, recommended, list(paused),
        0, [], [{"id": "f%d" % n} for n in range(frames)])


# --- the choice, as a pure function of the sections and the address -------------------------


def test_the_requested_type_wins_when_the_page_shows_it():
    sections = [_section(LEGACY, 1), _section(SIM, 1)]
    assert card.selected_type(sections, SIM) == SIM
    assert card.selected_type(sections, LEGACY) == LEGACY


def test_the_default_is_the_first_type_that_has_a_frame():
    sections = [_section(LEGACY, 0), _section(SIM, 2)]
    assert card.selected_type(sections, None) == SIM


def test_the_default_is_the_first_type_when_no_type_has_a_frame():
    sections = [_section(LEGACY, 0), _section(SIM, 0)]
    assert card.selected_type(sections, None) == LEGACY


@pytest.mark.parametrize("requested", [
    "", "nope", "SIM", " " + SIM, SIM + "\x00", "../" + SIM, "<script>x</script>", "a" * 5000])
def test_an_unknown_type_falls_back_to_the_default(requested):
    sections = [_section(LEGACY, 0), _section(SIM, 1)]
    assert card.selected_type(sections, requested) == SIM


def test_with_no_section_there_is_nothing_to_select():
    assert card.selected_type([], SIM) is None


def test_the_page_address_carries_the_type_and_quotes_it():
    assert card.page_route(None) == card.PAGE_ROUTE
    assert card.page_route("") == card.PAGE_ROUTE
    assert card.page_route(SIM) == "%s?type=%s" % (card.PAGE_ROUTE, SIM)
    assert card.page_route("a b&c=d") == card.PAGE_ROUTE + "?type=a%20b%26c%3Dd"


# --- the served page ------------------------------------------------------------------------


@pytest.fixture
def rig(app_server_in_process):
    """The live frame (legacy type) and three frames of the simulated type,
    both types with a published release, an administrator session."""
    server = app_server_in_process
    state_dir = server.state_dir
    seed_same_type_frames(state_dir, 3)
    rps.publish(state_dir, OLD, notes=["older"], hardware_type=SIM)
    rps.publish(state_dir, NEW, notes=[NOTE], hardware_type=SIM)
    rps.publish(state_dir, OLD, notes=["older"], hardware_type=LEGACY)
    return server, fx.admin_cookie(state_dir)


def _promote(state_dir, hardware_type):
    assert firmware_registry.set_recommended(
        state_dir, OLD if hardware_type == LEGACY else NEW, now=rps.NOW,
        hardware_type=hardware_type, summary_en=NOTE, summary_fr=NOTE) == "recommended"


def _page(server, cookie, query="", lang=None):
    if lang:
        cookie = "%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang)
    status, _headers, body = fx.get(server, cookie, card.PAGE_ROUTE + query)
    assert status == 200, body[:300]
    return parse_html(body), body


def _shown_types(root):
    return [block.attrs["data-type"] for block in root.select(".release-policy")]


def _segments(root):
    nav = root.select_one("nav.release-type-nav")
    return {link.attrs["data-type"]: link for link in nav.find_all("a")}


def test_two_types_show_one_section_and_a_selector_naming_both(rig):
    server, admin = rig
    root, _body = _page(server, admin)
    assert len(_shown_types(root)) == 1
    assert root.select(".release-policy__type") == []
    segments = _segments(root)
    assert set(segments) == {LEGACY, SIM}
    for key, link in segments.items():
        assert link.attrs["href"] == "%s?type=%s" % (card.PAGE_ROUTE, key)
        assert hardware.get_profile(key).label in link.text()
    nav = root.select_one("nav.release-type-nav")
    assert nav.attrs["aria-label"] == "Hardware type"


def test_the_selected_type_is_marked_current_and_its_section_is_the_one_shown(rig):
    server, admin = rig
    for key in (LEGACY, SIM):
        root, _body = _page(server, admin, "?type=%s" % key)
        assert _shown_types(root) == [key]
        marked = [k for k, link in _segments(root).items()
                  if link.attrs.get("aria-current") == "page"]
        assert marked == [key]


def test_without_a_type_the_first_type_with_a_frame_is_shown(rig):
    server, admin = rig
    root, _body = _page(server, admin)
    first_with_frame = hardware.available_types()[0]
    assert _shown_types(root) == [first_with_frame]


@pytest.mark.parametrize("value", [
    "", "nope", "<script>alert(1)</script>", "\x00", "a" * 4000,
    "\"><img src=x onerror=alert(1)>", SIM.upper()])
def test_an_unknown_type_shows_the_default_and_reflects_nothing(rig, value):
    server, admin = rig
    default, _ = _page(server, admin)
    root, body = _page(server, admin, "?type=" + urllib.parse.quote(value))
    assert _shown_types(root) == _shown_types(default)
    if value:
        assert value not in body
        assert urllib.parse.quote(value) not in body
    assert "<script>alert" not in body and "onerror" not in body


def test_only_the_first_type_value_counts(rig):
    server, admin = rig
    default, _ = _page(server, admin)
    other = LEGACY if _shown_types(default) == [SIM] else SIM
    root, _body = _page(server, admin, "?type=nope&type=%s" % other)
    assert _shown_types(root) == _shown_types(default)


def test_a_single_type_shows_no_selector(app_server_in_process):
    server = app_server_in_process
    rps.publish(server.state_dir, OLD, notes=["older"], hardware_type=LEGACY)
    root, _body = _page(server, fx.admin_cookie(server.state_dir))
    assert root.select("nav.release-type-nav") == []
    assert root.select(".release-policy__type") == []
    assert _shown_types(root) == [LEGACY]


def test_the_selector_works_as_plain_links_and_needs_no_script(rig):
    server, admin = rig
    root, _body = _page(server, admin)
    nav = root.select_one("nav.release-type-nav")
    assert nav.find_all("form") == [] and nav.find_all("button") == []
    assert nav.find_all("script") == []
    assert all(a.attrs["href"].startswith(card.PAGE_ROUTE + "?type=") for a in nav.find_all("a"))


def test_a_type_with_nothing_promoted_carries_a_hint_and_one_that_is_promoted_does_not(rig):
    server, admin = rig
    _promote(server.state_dir, SIM)
    root, _body = _page(server, admin)
    segments = _segments(root)
    assert "No promoted release" in segments[LEGACY].text()
    assert segments[LEGACY].select(".release-type-nav__dot")
    assert "No promoted release" not in segments[SIM].text()
    assert segments[SIM].select(".release-type-nav__dot") == []


def test_a_paused_promoted_release_is_hinted_on_its_type(rig):
    server, admin = rig
    _promote(server.state_dir, SIM)
    assert firmware_registry.pause_release(
        server.state_dir, NEW, now=rps.NOW, hardware_type=SIM) == "paused"
    root, _body = _page(server, admin)
    assert "Rollout paused" in _segments(root)[SIM].text()


def test_a_release_the_breaker_stopped_is_hinted_as_stopped(rig):
    server, admin = rig
    _promote(server.state_dir, SIM)
    assert firmware_registry.pause_release(
        server.state_dir, NEW, now=rps.NOW, hardware_type=SIM, by="breaker",
        reason="early_failures", frames=2) == "paused"
    root, _body = _page(server, admin)
    link = _segments(root)[SIM]
    assert "Rollout stopped" in link.text()
    assert link.select_one(".release-type-nav__dot").attrs["class"].split() == [
        "dot", "dot--error", "release-type-nav__dot"]


def test_the_hints_read_in_french(rig):
    server, admin = rig
    root, _body = _page(server, admin, lang="fr")
    assert "Aucune version promue" in _segments(root)[LEGACY].text()
    assert root.select_one("nav.release-type-nav").attrs["aria-label"] == "Type de matériel"


def test_each_section_keeps_its_own_controls_and_posts_its_own_type(rig):
    server, admin = rig
    _promote(server.state_dir, SIM)
    _promote(server.state_dir, LEGACY)
    for key in (LEGACY, SIM):
        root, _body = _page(server, admin, "?type=%s" % key)
        block = root.select_one(".release-policy")
        types = {i.attrs["value"] for i in block.find_all("input", attrs={"name": "hardware_type"})}
        assert types == {key}
        assert len(block.find_all("form")) >= 3


# --- redirects return to the type that was open ------------------------------------------------


def _post_pause(server, cookie, hardware_type=SIM, version=NEW):
    return fx.post(server, cookie, card.PAUSE_ROUTE, {
        "version": version, "hardware_type": hardware_type})


def test_a_redirect_returns_to_the_posted_type_and_the_toast_shows_there(rig):
    server, admin = rig
    _promote(server.state_dir, SIM)
    status, headers, _body = _post_pause(server, admin)
    assert status == 303
    assert headers["Location"] == "%s?type=%s" % (card.PAGE_ROUTE, SIM)
    pair = rps.flash_cookie(headers)
    status, _headers, body = fx.get(server, "%s; %s" % (admin, pair), headers["Location"])
    root = parse_html(body)
    assert status == 200 and _shown_types(root) == [SIM]
    assert "Release paused" in root.select_one(".toast").text()


@pytest.mark.parametrize("route", [
    card.RECOMMEND_ROUTE, card.CLEAR_ROUTE, card.PAUSE_ROUTE, card.RESUME_ROUTE,
    card.CRITICAL_ROUTE, card.RETRY_ROUTE])
def test_every_route_returns_to_the_posted_type_even_for_a_refused_request(rig, route):
    server, admin = rig
    for key in (LEGACY, SIM):
        status, headers, _body = fx.post(server, admin, route, {
            "version": "not-a-version", "hardware_type": key, "confirm": "yes"})
        assert status == 303
        assert headers["Location"] == "%s?type=%s" % (card.PAGE_ROUTE, key)


@pytest.mark.parametrize("route", [card.PAUSE_ROUTE, card.CLEAR_ROUTE])
def test_an_unknown_posted_type_returns_to_the_bare_page_and_changes_nothing(rig, route):
    server, admin = rig
    before = rps.registry_bytes(server.state_dir, SIM)
    status, headers, _body = fx.post(server, admin, route, {
        "version": NEW, "hardware_type": "<b>nope</b>"})
    assert status == 303 and headers["Location"] == card.PAGE_ROUTE
    assert rps.registry_bytes(server.state_dir, SIM) == before


def test_a_failed_registry_call_returns_to_the_type_that_was_open(rig):
    server, admin = rig
    status, headers, _body = _post_pause(server, admin, version="fw-v9.9.9")
    assert status == 303
    assert headers["Location"] == "%s?type=%s" % (card.PAGE_ROUTE, SIM)


def test_the_confirmation_pages_cancel_back_to_the_type_that_was_open(rig):
    server, admin = rig
    _promote(server.state_dir, SIM)
    pages = [
        fx.post(server, admin, card.RECOMMEND_ROUTE, {"version": OLD, "hardware_type": SIM})[2],
        fx.post(server, admin, card.CRITICAL_ROUTE, {
            "version": NEW, "hardware_type": SIM, "critical": "on"})[2]]
    for body in pages:
        cancel = parse_html(body).select_one(".update-confirm__actions a")
        assert cancel.attrs["href"] == "%s?type=%s" % (card.PAGE_ROUTE, SIM)
