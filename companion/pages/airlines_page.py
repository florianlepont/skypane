# SPDX-License-Identifier: AGPL-3.0-only
"""The Airlines editor for every airline the frame recognizes, plus the
operator flow to resolve an unidentified flight and manage manual
resolutions.

Renders the static curated list from
`illustrations.target_variants_by_airline()` as a table
(`airline_table.py`), with the sightings of every frame for the
views, last seen and aircraft types.
`unresolved_row_for_prefix()` makes one read-only membership check over the
merged unidentified prefixes of every frame in scope
(`companion.fleet_unresolved`), gated on `ctx.resolve_prefix`. Each
`<img>` carries `illustration_normalize`'s width/height constants so the
browser reserves space before the image loads.

The shared lightbox, the resolve forms and the `data-view-panel-*` attribute
vocabulary are in `companion/pages/resolve_forms.py`; this module re-exports
every name that moved there.
"""
import html as html_module
import os
import re

# The table rows read these two through this module.
from companion.illustration_normalize import (  # noqa: F401
    ILLUSTRATION_TARGET_HEIGHT,
    ILLUSTRATION_TARGET_WIDTH,
)
import companion.device_scope as device_scope
import companion.illustration_normalize as illustration_normalize
import companion.i18n as i18n
from companion.layout import escape_html
import companion.layout as layout
import companion.page_context as page_context
from companion import airline_collection, fleet_unresolved
from companion.pages import airline_missing, airline_rows, airline_sheet, airline_table
# Defined beside the forms that read them in resolve_forms.py; kept importable from this
# page for the callers and tests that name them here.
from companion.pages.resolve_forms import (  # noqa: F401
    ASK_TYPE_ATTR,
    ASK_TYPE_CLASS,
    ASK_TYPE_ID,
    ASK_TYPE_LABEL,
    DEFAULT_TYPE_QUERY_PARAM,
    DELETE_BUTTON_TEXT,
    DIALOG_CANCEL_TEXT,
    DIALOG_UPLOAD_TEXT,
    FIXED_TYPE_ATTR,
    LIGHTBOX_ACTIONS_CLASS,
    LIGHTBOX_ARIA_LABEL,
    LIGHTBOX_DELETE_CLASS,
    LIGHTBOX_DIALOG_ID,
    LIGHTBOX_HEADING_CLASS,
    LIGHTBOX_MANUAL_NOTE_CLASS,
    LIGHTBOX_NOTE,
    LIGHTBOX_REPLACE_FORM_CLASS,
    LIGHTBOX_REPLACE_ZONE_CLASS,
    LIGHTBOX_RESOLVE_NAME_CLASS,
    MANUAL_DATALIST_ID,
    MANUAL_DELETE_CAPTION,
    MANUAL_NAME_INPUT_ID,
    MANUAL_RESOLVE_FORM_ID,
    MANUAL_UPLOAD_FORM_ID,
    MANUAL_UPLOAD_INPUT_ID,
    NAME_LABEL_TEXT,
    REPLACE_BUTTON_TEXT,
    REPLACE_FORM_ID,
    REPLACE_HINT_CLASS,
    REPLACE_HINT_TEXT,
    REPLACE_ICON_CLASS,
    REPLACE_INPUT_ID,
    REPLACE_LABEL_TEXT,
    RESOLVE_CONTEXT_CLASS,
    RESOLVE_CONTEXT_DD_CLASSES,
    RESOLVE_CONTEXT_LABELS,
    RESOLVE_ROUTE,
    RESOLVE_UPLOAD_ZONE_CLASS,
    SAVE_BUTTON_TEXT,
    UPLOAD_CONSTRAINTS,
    UPLOAD_DROP_ACTIVE_ATTR,
    UPLOAD_DROP_ATTR,
    UPLOAD_DROP_CLASS,
    UPLOAD_DROP_HINT_TEXT,
    UPLOAD_DROP_IMAGE_CLASS,
    UPLOAD_DROP_INPUT_ATTR,
    UPLOAD_DROP_MAX_BYTES_ATTR,
    UPLOAD_DROP_MESSAGE_CLASS,
    UPLOAD_DROP_MULTIPLE_ERROR_ATTR,
    UPLOAD_DROP_MULTIPLE_ERROR_TEXT,
    UPLOAD_DROP_NOTE_CLASS,
    UPLOAD_DROP_PREVIEW_CLASS,
    UPLOAD_DROP_SIZE_ERROR_ATTR,
    UPLOAD_DROP_SIZE_ERROR_TEMPLATE,
    UPLOAD_DROP_TYPE_ERROR_ATTR,
    UPLOAD_DROP_TYPE_ERROR_TEXT,
    UPLOAD_PREVIEW_ALT_TEXT,
    ask_type_options,
    _CHOOSE_AN_IMAGE_TEXT,
    _CLOSE_TEXT,
    _VIEW_PANEL_AIRLINE_ATTR,
    _VIEW_PANEL_AIRLINE_NAME_ATTR,
    _VIEW_PANEL_AIRLINE_PREFIXES_ATTR,
    _VIEW_PANEL_AIRLINE_TYPES_ATTR,
    _VIEW_PANEL_CAPTION_ATTR,
    _VIEW_PANEL_CLOSE_ATTR,
    _VIEW_PANEL_COUNT_ATTR,
    _VIEW_PANEL_DELETE_ACTION_ATTR,
    _VIEW_PANEL_FIRST_SEEN_ATTR,
    _VIEW_PANEL_HEADING_ATTR,
    _VIEW_PANEL_LAST_SEEN_ATTR,
    _VIEW_PANEL_MANUAL_ATTR,
    _VIEW_PANEL_MANUAL_NOTE_ATTR,
    _VIEW_PANEL_MODE_ATTR,
    _VIEW_PANEL_RENAMED_ATTR,
    _VIEW_PANEL_REPLACE_ACTION_ATTR,
    _VIEW_PANEL_RESOLVE_PREFIX_ATTR,
    _VIEW_PANEL_SCOPE_ATTR,
    _VIEW_PANEL_SHEET_KEY_ATTR,
    _VIEW_PANEL_SRC_ATTR,
    _VIEW_PANEL_UPLOAD_ACTION_ATTR,
    _ask_type_html,
    _known_airlines_datalist_html,
    _lightbox_html,
    _lightbox_replace_form_html,
    _manual_delete_form_html,
    _max_upload_bytes,
    _resolve_context_html,
    _resolve_name_form_html,
    _resolve_upload_form_html,
    _upload_constraints_html,
    _upload_drop_html,
)
from companion.ui.base import AIRLINE_EDITOR_LABEL
from server.plane import airline_default_types, illustrations
# manual_resolutions and enrich import this page module in
# neither direction, so importing them here creates no cycle.
from server.plane import manual_resolutions
from server.plane import enrich

# Mirrors companion/app.py's own ILLUSTRATION_IMAGE_ROUTE_PREFIX,
# duplicated rather than imported since app.py imports this module (the
# reverse import would cycle); pinned by a cross-module equality check
# in companion/test_status_pages.py.
ILLUSTRATION_ROUTE_PREFIX = "/illustration/"

# Stable identifier of the airline-level type section (the airline's
# primary picture); the other sections use their fleet-variant shape as
# identifier.
ANY_TYPE_ID = "any"

# A row's accessible name: ACTION_LABEL_TEMPLATE takes the action then the
# airline's types / name.
ACTION_LABEL_TEMPLATE = i18n.msg("airlines.action_for", "%s: %s")

# Value vocabularies: no mode/manual string is ever a bare literal at a
# call site.
_VIEW_PANEL_MODE_ART = "art"
_VIEW_PANEL_MODE_GAP = "gap"
_VIEW_PANEL_MODE_NEEDS_ARTWORK = "needs-artwork"
_VIEW_PANEL_MANUAL_ACTIVE = "active"
_VIEW_PANEL_MANUAL_SUPERSEDED = "superseded"

# Flash keys are defined here, not in app.py, because app.py already
# imports this module — the reverse import would cycle. app.py rebinds
# them under FLASH_KEY_* names and adds their copy/ARIA role.
FLASH_ILLUSTRATION_REPLACED = "illustration_replaced"
# Upload was read and parsed but rejected (not an image, too small, not
# landscape, no transparency, or over the size cap) — an expected
# validation outcome, not a server failure.
FLASH_ILLUSTRATION_REJECTED = "illustration_rejected"
# The same refusal when the rule that failed is known.
FLASH_ILLUSTRATION_NOT_PNG = "illustration_not_png"
FLASH_ILLUSTRATION_TOO_LARGE = "illustration_too_large"
FLASH_ILLUSTRATION_TOO_SMALL = "illustration_too_small"
FLASH_ILLUSTRATION_NOT_TRANSPARENT = "illustration_not_transparent"
# Unlike REJECTED: something unexpected happened server-side while
# storing an otherwise-acceptable upload.
FLASH_ILLUSTRATION_REPLACE_FAILED = "illustration_replace_failed"

FLASH_ARTWORK_TYPE_INVALID = "artwork_type_invalid"
FLASH_MANUAL_RESOLVED = "manual_resolved"
FLASH_MANUAL_NAME_EMPTY = "manual_name_empty"
FLASH_MANUAL_NAME_TOO_LONG = "manual_name_too_long"
FLASH_MANUAL_NAME_RESERVED = "manual_name_reserved"
FLASH_MANUAL_PREFIX_STALE = "manual_prefix_stale"
FLASH_MANUAL_REGISTRY_FULL = "manual_registry_full"
# add_entry() returns ADD_FAILED on an unwritable state dir and never
# raises; without this key that failure would redirect with no message.
FLASH_MANUAL_SAVE_FAILED = "manual_save_failed"
# Same reasoning as FLASH_MANUAL_SAVE_FAILED, for delete_entry()
# returning False after a write failure.
FLASH_MANUAL_DELETE_FAILED = "manual_delete_failed"

# A name the operator typed but that manual_resolutions.py's slugger
# cannot turn into a usable key (e.g. it slugs to the empty string).
FLASH_MANUAL_NAME_UNUSABLE = "manual_name_unusable"

# Deleting a manual resolution produces no success flash: the row
# disappearing from the management list is the confirmation.

AIRLINE_SUGGEST_ROUTE = "/airlines/suggest"
AIRLINE_SUGGEST_REJECT_ROUTE = "/airlines/suggest/reject"
MANUAL_DELETE_ROUTE_PREFIX = "/airlines/manual-resolutions/"
MANUAL_DELETE_ROUTE_SUFFIX = "/delete"
# The read-only Airline collection; every link of this editing page uses
# MANAGE_ROUTE.
AIRLINES_ROUTE = "/airlines"
# The administrator's editing page for the same frame (Console).
MANAGE_ROUTE = "/airlines/manage"
RESOLVE_QUERY_PARAM = "resolve"
TYPES_QUERY_PARAM = airline_table.TYPES_PARAM
# Re-exported so page_context reads one query-parameter vocabulary here.
SHEET_QUERY_PARAM = airline_sheet.SHEET_QUERY_PARAM
RENAME_ROUTE = airline_sheet.RENAME_ROUTE
# The rename of an airline the owner named by hand (identified by its stored prefix).
RENAME_MANUAL_ROUTE = "/airlines/rename/manual"
RENAME_RESET_ROUTE = airline_sheet.RENAME_RESET_ROUTE
FLASH_RENAMED = airline_sheet.FLASH_RENAMED
FLASH_RENAME_RESET = airline_sheet.FLASH_RENAME_RESET
FLASH_RENAME_STALE = airline_sheet.FLASH_RENAME_STALE
FLASH_RENAME_FULL = airline_sheet.FLASH_RENAME_FULL
FLASH_RENAME_TAKEN = airline_sheet.FLASH_RENAME_TAKEN
FLASH_RENAME_SAVE_FAILED = airline_sheet.FLASH_RENAME_SAVE_FAILED
ARTWORK_DELETE_ROUTE = airline_sheet.ARTWORK_DELETE_ROUTE
DEFAULT_TYPE_ROUTE = airline_sheet.DEFAULT_TYPE_ROUTE

# A prefix needs at least GAP_BLOCK_THRESHOLD sightings to earn a gap
# card; at most GAP_BLOCK_CAP cards ever render (see
# _gap_overflow_html() for the rest).
GAP_BLOCK_THRESHOLD = 3
GAP_BLOCK_CAP = 12

RESOLVE_BACK_LINK_TEXT = i18n.msg("airlines.back_to_airlines", "← Back to Airlines")
RESOLVE_STALE_BODY = i18n.msg(
    "airlines.that_coverage_gap_isn_t_there_anymore_it_may",
    "That coverage gap isn’t there anymore — it may already be "
    "resolved. See Health for the complete list of current gaps.")
RESOLVE_HEADING = i18n.msg(
    "airlines.resolve_an_unidentified_flight", "Resolve an unidentified flight")
STEP_B_HEADING_TEMPLATE = i18n.msg(
    "airlines.add_an_illustration_for", "Add an illustration for %s")
# The add-illustration dialog's one-line title; the airline (and type) shows
# beneath it as the subtitle.
STEP_B_TITLE = i18n.msg("airlines.add_an_illustration", "Add an illustration")
STEP_B_SKIP_TEXT = i18n.msg(
    "airlines.skip_i_ll_add_artwork_later", "Skip — I’ll add artwork later")
# Fourth reachable state: a bookmark or Back press lands on a prefix
# that's still listed as a gap but is already fully resolved.
# RESOLVE_STALE_BODY would be false here.
RESOLVE_ALREADY_DONE_TEMPLATE = i18n.msg(
    "airlines.is_already_named_for_this_prefix_and_has",
    "%s is already named for this prefix and has artwork — nothing "
    "more to do here.")

# %s arity: the operator's own name, the prefix, the built-in name. A
# status message about a real naming conflict, not a caption —
# LIGHTBOX_MANUAL_NOTE_CLASS never composes with the site-wide
# caption-length selector.
MANUAL_SUPERSEDED_NOTE_TEMPLATE = i18n.msg(
    "airlines.your_name_for_prefix_is_not_used",
    "Your name “%s” for prefix %s isn’t used: SkyPane’s built-in name “%s” wins.")
# Two constants because only the tail is the <a>'s own text; their
# concatenation must equal the copy deck's single string byte-for-byte.
MANUAL_OVERFLOW_TEMPLATE = i18n.msg(
    "airlines.other_unresolved_prefixes", "%d other unresolved prefixes — ")
MANUAL_OVERFLOW_LINK_TEXT = i18n.msg("airlines.see_the_full_list", "see the full list")

def _illustration_cache_buster(key, state_dir):
    """The `"?v={mtime}"` suffix that changes an illustration's URL when its
    override file is replaced (`illustration_normalize.cache_buster`)."""
    return illustration_normalize.cache_buster(key, state_dir)


# A tag-stripper over layout.concise_timestamp_html()'s own markup, so
# the same call that renders the no-JS path can also fill a data-*
# attribute — never a second date formatter.
_MARKUP_TAG_RE = re.compile(r"<[^>]*>")


def _seen_attribute_text(value, now):
    """The Paris-local text `data-view-panel-first-seen`/`-last-seen`
    carry — the same string the no-JS `<dd>` renders, derived from that
    one formatter call rather than composed a second time.

    Strips the `<span>` wrapper off `layout.concise_timestamp_html(value,
    now, fallback="")`; do not hand-compose a second formatter, which can
    drift from this one. `html.unescape()` runs first since the source is
    pre-escaped; the caller escapes once more at its own attribute site.
    Returns `""` for a falsy `value`; never raises.
    """
    markup = layout.concise_timestamp_html(value, now, fallback="")
    return html_module.unescape(_MARKUP_TAG_RE.sub("", markup))


def _airline_card_manual_fields(manual_info, airline_name, key, state_dir, now):
    """Every manual-info-dependent value `_airline_card_html` renders,
    derived once here from the sliced `(prefix, superseded,
    needs_artwork)` triple, never re-derived from a second lookup.
    Returns `(mode, has_manual, superseded, manual_value,
    resolve_prefix_value, heading_value, upload_action_value,
    delete_action_value, manual_note_value, first_seen_value,
    last_seen_value, count_value)`.
    """
    has_manual = manual_info is not None
    prefix = superseded = needs_artwork = None
    if has_manual:
        prefix, superseded, needs_artwork = manual_info

    mode = (
        _VIEW_PANEL_MODE_NEEDS_ARTWORK if (has_manual and needs_artwork)
        else _VIEW_PANEL_MODE_ART)
    if has_manual:
        manual_value = (
            _VIEW_PANEL_MANUAL_SUPERSEDED if superseded else _VIEW_PANEL_MANUAL_ACTIVE)
    else:
        manual_value = ""
    resolve_prefix_value = escape_html(prefix) if has_manual else ""

    heading_value = ""
    upload_action_value = ""
    if mode == _VIEW_PANEL_MODE_NEEDS_ARTWORK:
        heading_value = i18n.t(STEP_B_TITLE)
        upload_action_value = _illustration_url(key, "POST")

    delete_action_value = _manual_delete_action(prefix) if has_manual else ""

    manual_note_value = ""
    if has_manual and superseded:
        # The one sanctioned provenance lookup: the built-in airline's
        # display name for the note template — never re-derives the
        # `superseded` boolean itself.
        built_in_name = enrich.static_airline_name_for_prefix(prefix) or ""
        escaped_built_in_name = escape_html(built_in_name)
        # For a superseded card, `airline_name` is already the built-in
        # name; the operator's own originally-typed name for the note
        # comes from the stored registry entry instead.
        stored_entry = manual_resolutions.load_manual_resolutions(state_dir).get(prefix) or {}
        operator_name = stored_entry.get("airline_name") or airline_name
        manual_note_value = i18n.t(MANUAL_SUPERSEDED_NOTE_TEMPLATE) % (
            escape_html(operator_name), escape_html(prefix), escaped_built_in_name,
        )

    first_seen_value = last_seen_value = count_value = ""
    if mode == _VIEW_PANEL_MODE_NEEDS_ARTWORK:
        gap_row = unresolved_row_for_prefix(state_dir, prefix)
        if gap_row is not None:
            _, gap_count, gap_first_seen, gap_last_seen, _gap_callsign = gap_row
            # Formatted Paris-local text, never the raw registry ISO —
            # see _seen_attribute_text().
            first_seen_value = escape_html(_seen_attribute_text(gap_first_seen, now))
            last_seen_value = escape_html(_seen_attribute_text(gap_last_seen, now))
            count_value = escape_html(gap_count)

    return (
        mode, has_manual, superseded, manual_value, resolve_prefix_value,
        heading_value, upload_action_value, delete_action_value,
        manual_note_value, first_seen_value, last_seen_value, count_value,
    )


def _airline_card_zoom_html(caption_text, mode, image_html, busted_image_url, image_url,
                            manual_value, resolve_prefix_value, heading_value,
                            upload_action_value, delete_action_value, manual_note_value,
                            first_seen_value, last_seen_value, count_value,
                            aria_label, css_class="airline-row",
                            sheet_values=airline_sheet.EMPTY_ATTR_VALUES, sheet_href="",
                            extra_attrs=""):
    """The trigger that opens the shared dialog: a real `<a>` or
    `<button>` wrapping `image_html` (an airline row's content), so
    keyboard focus lands on it and panel-lookup.js's delegation resolves a
    click anywhere inside to it. Every trigger carries the full
    data-view-panel-* vocabulary, with unused attributes left empty
    rather than omitted, since an omitted attribute is how a stale value
    could leak from a previous click. A resolve-prefix card becomes a
    real `<a href="?resolve={prefix}">` instead. The returned markup is
    also the edit-mode Replace control's second trigger for the same
    dialog and must carry an identical vocabulary, or panel-lookup.js's
    attr-copy idiom would blank the dialog's mode and forms there.
    `extra_attrs` (already formed, trailing space) lands after the class.
    """
    # The per-prefix scope sentence is a raw-gap-only concept; these
    # cards already show a resolved name.
    scope_value = ""

    if resolve_prefix_value:
        opening_tag = '<a href="%s?%s=%s" class="%s" ' % (
            device_scope.scoped(MANAGE_ROUTE), RESOLVE_QUERY_PARAM, resolve_prefix_value,
            css_class)
        closing_tag = "</a>"
    elif sheet_href:
        # No script: the link opens the same sheet as an in-page section.
        opening_tag = '<a href="%s" class="%s" ' % (sheet_href, css_class)
        closing_tag = "</a>"
    else:
        opening_tag = '<button type="button" class="%s" ' % css_class
        closing_tag = "</button>"
    panel_attrs = (
        '%s="%s" %s="%s" %s="%s" %s="%s" '
        '%s="%s" %s="%s" %s="%s" %s="%s" '
        '%s="%s" %s="%s" %s="%s" %s="%s" '
        '%s="%s" %s="%s" '
    ) % (
        _VIEW_PANEL_SRC_ATTR, busted_image_url,
        _VIEW_PANEL_CAPTION_ATTR, escape_html(caption_text),
        _VIEW_PANEL_MODE_ATTR, mode,
        _VIEW_PANEL_REPLACE_ACTION_ATTR, image_url,
        _VIEW_PANEL_HEADING_ATTR, heading_value,
        _VIEW_PANEL_MANUAL_ATTR, manual_value,
        _VIEW_PANEL_SCOPE_ATTR, scope_value,
        _VIEW_PANEL_RESOLVE_PREFIX_ATTR, resolve_prefix_value,
        _VIEW_PANEL_FIRST_SEEN_ATTR, first_seen_value,
        _VIEW_PANEL_LAST_SEEN_ATTR, last_seen_value,
        _VIEW_PANEL_COUNT_ATTR, count_value,
        _VIEW_PANEL_UPLOAD_ACTION_ATTR, upload_action_value,
        _VIEW_PANEL_DELETE_ACTION_ATTR, delete_action_value,
        _VIEW_PANEL_MANUAL_NOTE_ATTR, manual_note_value,
    ) + _sheet_attrs_html(sheet_values)
    return (
        opening_tag + extra_attrs + panel_attrs + 'aria-label="%s">%s%s'
    ) % (
        escape_html(aria_label),
        image_html,
        closing_tag,
    )


def _sheet_attrs_html(values):
    """The airline sheet's five trigger attributes, each escaped once,
    empty where the card has no sheet."""
    return "".join(
        '%s="%s" ' % (attr, escape_html(value))
        for attr, value in zip(airline_sheet.SHEET_ATTRS, values))


def _artwork_files(type_key, state_dir):
    """`(has_builtin, has_override)` for the illustration `type_key`: the
    vendored file and the owner's uploaded replacement, each checked as a
    real file. Never raises.
    """
    builtin = illustrations.illustration_path_for_key(type_key)
    override = illustrations.override_path_for_key(type_key, state_dir)
    return (
        bool(builtin) and os.path.isfile(builtin),
        bool(override) and os.path.isfile(override),
    )


def _type_fields(card, type_key, is_base, has_art):
    """The twelve per-trigger values for one type section, in
    `_airline_card_manual_fields()`'s order. Only the airline-level
    (base) section carries the manual-resolution values; a type with no
    artwork at all switches its trigger to the add-artwork mode. An
    artwork-bearing trigger's heading is the airline's own name: the
    dialog's one title.
    """
    if is_base:
        fields = list(card["manual_fields"])
    else:
        fields = [_VIEW_PANEL_MODE_ART, False, False, "", "", "", "", "", "", "", "", ""]
    if not has_art and fields[0] == _VIEW_PANEL_MODE_ART:
        fields[0] = _VIEW_PANEL_MODE_NEEDS_ARTWORK
        fields[5] = i18n.t(STEP_B_TITLE)
        fields[6] = _illustration_url(type_key, "POST")
    elif not fields[5]:
        fields[5] = escape_html(card["name"])
    return fields


def _type_trigger_html(card, type_id, type_label, type_key, css_class, inner_html,
                       aria_label, extra_attrs=""):
    """One aircraft type's trigger for the shared dialog: the airline row
    itself for the airline-level type, a hidden twin per further type.
    Carries the whole `data-view-panel-*` vocabulary, so opening it fills
    the sheet with that type's picture, upload address and switcher."""
    is_base = type_id == ANY_TYPE_ID
    has_builtin, has_override = _artwork_files(type_key, card["state_dir"])
    has_art = has_builtin or has_override
    title = card["name"] if is_base else "%s, %s" % (card["name"], type_label)
    (mode, _has_manual, _superseded, manual_value, resolve_prefix_value, heading_value,
     upload_action_value, delete_action_value, manual_note_value, first_seen_value,
     last_seen_value, count_value) = _type_fields(card, type_key, is_base, has_art)
    image_url = _illustration_url(type_key)
    busted_image_url = image_url + _illustration_cache_buster(type_key, card["state_dir"])
    if mode == _VIEW_PANEL_MODE_NEEDS_ARTWORK or not has_art:
        busted_image_url = ""
    sheet = card["sheet"]
    sheet_values = airline_sheet.attr_values(
        sheet, type_key, airline_sheet.types_attr_value(card["types"], type_key))
    return _airline_card_zoom_html(
        title, mode, inner_html, busted_image_url, _illustration_url(type_key, "POST"),
        manual_value, resolve_prefix_value, heading_value, upload_action_value, delete_action_value,
        manual_note_value, first_seen_value, last_seen_value, count_value,
        aria_label=aria_label, css_class=css_class, sheet_values=sheet_values,
        extra_attrs=extra_attrs)


def _gap_rows_for_grid(state_dir, manual_registry=None):
    """Eligible gap rows: every prefix in the unresolved-callsign-prefix
    registries of every frame in scope, merged (counts added), with
    `count >= GAP_BLOCK_THRESHOLD` on the merged count, sorted `(-count, prefix)`,
    capped at `GAP_BLOCK_CAP` shown rows. Never raises.

    Skips a prefix with a manual resolution entry already: the poll state
    and the manual registry update on different schedules, so without this
    exclusion a just-resolved prefix could render two resolve-prefix
    elements, letting the dialog's single-match auto-open grab the stale
    one. `manual_registry`, passed by `render()`, avoids a second read of
    the same file.
    """
    if not state_dir:
        return [], 0
    registry = fleet_unresolved.merged_registry(fleet_unresolved.scope_dirs(state_dir))
    if manual_registry is None:
        manual_registry = manual_resolutions.load_manual_resolutions(state_dir)
    eligible = []
    for prefix, entry in registry.items():
        if prefix in manual_registry:
            continue
        if not isinstance(entry, dict):
            continue
        count = entry.get("count")
        if not isinstance(count, int) or isinstance(count, bool):
            continue
        if count < GAP_BLOCK_THRESHOLD:
            continue
        eligible.append((
            prefix,
            count,
            entry.get("first_seen") or "",
            entry.get("last_seen") or "",
            entry.get("example_callsign") or "",
        ))
    eligible.sort(key=lambda row: (-row[1], row[0]))
    shown = eligible[:GAP_BLOCK_CAP]
    overflow_count = max(0, len(eligible) - GAP_BLOCK_CAP)
    return shown, overflow_count


def _gap_overflow_html(overflow_count):
    """Overflow line for the gap block, rendered only when
    `_gap_rows_for_grid()`'s cap hid at least one eligible prefix.

    Links to the System view, not `/airlines`, even though this line
    renders inside Airlines' own gap strip: only the unresolved-prefix
    registry table there lists every hidden prefix.
    """
    if not overflow_count:
        return ""
    return '<p class="text-label section-caption">%s<a href="%s">%s</a>.</p>' % (
        i18n.t(MANUAL_OVERFLOW_TEMPLATE) % overflow_count, "/fleet?view=system",
        i18n.t(MANUAL_OVERFLOW_LINK_TEXT))


# Filter-bar copy, driven client-side by list-filter.js's shared
# [data-filter-input]/[data-filter-count]/[data-filter-clear]/
# [data-filter-empty] attribute contract. The Clear control is a real
# <button> (not an anchor), since this gallery carries no read-only
# constraint.
_FILTER_INPUT_ID = "airlines_gallery_filter_input"
_FILTER_LABEL_TEXT = i18n.msg(
    "airlines.filter_by_airline_or_callsign", "Filter by airline or callsign")
_FILTER_EMPTY_HEADING = i18n.msg("airlines.no_matching_airlines", "No matching airlines")
_FILTER_EMPTY_BODY_TEMPLATE = i18n.msg(
    "airlines.try_a_different_search_or_clear_filter_to_see",
    "Try a different search, or Clear filter to see all %d airlines.")

# "%d of %d shown" and "Clear" are owned by companion/i18n_fr/health.py,
# not airlines.py — the same ids health_page.py's own filter bar uses.
_FILTER_COUNT_TEMPLATE = i18n.msg("health.of_shown", "%d of %d shown")
_FILTER_PLACEHOLDER_TEXT = i18n.msg(
    "airlines.search_placeholder", "Airline or callsign…")


def _filter_bar_html(total, chips=None):
    """Filter bar over the editor table, inert without JS (list-filter.js's
    early-return guard leaves the full table usable). `chips` adds the kind
    chips (`airline_rows.chips`)."""
    return layout.filter_bar_html(
        _FILTER_INPUT_ID, i18n.t(_FILTER_LABEL_TEXT),
        i18n.t(_FILTER_PLACEHOLDER_TEXT), i18n.t(_FILTER_COUNT_TEMPLATE),
        total, total, i18n.t(_FILTER_EMPTY_HEADING),
        i18n.t(_FILTER_EMPTY_BODY_TEMPLATE) % total, chips=chips,
        chips_legend=airline_rows.chips_legend() if chips else "", chips_scroll=True,
        chips_more_from=airline_rows.CHIPS_IN_MENU_FROM)


def unresolved_row_for_prefix(state_dir, prefix):
    """Is `prefix` a real, live member of the unresolved-callsign-prefix
    registry right now? Public because companion/app.py's POST handler
    re-runs this exact function as its own membership check, so the read
    path and the write path can never diverge.

    Validate-then-join over a closed, server-written set: every displayed
    value comes from the tuple this function returns, never from the
    caller's raw query-string value. `prefix` is normalised
    (`manual_resolutions.normalise_prefix()`) at this function's own
    boundary — the one shared membership test, so normalising elsewhere
    would risk disagreement for the same input.

    Returns `None` unless the entry is a well-formed dict with an `int`,
    non-`bool` `count`; otherwise the five-tuple `(prefix, count,
    first_seen, last_seen, example_callsign)`, with `prefix` being the
    normalised value. Never raises.
    """
    prefix = manual_resolutions.normalise_prefix(prefix)
    if prefix is None:
        return None
    registry = fleet_unresolved.merged_registry(fleet_unresolved.scope_dirs(state_dir))
    entry = registry.get(prefix)
    if not isinstance(entry, dict):
        return None
    count = entry.get("count")
    if not isinstance(count, int) or isinstance(count, bool):
        return None
    return (
        prefix,
        count,
        entry.get("first_seen") or "",
        entry.get("last_seen") or "",
        entry.get("example_callsign") or "",
    )


def _resolve_section_html(ctx):
    """The conditional resolve section: `""` when `ctx.resolve_prefix`
    is falsy; otherwise one of several states, decided from server-side
    data alone, never from the raw query-string value past the first
    membership check. Its markup comes from the shared rendering functions
    above, as their no-JS-fallback call site (the dialog is their second).

    A missing live gap row does not mean "nothing to resolve": the
    registry's own cleanup removes a resolved prefix from the live gap
    registry on the next poll cycle, including one a manual entry itself
    just resolved. This function re-validates the prefix and falls through
    to the same manual-registry-driven derivation used when the row is
    still live, with an empty sighting context. Only a prefix with neither
    a live gap nor a manual entry shows the stale sentence. The
    manual-delete form renders only for the two branches that reached a
    stored entry.
    """
    prefix_raw = ctx.resolve_prefix
    if not prefix_raw:
        return ""
    state_dir = ctx.state_dir
    now = ctx.now
    back_link = '<a class="text-label" href="%s">%s</a>' % (
        device_scope.scoped(MANAGE_ROUTE), i18n.t(RESOLVE_BACK_LINK_TEXT))

    row = unresolved_row_for_prefix(state_dir, prefix_raw)
    if row is not None:
        prefix = row[0]
        context_html = _resolve_context_html(row, now)
    else:
        prefix = manual_resolutions.normalise_prefix(prefix_raw)
        context_html = ""

    if prefix is None:
        body = '<p class="text-body">%s</p>' % i18n.t(RESOLVE_STALE_BODY)
        return '<div class="page-section" data-resolve-fallback>%s%s</div>' % (back_link, body)

    registry = manual_resolutions.load_manual_resolutions(state_dir)
    entry = registry.get(prefix)

    if entry is None:
        if row is None:
            # Genuinely nothing to resolve: no live gap and no manual entry.
            body = '<p class="text-body">%s</p>' % i18n.t(RESOLVE_STALE_BODY)
            return '<div class="page-section" data-resolve-fallback>%s%s</div>' % (back_link, body)
        # Step A: name not yet saved, so no entry exists and no delete form.
        heading = '<h2 class="text-heading">%s</h2>' % i18n.t(RESOLVE_HEADING)
        form = _resolve_name_form_html(prefix, "")
        return '<div class="page-section" data-resolve-fallback>%s%s%s%s</div>' % (
            back_link, heading, context_html, form)

    # Recompute the key from the stored name — never from the query
    # string, and never re-derive the slug locally.
    airline_name = entry.get("airline_name")
    key = manual_resolutions.illustration_key_for_name(airline_name)
    if not key:
        # Corrupt-file case: a stored name that no longer slugs must
        # not render a form.
        body = '<p class="text-body">%s</p>' % i18n.t(RESOLVE_STALE_BODY)
        return '<div class="page-section" data-resolve-fallback>%s%s</div>' % (back_link, body)

    escaped_name = escape_html(airline_name)
    heading = '<h2 class="text-heading">%s</h2>' % (i18n.t(STEP_B_HEADING_TEMPLATE) % escaped_name)
    # An entry exists past this point in every remaining branch, so the
    # delete form is eligible in both.
    delete_form = _manual_delete_form_html(_manual_delete_action(prefix))

    if not illustrations.has_pictures(key, state_dir):
        # Step B: name already saved, no artwork exists yet.
        upload_action = _illustration_url(key, "POST")
        upload_zone = _resolve_upload_form_html(upload_action, "")
        skip_link = '<a class="text-label" href="%s">%s</a>' % (
            device_scope.scoped(MANAGE_ROUTE), i18n.t(STEP_B_SKIP_TEXT))
        return '<div class="page-section" data-resolve-fallback>%s%s%s%s%s%s</div>' % (
            back_link, heading, context_html, upload_zone, skip_link, delete_form)

    # Already resolved: a bookmark or a Back press landed on a prefix
    # still listed as a gap, but a manual entry already names an airline
    # that has artwork. No controls except delete.
    body = '<p class="text-body">%s</p>' % (i18n.t(RESOLVE_ALREADY_DONE_TEMPLATE) % escaped_name)
    return '<div class="page-section" data-resolve-fallback>%s%s%s%s</div>' % (back_link, heading, body, delete_form)


def _manual_delete_action(prefix):
    """The delete form's `action` attribute for `prefix`, built once here
    so the desktop `<tr>` and the mobile `<li>` can never diverge into
    building two different strings for the same row.
    """
    return device_scope.scoped(
        "%s%s%s" % (MANUAL_DELETE_ROUTE_PREFIX, escape_html(prefix), MANUAL_DELETE_ROUTE_SUFFIX),
        "POST")


def _illustration_url(key, method="GET"):
    """The illustration route for `key` (an image source for GET, an upload
    action for POST), under the current device's prefix on a non-live
    device's page."""
    url = device_scope.scoped(
        "%s%s.png" % (ILLUSTRATION_ROUTE_PREFIX, escape_html(key)), method)
    return url


def manual_prefix_renamable(prefix):
    """Whether a hand-named prefix can be renamed: the built-in tables, the
    airlines known by name only included, do not name it (their name wins at
    runtime, so a rename would change nothing)."""
    return not enrich.static_airline_name_for_prefix(prefix) and prefix not in dict(
        enrich.names_without_artwork())


def _manual_resolution_rows(state_dir, registry):
    """`(prefix, airline_name, created_at, superseded, needs_artwork)`
    tuples from an already-loaded `registry`, via
    `manual_resolutions.entry_rows()` (prefix-ascending).

    `superseded` is set when the static table already has an entry for
    `prefix`, whose entry wins at runtime; nothing here mutates the
    registry. `needs_artwork` is `True` only for an active entry whose
    stored name has no resolved artwork yet.
    """
    rows = []
    for prefix, airline_name, created_at in manual_resolutions.entry_rows(registry):
        superseded = bool(enrich.static_airline_name_for_prefix(prefix))
        needs_artwork = False
        if not superseded:
            key = manual_resolutions.illustration_key_for_name(airline_name)
            needs_artwork = bool(key) and not illustrations.has_pictures(key, state_dir)
        rows.append((prefix, airline_name, created_at, superseded, needs_artwork))
    return rows


def _entries_by_slug(ctx, now):
    """`{slug: AirlineEntry}` from the stored sightings of every frame in
    scope (the list is global, not per frame): the views, last seen and
    aircraft types of each airline. Without a request scope the context's
    own state directory is used. Unreadable histories give no sightings."""
    overrides = ctx.name_overrides or {}
    dirs = [device.state_dir for device in device_scope.current_devices()]
    if ctx.state_dir:
        dirs.append(ctx.state_dir)
    entries, _summary = airline_collection.collection_across(dirs, now, overrides)
    return {entry.slug: entry for entry in entries}


def _seen_only_names(entries_by_slug, taken):
    """Names of the airlines some frame saw that the table has no row for yet
    (not curated, not hand-named, not known by name), in sighting-slug order."""
    names = []
    for slug in sorted(entries_by_slug):
        entry = entries_by_slug[slug]
        if entry.curated or not entry.seen or entry.name in taken or entry.name in names:
            continue
        if manual_resolutions.illustration_key_for_name(entry.name):
            names.append(entry.name)
    return names


def _table_data(ctx):
    """`(TableData, number of unidentified prefixes beyond the grid)` for
    the Airlines editor: every input the table and its fragments read."""
    ctx = page_context.coerce(ctx)
    state_dir = ctx.state_dir
    # Read once and threaded into every card builder, so the JS path's
    # data-* text and the no-JS path's rendered text come from one value
    # and cannot disagree.
    now = ctx.now
    pairs = illustrations.target_variants_by_airline()

    # Loaded once here and threaded into _gap_rows_for_grid() below, so
    # one render() call reads manual_resolutions.json exactly once.
    registry = ctx.manual_resolutions
    if registry is None:
        registry = manual_resolutions.load_manual_resolutions(state_dir) if state_dir else {}
    manual_rows = _manual_resolution_rows(state_dir, registry)

    gap_shown, gap_overflow_count = _gap_rows_for_grid(state_dir, registry)

    # manual_info_by_name maps a card's display name to its own
    # (prefix, superseded, needs_artwork) triple — a superseded row's name
    # is the built-in airline's name, an active row's is its own stored
    # name; only the first occurrence of a name is kept. An entry only
    # earns an injected card when its stored name still resolves to a key.
    curated_names = {name for name, _shapes in pairs}
    manual_info_by_name = {}
    injected_pairs = []
    injected_names = set()
    for prefix, airline_name, _created_at, superseded, needs_artwork in manual_rows:
        if not superseded and not manual_resolutions.illustration_key_for_name(airline_name):
            continue
        display_name = (
            enrich.static_airline_name_for_prefix(prefix) if superseded else airline_name)
        if display_name and display_name not in manual_info_by_name:
            manual_info_by_name[display_name] = (prefix, superseded, needs_artwork)
        if (not superseded and airline_name not in curated_names
                and airline_name not in injected_names):
            injected_pairs.append((airline_name, []))
            injected_names.add(airline_name)
    promoted_prefixes = airline_missing.promoted(
        state_dir, registry, curated_names | injected_names)
    entries_by_slug = _entries_by_slug(ctx, now)
    known_rows = airline_missing.rows(state_dir, registry)
    taken = curated_names | injected_names | set(promoted_prefixes) | {
        name for _prefix, name in known_rows}
    pairs = pairs + injected_pairs + [(name, []) for name in promoted_prefixes] + [
        (name, []) for name in _seen_only_names(entries_by_slug, taken)]

    overrides = ctx.name_overrides or {}
    sheets_by_name = {}
    for name in curated_names:
        sheet = airline_sheet.card_sheet(name, overrides)
        if sheet is not None:
            sheets_by_name[name] = sheet
    focus_key = (
        ctx.sheet_key if ctx.flash_key in airline_sheet.NAME_REFUSAL_FLASHES else "") or ""

    data = airline_table.TableData(
        pairs=pairs, state_dir=state_dir, now=now, sheets_by_name=sheets_by_name,
        manual_info_by_name=manual_info_by_name, entries_by_slug=entries_by_slug,
        gap_rows=gap_shown, root_state_dir=ctx.root_state_dir or "",
        known_rows=known_rows,
        promoted_prefixes=promoted_prefixes,
        focus_key=focus_key,
        default_types=airline_default_types.load_default_types(state_dir),
        types_open=ctx.types_open == airline_table.TYPES_ALL)
    return data, gap_overflow_count


def types_fragment(ctx, index):
    """The aircraft-type rows of the airline group at position `index` of
    the editor table (the airlines of the built-in tables, then the names the
    application knows), as the markup the group holds once opened; empty when
    there is no such group or it has no rows."""
    ctx = page_context.coerce(ctx)
    data, _overflow = _table_data(ctx)
    if 0 <= index < len(data.pairs):
        builtin_name, shapes = data.pairs[index]
    elif 0 <= index - len(data.pairs) < len(data.known_rows):
        builtin_name, shapes = data.known_rows[index - len(data.pairs)][1], []
    else:
        return ""
    row = airline_table.row_facts(data, index, builtin_name, shapes)
    return airline_table.sub_rows_html(row) if row else ""


def render(ctx):
    """The Airlines editor: page header, the filter bar, then one table with
    the unidentified prefixes first and one group of rows per airline in
    `illustrations.target_variants_by_airline()` order plus any injected
    manual-only airline, the manual resolutions list, the shared lightbox
    dialog, and the conditional resolve section.

    Reads `state_dir`, `now`, `resolve_prefix` and `manual_resolutions`
    from the coerced `ctx` by plain attribute access — `render({})` must
    still render the plain gallery. Opens no database; the filter bar and
    lightbox render whenever at least one card exists.
    """
    # coerce(): test_view_pages.py calls render({}) with a literal empty
    # dict, and every real caller supplies state_dir.
    ctx = page_context.coerce(ctx)
    table_data, gap_overflow_count = _table_data(ctx)
    resolve_html = _resolve_section_html(ctx)
    overflow_html = _gap_overflow_html(gap_overflow_count)
    pairs, gap_shown = table_data.pairs, table_data.gap_rows
    lightbox_html = _lightbox_html() if (pairs or gap_shown) else ""
    table_html, chips = airline_table.table_and_chips(table_data)
    filter_html = _filter_bar_html(chips[0][2], chips) if (pairs or gap_shown) else ""
    return (
        layout.page_header(i18n.t(AIRLINE_EDITOR_LABEL))
        + filter_html
        + airline_table.show_types_link_html(table_data)
        + table_html
        + overflow_html
        + lightbox_html
        + resolve_html
    )
