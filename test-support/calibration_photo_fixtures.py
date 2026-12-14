# SPDX-License-Identifier: AGPL-3.0-only
"""Synthetic photos of the calibration screen behind a mat, with their truth.

Every photo starts from the real calibration screen of the 7.3 inch frame
(`calibration_screen.render_canvas`). The mat is painted over the hidden
strips at known margins, the result sits on a larger sheet of mat colour (the
mat continues past the panel) and then on a neutral background, and the sheet
is put through a pinhole camera: a rotation of the panel about its centre, a
scale in photo pixels per panel pixel, and an optional glare, contrast loss,
blur, sensor noise and JPEG round trip.

The warp is drawn at a higher resolution and averaged down, as a camera
averages over each of its pixels, so a photo at a scale below one is not
aliased by the generator. The ground truth is the four margins given, in panel
pixels, whatever the warp.

No real photo is used or committed; these are the only photos in the
repository.
"""
from __future__ import annotations

import io
import math
import random
from typing import NamedTuple

from PIL import Image, ImageChops, ImageFilter

from server import calibration_screen, hardware

PANEL_W, PANEL_H = calibration_screen.PANEL_SIZE
# How far the mat continues past the panel on every side, in panel pixels.
SHEET_PAD = 100
# Colours of the things around the screen; the screen itself is black on white.
MAT_COLOURS = {"white": (244, 243, 238), "black": (22, 22, 24)}
BACKGROUND = (122, 128, 131)
# Distance of the camera from the panel's centre, in panel widths.
CAMERA_DISTANCE_WIDTHS = 3.0
JPEG_MIME = "image/jpeg"
PNG_MIME = "image/png"
EXIF_ORIENTATION_TAG = 0x0112
# The stored pixels turn upright with a quarter turn clockwise.
ORIENTATION_QUARTER_TURN_CLOCKWISE = 6


class Margins(NamedTuple):
    """Hidden pixels per side, in the order the Console fields use."""
    left: int
    top: int
    right: int
    bottom: int


class Photo(NamedTuple):
    data: bytes
    mime: str
    margins: Margins
    size: tuple[int, int]
    # Row-major 3 x 3 matrix taking panel coordinates (the corner of the
    # panel's first pixel is 0, 0) to photo coordinates.
    panel_to_photo: tuple[float, ...]


def _screen_rgb() -> Image.Image:
    profile = hardware.REGISTRY[hardware.EVALUATION_KEY]
    return calibration_screen.render_canvas(profile).convert("RGB")


def screen_with_mat(margins: Margins, mat: str = "white") -> Image.Image:
    """The panel (800 x 480, RGB) with the mat over the hidden strips."""
    colour = MAT_COLOURS[mat]
    image = _screen_rgb()
    pixels = image.load()
    left, top, right, bottom = margins
    for y in range(PANEL_H):
        for x in range(PANEL_W):
            if x < left or y < top or x >= PANEL_W - right or y >= PANEL_H - bottom:
                pixels[x, y] = colour
    return image


def _sheet(margins: Margins, mat: str, upscale: int) -> Image.Image:
    """The panel and the mat around it, enlarged by whole pixels so the mat
    edge stays exactly on a panel pixel boundary."""
    panel = screen_with_mat(margins, mat)
    sheet = Image.new("RGB", (PANEL_W + 2 * SHEET_PAD, PANEL_H + 2 * SHEET_PAD),
                      MAT_COLOURS[mat])
    sheet.paste(panel, (SHEET_PAD, SHEET_PAD))
    return sheet.resize((sheet.width * upscale, sheet.height * upscale), Image.Resampling.NEAREST)


def _multiply(a: list[float], b: list[float]) -> list[float]:
    return [sum(a[3 * r + k] * b[3 * k + c] for k in range(3)) for r in range(3) for c in range(3)]


def _invert(m: list[float]) -> list[float]:
    a, b, c, d, e, f, g, h, i = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return [
        (e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det,
        (f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det,
        (d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det,
    ]


def _rotation(tilt_x: float, tilt_y: float, roll: float) -> list[float]:
    """Rotation matrix for a turn about the horizontal axis, then the vertical
    axis, then the line of sight (all in degrees)."""
    ax, ay, az = (math.radians(v) for v in (tilt_x, tilt_y, roll))
    rx = [1, 0, 0, 0, math.cos(ax), -math.sin(ax), 0, math.sin(ax), math.cos(ax)]
    ry = [math.cos(ay), 0, math.sin(ay), 0, 1, 0, -math.sin(ay), 0, math.cos(ay)]
    rz = [math.cos(az), -math.sin(az), 0, math.sin(az), math.cos(az), 0, 0, 0, 1]
    return _multiply(rz, _multiply(ry, rx))


def _camera(scale: float, tilt_x: float, tilt_y: float, roll: float,
            centre: tuple[float, float]) -> list[float]:
    """Panel coordinates to photo coordinates: the panel's centre lands on
    `centre`, where one panel pixel is `scale` photo pixels wide."""
    distance = CAMERA_DISTANCE_WIDTHS * PANEL_W
    focal = scale * distance
    rot = _rotation(tilt_x, tilt_y, roll)
    plane = [rot[0], rot[1], 0.0, rot[3], rot[4], 0.0, rot[6], rot[7], distance]
    to_centre = [1, 0, -PANEL_W / 2, 0, 1, -PANEL_H / 2, 0, 0, 1]
    project = [focal, 0, centre[0], 0, focal, centre[1], 0, 0, 1]
    return _multiply(project, _multiply(plane, to_centre))


def _apply(m: list[float], x: float, y: float) -> tuple[float, float]:
    w = m[6] * x + m[7] * y + m[8]
    return (m[0] * x + m[1] * y + m[2]) / w, (m[3] * x + m[4] * y + m[5]) / w


def _photo_geometry(scale: float, tilt_x: float, tilt_y: float, roll: float,
                    size: tuple[int, int] | None) -> tuple[list[float], tuple[int, int]]:
    """The panel to photo matrix and the photo's size. Without a size, the
    photo is the smallest one that holds the sheet with a little room."""
    probe = _camera(scale, tilt_x, tilt_y, roll, (0.0, 0.0))
    corners = [
        _apply(probe, x, y)
        for x in (-SHEET_PAD, PANEL_W + SHEET_PAD) for y in (-SHEET_PAD, PANEL_H + SHEET_PAD)
    ]
    # Whole-pixel size and centre, so an unrotated photo at scale 1 lands the
    # panel's corner on a pixel corner.
    width = int(math.ceil(max(c[0] for c in corners) - min(c[0] for c in corners))) + 40
    height = int(math.ceil(max(c[1] for c in corners) - min(c[1] for c in corners))) + 40
    if size is not None:
        width, height = size
    return _camera(scale, tilt_x, tilt_y, roll, (width // 2, height // 2)), (width, height)


def _warp(margins: Margins, mat: str, matrix: list[float], size: tuple[int, int],
          scale: float) -> Image.Image:
    """The sheet through the camera, drawn `oversample` times larger and then
    averaged down."""
    oversample = max(1, math.ceil(1.5 / scale)) if scale < 1.5 else 1
    upscale = max(4, math.ceil(scale * oversample))
    sheet = _sheet(margins, mat, upscale)
    zoom = [oversample, 0, 0, 0, oversample, 0, 0, 0, 1]
    to_sheet = [upscale, 0, SHEET_PAD * upscale, 0, upscale, SHEET_PAD * upscale, 0, 0, 1]
    inverse = _multiply(to_sheet, _invert(_multiply(zoom, matrix)))
    norm = [v / inverse[8] for v in inverse]
    big = (size[0] * oversample, size[1] * oversample)
    out = sheet.transform(big, Image.Transform.PERSPECTIVE, norm[:8],
                          Image.Resampling.BILINEAR, fillcolor=BACKGROUND)
    if oversample > 1:
        out = out.resize(size, Image.Resampling.BOX)
    return out


def _glare(image: Image.Image, strength: float, rng: random.Random) -> Image.Image:
    """A bright haze over about a third of the picture, strongest at its
    centre, washing the black toward the haze colour."""
    w, h = image.size
    cx, cy = rng.uniform(0.2, 0.8) * w, rng.uniform(0.2, 0.8) * h
    radius = 0.33 * math.hypot(w, h) / 2
    haze = Image.radial_gradient("L").resize((int(2 * radius) + 2,) * 2, Image.Resampling.BILINEAR)
    haze = haze.point(lambda v: int(round(255 * strength * max(0.0, 1 - v / 255))))
    mask = Image.new("L", image.size, 0)
    mask.paste(haze, (int(cx - radius), int(cy - radius)))
    return Image.composite(Image.new("RGB", image.size, (255, 255, 255)), image, mask)


def _noise(image: Image.Image, sigma: float, rng: random.Random) -> Image.Image:
    """Uniform sensor noise of the given standard deviation (grey levels),
    the same on all three channels."""
    amplitude = sigma * math.sqrt(3)
    raw = Image.frombytes("L", image.size, rng.randbytes(image.width * image.height))
    grey = raw.point(lambda v: int(round(128 + (v / 127.5 - 1) * amplitude)))
    return ImageChops.add(image, Image.merge("RGB", (grey, grey, grey)), 1.0, -128)


def _degrade(image: Image.Image, *, glare: float, contrast: float, blur: float,
             noise: float, rng: random.Random) -> Image.Image:
    if glare:
        image = _glare(image, glare, rng)
    if contrast < 1.0:
        image = Image.blend(Image.new("RGB", image.size, (128, 128, 128)), image, contrast)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    if noise:
        image = _noise(image, noise, rng)
    return image


def _encode(image: Image.Image, jpeg_quality: int | None, orientation_tag: bool) -> tuple[bytes, str]:
    out = io.BytesIO()
    if orientation_tag:
        stored = image.rotate(90, expand=True)
        exif = Image.Exif()
        exif[EXIF_ORIENTATION_TAG] = ORIENTATION_QUARTER_TURN_CLOCKWISE
        stored.save(out, "JPEG", quality=jpeg_quality or 92, exif=exif.tobytes())
        return out.getvalue(), JPEG_MIME
    if jpeg_quality is not None:
        image.save(out, "JPEG", quality=jpeg_quality)
        return out.getvalue(), JPEG_MIME
    image.save(out, "PNG")
    return out.getvalue(), PNG_MIME


def photo_without_marks() -> Photo:
    """A plain grey picture: no calibration marks anywhere in it."""
    image = Image.new("RGB", (900, 1200), (128, 126, 122))
    data, mime = _encode(image, None, False)
    return Photo(data, mime, (0, 0, 0, 0), image.size, (1.0,) * 9)


def synthetic_photo(margins: Margins | tuple[int, int, int, int], *, scale: float = 0.5,
                    mat: str = "white", tilt_x: float = 0.0, tilt_y: float = 0.0,
                    roll: float = 0.0, glare: float = 0.0, contrast: float = 1.0,
                    blur: float = 0.0, noise: float = 0.0, jpeg_quality: int | None = None,
                    orientation_tag: bool = False, size: tuple[int, int] | None = None,
                    seed: int = 0) -> Photo:
    """A photo of the calibration screen behind a mat hiding `margins`.

    `scale` is photo pixels per panel pixel at the panel's centre. `tilt_x`
    turns the panel about its horizontal axis, `tilt_y` about its vertical
    axis, `roll` about the line of sight, in degrees. `glare` is the strength
    of a haze (0 to 1), `contrast` the share of the contrast kept, `blur` a
    Gaussian blur's sigma in photo pixels, `noise` a sensor noise's sigma in
    grey levels. With `jpeg_quality` the photo goes through JPEG at that
    quality and comes back as JPEG bytes, otherwise PNG bytes. With
    `orientation_tag` the pixels are stored turned a quarter turn and an EXIF
    orientation tag turns them upright again (always JPEG). The same arguments
    and seed give the same bytes.
    """
    margins = Margins(*margins)
    matrix, photo_size = _photo_geometry(scale, tilt_x, tilt_y, roll, size)
    rng = random.Random(seed)
    image = _warp(margins, mat, matrix, photo_size, scale)
    image = _degrade(image, glare=glare, contrast=contrast, blur=blur, noise=noise, rng=rng)
    data, mime = _encode(image, jpeg_quality, orientation_tag)
    return Photo(data, mime, margins, photo_size, tuple(v / matrix[8] for v in matrix))
