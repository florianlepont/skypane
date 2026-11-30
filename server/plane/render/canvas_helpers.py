# SPDX-License-Identifier: AGPL-3.0-only
"""Drawing helpers shared by every canvas builder: illustration load,
resize and cache, the paste-threshold mask and tight painted bounding
box, centring and right-aligning on the painted content, the dithered
paste that returns an `IllustrationPlacement`, and the legal-palette guard.

Imports neither `layout.py` nor any renderer, so the classic, landscape
and giant renderers can all use it while `layout.build_canvas` imports
them at module level.
"""
import os
import sys

from PIL import Image

from server.panel_format import IDX_BLACK, IDX_BLUE, IDX_GREEN, IDX_RED, IDX_WHITE, IDX_YELLOW
from server.plane import dither, illustrations


def _illustration_over_pixel_cap(path):
    """`True` when `path`'s PNG header declares more than
    `illustrations.ILLUSTRATION_MAX_PIXELS` pixels, or is unreadable.
    Checks only the header (`Image.open()` is lazy), never triggering a
    full decode; checks only pixel count, not the other vendor-time
    quality rules, so a live poll cycle never drops legitimate art. Never
    raises.
    """
    try:
        with Image.open(path) as img:
            width, height = img.size
            return (width * height) > illustrations.ILLUSTRATION_MAX_PIXELS
    except Exception:
        return True


def _load_illustration_safely(path, target_w):
    """Resized RGBA image loaded from `path`, degrading through `path`
    then `illustrations.generic_fallback_path()`, then `None`. Never
    raises, for any input including `None`.
    """
    candidates = []
    for candidate in (path, illustrations.generic_fallback_path()):
        if not candidate or not os.path.isfile(candidate) or candidate in candidates:
            continue
        candidates.append(candidate)

    for candidate in candidates:
        if _illustration_over_pixel_cap(candidate):
            try:
                with Image.open(candidate) as img:
                    pixel_count = img.size[0] * img.size[1]
            except Exception as exc:
                print(
                    "render: skipping illustration %s - header unreadable (%s)"
                    % (candidate, type(exc).__name__),
                    file=sys.stderr,
                )
            else:
                print(
                    "render: skipping illustration %s - %d pixels exceeds the %d-pixel cap"
                    % (candidate, pixel_count, illustrations.ILLUSTRATION_MAX_PIXELS),
                    file=sys.stderr,
                )
            continue
        try:
            return _resize_illustration(candidate, target_w)
        except Exception as exc:
            print(
                "render: skipping illustration %s - %s" % (candidate, type(exc).__name__),
                file=sys.stderr,
            )
            continue
    return None


_illustration_cache = {}
# Bounded so the long-lived companion process cannot grow it without
# limit; past the cap it is flushed and refilled.
_ILLUSTRATION_CACHE_MAX_ENTRIES = 128


def _resize_illustration(path, target_w):
    """Load a vendored per-airline illustration PNG and resize it to
    `target_w` px wide, preserving aspect ratio. Returns a fresh "RGBA"
    image, memoized on (path, mtime_ns, size, target_w).
    """
    try:
        st = os.stat(path)
        cache_key = (path, st.st_mtime_ns, st.st_size, target_w)
    except OSError:
        cache_key = None

    if cache_key is not None:
        cached = _illustration_cache.get(cache_key)
        if cached is not None:
            return cached.copy()

    with Image.open(path) as source:
        rgba = source.convert("RGBA")
        src_w, src_h = rgba.size
        target_h = max(1, round(target_w * src_h / src_w))
        resized = rgba.resize((target_w, target_h), Image.LANCZOS)

    if cache_key is not None:
        if len(_illustration_cache) >= _ILLUSTRATION_CACHE_MAX_ENTRIES:
            _illustration_cache.clear()
        _illustration_cache[cache_key] = resized
    return resized.copy()


ILLUSTRATION_ALPHA_THRESHOLD = 127
"""Alpha strictly greater than this is painted; named so
`_threshold_alpha()` and every opaque-bbox measurement use one number."""


def _threshold_alpha(resized_rgba):
    """`resized_rgba`'s alpha channel hard-thresholded to strictly binary
    (0 or 255) at `ILLUSTRATION_ALPHA_THRESHOLD`. A soft/gradient mask
    would blend palette INDEX INTEGERS during paste(), producing illegal
    in-between indices.
    """
    return resized_rgba.getchannel("A").point(
        lambda p: 255 if p > ILLUSTRATION_ALPHA_THRESHOLD else 0
    )


def _opaque_bbox(resized_rgba):
    """Tight bounding box of the pixels `draw_illustration()` will
    actually paint, in image-local coordinates. Not `Image.getbbox()` on
    the raw alpha channel: that counts the soft drop-shadow band
    (alpha 1..127) the paste threshold erases. Returns `None` when
    nothing would be painted.
    """
    return _threshold_alpha(resized_rgba).getbbox()


class IllustrationPlacement(tuple):
    """`draw_illustration()`'s return value: two absolute canvas bounding
    boxes, deliberately not the same box.

    - `rect`: the full placement rectangle of the resized source PNG,
      including transparent padding. Use for canvas-containment guards.
    - `content`: the tight bbox of pixels actually painted (see
      `_opaque_bbox()`). Use for anything that must line up with the
      aircraft as seen, above all flight-text vertical anchors. Falls
      back to `rect` when nothing is painted.

    Subclasses `tuple` as `(rect, content)` so it unpacks naturally.
    """

    __slots__ = ()

    def __new__(cls, rect, content):
        return super().__new__(cls, (rect, content))

    @property
    def rect(self):
        return self[0]

    @property
    def content(self):
        return self[1]

    def __repr__(self):
        return "IllustrationPlacement(rect=%r, content=%r)" % (self.rect, self.content)


def _left_for_centered_content(resized_rgba, center_x):
    """Paste `left` that puts the illustration's PAINTED horizontal
    midpoint on `center_x`. Not `(WIDTH - w) // 2`: horizontal transparent
    padding is asymmetric per file, which would displace the visible
    aircraft from centre. Falls back to the full rectangle when nothing
    would be painted.
    """
    local = _opaque_bbox(resized_rgba)
    if local is None:
        return round(center_x - resized_rgba.size[0] / 2)
    return round(center_x - (local[0] + local[2]) / 2)


def _left_for_right_aligned_content(resized_rgba, right_x):
    """Paste `left` that puts the illustration's PAINTED right edge on
    `right_x`, so two illustrations share one visible edge regardless of
    differing right padding. Falls back to the full rectangle.
    """
    local = _opaque_bbox(resized_rgba)
    if local is None:
        return round(right_x - resized_rgba.size[0])
    return round(right_x - local[2])


def _top_for_centered_content(resized_rgba, center_y):
    """Paste `top` that puts the illustration's PAINTED vertical midpoint
    on `center_y`. Vertical padding is asymmetric (drop-shadow band makes
    bottom exceed top), so centring the source rectangle would push the
    aircraft high. Falls back to the full rectangle.
    """
    local = _opaque_bbox(resized_rgba)
    if local is None:
        return round(center_y - resized_rgba.size[1] / 2)
    return round(center_y - (local[1] + local[3]) / 2)


def draw_illustration(canvas, resized_rgba, left, top):
    """Composite a resized illustration onto `canvas` at (`left`, `top`),
    dithered to the panel's 6-color palette. Alpha is hard-thresholded to
    strictly binary before paste() (`_threshold_alpha()`). Returns an
    `IllustrationPlacement` (see that class's docstring).
    """
    w, h = resized_rgba.size
    rgb = resized_rgba.convert("RGB")
    quantized = dither.dither_to_full_panel_palette(rgb)
    alpha = _threshold_alpha(resized_rgba)
    canvas.paste(quantized, (int(left), int(top)), mask=alpha)

    rect = (left, top, left + w, top + h)
    local = _opaque_bbox(resized_rgba)
    if local is None:
        # Nothing was painted - there is no visual content to anchor to, so
        # the full rectangle is the only meaningful answer. Never raises.
        content = rect
    else:
        content = (left + local[0], top + local[1], left + local[2], top + local[3])
    return IllustrationPlacement(rect, content)


_LEGAL_PANEL_INDICES = {IDX_BLACK, IDX_WHITE, IDX_YELLOW, IDX_RED, IDX_BLUE, IDX_GREEN}


def _assert_legal_palette(canvas, bg_idx):
    """Guard rail: every index anywhere on the panel is one of the 6 legal
    Spectra 6 panel indices, and `bg_idx` (the state's flat background
    fill) is the single most common index on the panel.

    A real illustration's own livery colors may legitimately use every
    other legal index anywhere on the canvas, so the contract is just "no
    illegal index anywhere, and the flat field is provably dominant" - not
    a spatially-scoped check.
    """
    colors = canvas.getcolors()
    idx_set = {value for _count, value in colors} if colors else set()
    illegal = idx_set - _LEGAL_PANEL_INDICES
    assert not illegal, (
        "canvas (bg_idx=%r) contains illegal palette index(es) %r - expected a subset of the 6 legal panel indices %r"
        % (bg_idx, sorted(illegal), sorted(_LEGAL_PANEL_INDICES))
    )

    counts = {value: count for count, value in colors} if colors else {}
    bg_count = counts.get(bg_idx, 0)
    other_max = max((count for value, count in counts.items() if value != bg_idx), default=0)
    assert bg_count >= other_max, (
        "canvas's state index bg_idx=%r has %d pixels, not >= the next most common index's %d pixels - "
        "the flat background field is not dominant" % (bg_idx, bg_count, other_max)
    )
