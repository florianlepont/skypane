# SPDX-License-Identifier: AGPL-3.0-only
"""The Wi-Fi setup screen the firmware draws agrees with the server's.

Three checks, for both panel sizes:

- The committed headers (`firmware/main/setup_screen_mask*.h`,
  `setup_screen_layout*.h`) are byte-for-byte what
  `firmware/tools/gen_fault_screen.py` produces now. Regenerate in the CI
  container (python:3.14 with libraqm), never by hand.
- The firmware renderer (`setup_screen.c`, compiled on the host) differs
  from its own plain hold screen exactly by the run-time parts the server
  draws with `setup_screen._draw_runtime`: the two QR codes (same module
  matrices as the vendored Python encoder) and the run-time characters.
- The layout leaves the QR boxes and the run-time text free of fixed ink and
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
    mask_path = gen._header_path("setup", panel)
    with open(mask_path, encoding="utf-8") as f:
        assert f.read() == gen.render_header_text("setup", panel), (
            "regenerate with firmware/tools/gen_fault_screen.py --screen setup "
            "--panel %s in the CI container" % panel)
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
         os.path.join(FW_MAIN, "qrcodegen.c"), TEST_C, "-o", str(exe)],
        check=True,
    )
    hold, setup = tmp_path / "hold.bin", tmp_path / "setup.bin"
    subprocess.run([str(exe), "--dump", str(hold), str(setup)], check=True,
                   capture_output=True)
    return hold.read_bytes(), setup.read_bytes()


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


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_firmware_runtime_parts_match_server(tmp_path, panel):
    """Firmware setup screen = its hold screen + the server's run-time parts."""
    size = PANELS[panel]
    hold, setup = _render_firmware(tmp_path, panel)
    expected = _unpack(hold, size)
    setup_screen._draw_runtime(expected, size, SUFFIX, PASSPHRASE)
    got = _unpack(setup, size)
    assert got.tobytes() == expected.tobytes()


def _box(x, y, w, h):
    return (x, y, x + w, y + h)


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_layout_keeps_runtime_parts_clear(panel):
    """QR boxes hold no fixed ink, stay on the canvas and never cover the
    run-time characters."""
    size = PANELS[panel]
    lay = setup_screen.setup_layout(size)
    flat = setup_screen.build_setup(size, flat=True)
    qr_boxes = [_box(b.x, b.y, b.side, b.side) for b in (lay.join_qr, lay.addr_qr)]
    for box in qr_boxes:
        assert box[2] <= size[0] and box[3] <= size[1]
        assert flat.crop(box).getextrema() == (pf.IDX_BLACK, pf.IDX_BLACK)
    assert not _overlap(*qr_boxes)
    atlas = setup_screen.glyph_atlas(size)
    widest = max(g.advance for g in atlas.values())
    tallest = max(g.off_y + g.h for g in atlas.values())
    text_boxes = [
        _box(setup_screen.suffix_x(size), lay.network_y,
             widest * setup_screen.SSID_SUFFIX_LEN, tallest),
        _box(lay.margin, lay.pass_y, widest * setup_screen.PASS_LEN, tallest),
    ]
    for text in text_boxes:
        assert text[2] <= size[0] and text[3] <= size[1]
        assert not any(_overlap(text, qr) for qr in qr_boxes)
        assert flat.crop(text).getextrema() == (pf.IDX_BLACK, pf.IDX_BLACK)


def test_join_payload_fits_the_reserved_symbol():
    """The longest join payload stays at the module count the layout
    reserves, for every suffix and passphrase shape."""
    from server.label_qr import qr_matrix
    payload = setup_screen.join_payload("FFFF", "ZZZZZZZZ")
    assert len(qr_matrix(payload)) == setup_screen.JOIN_QR_MODULES
    assert len(qr_matrix(setup_screen.PORTAL_URL)) == setup_screen.ADDR_QR_MODULES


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
