#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Florian Lepont
# SPDX-License-Identifier: Apache-2.0
"""Generates the committed 1-bpp ink mask headers the firmware stamps onto
its own on-device dithered dark field to draw a hold screen with zero
server round-trip - `firmware/main/fault_screen_mask.h` (NO CONNECTION,
the default) and `firmware/main/updating_screen_mask.h` (UPDATING, via
`--screen updating`). With `--panel 800x480` the same two screens are cut at
the second panel's size into `fault_screen_mask_800x480.h` and
`updating_screen_mask_800x480.h`; the default `--panel 1200x1600` output is
unchanged.

Source of truth: `server.plane.render.giant.status.build_status()` for the
"no_connection" and "updating" kinds at the selected panel size, called
flat (no dither) so the extracted mask is an exact ink/no-ink boolean per
pixel, not a dithered approximation of one.
`server/test_fault_screen_mask.py` / `server/test_updating_screen_mask.py`
prove this generator's output matches each committed header byte-for-byte -
rerunning this tool for a given `--screen` must always leave that screen's
own header's `git diff --stat` empty.

--- The dither spec (shared with firmware/main/hold_screen.c) ---------------

Both `firmware_equivalent_image()` below and the C module implement this
exact integer Floyd-Steinberg recipe against one constant target level
L = 102 (== round(255 * 0.4), server/plane/dither.py's own lighten_fraction
toward White) - there is deliberately no reference to the real dithered
server canvas; the device has no way to reproduce Pillow's own
Floyd-Steinberg internals, so both sides implement this one from-scratch
spec instead:

- All arithmetic is fixed-point in 1/16 units (`v16`, `e`, etc. are 16x
  the 0..255 pixel scale) so no floating point is needed on-device.
- Two error-accumulator rows, `WIDTH + 2` entries each, indexed `x + 1` so
  `x - 1` and `x + 1` never go out of bounds; both start at zero for every
  render (the C side keeps them `static`, not stack, since the app_main
  task stack is small - irrelevant here but kept for spec parity).
- Plain left-to-right raster order, no serpentine.
- Per pixel: `v16 = L * 16 + cur[x + 1]`; the pixel is White if
  `v16 >= 128 * 16`, giving quantised value `q16 = 255 * 16` (White) or
  `0` (Black); error `e = v16 - q16`.
- The error's four shares use **truncating** (toward zero) integer
  division by 16, matching C's `/` operator on a signed integer - NOT
  Python's floor-toward-negative-infinity `//`, so this module's
  `_trunc16()` helper is used everywhere a C `int16_t x / 16` appears in
  the spec: `s7 = trunc16(e * 7)`, `s3 = trunc16(e * 3)`, `s5 = trunc16(e * 5)`,
  and the last share is the exact remainder `e - (s7 + s3 + s5)` so all
  four sum to `e` precisely (no energy lost or gained, which a bare
  four-way `/16` truncation would otherwise leak).
- Diffused to: `cur[x + 2] += s7`, `nxt[x] += s3`, `nxt[x + 1] += s5`,
  `nxt[x + 2] += e - (s7 + s3 + s5)`.
- After each row, `cur`/`nxt` swap and the new `nxt` is zeroed.
- Dithering runs across every pixel of the full field, including pixels
  the mask will later override - the field is identical to what an
  unmasked dither would produce everywhere, matching
  firmware/main/hold_screen.c's own approach: masked pixels still
  contribute to (and receive) diffused error exactly as if they carried
  no mask at all, so the two sides can never drift on that account.
- Final pixel value: if the pixel lies inside the mask's bounding box AND
  its packed mask bit is 1, the pixel is White (the mask always wins);
  otherwise the pixel is whatever the dither step above produced.

This module's own dither is deliberately NOT vectorised (no numpy) -
correctness against the spec above matters far more than speed for an
offline one-shot preview tool at either panel size, and staying in plain
Python keeps this file trivially auditable against the C it mirrors.
"""
import argparse
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from PIL import Image  # noqa: E402

import server.panel_format as pf  # noqa: E402
from server import hardware  # noqa: E402
from server.plane.render.giant import setup_screen, status, welcome_screen  # noqa: E402

HEADER_PATH = os.path.join(HERE, "..", "main", "fault_screen_mask.h")
DEFAULT_PREVIEW_PATH = os.path.join(
    REPO_ROOT,
    ".planning",
    "quick",
    "260924-u7n-device-06-local-no-connection-fault-scre",
    "no-connection-preview.png",
)

UPDATING_HEADER_PATH = os.path.join(HERE, "..", "main", "updating_screen_mask.h")
SETUP_LAYOUT_HEADER_PATH = os.path.join(HERE, "..", "main", "setup_screen_layout.h")
# Deliberately outside the repo tree (the system temp dir), unlike the
# no-connection preview's historical path above - this screen's own
# default preview is scratch output, not tied to any one archived task.
DEFAULT_UPDATING_PREVIEW_PATH = os.path.join(
    tempfile.gettempdir(), "skypane-updating-preview.png"
)

# The dither spec's one constant target level (server/plane/dither.py's own
# `round(255 * 0.4)` lighten-toward-White blend, at 0% - the field's own
# ink - vs 100% - pure White). See the module docstring's dither spec for
# the full recipe this feeds.
DITHER_TARGET_LEVEL = 102

_PORTRAIT = (pf.WIDTH, pf.HEIGHT)

# Panel sizes the masks can be generated for, keyed by the `--panel` CLI
# value. The default is the portrait panel; its headers keep their original
# file names and include guards. Every other size appends its own suffix to
# the file name and the guard, while the macro and array names stay the same,
# so including two sizes in one translation unit is a compile error rather
# than a silent pick.
DEFAULT_PANEL = "%dx%d" % _PORTRAIT
_PANELS = {
    DEFAULT_PANEL: {"size": _PORTRAIT, "file_suffix": "", "guard_suffix": ""},
    "800x480": {"size": (800, 480), "file_suffix": "_800x480", "guard_suffix": "_800X480"},
}

# Per-screen config: which flat canvas to extract the mask from, where the
# generated header/default preview live, and the macro/symbol names its
# header uses. Keyed by the `--screen` CLI value.
_SCREENS = {
    "no-connection": {
        "flat_canvas_fn": lambda size: status.build_status("no_connection", size, flat=True),
        "preview_canvas_fn": lambda size: status.build_status("no_connection", size),
        "header_path": HEADER_PATH,
        "include_guard": "FP_FAULT_SCREEN_MASK_H",
        "macro_prefix": "FP_FAULT_MASK_",
        "bits_symbol": "fp_fault_mask_bits",
        "source_comment": "server/plane/render/giant/status.py build_status('no_connection', flat=True)",
        "regen_suffix": "",
        "default_preview_path": DEFAULT_PREVIEW_PATH,
        # Drawn on a solid red field, not the dithered one
        # (hold_screen.c fp_hold_screen_render_solid, FP_HOLD_FIELD_RED).
        "solid_field": pf.IDX_RED,
    },
    "updating": {
        "flat_canvas_fn": lambda size: status.build_status("updating", size, flat=True),
        "preview_canvas_fn": lambda size: status.build_status("updating", size),
        "header_path": UPDATING_HEADER_PATH,
        "include_guard": "FP_UPDATING_SCREEN_MASK_H",
        "macro_prefix": "FP_UPDATING_MASK_",
        "bits_symbol": "fp_updating_mask_bits",
        "source_comment": "server/plane/render/giant/status.py build_status('updating', flat=True)",
        "regen_suffix": " --screen updating",
        "default_preview_path": DEFAULT_UPDATING_PREVIEW_PATH,
    },
}


def _setup_screen(part, lang):
    """The `_SCREENS` entry of one fixed part of the Wi-Fi setup screens
    (`setup_screen.PARTS`); `lang` is None for a shared part (mark, title)."""
    name = part if lang is None else "%s_%s" % (part, lang)
    key = "setup-" + name.replace("_", "-")
    upper = name.upper()
    call = "part_canvas(size, %r%s)" % (part, "" if lang is None else ", %r" % (lang,))
    return key, {
        "flat_canvas_fn": lambda size: setup_screen.part_canvas(
            size, part, lang or setup_screen.DEFAULT_LANG),
        "preview_canvas_fn": lambda size: setup_screen.build_setup(
            size, lang=lang or setup_screen.DEFAULT_LANG, failed=part in ("band", "retry"),
            ssid_suffix="A1B2", passphrase="KXR7M2QP", first=part == "first"),
        "header_path": os.path.join(HERE, "..", "main", "setup_%s_mask.h" % (name,)),
        "include_guard": "FP_SETUP_%s_MASK_HEADER_H" % (upper,),
        "macro_prefix": "FP_SETUP_%s_MASK_" % (upper,),
        "bits_symbol": "fp_setup_%s_mask_bits" % (name,),
        "source_comment": "server/plane/render/giant/setup_screen.py %s" % (call,),
        "regen_suffix": " --screen %s" % (key,),
        "default_preview_path": os.path.join(
            tempfile.gettempdir(), "skypane-%s-preview.png" % (key,)),
        "solid_field": pf.IDX_BLACK,
    }


SETUP_SCREENS = dict(
    [_setup_screen(part, None) for part in setup_screen.SHARED_PARTS]
    + [_setup_screen(part, lang)
       for part in setup_screen.LANG_PARTS for lang in setup_screen.LANGS])
_SCREENS.update(SETUP_SCREENS)


def _welcome_screen(part):
    """The `_SCREENS` entry of one part of the welcome screen
    (`welcome_screen.PARTS`); its back is the setup hint's, moved."""
    key = "welcome-" + part
    upper = part.upper()
    return key, {
        "flat_canvas_fn": lambda size: welcome_screen.part_canvas(size, part),
        "preview_canvas_fn": lambda size: welcome_screen.build_welcome(size),
        "header_path": os.path.join(HERE, "..", "main", "welcome_%s_mask.h" % (part,)),
        "include_guard": "FP_WELCOME_%s_MASK_HEADER_H" % (upper,),
        "macro_prefix": "FP_WELCOME_%s_MASK_" % (upper,),
        "bits_symbol": "fp_welcome_%s_mask_bits" % (part,),
        "source_comment": "server/plane/render/giant/welcome_screen.py part_canvas(size, %r)"
        % (part,),
        "regen_suffix": " --screen %s" % (key,),
        "default_preview_path": os.path.join(
            tempfile.gettempdir(), "skypane-%s-preview.png" % (key,)),
        "solid_field": pf.IDX_BLACK,
    }


WELCOME_SCREENS = dict(_welcome_screen(part) for part in welcome_screen.PARTS)
_SCREENS.update(WELCOME_SCREENS)


def _panel_size(panel):
    return _PANELS[panel]["size"]


def _header_path(screen, panel):
    """Header path for `screen` at `panel`: the screen's own path for the
    default panel, otherwise the same name with the panel's file suffix."""
    path = _SCREENS[screen]["header_path"]
    suffix = _PANELS[panel]["file_suffix"]
    if not suffix:
        return path
    root, ext = os.path.splitext(path)
    return root + suffix + ext


def render_mask(screen="no-connection", panel=DEFAULT_PANEL):
    """Render `screen`'s flat canvas (`_SCREENS[screen]["flat_canvas_fn"]`)
    at `panel`'s size,
    extract the boolean ink mask (`pixel index == pf.IDX_WHITE`), crop to
    its bounding box via `Image.getbbox()`, and pack it MSB-first, one bit
    per pixel, row stride `(w + 7) // 8`, padding bits zero. Returns
    `(x, y, w, h, bits)`.

    `screen` defaults to `"no-connection"` and `panel` to the portrait
    panel, matching every call site that predates those options.
    """
    canvas = _SCREENS[screen]["flat_canvas_fn"](_panel_size(panel))
    # A 1-bit "1" mode image where ink (White) pixels are 255 (truthy) is
    # exactly what Image.getbbox() needs to find the tightest ink-only
    # bounding box - .point() with a 256-entry LUT is a vectorised
    # per-pixel remap, no getdata()/putdata() Python loop.
    lut = [0] * 256
    lut[pf.IDX_WHITE] = 255
    mask_img = canvas.point(lut, mode="L").convert("1")

    bbox = mask_img.getbbox()
    if bbox is None:
        raise ValueError("%s canvas has no White (ink) pixels - nothing to mask" % (screen,))
    x0, y0, x1, y1 = bbox
    w = x1 - x0
    h = y1 - y0

    cropped = mask_img.crop(bbox)
    stride = (w + 7) // 8
    bits = bytearray(stride * h)
    px = cropped.load()
    for row in range(h):
        base = row * stride
        for col in range(w):
            # Pillow's "1" mode stores 0/255; truthy == ink.
            if px[col, row]:
                bits[base + col // 8] |= 0x80 >> (col % 8)
    return x0, y0, w, h, bytes(bits)


def render_header_text(screen="no-connection", panel=DEFAULT_PANEL):
    """Return the deterministic generated-header text for `screen`: SPDX +
    GENERATED banner, the include guard, `#include <stdint.h>`, the
    `<PREFIX>X/Y/W/H/STRIDE` macros, and the packed bits array, 16 bytes
    per line as `0x%02x,`. No timestamps, no absolute paths - the output
    must be byte-for-byte reproducible on any machine (including CI),
    which is exactly what `server/test_fault_screen_mask.py`'s and
    `server/test_updating_screen_mask.py`'s drift tests rely on.
    """
    cfg = _SCREENS[screen]
    x, y, w, h, bits = render_mask(screen, panel)
    stride = (w + 7) // 8
    prefix = cfg["macro_prefix"]
    guard = cfg["include_guard"]
    if _PANELS[panel]["guard_suffix"]:
        guard = guard[: -len("_H")] + _PANELS[panel]["guard_suffix"] + "_H"
    regen_suffix = cfg["regen_suffix"]
    if panel != DEFAULT_PANEL:
        regen_suffix += " --panel %s" % (panel,)
    bits_symbol = cfg["bits_symbol"]

    lines = []
    lines.append("/* SPDX-FileCopyrightText: 2026 Florian Lepont")
    lines.append(" * SPDX-License-Identifier: Apache-2.0 */")
    lines.append("/* GENERATED by firmware/tools/gen_fault_screen.py from")
    lines.append(" * %s - DO NOT EDIT;" % (cfg["source_comment"],))
    lines.append(
        " * regenerate with: server/.venv/bin/python3 firmware/tools/gen_fault_screen.py%s */"
        % (regen_suffix,)
    )
    lines.append("#pragma once")
    lines.append("#ifndef %s" % (guard,))
    lines.append("#define %s" % (guard,))
    lines.append("")
    lines.append("#include <stdint.h>")
    lines.append("")
    lines.append("#define %sX %d" % (prefix, x))
    lines.append("#define %sY %d" % (prefix, y))
    lines.append("#define %sW %d" % (prefix, w))
    lines.append("#define %sH %d" % (prefix, h))
    lines.append("#define %sSTRIDE %d" % (prefix, stride))
    lines.append("")
    lines.append(
        "static const uint8_t %s[%sSTRIDE * %sH] = {" % (bits_symbol, prefix, prefix)
    )
    for i in range(0, len(bits), 16):
        chunk = bits[i : i + 16]
        lines.append("    " + "".join("0x%02x," % b for b in chunk))
    lines.append("};")
    lines.append("")
    lines.append("#endif /* %s */" % (guard,))
    lines.append("")
    return "\n".join(lines)


def setup_layout_header_path(panel=DEFAULT_PANEL):
    """Path of the setup screen's run-time layout header at `panel`."""
    suffix = _PANELS[panel]["file_suffix"]
    root, ext = os.path.splitext(SETUP_LAYOUT_HEADER_PATH)
    return root + suffix + ext


def default_window(panel=DEFAULT_PANEL):
    """(x, y, w, h) a frame of `panel`'s size draws its setup screens into
    before the server sent its own window: the visible window of the
    production type with that panel, else the whole panel."""
    size = _panel_size(panel)
    for profile in hardware.REGISTRY.values():
        win = profile.visible_window
        if win is not None and (profile.width, profile.height) == size:
            return (win.x, win.y, win.width, win.height)
    return (0, 0) + tuple(size)


def _c_string(text):
    return '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"')


def render_setup_layout_header_text(panel=DEFAULT_PANEL):
    """The setup screen's run-time part at `panel`: where the join QR code,
    the four hex digits of the access point name and the passphrase go,
    the fixed strings they are built from, and the glyphs they are drawn
    with (one bit per pixel, MSB first). Deterministic, like the masks."""
    size = _panel_size(panel)
    lay = setup_screen.setup_layout(size)
    atlas = setup_screen.glyph_atlas(size)
    window = default_window(panel)
    guard = "FP_SETUP_SCREEN_LAYOUT" + _PANELS[panel]["guard_suffix"] + "_H"
    regen = " --setup-layout" + ("" if panel == DEFAULT_PANEL else " --panel %s" % (panel,))
    out = [
        "/* SPDX-FileCopyrightText: 2026 Florian Lepont",
        " * SPDX-License-Identifier: Apache-2.0 */",
        "/* GENERATED by firmware/tools/gen_fault_screen.py from",
        " * server/plane/render/giant/setup_screen.py setup_layout() and glyph_atlas() - DO NOT EDIT;",
        " * regenerate with: server/.venv/bin/python3 firmware/tools/gen_fault_screen.py%s */" % (regen,),
        "#pragma once",
        "#ifndef %s" % (guard,),
        "#define %s" % (guard,),
        "",
        "#include <stdint.h>",
        "",
        "#define FP_SETUP_SSID_PREFIX %s" % (_c_string(setup_screen.SSID_PREFIX),),
        "#define FP_SETUP_PASS_CHARS %s" % (_c_string(setup_screen.PASS_CHARS),),
        "#define FP_SETUP_SSID_SUFFIX_LEN %d" % (setup_screen.SSID_SUFFIX_LEN,),
        "#define FP_SETUP_PASS_LEN %d" % (setup_screen.PASS_LEN,),
        "",
    ]
    box = lay.join_qr
    out += [
        "#define FP_SETUP_JOIN_QR_X %d" % (box.x,),
        "#define FP_SETUP_JOIN_QR_Y %d" % (box.y,),
        "#define FP_SETUP_JOIN_QR_MODULE_PX %d" % (box.module_px,),
        "#define FP_SETUP_JOIN_QR_MODULES %d" % (box.modules,),
        "#define FP_SETUP_SUFFIX_X %d" % (setup_screen.suffix_x(size),),
        "#define FP_SETUP_SUFFIX_Y %d" % (lay.values[0][1],),
        "#define FP_SETUP_PASS_X %d" % (lay.values[1][0],),
        "#define FP_SETUP_PASS_Y %d" % (lay.values[1][1],),
        "/* 1: FP_SETUP_PASS_X is the axis the passphrase is centred on. */",
        "#define FP_SETUP_PASS_CENTRED %d" % (1 if lay.centred else 0,),
        "",
        "#define FP_SETUP_DEFAULT_WINDOW_X %d" % (window[0],),
        "#define FP_SETUP_DEFAULT_WINDOW_Y %d" % (window[1],),
        "#define FP_SETUP_DEFAULT_WINDOW_W %d" % (window[2],),
        "#define FP_SETUP_DEFAULT_WINDOW_H %d" % (window[3],),
        "",
        "#define FP_SETUP_GLYPH_COUNT %d" % (len(atlas),),
        "",
        "static const fp_setup_glyph_t fp_setup_glyphs[FP_SETUP_GLYPH_COUNT] = {",
    ]
    bits = bytearray()
    for ch in sorted(atlas):
        g = atlas[ch]
        out.append("    {'%s', %d, %d, %d, %d, %d, %d}," % (
            ch, g.off_x, g.off_y, g.w, g.h, g.advance, len(bits)))
        bits += g.bits
    out += ["};", "", "static const uint8_t fp_setup_glyph_bits[%d] = {" % (len(bits),)]
    for i in range(0, len(bits), 16):
        out.append("    " + "".join("0x%02x," % b for b in bits[i:i + 16]))
    out += ["};", "", "#endif /* %s */" % (guard,), ""]
    return "\n".join(out)


def _trunc16(numerator):
    """Truncating (toward zero) integer division by 16 - matches C's `/`
    operator on a signed integer, which Python's floor-toward-negative-
    infinity `//` does not for negative operands. See the module
    docstring's dither spec for why this matters.
    """
    if numerator >= 0:
        return numerator // 16
    return -((-numerator) // 16)


def firmware_equivalent_image(screen="no-connection", panel=DEFAULT_PANEL):
    """Python port of the exact C dither algorithm (see the module
    docstring's shared spec) plus the mask stamp - a "1"-mode
    (Black/White only) `PIL.Image` reproducing exactly what
    `firmware/main/hold_screen.c`'s `fp_hold_screen_render()` would blit
    for `screen` at `panel`'s size, for the side-by-side preview. A screen
    with a `solid_field` is instead white ink on that colour, as
    `fp_hold_screen_render_solid()` draws it, in "P" mode.
    """
    width, height = _panel_size(panel)
    x0, y0, w, h, bits = render_mask(screen, panel)
    stride = (w + 7) // 8

    def mask_bit_set(col, row):
        byte = bits[row * stride + col // 8]
        return bool(byte & (0x80 >> (col % 8)))

    solid = _SCREENS[screen].get("solid_field")
    if solid is not None:
        img = pf.new_canvas(solid, (width, height))
        ink = Image.new("1", (w, h), 0)
        ink.putdata([1 if mask_bit_set(col, row) else 0 for row in range(h) for col in range(w)])
        img.paste(pf.IDX_WHITE, (x0, y0), ink)
        return img

    level16 = DITHER_TARGET_LEVEL * 16
    out = bytearray(width * height)  # 0 = Black, 255 = White (mode "L")

    cur = [0] * (width + 2)
    nxt = [0] * (width + 2)

    for row in range(height):
        for col in range(width):
            v16 = level16 + cur[col + 1]
            is_white = v16 >= 128 * 16
            q16 = 255 * 16 if is_white else 0
            e = v16 - q16

            s7 = _trunc16(e * 7)
            s3 = _trunc16(e * 3)
            s5 = _trunc16(e * 5)
            s1 = e - (s7 + s3 + s5)

            cur[col + 2] += s7
            nxt[col] += s3
            nxt[col + 1] += s5
            nxt[col + 2] += s1

            in_mask = (
                x0 <= col < x0 + w
                and y0 <= row < y0 + h
                and mask_bit_set(col - x0, row - y0)
            )
            out[row * width + col] = 255 if (in_mask or is_white) else 0

        cur, nxt = nxt, cur
        for i in range(len(nxt)):
            nxt[i] = 0

    img = Image.frombytes("L", (width, height), bytes(out))
    return img.convert("1")


def _write_preview(preview_path, screen="no-connection", panel=DEFAULT_PANEL):
    """Write the firmware-equivalent image side by side with the server's
    own dithered canvas for `screen`, following this project's
    side-by-side preview convention (server preview left, firmware
    reproduction right). Both images are composed directly from the
    server's hold-screen renderer, with dithering on the firmware side.
    """
    cfg = _SCREENS[screen]
    width, height = _panel_size(panel)
    server_canvas = cfg["preview_canvas_fn"]((width, height))

    server_rgb = server_canvas.convert("RGB")
    fw_rgb = firmware_equivalent_image(screen, panel).convert("RGB")

    gutter = 40
    combined = Image.new("RGB", (width * 2 + gutter, height), (200, 200, 200))
    combined.paste(server_rgb, (0, 0))
    combined.paste(fw_rgb, (width + gutter, 0))
    os.makedirs(os.path.dirname(preview_path), exist_ok=True)
    combined.save(preview_path)
    return preview_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--screen",
        choices=sorted(_SCREENS),
        default="no-connection",
        help="Which hold screen's mask to generate (default: no-connection)",
    )
    parser.add_argument(
        "--panel",
        choices=sorted(_PANELS),
        default=DEFAULT_PANEL,
        help="Panel size to cut the mask for (default: %s)" % (DEFAULT_PANEL,),
    )
    parser.add_argument(
        "--preview",
        default=None,
        help="Where to write the server-vs-firmware side-by-side preview PNG "
        "(default: the selected screen's own default preview path)",
    )
    parser.add_argument(
        "--no-preview", action="store_true", help="Skip writing the preview PNG"
    )
    parser.add_argument(
        "--setup-layout", action="store_true",
        help="Write the setup screen's run-time layout and glyph header "
        "for --panel instead of a mask",
    )
    parser.add_argument(
        "--setup-all", action="store_true",
        help="Write every Wi-Fi setup and welcome mask and the setup layout "
        "header, both panels",
    )
    args = parser.parse_args()

    if args.setup_all:
        for panel in sorted(_PANELS):
            for screen in [*SETUP_SCREENS, *WELCOME_SCREENS]:
                path = os.path.normpath(_header_path(screen, panel))
                with open(path, "w", encoding="utf-8") as f:
                    f.write(render_header_text(screen, panel))
                print("wrote %s" % (path,))
            path = os.path.normpath(setup_layout_header_path(panel))
            with open(path, "w", encoding="utf-8") as f:
                f.write(render_setup_layout_header_text(panel))
            print("wrote %s" % (path,))
        return

    if args.setup_layout:
        path = os.path.normpath(setup_layout_header_path(args.panel))
        with open(path, "w", encoding="utf-8") as f:
            f.write(render_setup_layout_header_text(args.panel))
        print("wrote %s" % (path,))
        return

    screen = args.screen
    panel = args.panel
    cfg = _SCREENS[screen]

    x, y, w, h, bits = render_mask(screen, panel)
    print("mask bbox: x=%d y=%d w=%d h=%d" % (x, y, w, h))
    if w * h > 200_000 * 8:  # a bbox producing >200KB of packed mask data
        raise SystemExit(
            "mask bbox is implausibly large (w=%d h=%d) - stopping instead of "
            "committing a bloated header; investigate the canvas composition first" % (w, h)
        )

    header_text = render_header_text(screen, panel)
    header_path = os.path.normpath(_header_path(screen, panel))
    with open(header_path, "w", encoding="utf-8") as f:
        f.write(header_text)
    header_bytes = len(header_text.encode("utf-8"))
    print("wrote %s (%d bytes)" % (header_path, header_bytes))

    if not args.no_preview:
        preview_path = args.preview or cfg["default_preview_path"]
        if panel != DEFAULT_PANEL and not args.preview:
            # Scratch output outside the repo tree, as for the updating screen.
            root, ext = os.path.splitext(os.path.basename(preview_path))
            preview_path = os.path.join(
                tempfile.gettempdir(), root + _PANELS[panel]["file_suffix"] + ext
            )
        preview_path = _write_preview(preview_path, screen, panel)
        print("wrote %s" % (preview_path,))


if __name__ == "__main__":
    main()
