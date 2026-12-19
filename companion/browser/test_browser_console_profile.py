# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the Profile row of a frame's Console page: choosing another tile
opens that profile's confirmation while the stored tile stays checked; Cancel, Escape and the
close cross send nothing and leave the stored tile checked; "Change profile" stores the new
profile; the arrow keys ask the same way; a pending frame's page behaves alike; the tiles sit
under the row's name on a phone and on one line from 960px, readable in Light and Dark."""
import pytest

import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_ux_helpers import _login
from ink_contrast import ink_contrast

pytestmark = pytest.mark.browser

PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1440, "height": 900}


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    fx.check_in_now(server.state_dir, seed.live_id)
    return server, seed


def _open(new_context, server, frame_id, viewport=DESKTOP, scheme="light", lang="en",
          touch=False):
    context = new_context(viewport=viewport, color_scheme=scheme, has_touch=touch)
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    posts = []
    page.on("request", lambda request: posts.append(request.url)
            if request.method == "POST" else None)
    _login(page, server.base_url())
    page.goto(server.base_url() + "/fleet?frame=" + frame_id)
    page.locator(".profile-choice").wait_for(state="visible")
    return context, page, posts


def _slug(frame_id):
    return frame_id.replace("_", "-")


def _checked(page):
    return page.locator('.profile-choice input[name="profile"]:checked').get_attribute("value")


def _dialog(page, target, frame_id):
    return page.locator("#profile-to-%s-%s" % (target, _slug(frame_id)))


def _choose(page, target):
    page.locator(".profile-choice__option--%s" % target).click()


@pytest.mark.parametrize("close", ["cancel", "escape", "cross"])
def test_a_cancelled_choice_keeps_the_stored_tile_and_posts_nothing(rig, new_context, close):
    server, seed = rig
    context, page, posts = _open(new_context, server, seed.live_id)
    try:
        assert _checked(page) == "plane"
        _choose(page, "photo")
        dialog = _dialog(page, "photo", seed.live_id)
        dialog.wait_for(state="visible")
        assert dialog.evaluate("d => d.open")
        assert _checked(page) == "plane"
        submit = dialog.locator('button[type="submit"]')
        page.wait_for_function("b => document.activeElement === b", arg=submit.element_handle())
        assert submit.inner_text() == "Change profile"
        if close == "cancel":
            dialog.locator(".modal__dismiss").click()
        elif close == "escape":
            page.keyboard.press("Escape")
        else:
            dialog.locator(".modal__close").click()
        dialog.wait_for(state="hidden")
        assert _checked(page) == "plane"
        page.wait_for_timeout(200)
        assert posts == []
    finally:
        context.close()


def test_change_profile_posts_and_the_page_shows_the_new_tile(rig, new_context):
    server, seed = rig
    context, page, posts = _open(new_context, server, seed.live_id)
    try:
        _choose(page, "photo")
        dialog = _dialog(page, "photo", seed.live_id)
        dialog.wait_for(state="visible")
        with page.expect_navigation():
            dialog.locator('button[type="submit"]').click()
        page.locator(".profile-choice").wait_for(state="visible")
        assert _checked(page) == "photo"
        assert "Profile changed" in page.locator("body").inner_text()
        assert len(posts) == 1 and posts[0].endswith("/fleet/frames/%s/profile" % seed.live_id)
    finally:
        context.close()


def test_the_arrow_keys_ask_before_a_change(rig, new_context):
    server, seed = rig
    context, page, posts = _open(new_context, server, seed.live_id)
    try:
        page.locator('.profile-choice input[value="plane"]').focus()
        page.keyboard.press("ArrowRight")
        dialog = _dialog(page, "both", seed.live_id)
        dialog.wait_for(state="visible")
        assert _checked(page) == "plane"
        page.keyboard.press("Escape")
        dialog.wait_for(state="hidden")
        assert _checked(page) == "plane"
        page.wait_for_function(
            "() => document.activeElement && document.activeElement.value === 'plane'")
        assert posts == []
    finally:
        context.close()


def test_a_pending_frame_asks_and_stores_alike(rig, new_context):
    server, seed = rig
    context, page, posts = _open(new_context, server, seed.pending_id)
    try:
        _choose(page, "both")
        dialog = _dialog(page, "both", seed.pending_id)
        dialog.wait_for(state="visible")
        assert _checked(page) == "plane"
        dialog.locator(".modal__dismiss").click()
        dialog.wait_for(state="hidden")
        assert _checked(page) == "plane" and posts == []
        _choose(page, "both")
        dialog.wait_for(state="visible")
        with page.expect_navigation():
            dialog.locator('button[type="submit"]').click()
        page.locator(".profile-choice").wait_for(state="visible")
        assert _checked(page) == "both"
    finally:
        context.close()


_GEOMETRY = """() => {
  const row = document.querySelector('.fleet-tile--profile');
  const name = row.querySelector('.fleet-tile__label').getBoundingClientRect();
  const group = row.querySelector('.profile-choice').getBoundingClientRect();
  const tiles = [...row.querySelectorAll('.profile-choice__option')].map(
    t => t.getBoundingClientRect()).map(r => [r.left, r.top, r.width, r.height]);
  const r = row.getBoundingClientRect();
  return {name: [name.left, name.top, name.bottom], group: [group.left, group.right, group.width],
          row: [r.left, r.right], tiles,
          scroll: document.documentElement.scrollWidth - document.documentElement.clientWidth};
}"""


def test_on_a_phone_the_tiles_fill_the_row_under_its_name(rig, new_context):
    server, seed = rig
    context, page, _posts = _open(new_context, server, seed.live_id, viewport=PHONE)
    try:
        geo = page.evaluate(_GEOMETRY)
        assert geo["scroll"] <= 0, geo
        tops = {round(t[1]) for t in geo["tiles"]}
        assert len(tops) == 1 and min(tops) > geo["name"][2], geo
        assert all(abs(t[3] - 64) <= 1 for t in geo["tiles"]), geo
        widths = [t[2] for t in geo["tiles"]]
        assert max(widths) - min(widths) <= 1, geo
        assert geo["group"][2] >= (geo["row"][1] - geo["row"][0]) - 2 * 16, geo
    finally:
        context.close()


def test_from_960px_the_tiles_are_one_line_at_the_right(rig, new_context):
    server, seed = rig
    context, page, _posts = _open(new_context, server, seed.live_id)
    try:
        geo = page.evaluate(_GEOMETRY)
        tops = {round(t[1]) for t in geo["tiles"]}
        assert len(tops) == 1, geo
        assert all(28 <= t[3] <= 34 for t in geo["tiles"]), geo
        assert abs(geo["group"][2] - 400) <= 1, geo
        assert geo["group"][0] > geo["name"][0] + 200, geo
    finally:
        context.close()


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_under_a_finger_each_tile_is_a_44px_target(rig, new_context, viewport):
    server, seed = rig
    context, page, _posts = _open(
        new_context, server, seed.live_id, viewport=PHONE if viewport == "phone" else DESKTOP,
        touch=True)
    try:
        boxes = page.locator(".profile-choice__input").evaluate_all(
            "es => es.map(e => e.getBoundingClientRect()).map(r => [r.width, r.height])")
        assert len(boxes) == 3 and all(w >= 44 and h >= 44 for w, h in boxes), boxes
        page.locator(".profile-choice__option--photo").tap()
        _dialog(page, "photo", seed.live_id).wait_for(state="visible")
        assert _checked(page) == "plane"
    finally:
        context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_the_row_reads_at_four_and_a_half_to_one(rig, new_context, scheme, viewport):
    server, seed = rig
    context, page, _posts = _open(
        new_context, server, seed.live_id, viewport=PHONE if viewport == "phone" else DESKTOP,
        scheme=scheme)
    try:
        row = page.locator(".fleet-tile--profile")
        texts = [row.locator(".fleet-tile__label"), row.locator(".profile-choice__hint")]
        texts += [row.locator(".profile-choice__label").nth(i) for i in range(3)]
        for locator in texts:
            assert ink_contrast(locator) >= 4.5, (locator, scheme, viewport)
    finally:
        context.close()


def test_the_focused_tile_shows_the_focus_ring(rig, new_context):
    server, seed = rig
    context, page, _posts = _open(new_context, server, seed.live_id)
    try:
        page.locator('.profile-choice input[value="plane"]').focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        outline = page.locator(".profile-choice__option--plane").evaluate(
            "e => getComputedStyle(e).outlineStyle + ' ' + getComputedStyle(e).outlineWidth")
        assert outline == "solid 2px", outline
    finally:
        context.close()
