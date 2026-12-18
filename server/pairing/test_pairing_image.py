# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic pairing and retired e-ink screens."""
from __future__ import annotations

import hashlib
import inspect
import subprocess
import sys
from pathlib import Path

import pytest

from PIL import Image

from server import hardware, panel_format, visible_window
from server.pairing import image as pairing_image
from server.plane.render.giant import status

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FAKE_CODE = "ABCD2345"
LEGAL_NIBBLES = {
    panel_format.BLACK,
    panel_format.WHITE,
    panel_format.YELLOW,
    panel_format.RED,
    panel_format.BLUE,
    panel_format.GREEN,
}
# sha256 of the retired screen for the legacy profile; changes only when the
# retired layout, copy or fonts change on purpose.
RETIRED_GOLDEN_SHA256 = "ae93757f9ea549f470dcc9b7db548b3f22b4075b6f5e5c1d4a32625496bf9e11"
# Same, for the simulated landscape profile.
RETIRED_LANDSCAPE_GOLDEN_SHA256 = "af2131c4ce5d02fdcbd8e62f0a9f9c30fa55c917d49e14506191ce876a2416bd"
# sha256 of the pairing screen for FAKE_CODE on the legacy profile.
PAIRING_GOLDEN_SHA256 = "6a06863172c388635d2f047af18c91cdcccd3f69bca0e587a4833932530985fc"


@pytest.fixture()
def legacy() -> hardware.HardwareProfile:
    return hardware.get_profile(hardware.LEGACY_KEY)


def _pixel(data: bytes, profile: hardware.HardwareProfile, x: int, y: int) -> int:
    byte = data[y * (profile.width // 2) + x // 2]
    return byte >> 4 if x % 2 == 0 else byte & 0x0F


def _nibbles(data: bytes) -> set[int]:
    return {b >> 4 for b in data} | {b & 0x0F for b in data}


def test_lengths(legacy: hardware.HardwareProfile) -> None:
    expected = (legacy.width // 2) * legacy.height
    assert expected == 960000
    assert len(pairing_image.render_pairing_image(legacy, FAKE_CODE)) == expected
    assert len(pairing_image.render_retired_image(legacy)) == expected


def test_only_panel_colours(legacy: hardware.HardwareProfile) -> None:
    assert _nibbles(pairing_image.render_pairing_image(legacy, FAKE_CODE)) <= LEGAL_NIBBLES
    assert _nibbles(pairing_image.render_retired_image(legacy)) <= LEGAL_NIBBLES


def test_determinism_and_golden(legacy: hardware.HardwareProfile) -> None:
    first = pairing_image.render_pairing_image(legacy, FAKE_CODE)
    second = pairing_image.render_pairing_image(legacy, FAKE_CODE)
    assert hashlib.sha256(first).digest() == hashlib.sha256(second).digest()
    other = pairing_image.render_pairing_image(legacy, "WXYZ6789")
    assert hashlib.sha256(other).digest() != hashlib.sha256(first).digest()
    script = (
        "import sys, hashlib\n"
        f"sys.path.insert(0, {str(REPO_ROOT)!r})\n"
        "from server import hardware\n"
        "from server.pairing import image as pairing_image\n"
        f"p = hardware.get_profile({hardware.LEGACY_KEY!r})\n"
        f"print(hashlib.sha256(pairing_image.render_pairing_image(p, {FAKE_CODE!r})).hexdigest())\n"
        "print(hashlib.sha256(pairing_image.render_retired_image(p)).hexdigest())\n"
    )
    out = subprocess.run(
        [sys.executable, "-I", "-c", script],
        capture_output=True, text=True, check=True, cwd="/",
    ).stdout.split()
    assert out[0] == hashlib.sha256(first).hexdigest()
    assert out[0] == PAIRING_GOLDEN_SHA256
    retired = hashlib.sha256(pairing_image.render_retired_image(legacy)).hexdigest()
    assert out[1] == retired
    assert retired == RETIRED_GOLDEN_SHA256


def test_pairing_screen_is_byte_identical_to_its_pinned_hash(
    legacy: hardware.HardwareProfile,
) -> None:
    """A layout, font or copy change to the pairing screen must show up as a
    deliberate change of this hash."""
    shown = hashlib.sha256(pairing_image.render_pairing_image(legacy, FAKE_CODE)).hexdigest()
    assert shown == PAIRING_GOLDEN_SHA256


def test_retired_has_no_code_and_no_code_argument(
    legacy: hardware.HardwareProfile,
) -> None:
    assert list(inspect.signature(pairing_image.render_retired_image).parameters) == [
        "profile"
    ]
    retired = pairing_image.render_retired_image(legacy)
    assert _nibbles(retired) == {panel_format.WHITE, panel_format.RED}
    # Solid red field: the owner has to act in the Console.
    block = {
        _pixel(retired, legacy, x, y) for x in range(100, 108) for y in range(1500, 1508)
    }
    assert block == {panel_format.RED}
    # The retired screen does not depend on any code.
    assert retired == pairing_image.render_retired_image(legacy)


def test_simulated_profile_gets_the_landscape_composition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    profile = hardware.get_profile(hardware.SIM_LANDSCAPE_KEY)
    expected = (profile.width // 2) * profile.height
    pairing = pairing_image.render_pairing_image(profile, FAKE_CODE)
    retired = pairing_image.render_retired_image(profile)
    assert len(pairing) == expected
    assert len(retired) == expected
    assert _nibbles(pairing) <= LEGAL_NIBBLES
    assert _nibbles(retired) <= LEGAL_NIBBLES


def _profiles(monkeypatch: pytest.MonkeyPatch) -> list[hardware.HardwareProfile]:
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    return [
        hardware.get_profile(hardware.LEGACY_KEY),
        hardware.get_profile(hardware.SIM_LANDSCAPE_KEY),
        hardware.get_profile(hardware.EVALUATION_KEY),
    ]


def test_pairing_is_the_calm_status_composition_at_every_profile_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for profile in _profiles(monkeypatch):
        shown = "ABCD-2345"
        data = pairing_image.render_pairing_image(profile, FAKE_CODE)
        size = (profile.width, profile.height)
        assert len(data) == (profile.width // 2) * profile.height
        assert _nibbles(data) <= LEGAL_NIBBLES
        window = profile.visible_window
        if window is None:
            expected = status.build_pairing(size, shown)
        else:
            expected = visible_window.place(
                status.build_pairing((window.width, window.height), shown), size, window)
        assert data == pairing_image._pack(expected)
        assert data == pairing_image.render_pairing_image(profile, "abcd-2345")
        assert data != pairing_image.render_pairing_image(profile, "WXYZ6789")
        # The dithered dark field, like the retired screen.
        block = {_pixel(data, profile, x, y) for x in range(100, 108) for y in range(100, 108)}
        assert block == {panel_format.WHITE, panel_format.BLACK}


def _white_bands(canvas: Image.Image) -> list[tuple[int, int, int, int]]:
    """Bands of consecutive rows holding ink on a flat canvas:
    (first row, last row, left, right)."""
    pixels = canvas.load()
    width, height = canvas.size
    bands: list[tuple[int, int, int, int]] = []
    start = None
    left, right = width, -1
    for y in range(height):
        xs = [x for x in range(width) if pixels[x, y] == panel_format.IDX_WHITE]
        if xs:
            if start is None:
                start, left, right = y, width, -1
            left, right = min(left, xs[0]), max(right, xs[-1])
        elif start is not None:
            bands.append((start, y - 1, left, right))
            start = None
    if start is not None:
        bands.append((start, height - 1, left, right))
    return bands


@pytest.mark.parametrize("size", [(800, 480), (1200, 1600)])
@pytest.mark.parametrize("code", ["ABCD-2345", "WWWW-WWWW"])
def test_pairing_code_is_the_widest_giant_line_and_stays_in_the_margins(
    size: tuple[int, int], code: str,
) -> None:
    canvas = status.build_pairing(size, code, flat=True)
    bands = _white_bands(canvas)
    margin = status._geometry(size).margin
    widths = [right - left + 1 for _, _, left, right in bands]
    if size[0] < size[1]:
        # Glyph, lead word, code, then the two instruction lines.
        assert len(bands) >= 5
        lead_band, code_band = bands[1], bands[2]
        assert code_band[3] - code_band[2] + 1 > widths[1]
        assert code_band[1] - code_band[0] >= 0.4 * (lead_band[1] - lead_band[0])
    else:
        # Glyph, then lead word and code on one giant line across the width.
        assert len(bands) >= 4
        assert widths[1] >= 0.6 * (size[0] - 2 * margin)
    assert min(left for _, _, left, _ in bands) >= margin - 3
    assert max(right for _, _, _, right in bands) <= size[0] - margin


def test_pairing_is_not_a_status_kind() -> None:
    with pytest.raises(ValueError):
        status.build_status("pairing", (800, 480))


def test_retired_landscape_golden_and_determinism(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(hardware.SIM_ENV_VAR, "1")
    profile = hardware.get_profile(hardware.SIM_LANDSCAPE_KEY)
    first = pairing_image.render_retired_image(profile)
    assert first == pairing_image.render_retired_image(profile)
    assert hashlib.sha256(first).hexdigest() == RETIRED_LANDSCAPE_GOLDEN_SHA256
