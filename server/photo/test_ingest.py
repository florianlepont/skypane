# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour of the photo ingest on images built inside the tests.

Proves that every accepted photo (JPEG, MPO, PNG, WebP) comes out upright
for all eight EXIF orientations, as a single-frame JPEG at most 1600 px on
the long side whose only markers are the ones a plain baseline JPEG needs
(no EXIF, GPS, ICC, XMP, IPTC, MPF or comment); that unsupported, broken or
oversized input is refused with a stable reason code, the pixel cap before
any pixel is decoded; and that ingest writes no file anywhere. No image file
is read from disk: every input is generated with Pillow here.
"""
from __future__ import annotations

import builtins
import io
import json
import os
import subprocess
import sys
from collections.abc import Callable
from typing import Any

import pytest
from PIL import Image, ImageCms, ImageDraw, ImageFile
from skypane_test_support import REPO_ROOT, child_env

from server.photo import ingest

RED = (220, 20, 20)
WHITE = (255, 255, 255)
ALLOWED_MARKERS = {0xE0, 0xDB, 0xC0, 0xC4, 0xDD, 0xDA}
FORBIDDEN_BYTES = (b"Exif", b"GPS", b"ICC_PROFILE", b"MPF", b"http://ns.adobe.com/xap")

# Pixels as stored, per EXIF orientation, so that a viewer applying the tag
# sees the upright picture: the inverse of the tag's transform (EXIF 2.32,
# tag 0x0112). 2, 3, 4, 5 and 7 are their own inverse; 6 means "rotate 90
# clockwise to view", so the stored pixels are the upright ones rotated 90
# counter-clockwise (Pillow's ROTATE_90), and 8 the reverse.
STORED_FROM_UPRIGHT: dict[int, Image.Transpose | None] = {
    1: None,
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_90,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_270,
}


def jpeg_markers(data: bytes) -> list[int]:
    """Marker codes from SOI up to and including SOS."""
    assert data[:2] == b"\xff\xd8"
    out: list[int] = []
    i = 2
    while i < len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        out.append(marker)
        if marker == 0xDA:  # start of scan: entropy-coded data follows
            break
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return out


def encode(im: Image.Image, fmt: str, **params: Any) -> bytes:
    buf = io.BytesIO()
    im.save(buf, fmt, **params)
    return buf.getvalue()


def srgb_icc() -> bytes:
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def upright_card(size: tuple[int, int] = (400, 300)) -> Image.Image:
    """White picture with a red block in the viewer's top-left corner."""
    im = Image.new("RGB", size, WHITE)
    ImageDraw.Draw(im).rectangle((0, 0, size[0] // 4, size[1] // 4), fill=RED)
    return im


def stored(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(ingest.normalise(data)))
    im.load()
    return im


def mean_rgb(im: Image.Image, box: tuple[int, int, int, int]) -> tuple[float, ...]:
    region = im.crop(box).convert("RGB")
    pixels = list(region.getdata())
    return tuple(sum(p[c] for p in pixels) / len(pixels) for c in range(3))


def is_red(rgb: tuple[float, ...]) -> bool:
    return rgb[0] > 170 and rgb[1] < 80 and rgb[2] < 80


def is_white(rgb: tuple[float, ...]) -> bool:
    return all(c > 225 for c in rgb)


@pytest.mark.parametrize("orientation", range(1, 9))
def test_every_exif_orientation_comes_out_upright(orientation: int) -> None:
    upright = upright_card()
    method = STORED_FROM_UPRIGHT[orientation]
    raw = upright if method is None else upright.transpose(method)
    exif = Image.Exif()
    exif[0x0112] = orientation
    out = stored(encode(raw, "JPEG", exif=exif.tobytes(), quality=95))

    assert out.size == upright.size
    w, h = out.size
    corner = (0, 0, w // 8, h // 8)
    assert is_red(mean_rgb(out, corner)), f"orientation {orientation}: block not top-left"
    for box in ((w - w // 8, 0, w, h // 8), (0, h - h // 8, w // 8, h),
                (w - w // 8, h - h // 8, w, h)):
        assert is_white(mean_rgb(out, box)), f"orientation {orientation}: red outside top-left"


def phone_photo_with_metadata() -> bytes:
    """A 4032x3024 camera-style JPEG with EXIF (orientation 6, Make, Model,
    GPS), an ICC profile, XMP and a comment."""
    im = Image.new("RGB", (4032, 3024), (120, 160, 200))
    ImageDraw.Draw(im).ellipse((1000, 700, 3000, 2300), fill=(200, 150, 120))
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = "SyntheticCam"
    exif[0x0110] = "Model X"
    gps = exif.get_ifd(0x8825)
    gps[1] = "N"
    gps[2] = (48.0, 43.0, 30.0)
    xmp = (b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
           b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/></x:xmpmeta>')
    data = encode(im, "JPEG", exif=exif.tobytes(), icc_profile=srgb_icc(),
                  comment=b"secret camera comment", xmp=xmp, quality=90)
    probe = Image.open(io.BytesIO(data))
    assert probe.getexif().get_ifd(0x8825), "fixture must carry a GPS IFD"
    assert "icc_profile" in probe.info and "comment" in probe.info
    assert set(jpeg_markers(data)) - ALLOWED_MARKERS, "fixture must carry metadata markers"
    return data


def test_stored_copy_carries_pixels_only() -> None:
    data = ingest.normalise(phone_photo_with_metadata())

    assert set(jpeg_markers(data)) <= ALLOWED_MARKERS
    for needle in FORBIDDEN_BYTES:
        assert needle not in data, needle
    assert b"secret camera comment" not in data
    reopened = Image.open(io.BytesIO(data))
    assert reopened.format == "JPEG"
    assert getattr(reopened, "n_frames", 1) == 1
    assert reopened.size == (1200, 1600)
    assert "icc_profile" not in reopened.info
    assert "comment" not in reopened.info
    assert not reopened.getexif()


@pytest.mark.parametrize("size", [(1600, 1200), (3000, 1000), (800, 600), (1000, 3000)])
def test_long_side_is_at_most_1600_and_aspect_is_kept(size: tuple[int, int]) -> None:
    out = stored(encode(Image.new("RGB", size, (90, 120, 30)), "JPEG"))

    assert max(out.size) == min(ingest.STORED_LONG_SIDE, max(size))
    expected_short = min(size) * max(out.size) / max(size)
    assert abs(min(out.size) - expected_short) <= 1


def two_frame_mpo() -> bytes:
    first = Image.new("RGB", (640, 480), RED)
    second = Image.new("RGB", (640, 480), (20, 20, 220))
    data = encode(first, "MPO", save_all=True, append_images=[second])
    assert Image.open(io.BytesIO(data)).format == "MPO"
    return data


def rgba_png_half_transparent() -> bytes:
    im = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((100, 0, 199, 99), fill=(*RED, 255))
    return encode(im, "PNG")


def gradient_16bit_png() -> bytes:
    width, height = 256, 16
    row = b"".join((x * 257).to_bytes(2, "little") for x in range(width))
    im = Image.frombytes("I;16", (width, height), row * height)
    data = encode(im, "PNG")
    assert Image.open(io.BytesIO(data)).mode in ("I;16", "I")
    return data


def palette_png_with_transparency() -> bytes:
    im = Image.new("P", (200, 100), 0)
    im.putpalette([0, 0, 0, *RED] + [0] * (256 - 2) * 3)
    ImageDraw.Draw(im).rectangle((100, 0, 199, 99), fill=1)
    return encode(im, "PNG", transparency=0)


def animated_webp() -> bytes:
    frames = [Image.new("RGB", (160, 120), c) for c in (RED, (20, 20, 220))]
    data = encode(frames[0], "WEBP", save_all=True, append_images=frames[1:], lossless=True)
    assert getattr(Image.open(io.BytesIO(data)), "n_frames", 1) == 2
    return data


def grey_png_with_rgb_icc() -> bytes:
    return encode(Image.new("L", (120, 80), 128), "PNG", icc_profile=srgb_icc())


def check_left_white_right_red(out: Image.Image) -> None:
    w, h = out.size
    assert is_white(mean_rgb(out, (5, 5, w // 2 - 5, h - 5)))
    assert is_red(mean_rgb(out, (w // 2 + 5, 5, w - 5, h - 5)))


def check_mid_grey_in_middle(out: Image.Image) -> None:
    w, h = out.size
    r, g, b = mean_rgb(out, (w // 2 - 4, 0, w // 2 + 4, h))
    assert 100 < r < 160 and abs(r - g) < 6 and abs(r - b) < 6
    assert max(mean_rgb(out, (0, 0, 8, h))) < 30


def check_all_red(out: Image.Image) -> None:
    assert is_red(mean_rgb(out, (0, 0, out.width, out.height)))


def check_all_white(out: Image.Image) -> None:
    assert is_white(mean_rgb(out, (0, 0, out.width, out.height)))


def check_grey(out: Image.Image) -> None:
    r, g, b = mean_rgb(out, (0, 0, out.width, out.height))
    assert 118 < r < 138 and abs(r - g) < 4 and abs(r - b) < 4


ACCEPTED_CASES: dict[str, tuple[Callable[[], bytes], Callable[[Image.Image], None]]] = {
    "jpeg-rgb": (lambda: encode(Image.new("RGB", (300, 200), RED), "JPEG"), check_all_red),
    "jpeg-cmyk": (lambda: encode(Image.new("CMYK", (300, 200), (0, 0, 0, 0)), "JPEG"),
                  check_all_white),
    "mpo-two-frames": (two_frame_mpo, check_all_red),
    "png-rgba": (rgba_png_half_transparent, check_left_white_right_red),
    "png-16bit": (gradient_16bit_png, check_mid_grey_in_middle),
    "png-palette-transparency": (palette_png_with_transparency, check_left_white_right_red),
    "webp-still": (lambda: encode(Image.new("RGB", (300, 200), RED), "WEBP", lossless=True),
                   check_all_red),
    "webp-animated": (animated_webp, check_all_red),
    "png-grey-with-rgb-icc": (grey_png_with_rgb_icc, check_grey),
}


@pytest.mark.parametrize("case", sorted(ACCEPTED_CASES))
def test_accepted_formats_become_one_plain_rgb_jpeg(case: str) -> None:
    build, check = ACCEPTED_CASES[case]
    data = ingest.normalise(build())

    assert set(jpeg_markers(data)) <= ALLOWED_MARKERS
    out = Image.open(io.BytesIO(data))
    assert out.format == "JPEG"
    assert out.mode == "RGB"
    assert getattr(out, "n_frames", 1) == 1
    check(out)


def truncated_jpeg() -> bytes:
    full = encode(Image.effect_noise((800, 600), 64).convert("RGB"), "JPEG", quality=95)
    return full[: len(full) // 2]


REFUSED_CASES: dict[str, tuple[Callable[[], bytes], str]] = {
    "gif": (lambda: encode(Image.new("RGB", (50, 50), RED), "GIF"), ingest.REASON_FORMAT),
    "bmp": (lambda: encode(Image.new("RGB", (50, 50), RED), "BMP"), ingest.REASON_FORMAT),
    "tiff": (lambda: encode(Image.new("RGB", (50, 50), RED), "TIFF"), ingest.REASON_FORMAT),
    "random-bytes": (lambda: bytes(range(256)) * 16, ingest.REASON_FORMAT),
    "empty": (lambda: b"", ingest.REASON_FORMAT),
    "heic-like": (lambda: b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64, ingest.REASON_FORMAT),
    "truncated-jpeg": (truncated_jpeg, ingest.REASON_UNDECODABLE),
}


@pytest.mark.parametrize("case", sorted(REFUSED_CASES))
def test_unsupported_or_broken_input_is_refused_with_a_reason(case: str) -> None:
    build, reason = REFUSED_CASES[case]
    with pytest.raises(ingest.PhotoRefused) as caught:
        ingest.normalise(build())
    assert caught.value.reason == reason
    assert isinstance(caught.value, ValueError)


def test_picture_above_the_pixel_cap_is_refused_before_decoding(
        monkeypatch: pytest.MonkeyPatch) -> None:
    data = encode(Image.new("1", (8000, 8000), 1), "PNG")
    assert 8000 * 8000 > ingest.PHOTO_MAX_PIXELS
    decoded: list[bool] = []
    real_load = ImageFile.ImageFile.load

    def spy_load(self: ImageFile.ImageFile) -> Any:
        decoded.append(True)
        return real_load(self)

    monkeypatch.setattr(ImageFile.ImageFile, "load", spy_load)
    with pytest.raises(ingest.PhotoRefused) as caught:
        ingest.normalise(data)
    assert caught.value.reason == ingest.REASON_TOO_MANY_PIXELS
    assert decoded == []


def test_ingest_leaves_global_pillow_limits_alone() -> None:
    before = Image.MAX_IMAGE_PIXELS
    ingest.normalise(phone_photo_with_metadata())
    assert Image.MAX_IMAGE_PIXELS == before


def test_ingest_writes_no_file(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    data = phone_photo_with_metadata()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    write_opens: list[str] = []
    real_open = builtins.open

    def guarded_open(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if any(flag in mode for flag in "wax+"):
            write_opens.append(f"{file!r} {mode}")
            raise AssertionError(f"ingest opened {file!r} for writing")
        return real_open(file, mode, *args, **kwargs)

    before = sorted(os.listdir(tmp_path))
    monkeypatch.setattr(builtins, "open", guarded_open)
    out = ingest.normalise(data)
    monkeypatch.setattr(builtins, "open", real_open)

    assert out[:2] == b"\xff\xd8"
    assert write_opens == []
    assert sorted(os.listdir(tmp_path)) == before


def test_photo_package_marker_imports_nothing() -> None:
    script = (
        "import json, sys\n"
        "before = set(sys.modules)\n"
        "import server.photo\n"
        "print(json.dumps(sorted(m for m in set(sys.modules) - before"
        " if m == 'server' or m.startswith('server.'))))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], env=child_env(), cwd=REPO_ROOT,
        capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    loaded = json.loads(result.stdout.strip().splitlines()[-1])
    assert loaded == ["server", "server.photo"]
