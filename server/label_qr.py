# SPDX-License-Identifier: AGPL-3.0-only
"""The QR code of a frame's identity label, drawn as one inline SVG.

The picture is built from the encoder's module matrix and integers only: the
encoded text appears nowhere in the markup, so no text can inject any.
"""
from server.vendor.qrcodegen import QrCode, QrSegment

# A QR symbol needs a blank margin of at least four modules on every side.
QUIET_ZONE_MODULES = 4


def encode(text: str) -> QrCode:
    """The symbol of `text` at error-correction level medium, never boosted."""
    return QrCode.encode_segments(
        QrSegment.make_segments(text), QrCode.Ecc.MEDIUM, boostecl=False
    )


def qr_matrix(text: str) -> list[list[bool]]:
    """The module matrix of `text` at error-correction level medium, row by
    row, True for a dark module. The level is not raised when the text would
    still fit, so every label carries the same level."""
    code = encode(text)
    size = code.get_size()
    return [[code.get_module(x, y) for x in range(size)] for y in range(size)]


def qr_svg(text: str, border: int = QUIET_ZONE_MODULES) -> str:
    """One inline `<svg>` of the QR code of `text`: a white background, one
    black `<path>` holding a unit square per dark module, and a quiet zone of
    `border` modules on every side."""
    if border < 0:
        raise ValueError("border must not be negative")
    matrix = qr_matrix(text)
    side = len(matrix) + 2 * border
    squares = [
        "M%d,%dh1v1h-1z" % (x + border, y + border)
        for y, row in enumerate(matrix)
        for x, dark in enumerate(row)
        if dark
    ]
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" '
        'shape-rendering="crispEdges">'
        '<rect width="%d" height="%d" fill="#ffffff"/>'
        '<path d="%s" fill="#000000"/>'
        "</svg>"
    ) % (side, side, side, side, "".join(squares))
