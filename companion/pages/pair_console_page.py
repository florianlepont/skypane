# SPDX-License-Identifier: AGPL-3.0-only
"""The Console page that associates a pending frame with a person: markup only.

An administrator sees the frame's hardware type (read only), picks the
frame's owner among the active users (themselves first, labelled "Me") and
submits to the pairing route. No pairing code is asked: the frame is chosen by
its pending id in the address, which the handler checks before rendering.
Every dynamic value is escaped here.
"""
from companion import i18n
from companion.ui import components as ui_components
from companion.ui import groups as ui_groups
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t

PAIR_PREFIX = "/fleet/pair/"
FLEET_ROUTE = "/fleet"
OWNER_FIELD = "owner_user_id"
OWNER_ID = "pair-owner"

TITLE = i18n.msg("admin_pair.title", "Pair the frame")
_TYPE_LABEL = i18n.msg("admin_pair.type_label", "Hardware type")
_OWNER_LABEL = i18n.msg("admin_pair.owner_label", "Owner")
_OWNER_HELP = i18n.msg(
    "admin_pair.owner_help",
    "The frame will belong to this person. The action is recorded in the log.")
_ME = i18n.msg("admin_pair.me", "Me (%s)")
_CANCEL = i18n.msg("admin_pair.cancel", "Cancel")
_SUBMIT = i18n.msg("admin_pair.submit", "Pair")


def pair_href(pending_id):
    """The address of the page for one pending frame."""
    return PAIR_PREFIX + pending_id


def owner_choices(options, me_id, me_email):
    """`options` ((id text, label) pairs, the person signed in first) with that
    person's label replaced by "Me (email)"."""
    return tuple(
        (value, i18n.t(_ME) % me_email if value == str(me_id) else label)
        for value, label in options)


def render(pending_id, type_name, choices):
    """The page body: the form with the read-only type and the owner select."""
    options = "".join(
        '<option value="%s"%s>%s</option>' % (
            _esc(value), " selected" if index == 0 else "", _esc(label))
        for index, (value, label) in enumerate(choices))
    select = (
        '<select id="%s" class="row__trailing" name="%s" required>%s</select>'
        % (OWNER_ID, OWNER_FIELD, options))
    rows = ui_groups.row(i18n.t(_TYPE_LABEL), value_html=_esc(type_name)) + ui_groups.row(
        label_html='<label for="%s">%s</label>' % (OWNER_ID, _t(_OWNER_LABEL)),
        detail=i18n.t(_OWNER_HELP), trailing_html=select)
    actions = (
        '<div class="pair-console__actions">'
        '<a class="btn btn--secondary" href="%s">%s</a>'
        '<button type="submit" class="btn btn--primary">%s</button></div>') % (
            FLEET_ROUTE, _t(_CANCEL), _t(_SUBMIT))
    return (
        '<form class="pair-console fleet-other" method="post" action="%s">%s%s%s</form>' % (
            _esc(pair_href(pending_id)), ui_components.csrf_field(),
            ui_groups.group(rows), actions))
