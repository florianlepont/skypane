# SPDX-License-Identifier: AGPL-3.0-only
"""The welcome screen (drawn by a frame prepared for the getting-started
wizard) agrees between the server and the firmware, on both panels:

- the committed welcome masks are byte-for-byte what
  `firmware/tools/gen_fault_screen.py --setup-all` writes now
  (regenerate in the CI container, python:3.14 with libraqm, never by hand);
- the flat screen holds the field, its white ink, the back's black, a
  yellow switch and a red ring, and no QR code;
- the firmware render, compiled on the host, has every colour exactly where
  the flat screen has it.
"""
import importlib.util
import os
import shutil
import subprocess

import pytest

from server import panel_format as pf
from server.plane.render import style
from server.plane.render.giant import setup_screen, welcome_screen

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
FW_MAIN = os.path.join(REPO_ROOT, "firmware", "main")
GEN_SCRIPT_PATH = os.path.join(REPO_ROOT, "firmware", "tools", "gen_fault_screen.py")
TEST_C = os.path.join(REPO_ROOT, "firmware", "tests", "test_welcome_screen.c")

PANELS = {"1200x1600": (1200, 1600), "800x480": (800, 480)}
# Panel nibble of each part's ink, stamped in welcome_screen.STAMP_ORDER.
PART_NIBBLES = {"back_ink": 0x0, "frame_ink": 0x0, "switch": 0x2, "ring": 0x3}


def _load_gen():
    spec = importlib.util.spec_from_file_location("gen_fault_screen", GEN_SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_welcome_headers_match_generator_output(panel):
    gen = _load_gen()
    for part in welcome_screen.PARTS:
        screen = "welcome-" + part
        with open(gen._header_path(screen, panel), encoding="utf-8") as f:
            assert f.read() == gen.render_header_text(screen, panel), (
                "regenerate with firmware/tools/gen_fault_screen.py --setup-all "
                "in the CI container (%s, %s)" % (screen, panel))


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_the_firmware_moves_and_frames_the_back_where_the_server_does(panel):
    size = PANELS[panel]
    with open(os.path.join(FW_MAIN, "welcome_screen.c"), encoding="utf-8") as f:
        source = f.read()
    dx, dy = welcome_screen.back_shift(size)
    block = source.split("#else")[0 if panel == "800x480" else 1]
    assert ("#define WELCOME_BACK_DX %s" % (dx if dx >= 0 else "(%d)" % dx)) in block
    assert "#define WELCOME_BACK_DY %d" % dy in block
    (x0, y0, x1, y1), (mat, edge, frame) = welcome_screen.frame_spec(size)
    for name, value in (("BODY_X0", x0), ("BODY_Y0", y0), ("BODY_X1", x1), ("BODY_Y1", y1),
                        ("MAT", mat), ("EDGE", edge), ("FRAME", frame)):
        assert "#define WELCOME_%s %d\n" % (name, value) in block, name


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_welcome_flat_screen_colours(panel):
    canvas = welcome_screen.build_welcome(PANELS[panel], flat=True)
    used = {idx for _count, idx in canvas.getcolors()}
    assert used == {style.DIMMED_FIELD_IDX, style.DIMMED_INK, pf.IDX_YELLOW, pf.IDX_RED}
    # The ring sits round the switch, inside the back's picture.
    left, top, right, bottom = welcome_screen.switch_box(PANELS[panel])
    x, y = welcome_screen.back_origin(PANELS[panel])
    pic_w, pic_h = setup_screen.casing_size(PANELS[panel])
    assert x <= left < right < x + pic_w and y <= top < bottom < y + pic_h
    assert canvas.getpixel(((left + right) // 2, (top + bottom) // 2)) == pf.IDX_YELLOW


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_firmware_render_matches_the_server(tmp_path, panel):
    cc = shutil.which("cc") or shutil.which("gcc")
    assert cc, "a host C compiler is required for the welcome screen cross-check"
    exe = tmp_path / ("tws_" + panel)
    defines = ["-DCONFIG_FP_PANEL_7IN3E=1"] if panel == "800x480" else []
    sources = ["welcome_screen.c", "hold_screen.c", "fault_screen.c", "setup_masks.c",
               "setup_window.c", "setup_hint.c"]
    subprocess.run(
        [cc, "-Wall", "-Wextra", "-Werror", "-std=c11", *defines,
         *[os.path.join(FW_MAIN, s) for s in sources], TEST_C, "-o", str(exe)],
        check=True)
    out = tmp_path / ("welcome_" + panel + ".bin")
    subprocess.run([str(exe), "--dump", str(out)], check=True)
    data = out.read_bytes()
    w, h = PANELS[panel]
    want = {}
    for part in welcome_screen.STAMP_ORDER:
        canvas = welcome_screen.part_canvas((w, h), part)
        box = canvas.point(lambda v: 255 if v == style.DIMMED_INK else 0, mode="L").getbbox()
        px = canvas.load()
        for y in range(box[1], box[3]):
            for x in range(box[0], box[2]):
                if px[x, y] == style.DIMMED_INK:
                    want[(x, y)] = PART_NIBBLES.get(part, 0x1)
    assert len(want) > 10000
    row_bytes = w // 2
    for (x, y), nibble in want.items():
        byte = data[y * row_bytes + x // 2]
        got = byte >> 4 if x % 2 == 0 else byte & 0x0F
        assert got == nibble, (panel, x, y)
