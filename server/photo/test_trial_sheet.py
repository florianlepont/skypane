# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour of the trial's comparison sheets, full-frame renders and bench.

Every photo is drawn in the test and written as a JPEG under `tmp_path`;
every output goes to `tmp_path`, which lies outside the repository.
"""
from __future__ import annotations

import json
import os
import pathlib

import pytest
from PIL import Image

from server import hardware, panel_format
from server.photo import palette, tone, trial, trial_sheet
import photo_synthetic

GATE_ENV = {hardware.SECOND_ENV_VAR: "1"}
REPO = pathlib.Path(__file__).resolve().parents[2]

BASE = {
    "palette": "nominal", "gamma": 1.0, "s_curve": 0.15, "saturation": 1.15,
    "skin_saturation": 1.0, "sharpen": False, "kernel": palette.KERNEL_FLOYD_STEINBERG,
}


def ee02() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.LEGACY_KEY, GATE_ENV)


def ee04() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.EVALUATION_KEY, GATE_ENV)


def params(**changes: object) -> tone.RenderParams:
    values = {**BASE, **changes, "palette": palette.NOMINAL_RGB}
    return tone.RenderParams(**values)  # type: ignore[arg-type]


FOUR = [
    params(),
    params(kernel=palette.KERNEL_BAYER8),
    params(saturation=1.6, s_curve=0.4),
    params(gamma=1.4, sharpen=True),
]


def window_of(profile: hardware.HardwareProfile) -> hardware.VisibleWindow:
    return profile.visible_window or hardware.VisibleWindow(0, 0, profile.width, profile.height)


def photo() -> Image.Image:
    return photo_synthetic.test_card((1600, 1200))


def write_photo(tmp_path: pathlib.Path, name: str = "card.jpg") -> pathlib.Path:
    path = tmp_path / name
    photo().save(path, "JPEG", quality=90)
    return path


def white_column(sheet: Image.Image, x: int, y0: int, y1: int) -> bool:
    return all(sheet.getpixel((x, y)) == panel_format.IDX_WHITE for y in range(y0, y1))


def white_row(sheet: Image.Image, y: int, x0: int, x1: int) -> bool:
    return all(sheet.getpixel((x, y)) == panel_format.IDX_WHITE for x in range(x0, x1))


# -- layout ---------------------------------------------------------------

def test_ee02_sheet_has_four_distinct_quadrants() -> None:
    profile = ee02()
    sheet = trial_sheet.contact_sheet(photo(), profile, FOUR)
    assert sheet.mode == "P"
    assert sheet.size == (1200, 1600)
    cells = trial_sheet.cell_windows(profile, len(FOUR))
    assert len(cells) == 4
    crops = [sheet.crop((c.x, c.y, c.x + c.width, c.y + c.height)).tobytes() for c in cells]
    assert len(set(crops)) == 4
    assert max(sheet.tobytes()) <= 5


def test_ee04_sheet_has_two_halves() -> None:
    profile = ee04()
    sheet = trial_sheet.contact_sheet(photo(), profile, FOUR[:2])
    assert sheet.size == (800, 480)
    cells = trial_sheet.cell_windows(profile, 2)
    assert len(cells) == 2
    assert cells[0].y == cells[1].y and cells[0].x < cells[1].x
    window = window_of(profile)
    for cell in cells:
        assert window.x <= cell.x and cell.x + cell.width <= window.x + window.width
        assert window.y <= cell.y and cell.y + cell.height <= window.y + window.height
    crops = [sheet.crop((c.x, c.y, c.x + c.width, c.y + c.height)).tobytes() for c in cells]
    assert crops[0] != crops[1]


def test_too_many_variants_is_refused() -> None:
    with pytest.raises(ValueError):
        trial_sheet.contact_sheet(photo(), ee04(), FOUR[:3])
    with pytest.raises(ValueError):
        trial_sheet.contact_sheet(photo(), ee02(), FOUR + [params()])


def test_fewer_variants_leave_cells_white() -> None:
    profile = ee02()
    sheet = trial_sheet.contact_sheet(photo(), profile, FOUR[:1])
    cells = trial_sheet.cell_windows(profile, 1)
    last = cells[-1]
    crop = sheet.crop((last.x, last.y, last.x + last.width, last.y + last.height))
    assert set(crop.tobytes()) == {panel_format.IDX_WHITE}


@pytest.mark.parametrize("factory, count", [(ee02, 4), (ee04, 2)])
def test_gutters_are_white_and_at_least_8_px(
        factory: object, count: int) -> None:
    profile = factory()  # type: ignore[operator]
    sheet = trial_sheet.contact_sheet(photo(), profile, FOUR[:count])
    cells = trial_sheet.cell_windows(profile, count)
    left, right = cells[0], cells[1]
    gap = right.x - (left.x + left.width)
    assert gap >= 8
    for x in range(left.x + left.width, right.x):
        assert white_column(sheet, x, left.y, left.y + left.height)
    if count == 4:
        below = cells[2]
        assert below.y - (left.y + left.height) >= 8
        for y in range(left.y + left.height, below.y):
            assert white_row(sheet, y, left.x, left.x + left.width)


def test_each_cell_shows_the_same_crop() -> None:
    # Same params in every cell: the same crop gives the same pixels.
    profile = ee02()
    sheet = trial_sheet.contact_sheet(photo(), profile, [params()] * 4)
    cells = trial_sheet.cell_windows(profile, 4)
    label = trial_sheet.LABEL_BOX
    crops = [sheet.crop((c.x, c.y + label, c.x + c.width, c.y + c.height)).tobytes()
             for c in cells]
    assert len(set(crops)) == 1


def test_cells_carry_letter_labels_on_a_backing_square() -> None:
    profile = ee02()
    sheet = trial_sheet.contact_sheet(photo(), profile, FOUR)
    cells = trial_sheet.cell_windows(profile, 4)
    labels = []
    for cell in cells:
        box = sheet.crop((cell.x, cell.y, cell.x + trial_sheet.LABEL_BOX,
                          cell.y + trial_sheet.LABEL_BOX))
        values = set(box.tobytes())
        assert values == {trial_sheet.LABEL_BACK, trial_sheet.LABEL_INK}
        labels.append(box.tobytes())
    # A, B, C and D draw different glyphs.
    assert len(set(labels)) == 4


def test_sheet_packs_to_the_type_byte_size() -> None:
    for profile, count in ((ee02(), 4), (ee04(), 2)):
        sheet = trial_sheet.contact_sheet(photo(), profile, FOUR[:count])
        assert len(panel_format.pack_panel(sheet)) == profile.width * profile.height // 2


# -- variants --------------------------------------------------------------

def test_parse_variants_reads_nominal_measured_and_explicit_palettes() -> None:
    measured = tuple(range(18))
    explicit = [v + 1 for v in range(18)]
    text = json.dumps([BASE, {**BASE, "palette": "measured"}, {**BASE, "palette": explicit}])
    variants = trial_sheet.parse_variants(text, measured)
    assert variants[0].palette == palette.NOMINAL_RGB
    assert variants[1].palette == measured
    assert variants[2].palette == tuple(explicit)
    assert variants[0].kernel == palette.KERNEL_FLOYD_STEINBERG


def test_parse_variants_accepts_one_object() -> None:
    assert len(trial_sheet.parse_variants(json.dumps(BASE), None)) == 1


@pytest.mark.parametrize("key", sorted(BASE))
def test_parse_variants_names_a_missing_key(key: str) -> None:
    variant = {k: v for k, v in BASE.items() if k != key}
    with pytest.raises(ValueError, match=key):
        trial_sheet.parse_variants(json.dumps([variant]), None)


def test_parse_variants_names_an_unknown_kernel() -> None:
    with pytest.raises(ValueError, match="kernel"):
        trial_sheet.parse_variants(json.dumps([{**BASE, "kernel": "jarvis"}]), None)


def test_parse_variants_refuses_measured_without_a_palette_file() -> None:
    with pytest.raises(ValueError, match="palette"):
        trial_sheet.parse_variants(json.dumps([{**BASE, "palette": "measured"}]), None)


def test_parse_variants_refuses_a_short_palette() -> None:
    with pytest.raises(ValueError, match="palette"):
        trial_sheet.parse_variants(json.dumps([{**BASE, "palette": [1, 2, 3]}]), None)


# -- CLI -------------------------------------------------------------------

def write_json(path: pathlib.Path, data: object) -> pathlib.Path:
    path.write_text(json.dumps(data))
    return path


def test_cli_sheet_writes_bin_and_png(tmp_path: pathlib.Path) -> None:
    source = write_photo(tmp_path)
    variants = write_json(tmp_path / "v.json", [BASE, {**BASE, "kernel": "bayer8"}])
    out = tmp_path / "out"
    code = trial.main(["sheet", "--profile", hardware.EVALUATION_KEY, "--photo", str(source),
                       "--variants", str(variants), "--out", str(out)])
    assert code == 0
    packed = (out / f"sheet-card-{hardware.EVALUATION_KEY}.bin").read_bytes()
    assert len(packed) == 800 * 480 // 2
    with Image.open(out / f"sheet-card-{hardware.EVALUATION_KEY}.png") as preview:
        assert preview.size == (800, 480)


def test_cli_sheet_resolves_measured_from_the_palette_file(tmp_path: pathlib.Path) -> None:
    source = write_photo(tmp_path)
    measured = [0, 0, 0, 255, 255, 255, 200, 190, 40, 170, 40, 40, 40, 60, 140, 50, 110, 60]
    palette_file = write_json(tmp_path / "palette.json", {"rgb": measured})
    variants = write_json(tmp_path / "v.json", [BASE, {**BASE, "palette": "measured"}])
    out = tmp_path / "out"
    code = trial.main(["sheet", "--profile", hardware.EVALUATION_KEY, "--photo", str(source),
                       "--variants", str(variants), "--palette", str(palette_file),
                       "--out", str(out)])
    assert code == 0


def test_cli_sheet_without_palette_file_for_measured_is_refused(tmp_path: pathlib.Path) -> None:
    source = write_photo(tmp_path)
    variants = write_json(tmp_path / "v.json", [{**BASE, "palette": "measured"}])
    out = tmp_path / "out"
    code = trial.main(["sheet", "--profile", hardware.EVALUATION_KEY, "--photo", str(source),
                       "--variants", str(variants), "--out", str(out)])
    assert code == trial.EXIT_REFUSED
    assert not out.exists()


def test_cli_full_writes_a_full_frame_render(tmp_path: pathlib.Path) -> None:
    source = write_photo(tmp_path)
    variant = write_json(tmp_path / "p.json", BASE)
    out = tmp_path / "out"
    code = trial.main(["full", "--profile", hardware.EVALUATION_KEY, "--margins", "40,20,40,10",
                       "--photo", str(source), "--params", str(variant),
                       "--orientation", "180", "--out", str(out)])
    assert code == 0
    bins = sorted(out.glob("full-card-*.bin"))
    assert len(bins) == 1
    assert len(bins[0].read_bytes()) == 800 * 480 // 2
    assert len(sorted(out.glob("full-card-*.png"))) == 1


def test_cli_full_matches_the_production_render(tmp_path: pathlib.Path) -> None:
    from server.photo import ingest, render
    source = write_photo(tmp_path)
    variant = write_json(tmp_path / "p.json", BASE)
    out = tmp_path / "out"
    assert trial.main(["full", "--profile", hardware.EVALUATION_KEY, "--photo", str(source),
                       "--params", str(variant), "--orientation", "0", "--out", str(out)]) == 0
    import io
    stored = ingest.normalise(source.read_bytes())
    with Image.open(io.BytesIO(stored)) as im:
        expected = render.render_panel(im.convert("RGB"), ee04(), 0, params())
    assert next(out.glob("full-card-*.bin")).read_bytes() == expected


def test_cli_full_refuses_a_bad_orientation(tmp_path: pathlib.Path) -> None:
    source = write_photo(tmp_path)
    variant = write_json(tmp_path / "p.json", BASE)
    out = tmp_path / "out"
    code = trial.main(["full", "--profile", hardware.EVALUATION_KEY, "--photo", str(source),
                       "--params", str(variant), "--orientation", "45", "--out", str(out)])
    assert code == trial.EXIT_REFUSED
    assert not out.exists()


def test_cli_full_refuses_several_param_sets(tmp_path: pathlib.Path) -> None:
    source = write_photo(tmp_path)
    variants = write_json(tmp_path / "p.json", [BASE, BASE])
    out = tmp_path / "out"
    code = trial.main(["full", "--profile", hardware.EVALUATION_KEY, "--photo", str(source),
                       "--params", str(variants), "--orientation", "0", "--out", str(out)])
    assert code == trial.EXIT_REFUSED


def test_cli_refuses_a_photo_that_is_not_an_image(tmp_path: pathlib.Path) -> None:
    bogus = tmp_path / "x.jpg"
    bogus.write_bytes(b"not a photo")
    variants = write_json(tmp_path / "v.json", [BASE])
    out = tmp_path / "out"
    code = trial.main(["sheet", "--profile", hardware.EVALUATION_KEY, "--photo", str(bogus),
                       "--variants", str(variants), "--out", str(out)])
    assert code == trial.EXIT_REFUSED
    assert not out.exists()


@pytest.mark.parametrize("command", ["sheet", "full"])
def test_cli_refuses_an_output_inside_the_repo(
        tmp_path: pathlib.Path, command: str, monkeypatch: pytest.MonkeyPatch) -> None:
    source = write_photo(tmp_path)
    variants = write_json(tmp_path / "v.json", [BASE])
    target = REPO / "trial-out-should-not-exist"
    monkeypatch.chdir(REPO)
    flag = "--variants" if command == "sheet" else "--params"
    argv = [command, "--profile", hardware.EVALUATION_KEY, "--photo", str(source),
            flag, str(variants), "--out", "trial-out-should-not-exist"]
    if command == "full":
        argv += ["--orientation", "0"]
    assert trial.main(argv) == trial.EXIT_REFUSED
    assert not target.exists()


def test_cli_refuses_a_symlink_into_the_repo(tmp_path: pathlib.Path) -> None:
    source = write_photo(tmp_path)
    variants = write_json(tmp_path / "v.json", [BASE])
    link = tmp_path / "link"
    os.symlink(REPO, link)
    code = trial.main(["sheet", "--profile", hardware.EVALUATION_KEY, "--photo", str(source),
                       "--variants", str(variants), "--out", str(link / "x")])
    assert code == trial.EXIT_REFUSED
    assert not (REPO / "x").exists()


# -- bench -----------------------------------------------------------------

def test_bench_times_each_source_and_one_ingest() -> None:
    rows = trial_sheet.bench(ee04(), palette.KERNEL_BAYER8)
    names = [name for name, _ in rows]
    assert len(names) == len(set(names))
    assert len(rows) == len(trial_sheet.BENCH_SOURCES) + 1
    assert names[-1].startswith("ingest")
    assert all(seconds > 0 for _, seconds in rows)


def test_cli_bench_prints_one_line_per_source_and_writes_nothing(
        tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    code = trial.main(["bench", "--profile", hardware.EVALUATION_KEY, "--kernel", "bayer8"])
    assert code == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    for name in trial_sheet.BENCH_SOURCES:
        assert sum(name in line for line in lines) == 1
    assert sum("ingest" in line for line in lines) == 1
    assert list(tmp_path.iterdir()) == []


def test_cli_bench_refuses_an_unknown_kernel() -> None:
    assert trial.main(["bench", "--profile", hardware.EVALUATION_KEY,
                       "--kernel", "jarvis"]) == trial.EXIT_REFUSED
