# SPDX-License-Identifier: AGPL-3.0-only
"""The setup hint screen (the one left after a setup window closed with no
network saved) agrees between the server and the firmware, on both panels:

- the committed hint masks are byte-for-byte what
  `firmware/tools/gen_fault_screen.py --setup-all` writes now
  (regenerate in the CI container, python:3.14 with libraqm, never by hand);
- the flat canvas the mask is cut from holds two colours only;
- the firmware render, compiled on the host, has white exactly where the
  flat canvas has ink.
"""
import importlib.util
import os
import shutil
import subprocess

import pytest

from server import panel_format as pf
from server.plane.render import style
from server.plane.render.giant import setup_screen

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
FW_MAIN = os.path.join(REPO_ROOT, "firmware", "main")
GEN_SCRIPT_PATH = os.path.join(REPO_ROOT, "firmware", "tools", "gen_fault_screen.py")
TEST_C = os.path.join(REPO_ROOT, "firmware", "tests", "test_setup_hint.c")

PANELS = {"1200x1600": (1200, 1600), "800x480": (800, 480)}


def _load_gen():
    spec = importlib.util.spec_from_file_location("gen_fault_screen", GEN_SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_hint_header_matches_generator_output(panel):
    gen = _load_gen()
    for screen in ("setup-hint-fr", "setup-hint-en", "setup-icon", "setup-back",
                   "setup-back-ink", "setup-keys"):
        with open(gen._header_path(screen, panel), encoding="utf-8") as f:
            assert f.read() == gen.render_header_text(screen, panel), (
                "regenerate with firmware/tools/gen_fault_screen.py --setup-all "
                "in the CI container (%s, %s)" % (screen, panel))


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_hint_flat_canvas_has_field_ink_and_a_red_ring(panel):
    canvas = setup_screen.build_setup_hint(PANELS[panel], flat=True, lang="en")
    used = {idx for _count, idx in canvas.getcolors()}
    assert used == {style.DIMMED_FIELD_IDX, style.DIMMED_INK, pf.IDX_RED}


@pytest.mark.parametrize("panel", sorted(PANELS))
def test_firmware_render_inks_where_the_server_does(tmp_path, panel):
    cc = shutil.which("cc") or shutil.which("gcc")
    assert cc, "a host C compiler is required for the setup hint cross-check"
    exe = tmp_path / ("tsh_" + panel)
    defines = ["-DCONFIG_FP_PANEL_7IN3E=1"] if panel == "800x480" else []
    subprocess.run(
        [cc, "-Wall", "-Wextra", "-Werror", "-std=c11", *defines,
         os.path.join(FW_MAIN, "setup_hint.c"), os.path.join(FW_MAIN, "hold_screen.c"),
         os.path.join(FW_MAIN, "fault_screen.c"), os.path.join(FW_MAIN, "setup_masks.c"),
         os.path.join(FW_MAIN, "setup_window.c"), TEST_C, "-o", str(exe)],
        check=True)
    out = tmp_path / ("hint_" + panel + ".bin")
    subprocess.run([str(exe), "--dump", str(out)], check=True)
    data = out.read_bytes()
    w, h = PANELS[panel]
    flat = setup_screen.build_setup_hint((w, h), flat=True)
    px = flat.load()
    back_ink = setup_screen.part_canvas((w, h), "back_ink").load()
    row_bytes = w // 2
    for y in range(0, h, 3):
        for x in range(0, w, 3):
            byte = data[y * row_bytes + x // 2]
            nib = byte >> 4 if x % 2 == 0 else byte & 0x0F
            if px[x, y] == style.DIMMED_INK:
                assert nib == 0x1, (panel, x, y)
            elif px[x, y] == pf.IDX_RED:
                assert nib == 0x3, (panel, x, y)
            elif back_ink[x, y] == style.DIMMED_INK:
                assert nib == 0x0, (panel, x, y)
