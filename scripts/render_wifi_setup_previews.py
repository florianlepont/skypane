#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Render the companion's pictures of a frame's Wi-Fi setup screen
(companion/static/wifi-setup-<orientation>-<lang>.png), shown in the
"Change Wi-Fi" confirmation so the person knows what the frame will display.

They are drawn by the same code that builds the panel's setup screen, with a
made-up network name and passphrase, scaled down once and committed. Run from
the repo root after changing the setup screen:

    python3 scripts/render_wifi_setup_previews.py
"""
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from PIL import Image  # noqa: E402

from server.plane.render.giant import setup_screen  # noqa: E402

OUT_DIR = os.path.join(ROOT, "companion", "static")
# Panel size and the preview's pixel size (twice its CSS size, for sharp
# phone screens).
SHAPES = {
    "landscape": ((800, 480), (560, 336)),
    "portrait": ((1200, 1600), (360, 480)),
}
LANGS = ("fr", "en")
SAMPLE_SUFFIX = "4F2A"
SAMPLE_PASSPHRASE = "KXRT7PQM"


def preview(panel, out, lang):
    """The RGB preview of the setup screen of a `panel`-sized frame."""
    canvas = setup_screen.build_setup(
        panel, lang=lang, ssid_suffix=SAMPLE_SUFFIX, passphrase=SAMPLE_PASSPHRASE)
    small = canvas.convert("RGB").resize(out, Image.Resampling.LANCZOS)
    # A small palette keeps the committed files light; the scaled dither is
    # a few greys plus black, white and red.
    return small.quantize(32)


def main():
    for orientation, (panel, out) in SHAPES.items():
        for lang in LANGS:
            path = os.path.join(OUT_DIR, "wifi-setup-%s-%s.png" % (orientation, lang))
            preview(panel, out, lang).save(path, optimize=True)
            print(path)


if __name__ == "__main__":
    main()
