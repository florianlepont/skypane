# SPDX-License-Identifier: AGPL-3.0-only
"""Band, top labels, and the two canvas builders (`build_canvas`/
`render_panel`) that assemble a whole panel: the diagonal band and top-row
labels, then the main/previous aircraft illustrations and their text
blocks, dispatching to `hold_screens.py` for every non-active-flight state
and to the giant and landscape renderers.

The illustration and palette-guard helpers live in `canvas_helpers.py` and
are re-exported here under their historical names. This module imports the
renderers it dispatches to; none of them imports it back.
"""
import dataclasses

from PIL import Image, ImageDraw

from server import device_config, hardware, screen_layouts, themes, visible_window
from server import panel_format as pf
from server.panel_format import HEIGHT, WIDTH
from server.plane import dither, illustrations
from server.plane.render import giant, glyphs, hold_screens, landscape, style, text
from server.plane.render.canvas_helpers import (  # noqa: F401
    _ILLUSTRATION_CACHE_MAX_ENTRIES,
    _LEGAL_PANEL_INDICES,
    ILLUSTRATION_ALPHA_THRESHOLD,
    IllustrationPlacement,
    _assert_legal_palette,
    _illustration_cache,
    _illustration_over_pixel_cap,
    _left_for_centered_content,
    _left_for_right_aligned_content,
    _load_illustration_safely,
    _opaque_bbox,
    _resize_illustration,
    _threshold_alpha,
    _top_for_centered_content,
    draw_illustration,
)
from server.plane.render.giant import status


def draw_diagonal_band(canvas, band_idx, dithered=False):
    """Paint the diagonal trapezoid band onto `canvas` in `band_idx`'s
    colour (flat or dithered toward White). Must be called before any
    text/illustration drawing so the band sits behind them. Geometry: see
    the `style.BAND_*_FRAC` constants.
    """
    w, h = canvas.size
    poly = [
        (style.BAND_TOP_LEFT_FRAC * w, 0), (style.BAND_TOP_RIGHT_FRAC * w, 0),
        (style.BAND_BOT_RIGHT_FRAC * w, h), (style.BAND_BOT_LEFT_FRAC * w, h),
    ]
    if dithered:
        band_fill = dither.dithered_state_background(band_idx)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon(poly, fill=255)
        canvas.paste(band_fill, (0, 0), mask)
    else:
        ImageDraw.Draw(canvas).polygon(poly, fill=band_idx)


def draw_top_labels(
    canvas, state, ink_idx, bg_idx, weight, runway_id=device_config.DEFAULT_RUNWAY_ID, band_theme=False
):
    """Top row: state label (top-left) and runway tag (top-right), at
    `style.MARGIN` inset, tracked with `style.LABEL_TRACKING_PX`. Screen-
    preview-validated only, never checked against real Spectra 6 ink.
    Tag's start x is pre-computed from `text._tracked_text_width()` (no
    Pillow `anchor="ra"` for tracked text) to end flush at
    `WIDTH - style.MARGIN`.

    `band_theme`: state label absorbs a direction word plus the tag's
    airport-code half; the tag shrinks to the runway-part half to clear
    the diagonal band. Both halves come from
    `style.runway_tag_text(runway_id)`'s `.partition(" · ")`.
    """
    draw = ImageDraw.Draw(canvas)
    label_font = text._role_font(style.STATE_LABEL_FONT, weight)
    tag_font = text._role_font(style.TOP_TAG_FONT, weight)
    full_tag = style.runway_tag_text(runway_id)

    if band_theme:
        airport_code, _sep, runway_part = full_tag.partition(" · ")
        label_parts = (style.STATE_LABEL_TEXT[state], style._BAND_TOP_LABEL_DIRECTION[state], airport_code)
        label_text = " ".join(part for part in label_parts if part)
        tag_text = runway_part
    else:
        label_text = style.STATE_LABEL_TEXT[state]
        tag_text = full_tag

    # Looser guard, not the strict safe-box: glyph metrics can carry a
    # 1-2px negative bearing at these small sizes. Uses
    # text._tracked_text_bbox(), not draw.textbbox(), which would
    # under-report a tracked run's width.
    label_bbox = text._tracked_text_bbox(label_font, (style.MARGIN, style.MARGIN), label_text, style.LABEL_TRACKING_PX)
    style._assert_within_canvas(label_bbox, "state label")
    text.draw_tracked_text(draw, (style.MARGIN, style.MARGIN), label_text, label_font, ink_idx, tracking=style.LABEL_TRACKING_PX)

    tag_width = text._tracked_text_width(tag_font, tag_text, style.LABEL_TRACKING_PX)
    tag_x = WIDTH - style.MARGIN - tag_width
    tag_bbox = text._tracked_text_bbox(tag_font, (tag_x, style.MARGIN), tag_text, style.LABEL_TRACKING_PX)
    style._assert_within_canvas(tag_bbox, "top-right tag")
    text.draw_tracked_text(draw, (tag_x, style.MARGIN), tag_text, tag_font, ink_idx, tracking=style.LABEL_TRACKING_PX)


def _build_active_canvas(
    flight, state, route=None, previous_flight=None, previous_route=None, previous_state=None,
    theme_id=device_config.DEFAULT_THEME_ID, runway_id=device_config.DEFAULT_RUNWAY_ID,
    source_fault=False, battery_low=False, state_dir=None,
):
    """Build the departing/arriving/overhead two-flight poster canvas.

    `battery_low`/`source_fault`: when True, draw the bottom-left
    battery-low icon / bottom-centre source-fault badge in the state's
    own ink, via `style.state_ink_index()` so neither can use an illegal
    index.

    `state_dir`: forwarded to both `illustrations.select_illustration()`
    calls below, so an illustration override placed under this cycle's
    state dir reaches the rendered canvas. `None` means vendored-only.
    """
    if state not in style.STATE_BACKGROUND:
        raise ValueError("unknown state %r (expected 'departing', 'arriving', 'overhead', or 'empty')" % (state,))
    bg_idx = style.state_background_index(state, theme_id=theme_id)
    fg_idx = style.state_ink_index(state, theme_id=theme_id)

    # Dithering and text weight are theme properties, not derivable from
    # bg_idx alone - see THEMES' own module comment in device_config.py.
    normalised_theme_id = device_config.normalise_theme_id(theme_id)
    theme_dithered = device_config.theme_dithered(normalised_theme_id)
    weight = device_config.theme_weight(normalised_theme_id)

    is_band_theme = device_config.theme_is_band(normalised_theme_id)
    band_idx = device_config.theme_band_index(normalised_theme_id) if is_band_theme else None
    band_dithered_flag = device_config.theme_band_dithered(normalised_theme_id) if is_band_theme else False

    # Dithering toward White is the only way to lighten a fixed physical
    # ink that reads too dark/saturated at full-panel coverage; themes
    # with `dithered: False` get a flat fill instead.
    canvas = dither.dithered_state_background(bg_idx) if theme_dithered else pf.new_canvas(bg_idx)

    # Band painted first so illustrations occlude it naturally.
    if is_band_theme:
        draw_diagonal_band(canvas, band_idx, dithered=band_dithered_flag)

    # The frame outline is no longer drawn, but style.FRAME_INSET_FRAC
    # still feeds inner_width and glyphs.draw_source_fault_badge()'s
    # bottom anchor.

    draw_top_labels(canvas, state, fg_idx, bg_idx, weight, runway_id=runway_id, band_theme=is_band_theme)

    # Main flight: current detection, always nose-left.
    inner_width = WIDTH * (1 - 2 * style.FRAME_INSET_FRAC)
    main_w = round(inner_width * style.MAIN_ILLUSTRATION_WIDTH_FRAC)

    main_path = illustrations.select_illustration(route, flight.get("aircraft_type"), state_dir=state_dir)
    main_placement = None
    main_resized = _load_illustration_safely(main_path, main_w)
    if main_resized is not None:
        main_left = _left_for_centered_content(main_resized, WIDTH / 2)
        main_top = _top_for_centered_content(main_resized, HEIGHT * style.MAIN_ILLUSTRATION_CENTER_Y_FRAC)
        main_placement = draw_illustration(canvas, main_resized, main_left, main_top)
        style._assert_within_canvas(main_placement.rect, "main aircraft illustration")
        text.draw_main_text_block(canvas, flight, state, route, main_placement, fg_idx, bg_idx, weight, band_idx=band_idx)

    # Previous flight: the detection immediately preceding this one.
    if previous_flight is not None and main_placement is not None:
        prev_path = illustrations.select_illustration(previous_route, (previous_flight or {}).get("aircraft_type"), state_dir=state_dir)
        # SIZE derives from `.rect` (constant per file), not `.content`,
        # so it does not depend on which airline is in the main slot.
        main_rect = main_placement.rect
        prev_w = round((main_rect[2] - main_rect[0]) * style.PREVIOUS_ILLUSTRATION_WIDTH_FRAC)
        prev_resized = _load_illustration_safely(prev_path, prev_w)
        if prev_resized is not None:
            # POSITION is anchored to painted pixels: right-aligned to
            # the main illustration's visible right edge, centred on
            # PREVIOUS_ILLUSTRATION_CENTER_Y_FRAC.
            prev_left = _left_for_right_aligned_content(prev_resized, main_placement.content[2])
            prev_top = _top_for_centered_content(prev_resized, HEIGHT * style.PREVIOUS_ILLUSTRATION_CENTER_Y_FRAC)
            prev_placement = draw_illustration(canvas, prev_resized, prev_left, prev_top)
            style._assert_within_canvas(prev_placement.rect, "previous aircraft illustration")
            text.draw_previous_text_block(canvas, previous_flight, previous_state, previous_route, prev_placement, fg_idx, bg_idx, weight, band_idx=band_idx)

    # The source-fault badge, drawn last so it sits on top of everything
    # else, using the state's own resolved ink index.
    if source_fault:
        glyphs.draw_source_fault_badge(canvas, fg_idx, weight=weight)

    if battery_low:
        glyphs.draw_battery_icon(canvas, ImageDraw.Draw(canvas), fg_idx)

    # Guard rail: every index on the panel is legal, and the flat
    # background field is provably dominant.
    _assert_legal_palette(canvas, bg_idx)

    return canvas


_GIANT_ACTIVE_STATES = ("departing", "arriving", "overhead")


def _giant_supports(size, layout_id):
    return giant.supports(size, layout_id)


def _build_giant_canvas(size, layout_id, flight, state, route, theme_id, state_dir, source_fault, battery_low):
    """The giant-lettering canvas for an active flight."""
    return giant.build_canvas(
        size, layout_id, flight, state, route=route, theme_id=theme_id, state_dir=state_dir,
        source_fault=source_fault, battery_low=battery_low)


def _hold_kind(flight, state):
    """The status-screen kind for a hold state, or None for an active flight.
    Priority as the legacy dispatch: battery empty, display off, quiet hours,
    then the watching screen (no flight, or state "empty")."""
    if state in ("battery_empty", "display_off", "quiet_hours"):
        return state
    if flight is None or state == "empty":
        return "watching"
    return None


def _giant_hold_canvas(size, layout_id, flight, state, runway_id, source_fault, battery_low, quiet_hours_until):
    """The calm status canvas for a hold state under a giant layout, or None
    when the layout is not giant, the state is an active flight, or the family
    has no screens for `size`."""
    kind = _hold_kind(flight, state)
    if kind is None or layout_id is None or not screen_layouts.is_giant_layout(layout_id):
        return None
    if not _giant_supports(size, layout_id):
        return None
    if kind == "battery_empty":
        return status.build_status(kind, size)
    return status.build_status(
        kind, size, quiet_hours_until=quiet_hours_until, source_fault=source_fault,
        battery_low=battery_low, runway_id=runway_id)


def build_canvas(
    flight, state, route=None, previous_flight=None, previous_route=None, previous_state=None,
    theme_id=device_config.DEFAULT_THEME_ID, runway_id=device_config.DEFAULT_RUNWAY_ID,
    source_fault=False, battery_low=False, quiet_hours_until=None, state_dir=None,
    profile=None, layout=None,
):
    """Pre-pack "P"-mode canvas for `flight` in `state` ("departing" /
    "arriving" / "empty" / "quiet_hours" / "display_off" /
    "battery_empty"). Public so callers never reach into private render
    state.

    `route`: a full or airline-only route, `None` on a miss or for the
    empty state. `theme_id`/`runway_id`: registry ids, degrading to the
    default when unrecognised. `source_fault`: only when every ADS-B
    source has failed. `quiet_hours_until` ("HH:MM") applies only to
    `state == "quiet_hours"`. `state_dir`: forwarded to
    `_build_active_canvas()` only - the hold-screen builders in
    `hold_screens.py` (`_build_battery_empty_canvas`/
    `_build_display_off_canvas`/`_build_quiet_hours_canvas`/
    `_build_empty_canvas`) draw no illustration and never consult it.

    `profile`: a `hardware.HardwareProfile`. `None` (the default) is the
    legacy portrait path, unchanged. Otherwise the theme falls back to the
    default when the profile's inks cannot show it (nothing stored is
    rewritten) and the profile's layout family picks the renderer; a
    landscape profile renders natively at the profile's size.

    A profile with a `visible_window` draws the whole screen at the size of
    that window and pastes it into the panel-sized canvas (the strips a mat
    hides repeat the screen's edge), so nothing is drawn behind the mat.

    `layout`: a screen layout id. `None` or `"classic"` is the unchanged
    legacy picture. A giant layout id (normalised; an unknown id becomes the
    default layout, never a path or module name) draws an active flight in
    the giant-lettering family, with the colour pairing of `theme_id`; the
    hold states (watching, quiet hours, display off, battery empty) draw the
    calm status screens of `giant.status`, which ignore the theme. A giant
    layout on a canvas size the family has no compositor for draws the
    classic picture.

    `"display_off"`/`"quiet_hours"`/`"empty"` are always White/Black.
    `"battery_empty"` ignores every other argument: its bytes/hash must
    stay constant for the whole parked episode.
    """
    if profile is not None and profile.visible_window is not None:
        window = profile.visible_window
        drawn = build_canvas(
            flight, state, route=route, previous_flight=previous_flight,
            previous_route=previous_route, previous_state=previous_state, theme_id=theme_id,
            runway_id=runway_id, source_fault=source_fault, battery_low=battery_low,
            quiet_hours_until=quiet_hours_until, state_dir=state_dir, layout=layout,
            profile=dataclasses.replace(
                profile, width=window.width, height=window.height, visible_window=None))
        return visible_window.place(drawn, (profile.width, profile.height), window)
    layout_id = None if layout is None else screen_layouts.normalise_layout_id(layout)
    giant_active = (
        layout_id is not None and screen_layouts.is_giant_layout(layout_id)
        and flight is not None and state in _GIANT_ACTIVE_STATES)
    if profile is not None:
        theme_id = themes.theme_or_default(theme_id, profile.inks)
        size = (profile.width, profile.height)
        held = _giant_hold_canvas(
            size, layout_id, flight, state, runway_id, source_fault, battery_low, quiet_hours_until)
        if held is not None:
            return held
        if giant_active and _giant_supports(size, layout_id):
            return _build_giant_canvas(
                size, layout_id, flight, state, route, theme_id, state_dir, source_fault, battery_low)
        if profile.layout_family == hardware.LAYOUT_LANDSCAPE:
            return landscape.build_landscape_canvas(
                profile, flight, state, route=route, previous_flight=previous_flight,
                previous_route=previous_route, previous_state=previous_state,
                theme_id=theme_id, runway_id=runway_id, source_fault=source_fault,
                battery_low=battery_low, quiet_hours_until=quiet_hours_until,
                state_dir=state_dir)
    if profile is None:
        held = _giant_hold_canvas(
            (WIDTH, HEIGHT), layout_id, flight, state, runway_id, source_fault, battery_low,
            quiet_hours_until)
        if held is not None:
            return held
    if giant_active and profile is None:
        return _build_giant_canvas(
            (WIDTH, HEIGHT), layout_id, flight, state, route, theme_id, state_dir, source_fault, battery_low)
    if state == "battery_empty":
        return hold_screens._build_battery_empty_canvas()
    if state == "display_off":
        return hold_screens._build_display_off_canvas(source_fault=source_fault, battery_low=battery_low)
    if state == "quiet_hours":
        return hold_screens._build_quiet_hours_canvas(
            quiet_hours_until=quiet_hours_until, source_fault=source_fault, battery_low=battery_low)
    if flight is None or state == "empty":
        return hold_screens._build_empty_canvas(
            runway_id=runway_id, source_fault=source_fault, battery_low=battery_low)
    return _build_active_canvas(
        flight,
        state,
        route=route,
        previous_flight=previous_flight,
        previous_route=previous_route,
        previous_state=previous_state,
        theme_id=theme_id,
        runway_id=runway_id,
        source_fault=source_fault,
        battery_low=battery_low,
        state_dir=state_dir,
    )


def render_panel(
    flight, state, route=None, previous_flight=None, previous_route=None, previous_state=None,
    theme_id=device_config.DEFAULT_THEME_ID, runway_id=device_config.DEFAULT_RUNWAY_ID,
    source_fault=False, battery_low=False, quiet_hours_until=None,
):
    """Return a packed 960,000-byte panel for `flight` in `state`
    ("departing" / "arriving" / "overhead" / "empty" / "quiet_hours" / "display_off" /
    "battery_empty"). All other arguments pass straight through to
    `build_canvas()` - see its docstring for the full contract.
    """
    canvas = build_canvas(
        flight,
        state,
        route=route,
        previous_flight=previous_flight,
        previous_route=previous_route,
        previous_state=previous_state,
        theme_id=theme_id,
        runway_id=runway_id,
        source_fault=source_fault,
        battery_low=battery_low,
        quiet_hours_until=quiet_hours_until,
    )
    return pf.pack_panel(canvas)
