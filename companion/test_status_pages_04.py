# SPDX-License-Identifier: AGPL-3.0-only
"""Companion status-page tests: the registry card's heading rhythm, the
Identification row's prose table opt-out, the registry's mobile card
representation, the battery readout split, the auto-refresh pill, the Health
rows' state icons, and the fetch/swap loop's cross-file contracts.

CSS/JS checks fetch served bytes from a running companion/app.py; everything
else calls health_page/layout/i18n directly, in-process.
"""
import os
import re
from datetime import timedelta

import pytest

from companion import illustration_normalize, layout, prefs
from companion.pages import airlines_page, config_page, health_page, history_page
import health_page_composition
import companion.test_status_pages_helpers as shp
from companion_app_server import served_asset, served_stylesheet
from companion_markup import css_rules, declarations_for, parse_html, rules_with_selector
from server import history_db
from skypane_default_frame import frame_dir
import companion.wake as wake


# --- module-scoped read-only server, for the served-CSS/JS checks only -----

@pytest.fixture(scope="module")
def _module_server(module_app_server_factory):
    return module_app_server_factory()


@pytest.fixture(scope="module")
def css_text(_module_server):
    return served_stylesheet(_module_server)


@pytest.fixture(scope="module")
def freshness_js(_module_server):
    return served_asset(_module_server, "/static/freshness.js")


@pytest.fixture(scope="module")
def battery_trend_js(_module_server):
    return served_asset(_module_server, "/static/battery-trend.js")


# --- shared helpers, local to this part ------------------------------------

def _row_html(rendered, row_id):
    """The served markup of one row: from its id to whichever comes next
    (the next row, or the end of the page)."""
    start = rendered.index('id="health-row-%s"' % row_id)
    ends = [index for index in (
        rendered.find('<div class="health-row"', start),
        len(rendered),
    ) if index != -1]
    return rendered[start:min(ends)]


def _rule_index(rules, selector, at_rules=()):
    """The index of the first rule in `rules` (as returned by
    `css_rules()`, source order preserved) whose selectors include
    `selector` exactly under `at_rules`. Raises `AssertionError` — never
    silently returns -1 — when no such rule exists, so a source-order
    comparison built on this cannot pass vacuously."""
    for index, rule in enumerate(rules):
        if selector in rule.selectors and rule.at_rules == at_rules:
            return index
    raise AssertionError(
        "no rule for selector %r under at_rules %r" % (selector, at_rules))


def _rule_with_selectors(rules, selectors, at_rules=()):
    """The one rule in `rules` whose selector SET equals `selectors`
    exactly under `at_rules`, or `None`."""
    wanted = set(selectors)
    for rule in rules:
        if set(rule.selectors) == wanted and rule.at_rules == at_rules:
            return rule
    return None


# ==========================================================================
# The nested-card heading-to-content rhythm allowlist, and its two CSS rules
# ==========================================================================


def test_nested_card_heading_rhythm_rules_keep_their_margins_and_order(tmp_path, css_text):
    """style.css's demotion rule/prose rhythm rule for a nested card heading (still used by the
    battery trend section) carry the sketch's two margin values in the right source order"""
    rules = css_rules(css_text)
    heading_decls = declarations_for(css_text, ".page-section--nested > h2")
    assert heading_decls.get("margin-bottom") == "var(--space-md)", (
        "expected the nested-card heading demotion rule to declare the sketch's medium bottom margin")
    prose_rule = next(
        rule for rule in rules if ".page-section--nested > p.text-body" in rule.selectors)
    assert ".battery-trend-section > p.text-body" in prose_rule.selectors, (
        "expected the prose rhythm rule to also cover .battery-trend-section > p.text-body")
    assert dict(prose_rule.declarations).get("margin") == "0 0 var(--space-sm)", (
        "expected the prose rhythm rule to declare zero above and the small space below")
    assert (_rule_index(rules, ".page-section--nested > h2")
            < _rule_index(rules, ".page-section--nested > p.text-body")), (
        "expected the prose rhythm rule to sit after the heading rule it pairs with")


def test_the_battery_readings_table_is_not_a_prose_table(tmp_path, css_text):
    """the battery readings table does not carry data-table--prose, and style.css's
    .data-table--prose sits after .data-table with the shared max-content floor still intact on
    the base rule"""
    state_dir = str(tmp_path)
    now = shp.now()
    shp.seed_device_health(state_dir, [
        (shp.iso(now - timedelta(minutes=1)), 4200),
        (shp.iso(now), 4190),
    ])
    rendered = health_page_composition.render(shp.ctx(state_dir, shp.iso(now)))
    doc = parse_html(rendered)

    assert "data-table--prose" not in rendered
    assert doc.select_one("#health-row-battery").select("table.data-table--readings")

    rules = css_rules(css_text)
    assert _rule_index(rules, ".data-table") < _rule_index(rules, ".data-table--prose"), (
        "equal specificity means source order decides: .data-table--prose must follow .data-table")
    assert declarations_for(css_text, ".data-table").get("min-width") == "max-content", (
        "expected .data-table to still declare the shared no-crop floor")
    assert declarations_for(css_text, ".data-table--prose").get("min-width") == "0", (
        "expected .data-table--prose to neutralise the floor with min-width: 0")


def test_description_column_is_the_only_muted_column(tmp_path, css_text):
    """The Description column is the only muted column end to end — markup (the
    battery table carries none), builder (data_table()'s
    desc_columns contract: inert default, byte-identical mono-only output, additive-only
    desc-only output, both-roles joining mono first) and stylesheet (.data-table td.desc's 70%
    muted colour, no min-width, no opacity, no muted token anywhere in the file)"""
    state_dir = str(tmp_path)
    now = shp.now()
    shp.seed_device_health(state_dir, [
        (shp.iso(now - timedelta(minutes=1)), 4200), (shp.iso(now), 4190)])
    rendered = health_page_composition.render(shp.ctx(state_dir, shp.iso(now)))
    assert not parse_html(rendered).select("td.desc"), (
        "the battery readings table must carry no desc cell")

    plain = layout.data_table(["A", "B"], [["1", "2"]])
    assert 'class="desc"' not in plain and 'class="mono"' not in plain
    mono_only = layout.data_table(["A", "B"], [["1", "2"]], mono_columns=(0,))
    assert '<td class="mono">1</td>' in mono_only
    desc_only = layout.data_table(["A", "B"], [["1", "2"]], desc_columns=(1,))
    assert desc_only.replace(' class="desc"', "") == plain, (
        "expected desc_columns to change only the added class, nothing else")
    both = layout.data_table(["A", "B"], [["1", "2"]], mono_columns=(0,), desc_columns=(0,))
    assert '<td class="mono desc">1</td>' in both, (
        "expected a cell named by both keywords to carry both classes, mono first")

    desc_decls = declarations_for(css_text, ".data-table td.desc")
    assert desc_decls.get("color") == "color-mix(in srgb, var(--color-text) 70%, transparent)", (
        "expected .data-table td.desc to reuse the file's existing 70% muted strength")
    assert "min-width" not in desc_decls, (
        "a min-width in .data-table td.desc is the horizontal overflow .data-table--prose "
        "removed returning one breakpoint down")
    assert "opacity" not in desc_decls, (
        "expected colour, not opacity — opacity would fade the cell's border hairline too")
    for rule in css_rules(css_text):
        for prop, value in rule.declarations:
            assert "--color-text-muted" not in prop and "--color-text-muted" not in value, (
                "a second muted value/token is the thing this stylesheet's own comments forbid")


def test_data_cards_toggle_contract_and_untouched_rules(css_text):
    """The .data-cards mobile toggle contract exists at both breakpoints, .data-card__label
    mirrors .data-table th's label tier by value, .data-table-wrap's scroll-edge shadow stays
    intact, and the three literal selectors this harness indexes by elsewhere are all still
    present"""
    base_decls = declarations_for(css_text, ".data-cards ~ .data-table-wrap")
    assert base_decls.get("display") == "none", (
        "expected the base .data-cards ~ .data-table-wrap rule to hide the desktop table")

    media = ("@media (min-width: 960px)",)
    hide_cards_decls = declarations_for(css_text, ".data-cards", at_rules=media)
    assert hide_cards_decls.get("display") == "none", (
        "expected the >=960px .data-cards rule to hide the mobile card list")
    show_table_decls = declarations_for(css_text, ".data-cards ~ .data-table-wrap", at_rules=media)
    assert show_table_decls.get("display") == "block", (
        "expected the >=960px .data-cards ~ .data-table-wrap rule to reveal the desktop table")

    label_decls = declarations_for(css_text, ".data-card__label")
    th_decls = declarations_for(css_text, ".data-table th")
    for prop in ("font-size", "color"):
        assert label_decls.get(prop) == th_decls.get(prop), (
            "expected .data-card__label's %r declaration to be string-equal to .data-table "
            "th's, got %r vs %r" % (prop, label_decls.get(prop), th_decls.get(prop)))

    wrap_decls = declarations_for(css_text, ".data-table-wrap")
    assert "background-attachment" in wrap_decls, (
        "expected .data-table-wrap's scroll-edge shadow to remain intact")

    rules = css_rules(css_text)
    for literal in (".data-table", ".data-table--prose", ".data-table td.desc"):
        assert any(literal in rule.selectors for rule in rules), (
            "expected the harness's own pinned selector %r to still exist" % literal)


def test_history_and_airlines_carry_no_card_class_names(tmp_path):
    """History and Airlines carry zero occurrences of the card class names"""
    now = shp.now()
    leak_dir = tmp_path / "leak"
    leak_dir.mkdir()
    leak_dir = str(leak_dir)
    history_rendered = history_page.render(shp.ctx(leak_dir, shp.iso(now)))
    airlines_rendered = airlines_page.render(shp.ctx(leak_dir, shp.iso(now)))
    for page_name, rendered_page in (
            ("history_page", history_rendered), ("airlines_page", airlines_rendered)):
        assert "data-card" not in rendered_page, (
            "expected zero data-card(s) occurrences in %s's rendered output" % page_name)


# ==========================================================================
# The battery readout's humanised detail and typographic split
# ==========================================================================


def test_humanised_battery_readout_end_to_end(tmp_path, battery_trend_js):
    """The battery readout carries its id, role="status", both value/detail spans (empty and hidden
    until the script reveals a point), every point's data-when is a humanised timestamp, every chart hit
    target carries data-when, and battery-trend.js's shipped source still reads that attribute,
    both span classes, and the readout's id literal"""
    state_dir = str(tmp_path)
    base = shp.now().replace(hour=12, minute=0, second=0, microsecond=0)
    readings = [
        (shp.iso(base - timedelta(minutes=6)), 4210),
        (shp.iso(base - timedelta(minutes=3)), 4200),
        (shp.iso(base - timedelta(minutes=1)), 4190),
    ]
    shp.seed_device_health(state_dir, readings)
    rendered = health_page_composition.render(shp.ctx(state_dir, shp.iso(base)))

    section_html = _row_html(rendered, "battery")

    readout_start = section_html.index('<p id="%s"' % health_page.BATTERY_READOUT_ID)
    readout_end = section_html.index("</p>", readout_start) + len("</p>")
    readout_html = section_html[readout_start:readout_end]
    assert 'role="status"' in readout_html
    assert "battery-readout__value" in readout_html
    assert "battery-readout__detail" in readout_html
    assert not re.search(r"\d{4}-\d{2}-\d{2}T", readout_html), (
        "expected zero raw ISO occurrences anywhere in the readout")
    # The readout ships empty and hidden: the script writes a hovered point's reading into it, so
    # nothing in it is the server's to humanise.
    assert " hidden" in readout_html[:readout_html.index(">")]
    assert re.sub(r"<[^>]*>", "", readout_html) == ""
    assert 'data-when="' in section_html
    when = re.search(r'data-when="([^"]*)"', section_html).group(1)
    assert re.search(r"^\d{1,2} \w+ \d{2}:\d{2} \(", when), (
        "expected a point's data-when to be a full 'D Mon HH:MM (Nx ago)' local timestamp")
    assert not re.search(r"\d{4}-\d{2}-\d{2}T", when)

    assert section_html.count("data-when=") == 6, (
        "expected one data-when attribute per hit target in each of the two chart views")

    for token in ("data-when", "battery-readout__value", "battery-readout__detail"):
        assert token in battery_trend_js, "expected battery-trend.js to reference %r" % token
    assert ('getElementById("%s")' % health_page.BATTERY_READOUT_ID) in battery_trend_js, (
        "expected battery-trend.js to still look up the readout by its id literal")


def test_readout_typographic_split_stylesheet_guard(css_text):
    """style.css's .mono reach-through covers both .stat-tile__value and .battery-readout in one
    rule, and .battery-readout__detail carries the Label size, the regular weight and the file's
    existing 70% muted strength"""
    mono_rule = next(
        rule for rule in css_rules(css_text) if ".stat-tile__value .mono" in rule.selectors)
    assert ".battery-readout .mono" in mono_rule.selectors, (
        "expected .battery-readout .mono to join .stat-tile__value .mono's own selector list, "
        "not get a second rule")

    detail_decls = declarations_for(css_text, ".battery-readout__detail")
    assert detail_decls.get("font-size") == "var(--font-label-size)", (
        "expected .battery-readout__detail to set the Label size")
    assert detail_decls.get("font-weight") == "var(--weight-regular)", (
        "expected .battery-readout__detail to set the regular weight")
    assert detail_decls.get("color") == "color-mix(in srgb, var(--color-text) 70%, transparent)", (
        "expected .battery-readout__detail to reuse this file's existing 70% muted strength")


# ==========================================================================
# The nav-tab severity path/banner agreement, the stat-tile reframe, tile-icon survival
# ==========================================================================


def _system_ctx(root, state_dir, now):
    """A System view context: one frame's directory inside the fleet root the
    platform rows are read from. `now` is a datetime or an ISO string."""
    ctx = shp.ctx(state_dir, now if isinstance(now, str) else shp.iso(now))
    ctx["root_state_dir"] = root
    return ctx


def test_anomaly_active_agrees_with_the_banner_both_directions(tmp_path):
    """the nav-tab severity path and the System view banner's presence agree in both directions,
    across healthy and unhealthy fixtures"""
    now = shp.now()
    fixtures = []

    healthy = tmp_path / "healthy"
    healthy.mkdir()
    healthy = frame_dir(str(healthy))
    shp.seed_device_health(healthy, [(shp.iso(now), 4200)])
    shp.seed_meta(healthy, **{history_db.META_LAST_PIPELINE_RUN: shp.iso(now)})
    fixtures.append((healthy, shp.iso(now)))

    stale_device = tmp_path / "stale-device"
    stale_device.mkdir()
    stale_device = frame_dir(str(stale_device))
    _, default_device_error_s = wake.device_staleness_thresholds(None)
    shp.seed_device_health(
        stale_device, [(shp.ago(default_device_error_s + 60), 4000)])
    shp.seed_meta(stale_device, **{history_db.META_LAST_PIPELINE_RUN: shp.iso(now)})
    fixtures.append((stale_device, shp.iso(now)))

    battery_drop = tmp_path / "battery-drop"
    battery_drop.mkdir()
    battery_drop = frame_dir(str(battery_drop))
    shp.seed_device_health(battery_drop, [
        (shp.iso(now - timedelta(minutes=1)), 4200),
        (shp.iso(now), 4200 - health_page.BATTERY_DROP_WARN_MV),
    ])
    shp.seed_meta(battery_drop, **{history_db.META_LAST_PIPELINE_RUN: shp.iso(now)})
    fixtures.append((battery_drop, shp.iso(now)))

    source_fault = tmp_path / "source-fault"
    source_fault.mkdir()
    source_fault = frame_dir(str(source_fault))
    shp.seed_device_health(source_fault, [(shp.iso(now), 4200)])
    shp.seed_meta(source_fault, **{
        history_db.META_LAST_PIPELINE_RUN: shp.iso(now), history_db.META_SOURCE_FAULT: "True"})
    fixtures.append((source_fault, shp.iso(now)))

    for state_dir, ts in fixtures:
        # The System view's banner follows the platform verdict alone: a frame's
        # own fault (stale check-in, battery drop) lives on that frame's page.
        root = os.path.dirname(os.path.dirname(state_dir))
        state = health_page.safe_health_state(state_dir, ts)
        platform = health_page.health_signals_module.platform_state(state, root, ts)
        verdict = platform["severity"] != "ok"
        rendered = health_page.system_html(_system_ctx(root, state_dir, ts))
        banner_present = health_page.ANOMALY_BANNER_TEXT in rendered
        assert verdict == banner_present, (
            "the platform verdict (%r) disagreed with the banner's presence=%r for %r"
            % (platform["severity"], banner_present, state_dir))
        if state_dir == source_fault:
            assert banner_present


def test_section_builder_markup_survives_the_row_reframe(tmp_path):
    """Battery and corroboration builder markup (dot, table, svg) survives the move into rows
    untouched"""
    state_dir = str(tmp_path)
    base = shp.now()
    readings = [
        (shp.iso(base - timedelta(minutes=2)), 4200),
        (shp.iso(base - timedelta(minutes=1)), 4190),
        (shp.iso(base), 4180),
    ]
    shp.seed_device_health(state_dir, readings)
    shp.seed_server_events(state_dir, [
        dict(ts=shp.iso(base), hex="abc123", confirmed_state="DEPARTING", corroborated="True")])
    rendered = health_page_composition.render(shp.ctx(state_dir, shp.iso(base)))
    system = health_page.system_html(shp.ctx(state_dir, shp.iso(base)))
    assert "dot--" in system, "expected at least one dot-- status class to survive the reframe"
    assert '<table class="data-table data-table--readings">' in rendered, (
        "expected the battery table to survive the reframe")
    assert "<svg" in rendered, "expected the battery sparkline svg to survive the reframe"


def test_row_icons_are_the_four_state_glyphs_and_no_heading_carries_a_glyph(tmp_path):
    """the row icons are the four whitelisted state glyphs (drawn in distinct shapes), the
    old per-signal tile icons are gone, and no Battery page <h2> — empty or seeded render — carries
    a glyph; health_page.ICON_BATTERY is gone from the module namespace"""
    from companion import health_rows
    glyphs = tuple(health_rows.STATE_ICON_IDS[state] for state in ("ok", "warn", "error", "off"))
    assert len(set(glyphs)) == 4, "expected four distinct state glyphs (the state is never colour alone)"
    for icon_id in glyphs:
        assert icon_id in layout.ICON_IDS
    for retired in ("ICON_BATTERY", "ICON_DEVICE", "ICON_PIPELINE", "ICON_CORROBORATION"):
        assert not hasattr(health_page, retired), (
            "health_page.%s must be gone from the module namespace" % retired)

    def _headings_carry_no_glyph(rendered):
        for head in re.findall(r"<h2\b.*?</h2>", rendered, re.S):
            assert "<svg" not in head, (
                "no heading may carry a glyph, found one in: %r" % head[:140])
        assert "#icon-battery" not in rendered, (
            "the retired icon-battery glyph must not be referenced anywhere in the page body")

    state_dir = str(tmp_path)
    empty_rendered = health_page_composition.render(shp.ctx(state_dir))
    assert empty_rendered.count("<use") == 1, (
        "expected exactly one <use occurrence on the empty render: the row's state glyph")
    rows = parse_html(empty_rendered).select("div.health-row")
    assert len(rows) == 1
    assert len(rows[0].select_one(".health-row__icon").select("svg")) == 1
    assert layout.STAT_TILE_ICON_CLASS not in empty_rendered, (
        "the stat-tile tint class has no consumer on the Battery page")
    _headings_carry_no_glyph(empty_rendered)

    now = shp.now()
    shp.seed_device_health(state_dir, [(shp.iso(now - timedelta(minutes=1)), 4200), (shp.iso(now), 4190)])
    seeded_rendered = health_page_composition.render(shp.ctx(state_dir, shp.iso(now)))
    assert seeded_rendered.count("<use") >= 1
    _headings_carry_no_glyph(seeded_rendered)


# ==========================================================================
# The auto-refresh pill's markup/stylesheet contracts, the fetch-and-swap
# loop's own contract, and the pipeline tile's second line
# ==========================================================================


def test_freshness_js_carries_the_refresh_loop_contract(freshness_js):
    """freshness.js's shipped source carries the loop's own contract — a named interval constant
    inside the 30-60s band, both halves of pause (setInterval+clearInterval) and visibility
    (visibilitychange+document.hidden), the double-start guard, and the retired reload form gone
    entirely while fetch(/DOMParser/replaceChild/importNode are required present as this file's
    own reviewed exception to the forbidden-sink/no-URL-taking-navigation-form/ES5-safe-subset
    disciplines, which otherwise still hold unchanged"""
    js = freshness_js
    m = re.search(r"AUTO_REFRESH_INTERVAL_MS\s*=\s*(\d+)", js)
    assert m, "expected AUTO_REFRESH_INTERVAL_MS to be a named constant"
    interval_ms = int(m.group(1))
    assert 30000 <= interval_ms <= 60000, (
        "interval %d ms falls outside the developer's chosen 30-60s band" % interval_ms)

    assert "setInterval" in js and "clearInterval" in js, (
        "expected both setInterval and clearInterval — the pause half of the loop")
    assert "visibilitychange" in js and "document.hidden" in js, (
        "expected both a visibilitychange listener and a document.hidden read")
    assert "intervalHandle !== null" in js, (
        "expected the double-start guard (a no-op start when a handle already exists)")
    assert "location.reload" not in js, "expected the retired reload form to be gone entirely"

    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML",
                 "document.write", "eval(", "XMLHttpRequest"):
        assert sink not in js, "forbidden sink discipline broken: %r found in freshness.js" % sink
    for nav in ("location.href =", "location.assign", "location.replace", "window.open"):
        assert nav not in js, "URL-taking navigation form found in freshness.js: %r" % nav
    for token in ("let ", "const ", "=>", "`"):
        assert token not in js, "ES5-safe subset broken: %r found in freshness.js" % token
    for required in ("setInterval", "fetch(", "DOMParser", "replaceChild", "importNode"):
        assert required in js, "expected %r to be present in freshness.js" % required


def _display_render(state_dir, now_iso):
    """Display's body, carrying the silent page-header refresh marker."""
    return config_page.render(
        {"device_config": {}, "state_dir": state_dir, "now": now_iso},
        scope=config_page.SCOPE_DISPLAY)


def test_health_carries_no_auto_refresh_pill_or_freshness_line(tmp_path):
    """Health's header no longer renders the refresh pill, the data-loaded-at marker or the
    freshness line, seeded or on a fresh state directory"""
    for seed_readings in (True, False):
        state_dir = tmp_path / ("seeded" if seed_readings else "fresh")
        state_dir.mkdir()
        if seed_readings:
            shp.seed_device_health(str(state_dir), [(shp.iso(shp.now()), 4190)])
        rendered = health_page_composition.render(shp.ctx(str(state_dir), shp.iso(shp.now())))
        for needle in ("data-refresh-pill", "data-loaded-at", "page-header__freshness"):
            assert needle not in rendered, "expected %r to be gone from the Health page" % needle


def test_auto_refresh_pill_markup_contract_holds_seeded_and_fresh(tmp_path):
    """The auto-refresh pill's markup contract (marker attribute, inline element, hidden-by-
    default, live data-loaded-at exactly once page-wide, the pill-copy constant's own value,
    inside .page-header) holds on a real Display render (the page that keeps the freshness line)
    both seeded and on a fresh state directory with no readings at all"""
    for label, seed_readings in (("seeded", True), ("fresh/no-readings", False)):
        state_dir = tmp_path / ("seeded" if seed_readings else "fresh")
        state_dir.mkdir()
        state_dir = str(state_dir)
        now = shp.now()
        if seed_readings:
            shp.seed_device_health(state_dir, [
                (shp.iso(now - timedelta(minutes=1)), 4200),
                (shp.iso(now), 4190),
            ])
        now_iso = shp.iso(now)
        rendered = _display_render(state_dir, now_iso)
        assert rendered.count("data-refresh-pill") == 1, (
            "%s state: expected exactly one pill marker attribute" % label)
        start = rendered.index("data-refresh-pill")
        tag = rendered[rendered.rindex("<", 0, start):rendered.index(">", start) + 1]
        assert tag.startswith("<span"), (
            "%s state: expected the pill to be an inline <span>, got %r" % (label, tag[:40]))
        assert " hidden" in tag, (
            "%s state: expected the pill to carry the bare hidden attribute" % label)
        assert ('data-loaded-at="%s"' % now_iso) in rendered, (
            "%s state: expected data-loaded-at to carry the real now value" % label)
        assert rendered.count("data-loaded-at") == 1, (
            "%s state: expected exactly one data-loaded-at, page-wide" % label)
        assert layout.REFRESH_PILL_TEXT in rendered, (
            "%s state: expected the pill copy constant's own value in the rendered page" % label)
        header_start = rendered.index('<div class="page-header">')
        header_end = rendered.index("</div>", header_start) + len("</div>")
        assert "data-refresh-pill" in rendered[header_start:header_end], (
            "%s state: expected the pill inside the .page-header div" % label)


def test_refresh_pill_stylesheet_contract(css_text):
    """style.css's .refresh-pill / .refresh-pill[hidden] / pill-scoped icon rules each carry
    their load-bearing declaration — the [hidden] override hides by visibility with no display
    value at all — .banner__pill still precedes .refresh-pill in source order, and the pill is
    taken out of .page-header's block flow entirely via a .page-header-scoped absolute-position
    rule rather than kept in flow with a reserved line box"""
    pill_decls = declarations_for(css_text, ".refresh-pill")
    assert pill_decls.get("display") == "inline-flex", (
        "expected .refresh-pill to declare an inline-level flex display")

    hidden_decls = declarations_for(css_text, ".refresh-pill[hidden]")
    assert hidden_decls.get("visibility") == "hidden", (
        "expected .refresh-pill[hidden] to hide by visibility — without this override the "
        "pill's own display declaration beats the user-agent [hidden] rule")
    assert "display" not in hidden_decls, (
        "expected .refresh-pill[hidden] to declare no display value at all")

    assert rules_with_selector(css_text, ".refresh-pill .icon"), (
        "expected a pill-scoped icon-size override — .icon is 20px, the pill is 20px tall")

    rules = css_rules(css_text)
    assert _rule_index(rules, ".banner__pill") < _rule_index(rules, ".refresh-pill"), (
        "expected .banner__pill to still precede .refresh-pill in source order")

    header_decls = declarations_for(css_text, ".page-header")
    assert header_decls.get("position") == "relative", (
        "expected .page-header to establish a containing block for the out-of-flow pill")

    scoped_decls = declarations_for(css_text, ".page-header .refresh-pill")
    assert scoped_decls.get("position") == "absolute", (
        "expected .page-header .refresh-pill to be positioned absolutely")
    assert "top" in scoped_decls and "right" in scoped_decls, (
        "expected .page-header .refresh-pill to declare explicit top/right offsets")


def test_flight_data_card_renders_last_detection_timestamp(tmp_path):
    """The System view's flight data card renders the last-aircraft fact from META_LAST_DETECTION
    as a label/value pair — never battery-readout__detail, whose class name would collide with
    the BATTERY_READOUT_ID absence guards"""
    root = str(tmp_path)
    state_dir = frame_dir(root)
    now = shp.now()
    now_iso = shp.iso(now)
    detection_iso = shp.iso(now - timedelta(minutes=5))
    shp.seed_meta(state_dir, **{
        history_db.META_LAST_PIPELINE_RUN: now_iso,
        history_db.META_LAST_DETECTION: detection_iso,
    })
    rendered = health_page.system_html(_system_ctx(root, state_dir, now_iso))
    expected_detail = layout.relative_time_html(detection_iso, now_iso, fallback="never")
    # The Console-only list repeats each card after the topic groups; the topic groups are one copy.
    topic_groups = rendered.split('<div class="system-list ')[0]
    assert topic_groups.count(expected_detail) == 1, (
        "expected the flight data card to render the relative time byte-identically for "
        "the seeded META_LAST_DETECTION value exactly once")
    facts = parse_html(rendered).select_one("#system-card-flight-data").select(".sys-card__facts > div")
    labels = [fact.select_one("dt").text() for fact in facts]
    assert "Last detection" in labels, "expected the last-detection label as a fact in the card"
    detection_fact = facts[labels.index("Last detection")]
    assert "battery-readout" not in detection_fact.text() and "battery-readout" not in str(detection_fact.attrs), (
        "expected the fact's own markup to carry no 'battery-readout' substring")


def test_flight_data_card_falls_back_honestly_when_no_detection(tmp_path):
    """The flight data card's last-detection fact renders an honest "never" when META_LAST_DETECTION
    is absent, never an empty element, a dangling label or the battery's own no-reading wording"""
    root = str(tmp_path)
    state_dir = frame_dir(root)
    now_iso = shp.iso(shp.now())
    shp.seed_meta(state_dir, **{history_db.META_LAST_PIPELINE_RUN: now_iso})
    rendered = health_page.system_html(_system_ctx(root, state_dir, now_iso))
    # The pipeline has run but never produced a detection, so the card is
    # dated by its last run and the last-detection fact reads "never".
    card = parse_html(rendered).select_one("#system-card-flight-data")
    by_label = {
        fact.select_one("dt").text(): fact.select_one("dd").text()
        for fact in card.select(".sys-card__facts > div")}
    assert by_label["Last detection"] == "never", (
        "expected the last-detection fact to render the honest fallback when META_LAST_DETECTION "
        "is absent, got %r" % (by_label,))
    assert layout.escape_html("no reading yet") not in rendered


def test_display_header_carries_only_the_silent_refresh_marker(tmp_path):
    """Display's header shows no visible freshness line (no "Updated" prefix, no live dot, no
    clock, no relative age, no Pause/Resume control) and keeps only the silent marker: one
    block-level .page-header__freshness--silent wrapper, the .page-header's next child right
    after the <h1>, holding the hidden refresh pill that carries the real data-loaded-at
    instant, in English and in French"""
    state_dir = str(tmp_path)
    now_iso = shp.iso(shp.now())
    for lang in ("en", "fr"):
        prefs.set_request_prefs(lang=lang)
        try:
            rendered = _display_render(state_dir, now_iso)
        finally:
            prefs.set_request_prefs(lang="en")
        header_start = rendered.index('<div class="page-header">')
        header_end = rendered.index("</div>", header_start) + len("</div>")
        header_slice = rendered[header_start:header_end]
        title_end = header_slice.index("</h1>") + len("</h1>")
        between = header_slice[title_end:]
        assert between.startswith('<p class="page-header__freshness page-header__freshness--silent">'), (
            "expected the silent marker to be .page-header's next child after the <h1> (%s)" % lang)
        wrapper_slice = between[:between.index("</p>") + len("</p>")]
        for needle in ("data-refresh-clock", "data-refresh-live-dot", "data-relative",
                       "data-refresh-toggle", "<button", "Updated", "Mis à jour "):
            assert needle not in wrapper_slice, (
                "expected no visible freshness piece %r in Display's header (%s)" % (needle, lang))
        pill_at = wrapper_slice.index("data-refresh-pill")
        pill_tag = wrapper_slice[wrapper_slice.rindex("<", 0, pill_at):wrapper_slice.index(">", pill_at) + 1]
        assert pill_tag.startswith("<span") and " hidden" in pill_tag, (
            "expected the refresh pill to stay a hidden inline <span>")
        assert ('data-loaded-at="%s"' % now_iso) in pill_tag, (
            "expected data-loaded-at to carry the real now value")
        assert rendered.count('<p class="page-header__freshness') == 1, (
            "expected exactly one freshness wrapper on Display")


# ==========================================================================
# Four one-line UI-regression fixes, two spacing-pair guards, the <summary>
# accent rule
# ==========================================================================


def test_uir_03_07_12_13_one_line_fixes_hold_together(tmp_path, css_text):
    """The four one-line fixes hold together: the System banner's count-and-noun lead is
    its title, .banner__pill gains min-width: 0
    while keeping flex: none and its source position before .refresh-pill, .airlines-thumb__image
    declares height: auto alongside its surviving aspect-ratio, the .data-table--prose first-column
    nowrap rule exists after the base rule, and the rendered Battery row carries no range caption"""
    pill_decls = declarations_for(css_text, ".banner__pill")
    assert pill_decls.get("min-width") == "0", "expected .banner__pill to declare min-width: 0"
    assert pill_decls.get("flex") == "none", "expected .banner__pill to still declare flex: none"
    rules = css_rules(css_text)
    assert _rule_index(rules, ".banner__pill") < _rule_index(rules, ".refresh-pill"), (
        "expected .banner__pill to still precede .refresh-pill in source order")

    image_decls = declarations_for(css_text, ".airlines-thumb__image")
    assert image_decls.get("height") == "auto", (
        "expected .airlines-thumb__image to declare height: auto")
    expected_aspect_ratio = "%d / %d" % illustration_normalize.ILLUSTRATION_TARGET_SIZE
    assert image_decls.get("aspect-ratio") == expected_aspect_ratio, (
        "expected .airlines-thumb__image to declare aspect-ratio: %s" % expected_aspect_ratio)

    assert rules_with_selector(css_text, ".data-table--prose th:first-child"), (
        "expected a .data-table--prose th:first-child rule")
    assert (_rule_index(rules, ".data-table--prose")
            < _rule_index(rules, ".data-table--prose th:first-child")), (
        "expected the .data-table--prose :first-child nowrap rule to follow the base rule")
    nowrap_decls = declarations_for(css_text, ".data-table--prose th:first-child")
    assert nowrap_decls.get("white-space") == "nowrap", (
        "expected the .data-table--prose :first-child rule to declare white-space: nowrap")

    banner_root = str(tmp_path / "banner")
    shp.seed_meta(frame_dir(banner_root), **{history_db.META_SOURCE_FAULT: "True"})
    rendered = health_page.system_html(
        _system_ctx(banner_root, frame_dir(banner_root), shp.now()))
    banners = parse_html(rendered).select(".sys-banner." + health_page.HEALTH_ANOMALY_CLASS)
    assert len(banners) == 1, "expected a platform fault to render the System banner"
    label_text = banners[0].select_one(".sys-banner__title").text()
    assert re.search(r"\A\d+ (warning|error)s?:\Z", label_text), (
        "expected the count-and-noun lead text as the banner's title, got %r"
        % label_text)

    caption_dir = tmp_path / "caption"
    caption_dir.mkdir()
    rendered2 = health_page_composition.render(shp.ctx(str(caption_dir)))
    assert "section-caption" not in _row_html(rendered2, "battery").replace(
        "empty-state__body text-label section-caption", ""), (
        "expected no range caption in the Battery row")
    assert "Last 3 months" not in rendered2


def test_dashboard_grid_and_battery_trend_section_keep_their_two_role_spacing_split(css_text):
    """The two-role spacing split holds as a pair: .page-section's same-section card-to-card
    margin-bottom is var(--space-lg), while .battery-trend-section's section-transition
    margin-bottom stays the larger, untouched var(--space-2xl)"""
    page_section_mb = declarations_for(css_text, ".page-section").get("margin-bottom")
    trend_mb = declarations_for(css_text, ".battery-trend-section").get("margin-bottom")

    assert trend_mb != page_section_mb, (
        "expected .battery-trend-section's section-transition margin-bottom (%r) to stay "
        "LARGER than .page-section's card-to-card margin-bottom (%r)" % (trend_mb, page_section_mb))
    assert page_section_mb == "var(--space-lg)", (
        "expected .page-section to use the --space-lg token by name, got %r" % (page_section_mb,))
    assert trend_mb == "var(--space-2xl)", (
        "expected .battery-trend-section's margin-bottom to stay var(--space-2xl), got %r"
        % (trend_mb,))


def test_desktop_padding_and_mobile_density_pair_holds_together(css_text):
    """The desktop-padding/mobile-density pair holds together: .page-section, .theme-status and
    .battery-trend-section all still declare padding: var(--space-md) in their own base rules, and
    one shared rule inside the @media (min-width: 960px) block raises all three to padding:
    var(--space-lg)"""
    selectors = (".page-section", ".theme-status", ".battery-trend-section")
    for selector in selectors:
        decls = declarations_for(css_text, selector)
        assert decls.get("padding") == "var(--space-md)", (
            "expected %r's base rule to still declare padding: var(--space-md)" % (selector,))

    media = ("@media (min-width: 960px)",)
    rule = _rule_with_selectors(css_rules(css_text), selectors, at_rules=media)
    assert rule is not None, (
        "expected a single rule covering .page-section, .theme-status and "
        ".battery-trend-section inside the @media (min-width: 960px) block")
    assert dict(rule.declarations).get("padding") == "var(--space-lg)", (
        "expected the shared @media (min-width: 960px) rule to declare padding: var(--space-lg)")


def test_bare_summary_rule_declares_the_accent_colour(css_text):
    """The bare summary rule declares var(--color-accent) — the file's own accent-reservation
    list explaining the broadening lives in the stylesheet's header comment, which carries no
    rendered behaviour of its own and is not asserted here"""
    summary_decls = declarations_for(css_text, "summary")
    assert summary_decls.get("color") == "var(--color-accent)", (
        "expected the bare summary rule to declare the accent colour")


# ==========================================================================
# The interaction-skip guard, and the fetch-and-swap loop's cross-file
# contracts (one registry, one page key, three skip rules, the new-row diff)
# ==========================================================================


def test_interaction_skip_guard_cross_file_contract(tmp_path, freshness_js):
    """The interaction-skip guard's cross-file contract: a fixture rich enough to actually render
    the readings table and a chart hit target, and freshness.js's shipped source still
    checks for a focused INPUT/SUMMARY and health_page.SPARKLINE_HIT_CLASS's own literal value but
    no longer checks for an open <details> at all"""
    state_dir = str(tmp_path)
    now = shp.now()
    shp.seed_device_health(state_dir, [
        (shp.iso(now - timedelta(minutes=1)), 4200),
        (shp.iso(now), 4190),
    ])
    shp.seed_meta(state_dir, **{history_db.META_LAST_PIPELINE_RUN: shp.iso(now)})
    shp.seed_runway_events(state_dir, [
        {"ts": shp.iso(now), "hex": "abc123", "route_source": "fresh_hit"}])
    rendered = health_page_composition.render(shp.ctx(state_dir, shp.iso(now)))
    assert 'class="battery-readings"' in rendered, "expected the readings table to actually render"
    assert "<details" not in rendered, "the Battery page folds nothing behind a toggle"
    assert health_page.SPARKLINE_HIT_CLASS in rendered, (
        "expected the battery chart's hit-target class to actually render")

    js = freshness_js
    assert "details[open]" not in js, (
        "freshness.js must not check for an open <details> disclosure any more")
    for tag_literal in ("INPUT", "SUMMARY"):
        assert tag_literal in js, (
            "freshness.js no longer names %r among the focusable elements it skips on"
            % tag_literal)
    assert health_page.SPARKLINE_HIT_CLASS in js, (
        "freshness.js no longer references SPARKLINE_HIT_CLASS's own literal value")


def test_swap_selectors_pinned_both_directions(freshness_js):
    """Every layout.REFRESH_SWAP_SELECTORS_BY_PAGE entry, on every page key, appears verbatim in
    freshness.js, and freshness.js never carries a .sparkline-hit selector literal, a
    [data-filter-input] reference, or a details[...] selector — the three regions this loop must
    never swap"""
    js = freshness_js
    for page_key, selectors in sorted(layout.REFRESH_SWAP_SELECTORS_BY_PAGE.items()):
        for selector in selectors:
            assert selector in js, (
                "expected layout.REFRESH_SWAP_SELECTORS_BY_PAGE[%r] entry %r verbatim in "
                "freshness.js" % (page_key, selector))
    assert ".sparkline-hit\"" not in js and ".sparkline-hit'" not in js, (
        "freshness.js must never carry a .sparkline-hit selector literal — swapping the "
        "sparkline would leave battery-trend.js permanently dead")
    assert "[data-filter-input]" not in js, (
        "freshness.js must never reference [data-filter-input] — swapping the registry filter "
        "would leave list-filter.js permanently dead")
    assert "details[" not in js, (
        "freshness.js must never carry a details[...] selector literal as a swap target")


def test_swap_registry_has_one_definition_site_and_one_key_set(freshness_js):
    """The swap registry has ONE definition site (health_page.REFRESH_SWAP_SELECTORS resolves
    from layout.REFRESH_SWAP_SELECTORS_BY_PAGE and is that same object, with the Fleet page's regions
    in their documented order) and ONE key set (the script's registry keys equal the Python's, in
    both directions), with every selector appearing exactly once per registry entry in the
    script's comment-stripped code and the registry actually read"""
    registry = layout.REFRESH_SWAP_SELECTORS_BY_PAGE
    assert hasattr(health_page, "REFRESH_SWAP_SELECTORS"), (
        "expected health_page.REFRESH_SWAP_SELECTORS to survive as a name — every existing "
        "reader and every shipped pin resolves through it")
    assert health_page.REFRESH_SWAP_SELECTORS is registry[layout.REFRESH_PAGE_FLEET], (
        "expected health_page.REFRESH_SWAP_SELECTORS to BE the registry's Fleet entry, not a "
        "copy of it — a copy is a second definition site with extra steps")
    assert health_page.REFRESH_SWAP_SELECTORS == (
        "#fleet-section-state",
        ".health-row__summary",
        "#fleet-section-battery",
        ".sys-card__head",
        "div.health-anomaly",
        "section.health-source-fault",
        'a[href$="/fleet"]',
        ".fleet-wifi-list"), (
        "the Fleet page's regions: a frame's State section, each health row's summary, a frame's "
        "Battery section, each System card's header, the anomaly banner, the "
        "source-fault block, the Fleet navigation link and a frame's Change Wi-Fi row")

    js = freshness_js
    block = re.search(r"var SWAP_SELECTORS_BY_PAGE = \{(.*?)\n  \};", js, flags=re.S)
    assert block is not None, (
        "expected a single var SWAP_SELECTORS_BY_PAGE = { ... }; registry block in freshness.js")
    js_keys = set(re.findall(r'"([a-z][a-z0-9-]*)":', block.group(1)))
    py_keys = set(registry)
    assert js_keys == py_keys, (
        "freshness.js's registry keys and layout.REFRESH_SWAP_SELECTORS_BY_PAGE's are not the "
        "same set — only in Python: %r; only in the script: %r"
        % (sorted(py_keys - js_keys), sorted(js_keys - py_keys)))

    code = shp.strip_js_line_and_block_comments(js)
    expected_hits = {}
    for selectors in registry.values():
        for selector in selectors:
            expected_hits[selector] = expected_hits.get(selector, 0) + 1
    for selector, want in sorted(expected_hits.items()):
        got = code.count(selector)
        assert got == want, (
            "the selector %r appears %d time(s) in freshness.js's own code (comments "
            "stripped), expected %d" % (selector, got, want))
    assert code.count("SWAP_SELECTORS_BY_PAGE") >= 2, (
        "SWAP_SELECTORS_BY_PAGE is declared in freshness.js but never read")


def test_page_key_is_server_rendered_and_gates_the_loop(freshness_js):
    """The swap registry is selected by a page key the SERVER renders on <body> — present for
    every registry key and for a page with no entry at all — and freshness.js reads that
    attribute and resolves it with an own-property test, so an unknown key is a no-op rather than
    an inherited Object property"""
    code = shp.strip_js_line_and_block_comments(freshness_js)
    assert layout.REFRESH_PAGE_ATTR in code, (
        "freshness.js never reads the page key attribute — the page key is how one loop "
        "serves three pages")
    assert "hasOwnProperty" in code, (
        "expected freshness.js to resolve the page key with an own-property test")

    for page_key in sorted(layout.REFRESH_SWAP_SELECTORS_BY_PAGE):
        doc = layout.page_shell(title="T", active=page_key, body="<p>b</p>")
        marker = '%s="%s"' % (layout.REFRESH_PAGE_ATTR, page_key)
        body_at = doc.index("<body")
        body_tag = doc[body_at:doc.index(">", body_at) + 1]
        assert marker in body_tag, (
            "expected the page key on the <body> tag itself (never inside a swap target)")

    no_entry_key = layout.nav_slug(layout.AIRLINES_ROUTE)
    assert no_entry_key not in layout.REFRESH_SWAP_SELECTORS_BY_PAGE, (
        "this clause needs a page that declares NO swap regions")
    doc = layout.page_shell(title="T", active=no_entry_key, body="<p>b</p>")
    assert ('%s="%s"' % (layout.REFRESH_PAGE_ATTR, no_entry_key)) in doc, (
        "expected every authenticated document to carry its own page key, including pages "
        "that declare no swap regions")


def test_freshness_loop_knows_three_things_it_must_not_repaint(freshness_js):
    """freshness.js knows three things it must not repaint: swapNodes() keeps its unchanged-
    region and focused-region skips and gains a per-region pending skip, and tick() stands the
    whole cycle down while dirty-state.js's own window.SkyPaneDirtyState.hasUncommittedEdits()
    reports unsaved edits — with the interval, ladder, ceiling, in-flight guard and
    redirect:manual all untouched"""
    js = freshness_js
    code = shp.strip_js_line_and_block_comments(js)
    swap_at = code.index("function swapNodes(")
    swap_body = code[swap_at:code.index("\n  }", swap_at)]
    assert "isEqualNode" in swap_body and "contains" in swap_body, (
        "expected the unchanged-region and focused-region skips to survive untouched")

    assert ('var PENDING_ATTR = "%s";' % layout.REFRESH_PENDING_ATTR) in code, (
        "expected freshness.js to name layout.REFRESH_PENDING_ATTR in its own constant")
    assert "PENDING_ATTR" in swap_body or "PENDING_SELECTOR" in swap_body, (
        "expected swapNodes() to skip a region marked pending")

    tick_at = code.index("function tick(")
    tick_body = code[tick_at:code.index("\n  }", tick_at)]
    assert "unsavedEdits" in tick_body or "UnsavedEdits" in tick_body, (
        "expected tick() itself to stand the whole cycle down while the settings form has "
        "unsaved edits")
    assert "PENDING_ATTR" not in tick_body and "PENDING_SELECTOR" not in tick_body, (
        "the pending skip is PER REGION, not per tick")

    assert "SkyPaneDirtyState" in code, (
        "expected the dirty-form gate to read window.SkyPaneDirtyState")
    edits_at = code.index("function unsavedEdits(")
    edits_body = code[edits_at:code.index("\n  }", edits_at)]
    assert "hasUncommittedEdits" in edits_body, (
        "expected the gate itself to call SkyPaneDirtyState.hasUncommittedEdits()")

    for needle in ("AUTO_REFRESH_INTERVAL_MS = 30000", "RETRY_CEILING_MS = 600000",
                   "RETRY_BASE_MS", "inFlight", "failAndRetry()", "isEqualNode",
                   'redirect: "manual"'):
        assert needle in js, "expected %r to survive untouched" % (needle,)


def test_flights_swap_registry_entry_covers_and_excludes_the_right_regions():
    """Flights' swap registry entry covers the phone card list, the desktop table, the live count
    and the freshness line, EXCLUDES every element list-filter.js captures once at load (the
    input, Clear, the empty state and the set hooks), nests no entry inside another, and is keyed
    by nav_slug()'s own value"""
    registry = layout.REFRESH_SWAP_SELECTORS_BY_PAGE
    assert layout.REFRESH_PAGE_FLIGHTS in registry, (
        "expected Flights to declare its own swap regions")
    flights = registry[layout.REFRESH_PAGE_FLIGHTS]
    assert layout.REFRESH_PAGE_FLIGHTS == layout.nav_slug(layout.FLIGHTS_ROUTE), (
        "expected the Flights key to be nav_slug()'s own value, never a second vocabulary")
    for needle in ("history-cards", "data-table-wrap", "data-filter-count"):
        assert any(needle in selector for selector in flights), (
            "expected Flights' swap regions to cover %r" % (needle,))
    assert ".page-header__freshness" in flights, (
        "expected Flights' freshness line to be a swap target, like Home's and Health's")
    for forbidden in ("data-filter-input", "data-filter-clear", "data-filter-empty"):
        for selector in flights:
            assert forbidden not in selector, (
                "Flights' swap regions name %r (%r) — list-filter.js captures that element "
                "once at load, so replacing it leaves the filter permanently dead"
                % (forbidden, selector))
    for outer in flights:
        for inner in flights:
            assert outer is inner or not inner.startswith(outer + " "), (
                "Flights' regions %r and %r are nested — a swap can detach a node another "
                "entry is about to replace" % (outer, inner))


def test_freshness_new_row_highlight_is_a_diff_never_a_first_paint(freshness_js):
    """freshness.js's new-row highlight is a DIFF over server-rendered row identity: its two
    cross-file literals equal layout.REFRESH_ROW_ID_ATTR/REFRESH_NEW_ROW_CLASS, the known set is
    populated from the page as first rendered rather than empty, the diff runs from applySwap()
    and from nowhere else, resolves the set with an own-property test, applies one class through
    classList and never removes it, and writes no markup"""
    code = shp.strip_js_line_and_block_comments(freshness_js)
    for name, value in (("ROW_ID_ATTR", layout.REFRESH_ROW_ID_ATTR),
                        ("NEW_ROW_CLASS", layout.REFRESH_NEW_ROW_CLASS)):
        assert ('var %s = "%s";' % (name, value)) in code, (
            "expected freshness.js to name layout.REFRESH_%s in its own constant" % name)
    assert "function markNewRows(" in code, (
        "expected freshness.js to carry the new-row diff as its own function")
    assert code.count("markNewRows(") == 2, (
        "expected exactly one definition and one call of markNewRows() — the diff belongs to "
        "the swap and to nothing else")
    apply_at = code.index("function applySwap(")
    apply_body = code[apply_at:code.index("\n  }", apply_at)]
    assert "markNewRows(" in apply_body, (
        "expected applySwap() to run the diff AFTER the regions are replaced")
    init_at = code.index("var knownRowIds")
    init_line = code[init_at:code.index("\n", init_at)]
    assert "collectRowIds()" in init_line, (
        "expected the known-identity set to be populated from the page as first rendered")
    mark_at = code.index("function markNewRows(")
    mark_body = code[mark_at:code.index("\n  }", mark_at)]
    assert "hasOwnProperty" in mark_body, (
        "expected the diff to test the known set with an own-property test")
    assert "classList.add" in mark_body, (
        "expected the highlight to be applied as a class on an existing node")
    assert not ("NEW_ROW_CLASS" in code and "classList.remove(NEW_ROW_CLASS" in code), (
        "expected nothing to remove the highlight class")
    for sink in ("innerHTML", "insertAdjacentHTML", "document.write", "outerHTML"):
        assert sink not in mark_body, (
            "expected the diff to use no markup-writing DOM sink, found %r" % (sink,))
