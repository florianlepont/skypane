#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Phone and tablet computed-style probe of the Console routes: a measuring instrument, not a test.

Visits the Fleet list, the seeded live, pending and retired frame screens, the System view,
the live frame's Battery page, Prepare a frame, the label page of a prepared frame, Users,
Activity and the Editor as the administrator, at 390px and 768px in both explicit UI
themes, and serialises every element's resolved `getComputedStyle()` (plus its `::before` and
`::after`) into one JSON document keyed "route|width|theme". Run on a base checkout and on a
branch, the two captures show what a change does to the Console below 960px: a byte-for-byte
`cmp` of the two files proves a change that should not move the phone Console (a desktop-only
rule, a refactor) leaves it as it was, and a diff of the two lists what a phone change moved.
The phone Console has its own look on purpose (`style-console-phone.css`); the personal pages
at the same widths are held by their own probe, which must still compare equal.

The walk leaves out every element inside a `[data-console-only]` subtree. Those elements are
hidden by their attribute below 960px (they have no box and no accessibility node), and a
branch that adds one would otherwise differ from its base by the element's own rows and by
the indexes after it. Everything else, including every element that existed before, is
compared row for row. The capture script is the one of `computed_style_snapshot`, with its
single element walk narrowed; the replacement is asserted so a changed base script fails
loudly.

Only modules that exist on the base commit are imported, so the same file runs inside a base
checkout (copy it into that checkout's test-support folder first).

Deliberately outside companion/, like the personal-page probe: the suite does not collect it.
"""
import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _path in (REPO_ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import companion_app_server  # noqa: E402
import companion_render_snapshot  # noqa: E402
import computed_style_snapshot  # noqa: E402
import fleet_console_support as fx  # noqa: E402
from companion import auth  # noqa: E402
from companion.browser.test_browser_ux_helpers import seed_state_dir  # noqa: E402

WIDTHS = (390, 768)
HEIGHT = 900
THEMES = ("light", "dark")
_FRAME_WORDS = {
    "live": "live_id", "pending": "pending_id", "retired": "retired_id", "label": "label_id"}
# (name, path) of every captured route; a frame screen's path is built from the seed.
ROUTES = (
    ("/fleet", "/fleet"),
    ("frame:live", "/fleet?frame={live}"),
    ("frame:pending", "/fleet?frame={pending}"),
    ("frame:retired", "/fleet?frame={retired}"),
    ("/fleet?view=system", "/fleet?view=system"),
    ("frame:live battery", "/fleet?frame={live}&view=battery"),
    ("/fleet/prepare", "/fleet/prepare"),
    ("label", "/fleet/prepare/label/{label}"),
    ("/users", "/users"),
    ("/audit", "/audit"),
    ("/airlines/manage", "/airlines/manage"),
)
EXPECTED_KEY_COUNT = len(ROUTES) * len(WIDTHS) * len(THEMES)

_WALK = "document.querySelectorAll('*').forEach((el, index) => {"
_FILTERED_WALK = (
    "[...document.querySelectorAll('*')].filter(el => !el.closest('[data-console-only]'))"
    ".forEach((el, index) => {")


def capture_script():
    """The base capture script with its element walk narrowed to what is not Console-only."""
    script = computed_style_snapshot._CAPTURE_JS
    if script.count(_WALK) != 1:
        raise RuntimeError("the base capture script changed: its element walk was not found once")
    return script.replace(_WALK, _FILTERED_WALK)


def _cookie(name, value, base_url):
    return {"name": name, "value": value, "url": base_url, "secure": False}


def _capture_context(browser, base_url, session, width, theme, script, paths):
    """Every route of `paths` captured in one signed-in context of `width` and `theme`."""
    session_name, _, session_value = session.partition("=")
    context = browser.new_context(viewport={"width": width, "height": HEIGHT})
    context.add_cookies([
        _cookie(session_name, session_value, base_url),
        _cookie(auth.UI_THEME_COOKIE_NAME, theme, base_url)])
    page = context.new_page()
    page.emulate_media(reduced_motion="reduce")
    result = {}
    for name, path in paths:
        page.goto(base_url + path)
        page.wait_for_load_state("load")
        result["%s|%d|%s" % (name, width, theme)] = json.loads(page.evaluate(script))
    context.close()
    return result


def snapshot(base_url, session, seed):
    """One dict keyed "route|width|theme" of the walk rows of every Console route."""
    from playwright.sync_api import sync_playwright

    ids = {word: getattr(seed, attr) for word, attr in _FRAME_WORDS.items()}
    paths = [(name, path.format(**ids)) for name, path in ROUTES]
    script = capture_script()
    result = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for width in WIDTHS:
                for theme in THEMES:
                    result.update(_capture_context(
                        browser, base_url, session, width, theme, script, paths))
        finally:
            browser.close()
    return result


def _prepare_one_frame(state_dir, seed):
    """Prepare a frame so Prepare a frame lists it and its label page exists; its label id goes on
    `seed`. The public address is set in the environment, as a deployed server has it."""
    from companion import oidc
    from server import fleet_db, fleet_ops, hardware

    os.environ[oidc.ENV_PUBLIC_URL] = "https://frames.example.test"
    conn = fleet_db.connect(state_dir)
    try:
        seed.label_id = fleet_ops.prepare_commit(
            conn, state_dir, "02:00:00:00:00:01", hardware.LEGACY_KEY, "fw-v1.2.2", "ab" * 32,
            fx.ACTOR, profile="plane").label_id
    finally:
        conn.close()


def capture(out_path):
    """Seed, serve under the frozen clock, capture, write `out_path` as JSON."""
    now_iso = companion_render_snapshot.FROZEN_NOW
    with tempfile.TemporaryDirectory() as tmp_dir:
        state_dir = os.path.join(tmp_dir, "state")
        with companion_render_snapshot.frozen_clock(now_iso):
            seed_state_dir(state_dir)
            seed = fx.seed_fleet(state_dir)
            _prepare_one_frame(state_dir, seed)
            server = companion_app_server.InProcessAppServer(state_dir)
            try:
                data = snapshot(server.base_url(), fx.admin_cookie(state_dir), seed)
            finally:
                server.stop()
    assert len(data) == EXPECTED_KEY_COUNT, (
        "expected %d route|width|theme keys, got %d" % (EXPECTED_KEY_COUNT, len(data)))
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, sort_keys=True)
        handle.write("\n")
    for key in sorted(data):
        print("%s: %d captured element and pseudo rows" % (key, len(data[key])))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, help="path to write the JSON capture to")
    capture(parser.parse_args().out)


if __name__ == "__main__":
    main()
