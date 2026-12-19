# SPDX-License-Identifier: AGPL-3.0-only
"""Photo ingest: turn an uploaded photo into the stored copy.

Bytes in, bytes out: nothing is written to disk, so the original upload is
never kept. The stored copy carries pixels only: an upright, sRGB, baseline
JPEG at most `STORED_LONG_SIDE` px on its long side, with no EXIF, GPS, ICC,
XMP, IPTC, MPF or comment data.

Untrusted input is opened behind a format allow-list and a pixel cap that is
checked on the header size before any pixel is decoded. Pillow's global
`Image.MAX_IMAGE_PIXELS` and warning filters are deliberately left alone:
the same process also opens other images, from several threads.
"""
from __future__ import annotations

import io

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

# Decoders Pillow may try. MPO is not listed: a multi-picture JPEG opens
# through the JPEG decoder and reports itself as "MPO", while naming "MPO"
# here makes Pillow raise KeyError on every non-JPEG input.
OPEN_FORMATS = ("JPEG", "PNG", "WEBP")
ACCEPTED_FORMATS = frozenset({"JPEG", "MPO", "PNG", "WEBP"})

# A 50 MP phone photo (8064x6048, 48.8 MP) fits.
PHOTO_MAX_PIXELS = 60_000_000
STORED_LONG_SIDE = 1600
STORED_QUALITY = 85

REASON_FORMAT = "format"
REASON_TOO_MANY_PIXELS = "too_many_pixels"
REASON_UNDECODABLE = "undecodable"

_WHITE = (255, 255, 255)
_SRGB = ImageCms.createProfile("sRGB")


class PhotoRefused(ValueError):
    """The upload cannot become a stored photo; `reason` is one of the
    `REASON_*` codes, stable enough for a route to map to a message."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _open_checked(data: bytes) -> Image.Image:
    """Open the header only and refuse a wrong format or too many pixels."""
    try:
        im = Image.open(io.BytesIO(data), formats=OPEN_FORMATS)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise PhotoRefused(REASON_FORMAT) from exc
    if im.format not in ACCEPTED_FORMATS:
        raise PhotoRefused(REASON_FORMAT)
    if im.width * im.height > PHOTO_MAX_PIXELS:
        raise PhotoRefused(REASON_TOO_MANY_PIXELS)
    return im


def _flatten_on_white(im: Image.Image) -> Image.Image:
    """Composite any transparency onto white; `convert("RGB")` alone would
    turn transparent pixels black."""
    rgba = im.convert("RGBA")
    background = Image.new("RGBA", rgba.size, (*_WHITE, 255))
    return Image.alpha_composite(background, rgba).convert("RGB")


def _to_eight_bit(im: Image.Image) -> Image.Image:
    """Scale a 16-bit greyscale image (PNG opens it as I;16 or I, values up
    to 65535) to 8-bit L; a direct conversion to RGB clips everything above
    255 to white."""
    return im.convert("I").point(lambda value: value * (255 / 65535)).convert("L")


def _to_srgb(im: Image.Image, icc: bytes | None) -> Image.Image:
    """Return an RGB image in sRGB, honouring an embedded ICC profile when
    Pillow can build the transform and falling back to a plain conversion
    when it cannot (for example a greyscale image tagged with an RGB
    profile)."""
    has_transparency = im.mode in ("RGBA", "LA", "PA", "RGBa", "La") or (
        im.mode == "P" and "transparency" in im.info)
    if has_transparency:
        return _flatten_on_white(im)
    if im.mode in ("I;16", "I;16L", "I;16B", "I;16N", "I"):
        im = _to_eight_bit(im)
    if im.mode == "P":
        im = im.convert("RGB")
    if icc and im.mode in ("RGB", "CMYK", "L"):
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            converted = ImageCms.profileToProfile(
                im, source, _SRGB, outputMode="RGB",
                renderingIntent=ImageCms.Intent.PERCEPTUAL)
        except (ImageCms.PyCMSError, OSError, ValueError):
            converted = None
        if converted is not None:
            return converted
    return im.convert("RGB")


def _decode_upright(im: Image.Image) -> Image.Image:
    """Decode the first frame, turned upright from its EXIF orientation and
    converted to sRGB."""
    if im.format in ("JPEG", "MPO"):
        scale = min(1.0, STORED_LONG_SIDE / max(im.size))
        im.draft("RGB", (max(1, round(im.width * scale)), max(1, round(im.height * scale))))
    icc = im.info.get("icc_profile")
    upright = ImageOps.exif_transpose(im)
    return _to_srgb(upright, icc if isinstance(icc, bytes) else None)


def normalise(data: bytes) -> bytes:
    """Return the stored-copy JPEG for an uploaded photo, or raise
    `PhotoRefused`. Accepts JPEG (MPO: first picture), PNG and WebP
    (animated: first frame)."""
    im = _open_checked(data)
    try:
        rgb = _decode_upright(im)
        rgb.thumbnail((STORED_LONG_SIDE, STORED_LONG_SIDE), Image.Resampling.LANCZOS)
        # A fresh image from raw pixels has an empty info dict, so nothing
        # from the source (a JPEG comment, for one) is carried into save().
        clean = Image.frombytes("RGB", rgb.size, rgb.tobytes())
    except (OSError, ValueError, SyntaxError, EOFError) as exc:
        raise PhotoRefused(REASON_UNDECODABLE) from exc
    finally:
        im.close()
    out = io.BytesIO()
    clean.save(out, "JPEG", quality=STORED_QUALITY, optimize=True)
    return out.getvalue()
