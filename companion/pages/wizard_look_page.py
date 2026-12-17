# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's "Choose a style" and "Choose a colour" pages.

Each is a grid of picture tiles over native radios inside one form, so the
choice saves with scripts blocked: the four screen layouts in two columns,
then the five colours, each drawn in the chosen layout, in three columns.
The pictures are the server's own frame previews for the frame in scope.

Pure markup: the ids come from the fixed lists below, the error is one of
this module's messages.
"""
from companion import i18n, layout, theme_preview
from companion.pages import wizard_shell

STYLE_ROUTE = "/start/style"
COLOUR_ROUTE = "/start/colour"
STYLE_STEP = 8
COLOUR_STEP = 9
LAYOUT_FIELD = "layout"
COLOUR_FIELD = "theme"

# The layouts the wizard offers, in page order; every id is a
# `server.screen_layouts` layout.
LAYOUTS = (
    ("classic", i18n.msg("wizard.style_classic", "Classic")),
    ("a", i18n.msg("wizard.style_a", "Nose and tail")),
    ("b", i18n.msg("wizard.style_b", "Whole aircraft")),
    ("c", i18n.msg("wizard.style_c", "Letters on top")),
)
# The colours, in page order; every id is a pairing, which is a theme id.
COLOURS = (
    ("white", i18n.msg("wizard.colour_white", "White")),
    ("grey", i18n.msg("wizard.colour_grey", "Grey")),
    ("blue_light", i18n.msg("wizard.colour_blue", "Light blue")),
    ("red_light", i18n.msg("wizard.colour_red", "Light red")),
    ("yellow_light", i18n.msg("wizard.colour_yellow", "Light yellow")),
)
LAYOUT_IDS = tuple(layout_id for layout_id, _name in LAYOUTS)
COLOUR_IDS = tuple(colour_id for colour_id, _name in COLOURS)

STYLE_TITLE = i18n.msg("wizard.style_title", "Choose a style")
COLOUR_TITLE = i18n.msg("wizard.colour_title", "Choose a colour")
CONTINUE = i18n.msg("wizard.look_continue", "Continue")
PREVIEW_ALT = i18n.msg("wizard.look_preview_alt", "Preview: %s")
INVALID = i18n.msg("wizard.look_invalid", "Pick one of the pictures.")
UNAVAILABLE = i18n.msg(
    "wizard.look_unavailable", "That did not work. Try again in a moment.")

_ERROR_ID = "wizard-look-error"


def _tile(field, value, name, checked, src):
    escape = layout.escape_html
    return (
        '<label class="wizard-tile"><input type="radio" name="%s" value="%s"%s>'
        '<img src="%s" alt="%s" loading="lazy"><span>%s</span></label>'
    ) % (
        field, escape(value), " checked" if checked else "", escape(src),
        escape(i18n.t(PREVIEW_ALT) % name), escape(name))


def _form(route, title, columns, tiles, error):
    """The title, then the form: the tiles, the error if any, Continue."""
    escape = layout.escape_html
    error_html = "" if error is None else (
        '<p class="field-error" id="%s" role="alert">%s</p>' % (
            _ERROR_ID, escape(i18n.t(error))))
    body = (
        '<header class="wizard-head"><h1 class="page-title">%s</h1></header>'
        '<form class="wizard-look" method="post" action="%s">%s'
        '<fieldset class="wizard-tiles wizard-tiles--%d"%s><legend class="visually-hidden">'
        '%s</legend>%s</fieldset>%s'
        '<button type="submit" class="btn btn--primary">%s</button></form>'
    ) % (
        escape(i18n.t(title)), route, layout.csrf_field(), columns,
        "" if error is None else ' aria-describedby="%s"' % _ERROR_ID,
        escape(i18n.t(title)), "".join(tiles), error_html, escape(i18n.t(CONTINUE)))
    return body


def render_style(ui_theme, back_href, chosen_layout, colour_id, error=None):
    """The style page: the four layouts drawn in the frame's colour
    `colour_id`, `chosen_layout` checked."""
    tiles = [
        _tile(LAYOUT_FIELD, layout_id, i18n.t(name), layout_id == chosen_layout,
              theme_preview.frame_preview_src(
                  colour_id, theme_preview.FRAME_PREVIEW_STATE_DEPARTING,
                  theme_preview.FRAME_PREVIEW_SIZE_SMALL, layout=layout_id))
        for layout_id, name in LAYOUTS]
    body = _form(STYLE_ROUTE, STYLE_TITLE, 2, tiles, error)
    return wizard_shell.document(i18n.t(STYLE_TITLE), body, STYLE_STEP, ui_theme, back_href)


def render_colour(ui_theme, back_href, layout_id, chosen_colour, error=None):
    """The colour page: the five colours drawn in `layout_id`,
    `chosen_colour` checked."""
    tiles = [
        _tile(COLOUR_FIELD, colour_id, i18n.t(name), colour_id == chosen_colour,
              theme_preview.frame_preview_src(
                  colour_id, theme_preview.FRAME_PREVIEW_STATE_DEPARTING,
                  theme_preview.FRAME_PREVIEW_SIZE_SMALL, layout=layout_id))
        for colour_id, name in COLOURS]
    body = _form(COLOUR_ROUTE, COLOUR_TITLE, 3, tiles, error)
    return wizard_shell.document(i18n.t(COLOUR_TITLE), body, COLOUR_STEP, ui_theme, back_href)
