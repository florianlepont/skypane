# SPDX-License-Identifier: AGPL-3.0-only
"""Browser proof of the Console's tester feedback pages, in Chromium at 1280, 1000 and 390px, in
both themes and both languages: the sidebar counts the unread messages; the list shows who sent
each one, never its text; opening one marks it Read and lowers the count; Mark as done turns
its dot green with a toast; the menu's Mark as unread brings it back to the list as Unread;
the frame filter narrows the list; a message holding markup shows it as text. The pages take the
Fleet page's layout: from 1200px the list is a 360px column (its ⋮ on the title's line) beside a
"Select a message" pane or the open message, which sits exactly where a frame page's title and
first block sit; below it the message has a "Feedback" back link. Day headings stay stuck while
the list scrolls. With nothing kept there is no ⋮ and a "No feedback yet" placeholder. On a phone
the More sheet holds the Feedback row with its count and the More cell carries the Unread dot."""
import time

import pytest

from companion.browser.test_browser_console_helpers import console_page, seed_console
from console_sweep_support import FEEDBACK_SENDER, MARKUP_MESSAGE, seed_feedback
from server import feedback, fleet_db

pytestmark = pytest.mark.browser

DESKTOP = {"width": 1280, "height": 900}
MIDDLE = {"width": 1000, "height": 900}
PHONE = {"width": 390, "height": 844}
WORDS = {
    "en": {"entry": "Feedback", "unread": "Unread", "read": "Read", "done": "Done",
           "toast": "Marked as done", "mark_done": "Mark as done", "more": "More actions",
           "mark_unread": "Mark as unread", "select": "Select a message",
           "empty": "No feedback yet"},
    "fr": {"entry": "Retours", "unread": "Non lu", "read": "Lu", "done": "Traité",
           "toast": "Marqué comme traité", "mark_done": "Marquer comme traité",
           "more": "Plus d’actions", "mark_unread": "Marquer comme non lu",
           "select": "Sélectionnez un retour", "empty": "Aucun retour pour l’instant"},
}
SENDER = " ".join(FEEDBACK_SENDER)
ENTRY = '.sidebar-nav a.sidebar-link[href="/console/feedback"]'


@pytest.fixture
def started(make_app_server):
    """A fresh server per test (the pages change the messages' state) and the seeded ids."""
    found = {}

    def seed(state_dir):
        fleet = seed_console(state_dir)
        found["fleet"] = fleet
        found["ids"] = seed_feedback(state_dir, fleet)

    server = make_app_server(seed=seed, fake_providers=True)
    return server, found["fleet"], found["ids"]


def _count(page):
    count = page.locator(ENTRY + " .sidebar-link__count")
    return count.inner_text() if count.count() else ""


def _caption(page, selector):
    return " ".join(page.locator(selector).first.inner_text().split())


@pytest.mark.parametrize("theme,lang", [("light", "en"), ("dark", "fr")])
def test_the_feedback_journey(new_context, started, theme, lang):
    server, fleet, ids = started
    words = WORDS[lang]
    with console_page(new_context, server, "/console/feedback", DESKTOP, theme=theme,
                      lang=lang) as page:
        entry = page.locator(ENTRY)
        assert entry.inner_text().split()[:2] == [words["entry"], "2"]
        assert _count(page) == "2"
        unread = {"en": "2 unread", "fr": "2 non lus"}[lang]
        assert entry.locator(".visually-hidden").inner_text() == ", " + unread
        link_box = entry.bounding_box()
        count_box = entry.locator(".sidebar-link__count").bounding_box()
        assert link_box["x"] + link_box["width"] - (count_box["x"] + count_box["width"]) <= 12
        rows = page.locator(".retours-list > .retours-row")
        assert rows.count() == 3
        assert "froze" not in page.locator("main").inner_text()
        assert rows.first.locator(".row__label").inner_text() == SENDER
        weight = rows.first.locator(".row__label").evaluate(
            "e => getComputedStyle(e).fontWeight")
        assert int(weight) >= 600
        dot = rows.first.locator(".retours-dot--unread").evaluate(
            "e => getComputedStyle(e).backgroundColor")
        assert dot not in ("rgba(0, 0, 0, 0)", "transparent")

        rows.first.locator("a.row__main").click()
        page.wait_for_url("**/console/feedback/%d" % ids[0])
        assert _caption(page, ".retours-head__caption").startswith(words["read"])
        assert _count(page) == "1"
        message = page.locator(".retours-split__main .retours-message")
        assert message.inner_text() == MARKUP_MESSAGE
        assert message.locator("b").count() == 0

        page.locator(".retours-done button").click()
        page.wait_for_load_state()
        assert _caption(page, ".retours-head__caption").startswith(words["done"])
        green = page.locator(".retours-head__caption .dot--ok")
        assert green.count() == 1
        assert words["toast"] in page.locator(".toast-region--flash").inner_text()

        page.locator(".retours-split__main .retours-menu summary").click()
        page.locator(".retours-split__main .retours-menu button",
                     has_text=words["mark_unread"]).click()
        page.wait_for_url("**/console/feedback")
        assert _caption(page, ".retours-list > .retours-row .row__detail").startswith(
            words["unread"])
        assert _count(page) == "2"

    with console_page(new_context, server, "/console/feedback?frame=%s" % fleet.live_id,
                      DESKTOP, theme=theme, lang=lang) as page:
        labels = page.locator(".retours-list > .retours-row .row__label").all_inner_texts()
        assert len(labels) == 1 and labels[0] != SENDER


_LAYOUT = """() => {
  const box = s => { const e = document.querySelector(s); if (!e) return null;
    const r = e.getBoundingClientRect(); return r.width ? {left: r.left, right: r.right, width: r.width, top: r.top} : null; };
  return {list: box('.retours-split__list'), main: box('.retours-split__main'),
          back: box('.retours-split__main .retours-back'),
          scroll: document.documentElement.scrollWidth - document.documentElement.clientWidth};
}"""


@pytest.mark.parametrize("theme", ("light", "dark"))
def test_the_list_stays_beside_the_message_from_1200px(new_context, started, theme):
    server, _fleet, ids = started
    path = "/console/feedback/%d" % ids[1]
    with console_page(new_context, server, path, DESKTOP, theme=theme) as page:
        found = page.evaluate(_LAYOUT)
        current = page.locator(".retours-split__list .retours-row--current a")
        assert current.get_attribute("aria-current") == "page"
    assert found["list"] is not None and abs(found["list"]["width"] - 360) <= 1, found
    assert found["main"]["left"] >= found["list"]["right"], found
    assert found["back"] is None and found["scroll"] == 0, found
    with console_page(new_context, server, path, MIDDLE, theme=theme) as page:
        found = page.evaluate(_LAYOUT)
        back = page.locator(".retours-split__main .retours-back")
        assert back.inner_text().strip() == "Feedback"
        assert back.get_attribute("href") == "/console/feedback"
    assert found["list"] is None and found["back"] is not None and found["scroll"] == 0, found


@pytest.mark.parametrize("theme,lang", [("light", "en"), ("dark", "fr")])
def test_the_phone_more_sheet_holds_feedback_with_its_count(new_context, started, theme, lang):
    server, _fleet, _ids = started
    words = WORDS[lang]
    with console_page(new_context, server, "/fleet", PHONE, theme=theme, lang=lang) as page:
        more = page.locator(".tab-bar .tab-bar__more > summary")
        dot = more.locator(".nav-notification--unread")
        assert dot.is_visible()
        colour = dot.evaluate("e => getComputedStyle(e).backgroundColor")
        accent = page.evaluate(
            "() => { const p = document.createElement('span'); p.style.color = 'var(--color-accent)';"
            " document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; }")
        assert colour == accent
        assert page.locator(".tab-bar > a.tab-bar__link").count() == 4
        more.click()
        row = page.locator('.tab-bar__more-panel a[href="/console/feedback"]')
        assert row.is_visible()
        assert row.locator(".tab-bar__account-name").inner_text() == words["entry"]
        assert row.locator(".tab-bar__count").inner_text() == "2"
        assert row.bounding_box()["height"] >= 44
        row.click()
        page.wait_for_url("**/console/feedback")
        assert page.locator(".retours-list > .retours-row").count() == 3
        assert page.locator(".retours-filter__pick").is_visible()
        assert page.locator(".retours-filter__desktop").is_visible() is False


@pytest.fixture
def crowded(make_app_server):
    """A server whose list runs over many days, long enough to scroll at every width."""
    def seed(state_dir):
        fleet = seed_console(state_dir)
        seed_feedback(state_dir, fleet)
        now = int(time.time())
        conn = fleet_db.connect(state_dir)
        try:
            with fleet_db.transaction(conn):
                for index in range(40):
                    conn.execute(
                        "INSERT INTO feedback (user_id, device_id, frame_name, message,"
                        " state_json, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (fleet.owner_id, fleet.owned_id, "Kitchen", "Fine.", "{}",
                         feedback.READ, now - 86400 * (2 + index // 4)))
        finally:
            conn.close()

    return make_app_server(seed=seed, fake_providers=True)


@pytest.fixture
def empty(make_app_server):
    """A server with a fleet and no feedback at all."""
    return make_app_server(seed=seed_console, fake_providers=True)


def _box(page, selector):
    return page.locator(selector).first.bounding_box()


def _menu_on_title_line(page):
    """The ⋮ toggle's vertical centre lies within the visible title's box, to its right."""
    title = page.evaluate("""() => { const e = [...document.querySelectorAll(
      '.fleet-list__title .fleet-list__heading')].find(h => h.getBoundingClientRect().width);
      const r = e.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, right: r.right}; }""")
    menu = _box(page, ".fleet-list__title details.export-menu summary")
    middle = menu["y"] + menu["height"] / 2
    return title["top"] <= middle <= title["bottom"] and menu["x"] >= title["right"]


@pytest.mark.parametrize("theme,lang", [("light", "en"), ("dark", "fr")])
def test_the_list_page_shows_the_select_pane_beside_the_list(new_context, started, theme, lang):
    server, _fleet, _ids = started
    with console_page(new_context, server, "/console/feedback", DESKTOP, theme=theme,
                      lang=lang) as page:
        pane = page.locator(".fleet-split__main .fleet-empty")
        assert pane.is_visible()
        assert pane.locator(".fleet-empty__title").inner_text() == WORDS[lang]["select"]
        assert abs(_box(page, ".fleet-split__list")["width"] - 360) <= 1
        assert _box(page, ".fleet-split__main")["x"] >= _box(page, ".fleet-split__list")["x"] + 359
        assert _menu_on_title_line(page)


@pytest.mark.parametrize("theme,lang", [("light", "en"), ("dark", "fr")])
def test_a_phone_shows_the_list_alone_with_the_menu_on_the_title_line(
        new_context, started, theme, lang):
    server, _fleet, _ids = started
    with console_page(new_context, server, "/console/feedback", PHONE, theme=theme,
                      lang=lang) as page:
        assert page.locator(".fleet-split__main").is_visible() is False
        assert page.locator(".fleet-list__heading--narrow").inner_text() == WORDS[lang]["entry"]
        assert _menu_on_title_line(page)


@pytest.mark.parametrize("theme,lang", [("light", "en"), ("dark", "fr")])
def test_with_no_feedback_there_is_no_menu_and_a_placeholder(new_context, empty, theme, lang):
    for viewport, where in ((DESKTOP, ".fleet-split__main"), (PHONE, ".fleet-list__body")):
        with console_page(new_context, empty, "/console/feedback", viewport, theme=theme,
                          lang=lang) as page:
            assert page.locator("details.export-menu").count() == 0
            placeholder = page.locator(where + " .fleet-empty")
            assert placeholder.is_visible()
            assert placeholder.locator(".fleet-empty__title").inner_text() == WORDS[lang]["empty"]
            assert page.locator(".fleet-empty:visible").count() == 1


_STUCK_DAY = """() => [...document.querySelectorAll('.retours-day')].map(
  d => d.getBoundingClientRect().top).filter(top => top > -40 && top < 120)"""


@pytest.mark.parametrize("theme", ("light", "dark"))
def test_day_headings_stay_stuck_while_the_list_scrolls(new_context, crowded, theme):
    with console_page(new_context, crowded, "/console/feedback", DESKTOP, theme=theme) as page:
        page.evaluate("() => { document.querySelector('.fleet-list__body').scrollTop = 900; }")
        body_top = _box(page, ".fleet-list__body")["y"]
        stuck = page.evaluate(_STUCK_DAY)
    assert stuck and abs(min(stuck) - body_top) <= 1, (stuck, body_top)
    with console_page(new_context, crowded, "/console/feedback", PHONE, theme=theme) as page:
        page.evaluate("() => window.scrollTo(0, 1500)")
        stuck = page.evaluate(_STUCK_DAY)
    assert stuck and abs(min(stuck) - 48) <= 1, stuck


_MARGINS = """() => {
  const box = s => { const r = document.querySelector(s).getBoundingClientRect();
    return {left: r.left, top: r.top, width: r.width}; };
  return {title: box('.fleet-split__main h1'),
          first: box('.fleet-split__main .fleet-blocks > section')};
}"""


@pytest.mark.parametrize("theme", ("light", "dark"))
def test_a_message_sits_on_a_frame_page_margins(new_context, started, theme):
    server, fleet, ids = started
    found = {}
    for name, path in (("frame", "/fleet?frame=%s" % fleet.live_id),
                       ("message", "/console/feedback/%d" % ids[0])):
        with console_page(new_context, server, path, DESKTOP, theme=theme) as page:
            found[name] = page.evaluate(_MARGINS)
    for part in ("title", "first"):
        for side in ("left", "top", "width") if part == "first" else ("left", "top"):
            assert abs(found["frame"][part][side] - found["message"][part][side]) <= 1, found


@pytest.mark.parametrize("theme,lang", [("light", "en"), ("dark", "fr")])
def test_a_phone_message_header_gives_the_sender_line_the_full_width(
        new_context, started, theme, lang):
    server, _fleet, ids = started
    with console_page(new_context, server, "/console/feedback/%d" % ids[0], PHONE, theme=theme,
                      lang=lang) as page:
        title = _box(page, ".retours-head__title")
        caption = _box(page, ".retours-head__caption")
        actions = _box(page, ".retours-head__actions")
        line = page.locator(".retours-head__title").evaluate(
            "e => parseFloat(getComputedStyle(e).lineHeight)")
        assert title["height"] <= line * 1.5, "the sender's name is on one line"
        assert actions["y"] >= caption["y"] + caption["height"] - 1, "the actions are below"
