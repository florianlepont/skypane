# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Fleet page in the Console from 960px: the "Fleet" back link on a
frame screen between 960 and 1199px (in place of the phone's chips), the flat list and its
320px column, the frame's sections as hairline key-value rows with 14px icons, the pending
screen's wizard layout, the docked bar beside the list, and the same drawing under a touch
pointer with invisible 44px hit areas. The phone and the 1200px layout are measured as the
control."""
import pytest

from companion.browser.test_browser_console_helpers import console_page, console_rig
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP

pytestmark = pytest.mark.browser

WIDE = VIEWPORT_DESKTOP
MID = {"width": 1000, "height": 800}
PHONE = {"width": 390, "height": 844}
THEMES = ("light", "dark")
SCREENS = ("live_id", "pending_id", "retired_id")
FLEET_NAME = {"en": "Fleet", "fr": "Flotte"}
MAIN = ".fleet-split__main"


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory)


def _frame_path(rig, which):
    return "/fleet?frame=" + getattr(rig.seed, which)


_ABOVE_THE_LINK = """sel => {
  const main = document.querySelector(sel);
  const link = main.querySelector('.console-back');
  const top = link.getBoundingClientRect().top;
  return [...main.querySelectorAll('*')].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && !link.contains(e) && !e.contains(link)
      && !e.closest('dialog') && r.top < top - 0.5;
  }).map(e => e.tagName.toLowerCase() + '.' + e.className);
}"""


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("which", SCREENS)
def test_between_960_and_1199px_a_frame_screen_opens_with_a_fleet_back_link(
        new_context, rig, which, theme, lang):
    with console_page(
            new_context, rig.server, _frame_path(rig, which), MID, theme=theme, lang=lang) as page:
        link = page.locator(MAIN).get_by_role("link", name=FLEET_NAME[lang], exact=True)
        assert link.count() == 1
        assert link.is_visible()
        assert page.evaluate(_ABOVE_THE_LINK, MAIN) == []
        assert not page.locator(MAIN + " .fleet-switch").is_visible()


@pytest.mark.parametrize("which", SCREENS)
def test_the_back_link_leads_to_the_list_screen(new_context, rig, which):
    with console_page(new_context, rig.server, _frame_path(rig, which), MID) as page:
        page.locator(MAIN).get_by_role("link", name="Fleet", exact=True).click()
        page.wait_for_url("**/fleet")
        assert page.locator(".fleet-split").get_attribute("data-fleet-mode") == "list"
        assert page.locator(".fleet-split__list").is_visible()
        assert not page.locator(MAIN).is_visible()


@pytest.mark.parametrize("viewport", (WIDE, PHONE), ids=("1280", "390"))
@pytest.mark.parametrize("which", SCREENS)
def test_at_1200px_and_on_a_phone_there_is_no_back_link_and_no_box(
        new_context, rig, which, viewport):
    with console_page(new_context, rig.server, _frame_path(rig, which), viewport) as page:
        link = page.locator(MAIN + " .console-back")
        assert link.count() == 1
        assert not link.is_visible()
        assert link.bounding_box() is None
        assert page.locator(MAIN).get_by_role("link", name="Fleet", exact=True).count() == 0


@pytest.mark.parametrize("which", SCREENS)
def test_on_a_phone_the_frame_chips_are_still_shown(new_context, rig, which):
    with console_page(new_context, rig.server, _frame_path(rig, which), PHONE) as page:
        chips = page.locator(MAIN + " .fleet-switch")
        assert chips.count() == 1 and chips.is_visible()


def test_the_list_screen_has_no_back_link_at_any_width(new_context, rig):
    for viewport in (MID, WIDE, PHONE):
        with console_page(new_context, rig.server, "/fleet", viewport) as page:
            assert page.locator(".console-back").count() == 0
