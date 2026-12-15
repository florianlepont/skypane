# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Users page rows: an email cut with an ellipsis instead of broken
mid-word, a status pill (Active, Invited) and a You mark with readable ink, an explained disabled
switch on the signed-in administrator's own row and a co-manager's frame count."""

import animation_settle
import pytest

import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_ux_helpers import (
    VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED, _assert_no_page_overflow)
from companion_app_server import session_cookie_for_state_dir
from server import fleet_db

pytestmark = pytest.mark.browser

LONG_EMAIL = "a" * 46 + "@example.test"
ACTIVE_EMAIL = "signed.in@example.test"

_SETTLED = animation_settle.SETTLED
_OWNS_CENTRE = (
    "s => { const e = document.querySelector(s); if (!e) return false;"
    " const r = e.getBoundingClientRect();"
    " const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);"
    " return hit === e || e.contains(hit); }")


def _seed(state_dir):
    seed = fx.seed_fleet(state_dir)
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.add_co_manager(conn, seed.live_id, seed.user_id, seed.admin_id)
        fleet_db.add_user(conn, LONG_EMAIL, "user")
        signed_in = fleet_db.add_user(conn, ACTIVE_EMAIL, "user")
        conn.execute(
            "UPDATE users SET iss = ?, sub = ? WHERE id = ?",
            ("https://issuer.example.test/", "subject-1", signed_in))
        conn.commit()
    finally:
        conn.close()
    return seed


@pytest.fixture(scope="module")
def server(module_app_server_factory):
    return module_app_server_factory(seed=_seed)


def _open(new_context, server, viewport, lang="en", scheme="light", **context_args):
    context = new_context(viewport=viewport, color_scheme=scheme, **context_args)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    name, value = session_cookie_for_state_dir(server.state_dir, fx.ADMIN_EMAIL).split("=", 1)
    context.add_cookies([{
        "name": name, "value": value, "url": server.base_url(), "httpOnly": True,
        "sameSite": "Strict"}])
    page = context.new_page()
    page.goto(server.url("/users"))
    page.locator("main").wait_for(state="visible")
    page.wait_for_function(_SETTLED)
    page.wait_for_function(_OWNS_CENTRE, arg="a.page-header__action", timeout=10000)
    return context, page


def _row(page, email):
    return page.locator(".users-row", has=page.locator(".users-email", has_text=email))


@pytest.mark.parametrize("viewport", [VIEWPORT_MIN_SUPPORTED, VIEWPORT_DESKTOP], ids=["360", "1280"])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_long_email_stays_inside_its_cell_and_keeps_its_full_value_as_the_title(
        new_context, server, viewport, lang):
    """At every width the address is one line that ends in an ellipsis."""
    context, page = _open(new_context, server, viewport, lang)
    try:
        email = _row(page, LONG_EMAIL).locator(".users-email")
        facts = email.evaluate(
            """el => { const cs = getComputedStyle(el);
              return {over: cs.textOverflow, wrap: cs.overflowWrap, scroll: el.scrollWidth,
                      client: el.clientWidth, title: el.title, text: el.textContent,
                      cell: el.closest('.users-cell').getBoundingClientRect().right,
                      right: el.getBoundingClientRect().right}; }""")
        assert facts["over"] == "ellipsis" and facts["scroll"] > facts["client"], facts
        assert facts["right"] <= facts["cell"] + 0.5
        assert facts["title"] == facts["text"] == LONG_EMAIL
        assert not _assert_no_page_overflow(page, "users")
    finally:
        context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_a_card_tells_the_status_with_a_dot_and_marks_the_signed_in_address(
        new_context, server, scheme):
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED, "en", scheme)
    try:
        page.evaluate("t => document.documentElement.setAttribute('data-ui-theme', t)", scheme)
        page.wait_for_function(_SETTLED)
        for row in page.locator(".users-row").all():
            assert row.locator(".users-status .users-pill:visible").count() == 0
            assert row.locator(".users-meta .users-meta__dot:visible").count() == 1
        dots = {}
        for email, word in ((ACTIVE_EMAIL, None), (LONG_EMAIL, "Invited")):
            meta = _row(page, email).locator(".users-meta")
            text = meta.inner_text().strip()
            assert text.endswith(word) if word else "Invited" not in text, text
            dots[email] = meta.locator(".users-meta__dot").evaluate(
                "el => getComputedStyle(el).backgroundColor")
        assert dots[ACTIVE_EMAIL] != dots[LONG_EMAIL], dots
        # The invited pill's full sentence stays the name the wide table reads out.
        invited = _row(page, LONG_EMAIL).locator(".users-status .users-pill")
        assert "has not signed in yet" in invited.get_attribute("title")
        assert invited.get_attribute("aria-label").startswith("Invited, not signed in yet.")
        own = _row(page, "admin@example.test")
        assert own.locator(".users-you").inner_text() == "(you)"
        assert own.locator(".users-you").is_visible()
        assert own.locator(".users-pills .users-pill").is_hidden()
    finally:
        context.close()


def test_the_own_row_offers_no_archive_and_says_why(new_context, server):
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED)
    try:
        row = _row(page, "admin@example.test")
        assert row.locator('form[action$="/disable"]').count() == 0
        assert "You cannot archive or demote yourself." in row.locator(".users-guard").first.text_content()
        assert _row(page, ACTIVE_EMAIL).locator('form[action$="/disable"]').count() == 1
    finally:
        context.close()


@pytest.mark.parametrize("lang,expected,none", [
    ("en", "1 frame · co-manager", "0 frames"),
    ("fr", "1 cadre · cogestionnaire", "0 cadres")])
def test_a_co_manager_shows_the_frame_they_manage(new_context, server, lang, expected, none):
    context, page = _open(new_context, server, VIEWPORT_MIN_SUPPORTED, lang)
    try:
        assert _row(page, "plain@example.test").locator(
            ".users-cell--frames").inner_text() == expected
        assert none in _row(page, ACTIVE_EMAIL).locator(".users-cell--frames").inner_text()
        assert "co-" not in _row(page, ACTIVE_EMAIL).locator(".users-cell--frames").inner_text()
    finally:
        context.close()


def test_the_desktop_table_has_no_invitation_column_and_keeps_the_pill_in_its_cell(
        new_context, server):
    context, page = _open(new_context, server, VIEWPORT_DESKTOP)
    try:
        row = _row(page, LONG_EMAIL)
        assert page.locator(".users-cell--invite, .users-col--invite, button.users-copy").count() == 0
        assert page.locator("th.users-col").count() == 4
        # From 960px the state is a dot and a word in the last sign-in column, not a chip.
        assert row.locator(".users-status .users-pill:visible").count() == 0
        assert row.locator(".users-seen-state").inner_text().strip() == "Invited"
        _assert_no_page_overflow(page, "users")
    finally:
        context.close()
