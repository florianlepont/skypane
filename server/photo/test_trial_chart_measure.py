# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour of the owner-run trial tool: the six-ink chart each frame type
shows, the palette measured from photos of it, and the refusal to write
anything inside the repository.

Every image is built in the test and every output goes to `tmp_path`,
which lies outside the repository.
"""
from __future__ import annotations

import os
import pathlib

import pytest
from PIL import Image

from server import frame_window, hardware, panel_format
from server.photo import trial, trial_chart

GATE_ENV = {hardware.SECOND_ENV_VAR: "1"}
REPO = pathlib.Path(__file__).resolve().parents[2]

INKS = (panel_format.IDX_BLACK, panel_format.IDX_WHITE, panel_format.IDX_YELLOW,
        panel_format.IDX_RED, panel_format.IDX_BLUE, panel_format.IDX_GREEN)


def ee02() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.LEGACY_KEY, GATE_ENV)


def ee04() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.EVALUATION_KEY, GATE_ENV)


def ee04_custom() -> hardware.HardwareProfile:
    margins = frame_window.Margins(left=40, top=20, right=40, bottom=10)
    return frame_window.resolve_profile(ee04(), margins)


PROFILES = {"ee02": ee02, "ee04": ee04, "ee04-custom": ee04_custom}


def window_of(profile: hardware.HardwareProfile) -> hardware.VisibleWindow:
    return profile.visible_window or hardware.VisibleWindow(
        0, 0, profile.width, profile.height)


def centre(box: tuple[int, int, int, int]) -> tuple[int, int]:
    return ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)


@pytest.fixture(params=sorted(PROFILES))
def profile(request: pytest.FixtureRequest) -> hardware.HardwareProfile:
    return PROFILES[request.param]()


# -- chart --------------------------------------------------------------

def test_chart_canvas_is_a_panel_sized_p_image(profile: hardware.HardwareProfile) -> None:
    canvas = trial_chart.chart_canvas(profile)
    assert canvas.mode == "P"
    assert canvas.size == (profile.width, profile.height)
    assert len(panel_format.pack_panel(canvas)) == profile.width * profile.height // 2


def test_chart_patches_hold_the_six_inks_in_index_order(
        profile: hardware.HardwareProfile) -> None:
    canvas = trial_chart.chart_canvas(profile)
    boxes = trial_chart.chart_layout(profile).patches
    assert len(boxes) == 6
    assert [canvas.getpixel(centre(b)) for b in boxes] == list(INKS)
    centres = [centre(b) for b in boxes]
    # 3x2 grid, read left to right then top to bottom.
    assert centres[0][1] == centres[1][1] == centres[2][1]
    assert centres[3][1] == centres[4][1] == centres[5][1]
    assert centres[0][1] < centres[3][1]
    assert centres[0][0] < centres[1][0] < centres[2][0]
    assert [c[0] for c in centres[:3]] == [c[0] for c in centres[3:]]


def test_chart_patches_are_solid_in_their_central_half(
        profile: hardware.HardwareProfile) -> None:
    canvas = trial_chart.chart_canvas(profile)
    for ink, (x0, y0, x1, y1) in zip(INKS, trial_chart.chart_layout(profile).patches):
        w, h = x1 - x0, y1 - y0
        inner = canvas.crop((x0 + w // 4, y0 + h // 4, x1 - w // 4, y1 - h // 4))
        assert inner.getcolors() == [(inner.width * inner.height, ink)]


def _gap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> int:
    dx = max(b[0] - a[2], a[0] - b[2])
    dy = max(b[1] - a[3], a[1] - b[3])
    return max(dx, dy)


def test_chart_patches_lie_inside_the_window_with_white_gutters(
        profile: hardware.HardwareProfile) -> None:
    canvas = trial_chart.chart_canvas(profile)
    layout = trial_chart.chart_layout(profile)
    win = window_of(profile)
    boxes = [*layout.patches, layout.checker_bw, layout.checker_blue]
    for box in boxes:
        assert win.x < box[0] < box[2] < win.x + win.width
        assert win.y < box[1] < box[3] < win.y + win.height
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert _gap(a, b) >= 40
    # The gutter between two neighbouring patches is white.
    first, second = layout.patches[0], layout.patches[1]
    mid = ((first[2] + second[0]) // 2, centre(first)[1])
    assert canvas.getpixel(mid) == panel_format.IDX_WHITE


@pytest.mark.parametrize("which, dark", [("checker_bw", panel_format.IDX_BLACK),
                                         ("checker_blue", panel_format.IDX_BLUE)])
def test_chart_checkerboards_alternate_pixel_by_pixel(
        profile: hardware.HardwareProfile, which: str, dark: int) -> None:
    canvas = trial_chart.chart_canvas(profile)
    layout = trial_chart.chart_layout(profile)
    box = getattr(layout, which)
    patch_w = layout.patches[0][2] - layout.patches[0][0]
    patch_h = layout.patches[0][3] - layout.patches[0][1]
    assert (box[2] - box[0]) * (box[3] - box[1]) < patch_w * patch_h
    cx, cy = centre(box)
    for dx in range(4):
        for dy in range(4):
            x, y = cx + dx, cy + dy
            expected = dark if (x - box[0] + y - box[1]) % 2 == 0 else panel_format.IDX_WHITE
            assert canvas.getpixel((x, y)) == expected


def test_chart_window_has_a_red_border(profile: hardware.HardwareProfile) -> None:
    canvas = trial_chart.chart_canvas(profile)
    win = window_of(profile)
    right, bottom = win.x + win.width - 1, win.y + win.height - 1
    for x in range(win.x, right + 1, 7):
        assert canvas.getpixel((x, win.y)) == panel_format.IDX_RED
        assert canvas.getpixel((x, bottom)) == panel_format.IDX_RED
    for y in range(win.y, bottom + 1, 7):
        assert canvas.getpixel((win.x, y)) == panel_format.IDX_RED
        assert canvas.getpixel((right, y)) == panel_format.IDX_RED
    for corner in ((win.x, win.y), (right, bottom)):
        assert canvas.getpixel(corner) == panel_format.IDX_RED


def test_chart_has_rulers_every_five_pixels_inside_the_border(
        profile: hardware.HardwareProfile) -> None:
    canvas = trial_chart.chart_canvas(profile)
    win = window_of(profile)
    right, bottom = win.x + win.width - 1, win.y + win.height - 1
    blue, white = panel_format.IDX_BLUE, panel_format.IDX_WHITE
    # Away from the corners, where the other edge's ticks begin.
    clear = trial_chart.LONG_TICK + 2
    for k in range(clear, win.width - clear):
        want = blue if k % 5 == 0 else white
        assert canvas.getpixel((win.x + k, win.y + 1)) == want
        assert canvas.getpixel((win.x + k, bottom - 1)) == want
    for k in range(clear, win.height - clear):
        want = blue if k % 5 == 0 else white
        assert canvas.getpixel((win.x + 1, win.y + k)) == want
        assert canvas.getpixel((right - 1, win.y + k)) == want
    # Every 25th tick is longer than the others.
    depth = trial_chart.SHORT_TICK + 1
    assert canvas.getpixel((win.x + 25, win.y + depth)) == blue
    assert canvas.getpixel((win.x + 30, win.y + depth)) == white


def test_chart_outside_the_window_is_white() -> None:
    profile = ee04()
    canvas = trial_chart.chart_canvas(profile)
    win = window_of(profile)
    assert win.x > 0
    for point in ((0, 0), (win.x - 1, win.y + 50), (profile.width - 1, profile.height - 1)):
        assert canvas.getpixel(point) == panel_format.IDX_WHITE


def test_chart_patches_carry_their_index_digit_in_a_contrasting_ink(
        profile: hardware.HardwareProfile) -> None:
    canvas = trial_chart.chart_canvas(profile)
    for ink, (x0, y0, x1, y1) in zip(INKS, trial_chart.chart_layout(profile).patches):
        corner = canvas.crop((x0, y0, x0 + (x1 - x0) // 4, y0 + (y1 - y0) // 4))
        colours = {c for _, c in corner.getcolors() or []}
        assert ink in colours
        assert len(colours) == 2, (ink, colours)


# -- CLI and output guard -------------------------------------------------

@pytest.mark.parametrize("key, size", [(hardware.LEGACY_KEY, 960_000),
                                       (hardware.EVALUATION_KEY, 192_000)])
def test_chart_command_writes_bin_and_preview(
        tmp_path: pathlib.Path, key: str, size: int) -> None:
    out = tmp_path / "chart"
    assert trial.main(["chart", "--profile", key, "--out", str(out)]) == 0
    assert (out / f"chart-{key}.bin").stat().st_size == size
    with Image.open(out / f"chart-{key}.png") as preview:
        assert preview.format == "PNG"
        profile = hardware.get_profile(key, GATE_ENV)
        assert preview.size == (profile.width, profile.height)


def test_chart_command_applies_margins(tmp_path: pathlib.Path) -> None:
    key = hardware.EVALUATION_KEY
    assert trial.main(["chart", "--profile", key, "--margins", "40,20,40,10",
                       "--out", str(tmp_path)]) == 0
    expected = panel_format.pack_panel(trial_chart.chart_canvas(ee04_custom()))
    assert (tmp_path / f"chart-{key}.bin").read_bytes() == expected


def test_chart_command_refuses_margins_on_a_whole_panel_type(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert trial.main(["chart", "--profile", hardware.LEGACY_KEY, "--margins", "1,1,1,1",
                       "--out", str(tmp_path / "x")]) == 2
    assert not (tmp_path / "x").exists()
    assert "margins" in capsys.readouterr().err


def test_chart_command_refuses_an_unknown_profile(tmp_path: pathlib.Path) -> None:
    assert trial.main(["chart", "--profile", "nope", "--out", str(tmp_path / "x")]) == 2
    assert not (tmp_path / "x").exists()


@pytest.mark.parametrize("inside", [".", "x", "server/photo/out", ".planning/trial"])
def test_out_dir_inside_the_repository_is_refused(
        inside: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(REPO)
    target = REPO / inside
    existed = target.exists()
    code = trial.main(["chart", "--profile", hardware.LEGACY_KEY, "--out", inside])
    assert code == 2
    assert "refus" in capsys.readouterr().err
    assert target.exists() == existed
    assert not list(REPO.glob("**/chart-*.bin"))


def test_out_dir_through_a_symlink_into_the_repository_is_refused(
        tmp_path: pathlib.Path) -> None:
    link = tmp_path / "link"
    os.symlink(REPO, link)
    assert trial.main(["chart", "--profile", hardware.LEGACY_KEY,
                       "--out", str(link / "trial-out")]) == 2
    assert not (REPO / "trial-out").exists()


def test_out_dir_outside_the_repository_is_accepted(tmp_path: pathlib.Path) -> None:
    assert trial.checked_out_dir(str(tmp_path / "a" / "b")) == (tmp_path / "a" / "b").resolve()
    with pytest.raises(trial.OutDirRefused):
        trial.checked_out_dir(str(REPO))
    with pytest.raises(trial.OutDirRefused):
        trial.checked_out_dir(str(REPO / "deep" / "er"))
