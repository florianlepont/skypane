# SPDX-License-Identifier: AGPL-3.0-only
"""The administrator Console below 960px: the flat look of the desktop Console on a phone.

Every check opens a Console page at a phone width in both themes and reads what the browser
computed: the one flat page colour, the 44px rows with the zebra tint and no card, and the
sub-heading voice. The personal pages and the Console from 960px are held by their own tests.
"""
import pytest

from companion.browser.test_browser_console_helpers import (
    console_page, console_rig, resolve_in_scope)

THEMES = ("light", "dark")
PHONE = {"width": 390, "height": 844}
ROW_PX = 44

_VISIBLE = "e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'"

_PAGE_PAINT = """() => { const s = getComputedStyle(document.documentElement);
  return [s.backgroundColor, s.backgroundImage]; }"""

_FLEET_ROWS = """() => {
  const visible = %s;
  return [...document.querySelectorAll('.fleet-list .group > .row.fleet-frame-row')]
    .filter(visible).map(row => {
      const main = row.querySelector('.row__main');
      const s = getComputedStyle(row), m = getComputedStyle(main);
      return {height: main.getBoundingClientRect().height, fill: s.backgroundColor,
              shadow: s.boxShadow, mainShadow: m.boxShadow,
              radius: parseFloat(m.borderTopLeftRadius)};
    });
}""" % _VISIBLE

_GROUPS = """() => [...document.querySelectorAll('.fleet-list .group')].filter(%s).map(g => {
  const s = getComputedStyle(g);
  return {fill: s.backgroundColor, border: s.borderTopWidth, radius: s.borderTopLeftRadius,
          shadow: s.boxShadow};
})""" % _VISIBLE

_HEADINGS = """() => [...document.querySelectorAll('main .fleet-list-group > .section-label')]
  .filter(%s).map(e => { const s = getComputedStyle(e);
    return {text: e.textContent.trim(), size: s.fontSize, weight: s.fontWeight,
            transform: s.textTransform}; })""" % _VISIBLE


@pytest.fixture(scope="module")
def rig(module_app_server_factory):
    return console_rig(module_app_server_factory)


def _token(page, name):
    probe = {"kind": "color", "token": name, "expected": "#000000"}
    return resolve_in_scope(page, [probe])[0]["actual"]


@pytest.mark.parametrize("theme", THEMES)
def test_a_phone_console_page_is_on_the_one_flat_page_colour(new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", PHONE, theme=theme) as page:
        assert page.evaluate(_PAGE_PAINT) == [_token(page, "--console-page"), "none"]


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_fleet_list_is_flat_44px_rows_with_the_zebra_tint(new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", PHONE, theme=theme) as page:
        zebra = _token(page, "--console-zebra")
        rows = page.evaluate(_FLEET_ROWS)
        assert len(rows) >= 3, rows
        for row in rows:
            assert row["height"] >= ROW_PX, row
            assert row["shadow"] == "none" and row["mainShadow"] == "none", row
        assert rows[0]["fill"] != zebra and rows[1]["fill"] == zebra, rows[:2]
        for group in page.evaluate(_GROUPS):
            assert group["border"] == "0px" and group["shadow"] == "none", group
            assert group["radius"] == "0px" and group["fill"] == "rgba(0, 0, 0, 0)", group


@pytest.mark.parametrize("theme", THEMES)
def test_the_phone_fleet_groups_use_the_sub_heading_voice(new_context, rig, theme):
    with console_page(new_context, rig.server, "/fleet", PHONE, theme=theme) as page:
        headings = page.evaluate(_HEADINGS)
        assert headings, "no group heading"
        for heading in headings:
            assert (heading["size"], heading["weight"], heading["transform"]) == (
                "13px", "700", "uppercase"), heading
