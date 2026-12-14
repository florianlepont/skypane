# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the release surfaces of the administrator Console from 960px: the fleet
release policy page with its rollout bar, a frame's Versions page and the Releases page. At 1280
and 1000px in Light and Dark they are flat (no shadow, no surface radius above 6px, hairline
borders) with compact controls, and their text and their emphasis (segment, chip and button colours,
Pause, Stop promotion, the critical chip, the rollout counts in words) are exactly what the page
shows without the Console stylesheets. Under a touch pointer every control is drawn as it is for a
mouse and keeps a 44px hit area that never covers a neighbour."""
import re

import console_release_support as crs
import pytest

from companion.browser.test_browser_console_helpers import (
    CONTROL_PX, CONTROLS_JS, RADII_JS, SHADOWS_JS, ConsoleRig, assert_hit_area, assert_same_drawing,
    backdrop_offenders, console_page, drawn_rects, same_drawing_label, seed_console,
    set_console_sheets_enabled)

pytestmark = pytest.mark.browser

WIDE = {"width": 1280, "height": 900}
VIEWPORTS = (pytest.param(WIDE, id="1280"), pytest.param({"width": 1000, "height": 800}, id="1000"))
THEMES = ("light", "dark")
PAGES = ("policy", "promote", "versions", "releases")
COMPACT_PX = CONTROL_PX


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    """The Console fleet and a rollout: a promoted critical release, a paused one and a frame in
    error, plus a firmware type no frame has (the Releases page is served for it)."""
    seeds = []

    def seed(state_dir):
        seeds.append(seed_console(state_dir))
        crs.seed_release_pages(state_dir)

    server = module_app_server_factory(
        seed=seed, fake_providers=True, env_overrides=crs.SECOND_HARDWARE_ENV)
    return ConsoleRig(server, seeds[0])


def _path(rig, name):
    return {
        "policy": crs.POLICY_ROUTE,
        "promote": "%s?type=%s" % (crs.POLICY_ROUTE, crs.FRAMELESS_TYPE),
        "versions": "/fleet?frame=%s&view=versions" % rig.seed.live_id,
        "releases": crs.RELEASES_ROUTE,
    }[name]


def _open(new_context, rig, name, viewport=WIDE, theme="light", **kwargs):
    return console_page(new_context, rig.server, _path(rig, name), viewport, theme=theme, **kwargs)


# Every visible element of the page that is not fully round and draws a border or a fill with a
# corner radius above 6px (a pill, a dot and a switch are round by design).
_BIG_RADIUS = """() => [...document.querySelectorAll('.dashboard-shell--console main *')]
  .filter(e => e.getClientRects().length > 0 && !e.matches('.switch, .switch *, .dot, [class*="pill"]'))
  .map(e => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    const radius = Math.max(...[s.borderTopLeftRadius, s.borderTopRightRadius,
      s.borderBottomLeftRadius, s.borderBottomRightRadius].map(parseFloat));
    const drawn = parseFloat(s.borderTopWidth) > 0 || parseFloat(s.borderLeftWidth) > 0
      || s.backgroundColor !== 'rgba(0, 0, 0, 0)';
    const round = radius >= Math.min(r.width, r.height) / 2 - 0.5;
    return {name: e.tagName.toLowerCase() + '.' + String(e.className).trim().split(/\\s+/).join('.'),
            radius: radius, drawn: drawn, round: round};
  }).filter(f => f.drawn && f.radius > 6 && !f.round)"""

# The sections that carry the page: a hairline at most, never a thick edge (the rollout card
# keeps the heavier outline of its state, pinned below).
_THICK_EDGES = """() => [...document.querySelectorAll(
    '.dashboard-shell--console main :is(.update-cta:not(.update-cta--rollout), .update-card, '
    + '.release-policy, .release-policy-errors, .update-versions, .update-confirm)')]
  .filter(e => e.getClientRects().length > 0)
  .map(e => {
    const s = getComputedStyle(e);
    return {name: e.className, widths: [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth,
                                       s.borderLeftWidth].map(parseFloat)};
  }).filter(f => Math.max(...f.widths) > 1)"""


# The cards of the pages: their edges and fill as drawn (the rollout card is drawn apart).
_CARDS = """() => [...document.querySelectorAll(
    '.dashboard-shell--console main :is(.update-cta:not(.update-cta--rollout), .update-hist__list, .release-policy .group, '
    + '.fleet-versions .group, .promote .group--panel)')]
  .filter(e => e.getClientRects().length > 0)
  .map(e => {
    const s = getComputedStyle(e);
    return {name: e.className, top: parseFloat(s.borderTopWidth),
            bottom: parseFloat(s.borderBottomWidth),
            sides: [parseFloat(s.borderLeftWidth), parseFloat(s.borderRightWidth)],
            radius: parseFloat(s.borderTopLeftRadius), fill: s.backgroundColor};
  })"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("name", PAGES)
def test_the_release_page_is_flat(new_context, rig, name, viewport, theme):
    with _open(new_context, rig, name, viewport, theme) as page:
        assert backdrop_offenders(page) == []
        assert page.evaluate(SHADOWS_JS) == []
        assert page.evaluate(RADII_JS) == []
        assert page.evaluate(_BIG_RADIUS) == []
        assert page.evaluate(_THICK_EDGES) == []


_LINK_BUTTONS = """() => [...document.querySelectorAll('.dashboard-shell--console main a.btn')]
  .filter(e => e.checkVisibility({visibilityProperty: true, contentVisibilityAuto: true}))
  .map(e => ({name: e.className, height: e.getBoundingClientRect().height}))"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("name", PAGES)
def test_every_visible_button_and_field_of_a_release_page_is_control_height(
        new_context, rig, name, viewport, theme):
    with _open(new_context, rig, name, viewport, theme) as page:
        controls = page.evaluate(CONTROLS_JS) + page.evaluate(_LINK_BUTTONS)
        assert controls, name
        for control in controls:
            assert abs(control["height"] - COMPACT_PX) <= 1, (name, control)


# The switch between hardware types is a control-height track on both pages: the Releases page's chooser
# and the policy page's strip of links.
_TRACK = """() => {
  const e = document.querySelector('.dashboard-shell--console main :is(.theme-form, .release-type-nav)');
  return e.getBoundingClientRect().height;
}"""

_STRIP_LINKS = """() => [...document.querySelectorAll(
    '.dashboard-shell--console main .release-type-nav a.personalisation-nav__link')]
  .map(e => e.getBoundingClientRect().height)"""


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_releases_type_switch_is_a_control_height_track(new_context, rig, viewport):
    with _open(new_context, rig, "releases", viewport) as page:
        assert abs(page.evaluate(_TRACK) - COMPACT_PX) <= 1


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_policy_type_strip_is_a_control_height_track_of_segments(new_context, rig, viewport):
    with _open(new_context, rig, "policy", viewport) as page:
        assert abs(page.evaluate(_TRACK) - COMPACT_PX) <= 1
        heights = page.evaluate(_STRIP_LINKS)
        assert len(heights) == 2
        for height in heights:
            assert abs(height - COMPACT_PX) <= 1, heights


# What the page says: the text of main, as a person reads it, whatever the stylesheets.
_TEXT = "() => document.querySelector('main').textContent.replace(/\\s+/g, ' ').trim()"


@pytest.mark.parametrize("name", PAGES)
def test_the_text_of_a_release_page_is_what_it_is_without_the_console_sheets(
        new_context, rig, name):
    with _open(new_context, rig, name) as page:
        with_sheets = page.evaluate(_TEXT)
        assert set_console_sheets_enabled(page, False) > 0
        assert page.evaluate(_TEXT) == with_sheets
    assert len(with_sheets) > 50


# The colours of what carries a warning or a state: rollout segments and counts, chips, dots and
# every button. A button keeps its fill, its text colour and its border colour.
_EMPHASIS = """() => {
  // A colour as the pixel it paints, so two spellings of one colour (srgb and oklab) agree.
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const ctx = canvas.getContext('2d', {willReadFrequently: true});
  const pixel = value => {
    ctx.clearRect(0, 0, 1, 1);
    ctx.fillStyle = '#000';
    ctx.fillStyle = value;
    ctx.fillRect(0, 0, 1, 1);
    return Array.from(ctx.getImageData(0, 0, 1, 1).data).join(',');
  };
  return [...document.querySelectorAll(
    '.dashboard-shell--console main :is(.rollout-bar__seg, .rollout-pills > *, .rollout-pills .dot, '
    + '.row__chip, .banner__pill, .update-item__dot, .dot, .btn, button, .switch)')]
  // The critical switch's tile is not drawn in the Console, so it has no colour to keep.
  .filter(e => e.getClientRects().length > 0 && !e.closest('.update-cta__chip')
    && !e.matches('.promote-critical__badge'))
  .map(e => {
    const s = getComputedStyle(e);
    return [e.tagName.toLowerCase() + '.' + String(e.className).trim(),
            (e.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 30),
            pixel(s.color), pixel(s.backgroundColor), pixel(s.borderTopColor)].join(' | ');
  });
}"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("name", PAGES)
def test_segments_chips_and_buttons_keep_their_colours(new_context, rig, name, theme):
    with _open(new_context, rig, name, theme=theme) as page:
        with_sheets = page.evaluate(_EMPHASIS)
        assert set_console_sheets_enabled(page, False) > 0
        assert page.evaluate(_EMPHASIS) == with_sheets
    # The promote card holds the Newest pill and its button; the other pages hold more.
    assert len(with_sheets) >= 2, name


_ROLLOUT = """() => {
  const bar = document.querySelector('.rollout-bar');
  const visible = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
  const pills = document.querySelector('.rollout-pills');
  return {
    bar: visible(bar), bar_h: bar.getBoundingClientRect().height,
    segments: [...bar.querySelectorAll('.rollout-bar__seg')].map(
      e => ({w: e.getBoundingClientRect().width, fill: getComputedStyle(e).backgroundColor})),
    pills: [...pills.children].map(e => e.textContent.trim().replace(/\\s+/g, ' ')),
    pills_visible: visible(pills),
  };
}"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_rollout_bar_shows_every_segment_and_its_count_in_words(
        new_context, rig, viewport, theme):
    with _open(new_context, rig, "policy", viewport, theme) as page:
        facts = page.evaluate(_ROLLOUT)
    assert facts["bar"] and facts["pills_visible"]
    assert facts["bar_h"] >= 4
    assert len(facts["segments"]) >= 2
    assert all(segment["w"] > 0 for segment in facts["segments"]), facts
    assert all(segment["fill"] != "rgba(0, 0, 0, 0)" for segment in facts["segments"]), facts
    # Each count is a number followed by its state in words. The waiting count includes the
    # fixture's default frame, which has not checked in.
    assert facts["pills"] == ["0 up to date", "2 waiting", "1 in error"], facts


def test_pause_cancel_and_the_critical_chip_keep_their_words(new_context, rig):
    with _open(new_context, rig, "policy") as page:
        for name in ("Pause", "Stop promotion"):
            button = page.get_by_role("button", name=name, exact=True)
            assert button.is_visible(), name
        assert page.get_by_text("Critical release", exact=True).is_visible()
    with _open(new_context, rig, "versions") as page:
        for word in ("Running", "Promoted", "Critical", "Paused"):
            assert page.locator(".banner__pill", has_text=re.compile("^%s$" % word)).first.is_visible()


_SUBMIT_INSTALL_FORM = (
    "() => HTMLFormElement.prototype.submit.call("
    "document.querySelector('.update-cta form'))")


def test_the_install_confirmation_page_is_flat_with_compact_buttons(new_context, rig):
    with _open(new_context, rig, "versions") as page:
        # The server's own confirmation (the gate without scripts): the form is submitted
        # past the dialog the script would open, and nothing is scheduled by it.
        with page.expect_navigation():
            page.evaluate(_SUBMIT_INSTALL_FORM)
        assert page.locator(".update-confirm").is_visible()
        assert page.evaluate(SHADOWS_JS) == []
        assert page.evaluate(_BIG_RADIUS) == []
        assert page.evaluate(_THICK_EDGES) == []
        for control in page.evaluate(CONTROLS_JS):
            assert abs(control["height"] - COMPACT_PX) <= 1, control


# --- touch: the same drawing and an invisible 44px hit area -------------------------------

_DRAWN = ("main button", "main a.btn", "main summary", "main a.personalisation-nav__link")


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("name", PAGES)
def test_touch_draws_the_release_controls_as_a_mouse_does_with_a_44px_hit_area(
        new_context, rig, name, theme):
    with _open(new_context, rig, name, theme=theme) as fine:
        fine_rects = {selector: drawn_rects(fine, selector) for selector in _DRAWN}
    with _open(new_context, rig, name, theme=theme, coarse=True) as coarse:
        coarse_rects = {selector: drawn_rects(coarse, selector) for selector in _DRAWN}
        for selector in _DRAWN:
            if fine_rects[selector] or coarse_rects[selector]:
                assert_same_drawing(
                    same_drawing_label(fine_rects[selector]),
                    same_drawing_label(coarse_rects[selector]))
        touched = 0
        for selector in _DRAWN:
            for index in range(coarse.locator(selector).count()):
                control = coarse.locator(selector).nth(index)
                if control.is_visible():
                    assert_hit_area(coarse, control)
                    touched += 1
    assert touched >= 2, name


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("name", PAGES)
def test_a_card_is_a_section_without_a_box_or_a_rule_below_it(new_context, rig, name, theme):
    with _open(new_context, rig, name, theme=theme) as page:
        cards = page.evaluate(_CARDS)
    assert cards, name
    for card in cards:
        assert card["sides"] == [0, 0], card
        assert card["top"] <= 1 and card["bottom"] == 0, card
        assert card["radius"] == 0 and card["fill"] == "rgba(0, 0, 0, 0)", card


# The rollout is the page's lead block: a one pixel edge and the light tint of a second row, no
# shadow and no icon. Its state is told by the segments of its bar and its counts, which keep
# their colours.
_ROLLOUT_EDGE = """() => {
  const e = document.querySelector('.dashboard-shell--console main .update-cta--rollout');
  const s = getComputedStyle(e);
  return {widths: [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth, s.borderLeftWidth]
            .map(parseFloat),
          fill: s.backgroundColor, shadow: s.boxShadow,
          icon: getComputedStyle(e.querySelector('.update-cta__title > svg')).display};
}"""


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_rollout_is_a_tinted_lead_block_with_a_hairline_edge(new_context, rig, viewport, theme):
    with _open(new_context, rig, "policy", viewport, theme) as page:
        drawn = page.evaluate(_ROLLOUT_EDGE)
    assert drawn["widths"] == [1, 1, 1, 1], drawn
    assert drawn["fill"] != "rgba(0, 0, 0, 0)" and drawn["shadow"] == "none", drawn
    assert drawn["icon"] == "none", drawn


_PROMOTE_PARTS = """() => {
  const notice = document.querySelector('.release-policy > .toast--docked');
  const box = document.querySelector('.promote-critical input[type="checkbox"]').getBoundingClientRect();
  const s = getComputedStyle(notice);
  return {border: s.borderTopWidth, radius: parseFloat(s.borderTopLeftRadius), fill: s.backgroundColor,
          width: Math.round(box.width), height: Math.round(box.height)};
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_nothing_promoted_is_a_framed_notice_and_the_critical_switch_is_compact(
        new_context, rig, theme):
    with _open(new_context, rig, "promote", theme=theme) as page:
        found = page.evaluate(_PROMOTE_PARTS)
    assert found["border"] == "1px" and 0 < found["radius"] <= 6, found
    assert found["fill"] != "rgba(0, 0, 0, 0)", found
    assert (found["width"], found["height"]) == (32, 18), found


# --- the Versions page, polished: one gap, one band, quiet repeats --------------------------

PHONE_VIEWPORT = {"width": 390, "height": 844}
_SECTION_GAP = 56

_VERSIONS_PROBE = """() => {
  const rect = e => { const b = e.getBoundingClientRect(); return {top: b.top, bottom: b.bottom, left: b.left}; };
  const visible = e => e.getClientRects().length > 0;
  const blocks = [...document.querySelectorAll('.fleet-versions > *')].filter(visible);
  const band = document.querySelector('.fleet-versions .update-cta:not(.update-cta--ok)');
  const row = band && band.querySelector('.update-cta__row');
  const paint = e => { const s = getComputedStyle(e);
    return {border: parseFloat(s.borderTopWidth), radius: parseFloat(s.borderTopLeftRadius),
            fill: s.backgroundColor}; };
  const running = document.querySelector('.update-cta__running');
  const install = [...document.querySelectorAll('.update-item__action button')].map(b => {
    const s = getComputedStyle(b);
    return {text: b.textContent.trim(), underline: s.textDecorationLine,
            border: parseFloat(s.borderTopWidth), height: b.getBoundingClientRect().height};
  });
  const mode = document.querySelector('.fleet-versions .group > .row:has(.quick-action__form)');
  return {
    blocks: blocks.map(rect),
    band: band ? paint(band) : null, bandRow: row ? paint(row) : null,
    bandLeft: band ? rect(row && getComputedStyle(row).borderTopWidth !== '0px' ? row : band).left : null,
    runningLeft: running ? rect(running).left : null,
    notes: [...document.querySelectorAll('.update-item__count')].map(e => e.textContent.trim()),
    install: install,
    modeLabel: mode ? rect(mode.querySelector('.row__label')) : null,
    modeDetail: mode ? rect(mode.querySelector('.row__detail')) : null,
  };
}"""


@pytest.mark.parametrize("viewport", (WIDE, PHONE_VIEWPORT), ids=("1280", "390"))
def test_the_versions_sections_are_one_section_gap_apart(new_context, rig, viewport):
    with _open(new_context, rig, "versions", viewport) as page:
        blocks = page.evaluate(_VERSIONS_PROBE)["blocks"]
    assert len(blocks) >= 3
    for above, below in zip(blocks, blocks[1:]):
        assert abs(below["top"] - above["bottom"] - _SECTION_GAP) <= 2, (above, below)


@pytest.mark.parametrize("viewport", (WIDE, PHONE_VIEWPORT), ids=("1280", "390"))
def test_the_update_on_offer_is_a_flat_tinted_band_without_border_or_radius(
        new_context, rig, viewport):
    with _open(new_context, rig, "versions", viewport) as page:
        probe = page.evaluate(_VERSIONS_PROBE)
    band = probe["bandRow"] if viewport is WIDE else probe["band"]
    assert band["border"] == 0 and band["radius"] == 0
    assert band["fill"] not in ("rgba(0, 0, 0, 0)", "rgb(255, 255, 255)")
    if viewport is WIDE:
        # The band and the running version under it start at the same left edge.
        assert abs(probe["bandLeft"] - probe["runningLeft"]) <= 1


def test_a_phone_release_list_is_flat_not_a_card(new_context, rig):
    with _open(new_context, rig, "versions", PHONE_VIEWPORT) as page:
        card = page.evaluate("""() => { const s = getComputedStyle(
          document.querySelector('.fleet-versions .update-hist__list'));
          return [parseFloat(s.borderTopWidth), parseFloat(s.borderTopLeftRadius)]; }""")
    assert card == [0, 0]


def test_a_release_with_one_note_says_notes_without_a_count(new_context, rig):
    with _open(new_context, rig, "versions") as page:
        assert set(page.evaluate(_VERSIONS_PROBE)["notes"]) == {"Notes"}


def test_the_automatic_install_row_puts_its_sentence_under_its_label(new_context, rig):
    with _open(new_context, rig, "versions") as page:
        probe = page.evaluate(_VERSIONS_PROBE)
    label, detail = probe["modeLabel"], probe["modeDetail"]
    assert detail["top"] >= label["bottom"] - 1 and abs(detail["left"] - label["left"]) <= 1


def test_a_phone_install_action_is_a_button_not_an_underlined_link(new_context, rig):
    with _open(new_context, rig, "versions", PHONE_VIEWPORT) as page:
        installs = page.evaluate(_VERSIONS_PROBE)["install"]
    assert installs
    for install in installs:
        assert install["underline"] == "none" and install["border"] > 0
        assert install["height"] >= 44


# The phone release policy: the rollout's two actions side by side, no icon before its title, a
# thin progress bar, and every second policy row on the zebra tint.
_POLICY_PHONE = """() => {
  const box = e => { const b = e.getBoundingClientRect();
                     return {left: b.left, top: b.top, right: b.right, height: b.height}; };
  const visible = e => e.getClientRects().length > 0;
  const zebra = getComputedStyle(document.querySelector('.dashboard-shell--console'))
    .getPropertyValue('--console-zebra').trim();
  const probe = document.createElement('span');
  probe.style.color = zebra;
  document.body.append(probe);
  const tint = getComputedStyle(probe).color;
  probe.remove();
  return {
    actions: [...document.querySelectorAll('.update-actions--rollout .btn')].filter(visible).map(box),
    icon: [...document.querySelectorAll('.release-policy .update-cta__title > svg')].filter(visible).length,
    bar: box(document.querySelector('.release-policy .rollout-bar')),
    rows: [...document.querySelectorAll('.release-policy-rows .group > .row')]
      .map(r => getComputedStyle(r).backgroundColor),
    tint: tint,
  };
}"""


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_release_policy_puts_pause_and_stop_side_by_side(new_context, rig, theme):
    with _open(new_context, rig, "policy", PHONE_VIEWPORT, theme=theme) as page:
        probe = page.evaluate(_POLICY_PHONE)
    pause, stop = probe["actions"]
    assert abs(pause["top"] - stop["top"]) <= 1 and pause["right"] <= stop["left"], probe
    assert stop["right"] <= PHONE_VIEWPORT["width"] and min(pause["height"], stop["height"]) >= 44
    assert probe["icon"] == 0, probe
    assert probe["bar"]["height"] <= 6, probe
    assert len(probe["rows"]) >= 2 and probe["rows"][1] == probe["tint"], probe
