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


# -- measure --------------------------------------------------------------

# Patch truth in IDX order (sRGB), the white observed under the cast, and a
# small synthetic "photo" with six 80x80 patches on a grey background.
TRUTH = ((30, 28, 40), (255, 255, 255), (220, 200, 60),
         (170, 40, 40), (50, 90, 160), (50, 110, 70))
WHITE_SEEN = (200, 196, 186)
PHOTO_SIZE = (420, 300)
BOXES = tuple((20 + (i % 3) * 130, 20 + (i // 3) * 120,
               100 + (i % 3) * 130, 100 + (i // 3) * 120) for i in range(6))
CHECKER_BOX = (20, 250, 100, 290)


def to_linear(v: float) -> float:
    c = v / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def to_srgb(lin: float) -> float:
    lin = min(max(lin, 0.0), 1.0)
    c = lin * 12.92 if lin <= 0.0031308 else 1.055 * lin ** (1 / 2.4) - 0.055
    return c * 255


def seen(colour: tuple[int, int, int]) -> tuple[float, float, float]:
    """The colour the camera records under the grey cast."""
    r, g, b = (to_srgb(to_linear(c) * to_linear(w)) for c, w in zip(colour, WHITE_SEEN))
    return (r, g, b)


def synthetic_photo(seed: int, colours: tuple[tuple[int, int, int], ...] = TRUTH,
                    checker: float | None = None,
                    glare: tuple[int, int, int, int] | None = None) -> Image.Image:
    import random

    rng = random.Random(seed)
    fills: list[tuple[tuple[int, int, int, int], tuple[float, float, float]]] = [
        (box, seen(c)) for box, c in zip(BOXES, colours)]
    if checker is not None:
        fills.append((CHECKER_BOX, (checker, checker, checker)))
    if glare is not None:
        fills.append((glare, (255.0, 255.0, 255.0)))
    w, h = PHOTO_SIZE
    raw = bytearray()
    for y in range(h):
        for x in range(w):
            colour: tuple[float, ...] = (128.0, 128.0, 128.0)
            for (x0, y0, x1, y1), fill in fills:
                if x0 <= x < x1 and y0 <= y < y1:
                    colour = fill
            raw.extend(min(255, max(0, round(c + rng.uniform(-3, 3)))) for c in colour)
    return Image.frombytes("RGB", PHOTO_SIZE, bytes(raw))


def test_measure_white_is_exact_and_inks_recover_the_truth() -> None:
    from server.photo import trial_measure

    result = trial_measure.measure([synthetic_photo(1)], BOXES)
    assert len(result.rgb) == 18
    assert result.rgb[3:6] == (255, 255, 255)
    for i, truth in enumerate(TRUTH):
        got = result.rgb[3 * i:3 * i + 3]
        assert all(abs(g - t) <= 4 for g, t in zip(got, truth)), (i, got, truth)
    assert [s.index for s in result.box_stats] == list(range(6))
    assert all(s.stddev < 8 for s in result.box_stats)
    assert result.checker is None


def test_measure_takes_the_per_channel_median_of_three_shots() -> None:
    from server.photo import trial_measure

    odd = list(TRUTH)
    odd[3] = (240, 120, 120)
    shots = [synthetic_photo(1), synthetic_photo(2), synthetic_photo(3, tuple(odd))]
    result = trial_measure.measure(shots, BOXES)
    assert all(abs(g - t) <= 4 for g, t in zip(result.rgb[9:12], TRUTH[3]))


def test_measure_refuses_a_box_with_glare() -> None:
    from server.photo import trial_measure

    x0, y0, x1, y1 = BOXES[2]
    stripe = (x0 + 30, y0, x0 + 38, y1)
    with pytest.raises(trial_measure.GlareRejected) as caught:
        trial_measure.measure([synthetic_photo(1, glare=stripe)], BOXES)
    assert caught.value.rejected == (2,)
    assert caught.value.box_stats[2].stddev > 8
    assert "2" in str(caught.value)


def test_measure_reports_the_checkerboard_linearity_check() -> None:
    from server.photo import trial_measure

    # A linear camera blurs the 1-px checkerboard to the linear-light mean.
    black, white = seen(TRUTH[0]), seen(TRUTH[1])
    lin_mean = sum((to_linear(b) + to_linear(w)) / 2 for b, w in zip(black, white)) / 3
    linear = trial_measure.measure([synthetic_photo(1, checker=to_srgb(lin_mean))],
                                   BOXES, CHECKER_BOX)
    assert linear.checker is not None
    measured, expected, difference = linear.checker
    assert abs(difference) < 0.01
    assert abs(measured - expected - difference) < 1e-9
    assert 0.4 < expected < 0.6
    # A camera that averaged in sRGB values instead shows a large gap.
    srgb_mean = sum((b + w) / 2 for b, w in zip(black, white)) / 3
    curved = trial_measure.measure([synthetic_photo(1, checker=srgb_mean)], BOXES, CHECKER_BOX)
    assert curved.checker is not None
    assert curved.checker[2] < -0.1


@pytest.mark.parametrize("photos, boxes", [
    (0, BOXES), (4, BOXES), (1, BOXES[:5]), (1, (*BOXES[:5], (400, 280, 500, 320))),
    (1, (*BOXES[:5], (50, 50, 52, 52))),
])
def test_measure_refuses_bad_input(photos: int, boxes: tuple[tuple[int, ...], ...]) -> None:
    from server.photo import trial_measure

    shot = synthetic_photo(1)
    with pytest.raises(ValueError):
        trial_measure.measure([shot] * photos, boxes)  # type: ignore[arg-type]


def _write_inputs(tmp_path: pathlib.Path, glare: bool = False) -> list[str]:
    import json

    photo = tmp_path / "in" / "shot.png"
    photo.parent.mkdir()
    stripe = (BOXES[4][0] + 30, BOXES[4][1], BOXES[4][0] + 38, BOXES[4][3])
    synthetic_photo(1, glare=stripe if glare else None).save(photo)
    boxes = tmp_path / "in" / "boxes.json"
    boxes.write_text(json.dumps({"patches": [list(b) for b in BOXES],
                                 "checker_bw": list(CHECKER_BOX)}))
    return ["measure", "--photo", str(photo), "--photo", str(photo),
            "--boxes", str(boxes)]


def test_measure_command_prints_and_writes_the_palette(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    import json

    out = tmp_path / "out"
    assert trial.main([*_write_inputs(tmp_path), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    saved = json.loads((out / "palette.json").read_text())
    assert len(saved["rgb"]) == 18
    assert saved["rgb"][3:6] == [255, 255, 255]
    assert ", ".join(str(v) for v in saved["rgb"]) in printed
    assert "checker" in printed
    with Image.open(out / "swatch.png") as swatch:
        assert swatch.mode == "RGB"
        assert swatch.getpixel((swatch.width // 12, 2)) == tuple(saved["rgb"][0:3])


def test_measure_command_refuses_glare_and_writes_nothing(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    assert trial.main([*_write_inputs(tmp_path, glare=True), "--out", str(out)]) == 1
    assert "4" in capsys.readouterr().err
    assert not out.exists()


def test_measure_command_refuses_an_in_repo_out_dir(tmp_path: pathlib.Path) -> None:
    assert trial.main([*_write_inputs(tmp_path), "--out", str(REPO / "measured")]) == 2
    assert not (REPO / "measured").exists()


def test_measure_command_refuses_a_non_photo(tmp_path: pathlib.Path) -> None:
    args = _write_inputs(tmp_path)
    bad = tmp_path / "in" / "shot.png"
    bad.write_bytes(b"not an image")
    assert trial.main([*args, "--out", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out").exists()
