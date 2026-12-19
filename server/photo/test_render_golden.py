# SPDX-License-Identifier: AGPL-3.0-only
"""Golden-hash guard for the photo render with the approved defaults.

Every case renders a packed panel from a synthetic source (built in
memory by `photo_synthetic`, RGB, no JPEG round trip) with
`tone.natural_params`, and compares its SHA-256 and byte count to
`fixtures/photo_render_baseline.json`. Both real panel types are covered
in all four orientations, plus the 7.3-inch panel with a custom window,
so any change to the approved look shows up as a named mismatch. No
image file is read or written.

Regenerate the manifest only for a change proven intended:

    server/.venv/bin/python3 -c "import server.photo.test_render_golden as g; g.print_manifest()"

A new case is added by hashing only that case and inserting its entry;
existing entries are never rewritten.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import photo_synthetic
import pytest
from PIL import Image

from server import frame_window, hardware
from server.photo import geometry, render

GATE_ENV = {hardware.SECOND_ENV_VAR: "1"}
MANIFEST_PATH = Path(__file__).parent / "fixtures" / "photo_render_baseline.json"

SOURCES: dict[str, Callable[[], Image.Image]] = {
    "test_card": lambda: photo_synthetic.test_card((1600, 1200)),
    "skin_gradient": lambda: photo_synthetic.skin_gradient((1200, 1600)),
}
CUSTOM_MARGINS = frame_window.Margins(left=48, top=30, right=50, bottom=0)


def _profile(key: str, custom: bool = False) -> hardware.HardwareProfile:
    profile = hardware.get_profile(key, GATE_ENV)
    return frame_window.resolve_profile(profile, CUSTOM_MARGINS) if custom else profile


def _cases() -> list[tuple[str, str, int, str, bool]]:
    cases = []
    for key in (hardware.LEGACY_KEY, hardware.EVALUATION_KEY):
        for orientation in geometry.ORIENTATIONS:
            for source in SOURCES:
                cases.append((f"{key}/{orientation}/{source}", key, orientation, source, False))
    cases.append((f"{hardware.EVALUATION_KEY}+window/0/test_card",
                  hardware.EVALUATION_KEY, 0, "test_card", True))
    return cases


def _render(key: str, orientation: int, source: str, custom: bool) -> bytes:
    return render.render_panel(SOURCES[source](), _profile(key, custom), orientation)


def _entry(packed: bytes) -> dict[str, object]:
    return {"bytes": len(packed), "sha256": hashlib.sha256(packed).hexdigest()}


def print_manifest() -> None:
    """Print a manifest of every case, for a proven-intended regeneration."""
    cases = {name: _entry(_render(*args)) for name, *args in _cases()}
    print(json.dumps({"cases": cases}, indent=2, sort_keys=True))


@pytest.mark.parametrize(("name", "key", "orientation", "source", "custom"), _cases(),
                         ids=[case[0] for case in _cases()])
def test_render_matches_golden(name: str, key: str, orientation: int, source: str,
                               custom: bool) -> None:
    expected = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["cases"][name]
    assert _entry(_render(key, orientation, source, custom)) == expected


def test_manifest_has_one_entry_per_case() -> None:
    cases = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["cases"]
    assert sorted(cases) == sorted(case[0] for case in _cases())
