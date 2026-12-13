# SPDX-License-Identifier: AGPL-3.0-only
"""The synthetic photo generator the photo reader's tests rely on.

A reader test is only as good as its ground truth, so the generator is tested
on its own, in pure Python: with no warp and a scale of one, the mat covers
exactly the margins asked for, to the pixel; the truth comes back as four
integers; the same arguments and seed give the same bytes; and the orientation
option stores the pixels turned with an EXIF tag that turns them upright again.
"""
import io

import pytest
from PIL import Image, ImageChops, ImageOps, ImageStat

import calibration_photo_fixtures as fixtures
from server import calibration_screen

PANEL_W, PANEL_H = calibration_screen.PANEL_SIZE
MARGIN_SETS = [
    (0, 0, 0, 0),
    (1, 1, 1, 1),
    (7, 3, 0, 12),
    (5, 17, 31, 43),
    (100, 100, 100, 100),
]


def _decode(photo):
    return Image.open(io.BytesIO(photo.data)).convert("RGB")


def _panel_pixel(photo, image, x, y):
    """The photo's pixel under the centre of panel pixel (x, y)."""
    m = photo.panel_to_photo
    px = m[0] * (x + 0.5) + m[1] * (y + 0.5) + m[2]
    py = m[3] * (x + 0.5) + m[4] * (y + 0.5) + m[5]
    return image.getpixel((int(px), int(py)))


def _screen_pixel(x, y):
    return fixtures._screen_rgb().getpixel((x, y))


@pytest.mark.parametrize("mat", sorted(fixtures.MAT_COLOURS))
@pytest.mark.parametrize("margins", MARGIN_SETS)
def test_mask_is_exact_to_the_pixel(margins, mat):
    left, top, right, bottom = margins
    photo = fixtures.synthetic_photo(margins, scale=1.0, mat=mat)
    image = _decode(photo)
    colour = fixtures.MAT_COLOURS[mat]
    # Rulers run in from every edge: the ruler's line is black from the edge on,
    # so the first pixel the mat does not cover is black.
    probes = {
        "left": [((left, 120), (left - 1, 120))],
        "top": [((260, top), (260, top - 1))],
        "right": [((PANEL_W - 1 - right, 120), (PANEL_W - right, 120))],
        "bottom": [((260, PANEL_H - 1 - bottom), (260, PANEL_H - bottom))],
    }
    sizes = dict(zip(("left", "top", "right", "bottom"), margins))
    for side, pairs in probes.items():
        for visible, hidden in pairs:
            assert _panel_pixel(photo, image, *visible) == _screen_pixel(*visible), (side, visible)
            assert _screen_pixel(*visible) == (0, 0, 0)
            if sizes[side]:
                assert _panel_pixel(photo, image, *hidden) == colour, (side, hidden)


@pytest.mark.parametrize("margins", MARGIN_SETS)
def test_unmasked_panel_matches_the_real_screen_everywhere(margins):
    left, top, right, bottom = margins
    photo = fixtures.synthetic_photo(margins, scale=1.0)
    image = _decode(photo)
    m = photo.panel_to_photo
    box = (int(m[2]) + left, int(m[5]) + top, int(m[2]) + PANEL_W - right,
           int(m[5]) + PANEL_H - bottom)
    shown = image.crop(box)
    expected = fixtures._screen_rgb().crop((left, top, PANEL_W - right, PANEL_H - bottom))
    assert ImageChops.difference(shown, expected).getbbox() is None


@pytest.mark.parametrize("margins", [(40, 20, 44, 6), [1, 2, 3, 4]])
def test_truth_is_returned_as_four_integers(margins):
    photo = fixtures.synthetic_photo(margins, scale=0.5, tilt_x=5, seed=3)
    assert tuple(photo.margins) == tuple(margins)
    assert photo.margins == fixtures.Margins(*margins)
    assert all(type(value) is int for value in photo.margins)
    assert photo.margins._fields == ("left", "top", "right", "bottom")
    assert photo.size == _decode(photo).size
    assert len(photo.panel_to_photo) == 9


def test_same_arguments_and_seed_give_the_same_bytes():
    options = dict(scale=0.6, tilt_x=4.0, tilt_y=-3.0, roll=2.0, glare=0.5, blur=1.0,
                   noise=6.0, jpeg_quality=70, seed=11)
    first = fixtures.synthetic_photo((10, 20, 30, 40), **options)
    second = fixtures.synthetic_photo((10, 20, 30, 40), **options)
    other = fixtures.synthetic_photo((10, 20, 30, 40), **{**options, "seed": 12})
    assert first.data == second.data
    assert first.panel_to_photo == second.panel_to_photo
    assert first.data != other.data


def test_orientation_option_stores_the_pixels_turned_with_a_tag():
    upright = fixtures.synthetic_photo((40, 20, 44, 6), scale=0.5, jpeg_quality=95, seed=2)
    tagged = fixtures.synthetic_photo((40, 20, 44, 6), scale=0.5, jpeg_quality=95, seed=2,
                                      orientation_tag=True)
    assert tagged.mime == "image/jpeg"
    assert tagged.margins == upright.margins
    stored = Image.open(io.BytesIO(tagged.data))
    assert stored.size == (upright.size[1], upright.size[0])
    assert stored.getexif()[fixtures.EXIF_ORIENTATION_TAG] == 6
    turned = ImageOps.exif_transpose(stored).convert("RGB")
    assert turned.size == upright.size
    reference = _decode(upright)
    difference = ImageChops.difference(turned, reference).convert("L")
    assert ImageStat.Stat(difference).mean[0] < 3
