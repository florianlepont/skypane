# SPDX-License-Identifier: AGPL-3.0-only
"""The resolve and lightbox forms the Airlines page and the Health page's resolve dialog share.

Holds the one shared `<dialog>` (the airline sheet, the name and artwork steps of the resolve
flow, the replace-artwork zone and the manual-name delete form), the forms and controls it is
built from (the sighting context, the name form with its datalist, the aircraft-type control, the
upload form with its drag-and-drop frame and constraint list), and the `data-view-panel-*`
attribute vocabulary that `companion/static/panel-lookup.js` reads. `companion/pages/airlines_page.py`
renders the same forms in its page; `companion/resolve_dialog.py` emits the dialog for another
page. This module imports neither of them: it depends only on the lower layout, i18n and sheet
modules, so any page can take the forms from here.
"""
import companion.device_scope as device_scope
import companion.i18n as i18n
import companion.layout as layout
import companion.ui.components as ui_components
from companion.illustration_normalize import (
    ILLUSTRATION_TARGET_HEIGHT,
    ILLUSTRATION_TARGET_WIDTH,
)
from companion.layout import csrf_field, escape_html
from companion.pages import airline_sheet
from companion.ui.base import validation_attrs
from server.plane import illustrations

# The upload address query parameter that carries the aircraft type chosen in
# the add-first-artwork dialog (the multipart body holds the file alone).
DEFAULT_TYPE_QUERY_PARAM = "default_type"
ASK_TYPE_ATTR = "data-view-panel-ask-type"
ASK_TYPE_ID = "airline_artwork_type"
ASK_TYPE_CLASS = "upload-type"
ASK_TYPE_LABEL = i18n.msg("airlines.artwork_aircraft_type", "Aircraft type")
# A trigger that already knows the aircraft type (a type row's "Add artwork")
# carries it here; the dialog then shows it as a fixed chip instead of the select.
FIXED_TYPE_ATTR = "data-view-panel-fixed-type"
UPLOAD_CONSTRAINTS = (
    i18n.msg("airlines.constraint_transparent_png", "Transparent PNG"),
    i18n.msg("airlines.constraint_min_width", "At least 1200 px wide"),
    i18n.msg("airlines.constraint_landscape", "Landscape"),
)
DIALOG_CANCEL_TEXT = i18n.msg("airlines.cancel", "Cancel")
DIALOG_UPLOAD_TEXT = i18n.msg("airlines.table_upload", "Upload")

# Reuses History's shared <dialog> lightbox and panel-lookup.js's click
# delegation. These five names are duplicated (not imported) from
# history_page.py and panel-lookup.js — a page module cannot import a
# sibling page or a static script — and a cross-module guard in
# test_view_pages.py pins them against history_page.py's values.
LIGHTBOX_DIALOG_ID = "panel-lookup-dialog"
_VIEW_PANEL_SRC_ATTR = "data-view-panel-src"
_VIEW_PANEL_CAPTION_ATTR = "data-view-panel-caption"
_VIEW_PANEL_CLOSE_ATTR = "data-view-panel-close"

# Unlike the five names above, these have no history_page.py
# counterpart and must never be added to test_view_pages.py's
# cross-module comparison — duplicated (not imported) into
# panel-lookup.js and style.css, the same discipline as above.
_VIEW_PANEL_REPLACE_ACTION_ATTR = "data-view-panel-replace-action"
LIGHTBOX_REPLACE_FORM_CLASS = "lightbox__replace"

# Three more class constants for the framed replace-action zone,
# duplicated (not imported) into style.css only — panel-lookup.js does
# not use them and must not be taught to; it looks up the form only by
# LIGHTBOX_REPLACE_FORM_CLASS.
LIGHTBOX_REPLACE_ZONE_CLASS = "lightbox__replace-zone"
REPLACE_HINT_CLASS = "lightbox__replace-hint"
REPLACE_ICON_CLASS = "lightbox__replace-icon"

# The data-view-panel-* attributes every trigger's vocabulary
# carries. Some are render-only until panel-lookup.js consumes them,
# classified in test_view_pages.py's _LIGHTBOX_RENDER_ONLY_TOKENS.
_VIEW_PANEL_HEADING_ATTR = "data-view-panel-heading"
_VIEW_PANEL_MODE_ATTR = "data-view-panel-mode"
_VIEW_PANEL_MANUAL_ATTR = "data-view-panel-manual"
_VIEW_PANEL_SCOPE_ATTR = "data-view-panel-scope"
_VIEW_PANEL_RESOLVE_PREFIX_ATTR = "data-view-panel-resolve-prefix"
_VIEW_PANEL_FIRST_SEEN_ATTR = "data-view-panel-first-seen"
_VIEW_PANEL_LAST_SEEN_ATTR = "data-view-panel-last-seen"
_VIEW_PANEL_COUNT_ATTR = "data-view-panel-count"
_VIEW_PANEL_UPLOAD_ACTION_ATTR = "data-view-panel-upload-action"
_VIEW_PANEL_DELETE_ACTION_ATTR = "data-view-panel-delete-action"
_VIEW_PANEL_MANUAL_NOTE_ATTR = "data-view-panel-manual-note"
# The airline sheet's six attributes (see airline_sheet.py); they are part
# of the same vocabulary, so every trigger carries them.
_VIEW_PANEL_AIRLINE_ATTR = airline_sheet.AIRLINE_ATTR
_VIEW_PANEL_AIRLINE_NAME_ATTR = airline_sheet.AIRLINE_NAME_ATTR
_VIEW_PANEL_AIRLINE_PREFIXES_ATTR = airline_sheet.AIRLINE_PREFIXES_ATTR
_VIEW_PANEL_RENAMED_ATTR = airline_sheet.RENAMED_ATTR
_VIEW_PANEL_SHEET_KEY_ATTR = airline_sheet.SHEET_KEY_ATTR
_VIEW_PANEL_AIRLINE_TYPES_ATTR = airline_sheet.TYPES_ATTR

LIGHTBOX_HEADING_CLASS = "lightbox__heading"
LIGHTBOX_MANUAL_NOTE_CLASS = "lightbox__manual-note"
LIGHTBOX_RESOLVE_NAME_CLASS = "lightbox__resolve-name"
LIGHTBOX_DELETE_CLASS = "lightbox__delete"

# The dialog's single action row: Close on the left, the primary action
# on the right. The primary button is lifted out of its form and
# re-attached via the native form="<id>" attribute, so the no-JS
# fallback's own submit can stay inside its own form
# (_resolve_name_form_html()'s include_submit).
LIGHTBOX_ACTIONS_CLASS = "lightbox__actions"
MANUAL_RESOLVE_FORM_ID = "manual-resolve-form"

RESOLVE_UPLOAD_ZONE_CLASS = "resolve-upload-zone"
RESOLVE_CONTEXT_CLASS = "resolve-context"

# Drag-and-drop affordance and framing preview, layered over the
# existing upload forms: a drop assigns the file to the form's own
# <input type="file"> via DataTransfer, so bytes travel the same
# validated path as a picked file. Names are duplicated into
# style.css/panel-lookup.js and pinned by cross-file guards.
UPLOAD_DROP_CLASS = "upload-drop"
# Carried by the same element as layout.JS_GATE_CLASS, never by an
# ancestor, and used by the no-JS control registry to find each zone.
UPLOAD_DROP_ATTR = "data-upload-drop"
# id of the file input a drop writes into, looked up by
# getElementById() rather than a DOM walk (panel-lookup.js avoids
# Element.closest()).
UPLOAD_DROP_INPUT_ATTR = "data-upload-drop-input"
# companion/app.py's own upload byte cap, rendered here rather than
# retyped in JavaScript — see _max_upload_bytes().
UPLOAD_DROP_MAX_BYTES_ATTR = "data-upload-drop-max-bytes"
# The three refusal messages, already translated server-side — the
# script never invents its own copy.
UPLOAD_DROP_TYPE_ERROR_ATTR = "data-upload-drop-type-error"
UPLOAD_DROP_SIZE_ERROR_ATTR = "data-upload-drop-size-error"
UPLOAD_DROP_MULTIPLE_ERROR_ATTR = "data-upload-drop-multiple-error"
# Drag-over state, set by panel-lookup.js. An attribute rather than
# :hover, since :hover is invisible on touch.
UPLOAD_DROP_ACTIVE_ATTR = "data-upload-drop-active"
UPLOAD_DROP_PREVIEW_CLASS = "upload-drop__preview"
UPLOAD_DROP_IMAGE_CLASS = "upload-drop__image"
UPLOAD_DROP_NOTE_CLASS = "upload-drop__note"
UPLOAD_DROP_MESSAGE_CLASS = "upload-drop__message"
# --upload-preview-ratio is written inline (never a style.css literal)
# so its value comes from illustration_normalize's own output frame
# rather than a retyped number.

# "Framed" not "look": shows the whole image inside the frame it will
# occupy; the server may still crop differently and is the only
# authority on that.
UPLOAD_DROP_HINT_TEXT = i18n.msg(
    "airlines.drop_an_image_in_the_frame", "Drop an image in the frame, or choose one.")
UPLOAD_PREVIEW_ALT_TEXT = i18n.msg(
    "airlines.framing_preview_of_the_image_you_chose",
    "Framing preview of the image you chose")
UPLOAD_DROP_TYPE_ERROR_TEXT = i18n.msg(
    "airlines.only_png_images_can_be_dropped_here",
    "Only PNG images can be dropped here.")
UPLOAD_DROP_MULTIPLE_ERROR_TEXT = i18n.msg(
    "airlines.drop_one_image_at_a_time", "Drop one image at a time.")
UPLOAD_DROP_SIZE_ERROR_TEMPLATE = i18n.msg(
    "airlines.that_image_is_larger_than_the_mb_limit",
    "That image is larger than the %d MB limit.")

# Empty by design: panel-lookup.js's shared guard clause requires
# .lightbox__note to exist or its click handler never attaches;
# style.css collapses an empty note to no visible space.
LIGHTBOX_NOTE = ""
LIGHTBOX_ARIA_LABEL = i18n.msg("airlines.airline_illustration", "Airline illustration")

RESOLVE_ROUTE = "/airlines/resolve"

# "Prefix"/"First seen"/"Last seen"/"Example callsign" are owned by
# companion/i18n_fr/health.py, not airlines.py — the same ids
# health_page.py's own unresolved-prefix table uses. "Times seen" is
# airlines.py's own.
RESOLVE_CONTEXT_LABELS = (
    i18n.msg("health.prefix", "Prefix"),
    i18n.msg("health.first_seen", "First seen"),
    i18n.msg("health.last_seen", "Last seen"),
    i18n.msg("airlines.times_seen", "Times seen"),
    i18n.msg("health.example_callsign", "Example callsign"),
)
# 5-tuple aligned 1:1 with RESOLVE_CONTEXT_LABELS so the two can only
# ever be zipped, never mismatched.
RESOLVE_CONTEXT_DD_CLASSES = (
    "resolve-context__prefix",
    "resolve-context__first-seen",
    "resolve-context__last-seen",
    "resolve-context__count",
    "resolve-context__callsign",
)
NAME_LABEL_TEXT = i18n.msg("airlines.airline_name", "Airline name")
SAVE_BUTTON_TEXT = i18n.msg("airlines.save_airline_name", "Save airline name")

MANUAL_NAME_INPUT_ID = "manual-airline-name"
MANUAL_UPLOAD_INPUT_ID = "manual-illustration-input"
# Suffixed by the same id_suffix its input carries, so the no-JS
# control registry can declare the form association rather than guess
# it.
MANUAL_UPLOAD_FORM_ID = "manual-illustration-form"
MANUAL_DATALIST_ID = "known-airlines"

# Names the shared manual-name delete form's button after its outcome.
DELETE_BUTTON_TEXT = i18n.msg("airlines.delete_manual_name", "Delete my name")

MANUAL_DELETE_CAPTION = i18n.msg(
    "airlines.deleting_removes_the_name_you_gave_this_prefix",
    "Flights with this prefix become unidentified again. Your artwork stays.")

# No revert-to-original control is in scope for this feature.
REPLACE_LABEL_TEXT = i18n.msg(
    "airlines.replace_this_illustration", "Replace this artwork")
REPLACE_BUTTON_TEXT = i18n.msg("airlines.upload", "Upload")
# A single static id: exactly one file input exists on the page, so
# there's nothing to disambiguate.
REPLACE_INPUT_ID = "airline-replace-input"
# Single static id, for the same reason REPLACE_INPUT_ID is one: this
# form renders exactly once per page.
REPLACE_FORM_ID = "airline-replace-form"

# Must not contain revert/reset/restore/undo/original — a no-revert-
# control scan in test_status_pages.py checks this form for those words.
REPLACE_HINT_TEXT = i18n.msg(
    "airlines.transparent_png_at_least_1200px_wide_landscape",
    "Transparent PNG, at least 1200px wide, landscape.")

_CLOSE_TEXT = i18n.msg("airlines.close", "Close")
_CHOOSE_AN_IMAGE_TEXT = i18n.msg("airlines.choose_an_image", "Choose an image")


def _max_upload_bytes():
    """companion/app.py's `MAX_ILLUSTRATION_UPLOAD_BYTES`, read from that
    module rather than retyped here.

    Imported inside the function because companion/app.py imports this
    module at import time; a module-level import would cycle. The
    client-side cap this feeds is a courtesy only — the server's own
    pre-read cap is the actual gate.
    """
    from companion.app import MAX_ILLUSTRATION_UPLOAD_BYTES
    return MAX_ILLUSTRATION_UPLOAD_BYTES


def _upload_drop_html(input_id):
    """Drag-and-drop frame and framing preview for the file input
    `input_id`, wrapped in `layout.JS_GATE_CLASS` so a blocked-script
    visitor sees exactly today's form. One definition, three call sites,
    so drop zones cannot render differently in two places.

    The preview box reserves its aspect ratio via an inline
    `--upload-preview-ratio` property — the only way a stylesheet with
    no import path to Python can hold that number. No `<div>` in this
    markup: `test_status_pages.py`'s replace-zone regex matches
    non-greedily and a nested `<div>` would truncate it.
    """
    max_bytes = _max_upload_bytes()
    size_message = i18n.t(UPLOAD_DROP_SIZE_ERROR_TEMPLATE) % (max_bytes // (1024 * 1024))
    return (
        '<section class="%s %s" %s %s="%s" %s="%d" %s="%s" %s="%s" %s="%s">'
        '<figure class="%s" style="--upload-preview-ratio: %d / %d">'
        '<img class="%s" alt="%s" hidden>'
        '<figcaption class="%s">%s</figcaption>'
        "</figure>"
        '<p class="%s" role="status"></p>'
        "</section>"
    ) % (
        UPLOAD_DROP_CLASS, layout.JS_GATE_CLASS,
        UPLOAD_DROP_ATTR,
        UPLOAD_DROP_INPUT_ATTR, escape_html(input_id),
        UPLOAD_DROP_MAX_BYTES_ATTR, max_bytes,
        UPLOAD_DROP_TYPE_ERROR_ATTR, escape_html(i18n.t(UPLOAD_DROP_TYPE_ERROR_TEXT)),
        UPLOAD_DROP_SIZE_ERROR_ATTR, escape_html(size_message),
        UPLOAD_DROP_MULTIPLE_ERROR_ATTR, escape_html(i18n.t(UPLOAD_DROP_MULTIPLE_ERROR_TEXT)),
        UPLOAD_DROP_PREVIEW_CLASS,
        ILLUSTRATION_TARGET_WIDTH, ILLUSTRATION_TARGET_HEIGHT,
        UPLOAD_DROP_IMAGE_CLASS, escape_html(i18n.t(UPLOAD_PREVIEW_ALT_TEXT)),
        UPLOAD_DROP_NOTE_CLASS, escape_html(i18n.t(UPLOAD_DROP_HINT_TEXT)),
        UPLOAD_DROP_MESSAGE_CLASS,
    )


def _lightbox_replace_form_html():
    """The replace-image control: a plain, JavaScript-free upload form
    wired to `POST /illustration/{key}.png`, living inside the shared
    lightbox and emitted once per page.

    `action=""` is a real, present placeholder — panel-lookup.js
    overwrites it on each trigger click with that card's own action URL;
    with JavaScript unavailable it submits to the current page (a 404),
    a clean, harmless degradation. `accept="image/png"` is a browser-side
    hint only; the route validates by parsing the real PNG header.
    """
    icon_html = layout.icon_html("icon-upload", extra_class=REPLACE_ICON_CLASS)
    return (
        '<form class="%s" id="%s" method="post" enctype="multipart/form-data" action="">'
        "%s"
        '<div class="%s">'
        "%s"
        '<label for="%s">%s</label>'
        '<p class="%s">%s</p>'
        '<input type="file" id="%s" name="image" accept="image/png" required>'
        "%s"
        "%s"
        "</div>"
        "</form>"
    ) % (
        LIGHTBOX_REPLACE_FORM_CLASS,
        REPLACE_FORM_ID,
        csrf_field(),
        LIGHTBOX_REPLACE_ZONE_CLASS,
        icon_html,
        REPLACE_INPUT_ID,
        i18n.t(REPLACE_LABEL_TEXT),
        REPLACE_HINT_CLASS,
        i18n.t(REPLACE_HINT_TEXT),
        REPLACE_INPUT_ID,
        ui_components.button_html(i18n.t(REPLACE_BUTTON_TEXT), "secondary", button_type="submit"),
        _upload_drop_html(REPLACE_INPUT_ID),
    )


def _lightbox_html(name_form_hidden_html=""):
    """The single shared `<dialog>` every airline row (and a Health
    resolve link) opens. Mirrors `history_page._lightbox_html()`'s classes,
    plus `lightbox--wide` and this module's own `LIGHTBOX_NOTE`.

    For an airline the dialog reads top to bottom: the airline's one title
    with its prefix chips, the picture, the aircraft-type switcher, the
    replace-artwork zone, the name form, then a manual-name note and
    delete form when the airline carries one. The resolve flow's steps
    take the same slots.

    Every optional child is a real, present placeholder — empty rather
    than omitted — so `panel-lookup.js` can find and fill it. Neither form
    is emitted `hidden`: which of the replace/delete forms is visible on
    a given open is decided entirely client-side from the trigger's data
    attributes, never here.
    """
    resolve_context_html = _resolve_context_html(None, None, id_suffix="-dialog")
    resolve_name_html = _resolve_name_form_html(
        "", "-dialog", include_submit=False, hidden_html=name_form_hidden_html)
    resolve_upload_html = _resolve_upload_form_html("", "-dialog")
    head_html = '<h2 class="%s"></h2>' % LIGHTBOX_HEADING_CLASS
    # Both forms are always in the document; panel-lookup.js decides
    # which one a given open shows — see this function's own docstring.
    replace_html = _lightbox_replace_form_html()
    delete_html = _manual_delete_form_html("")
    return (
        '<dialog class="lightbox lightbox--wide" id="%s" aria-label="%s">'
        "%s"
        '<img class="lightbox__image" src="" alt="">'
        '<p class="lightbox__caption text-label"></p>'
        '<p class="lightbox__note text-body">%s</p>'
        "%s"
        "%s"
        "%s"
        "%s"
        '<p class="%s text-body"></p>'
        "%s"
        '<div class="%s">'
        '<button type="button" %s>%s</button>'
        "%s"
        '<button type="submit" form="%s">%s</button>'
        "%s"
        "</div>"
        "</dialog>"
    ) % (
        # LIGHTBOX_NOTE is always the empty-string placeholder above, not
        # translatable text — i18n.t() only accepts a Message.
        LIGHTBOX_DIALOG_ID, escape_html(i18n.t(LIGHTBOX_ARIA_LABEL)), head_html,
        escape_html(LIGHTBOX_NOTE),
        resolve_context_html,
        resolve_name_html,
        resolve_upload_html,
        replace_html,
        LIGHTBOX_MANUAL_NOTE_CLASS,
        delete_html,
        LIGHTBOX_ACTIONS_CLASS,
        _VIEW_PANEL_CLOSE_ATTR, escape_html(i18n.t(_CLOSE_TEXT)),
        ui_components.button_html(
            i18n.t(DIALOG_CANCEL_TEXT), "secondary",
            attrs=" %s hidden" % _VIEW_PANEL_CLOSE_ATTR).replace(
                'class="btn btn--secondary"', 'class="btn btn--secondary lightbox__cancel"'),
        MANUAL_RESOLVE_FORM_ID + "-dialog", escape_html(i18n.t(SAVE_BUTTON_TEXT)),
        ui_components.button_html(
            i18n.t(DIALOG_UPLOAD_TEXT), "primary", button_type="submit",
            attrs=' form="%s" hidden' % (MANUAL_UPLOAD_FORM_ID + "-dialog")).replace(
                'class="btn btn--primary"', 'class="btn btn--primary lightbox__upload"'),
    )


def _resolve_context_html(row, now, id_suffix=""):
    """The five-row `<dl>` sighting-context block, shared by Step A, Step B
    and the dialog's static copy — one definition, multiple call sites.

    `row=None` (the dialog's call) renders five empty `<dd>`s, filled by
    panel-lookup.js at click time; `now` may then also be `None`, since
    `concise_timestamp_html()` short-circuits on a falsy timestamp first.
    First seen/Last seen render through `concise_timestamp_html()`'s
    already-safe markup, interpolated verbatim; every other value goes
    through `escape_html()` exactly once.
    """
    del id_suffix  # accepted for signature parity only — see docstring.
    if row is None:
        prefix, count, first_seen, last_seen, example_callsign = "", "", "", "", ""
    else:
        prefix, count, first_seen, last_seen, example_callsign = row
    first_seen_html = layout.concise_timestamp_html(first_seen, now, fallback="")
    last_seen_html = layout.concise_timestamp_html(last_seen, now, fallback="")
    pairs = (
        ('<dd class="%s text-body mono">%s</dd>' % (
            RESOLVE_CONTEXT_DD_CLASSES[0], escape_html(prefix))),
        ('<dd class="%s text-body">%s</dd>' % (
            RESOLVE_CONTEXT_DD_CLASSES[1], first_seen_html)),
        ('<dd class="%s text-body">%s</dd>' % (
            RESOLVE_CONTEXT_DD_CLASSES[2], last_seen_html)),
        ('<dd class="%s text-body">%s</dd>' % (
            RESOLVE_CONTEXT_DD_CLASSES[3], escape_html(count))),
        ('<dd class="%s text-body mono">%s</dd>' % (
            RESOLVE_CONTEXT_DD_CLASSES[4], escape_html(example_callsign))),
    )
    items = "".join(
        '<dt class="text-label">%s</dt>%s' % (escape_html(i18n.t(label)), dd)
        for label, dd in zip(RESOLVE_CONTEXT_LABELS, pairs)
    )
    return '<dl class="%s">%s</dl>' % (RESOLVE_CONTEXT_CLASS, items)


def _known_airlines_datalist_html(id_suffix=""):
    """A native `<datalist>` offering one `<option>` per
    `illustrations.target_airline_names()`, each `value` escaped once. No
    script is involved.

    `id_suffix` is appended to `MANUAL_DATALIST_ID` so the no-JS
    fallback's copy and the dialog's copy never collide when both render
    at once.
    """
    options = "".join(
        '<option value="%s">' % escape_html(name)
        for name in illustrations.target_airline_names()
    )
    return '<datalist id="%s">%s</datalist>' % (MANUAL_DATALIST_ID + id_suffix, options)


def _resolve_name_form_html(prefix_value, id_suffix, include_submit=True, hidden_html=""):
    """Step A's name-entry form — one definition, two call sites: the no-JS
    fallback calls this with the real prefix and `id_suffix=""`; the
    dialog calls it with `prefix_value=""` and `id_suffix="-dialog"`, since
    panel-lookup.js fills the hidden prefix input at click time.

    `id_suffix` keeps every emitted id unique between the two simultaneous
    renders. `include_submit` is `True` for the no-JS fallback and `False`
    for the dialog, whose submit lives in the shared `.lightbox__actions`
    row, reattached via `form="manual-resolve-form-dialog"`.
    """
    name_input_id = MANUAL_NAME_INPUT_ID + id_suffix
    datalist_html = _known_airlines_datalist_html(id_suffix)
    name_field = (
        '<div class="resolve-name-field">'
        '<label for="%s">%s</label>'
        '<input type="text" id="%s" name="airline_name" list="%s" '
        'maxlength="100" required autocomplete="off" autofocus>'
        "%s"
        "</div>"
    ) % (
        name_input_id, i18n.t(NAME_LABEL_TEXT),
        name_input_id, MANUAL_DATALIST_ID + id_suffix,
        datalist_html,
    )
    submit_html = (
        '<button type="submit">%s</button>' % i18n.t(SAVE_BUTTON_TEXT)
        if include_submit else "")
    return (
        '<form class="%s" id="%s" method="post" action="%s">'
        '<input type="hidden" name="prefix" value="%s">'
        "%s"
        '<p class="lightbox__resolve-scope"></p>'
        "%s"
        "%s"
        "</form>"
        # A permanently empty resolve-scope paragraph: panel-lookup.js
        # writes data-view-panel-scope into it client-side on every open.
    ) % (
        LIGHTBOX_RESOLVE_NAME_CLASS, MANUAL_RESOLVE_FORM_ID + id_suffix,
        device_scope.scoped(RESOLVE_ROUTE, "POST"),
        escape_html(prefix_value),
        csrf_field() + hidden_html,
        name_field,
        submit_html,
    )


def ask_type_options():
    """The aircraft types an add-illustration dialog offers, sorted."""
    return sorted(set(illustrations._TYPE_SHAPE_BUCKETS) | set(illustrations._TYPE_VARIANT_SLUGS))


def _ask_type_html(inline=False):
    """The aircraft-type row of the add-first-artwork step: its label, the
    select and (in the dialog) the fixed-type chip. In the dialog the select
    is hidden unless the opening trigger asks for a type and has no `name`:
    the multipart body holds the file alone, so panel-lookup.js puts the choice
    on the upload address as `default_type`; the chip replaces it when the
    trigger names the type. Without a script (`inline`) the select is shown,
    required and named: the browser sends it as a text part before the file,
    which the upload route reads. Same options either way."""
    options = ask_type_options()
    select_id = ASK_TYPE_ID + ("-page" if inline else "")
    select = (
        '<select id="%s" class="%s" aria-label="%s"%s%s>'
        '<option value="">%s</option>%s</select>'
    ) % (
        select_id, ASK_TYPE_CLASS, escape_html(i18n.t(ASK_TYPE_LABEL)),
        ' name="%s" required' % DEFAULT_TYPE_QUERY_PARAM if inline else " hidden",
        "" if inline else validation_attrs("select"), escape_html(i18n.t(ASK_TYPE_LABEL)),
        "".join('<option value="%s">%s</option>' % (escape_html(c), escape_html(c)) for c in options))
    chip = "" if inline else '<span class="upload-type-chip mono" data-upload-type-chip hidden></span>'
    return (
        '<div class="upload-type-row"><label class="upload-type-row__label" for="%s">%s</label>%s%s</div>'
    ) % (select_id, escape_html(i18n.t(ASK_TYPE_LABEL)), select, chip)


def _upload_constraints_html():
    """The compact list of what the picture must be."""
    return '<ul class="upload-constraints">%s</ul>' % "".join(
        "<li>%s</li>" % escape_html(i18n.t(text)) for text in UPLOAD_CONSTRAINTS)


def _resolve_upload_form_html(action, id_suffix):
    """Step B's upload form — one definition, two call sites: the no-JS
    fallback calls this with the real `/illustration/{key}.png` action and
    `id_suffix=""`; the dialog calls it with `action=""` and
    `id_suffix="-dialog"`, and panel-lookup.js overwrites `action` via
    `setAttribute`.

    Reads top to bottom: the aircraft type (select, or the fixed chip), the
    file input and its framing preview in one drop zone, then the compact list
    of what the picture must be. The dialog's Upload button lives in its
    action row (re-attached by `form=`); the no-JS fallback keeps its own
    inside the form. `action=""` on the dialog's call is a real, present
    placeholder, never omitted. The drop zone sits inside the `<form>`, since
    it writes into that form's own input.
    """
    upload_input_id = MANUAL_UPLOAD_INPUT_ID + id_suffix
    submit = "" if id_suffix else ui_components.button_html(
        i18n.t(REPLACE_BUTTON_TEXT), "secondary", button_type="submit")
    return (
        '<div class="%s">'
        '<form id="%s" method="post" enctype="multipart/form-data" action="%s">'
        "%s%s"
        '<label class="visually-hidden" for="%s">%s</label>'
        '<input type="file" id="%s" name="image" accept="image/png" required>'
        "%s%s%s"
        "</form>"
        "</div>"
    ) % (
        RESOLVE_UPLOAD_ZONE_CLASS,
        MANUAL_UPLOAD_FORM_ID + id_suffix,
        action,
        csrf_field(), _ask_type_html(inline=not id_suffix),
        upload_input_id, i18n.t(_CHOOSE_AN_IMAGE_TEXT),
        upload_input_id,
        _upload_drop_html(upload_input_id),
        _upload_constraints_html(),
        submit,
    )


def _manual_delete_form_html(action):
    """The shared delete form — one definition, two call sites: real pages
    call this with `_manual_delete_action(prefix)`; the dialog calls it
    with `action=""`, overwritten by panel-lookup.js via `setAttribute`.

    Carries no `id_suffix`: its output names no id at all, so two copies
    (dialog + fallback) can coexist with zero collision risk. Do not add
    one it doesn't need.
    """
    return (
        '<form class="%s" method="post" action="%s">%s'
        '<p class="text-label section-caption">%s</p>'
        "%s"
        "</form>"
    ) % (
        LIGHTBOX_DELETE_CLASS, action, csrf_field(), i18n.t(MANUAL_DELETE_CAPTION),
        ui_components.button_html(i18n.t(DELETE_BUTTON_TEXT), "danger", button_type="submit"))
