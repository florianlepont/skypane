# SPDX-License-Identifier: AGPL-3.0-only
"""The Display page's "look" vocabulary: every registry theme read as
three independent choices (Colour, Background, Diagonal stripe), and the
markup built on that reading.

The axes are derived from `server.themes.THEMES` itself, never from a
hand-written table, so a theme added to the registry lands in its cell
automatically. A combination with no theme is a *gap*: it is shown
disabled with a reason, never hidden and never invented. Of the
5 x 3 x 3 combinations, the ten whose stripe would be invisible (a
solid stripe on a full background, a soft stripe on a soft background) are
gaps for good: they would render like the same look without a stripe.

The posted values do not change: every control that is submitted is a
native radio carrying a real theme id (or the empty "same as
departures" signal). The three-axis picker is a script-only layer that
checks one of those radios.
"""
import json

from companion import device_scope, i18n
from companion.layout import escape_html
from server import device_config, panel_format, themes
from server.pairing import pairings

from companion.settings.form import SETTINGS_FORM_ID


COLOUR_BLACK = "black"
COLOUR_YELLOW = "yellow"
COLOUR_RED = "red"
COLOUR_GREEN = "green"
COLOUR_BLUE = "blue"
# Display order of the colour dots and the table rows.
COLOURS = (COLOUR_BLACK, COLOUR_YELLOW, COLOUR_RED, COLOUR_GREEN, COLOUR_BLUE)
_COLOUR_INDEXES = {
    COLOUR_BLACK: panel_format.IDX_BLACK,
    COLOUR_YELLOW: panel_format.IDX_YELLOW,
    COLOUR_RED: panel_format.IDX_RED,
    COLOUR_GREEN: panel_format.IDX_GREEN,
    COLOUR_BLUE: panel_format.IDX_BLUE,
}
_COLOUR_BY_INDEX = {index: colour for colour, index in _COLOUR_INDEXES.items()}

BACKGROUND_PAPER = "paper"
BACKGROUND_FULL = "full"
BACKGROUND_SOFT = "soft"
BACKGROUNDS = (BACKGROUND_PAPER, BACKGROUND_FULL, BACKGROUND_SOFT)

STRIPE_NONE = "none"
STRIPE_SOLID = "solid"
STRIPE_SOFT = "soft"
STRIPES = (STRIPE_NONE, STRIPE_SOLID, STRIPE_SOFT)

# The tables' columns, as (background, stripe) pairs, in two tables so
# each fits a phone: the looks without a stripe on a coloured background
# (and on plain paper), then the stripes on a coloured background. Plain
# paper (paper, none) is the one colourless look and sits outside the
# tables.
STYLE_COLUMN_GROUPS = (
    (
        (BACKGROUND_FULL, STRIPE_NONE),
        (BACKGROUND_SOFT, STRIPE_NONE),
        (BACKGROUND_PAPER, STRIPE_SOLID),
        (BACKGROUND_PAPER, STRIPE_SOFT),
    ),
    (
        (BACKGROUND_SOFT, STRIPE_SOLID),
        (BACKGROUND_FULL, STRIPE_SOFT),
        (BACKGROUND_FULL, STRIPE_SOLID),
        (BACKGROUND_SOFT, STRIPE_SOFT),
    ),
)
STYLE_COLUMNS = tuple(pair for group in STYLE_COLUMN_GROUPS for pair in group)

COLOUR_LABELS = {
    COLOUR_BLACK: i18n.msg("look.black", "Black"),
    COLOUR_YELLOW: i18n.msg("look.yellow", "Yellow"),
    COLOUR_RED: i18n.msg("look.red", "Red"),
    COLOUR_GREEN: i18n.msg("look.green", "Green"),
    COLOUR_BLUE: i18n.msg("look.blue", "Blue"),
}
# "Soft" rather than the registry's "Light", so the frame's look is never
# confused with the companion's own light and dark modes.
BACKGROUND_LABELS = {
    BACKGROUND_PAPER: i18n.msg("look.background_paper", "White"),
    BACKGROUND_FULL: i18n.msg("look.background_full", "Full"),
    BACKGROUND_SOFT: i18n.msg("look.background_soft", "Soft"),
}
STRIPE_LABELS = {
    STRIPE_NONE: i18n.msg("look.stripe_none", "None"),
    STRIPE_SOLID: i18n.msg("look.stripe_solid", "Solid"),
    STRIPE_SOFT: i18n.msg("look.stripe_soft", "Soft"),
}
STYLE_LABELS = {
    (BACKGROUND_FULL, STRIPE_NONE): i18n.msg("look.style_solid", "Solid"),
    (BACKGROUND_SOFT, STRIPE_NONE): i18n.msg("look.style_soft", "Soft"),
    (BACKGROUND_PAPER, STRIPE_SOLID): i18n.msg("look.style_stripe", "Stripe"),
    (BACKGROUND_PAPER, STRIPE_SOFT): i18n.msg("look.style_soft_stripe", "Soft stripe"),
    (BACKGROUND_SOFT, STRIPE_SOLID): i18n.msg("look.style_stripe_on_soft", "Stripe on soft"),
    (BACKGROUND_FULL, STRIPE_SOFT): i18n.msg("look.style_soft_stripe_on_full", "Soft stripe on full"),
    (BACKGROUND_FULL, STRIPE_SOLID): i18n.msg("look.style_stripe_on_full", "Stripe on full"),
    (BACKGROUND_SOFT, STRIPE_SOFT): i18n.msg("look.style_soft_stripe_on_soft", "Soft stripe on soft"),
}
PLAIN_PAPER_LABEL = i18n.msg("look.plain_paper", "Plain paper")
STYLE_AXIS_LABEL = i18n.msg("look.style", "Pattern")
COLOUR_AXIS_LABEL = i18n.msg("look.colour", "Main colour")
BACKGROUND_AXIS_LABEL = i18n.msg("look.background", "Background")
STRIPE_AXIS_LABEL = i18n.msg("look.diagonal_stripe", "Diagonal stripe")

REASON_STRIPE_ON_FULL = "stripe_on_full"
REASON_SOFT_ON_SOFT = "soft_on_soft"
# The registry has a theme for this combination but the frame's hardware
# cannot show one of its inks.
REASON_NO_THEME = "no_theme"
REASON_MESSAGES = {
    REASON_STRIPE_ON_FULL: i18n.msg(
        "look.same_rendering_without_solid_stripe_on_full",
        "On a full background a solid stripe is invisible: same rendering as without a stripe."),
    REASON_SOFT_ON_SOFT: i18n.msg(
        "look.same_rendering_without_stripe_on_soft",
        "A soft stripe on a soft background is invisible: same rendering as without a stripe."),
    REASON_NO_THEME: i18n.msg(
        "look.the_frame_has_no_theme_for_this_combination",
        "The frame has no theme for this combination yet."),
}
# Shown under the colour choice while it changes nothing.
COLOUR_PAPER_REASON = i18n.msg(
    "look.colour_changes_nothing_on_plain_paper",
    "On plain white paper the colour changes nothing: pick a background or a stripe first.")
GAP_CELL_TEMPLATE = i18n.msg("look.not_available", "%s: not available")
TABLE_CAPTION_TEMPLATE = i18n.msg("look.colour_and_style", "%s: colour and style")
TABLE_CAPTION_STRIPES_TEMPLATE = i18n.msg(
    "look.colour_and_style_stripes", "%s: colour and style, stripes on a background")
NOTES_HEADING = i18n.msg("look.why_some_cells_are_empty", "Why some cells are empty")

# Field names of the three script-only axis radio groups. They are
# never associated with the settings form; inside the rule form they
# are posted but ignored by the rule-add handler.
AXIS_COLOUR = "colour"
AXIS_BACKGROUND = "background"
AXIS_STRIPE = "stripe"

# How strongly a soft (dithered) ink tints white paper in a swatch: the
# panel dithers a soft field roughly halfway toward white, which reads as
# this flat tint at swatch size, where a literal stipple would only moire.
SOFT_INK_OPACITY = "0.45"


def theme_axes(theme_id):
    """`(colour, background, stripe)` for one registry theme. `colour` is
    `None` for the colourless plain-paper theme. A band theme takes its
    colour from the band; a field theme from its field.
    """
    theme = device_config.THEMES[theme_id]
    field_index = theme["departing_index"]
    if field_index == panel_format.IDX_WHITE:
        background = BACKGROUND_PAPER
    else:
        background = BACKGROUND_SOFT if theme.get("dithered") else BACKGROUND_FULL
    if "band_index" in theme:
        stripe = STRIPE_SOFT if theme.get("band_dithered") else STRIPE_SOLID
        colour = _COLOUR_BY_INDEX[theme["band_index"]]
    else:
        stripe = STRIPE_NONE
        colour = None if background == BACKGROUND_PAPER else _COLOUR_BY_INDEX[field_index]
    return colour, background, stripe


def offered_theme_ids(device=None):
    """Theme ids the device's hardware profile can show, in registry
    order. Defaults to the request's device; never raises, and a device
    with no scope offers the whole registry.
    """
    if device is None:
        device = device_scope.current_device()
    if device is None:
        return device_config.THEME_IDS
    return themes.themes_for_inks(device_scope.profile_for(device).inks)


def offered_pairing_ids(device=None):
    """Pairing ids (grey, light blue, light red, light yellow, white) the
    device's hardware profile can show, in pairing order. A pairing is a
    theme id, so the profile filter is `offered_theme_ids()` itself.
    """
    offered = set(offered_theme_ids(device))
    return tuple(pairing_id for pairing_id in pairings.PAIRINGS if pairing_id in offered)


def _cells(theme_ids=None):
    """`{(colour, background, stripe): theme_id}` for every offered theme
    (the whole registry by default); plain paper fills its cell under
    every colour, since a page with no background colour and no stripe
    looks the same whatever was picked.
    """
    cells = {}
    for theme_id in device_config.THEME_IDS if theme_ids is None else theme_ids:
        colour, background, stripe = theme_axes(theme_id)
        if colour is None:
            for any_colour in COLOURS:
                cells[(any_colour, background, stripe)] = theme_id
        else:
            cells[(colour, background, stripe)] = theme_id
    return cells


def resolve(colour, background, stripe, theme_ids=None):
    """The theme id for three choices among `theme_ids` (the whole
    registry by default), or `None` for a gap."""
    return _cells(theme_ids).get((colour, background, stripe))


def gap_reason(colour, background, stripe, theme_ids=None):
    """Why `(colour, background, stripe)` has no theme: one of the
    REASON_* keys, or `None` when it does have one. A combination the
    registry has but `theme_ids` leaves out (the hardware cannot show its
    inks) is `REASON_NO_THEME`; one the registry cannot have is an
    invisible stripe.
    """
    if resolve(colour, background, stripe, theme_ids) is not None:
        return None
    if resolve(colour, background, stripe) is not None:
        return REASON_NO_THEME
    if background == BACKGROUND_FULL and stripe == STRIPE_SOLID:
        return REASON_STRIPE_ON_FULL
    if background == BACKGROUND_SOFT and stripe == STRIPE_SOFT:
        return REASON_SOFT_ON_SOFT
    return REASON_NO_THEME


# Plain paper has no colour and no pattern of its own: it opens the solid pattern's cards.
_PLAIN_STYLE = (BACKGROUND_FULL, STRIPE_NONE)


def _style_of(theme_id):
    colour, background, stripe = theme_axes(theme_id)
    return _PLAIN_STYLE if colour is None else (background, stripe)


def style_slug(theme_id):
    """The pattern a theme's card belongs to, as an attribute value ("full-none")."""
    return "%s-%s" % _style_of(theme_id)


def style_order(theme_ids):
    """A sort key for `theme_ids`: by pattern in the patterns' own order, plain paper first,
    then in registry order."""
    patterns = list(STYLE_LABELS)
    order = {theme_id: i for i, theme_id in enumerate(theme_ids)}

    def key(theme_id):
        colour = theme_axes(theme_id)[0]
        return (patterns.index(_style_of(theme_id)), colour is not None, order[theme_id])
    return key


def style_name_html(theme_id):
    """A card's name: the colour ("Red", or "White" for plain paper), then its pattern in a span a script
    hides once the pattern row shows one pattern at a time; read whole, it is the sentence."""
    colour, background, stripe = theme_axes(theme_id)
    if colour is None:
        return escape_html(i18n.t(BACKGROUND_LABELS[BACKGROUND_PAPER]))
    return '%s<span class="look-pick__style">, %s</span>' % (
        escape_html(i18n.t(COLOUR_LABELS[colour])),
        escape_html(i18n.t(STYLE_LABELS[(background, stripe)]).lower()))


def style_select_html(theme_ids, chosen_theme_id):
    """The pattern row above the theme cards: a native select of the patterns `theme_ids`
    hold, the chosen theme's pattern selected. Hidden until a script shows it, since only a
    script shows one pattern at a time."""
    present = {_style_of(theme_id) for theme_id in theme_ids}
    chosen = _style_of(chosen_theme_id) if chosen_theme_id in theme_ids else None
    options = "".join(
        '<option value="%s-%s"%s>%s</option>' % (
            style[0], style[1], " selected" if style == chosen else "",
            escape_html(i18n.t(label)))
        for style, label in STYLE_LABELS.items() if style in present)
    return (
        '<label class="look-style-row" data-look-style-row hidden>'
        '<span class="look-style-row__label">%s</span>'
        '<select class="look-style-row__select" data-look-style-select>%s</select></label>'
    ) % (escape_html(i18n.t(STYLE_AXIS_LABEL)), options)


def look_sentence(theme_id):
    """The read-back for one theme: "Red, stripe on soft", "Black, soft",
    or "Plain paper". The comma is punctuation, not a translatable word.
    """
    colour, background, stripe = theme_axes(theme_id)
    if colour is None:
        return i18n.t(PLAIN_PAPER_LABEL)
    style = i18n.t(STYLE_LABELS[(background, stripe)])
    return "%s, %s" % (i18n.t(COLOUR_LABELS[colour]), style.lower())


def colour_hex(colour):
    return _palette_hex(_COLOUR_INDEXES[colour])


def _palette_hex(index):
    r, g, b = panel_format.PALETTE_RGB[index * 3: index * 3 + 3]
    return "#%02X%02X%02X" % (r, g, b)


def _paint_attrs(index, dithered):
    """SVG presentation attributes for one ink: its flat colour, made
    translucent over the white paper underneath when the panel dithers it.
    """
    attrs = 'fill="%s"' % escape_html(_palette_hex(index))
    if dithered and index != panel_format.IDX_WHITE:
        attrs += ' fill-opacity="%s"' % SOFT_INK_OPACITY
    return attrs


def swatch_svg(theme_id, extra_class=""):
    """A small portrait swatch of one theme: the field, plus the diagonal
    band for a band theme. Colours are SVG presentation attributes
    computed from the panel palette, never a style attribute.
    """
    theme = device_config.THEMES[theme_id]
    band_html = ""
    if "band_index" in theme:
        band_html = '<polygon points="3,32 11,32 21,0 13,0" %s></polygon>' % _paint_attrs(
            theme["band_index"], theme.get("band_dithered"))
    css_class = "look-swatch" + (" " + extra_class if extra_class else "")
    return (
        '<svg class="%s" viewBox="0 0 24 32" width="24" height="32" aria-hidden="true" '
        'focusable="false"><rect width="24" height="32" fill="%s"></rect>'
        '<rect width="24" height="32" %s></rect>%s</svg>'
    ) % (
        escape_html(css_class), escape_html(_palette_hex(panel_format.IDX_WHITE)),
        _paint_attrs(theme["departing_index"], theme.get("dithered")), band_html)


def _gap_notes(gaps):
    """The ordered, de-duplicated reasons behind a table's gaps, each
    with its footnote number."""
    numbers = {}
    for reason in gaps:
        if reason not in numbers:
            numbers[reason] = len(numbers) + 1
    return numbers


def _table_cell_html(
        field_name, colour, background, stripe, selected_theme_id, preview_src, notes, form_id,
        theme_ids=None):
    theme_id = resolve(colour, background, stripe, theme_ids)
    style_label = i18n.t(STYLE_LABELS[(background, stripe)])
    name = "%s, %s" % (i18n.t(COLOUR_LABELS[colour]), style_label.lower())
    if theme_id is None:
        reason = gap_reason(colour, background, stripe, theme_ids)
        return (
            '<td class="look-table__gap"><span class="look-table__gap-mark" aria-hidden="true">'
            "<sup>%d</sup></span>"
            '<span class="visually-hidden">%s. %s</span></td>'
        ) % (
            notes[reason], escape_html(i18n.t(GAP_CELL_TEMPLATE) % name),
            escape_html(i18n.t(REASON_MESSAGES[reason])))
    return '<td>%s</td>' % _option_html(
        field_name, theme_id, theme_id == selected_theme_id, name, preview_src(theme_id),
        form_id, extra_class="look-cell")


def _option_html(field_name, value, checked, label_text, preview_src, form_id, extra_class="", swatch=True):
    """One native radio wrapped in its label. `data-preview-src` is the
    frame preview the script shows when this radio is checked; `form_id`
    (or `None`) associates the radio with a form it is not nested in. The
    option checked at render time (the saved look) carries a `--saved`
    modifier, which keeps a quiet marker once another option is picked.
    """
    form_attr = ' form="%s"' % escape_html(form_id) if form_id else ""
    css_class = extra_class or "look-option"
    if checked:
        css_class += " %s--saved" % css_class
    swatch_html = swatch_svg(value) if swatch and value else ""
    visible = ' class="visually-hidden"' if extra_class == "look-cell" else ' class="look-option__name"'
    return (
        '<label class="%s" data-preview-src="%s">'
        '<input type="radio" name="%s" value="%s" class="visually-hidden"%s%s>'
        "%s<span%s>%s</span></label>"
    ) % (
        escape_html(css_class), escape_html(preview_src),
        escape_html(field_name), escape_html(value), form_attr,
        " checked" if checked else "",
        swatch_html, visible, escape_html(label_text))


def _style_table_html(
        field_name, columns, selected_theme_id, preview_src, notes, form_id, theme_ids, caption):
    """One colour x style table over `columns` (background, stripe pairs)."""
    head = "".join(
        '<th scope="col">%s</th>' % escape_html(i18n.t(STYLE_LABELS[pair])) for pair in columns)
    rows = []
    for colour in COLOURS:
        cells = "".join(
            _table_cell_html(
                field_name, colour, background, stripe, selected_theme_id, preview_src, notes, form_id,
                theme_ids)
            for background, stripe in columns)
        rows.append(
            '<tr><th scope="row"><svg class="look-table__ink" viewBox="0 0 12 12" width="12" '
            'height="12" aria-hidden="true" focusable="false"><circle cx="6" cy="6" r="6" '
            'fill="%s"></circle></svg><span class="look-table__colour">%s</span></th>%s</tr>' % (
                escape_html(colour_hex(colour)), escape_html(i18n.t(COLOUR_LABELS[colour])),
                cells))
    return (
        '<table class="look-table"><caption class="visually-hidden">%s</caption>'
        '<thead><tr><td></td>%s</tr></thead><tbody>%s</tbody></table>'
    ) % (escape_html(caption), head, "".join(rows))


def look_table_html(
        field_name, selected_theme_id, caption, preview_src, leading_html="", form_id=SETTINGS_FORM_ID,
        theme_ids=None):
    """The no-script picker for one usage: a colour x style table of
    native radios, one per real theme id, with every gap marked and
    explained under the table. Plain paper (and `leading_html`, e.g.
    "Same as departures") sit above it in the same radio group.

    `preview_src(theme_id)` gives each option's frame-preview URL.
    `theme_ids` limits the selectable themes (the request device's
    profile by default); the others render as explained gaps.
    """
    if theme_ids is None:
        theme_ids = offered_theme_ids()
    gaps = [
        gap_reason(colour, background, stripe, theme_ids)
        for colour in COLOURS for background, stripe in STYLE_COLUMNS
        if resolve(colour, background, stripe, theme_ids) is None]
    notes = _gap_notes(gaps)
    tables = "".join(
        _style_table_html(
            field_name, columns, selected_theme_id, preview_src, notes, form_id, theme_ids,
            i18n.t(template) % caption)
        for columns, template in zip(
            STYLE_COLUMN_GROUPS, (TABLE_CAPTION_TEMPLATE, TABLE_CAPTION_STRIPES_TEMPLATE)))
    paper_id = resolve(COLOURS[0], BACKGROUND_PAPER, STRIPE_NONE, theme_ids)
    paper_html = "" if paper_id is None else _option_html(
        field_name, paper_id, paper_id == selected_theme_id, i18n.t(PLAIN_PAPER_LABEL),
        preview_src(paper_id), form_id)
    notes_html = "".join(
        '<li><sup>%d</sup> %s</li>' % (number, escape_html(i18n.t(REASON_MESSAGES[reason])))
        for reason, number in notes.items())
    return (
        '<div class="look-table-block">'
        '<div class="look-table__options">%s%s</div>'
        '<div class="look-table__scroll">%s</div>'
        '<p class="visually-hidden">%s</p><ul class="look-table__notes">%s</ul>'
        "</div>"
    ) % (
        leading_html, paper_html,
        tables, escape_html(i18n.t(NOTES_HEADING)), notes_html)


def same_option_html(field_name, checked, label_text, form_id=SETTINGS_FORM_ID):
    """The leading "Same as departures" radio: posts the empty string,
    the clear signal `handle_post()` already understands."""
    return _option_html(field_name, "", checked, label_text, "", form_id, swatch=False)


def look_model_json(theme_ids=None):
    """Everything the picker script needs, computed here so the script
    holds no theme knowledge of its own: the valid cells, the reason
    for every gap, each theme's axes and read-back, and the ink colours.
    `theme_ids` limits the valid cells (the request device's profile by
    default).
    """
    if theme_ids is None:
        theme_ids = offered_theme_ids()
    cells = {}
    reasons = {}
    for colour in COLOURS:
        for background in BACKGROUNDS:
            for stripe in STRIPES:
                key = "%s|%s|%s" % (colour, background, stripe)
                theme_id = resolve(colour, background, stripe, theme_ids)
                if theme_id is None:
                    reasons[key] = i18n.t(
                        REASON_MESSAGES[gap_reason(colour, background, stripe, theme_ids)])
                else:
                    cells[key] = theme_id
    axes = {}
    sentences = {}
    for theme_id in device_config.THEME_IDS:
        colour, background, stripe = theme_axes(theme_id)
        axes[theme_id] = [colour or "", background, stripe]
        sentences[theme_id] = look_sentence(theme_id)
    return json.dumps({
        "cells": cells, "reasons": reasons, "axes": axes, "sentences": sentences,
        "colours": {colour: colour_hex(colour) for colour in COLOURS},
        "colourNames": {colour: i18n.t(COLOUR_LABELS[colour]) for colour in COLOURS},
        "colourReason": i18n.t(COLOUR_PAPER_REASON),
        "paper": _palette_hex(panel_format.IDX_WHITE),
        "softOpacity": SOFT_INK_OPACITY,
    }, sort_keys=True, ensure_ascii=False)


def _axis_option_html(prefix, axis, value, label_html, extra_class):
    return (
        '<label class="%s"><input type="radio" name="%s_%s" value="%s" '
        'class="visually-hidden" data-look-axis="%s">%s</label>'
    ) % (extra_class, escape_html(prefix), axis, value, axis, label_html)


def axes_html(prefix):
    """The three script-only choices: five colour dots, then the
    Background and Diagonal stripe segmented controls. The script fills
    in which options are checked or disabled, and why.
    """
    dots = "".join(
        _axis_option_html(
            prefix, AXIS_COLOUR, colour,
            '<svg class="look-dot__ink" viewBox="0 0 34 34" width="34" height="34" aria-hidden="true" '
            'focusable="false"><circle cx="17" cy="17" r="16" fill="%s"></circle></svg>'
            '<span class="visually-hidden">%s</span>' % (
                escape_html(colour_hex(colour)), escape_html(i18n.t(COLOUR_LABELS[colour]))),
            "look-dot")
        for colour in COLOURS)
    backgrounds = "".join(
        _axis_option_html(
            prefix, AXIS_BACKGROUND, background,
            '<svg class="look-seg__icon" viewBox="0 0 18 18" width="18" height="18" aria-hidden="true" '
            'focusable="false"><rect width="18" height="18" rx="3" fill="%s"></rect>'
            '<rect width="18" height="18" rx="3" fill="%s" data-look-bg-icon="%s"></rect>'
            "</svg><span>%s</span>" % (
                escape_html(_palette_hex(panel_format.IDX_WHITE)),
                escape_html(_palette_hex(panel_format.IDX_WHITE)), background,
                escape_html(i18n.t(BACKGROUND_LABELS[background]))),
            "look-seg__option")
        for background in BACKGROUNDS)
    why_id = "%s-why" % prefix
    colour_why_id = "%s-colour-why" % prefix
    stripes = "".join(
        _axis_option_html(
            prefix, AXIS_STRIPE, stripe,
            "<span>%s</span>" % escape_html(i18n.t(STRIPE_LABELS[stripe])),
            "look-seg__option")
        for stripe in STRIPES)
    return (
        '<div class="look-axes" data-look-axes>'
        '<fieldset class="look-axis" aria-describedby="%s"><legend class="look-axis__label">%s'
        ' <span class="look-axis__value" data-look-colour-name></span></legend>'
        '<div class="look-dots">%s</div>'
        '<p class="look-axis__why" id="%s" data-look-colour-why aria-live="polite"></p></fieldset>'
        '<fieldset class="look-axis"><legend class="look-axis__label">%s</legend>'
        '<div class="look-seg">%s</div></fieldset>'
        '<fieldset class="look-axis" aria-describedby="%s"><legend class="look-axis__label">%s</legend>'
        '<div class="look-seg">%s</div>'
        '<p class="look-axis__why" id="%s" data-look-why aria-live="polite"></p></fieldset>'
        "</div>"
    ) % (
        escape_html(colour_why_id), escape_html(i18n.t(COLOUR_AXIS_LABEL)), dots, escape_html(colour_why_id),
        escape_html(i18n.t(BACKGROUND_AXIS_LABEL)), backgrounds,
        escape_html(why_id), escape_html(i18n.t(STRIPE_AXIS_LABEL)), stripes, escape_html(why_id))

