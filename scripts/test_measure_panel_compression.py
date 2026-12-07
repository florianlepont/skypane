# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for scripts/measure_panel_compression.py.

The rendering tests use a three-case subset (one classic theme, one dithered
theme, one 800x480 giant screen); the committed full-run output is checked
against a fresh enumeration of the cases and a fresh render of the subset.
"""
import importlib.util
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(HERE, "measure_panel_compression.py")
COMMITTED = os.path.join(REPO_ROOT, "hardware", "logs", "panel-compression-output.txt")
SUBSET = ["theme_white_departing", "arriving_previous_red_light", "a_landscape_blue_light"]

_spec = importlib.util.spec_from_file_location("measure_panel_compression_under_test", SCRIPT)
mpc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mpc)


@pytest.fixture(scope="module")
def cases():
    return mpc.enumerate_cases()


@pytest.fixture(scope="module")
def subset_results(cases):
    return mpc.measure(mpc.select_cases(cases, ",".join(SUBSET)))


def run(capsys, *args):
    code = mpc.main(list(args))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_two_runs_on_the_subset_print_identical_text(capsys):
    first = run(capsys, "--cases", ",".join(SUBSET))
    second = run(capsys, "--cases", ",".join(SUBSET))
    assert first[0] == 0 and first == second
    assert "cases: 3" in first[1]


def test_raw_sizes_are_the_two_panel_sizes(subset_results):
    assert {r["raw"] for r in subset_results} == {960000, 192000}
    for r in subset_results:
        assert r["raw"] == (960000 if r["size"] == (1200, 1600) else 192000)


def test_level_nine_ratio_is_below_a_quarter_on_the_subset(subset_results):
    for r in subset_results:
        assert r["level"][9] / r["raw"] < 0.25, r["name"]
        assert r["level"][9] <= r["level"][6] <= r["level"][1]


def _committed_case_lines():
    with open(COMMITTED, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    start = lines.index("case group size raw level1 level6 level9 ratio9 golden") + 1
    out = []
    for line in lines[start:]:
        if not line:
            break
        out.append(line.split())
    return out


def test_committed_output_lists_exactly_the_enumerated_cases(cases):
    committed = [(f[0], f[1], f[2], int(f[3])) for f in _committed_case_lines()]
    fresh = [(name, group, "%dx%d" % size, mpc.PACKED_SIZES[size])
             for name, group, size, _ in cases]
    assert committed == fresh


def test_committed_level_nine_sizes_match_a_fresh_render_within_two_percent(subset_results):
    committed = {f[0]: int(f[6]) for f in _committed_case_lines()}
    for r in subset_results:
        assert abs(committed[r["name"]] - r["level"][9]) <= 0.02 * committed[r["name"]]


def test_each_case_reports_whether_it_reproduces_the_golden_bytes(subset_results):
    assert all(isinstance(r["golden"], bool) for r in subset_results)
    text = mpc.report_text(subset_results)
    matching = sum(1 for r in subset_results if r["golden"])
    assert "golden manifest bytes reproduced: %d of 3 cases" % matching in text
    assert ("WARNING" in text) == (matching != 3)
    assert all(line.split()[-1] in ("yes", "no")
               for line in text.splitlines() if line.startswith(tuple(SUBSET)))


def test_require_golden_exits_two_exactly_when_a_case_differs(capsys, subset_results):
    code, _, err = run(capsys, "--cases", ",".join(SUBSET), "--require-golden")
    if all(r["golden"] for r in subset_results):
        assert code == 0
    else:
        assert code == 2 and "golden manifest" in err


def test_committed_output_states_the_runtime_and_parameters():
    with open(COMMITTED, encoding="utf-8") as fh:
        text = fh.read()
    assert "Pillow 13.0.0" in text
    assert "wbits -15, memLevel 8, default strategy, levels 1 6 9" in text
    assert "group classic 1200x1600" in text and "group status 800x480" in text


def test_list_prints_names_and_raw_sizes_without_rendering(capsys, monkeypatch):
    monkeypatch.setattr(mpc, "measure", lambda _cases: pytest.fail("rendered"))
    code, out, _ = run(capsys, "--list", "--cases", ",".join(SUBSET))
    assert code == 0
    assert out.splitlines() == ["theme_white_departing classic 1200x1600 960000",
                                "arriving_previous_red_light classic 1200x1600 960000",
                                "a_landscape_blue_light giant 800x480 192000"]


def test_unknown_case_name_exits_one(capsys):
    code, _, err = run(capsys, "--cases", "no_such_case")
    assert code == 1 and "no_such_case" in err


def test_out_writes_the_same_text(capsys, tmp_path):
    out = tmp_path / "report.txt"
    code, text, _ = run(capsys, "--cases", SUBSET[0], "--out", str(out))
    assert code == 0 and out.read_text(encoding="utf-8") == text


def test_a_different_pillow_version_stops_the_run(capsys, monkeypatch):
    monkeypatch.setattr(mpc.PIL, "__version__", "0.0.1")
    code, out, err = run(capsys, "--cases", SUBSET[0])
    assert code == 2 and out == "" and "differs from the golden manifests" in err


def test_a_case_of_the_wrong_size_is_refused():
    with pytest.raises(ValueError, match="expected a 1200x1600"):
        mpc.packed_panel(lambda: b"too short", (1200, 1600))


def test_packed_bytes_pass_through_and_canvas_bytes_are_packed():
    packed = bytes(960000)
    data, digest = mpc.packed_panel(lambda: packed, (1200, 1600))
    assert data is packed and len(digest) == 64
    canvas = bytes(384000)
    data, digest = mpc.packed_panel(lambda: canvas, (800, 480))
    assert len(data) == 192000 and digest != ""


def test_group_lines_cover_every_group_and_level():
    results = [{"name": "a", "group": "classic", "size": (1200, 1600), "raw": 960000,
                "golden": True, "level": {1: 100000, 6: 60000, 9: 50000}},
               {"name": "b", "group": "classic", "size": (1200, 1600), "raw": 960000,
                "golden": False, "level": {1: 120000, 6: 80000, 9: 70001}}]
    text = mpc.report_text(results)
    assert "group classic 1200x1600: n 2, raw 960000 bytes" in text
    assert "level 9 bytes min 50000 median 60000.5 max 70001 (largest: b)" in text
