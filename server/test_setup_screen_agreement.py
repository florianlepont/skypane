# SPDX-License-Identifier: AGPL-3.0-only
"""The Wi-Fi setup screen the firmware draws agrees with the server's.

Three checks, for both panel sizes:

- The committed headers (`firmware/main/setup_*_mask*.h`,
  `setup_screen_layout*.h`) are byte-for-byte what
  `firmware/tools/gen_fault_screen.py --setup-all` produces now. Regenerate
  in the CI container (python:3.14 with libraqm), never by hand.
- The firmware renderer (`setup_screen.c`, compiled on the host) draws,
  over its own dithered field, exactly what the server composes: the fixed
  parts in each language, the solid red screen of a refused password, the join QR
  code (same module matrix as the vendored Python encoder), the run-time
  characters, and the fit into a visible window.
- The layout leaves the QR box and the run-time text free of fixed ink and
  inside the canvas.
"""
import importlib.util
import os
import shutil
import subprocess

import pytest
from PIL import Image

from server import panel_format as pf
from server.plane.render.giant import setup_screen

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
FW_MAIN = os.path.join(REPO_ROOT, "firmware", "main")
GEN_SCRIPT_PATH = os.path.join(REPO_ROOT, "firmware", "tools", "gen_fault_screen.py")
TEST_C = os.path.join(REPO_ROOT, "firmware", "tests", "test_setup_screen.c")

PANELS = {"1200x1600": (1200, 1600), "800x480": (800, 480)}
SUFFIX = "A1B2"
PASSPHRASE = "KXR7M2QP"


def _load_gen():
    spec = importlib.util.spec_from_file_location("gen_fault_screen", GEN_SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_setup_headers_match_generator_output(panel):
    """Mask and layout headers are what the generator writes now."""
    gen = _load_gen()
    for screen in gen.SETUP_SCREENS:
        with open(gen._header_path(screen, panel), encoding="utf-8") as f:
            assert f.read() == gen.render_header_text(screen, panel), (
                "regenerate with firmware/tools/gen_fault_screen.py --setup-all "
                "in the CI container (%s, %s)" % (screen, panel))
    with open(gen.setup_layout_header_path(panel), encoding="utf-8") as f:
        assert f.read() == gen.render_setup_layout_header_text(panel), (
            "regenerate with firmware/tools/gen_fault_screen.py --setup-layout "
            "--panel %s in the CI container" % panel)


def _render_firmware(tmp_path, panel):
    cc = shutil.which("cc") or shutil.which("gcc")
    assert cc, "a host C compiler is required for the setup screen cross-check"
    exe = tmp_path / ("tss_" + panel)
    defines = ["-DCONFIG_FP_PANEL_7IN3E=1"] if panel == "800x480" else []
    subprocess.run(
        [cc, "-Wall", "-Wextra", "-Werror", "-std=c11", *defines,
         os.path.join(FW_MAIN, "setup_screen.c"), os.path.join(FW_MAIN, "hold_screen.c"),
         os.path.join(FW_MAIN, "qrcodegen.c"), os.path.join(FW_MAIN, "setup_masks.c"),
         os.path.join(FW_MAIN, "setup_window.c"), TEST_C, "-o", str(exe)],
        check=True,
    )
    out = tmp_path / ("dump_" + panel)
    out.mkdir()
    subprocess.run([str(exe), "--dump", str(out)], check=True, capture_output=True)
    return {p.stem: p.read_bytes() for p in out.iterdir()}


def _unpack(packed, size):
    w, h = size
    canvas = Image.new("P", size, pf.IDX_BLACK)
    px = canvas.load()
    for y in range(h):
        row = packed[y * (w // 2):(y + 1) * (w // 2)]
        for i, b in enumerate(row):
            px[2 * i, y] = b >> 4
            px[2 * i + 1, y] = b & 0x0F
    return canvas


def _expected(field, size, lang, failed, window=None, first=False):
    # A refused screen is solid red; the others sit on the firmware's own
    # dithered field.
    canvas = pf.new_canvas(pf.IDX_RED, size) if failed else _unpack(field, size)
    setup_screen.compose_fixed(canvas, size, lang, failed, first)
    setup_screen._draw_runtime(canvas, size, SUFFIX, PASSPHRASE)
    return setup_screen.fit_window(canvas, window) if window else canvas


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_firmware_screens_match_server(tmp_path, panel):
    """Every firmware setup screen = its dithered field + what the server
    composes on it, in both languages, plain and refused, and fitted into
    the type's default window."""
    size = PANELS[panel]
    dumps = _render_firmware(tmp_path, panel)
    for lang in setup_screen.LANGS:
        for failed in (False, True):
            name = lang + ("-failed" if failed else "")
            got = _unpack(dumps[name], size)
            assert got.tobytes() == _expected(dumps["field"], size, lang, failed).tobytes(), name
    for lang in setup_screen.LANGS:
        got = _unpack(dumps[lang + "-first"], size)
        want = _expected(dumps["field"], size, lang, False, first=True)
        assert got.tobytes() == want.tobytes(), lang + "-first"
    window = _load_gen().default_window(panel)
    got = _unpack(dumps["fr-failed-window"], size)
    assert got.tobytes() == _expected(dumps["field"], size, "fr", True, window).tobytes()


def _box(x, y, w, h):
    return (x, y, x + w, y + h)


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_layout_keeps_runtime_parts_clear(panel):
    """The QR box holds no fixed ink, stays on the canvas and never covers
    the run-time characters; the two values do not touch each other."""
    size = PANELS[panel]
    lay = setup_screen.setup_layout(size)
    for lang in setup_screen.LANGS:
        for failed in (False, True):
            _check_clear(size, lay, lang, failed)


def _check_clear(size, lay, lang, failed):
    flat = setup_screen.build_setup(size, flat=True, lang=lang, failed=failed)
    b = lay.join_qr
    qr = _box(b.x, b.y, b.side, b.side)
    field = pf.IDX_RED if failed else pf.IDX_BLACK
    assert qr[2] <= size[0] and qr[3] <= size[1]
    assert flat.crop(qr).getextrema() == (field, field)
    atlas = setup_screen.glyph_atlas(size)
    tallest = max(g.off_y + g.h for g in atlas.values())

    def widest(chars):
        return max(atlas[c].advance for c in chars)

    suffix = _box(setup_screen.suffix_x(size), lay.values[0][1],
                  widest(setup_screen.SSID_SUFFIX_CHARS) * setup_screen.SSID_SUFFIX_LEN,
                  tallest)
    pass_w = widest(setup_screen.PASS_CHARS) * setup_screen.PASS_LEN
    pass_left = lay.values[1][0] - (pass_w // 2 if lay.centred else 0)
    password = _box(pass_left, lay.values[1][1], pass_w, tallest)
    assert not _overlap(suffix, password)
    for text in (suffix, password):
        assert text[2] <= size[0] and text[3] <= size[1]
        assert not _overlap(text, qr)
        assert flat.crop(text).getextrema() == (field, field)


def test_join_payload_fits_the_reserved_symbol():
    """The longest join payload stays at the module count the layout
    reserves, for every suffix and passphrase shape."""
    from server.label_qr import qr_matrix
    payload = setup_screen.join_payload("FFFF", "ZZZZZZZZ")
    assert len(qr_matrix(payload)) == setup_screen.JOIN_QR_MODULES


def test_vendored_qrcodegen_is_byte_for_byte_upstream():
    """firmware/main/qrcodegen.[ch] are upstream v1.8.0 unchanged
    (firmware/VENDOR.md)."""
    import hashlib
    expected = {
        "qrcodegen.c": "300eff07ee25baaa7578f20284411638154716379437391e7e689c0e6ce81403",
        "qrcodegen.h": "e82df4bff37d18b5863b9e7486fe6bda1b6cda8c3b9ecebfec473907265cb589",
    }
    for name, digest in expected.items():
        with open(os.path.join(FW_MAIN, name), "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() == digest, name
