# SPDX-License-Identifier: AGPL-3.0-only
"""The Profile row of a frame's Console page (what the frame shows: photos,
planes or both) and the confirmation dialogs it opens.

Markup only. The row is the first item of the Settings section of a live
frame's page and the only one of a pending frame's: three tiles that are
native radio inputs in a form of their own, posting `profile=<value>` to
`companion.console.profile`. Without script a `<noscript>` "Change" button
posts the chosen tile directly; with script (`static/profile-choice.js`)
choosing another tile keeps the stored one checked and opens that target's
confirmation dialog, whose own form carries the target.

Security invariants:
- Every value written into the markup is escaped; the frame's name appears
  only through the escaping helpers.
- Element ids and dialog ids are built from the frame id, which the Fleet
  view read from fleet.db (`d_` or `p_` followed by lowercase hex), turned
  into a lowercase slug; the dialog helper refuses anything else.
- The page is rendered for an administrator only (the Fleet page is); the
  route re-checks the role, the anti-forgery token and the value.
"""
from companion import fleet_moves, frame_profile_text, i18n
from companion.console import profile as console_profile
from companion.pages import fleet_options
from companion.ui import console_only, modal as ui_modal
from companion.ui.base import escape_html as _esc, escaped_message as _t, icon_html
from server import frame_profile

ICON_SIZE = 20

_CHANGE = i18n.msg("frame_profile_row.change", "Change")
_CONFIRM_TITLE = i18n.msg("frame_profile_row.confirm_title", "Change “%s” to %s?")
_CONFIRM_SUBMIT = i18n.msg("frame_profile_row.confirm_submit", "Change profile")

_STOPS_FLIGHTS = i18n.msg(
    "frame_profile_row.effect_stops_flights",
    "Stops showing flights. The screen keeps its current image.")
_KEPT_HIDDEN = i18n.msg(
    "frame_profile_row.effect_kept_hidden",
    "Location, style and colours are kept, only hidden from the owner.")
_FLIGHTS_AGAIN = i18n.msg(
    "frame_profile_row.effect_flights_again",
    "Shows flights again from its next check-in.")
_KEPT = i18n.msg(
    "frame_profile_row.effect_kept", "Location, style and colours are kept.")
_KEEPS_FOR_NOW = i18n.msg(
    "frame_profile_row.effect_keeps_for_now", "Keeps showing flights for now.")
_KEEPS = i18n.msg("frame_profile_row.effect_keeps", "Keeps showing flights.")

_PHOTO = frame_profile.PROFILE_PHOTO
_PLANE = frame_profile.PROFILE_PLANE
_BOTH = frame_profile.PROFILE_BOTH

# The icons of each tile: Both shows the two side by side.
_ICONS = {
    _PHOTO: ("icon-picture",),
    _PLANE: ("icon-plane",),
    _BOTH: ("icon-picture", "icon-plane"),
}


def _slug(frame_id):
    return frame_id.lower().replace("_", "-")


def stored_profile(row):
    """The profile the frame reads as: plane when none is stored."""
    return frame_profile.normalise_profile(row.frame_profile)


def radio_id(row, profile):
    """The id of `profile`'s radio input on `row`'s page."""
    return "profile-%s-%s" % (profile, _slug(row.frame_id))


def dialog_id(row, profile):
    """The id of the dialog that confirms the change of `row` to `profile`."""
    return "profile-to-%s-%s" % (profile, _slug(row.frame_id))


def _action(row):
    return fleet_options.ACTION_PREFIX + row.frame_id + console_profile.PROFILE_SUFFIX


def _head_html(label_id):
    """The row's icon and name; the name's bubble holds its description."""
    return (
        '<span class="fleet-tile__text"><span class="fleet-tile__head">'
        '<span class="fleet-tile__icon">%s</span>'
        '<span class="fleet-tile__label" id="%s">%s</span>%s</span></span>') % (
            icon_html("icon-eye", ICON_SIZE), label_id, _t(frame_profile_text.ROW_NAME),
            console_only.info_tip_html(
                i18n.t(frame_profile_text.ROW_NAME),
                i18n.t(frame_profile_text.ROW_DESCRIPTION)))


def _option_html(row, profile, stored, hint_id):
    """One tile: its radio, laid invisibly over the whole tile, its icons and its name."""
    described = ' aria-describedby="%s"' % hint_id if profile == _BOTH else ""
    icons = "".join(icon_html(icon, ICON_SIZE) for icon in _ICONS[profile])
    return (
        '<label class="profile-choice__option profile-choice__option--%s">'
        '<input type="radio" class="profile-choice__input" name="%s" value="%s" id="%s"%s%s>'
        '<span class="profile-choice__icons" aria-hidden="true">%s</span>'
        '<span class="profile-choice__label">%s</span></label>') % (
            profile, console_profile.PROFILE_FIELD, profile, radio_id(row, profile),
            " checked" if profile == stored else "", described, icons,
            _esc(frame_profile_text.name(profile)))


def row_html(row, csrf_html):
    """The Profile row of `row` (a live or pending FleetRow) as a list of one
    item: its name, then the form of three tiles with the stored profile
    checked and the no-script submit. `csrf_html` is the page's anti-forgery
    field."""
    stored = stored_profile(row)
    slug = _slug(row.frame_id)
    label_id = "profile-label-" + slug
    hint_id = "profile-hint-" + slug
    options = "".join(
        _option_html(row, profile, stored, hint_id) for profile in frame_profile.PROFILES)
    return (
        '<ul class="fleet-tiles fleet-tiles--rows fleet-profile-list">'
        '<li class="fleet-tiles__span"><div class="fleet-tile fleet-tile--wide fleet-tile--profile">'
        '%s<form method="post" action="%s" class="profile-choice-form" data-stored="%s" '
        'data-frame="%s">%s<div class="profile-choice" role="radiogroup" aria-labelledby="%s">%s'
        '<span class="profile-choice__hint" id="%s">%s</span></div>'
        '<noscript><button type="submit" class="profile-choice__submit">%s</button></noscript>'
        '</form></div></li></ul>') % (
            _head_html(label_id), _esc(_action(row)), stored, slug, csrf_html, label_id,
            options, hint_id, _t(frame_profile_text.HINT_BOTH), _t(_CHANGE))


def _effects(stored, target):
    """The (message, ok) lines of the change from `stored` to `target`."""
    if target == _PHOTO:
        return ((_STOPS_FLIGHTS, False), (_KEPT_HIDDEN, True))
    if stored == _PHOTO:
        return ((_FLIGHTS_AGAIN, True), (_KEPT, True))
    if target == _BOTH:
        return ((_KEEPS_FOR_NOW, True), (_KEPT, True))
    return ((_KEEPS, True), (_KEPT, True))


def _dialog_html(row, target, stored, csrf_html):
    title = i18n.t(_CONFIRM_TITLE) % (
        fleet_options.display_name(row), frame_profile_text.name(target))
    body = '<input type="hidden" name="%s" value="%s">%s' % (
        console_profile.PROFILE_FIELD, target,
        ui_modal.effects_html((i18n.t(message), ok) for message, ok in _effects(stored, target)))
    return ui_modal.dialog_html(
        dialog_id(row, target), title, _action(row), csrf_html, body,
        i18n.t(_CONFIRM_SUBMIT), i18n.t(fleet_options.CANCEL),
        fleet_moves.frame_url(row.frame_id), secondary_dismiss=True,
        return_focus_id=radio_id(row, stored))


def dialogs_html(row, csrf_html):
    """One confirmation dialog per profile `row` does not have, each a form
    posting that profile."""
    stored = stored_profile(row)
    return "".join(
        _dialog_html(row, target, stored, csrf_html)
        for target in frame_profile.PROFILES if target != stored)
