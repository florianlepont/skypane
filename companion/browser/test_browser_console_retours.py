# SPDX-License-Identifier: AGPL-3.0-only
"""Browser proof of the Console's tester feedback pages, in Chromium at 1280, 1000 and 390px, in
both themes and both languages: the sidebar counts the unread messages; the list shows who sent
each one, never its text; opening one marks it Read and lowers the count; Mark as done turns
its dot green with a toast; the menu's Mark as unread brings it back to the list as Unread;
the frame filter narrows the list; a message holding markup shows it as text. From 1200px the list stays as a 360px
column beside the message, below it the message has a "Feedback" back link. On a phone the More
sheet holds the Feedback row with its count and the More cell carries the Unread dot."""
import pytest

from companion.browser.test_browser_console_helpers import console_page, seed_console
from console_sweep_support import FEEDBACK_SENDER, MARKUP_MESSAGE, seed_feedback

pytestmark = pytest.mark.browser

DESKTOP = {"width": 1280, "height": 900}
MIDDLE = {"width": 1000, "height": 900}
PHONE = {"width": 390, "height": 844}
WORDS = {
    "en": {"entry": "Feedback", "unread": "Unread", "read": "Read", "done": "Done",
           "toast": "Marked as done", "mark_done": "Mark as done", "more": "More actions",
           "mark_unread": "Mark as unread"},
    "fr": {"entry": "Retours", "unread": "Non lu", "read": "Lu", "done": "Traité",
           "toast": "Marqué comme traité", "mark_done": "Marquer comme traité",
           "more": "Plus d’actions", "mark_unread": "Marquer comme non lu"},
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
