#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Screenshot instrument for the administrator Console: a measuring tool, not a test.

Seeds a temporary state directory (the shared browser fixture plus the seeded fleet),
starts the real companion in this process under a frozen clock, signs in as the
administrator and writes four full-page PNGs per path: 1280px light, 1280px dark, 960px light and
960px dark. Run it on a checkout before a visual change and again after it to compare.

    python3 test-support/console_screenshots.py --out DIR PATH [PATH ...]

A path may end with `::<css selector>`: that control is clicked before the capture (a
dialog trigger, for example). The words `frame`, `pending` and `retired` stand for the page
of the seeded live, pending and retired frame, `battery` for the Battery page and `versions` for the
Versions page of the live frame and `label` for the printable label page of a seeded prepared
frame and `pair` for the pairing page of the seeded pending frame. `--online` gives the live frame a fresh check-in so the list shows an Online row. `--releases` seeds a rollout and a type with no frame first (the release policy page, a
frame's Versions page and `/update?type=seeed-ee04-7in3-spectra6`). `--lang fr` captures the French pages. The
output folder must lie outside the repository work tree, because the screenshots show
seeded fixture data and never belong in the public repository (exit status 2 otherwise).

Deliberately outside companion/, like the computed-style snapshot: it is a tool the
suite does not collect.
"""
import argparse
from datetime import datetime, timezone
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for _path in (REPO_ROOT, HERE):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import animation_settle  # noqa: E402
import companion_app_server  # noqa: E402
import companion_render_snapshot  # noqa: E402
import console_release_support  # noqa: E402
import fleet_console_support as fx  # noqa: E402
from companion import auth  # noqa: E402
from companion.browser.test_browser_console_helpers import _open as open_page  # noqa: E402
from companion.browser.test_browser_ux_helpers import seed_state_dir  # noqa: E402

EXIT_INSIDE_REPOSITORY = 2
HEIGHT = 900
# (width, theme) of the four captures per path.
SHOTS = ((1280, "light"), (1280, "dark"), (960, "light"), (960, "dark"))
SEPARATOR = "::"
SKIP_SPLASH = "try { window.sessionStorage.setItem('skypane.splash', '1'); } catch (e) {}"
_FRAME_WORDS = {"frame": "live_id", "pending": "pending_id", "retired": "retired_id"}


def inside_repository(folder):
    """True when `folder` is the repository work tree or lies under it."""
    root = os.path.realpath(REPO_ROOT)
    target = os.path.realpath(folder)
    return target == root or target.startswith(root + os.sep)


def slug_of(spec):
    """A file-name stem for a path argument."""
    stem = re.sub(r"[^A-Za-z0-9]+", "-", spec).strip("-").lower()
    return stem or "home"


_LABEL_MAC = "02:00:00:00:00:01"
_LABEL_ORIGIN = "https://frames.example.test"


def seed_label(state_dir):
    """Prepare a frame and return the id its label page is addressed by."""
    from companion import oidc
    from server import fleet_db, fleet_ops, hardware

    os.environ[oidc.ENV_PUBLIC_URL] = _LABEL_ORIGIN
    conn = fleet_db.connect(state_dir)
    try:
        return fleet_ops.prepare_commit(
            conn, state_dir, _LABEL_MAC, hardware.LEGACY_KEY, "fw-v1.2.2", "ab" * 32,
            fx.ACTOR, profile="plane").label_id
    finally:
        conn.close()


def resolve_path(spec, seed):
    """The (url path, selector or None) a path argument stands for."""
    path, _, selector = spec.partition(SEPARATOR)
    if path in _FRAME_WORDS:
        path = "/fleet?frame=%s" % getattr(seed, _FRAME_WORDS[path])
    elif path == "battery":
        path = "/fleet?frame=%s&view=battery" % seed.live_id
    elif path == "versions":
        path = "/fleet?frame=%s&view=versions" % seed.live_id
    elif path == "label":
        path = "/fleet/prepare/label/%s" % seed.label_id
    elif path == "pair":
        path = "/fleet/pair/%s" % seed.pending_id
    return path, (selector or None)


def _cookies(base_url, session, theme, lang):
    name, _, value = session.partition("=")
    pairs = ((name, value), (auth.UI_THEME_COOKIE_NAME, theme), (auth.UI_LANG_COOKIE_NAME, lang))
    return [{"name": n, "value": v, "url": base_url, "secure": False} for n, v in pairs]


def shoot(browser, base_url, session, target, out_dir, slug, lang):
    """Write the screenshots of one resolved path."""
    path, selector = target
    written = []
    for width, theme in SHOTS:
        context = browser.new_context(viewport={"width": width, "height": HEIGHT})
        context.add_cookies(_cookies(base_url, session, theme, lang))
        # A returning visitor: the opening splash plays once per browser session.
        context.add_init_script(SKIP_SPLASH)
        page = context.new_page()
        page.emulate_media(reduced_motion="reduce")
        # Reloads until every stylesheet has been read: a request the loopback server resets
        # under load would otherwise leave an unstyled page in the capture.
        open_page(page, base_url + path)
        if selector:
            page.locator(selector).first.click()
            page.wait_for_function(animation_settle.SETTLED, timeout=15000)
        file_path = os.path.join(out_dir, "%s-%d-%s.png" % (slug, width, theme))
        page.screenshot(path=file_path, full_page=True)
        written.append(file_path)
        context.close()
    return written


def capture(out_dir, specs, lang, releases=False, online=False):
    """Seed, serve, capture every spec; the list of files written."""
    from playwright.sync_api import sync_playwright

    now_iso = companion_render_snapshot.FROZEN_NOW
    written = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        state_dir = os.path.join(tmp_dir, "state")
        with companion_render_snapshot.frozen_clock(now_iso):
            seed_state_dir(state_dir)
            seed = fx.seed_fleet(state_dir)
            seed.label_id = seed_label(state_dir)
            if online:
                fx.make_live_online(
                    state_dir, datetime.now(timezone.utc).isoformat(timespec="seconds"))
            if releases:
                os.environ.update(console_release_support.SECOND_HARDWARE_ENV)
                console_release_support.seed_release_pages(state_dir)
        # The clock is frozen for seeding only: a pinned `time.time` stalls the server's
        # stylesheet responses, so the pages would be captured unstyled.
        server = companion_app_server.InProcessAppServer(state_dir)
        try:
            session = fx.admin_cookie(state_dir)
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                try:
                    for spec in specs:
                        written += shoot(
                            browser, server.base_url(), session,
                            resolve_path(spec, seed), out_dir, slug_of(spec), lang)
                finally:
                    browser.close()
        finally:
            server.stop()
    return written


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, help="folder for the PNG files, outside the repository")
    parser.add_argument("--lang", default="en", choices=("en", "fr"))
    parser.add_argument("--releases", action="store_true",
                        help="seed a rollout and a type with no frame first")
    parser.add_argument("--online", action="store_true",
                        help="give the live frame a fresh check-in, so the Fleet list shows Online")
    parser.add_argument("paths", nargs="+", help="page paths; see the module docstring")
    args = parser.parse_args(argv)
    if inside_repository(args.out):
        print("refusing to write screenshots inside the repository work tree: %s" % args.out,
              file=sys.stderr)
        return EXIT_INSIDE_REPOSITORY
    os.makedirs(args.out, exist_ok=True)
    for file_path in capture(args.out, args.paths, args.lang, args.releases, args.online):
        print(file_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
