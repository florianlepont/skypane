# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Access group of Frame settings on a phone (the
items sit on the page, no dialog), the small drawn frame picture in the frame
popover and the Account rows, and the Owner / Co-manager marks of the Account
page."""
import pytest

from co_manager_browser_support import (
    INVITED, LONG_CO, MIN_TAP_PX, SUBPIXEL, Rig, _no_sideways_scroll, _open)
from companion.browser.test_browser_ux_helpers import UI_THEMES_EXPLICIT

pytestmark = pytest.mark.browser

LANGS = ("en", "fr")
PHONES = ({"width": 390, "height": 844}, {"width": 360, "height": 640})
ACCESS_LABEL = {"en": "Access", "fr": "Accès"}
REMOVE_FRAME = {"en": "Remove this frame", "fr": "Retirer ce cadre"}


class SheetRig(Rig):
    def __init__(self, server):
        super().__init__(server)
        self.group = 'section[aria-labelledby="frame-settings-access"]'


@pytest.fixture
def srig(app_server_in_process):
    return SheetRig(app_server_in_process)


def _open_access(new_context, rig, lang, theme, viewport):
    context, page = _open(
        new_context, rig, "owner", path="/devices/%s/frame-settings" % rig.seed.owned_id,
        lang=lang, theme=theme, viewport=viewport)
    page.wait_for_function("document.readyState === 'complete'")
    page.locator(rig.group).scroll_into_view_if_needed()
    return context, page


_GROUP_JS = """
(sel) => {
  const group = document.querySelector(sel);
  const box = group.getBoundingClientRect();
  const problems = [];
  if (box.left < -0.5 || box.right > innerWidth + 0.5) problems.push('group outside sideways');
  group.querySelectorAll('*').forEach((el) => {
    const r = el.getBoundingClientRect();
    if (r.width && (r.left < box.left - 1 || r.right > box.right + 1)) {
      problems.push('overflows sideways: ' + el.className);
    }
  });
  const controls = [
    '.co-manager__remove-btn', '.row__form input[type=email]',
    '.row__form button[type=submit]'];
  controls.forEach((c) => {
    const el = group.querySelector(c);
    const r = el.getBoundingClientRect();
    if (r.height < 43 || r.width < 43) problems.push('small target: ' + c);
  });
  return problems;
}
"""


@pytest.mark.parametrize("viewport", PHONES, ids=("390x844", "360x640"))
@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
def test_the_access_group_fits_and_keeps_every_control_44px(
        new_context, srig, viewport, lang, theme):
    context, page = _open_access(new_context, srig, lang, theme, viewport)
    try:
        group = page.locator(srig.group)
        assert group.locator("h2.section-label").inner_text() == ACCESS_LABEL[lang]
        assert page.evaluate(_GROUP_JS, srig.group) == []
        assert _no_sideways_scroll(page)
        # One labelled glass group of rows (owner, co-managers, add form), no card
        # inside it, and no dialog anywhere on the way.
        assert group.locator("ul.group").count() == 1
        assert group.locator(".data-card").count() == 0
        assert page.locator("dialog[open]").count() == 0
        assert page.locator('a[href^="#dlg-access"]').count() == 0
        # Remove is a quiet text button in the danger colour.
        remove = group.locator(".co-manager__remove-btn")
        assert remove.evaluate(
            "b => { const s = getComputedStyle(b); return s.borderTopWidth === '0px' &&"
            " s.backgroundColor === 'rgba(0, 0, 0, 0)'; }")
        assert remove.bounding_box()["height"] >= MIN_TAP_PX - SUBPIXEL
    finally:
        context.close()


@pytest.mark.parametrize("viewport,lang,theme", [
    (PHONES[0], "en", "light"), (PHONES[1], "fr", "dark")], ids=("390-en", "360-fr"))
def test_adding_and_removing_a_co_manager_work_in_place_on_the_page(
        new_context, srig, viewport, lang, theme):
    context, page = _open_access(new_context, srig, lang, theme, viewport)
    try:
        page.fill(srig.group + " input[type=email]", INVITED)
        page.locator(srig.group + " .row__form button[type=submit]").click()
        page.wait_for_url("**/frame-settings?flash=*")
        assert INVITED in srig.members()
        assert page.locator(srig.group + " .co-manager__email", has_text=INVITED).count() == 1
        page.locator(srig.group + " .co-manager__remove-btn").first.click()
        page.wait_for_url("**/frame-settings?flash=*")
        assert LONG_CO not in srig.members() and INVITED in srig.members()
        assert page.locator(srig.group + " .co-manager__email", has_text=LONG_CO).count() == 0
        assert page.locator("dialog[open]").count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("viewport", (
    {"width": 1280, "height": 800}, PHONES[1]), ids=("desktop", "360x640"))
@pytest.mark.parametrize("lang", LANGS)
def test_remove_this_frame_is_a_danger_row_under_the_other_groups_not_in_access(
        new_context, srig, viewport, lang):
    context, page = _open_access(new_context, srig, lang, "light", viewport)
    try:
        row = page.locator("li.frame-settings-remove")
        assert row.inner_text().strip() == REMOVE_FRAME[lang]
        assert page.locator(srig.group + " li.frame-settings-remove").count() == 0
        assert row.evaluate("r => r.closest('section, ul').getBoundingClientRect().top") \
            > page.locator(srig.group).bounding_box()["y"]
        assert row.locator("a.row__main").bounding_box()["height"] >= MIN_TAP_PX - SUBPIXEL
        assert row.locator("a.row__main").evaluate(
            "a => getComputedStyle(a).color") == page.locator(
            srig.group + " .co-manager__remove-btn").first.evaluate(
            "b => getComputedStyle(b).color")
        assert page.evaluate(_GROUP_JS, srig.group) == []
    finally:
        context.close()


_PIC_JS = """
(sel) => {
  const el = document.querySelector(sel);
  const r = {width: el.offsetWidth, height: el.offsetHeight};
  const s = getComputedStyle(el);
  return {ratio: r.width / r.height, w: r.width, h: r.height,
          radius: parseFloat(s.borderTopLeftRadius),
          bezel: parseFloat(s.paddingLeft) + parseFloat(s.borderLeftWidth),
          screen: getComputedStyle(el.firstElementChild).backgroundColor};
}
"""


@pytest.mark.parametrize("width", (360, 390, 1440))
@pytest.mark.parametrize("theme", UI_THEMES_EXPLICIT)
def test_the_drawn_frame_is_a_small_portrait_frame_in_the_popover_and_on_account(
        new_context, srig, width, theme):
    viewport = {"width": width, "height": 844}
    context, page = _open(
        new_context, srig, "owner", path="/devices/%s/" % srig.seed.owned_id, theme=theme,
        viewport=viewport)
    try:
        page.locator("summary.frame-menu__button").click()
        page.locator(".frame-row__pic").first.wait_for(state="visible")
        pics = {"popover": page.evaluate(_PIC_JS, ".frame-row__pic")}
        page.goto(srig.url("/account"))
        page.locator(".account-frame__pic").first.wait_for(state="visible")
        pics["account"] = page.evaluate(_PIC_JS, ".account-frame__pic")
        for where, pic in pics.items():
            assert 0.65 <= pic["ratio"] <= 0.8, (where, pic)
            assert pic["radius"] <= 8, (where, pic)
            assert 2 <= pic["bezel"] <= 6, (where, pic)
            assert pic["h"] <= 56 and pic["w"] >= 24, (where, pic)
    finally:
        context.close()


@pytest.mark.parametrize("lang,owner_mark,co_mark,co_line", [
    ("en", "Owner", "Co-manager", "Co-manager of 1 frame"),
    ("fr", "Propriétaire", "Cogestionnaire", "Cogestionnaire de 1 cadre")])
def test_account_marks_each_frame_owner_or_co_manager_without_overflow(
        new_context, srig, lang, owner_mark, co_mark, co_line):
    for who, mark, line in (("co", co_mark, co_line), ("owner", owner_mark, None)):
        context, page = _open(new_context, srig, who, path="/account", lang=lang)
        try:
            row = page.locator("li.account-frame", has_text="Kitchen")
            assert row.locator(".account-frame__role").inner_text() == mark
            role = page.locator(
                '[aria-labelledby="account-identity"] li.row',
                has_text="Role" if lang == "en" else "Rôle")
            if line:
                assert line in role.inner_text()
            else:
                assert "Co-manager" not in role.inner_text()
                assert "Cogestionnaire" not in role.inner_text()
            assert _no_sideways_scroll(page)
        finally:
            context.close()
