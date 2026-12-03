# SPDX-License-Identifier: AGPL-3.0-only
"""The label QR renderer and the pinned vendored encoder."""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import pytest

from server.label_qr import QUIET_ZONE_MODULES, encode, qr_matrix, qr_svg

_VENDORED = Path(__file__).resolve().parent / "vendor" / "qrcodegen.py"
_UPSTREAM_SHA256 = "b089855caf16185c61421ea4927c1b213cf9468940d71fa8ab11ef83662dcc84"
_COMMITTED_SHA256 = "dd010c29c895abf09ca00ed8ccdbbcef5bab41cef77b9d16e91cb58d4bae6e09"
_SPDX_LINE = b"# SPDX-License-Identifier: MIT\n"
_URL = "https://skypane.example.net/pair?code=ABCD-EFGH-2345"
# The label payload is a UUID in a URL: version and mask differ per text, so
# several texts exercise several symbols.
_TEXTS = [_URL, "x", "https://skypane.example.net/frame/0f8fad5b-d9cb-469f-a165-70867728950e"]


def test_pinned_bytes():
    committed = _VENDORED.read_bytes()
    assert committed.startswith(_SPDX_LINE)
    assert hashlib.sha256(committed).hexdigest() == _COMMITTED_SHA256
    assert hashlib.sha256(committed[len(_SPDX_LINE):]).hexdigest() == _UPSTREAM_SHA256
    assert len(committed) - len(_SPDX_LINE) == 39337


def test_pinned_bytes_import_needs_only_four_stdlib_modules():
    script = (
        "import builtins, sys\n"
        "allowed = {'collections', 'itertools', 're', 'typing', '__future__'}\n"
        "real = builtins.__import__\n"
        "seen = set()\n"
        "def guard(name, globals=None, locals=None, fromlist=(), level=0):\n"
        "    if globals and globals.get('__name__') == 'qrcodegen':\n"
        "        seen.add(name.split('.')[0])\n"
        "    return real(name, globals, locals, fromlist, level)\n"
        "builtins.__import__ = guard\n"
        "import importlib.util\n"
        "spec = importlib.util.spec_from_file_location('qrcodegen', sys.argv[1])\n"
        "module = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(module)\n"
        "extra = seen - allowed - {'collections.abc'}\n"
        "print(sorted(extra))\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(_VENDORED)],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


def _svg_modules(svg: str, border: int) -> set[tuple[int, int]]:
    path = re.search(r'<path d="([^"]*)"', svg)
    assert path is not None
    squares = re.findall(r"M(\d+),(\d+)h1v1h-1z", path.group(1))
    assert "".join("M%s,%sh1v1h-1z" % square for square in squares) == path.group(1)
    return {(int(x) - border, int(y) - border) for x, y in squares}


@pytest.mark.parametrize("text", _TEXTS)
def test_matrix_equals_encoder(text):
    code = encode(text)
    size = code.get_size()
    svg = qr_svg(text)

    modules = _svg_modules(svg, QUIET_ZONE_MODULES)

    assert modules == {(x, y) for y in range(size) for x in range(size) if code.get_module(x, y)}
    side = size + 2 * QUIET_ZONE_MODULES
    assert 'viewBox="0 0 %d %d"' % (side, side) in svg
    # The quiet zone is empty on every side.
    for x, y in modules:
        assert 0 <= x < size and 0 <= y < size


def test_the_border_is_a_parameter():
    code = encode(_URL)
    svg = qr_svg(_URL, border=2)
    assert 'viewBox="0 0 %d %d"' % (code.get_size() + 4, code.get_size() + 4) in svg
    with pytest.raises(ValueError):
        qr_svg(_URL, border=-1)


def _format_bits(matrix, copy):
    size = len(matrix)

    def at(x, y):
        return 1 if matrix[y][x] else 0

    if copy == 1:
        cells = [(8, i) for i in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(14 - i, 8) for i in range(9, 15)]
    else:
        cells = [(size - 1 - i, 8) for i in range(8)] + [(8, size - 15 + i) for i in range(8, 15)]
    return sum(at(x, y) << i for i, (x, y) in enumerate(cells))


def _bch_remainder(value):
    for i in range(14, 9, -1):
        if (value >> i) & 1:
            value ^= 0x537 << (i - 10)
    return value


@pytest.mark.parametrize("text", _TEXTS)
def test_symbol_structure(text):
    matrix = qr_matrix(text)
    size = len(matrix)
    assert (size - 17) % 4 == 0 and size >= 21

    first, second = _format_bits(matrix, 1), _format_bits(matrix, 2)
    assert first == second
    assert _bch_remainder(first ^ 0x5412) == 0
    assert (first ^ 0x5412) >> 13 == 0  # error-correction level medium

    for i in range(8, size - 8):
        assert matrix[6][i] == (i % 2 == 0)
        assert matrix[i][6] == (i % 2 == 0)

    for ox, oy in [(0, 0), (size - 7, 0), (0, size - 7)]:
        for dy in range(7):
            for dx in range(7):
                ring = max(abs(dx - 3), abs(dy - 3))
                assert matrix[oy + dy][ox + dx] == (ring != 2)
    assert matrix[size - 8][8] is True


def test_svg_is_inert():
    hostile = '<script>alert(1)</script>" onload="x'
    svg = qr_svg(hostile)

    assert svg.count("<path") == 1 and svg.count("<svg") == 1
    assert 'shape-rendering="crispEdges"' in svg
    assert 'fill="#ffffff"' in svg
    for forbidden in ("<script", "alert", "onload", "href", "http://www.w3.org/1999/xlink", "<image", "<style"):
        assert forbidden not in svg
    assert hostile not in svg
    assert svg.count("http") == 1  # only the SVG namespace


def test_a_short_text_is_not_boosted_above_medium():
    # encode_text would raise a one-character text to the highest level.
    assert (_format_bits(qr_matrix("x"), 1) ^ 0x5412) >> 13 == 0
