# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks that every page with something to save shows the SAME floating Cancel and
Save bar: the same width, height and distance from the bottom of the viewport, the same position
across the pages of one viewport, the same structure (a message, then Cancel, then Save, 44px
targets) and the same words, at 390 and 1280 px, in both languages and both themes. The numbers
are read off the rendered pages; the pages are measured one after the other in one browser
context so the comparison is between pages, never against a hard-coded size."""
from urllib.parse import quote, urlsplit

import animation_settle
import pytest

from co_manager_browser_support import SUBPIXEL
from companion import auth, layout
from companion.browser.test_browser_console_helpers import CONTROL_PX, WAKE_CONTROL, set_wake_minutes
from companion.browser.test_browser_ux_helpers import _login, seed_state_dir
from companion_app_server import TEST_ADMIN_EMAIL, session_cookie_for_state_dir
from place_map_support import Hosts
from server import device_config, device_dirs, fleet_db, hardware
from server.plane import colour_rules

pytestmark = pytest.mark.browser

PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1280, "height": 800}
BAR = ".dirty-bar"
WORDS = {"en": ("Cancel", "Save"), "fr": ("Annuler", "Enregistrer")}
UNSAVED = {"en": "Unsaved changes", "fr": "Modifications non enregistrées"}
_SETTLED = animation_settle.SETTLED
_OWNS_CENTRE = (
    "sel => { const el = document.querySelector(sel); if (!el) return false;"
    " const r = el.getBoundingClientRect();"
    " const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
    " return !!hit && (hit === el || el.contains(hit) || hit.contains(el)); }")
_MEASURE = """() => {
  const rect = sel => { const r = document.querySelector(sel).getBoundingClientRect();
    return {left: r.left, right: r.right, top: r.top, bottom: r.bottom,
            width: r.width, height: r.height}; };
  const bar = document.querySelector('.dirty-bar');
  const kids = Array.from(bar.children).map(el => el.className.split(' ').find(c => c.startsWith('dirty-bar__')));
  const box = rect('.dirty-bar');
  return {
    width: box.width, height: box.height, left: box.left, right: box.right,
    fromBottom: window.innerHeight - box.bottom,
    cancel: rect('.dirty-bar__cancel'), save: rect('.dirty-bar__save'),
    message: rect('.dirty-bar__message'),
    order: kids,
    messageText: document.querySelector('.dirty-bar__message').textContent.trim(),
    cancelText: document.querySelector('.dirty-bar__cancel').textContent.trim(),
    saveText: document.querySelector('.dirty-bar__save').textContent.trim(),
    role: bar.getAttribute('role'), label: bar.getAttribute('aria-label'),
    scrollW: document.documentElement.scrollWidth, clientW: document.documentElement.clientWidth,
    compact: !!document.querySelector('.dashboard-shell--console')
      && matchMedia('screen and (min-width: 960px)').matches,
  };
}"""


def _seed(state_dir):
    """The administrator owns one frame (named, in France) and one location; the display
    pages have a look, a special look to edit and a runway detection to change."""
    session_cookie_for_state_dir(state_dir)
    conn = fleet_db.connect(state_dir)
    try:
        owner = fleet_db.get_user_by_email(conn, TEST_ADMIN_EMAIL)["id"]
        fleet_db.meta_set(conn, fleet_db.META_MIGRATED, "1")
        device_id = fleet_db.add_device(
            conn, "aa:bb:cc:00:00:04", "d" * 64, hardware.LEGACY_KEY, owner,
            name="Test frame")
        fleet_db.add_location(conn, "Home", 48.8566, 2.3522, "Europe/Paris", owner_user_id=owner)
    finally:
        conn.close()
    profile = hardware.REGISTRY[hardware.LEGACY_KEY]
    frame = device_dirs.provision_device_dir(state_dir, device_id, profile.width, profile.height)
    seed_state_dir(state_dir)
    device_config.save_device_config(
        frame, theme="band_red_field",
        detection={"mode": "runway", "airport": "LFPG", "runway": "08L/26R"})
    colour_rules.add_rule(frame, "prefix", "TVF", "white")


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory(seed=_seed, fake_providers=True)


def _pick_look(page):
    page.locator(".look-dot:has(input:not(:checked):not(:disabled)):visible").first.click()


def _pick_arrivals_look(page):
    page.locator("input[name='theme_arriving'][value='white']").evaluate("el => el.click()")


def _pick_mode(page):
    page.click("label:has(#place-mode-area)")


def _type_key(page):
    page.locator("[name=rule_key]").fill("AFR")


def _pick_other_card(page):
    page.locator("label.look-pick__card:has(input:not(:checked))").first.click()


def _type_calendar_url(page):
    page.locator("#calendar-connect-url").fill("https://calendar.example/feed.ics")


def _change_wake(page):
    set_wake_minutes(page, 15)


def _scoped(server, route):
    """`route` as the frame-scoped path the server serves it at (no origin)."""
    return server.url(route)[len(server.base_url()):]


def _fleet_route(server):
    conn = fleet_db.connect(server.state_dir)
    try:
        frame = conn.execute("SELECT id FROM devices LIMIT 1").fetchone()[0]
    finally:
        conn.close()
    return "/fleet?tab=settings&frame=%s" % frame


# name, route (a callable of the server for the fleet page), element to wait for, edit to make.
PAGES = [
    ("departures", layout.DISPLAY_ROUTE, ".look-dot", _pick_look),
    ("arrivals", layout.DISPLAY_ARRIVALS_ROUTE, ".look-dot", _pick_arrivals_look),
    ("special-look-new", layout.DISPLAY_SPECIAL_LOOK_NEW_ROUTE, "label.look-pick__card", _type_key),
    ("special-look-edit", layout.DISPLAY_SPECIAL_LOOK_EDIT_ROUTE + "?rule_key=TVF",
     "label.look-pick__card", _pick_other_card),
    ("calendar-connect", layout.DISPLAY_CALENDAR_CONNECT_ROUTE, "#calendar-connect-url",
     _type_calendar_url),
    ("location", "/detection", "#place-mode-area", _pick_mode),
    ("fleet", _fleet_route, WAKE_CONTROL, _change_wake),
]


def _open(new_context, server, viewport, lang, scheme, name, route, ready, edit):
    context = new_context(viewport=viewport, color_scheme=scheme)
    Hosts(context)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    _login(page, server.base_url())
    page.goto(server.base_url() + _scoped(server, route(server) if callable(route) else route))
    page.locator(ready).first.wait_for(state="attached", timeout=15000)
    page.wait_for_function(_SETTLED, timeout=20000)
    if name == "location":
        page.wait_for_function(
            "() => document.documentElement.classList.contains('map-ready')", timeout=15000)
    if edit is not None:
        edit(page)
    page.locator(BAR).wait_for(state="visible", timeout=10000)
    page.wait_for_function(_SETTLED, timeout=20000)
    for selector in (BAR + " .dirty-bar__save", BAR + " .dirty-bar__cancel"):
        page.wait_for_function(_OWNS_CENTRE, arg=selector, timeout=10000)
    return context, page


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["390", "1280"])
def test_every_page_shows_the_same_save_bar(new_context, server, viewport, lang, scheme):
    measured = {}
    for name, route, ready, edit in PAGES:
        context, page = _open(new_context, server, viewport, lang, scheme, name, route, ready, edit)
        try:
            measured[name] = page.evaluate(_MEASURE)
        finally:
            context.close()
    # The Fleet page's bar sits under its frame column beside the list on a wide screen, so
    # the other pages are measured against the first of them there.
    reference = measured["departures" if viewport["width"] >= 1200 else "fleet"]
    cancel, save = WORDS[lang]
    for name, m in measured.items():
        where = "%s at %dpx (%s, %s)" % (name, viewport["width"], lang, scheme)
        assert m["order"][0] == "dirty-bar__message" and m["order"][1:] == [
            "dirty-bar__cancel", "dirty-bar__save"], (where, m["order"])
        assert (m["cancelText"], m["saveText"]) == (cancel, save), where
        assert m["role"] == "region" and m["label"], where
        assert m["cancel"]["right"] <= m["save"]["left"] + SUBPIXEL, where
        for button in ("cancel", "save"):
            floor = CONTROL_PX if m["compact"] else 44
            assert m[button]["height"] >= floor - SUBPIXEL and m[button]["width"] >= floor, (
                where, button)
        assert m["scrollW"] <= m["clientW"], where
        if name == "location" or "special" not in name and name != "calendar-connect":
            assert m["messageText"] == UNSAVED[lang], (where, m["messageText"])
        # The Location page on a phone draws the same bar as the actions of its compact card, at
        # the card's top right, not as a strip of its own.
        compact = name == "location" and viewport["width"] < 960
        # On a wide screen the Fleet page's list is a column of its own beside the sidebar, so
        # its bar docks under the frame column: the same bar, at the same height and distance
        # from the bottom, but narrower and further right (checked against the list in
        # test_browser_console_fleet_view).
        beside_list = name == "fleet" and viewport["width"] >= 1200
        # The Console draws its buttons compact from 960px, so its bar is shorter by exactly
        # the difference of the two button heights and nothing else changes.
        shrink = (reference["cancel"]["height"] - m["cancel"]["height"]) if m["compact"] else 0
        for key in ("width", "height", "left", "right", "fromBottom"):
            if compact:
                break
            if beside_list and key in ("width", "left", "right"):
                continue
            expected = reference[key] - (shrink if key == "height" else 0)
            assert abs(m[key] - expected) <= SUBPIXEL, (
                where, key, m[key], "differs from the fleet page's", expected)
        if compact:
            assert m["height"] >= 44 - SUBPIXEL and m["right"] <= viewport["width"], (where, m)
        if m["compact"]:
            assert shrink == 44 - CONTROL_PX, (where, m)
            assert m["cancel"]["height"] == m["save"]["height"] == CONTROL_PX, (where, m)
        for key in ("width", "height"):
            for button in ("cancel", "save"):
                assert (abs(m[button][key] - reference[button][key] + (shrink if key == "height" else 0))
                        <= SUBPIXEL or key == "width"), (where, button, key)
    if viewport["width"] < 960:
        bar_width = reference["width"]
        assert abs(bar_width - (viewport["width"] - 32)) <= SUBPIXEL, reference
    else:
        # Docked to the main column, not centred on the window: the sidebar is to its left.
        assert reference["left"] > 240, reference


# Whether the bar had a box the moment the parser added it (before any deferred script ran)
# and on every frame after that, until the test reads the list.
_WATCH_BAR = """
window.__bar = {parsed: null, frames: []};
new MutationObserver((records, observer) => {
  const bar = document.querySelector('.dirty-bar');
  if (!bar) { return; }
  observer.disconnect();
  window.__bar.parsed = bar.getClientRects().length > 0;
  const step = () => {
    window.__bar.frames.push(bar.getClientRects().length > 0);
    if (!window.__bar.stop) { requestAnimationFrame(step); }
  };
  requestAnimationFrame(step);
}).observe(document, {childList: true, subtree: true});
"""
# The pages whose bar appears only once something changed.
_REVEALING = [page for page in PAGES if page[0] in (
    "departures", "arrivals", "special-look-new", "calendar-connect", "fleet")]


@pytest.mark.parametrize("name,route,ready,edit", _REVEALING, ids=[p[0] for p in _REVEALING])
def test_the_save_bar_is_out_of_the_page_until_something_changes(
        new_context, server, name, route, ready, edit):
    """With scripts on, the bar has no box from the moment it is parsed to the end of the page
    opening (it never flashes at the bottom of the screen); the first change brings it in."""
    context = new_context(viewport=PHONE)
    Hosts(context)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": "en", "url": server.base_url()}])
    try:
        page = context.new_page()
        _login(page, server.base_url())
        context.add_init_script(_WATCH_BAR)
        page.goto(server.base_url() + _scoped(server, route(server) if callable(route) else route))
        page.locator(ready).first.wait_for(state="attached", timeout=15000)
        page.wait_for_function(_SETTLED, timeout=20000)
        page.wait_for_function("() => window.__bar.frames.length > 5", timeout=10000)
        seen = page.evaluate("() => { window.__bar.stop = true; return window.__bar; }")
        assert seen["parsed"] is False, name
        assert not any(seen["frames"]), (name, seen["frames"])
        assert page.locator(BAR).is_hidden()
        edit(page)
        page.locator(BAR).wait_for(state="visible", timeout=10000)
    finally:
        context.close()


def test_without_scripts_the_save_bar_is_in_the_page(new_context, server):
    """A visitor without scripts has no other way to save: the bar is shown as rendered."""
    context = new_context(viewport=PHONE, java_script_enabled=False)
    try:
        page = context.new_page()
        _login(page, server.base_url())
        page.goto(server.url(layout.DISPLAY_ROUTE))
        page.locator(BAR).wait_for(state="visible", timeout=10000)
        box = page.locator(BAR + " .dirty-bar__save").bounding_box()
        assert box and box["height"] >= 44
    finally:
        context.close()


_LAYOUT_STATE = """() => {
  const checked = document.querySelector('input[name=layout]:checked');
  const stored = [...document.querySelectorAll('input[name=layout]')].find(r => r.defaultChecked);
  const name = document.querySelector('[data-layout-name]');
  return {checked: checked.value, stored: stored.value,
          summary: name ? name.textContent.trim() : null,
          checkedName: checked.parentNode.querySelector('.look-pick__name').textContent.trim()};
}"""


@pytest.mark.parametrize("viewport", [PHONE, DESKTOP], ids=["390", "1280"])
def test_back_to_a_page_holding_an_unsaved_choice_shows_it_with_its_save_bar(
        new_context, server, viewport):
    """Leaving with an unsaved layout and coming Back, the browser puts the picked radio back
    without telling any script: the bar and the phone summary must still agree with what the
    form holds, and Cancel must return to the stored layout."""
    context = new_context(viewport=viewport)
    Hosts(context)
    try:
        page = context.new_page()
        page.on("dialog", lambda dialog: dialog.accept())
        _login(page, server.base_url())
        page.goto(server.url(layout.DISPLAY_ROUTE))
        page.wait_for_function(_SETTLED, timeout=20000)
        toggle = page.locator("[data-layout-toggle]:visible")
        if toggle.count():
            toggle.first.click()
        page.locator("label:has(input[name=layout]:not(:checked)):visible").first.click()
        page.locator(BAR).wait_for(state="visible", timeout=10000)
        picked = page.evaluate(_LAYOUT_STATE)
        assert picked["checked"] != picked["stored"]
        page.goto(server.url("/flights"))
        page.wait_for_function(_SETTLED, timeout=20000)
        page.go_back()
        page.wait_for_url("**" + layout.DISPLAY_ROUTE)
        page.wait_for_function(_SETTLED, timeout=20000)
        page.wait_for_function(
            "() => { const c = document.querySelector('input[name=layout]:checked');"
            " return !c.defaultChecked === !document.querySelector('.dirty-bar').hidden; }",
            timeout=5000)
        back = page.evaluate(_LAYOUT_STATE)
        assert back["checked"] == picked["checked"], "the browser did not restore the choice"
        page.locator(BAR).wait_for(state="visible", timeout=5000)
        if back["summary"] is not None:
            assert back["summary"] == back["checkedName"], back
        page.locator(BAR + " .dirty-bar__cancel").click()
        page.wait_for_function(
            "() => document.querySelector('input[name=layout]:checked').defaultChecked"
            " && document.querySelector('.dirty-bar').hidden", timeout=5000)
        # The summary follows on the tick after the reset.
        page.wait_for_function(
            "() => { const s = (" + _LAYOUT_STATE + ")(); return s.summary === null"
            " || s.summary === s.checkedName; }", timeout=5000)
    finally:
        context.close()



def test_save_after_the_session_ended_goes_to_sign_in_and_names_the_page_to_return_to(
        new_context, server):
    """With the session gone (signed out in another tab), Save on Style is refused: the person
    lands on the sign-in page, whose address carries the Style page as the way back and the mark
    that makes sign-in say unsaved changes were not kept."""
    context = new_context(viewport={"width": 390, "height": 844})
    Hosts(context)
    try:
        page = context.new_page()
        page.on("dialog", lambda dialog: dialog.accept())
        _login(page, server.base_url())
        page.goto(server.url(layout.DISPLAY_ROUTE))
        page.wait_for_function(_SETTLED, timeout=20000)
        style_page = urlsplit(page.url).path
        toggle = page.locator("[data-layout-toggle]:visible")
        if toggle.count():
            toggle.first.click()
        page.locator("label:has(input[name=layout]:not(:checked)):visible").first.click()
        page.locator(BAR).wait_for(state="visible", timeout=10000)
        context.clear_cookies(name=auth.SESSION_COOKIE_NAME)
        page.locator(BAR + " .dirty-bar__save").click()
        page.wait_for_url("**/login?*", timeout=10000)
        assert urlsplit(page.url).query == "next=%s&expired=1" % quote(style_page, safe="")
    finally:
        context.close()
