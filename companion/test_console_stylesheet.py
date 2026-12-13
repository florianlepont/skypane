# SPDX-License-Identifier: AGPL-3.0-only
"""Parsed guards on the served Console stylesheet: every rule is written under the Console
scope, every declaration that paints sits in a screen media query of 960px or wider, no other
sheet names the scope, and the Console colours reach their contrast floors in both themes.

The sheets are read from the running server and parsed with `companion_markup.css_rules`,
never searched as text.
"""
import re

import pytest

from companion import static_files
from companion_app_server import get
from console_manifest import console_manifest
from companion_markup import css_rules, custom_properties
from skypane_contrast_check import WCAG_AA_NORMAL_TEXT, WCAG_AA_UI_COMPONENT, contrast_ratio

SCOPE = "dashboard-shell--console"
THEME_PREFIX = r'(?:html(?:\[data-ui-theme="dark"\]|:not\(\[data-ui-theme="light"\]\)) )?'
_SCOPE_FORM = re.compile(
    r"^" + THEME_PREFIX + r"\." + SCOPE + r"(?![\w-])"
    r"|^\.dashboard-shell\." + SCOPE + r"(?![\w-])"
    r"|^html(?:\[data-ui-theme=\"dark\"\]|:not\(\[data-ui-theme=\"light\"\]\))?"
    r":has\(\.dashboard-shell\." + SCOPE + r"\)(?: |$|:has\()")
_MIN_WIDTH = re.compile(r"\(min-width:\s*([\d.]+)(px|rem)\)")
FLOOR_PX = 960


@pytest.fixture(scope="module")
def _module_server(module_app_server_factory):
    return module_app_server_factory()


def _sheet(server, route):
    status, _headers, body = get(server, route)
    assert status == 200, route
    return body.decode("utf-8")


PHONE_ROUTE = "/static/style-console-phone.css"


def _console_routes():
    """The two desktop Console sheets."""
    return [route for route in static_files.AREA_STYLE_ROUTES
            if route.startswith("/static/style-console") and route != PHONE_ROUTE]


def _all_console_routes():
    return _console_routes() + [PHONE_ROUTE]


_MAX_WIDTH = re.compile(r"\(max-width:\s*([\d.]+)(px|rem)\)")
PHONE_CEILING_PX = 959.98


def _query_is_screen_phone(query):
    """True when one comma-separated media query names `screen` and a max-width below 960px."""
    if "screen" not in query.split():
        return False
    widths = [float(n) * (16 if unit == "rem" else 1) for n, unit in _MAX_WIDTH.findall(query)]
    return bool(widths) and max(widths) <= PHONE_CEILING_PX


def _is_screen_phone(at_rule):
    if not at_rule.startswith("@media"):
        return False
    queries = [q.strip() for q in at_rule[len("@media"):].split(",")]
    return all(_query_is_screen_phone(q) for q in queries)


def phone_scope_offenders(css_text):
    """The selectors outside the scope and the painting rules outside a screen query that ends
    below 960px: the phone sheet must never reach a desktop width."""
    unscoped, wrong_media = [], []
    for rule in css_rules(css_text):
        unscoped += [s for s in rule.selectors if not _SCOPE_FORM.match(s)]
        paints = any(not prop.startswith("--") for prop, _value in rule.declarations)
        if paints and not any(_is_screen_phone(a) for a in rule.at_rules):
            wrong_media.append((rule.selectors, rule.at_rules))
    return unscoped, wrong_media


def _query_is_screen_desktop(query):
    """True when one comma-separated media query names `screen` and either a min-width of 960px+
    or no width at all (a rule shared by the desktop and the phone Console)."""
    if "screen" not in query.split():
        return False
    widths = [float(n) * (16 if unit == "rem" else 1) for n, unit in _MIN_WIDTH.findall(query)]
    if widths:
        return max(widths) >= FLOOR_PX
    return not _MAX_WIDTH.search(query)


def _is_screen_desktop(at_rule):
    if not at_rule.startswith("@media"):
        return False
    queries = [q.strip() for q in at_rule[len("@media"):].split(",")]
    return all(_query_is_screen_desktop(q) for q in queries)


def scope_offenders(css_text):
    """The selectors outside the scope and the painting rules outside a screen 960px+ query."""
    unscoped, wrong_media = [], []
    for rule in css_rules(css_text):
        unscoped += [s for s in rule.selectors if not _SCOPE_FORM.match(s)]
        paints = any(not prop.startswith("--") for prop, _value in rule.declarations)
        if paints and not any(_is_screen_desktop(a) for a in rule.at_rules):
            wrong_media.append((rule.selectors, rule.at_rules))
    return unscoped, wrong_media


def test_the_phone_sheet_is_registered_and_served(_module_server):
    assert static_files.AREA_STYLE_NAMES[-1] == "console-phone"
    assert css_rules(_sheet(_module_server, PHONE_ROUTE))


def test_every_phone_rule_is_scoped_and_ends_below_960px(_module_server):
    unscoped, wrong_media = phone_scope_offenders(_sheet(_module_server, PHONE_ROUTE))
    assert not unscoped, "selectors outside the scope: %r" % (unscoped,)
    assert not wrong_media, "painting rules outside a screen query below 960px: %r" % (
        wrong_media,)


def test_the_phone_guard_reports_a_rule_that_reaches_a_desktop_width():
    bad = (" @media screen and (max-width: 959.98px) { .dashboard-shell--console .a { top: 0; } }"
           " @media screen and (max-width: 1200px) { .dashboard-shell--console .b { top: 0; } }"
           " @media screen and (min-width: 960px) { .dashboard-shell--console .c { top: 0; } }"
           " .dashboard-shell--console .d { top: 0; }")
    _unscoped, wrong_media = phone_scope_offenders(bad)
    assert [list(selectors) for selectors, _at in wrong_media] == [
        [".dashboard-shell--console .b"], [".dashboard-shell--console .c"],
        [".dashboard-shell--console .d"]]


def test_the_console_sheet_is_registered_and_served(_module_server):
    assert _console_routes() == ["/static/style-console.css", "/static/style-console-lists.css"]
    assert css_rules(_sheet(_module_server, "/static/style-console.css"))


def test_every_console_rule_is_scoped_and_desktop_only(_module_server):
    for route in _console_routes():
        unscoped, wrong_media = scope_offenders(_sheet(_module_server, route))
        assert not unscoped, "%s: selectors outside the scope: %r" % (route, unscoped)
        assert not wrong_media, "%s: painting rules outside a screen 960px+ query: %r" % (
            route, wrong_media)


def test_the_scope_guard_reports_an_unscoped_rule_and_a_rule_outside_the_media():
    bad = (".btn { height: 1px; }"
           " @media (min-width: 600px) { .dashboard-shell--console .btn { height: 2px; } }"
           " @media (min-width: 960px) { .dashboard-shell--console .btn { height: 3px; } }"
           " @media screen and (min-width: 70rem) { .dashboard-shell--console .a { top: 0; } }"
           " .dashboard-shell--console { --token: 1px; }")
    unscoped, wrong_media = scope_offenders(bad)
    assert unscoped == [".btn"]
    assert [list(selectors) for selectors, _at in wrong_media] == [
        [".btn"], [".dashboard-shell--console .btn"], [".dashboard-shell--console .btn"]]


def test_no_other_sheet_names_the_console_scope(_module_server):
    other = ["/static/style.css"] + [
        route for route in static_files.AREA_STYLE_ROUTES if route not in _all_console_routes()]
    offenders = []
    for route in other:
        for rule in css_rules(_sheet(_module_server, route)):
            offenders += [(route, s) for s in rule.selectors if SCOPE in s]
    assert not offenders, offenders


# --- contrast ---------------------------------------------------------------------------

LIGHT = ("light", (), ".dashboard-shell--console", ":root", ())
DARK = ("dark", ("@media (prefers-color-scheme: dark)",),
        'html:not([data-ui-theme="light"]) .dashboard-shell--console', ":root",
        ("@media (prefers-color-scheme: dark)",))
DARK_EXPLICIT = ("dark", (), 'html[data-ui-theme="dark"] .dashboard-shell--console',
                 'html[data-ui-theme="dark"]', ())
THEMES = (LIGHT, DARK, DARK_EXPLICIT)


def _hex(value, tokens):
    """The hex colour a token value names: a literal, or a `var()` of a core token."""
    value = value.strip()
    if value.startswith("var("):
        return _hex(tokens[value[4:-1].strip()], tokens)
    assert re.fullmatch(r"#[0-9A-Fa-f]{6}", value), value
    return value


def _mix(fg, bg, alpha):
    """`fg` at `alpha` painted over `bg`, as a hex colour."""
    channels = [round(int(fg[i:i + 2], 16) * alpha + int(bg[i:i + 2], 16) * (1 - alpha))
                for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(channels)


def _theme_colours(server, theme):
    _name, console_at, console_selector, core_selector, core_at = theme
    core = _sheet(server, "/static/style.css")
    tokens = custom_properties(core, core_selector, at_rules=core_at)
    own = custom_properties(
        _sheet(server, "/static/style-console.css"), console_selector, at_rules=console_at)
    page, sidebar = (_hex(own[name], tokens) for name in ("--console-page", "--console-sidebar"))
    return {
        "page": page, "sidebar": sidebar, "tint": _hex(own["--console-tint"], tokens),
        "line": _hex(own["--console-line"], tokens),
        "strong": _hex(own["--console-line-strong"], tokens),
        "text": _hex(tokens["--color-text"], tokens),
        "accent": _hex(tokens["--color-accent"], tokens),
        "error": _hex(tokens["--color-status-error"], tokens)}


@pytest.mark.parametrize("theme", THEMES, ids=("light", "auto-dark", "dark"))
def test_the_console_text_colours_reach_4_5_to_1_on_every_console_surface(
        _module_server, theme):
    colours = _theme_colours(_module_server, theme)
    for surface in ("page", "sidebar", "tint"):
        ground = colours[surface]
        secondary = _mix(colours["text"], ground, 0.7)
        for ink, value in (("text", colours["text"]), ("secondary", secondary),
                           ("accent", colours["accent"])):
            assert contrast_ratio(value, ground) >= WCAG_AA_NORMAL_TEXT, (
                theme[0], surface, ink, contrast_ratio(value, ground))
    for surface in ("page", "tint"):
        assert contrast_ratio(colours["error"], colours[surface]) >= WCAG_AA_NORMAL_TEXT, (
            theme[0], surface)


@pytest.mark.parametrize("theme", THEMES, ids=("light", "auto-dark", "dark"))
def test_the_control_edge_reaches_3_to_1_against_every_console_surface(_module_server, theme):
    colours = _theme_colours(_module_server, theme)
    for surface in ("page", "sidebar", "tint"):
        ratio = contrast_ratio(colours["strong"], colours[surface])
        assert ratio >= WCAG_AA_UI_COMPONENT, (theme[0], surface, ratio)


@pytest.mark.parametrize("theme", THEMES, ids=("light", "auto-dark", "dark"))
def test_the_row_hairline_stays_a_separator_and_not_a_control_edge(_module_server, theme):
    colours = _theme_colours(_module_server, theme)
    assert contrast_ratio(colours["line"], colours["page"]) < WCAG_AA_UI_COMPONENT


# --- the drift manifest's console section lists exactly the tokens the sheets declare -----


def _declared_console_tokens(server):
    declared = set()
    for route in _console_routes():
        for rule in css_rules(_sheet(server, route)):
            declared |= {prop for prop, _value in rule.declarations
                         if prop.startswith("--console-")}
    return declared


def _manifest_console_tokens():
    section = console_manifest()
    return (set(section["colors"]["light"]) | set(section["colors"]["dark"])
            | set(section["lengths"]))


def test_every_console_token_is_in_the_manifest_and_every_manifest_token_is_declared(
        _module_server):
    declared = _declared_console_tokens(_module_server)
    listed = _manifest_console_tokens()
    assert declared, "the Console sheets declare no token, so the comparison would be vacuous"
    assert not declared - listed, "declared but missing from the manifest: %s" % sorted(
        declared - listed)
    assert not listed - declared, "in the manifest but no longer declared: %s" % sorted(
        listed - declared)


def test_the_manifest_colours_are_the_ones_the_sheet_declares_in_each_theme(_module_server):
    section = console_manifest()
    for theme, name in ((LIGHT, "light"), (DARK, "dark"), (DARK_EXPLICIT, "dark")):
        colours = _theme_colours(_module_server, theme)
        listed = section["colors"][name]
        assert colours["page"].upper() == listed["--console-page"].upper(), theme[0]
        assert colours["sidebar"].upper() == listed["--console-sidebar"].upper(), theme[0]
        assert colours["tint"].upper() == listed["--console-tint"].upper(), theme[0]
        assert colours["line"].upper() == listed["--console-line"].upper(), theme[0]
        assert colours["strong"].upper() == listed["--console-line-strong"].upper(), theme[0]
