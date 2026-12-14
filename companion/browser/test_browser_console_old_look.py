# SPDX-License-Identifier: AGPL-3.0-only
"""No older Console look waits in the shared stylesheets.

The Console draws itself with its own sheets (`style-console*.css`). A rule of a shared sheet
(`style.css`, `style-admin.css`, the area and component sheets) that only a Console page matches
and that the Console sheets fully override is a piece of an older look: it paints nothing today
and would come back the day a Console rule changes. This guard opens every swept Console route
at four widths and, for each such rule, removes it from the live page and compares the computed
style of every element it matches (and the inherited style of their children) before and after.
A rule that changes nothing on any Console page and matches nothing on a personal page is named.

Rules that only apply in a state the guard does not open are not judged: a rule behind a user
state (`:hover`, `:focus`, `:checked`, `[hidden]`, the script gate), one that declares a custom
property, one inside a media or container condition that does not hold at the width, and the
frame-preparation and calibration views, which their own phases still change.
"""
import pytest

from companion.browser.test_browser_console_helpers import console_page
from console_sweep_support import SWEEP_ROUTES, sweep_path, sweep_rig

pytestmark = pytest.mark.browser

WIDTHS = (390, 768, 960, 1280)
HEIGHT = 900

# Personal pages, signed in as the same administrator: a rule any of them matches is shared and
# stays, whatever the Console does with it. Map pages are left out (their tiles are remote).
PERSONAL_ROUTES = (
    "/", "/display", "/display/arrivals", "/display/special-looks", "/display/calendar",
    "/display/calendar-look", "/display/screen", "/display/layout", "/flights", "/airlines",
    "/account", "/frame-settings", "/frame-data", "/pair-frame", "/components", "/settings",
    "/update-settings", "/frame/name", "/display/special-looks/new", "/display/calendar/connect")

# Shared component rules kept on purpose: a personal page draws these components in a state this
# guard does not open (a dialog's select, a drawing or sparkline in a card, a battery card on a
# frame with readings), so a Console page overriding them says nothing about their use.
KEPT = (
    "style.css|.modal__body select",
    "style.css|.drawing__figure",
    "style.css|.sparkline",
    "style.css|.health-row__body",
    "style.css|.health-row__body > *",
    "style.css|.battery-readout__detail",
    "style.css|.battery-trend-section",
    "style.css|.battery-trend-section svg.drawing__figure:not(.icon)",
)

_SKIPPED_SELECTOR = (
    r"/:(hover|focus|focus-visible|focus-within|active|visited|checked|disabled|open|target|"
    r"indeterminate|placeholder-shown|user-invalid|invalid|popover-open|modal|autofill|"
    r"-webkit-autofill|has)\b|::(?!before|after)|\[hidden\]|js-gate|prepare|pair-|calibration|"
    r"selftest/")

# Every rule of a shared sheet that matches something, with the rule's own key.
_SHARED_RULES = """() => {
  const keys = [];
  const strip = s => s.replace(/::?(before|after)\\b/g, '');
  const walk = (list, sheet, media) => { for (const r of list.cssRules) {
    if (r.cssRules && !r.selectorText) { walk(r, sheet, media + '@' + r.conditionText + ' '); continue; }
    if (!r.selectorText) continue;
    try { if (document.querySelector(strip(r.selectorText))) keys.push(sheet + '|' + media + r.selectorText); }
    catch (e) { /* a selector this browser cannot query is not judged */ }
  } };
  for (const s of document.styleSheets) {
    const sheet = (s.href || '').split('/').pop().split('?')[0];
    if (sheet && !sheet.startsWith('style-console')) walk(s, sheet, '');
  }
  return keys;
}"""

# For each shared rule a Console element matches: "dead" when removing it changes nothing. A key is
# the sheet, the conditions the rule sits in, and its selector.
_JUDGE = """skipped => {
  const SKIP = new RegExp(skipped.slice(1, -1));
  const INHERITED = ['color', 'font-family', 'font-size', 'font-weight', 'font-style',
    'line-height', 'letter-spacing', 'text-align', 'text-transform', 'visibility', 'white-space',
    'word-break', 'overflow-wrap'];
  // A transition would hand back the old value for a moment after a rule goes.
  const still = document.createElement('style');
  still.textContent = '*, *::before, *::after { transition: none !important; }';
  document.head.append(still);
  const root = document.querySelector('.dashboard-shell--console');
  const inScope = e => root.contains(e) || !!e.closest('.tab-bar');
  const full = (e, p) => { const s = getComputedStyle(e, p); const o = [];
    for (let i = 0; i < s.length; i++) o.push(s.item(i) + ':' + s.getPropertyValue(s.item(i)));
    return o.join(';'); };
  const inherited = e => { const s = getComputedStyle(e);
    return INHERITED.map(k => s.getPropertyValue(k)).join('|'); };
  const snap = (els, pseudo) => els.slice(0, 25).map(e =>
    full(e) + (pseudo ? '#' + full(e, '::before') + '#' + full(e, '::after') : '')
    + '#' + [...e.children].slice(0, 20).map(inherited).join('/')).join('\\n');
  const holds = r => {
    if (r instanceof CSSMediaRule) return matchMedia(r.conditionText).matches;
    if (r instanceof CSSSupportsRule) return CSS.supports(r.conditionText);
    return false;
  };
  const out = {};
  const visit = (list, sheet, media) => {
    for (let i = 0; i < list.cssRules.length; i++) {
      const r = list.cssRules[i];
      if (r.cssRules && !r.selectorText) {
        if (holds(r)) visit(r, sheet, media + '@' + r.conditionText + ' ');
        continue;
      }
      if (!r.selectorText || SKIP.test(r.selectorText)
          || /--[\\w-]+\\s*:|animation/.test(r.style.cssText)) continue;
      let els;
      try { els = [...document.querySelectorAll(r.selectorText.replace(/::?(before|after)\\b/g, ''))]
        .filter(inScope); } catch (e) { continue; }
      if (!els.length) continue;
      const pseudo = /::?(before|after)/.test(r.selectorText);
      const before = snap(els, pseudo), text = r.cssText;
      list.deleteRule(i);
      const after = snap(els, pseudo);
      list.insertRule(text, i);
      out[sheet + '|' + media + r.selectorText] = before === after ? 'dead' : 'live';
    }
  };
  for (const s of document.styleSheets) {
    const sheet = (s.href || '').split('/').pop().split('?')[0];
    if (sheet && !sheet.startsWith('style-console')) visit(s, sheet, '');
  }
  still.remove();
  return out;
}"""


@pytest.fixture(scope="module")
def rig(module_app_server_factory, tmp_path_factory):
    return sweep_rig(module_app_server_factory, tmp_path_factory)


def test_no_shared_rule_is_an_older_console_look_that_the_console_sheets_override(
        new_context, rig):
    shared, verdicts = set(), {}
    for width in (390, 1280):
        for route in PERSONAL_ROUTES:
            with console_page(new_context, rig.server, route, {"width": width, "height": HEIGHT},
                              theme="light") as page:
                shared.update(page.evaluate(_SHARED_RULES))
    for width in WIDTHS:
        for route in SWEEP_ROUTES:
            with console_page(new_context, rig.server, sweep_path(rig, route),
                              {"width": width, "height": HEIGHT}, theme="light") as page:
                for key, verdict in page.evaluate(_JUDGE, _SKIPPED_SELECTOR).items():
                    verdicts.setdefault(key, set()).add(verdict)
    old_look = sorted(key for key, seen in verdicts.items()
                      if seen == {"dead"} and key not in shared and key not in KEPT)
    assert old_look == [], "\n".join(old_look)
