# SPDX-License-Identifier: AGPL-3.0-only
"""What an airline of the Airlines editor still needs illustrated.

An airline needs one picture per aircraft family it was seen with that has none of its own; an
airline with no sighting and no artwork needs one whose type the owner picks in the dialog
(`ask_button`). `todo_items` lists those needs for the editor's rows, `rows` and `promoted`
split the airlines the application knows by name into those without artwork and those whose
uploaded artwork gives them a row of the table. Nothing here stores anything and no route is
added: the buttons post to the existing illustration upload route. Names reach the markup only
through `escape_html`.
"""
import companion.i18n as i18n
import companion.layout as layout
from companion.layout import escape_html
from companion.pages import airline_families
from server.plane import enrich, illustrations, manual_resolutions

ADD_TEXT = i18n.msg("airlines.missing_add", "Illustration")
ADD_ARIA = i18n.msg("airlines.missing_add_aria", "Add an illustration for %s, %s")
ADD_ASK_ARIA = i18n.msg(
    "airlines.missing_add_ask_aria", "Add an illustration for %s, type to choose")

# The page's add-illustration step has no aircraft type of its own to name: it
# is the airline-level one.
_NO_MANUAL_FIELDS = ("art", False, False, "", "", "", "", "", "", "", "", "")
ASK_KIND = "ask"


def _table():
    """`airline_table`, imported late: it imports this module to render."""
    from companion.pages import airline_table
    return airline_table


def rows(state_dir, registry):
    """The `(prefix, name)` pairs the application knows by name and that have
    no artwork, sorted by name: not an airline whose prefix the owner named by
    hand (that airline is in the editor's data already)."""
    registry = registry or {}
    pairs = []
    for prefix, name in enrich.names_without_artwork():
        key = manual_resolutions.illustration_key_for_name(name)
        if prefix in registry or not key:
            continue
        if illustrations.has_pictures(key, state_dir):
            continue
        pairs.append((prefix, name))
    return tuple(pairs)


def promoted(state_dir, registry, taken):
    """`{name: prefix}` of the airlines named by the application whose
    uploaded artwork gives them a row of the main table: not hand-named (that
    row exists already) and not in `taken`, the names the table lists."""
    registry = registry or {}
    found = {}
    for prefix, name in enrich.names_without_artwork():
        key = manual_resolutions.illustration_key_for_name(name)
        if prefix in registry or not key or name in taken or name in found:
            continue
        if illustrations.has_pictures(key, state_dir):
            found[name] = prefix
    return found


def _family_label(sub):
    return airline_families.family_label(sub["slug"]) or sub["code"]


def todo_items(row):
    """The rows an airline needs: one per seen aircraft family with no picture
    of its own (most seen first), else the single "type to choose" row of an
    airline with no artwork at all, else none."""
    subs = sorted(
        (sub for sub in row["sub_rows"] if sub["views"] and not sub["has_own"] and sub["slot"]),
        key=lambda sub: (-sub["views"], sub["code"]))
    if subs:
        return subs
    return [ASK_KIND] if not row["has_art"] else []


def _add_inner():
    return layout.icon_html("icon-picture-add")


def _ask_nojs(page, key):
    """The no-script upload of a row that asks for the type: the type select
    comes first in the multipart body, as the upload route reads it."""
    table = _table()
    options = "".join(
        '<option value="%s">%s</option>' % (escape_html(code), escape_html(code))
        for code in page.ask_type_options())
    select = (
        '<select name="%s" required class="%s" aria-label="%s"><option value="">%s</option>%s</select>'
    ) % (page.DEFAULT_TYPE_QUERY_PARAM, page.ASK_TYPE_CLASS, escape_html(i18n.t(page.ASK_TYPE_LABEL)),
         escape_html(i18n.t(page.ASK_TYPE_LABEL)), options)
    form = table.change_art_form(page, key, i18n.t(ADD_TEXT), "btn btn--secondary", "")
    return form.replace("<label", select + "<label", 1)


def _ask_button(page, state_dir, row):
    """The "type to choose" row's button: the dialog asks for the aircraft type
    first (Upload stays disabled until it is chosen)."""
    name, key = row["name"], row["key"]
    card = {
        "name": name, "state_dir": state_dir, "sheet": None,
        "manual_fields": _NO_MANUAL_FIELDS, "types": [],
    }
    trigger = page._type_trigger_html(
        card, page.ANY_TYPE_ID, name, key, "airlines-act airlines-act--icon", _add_inner(),
        i18n.t(ADD_ASK_ARIA) % name,
        extra_attrs='%s="" data-tip="%s" ' % (
            page.ASK_TYPE_ATTR, escape_html(i18n.t(_table().ACTION_ADD_ART))))
    return '<span class="js-gate airlines-act-gate">%s</span><span class="airlines-act-nojs">%s</span>' % (
        trigger, _ask_nojs(page, key))


ask_button = _ask_button
