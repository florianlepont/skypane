# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for the calm status screens (giant family)."""
import time

import pytest

from server import panel_format as pf
from server.plane.render.giant import icons, status

PORTRAIT = (1200, 1600)
LANDSCAPE = (800, 480)
SIZES = (PORTRAIT, LANDSCAPE)


def _ink_columns(canvas, ink, box):
    """Leftmost column inside `box` holding an ink pixel, or None."""
    x0, y0, x1, y1 = box
    px = canvas.load()
    for x in range(x0, x1):
        if any(px[x, y] == ink for y in range(y0, y1)):
            return x
    return None


def _field(kind):
    if kind == "watching":
        return pf.IDX_WHITE
    return pf.IDX_RED if kind in status.RED_KINDS else pf.IDX_BLACK


def _ink(kind):
    return pf.IDX_BLACK if kind == "watching" else pf.IDX_WHITE


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("kind", status.KINDS)
def test_every_kind_renders_with_legal_palette(kind, size):
    canvas = status.build_status(kind, size, quiet_hours_until="07:00")
    assert canvas.size == size and canvas.mode == "P"
    colors = {value for _count, value in canvas.getcolors()}
    assert colors == {_field(kind), _ink(kind)}


@pytest.mark.parametrize("size", SIZES)
def test_watching_is_black_on_white_only(size):
    colors = {value for _count, value in status.build_status("watching", size).getcolors()}
    assert colors == {pf.IDX_WHITE, pf.IDX_BLACK}


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("kind", status.RED_KINDS)
def test_screens_asking_to_act_are_solid_red_with_white_ink(kind, size):
    canvas = status.build_status(kind, size)
    assert {value for _count, value in canvas.getcolors()} == {pf.IDX_RED, pf.IDX_WHITE}
    assert canvas.getpixel((size[0] - 2, size[1] // 2)) == pf.IDX_RED
    assert canvas.tobytes() == status.build_status(kind, size, flat=True).tobytes()


@pytest.mark.parametrize("size", SIZES)
def test_updating_flat_variant_has_exactly_two_colours(size):
    flat = status.build_status("updating", size, flat=True)
    assert {value for _count, value in flat.getcolors()} == {pf.IDX_WHITE, pf.IDX_BLACK}
    assert status.build_status("updating", size).tobytes() != flat.tobytes()


@pytest.mark.parametrize("size", SIZES)
def test_battery_empty_is_a_pure_function_of_size(size):
    first = status.build_status("battery_empty", size)
    again = status.build_status(
        "battery_empty", size, quiet_hours_until="09:30", source_fault=True,
        battery_low=True, runway_id="06-24")
    assert first.tobytes() == again.tobytes()


@pytest.mark.parametrize("size", SIZES)
def test_text_is_flush_left_at_the_margin(size):
    geom = status._geometry(size)
    canvas = status.build_status("display_off", size, flat=True)
    # Giant lines: from the top of the lettering slot to the body.
    box = (0, geom.giant_top, size[0], geom.giant_bottom)
    left = _ink_columns(canvas, pf.IDX_WHITE, box)
    # Ink starts at the margin, give or take a pixel of rounding.
    assert abs(left - geom.margin) <= 1


def test_portrait_margin_is_110_and_landscape_margin_is_33():
    assert status._geometry(PORTRAIT).margin == 110
    assert status._geometry(LANDSCAPE).margin == 33
    assert status._geometry(LANDSCAPE).icon_h == 115
    assert status._geometry(PORTRAIT).icon_h == 240


@pytest.mark.parametrize("size", SIZES)
def test_giant_lines_stay_inside_the_margins(size):
    geom = status._geometry(size)
    for kind in ("no_connection", "updating", "retired", "watching"):
        canvas = status.build_status(kind, size, flat=True)
        ink = pf.IDX_WHITE
        if kind == "watching":
            canvas = status.build_status(kind, size)
            ink = pf.IDX_BLACK
        px = canvas.load()
        for x in list(range(0, geom.margin - 1)) + list(range(size[0] - geom.margin + 1, size[0])):
            assert all(px[x, y] != ink for y in range(geom.giant_top, geom.giant_bottom))


def test_quiet_hours_body_needs_a_time():
    with_time = status.build_status("quiet_hours", PORTRAIT, quiet_hours_until="07:00")
    without = status.build_status("quiet_hours", PORTRAIT)
    assert with_time.tobytes() != without.tobytes()
    assert status._body_lines("quiet_hours", "3", None) == ()
    assert status._body_lines("quiet_hours", "3", "07:00") == ("Retour à 07:00",)


def test_watching_screen_names_no_runway():
    from server import display_labels
    one = status.build_status("watching", PORTRAIT, runway_id="3")
    assert one.tobytes() == status.build_status("watching", PORTRAIT, runway_id="06-24").tobytes()
    assert status._body_lines("watching", "3", None) == ("Le prochain avion s'affichera ici.",)
    assert status._body_lines("watching", display_labels.NO_LOCATION_DISPLAY_ID, None) == (
        "Choisissez un lieu dans l'app SkyPane.",)


@pytest.mark.parametrize("size", SIZES)
def test_an_accent_does_not_move_a_giant_line(size):
    # "MISE / À JOUR" and "HORS / LIGNE": the second line's cap top sits at the
    # same height whether or not it starts with an accented capital, so the
    # gap between the lines never widens.
    geom = status._geometry(size)
    tops = []
    for kind in ("updating", "no_connection"):
        canvas = status.build_status(kind, size, flat=True)
        x0 = geom.margin + round(size[0] * 0.03)
        column = [canvas.getpixel((x, y)) == pf.IDX_WHITE
                  for y in range(geom.giant_top - 40, geom.giant_bottom)
                  for x in (x0,)]
        tops.append(column.index(True))
    assert abs(tops[0] - tops[1]) <= 2


def test_status_marks_change_the_picture():
    for size in SIZES:
        plain = status.build_status("watching", size)
        assert status.build_status("watching", size, battery_low=True).tobytes() != plain.tobytes()
        assert status.build_status("watching", size, source_fault=True).tobytes() != plain.tobytes()


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        status.build_status("pairing", PORTRAIT)


@pytest.mark.parametrize("kind", sorted(icons.ICONS))
def test_icons_are_binary_clean_masks_of_the_requested_height(kind):
    mask = icons.icon_mask(kind, 120)
    assert {v for _c, v in mask.getcolors()} == {0, 255}
    assert 112 <= mask.height <= 124
    assert mask.getbbox() == (0, 0, mask.width, mask.height)


def test_icon_edges_are_not_stair_stepped():
    # A scaled ring has the same ink area as the ideal annulus within a few
    # percent; nearest-neighbour upscaling of the 76px glyph would not keep
    # the stroke width.
    mask = icons.icon_mask("display_off", 120)
    area = sum(1 for v in mask.getdata() if v)
    assert 3000 < area < 4200


def test_rendering_all_screens_is_fast():
    start = time.monotonic()
    for kind in status.KINDS:
        for size in SIZES:
            status.build_status(kind, size, quiet_hours_until="07:00")
    assert time.monotonic() - start < 10


# --- dispatch through layout.build_canvas ---------------------------------

HOLD_STATES = ("empty", "quiet_hours", "display_off", "battery_empty")
_KIND = {"empty": "watching"}


def _build(state, **kwargs):
    from server.plane.render import layout
    return layout.build_canvas(None, state, **kwargs)


@pytest.mark.parametrize("state", HOLD_STATES)
def test_giant_layout_hold_states_use_the_calm_screens(state):
    from server.plane.render import layout
    kind = _KIND.get(state, state)
    got = layout.build_canvas(None, state, layout="b", quiet_hours_until="07:00")
    assert got.tobytes() == status.build_status(kind, PORTRAIT, quiet_hours_until="07:00").tobytes()


def test_empty_with_layout_b_equals_watching():
    assert _build("empty", layout="b").tobytes() == status.build_status("watching", PORTRAIT).tobytes()


@pytest.mark.parametrize("state", HOLD_STATES)
@pytest.mark.parametrize("layout_id", [None, "classic"])
def test_classic_and_no_layout_keep_the_legacy_bytes(state, layout_id):
    from server.plane.render import hold_screens
    legacy = {
        "empty": hold_screens._build_empty_canvas,
        "quiet_hours": hold_screens._build_quiet_hours_canvas,
        "display_off": hold_screens._build_display_off_canvas,
        "battery_empty": hold_screens._build_battery_empty_canvas,
    }[state]()
    assert _build(state, layout=layout_id).tobytes() == legacy.tobytes()


@pytest.mark.parametrize("layout_id", ["a", "b", "c", "a_diagonal"])
def test_battery_empty_ignores_every_other_argument(layout_id):
    plain = _build("battery_empty", layout=layout_id)
    noisy = _build(
        "battery_empty", layout=layout_id, theme_id="blue_light", runway_id="06-24",
        source_fault=True, battery_low=True, quiet_hours_until="09:00", state_dir="/nonexistent",
        route={"airline_name": "Air France"})
    assert plain.tobytes() == noisy.tobytes()


def test_landscape_profile_hold_states_use_the_landscape_screens():
    import server.hardware as hardware
    from server.plane.render import layout
    profile = hardware.get_profile(hardware.SIM_LANDSCAPE_KEY, {hardware.SIM_ENV_VAR: "1"})
    got = layout.build_canvas(None, "display_off", profile=profile, layout="b")
    assert got.tobytes() == status.build_status("display_off", LANDSCAPE).tobytes()
    classic = layout.build_canvas(None, "display_off", profile=profile)
    assert classic.tobytes() != got.tobytes()


def test_retired_image_is_the_calm_screen():
    import server.hardware as hardware
    from server.pairing import image as pairing_image
    legacy = hardware.get_profile(hardware.LEGACY_KEY)
    packed = pairing_image.render_retired_image(legacy)
    assert packed == pairing_image._pack(status.build_retired(PORTRAIT))
    assert status.build_retired(PORTRAIT).tobytes() == status.build_status("retired", PORTRAIT).tobytes()


def test_retired_body_sends_the_owner_to_an_administrator():
    # Only an administrator can bring a retired frame back, from the Console the owner
    # cannot open, so the screen names who to ask, like the companion's notice.
    assert status.RETIRED_BODY_LINES == ("Contactez votre administrateur.",)