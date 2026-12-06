# SPDX-License-Identifier: AGPL-3.0-only
"""Shared pieces of the Console browser tests: a seeded server, a signed-in administrator page
on a Console route (with a touch-pointer option), and a probe that resolves a custom property
on the Console scope element rather than on `<body>`."""
import contextlib

import animation_settle
import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_ux_helpers import seed_state_dir

__test__ = False

CONSOLE_SCOPE = ".dashboard-shell--console"
CONSOLE_SHEET_PREFIX = "/static/style-console"

_MATCHES = "query => matchMedia(query).matches"
COARSE_QUERIES = ("(any-pointer: coarse)", "(pointer: coarse)")


def seed_console(state_dir):
    """The browser fixture plus the fleet (a live, an owned, a pending and a retired frame);
    returns the fleet seed."""
    seed_state_dir(state_dir)
    return fx.seed_fleet(state_dir)


class ConsoleRig:
    """A started read-only server and the ids its fleet was seeded with."""

    def __init__(self, server, seed):
        self.server = server
        self.seed = seed


def console_rig(module_app_server_factory):
    """Start a module-wide server seeded by `seed_console`."""
    seeds = []

    def seed(state_dir):
        seeds.append(seed_console(state_dir))

    server = module_app_server_factory(seed=seed, fake_providers=True)
    return ConsoleRig(server, seeds[0])


@contextlib.contextmanager
def console_page(new_context, server, path, viewport, theme=None, lang="en", coarse=False,
                 **context_kwargs):
    """A page signed in as an administrator on `path`, loaded and settled.

    `theme` is an explicit theme ("light" or "dark"), sent as the theme cookie so the server
    renders it into `html[data-ui-theme]`; None leaves the served Auto theme, which follows the
    `color_scheme` context option. `coarse=True` gives the context a touch screen
    (`has_touch=True`): Chromium then reports `(any-pointer: coarse)` and `(pointer: coarse)`
    even at a desktop width, which is what a touch laptop or a tablet does. No script emulation
    of the media query is needed, and the page asserts both queries match before it is
    yielded, so a touch check can never pass on a mouse-only context.
    """
    options = dict(context_kwargs)
    options.setdefault("reduced_motion", "reduce")
    if coarse:
        options["has_touch"] = True
    context = new_context(viewport=viewport, **options)
    try:
        base = server.base_url()
        name, value = fx.admin_cookie(server.state_dir).split("=", 1)
        cookies = [
            {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"},
            {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base}]
        if theme is not None:
            cookies.append({"name": auth.UI_THEME_COOKIE_NAME, "value": theme, "url": base})
        context.add_cookies(cookies)
        page = context.new_page()
        page.goto(base + path)
        page.locator("main").wait_for(state="visible")
        page.wait_for_function(animation_settle.SETTLED, timeout=15000)
        if theme is not None:
            assert page.evaluate("() => document.documentElement.dataset.uiTheme") == theme
        if coarse:
            for query in COARSE_QUERIES:
                assert page.evaluate(_MATCHES, query), query
        yield page
    finally:
        context.close()


# Resolves each check through a probe appended inside the element matching `scope`, so a token
# declared on that element is seen; the browser's own serialisation of the token and of the
# expected value is compared. `unset` is what an undefined token falls back to, so an expected
# value equal to it, or a token that is missing, cannot pass.
_RESOLVE_IN_SCOPE = """args => {
  const scope = document.querySelector(args.scope);
  if (!scope) { throw new Error('no element matches ' + args.scope); }
  const host = document.createElement('div');
  host.style.cssText = 'color: rgb(1, 2, 3); letter-spacing: 7.77px;';
  scope.appendChild(host);
  const prop = {color: 'color', length: 'letterSpacing', time: 'transitionDuration',
                easing: 'transitionTimingFunction'};
  const resolve = (name, value) => {
    const el = document.createElement('span');
    el.style[name] = value;
    host.appendChild(el);
    const out = getComputedStyle(el)[name];
    el.remove();
    return out;
  };
  const out = args.checks.map(c => {
    if (c.kind === 'raw') {
      const actual = getComputedStyle(scope).getPropertyValue(c.token).trim();
      return {token: c.token, expected: c.expected, actual: actual, problem: null};
    }
    const name = prop[c.kind];
    const expected = resolve(name, c.expected);
    const unset = resolve(name, 'unset');
    return {token: c.token, expected: expected,
            actual: resolve(name, 'var(' + c.token + ')'),
            problem: expected === unset ? 'the expected value does not parse' : null};
  });
  host.remove();
  return out;
}"""


def resolve_in_scope(page, checks, scope=CONSOLE_SCOPE):
    """Resolve each check `{"kind", "token", "expected"}` inside the first element matching
    `scope`; one `{"token", "expected", "actual", "problem"}` per check, in order. Raises when
    nothing matches `scope`."""
    results = page.evaluate(_RESOLVE_IN_SCOPE, {"scope": scope, "checks": checks})
    assert len(results) == len(checks)
    return results
