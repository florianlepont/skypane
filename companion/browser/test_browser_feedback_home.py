# SPDX-License-Identifier: AGPL-3.0-only
"""Browser proof of the tester feedback journey on Home, in Chromium at 390 and 1280px, in
English and French, in both themes: the Feedback pill sits between Place and Battery, the
invitation shows from day 7 under the title block with even gaps, the sheet opens with the
focus in its field, counts down from 900 characters, refuses an empty message, sends and
thanks once; the invitation's cross dismisses it for good; another household's frame seen by an
administrator carries neither. Every control keeps a 44px hit area and text reads at 4.5:1."""
from datetime import datetime, timedelta, timezone

import pytest

import health_seed
from companion import auth
from companion.browser.test_browser_console_helpers import assert_hit_target
from companion_app_server import session_cookie_for_state_dir
from ink_contrast import ink_contrast
from provisioned_fleet import ADMIN_EMAIL, USER_A_EMAIL, USER_B_EMAIL, device_dir, provision_fleet
from server import fleet_db

pytestmark = pytest.mark.browser

PILL = ".home-pills .home-pill--feedback"
INVITE = ".home-facts .home-invite"
INVITE_ACTION = INVITE + " .home-invite__action"
INVITE_CROSS = INVITE + " .home-invite__dismiss"
SHEET = "dialog#dlg-feedback"
FIELD = SHEET + " textarea"
SEND = SHEET + " .modal__actions button[type=submit]"
CLOSE = SHEET + " .modal__dismiss"
CAPTION_LINK = SHEET + " .feedback-field__caption a"
COUNTER = SHEET + " .feedback-field__counter"
THANKS = "dialog#dlg-feedback-thanks"
VIEWPORTS = (("390", {"width": 390, "height": 844}), ("1280", {"width": 1280, "height": 900}))
GAP_PX = 24
CONTRAST_FLOOR = 4.5

_ANIMATIONS_DONE = (
    "() => document.getAnimations().every((a) => a.effect && "
    "a.effect.getComputedTiming().iterations === Infinity || a.playState !== 'running')")
_PILL_ORDER = """() => [...document.querySelectorAll('.home-pills__row > *')].map((el) =>
  ['settings', 'switch', 'quiet', 'place', 'feedback', 'battery'].find(
    (name) => el.classList.contains('home-pill--' + name)
      || el.classList.contains('home-' + name + '-pill')))"""


def _ago(**delta):
    return datetime.now(timezone.utc) - timedelta(**delta)


def _seed(state_dir):
    """User A owns a1, set up 8 days ago, and a2, set up 3 days ago; user B co-manages a1.
    Both frames checked in a minute ago, so no trouble notice shows."""
    fleet = provision_fleet(state_dir)
    for frame, days in ((fleet.a1, 8), (fleet.a2, 3)):
        health_seed.seed_rows(device_dir(state_dir, frame), [
            {"ts": _ago(days=days)}, {"ts": _ago(minutes=1)}])
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.add_co_manager(conn, fleet.a1, fleet.b_id, fleet.a_id)
    finally:
        conn.close()
    _seed.fleet = fleet


def _open(new_context, server, who, path, lang="en", viewport=None, scheme="light"):
    email = {"owner": USER_A_EMAIL, "co": USER_B_EMAIL, "admin": ADMIN_EMAIL}[who]
    context = new_context(viewport=viewport or VIEWPORTS[1][1], color_scheme=scheme)
    base = server.base_url()
    name, value = session_cookie_for_state_dir(server.state_dir, email).split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"},
        {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base}])
    page = context.new_page()
    page.goto(base + path)
    _settle(page)
    return context, page


def _settle(page):
    page.wait_for_function("() => document.readyState === 'complete'", timeout=10000)
    page.wait_for_function(_ANIMATIONS_DONE, timeout=10000)


def _box(page, selector):
    return page.eval_on_selector(selector, """el => {
      const r = el.getBoundingClientRect();
      return {top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width};
    }""")


def _open_sheet(page):
    page.click(PILL)
    page.wait_for_function("s => document.querySelector(s).open", arg=SHEET, timeout=5000)
    page.wait_for_function(_ANIMATIONS_DONE, timeout=10000)


def _contrast_ok(page, selectors, where):
    for selector in selectors:
        ratio = ink_contrast(page.locator(selector).first)
        assert ratio >= CONTRAST_FLOOR, (where, selector, ratio)


@pytest.fixture(scope="module")
def shared_server(module_app_server_factory):
    """One server for the read-only layout sweep: nothing is sent or dismissed there."""
    server = module_app_server_factory(seed=_seed)
    server.fleet = _seed.fleet
    return server


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport_name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_pill_invitation_and_sheet_fit_on_phone_and_desktop(
        new_context, shared_server, viewport_name, viewport, lang, scheme):
    where = "%s/%s/%s" % (viewport_name, lang, scheme)
    context, page = _open(
        new_context, shared_server, "owner", "/devices/%s/" % shared_server.fleet.a1,
        lang, viewport, scheme)
    try:
        assert page.evaluate(_PILL_ORDER) == [
            "settings", "switch", "quiet", "place", "feedback", "battery"], where
        word, label = {"en": ("Feedback", "Give feedback"),
                       "fr": ("Avis", "Donner mon avis")}[lang]
        assert page.inner_text(PILL).strip() == word
        assert page.get_attribute(PILL, "aria-label") == label
        state, invite, card = (
            _box(page, ".home-state"), _box(page, INVITE), _box(page, ".home-flight"))
        assert abs(invite["top"] - state["bottom"] - GAP_PX) <= 1, (where, state, invite)
        assert abs(card["top"] - invite["bottom"] - GAP_PX) <= 1, (where, invite, card)
        if viewport_name == "1280":
            assert abs(invite["width"] - card["width"]) <= 1, (where, invite, card)
            assert invite["top"] >= _box(page, ".frame-menu")["bottom"] + 8, where
        for selector in (PILL, INVITE_ACTION, INVITE_CROSS):
            assert_hit_target(page, selector, where)
        _contrast_ok(page, (PILL + " .home-pill__text", INVITE + " .toast__title",
                            INVITE_ACTION), where)
        _open_sheet(page)
        assert page.evaluate("s => document.activeElement === document.querySelector(s)",
                             FIELD), where
        for selector in (FIELD, SEND, CLOSE, CAPTION_LINK):
            assert_hit_target(page, selector, where)
        # Each answer of the sheet keeps its word on one line, in French too.
        lines = page.evaluate("""s => [...document.querySelectorAll(s)].map((b) => {
          const range = document.createRange();
          range.selectNodeContents(b);
          return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
        })""", SHEET + " .modal__actions > *")
        assert lines and all(n == 1 for n in lines), (where, lines)
        _contrast_ok(page, (SHEET + " label", SHEET + " .feedback-field__caption",
                            SHEET + " .modal__title"), where)
        assert page.evaluate(
            "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    finally:
        context.close()


def test_a_frame_set_up_three_days_ago_has_the_pill_but_no_invitation(new_context, shared_server):
    context, page = _open(new_context, shared_server, "owner",
                          "/devices/%s/" % shared_server.fleet.a2)
    try:
        assert page.locator(PILL).count() == 1
        assert page.locator(INVITE).count() == 0
    finally:
        context.close()


def test_an_administrator_on_another_households_frame_sees_neither(new_context, shared_server):
    context, page = _open(new_context, shared_server, "admin",
                          "/devices/%s/" % shared_server.fleet.a1)
    try:
        assert page.locator(PILL).count() == 0
        assert page.locator(INVITE).count() == 0
        assert page.locator(SHEET).count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport_name,viewport", VIEWPORTS, ids=[v[0] for v in VIEWPORTS])
def test_the_feedback_journey(new_context, make_app_server, viewport_name, viewport, lang):
    server = make_app_server(seed=_seed)
    fleet = _seed.fleet
    home = "/devices/%s/" % fleet.a1
    context, page = _open(new_context, server, "owner", home, lang, viewport)
    try:
        page.click(INVITE_ACTION)
        page.wait_for_function("s => document.querySelector(s).open", arg=SHEET, timeout=5000)
        assert page.get_attribute(SEND, "aria-disabled") == "true"
        # aria-disabled still takes a press: the field's own check answers it.
        page.click(SEND, force=True)
        assert page.evaluate("s => document.querySelector(s).open", SHEET)
        assert page.eval_on_selector(FIELD, "el => el.validationMessage") == {
            "en": "Write a message before sending.",
            "fr": "Écrivez un message avant d’envoyer."}[lang]
        page.fill(FIELD, "x" * 899)
        assert page.is_hidden(COUNTER)
        page.fill(FIELD, "x" * 950)
        assert page.inner_text(COUNTER) == {"en": "50 left", "fr": "50 restants"}[lang]
        assert page.get_attribute(SEND, "aria-disabled") is None
        page.fill(FIELD, "The frame is lovely on the wall.")
        page.click(SEND)
        page.wait_for_selector(THANKS, state="visible", timeout=10000)
        assert page.inner_text(THANKS + " .modal__title") == {"en": "Thank you",
                                                             "fr": "Merci"}[lang]
        page.click(THANKS + " .modal__done")
        page.wait_for_function("s => !document.querySelector(s)", arg=THANKS, timeout=5000)
        assert page.locator(INVITE).count() == 0
        assert page.locator(PILL).count() == 1
        page.reload()
        _settle(page)
        assert page.locator(THANKS).count() == 0
        assert page.locator(INVITE).count() == 0
        assert page.locator(PILL).count() == 1
    finally:
        context.close()


def test_the_cross_dismisses_the_invitation_for_good(new_context, make_app_server):
    server = make_app_server(seed=_seed)
    home = "/devices/%s/" % _seed.fleet.a1
    context, page = _open(new_context, server, "co", home, "fr", VIEWPORTS[0][1])
    try:
        assert page.get_attribute(INVITE_CROSS, "aria-label") == "Ignorer"
        page.click(INVITE_CROSS)
        page.wait_for_load_state()
        _settle(page)
        assert page.locator(INVITE).count() == 0
        page.reload()
        _settle(page)
        assert page.locator(INVITE).count() == 0
        assert page.locator(PILL).count() == 1
    finally:
        context.close()
