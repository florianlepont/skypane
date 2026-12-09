# SPDX-License-Identifier: AGPL-3.0-only
"""Frame co-management: the three POST route paths, the form field names, the
flash keys and their texts, and the pure markup of the Access group of Frame
settings (and the Fleet page's Access section) and of the Leave this frame and
Remove this frame dialogs, so the handlers, the pages and the flash registry all
read one definition.

The Access group takes a `CardView` and reads nothing else. It is for an owner
or an administrator only; the invited-user list reaches it only through
`candidates`, which the view builder fills for an administrator alone. Its
forms post to the frame's own `/devices/<id>/...` routes and carry the host
page path as `return_to`, so the person lands back on the page they came from.
"""
from typing import NamedTuple

from companion import i18n
from companion.ui import console_only
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t
from companion.ui.base import icon_html
from companion.ui.base import validation_attrs

# The Console's key-value rows lead with this decorative icon for each person.
_PERSON_ICON = "icon-person"

ADD_ROUTE = "/co-managers/add"
REMOVE_ROUTE = "/co-managers/remove"
LEAVE_ROUTE = "/co-managers/leave"
REMOVE_FRAME_ROUTE = "/frame/remove"

FIELD_EMAIL = "email"
FIELD_USER_ID = "user_id"
FIELD_RETURN_TO = "return_to"

# The only pages a co-manager form may return to: Fleet, or the Frame settings
# page of the frame the form acts on; exact paths, nothing else.
RETURN_FLEET = "/fleet"
RETURN_ACCOUNT = "/account"
RETURN_PATHS = (RETURN_FLEET,)
FRAME_SETTINGS_ROUTE = "/frame-settings"
ACCESS_QUERY = "access"
# The label id of the Access group of Frame settings.
ACCESS_LABEL_ID = "frame-settings-access"

FLASH_ADDED = "co_manager_added"
FLASH_REMOVED = "co_manager_removed"
FLASH_LEFT = "co_manager_left"
FLASH_ADD_REFUSED = "co_manager_add_refused"
FLASH_FAILED = "co_manager_failed"
FLASH_LEAVE_NOOP = "co_manager_leave_noop"
FLASH_FRAME_REMOVED = "frame_removed"
FLASH_FRAME_REMOVE_REFUSED = "frame_remove_refused"
FLASH_FRAME_REMOVE_LIVE = "frame_remove_live"

# None of these texts carries a placeholder: the typed address, an id or a
# frame name never reaches a flash.
FLASH_ADDED_TEXT = i18n.msg(
    "co_managers.flash_added",
    "Co-manager added — they can now manage this frame.")
FLASH_REMOVED_TEXT = i18n.msg(
    "co_managers.flash_removed",
    "Co-manager removed — they no longer have access to this frame.")
FLASH_LEFT_TEXT = i18n.msg(
    "co_managers.flash_left",
    "You left the frame — it no longer appears in your account.")
FLASH_ADD_REFUSED_TEXT = i18n.msg(
    "co_managers.flash_add_refused",
    "That address can't be added — check the spelling, or ask an "
    "administrator to invite this person first.")
FLASH_FAILED_TEXT = i18n.msg(
    "co_managers.flash_failed",
    "Couldn't update co-managers — try again in a moment.")
FLASH_LEAVE_NOOP_TEXT = i18n.msg(
    "co_managers.flash_leave_noop",
    "Nothing changed — only co-managers can leave a frame.")

FLASH_FRAME_REMOVED_TEXT = i18n.msg(
    "co_managers.flash_frame_removed",
    "Frame removed — it no longer appears in your account.")
FLASH_FRAME_REMOVE_REFUSED_TEXT = i18n.msg(
    "co_managers.flash_frame_remove_refused",
    "Nothing changed — only the owner of a frame can remove it.")
FLASH_FRAME_REMOVE_LIVE_TEXT = i18n.msg(
    "co_managers.flash_frame_remove_live",
    "This frame cannot be removed. Ask an administrator.")

_CANCEL = i18n.msg("co_managers.cancel", "Cancel")
# Same id and English as the Rename frame page's action.
_LEAVE_TITLE = i18n.msg("co_managers.leave_title", "Leave this frame?")
_PILL_OWNER = i18n.msg("co_managers.pill_owner", "Owner")
_PILL_YOU = i18n.msg("co_managers.pill_you", "You")
_PILL_DISABLED = i18n.msg("co_managers.pill_disabled", "Disabled")
_EMPTY_HEADING = i18n.msg("co_managers.empty_heading", "No co-managers yet")
_EMPTY_BODY_OWNER = i18n.msg(
    "co_managers.empty_body_owner",
    "Add someone by e-mail address so they can manage this frame too.")
_EMPTY_BODY_ADMIN = i18n.msg(
    "co_managers.empty_body_admin",
    "Choose an invited person to let them manage this frame too.")
_ROW_TITLE = i18n.msg("co_managers.row_title", "Co-managers")
_EMPTY_INLINE = i18n.msg(
    "co_managers.empty_inline",
    "None yet. An invited person can also manage this frame.")
_LABEL_EMAIL = i18n.msg("co_managers.label_email", "E-mail address")
_HELPER_EMAIL = i18n.msg(
    "co_managers.helper_email", "The person must already be invited to SkyPane.")
_LABEL_PERSON = i18n.msg("co_managers.label_person", "Invited person")
_CHOOSE_PERSON = i18n.msg("co_managers.choose_person", "Choose a person")
_NO_CANDIDATES = i18n.msg(
    "co_managers.no_candidates",
    "Everyone who is invited is already on this frame.")
_ADD_BUTTON = i18n.msg("co_managers.add_button", "Add a co-manager")
_ADD_SHORT = i18n.msg("co_managers.add_short", "Add")
_REMOVE_BUTTON = i18n.msg("co_managers.remove_button", "Remove")
_REMOVE_ARIA = i18n.msg("co_managers.remove_aria", "Remove %s from this frame")
_REMOVE_PERSON_TITLE = i18n.msg("co_managers.remove_person_title", "Remove %s?")
_REMOVE_PERSON_CONSEQUENCE = i18n.msg(
    "co_managers.remove_person_loses_access", "This person will lose access to this frame.")
_LEAVE_TEXT = i18n.msg("co_managers.leave", "Leave this frame")
_LEAVE_CONSEQUENCE = i18n.msg(
    "co_managers.leave_loses_access", "You lose access to this frame and its settings.")
_LEAVE_DETAIL = i18n.msg(
    "co_managers.leave_can_be_added_again",
    "The owner or an administrator can add you again.")
_LEAVE_KEEP = i18n.msg("co_managers.leave_keep", "Stay on this frame")

_REMOVE_FRAME_TEXT = i18n.msg("co_managers.remove_frame", "Remove this frame")
_REMOVE_FRAME_TITLE = i18n.msg("co_managers.remove_frame_title", "Remove this frame?")
_REMOVE_FRAME_KEEP = i18n.msg("co_managers.remove_frame_keep", "Keep this frame")
_REMOVE_FRAME_CONSEQUENCE = i18n.msg(
    "co_managers.remove_frame_leaves_your_account",
    "This frame leaves your account and its co-managers lose access.")
_REMOVE_FRAME_DETAIL = i18n.msg(
    "co_managers.remove_frame_can_be_assigned_again",
    "An administrator can assign it to someone again later; its history is kept.")

_MAX_EMAIL_CHARS = 254


class CardView(NamedTuple):
    """What the Access group shows. `members` is a tuple of
    (user_id, email, disabled); `candidates` is a tuple of e-mails, empty for
    anyone who is not an administrator."""
    owner_email: str
    members: tuple
    candidates: tuple
    viewer_user_id: int | None
    is_admin_viewer: bool
    can_remove_frame: bool = False


def frame_settings_path(device_id):
    """The Frame settings page of one frame, the page its dialogs sit on."""
    return "/devices/%s%s" % (device_id, FRAME_SETTINGS_ROUTE)


def safe_return_to(value, device_id=None):
    """`value` when it is exactly one of the pages a form may return to (Fleet,
    or the Frame settings page of `device_id`), else None. No prefix, query or
    look-alike path passes."""
    if not isinstance(value, str):
        return None
    if value in RETURN_PATHS:
        return value
    if device_id is not None and value == frame_settings_path(device_id):
        return value
    return None


def dialog_id(prefix, device_id):
    """A dialog slug for a frame: device ids carry underscores that a dialog
    slug does not allow."""
    return "%s-%s" % (prefix, str(device_id).lower().replace("_", "-"))


def leave_dialog_id(device_id):
    return dialog_id("dlg-leave", device_id)


def remove_frame_dialog_id(device_id):
    return dialog_id("dlg-remove-frame", device_id)


def _csrf_field():
    # Imported on use: this module loads while the page registry is importing.
    from companion import layout
    return layout.csrf_field()


def _warning_icon():
    from companion import layout
    return layout.toast_icon_html("warning")


def _frame_route(device_id, route):
    return "/devices/%s%s" % (device_id, route)


def _return_field(return_to):
    return '<input type="hidden" name="%s" value="%s">' % (
        FIELD_RETURN_TO, _esc(return_to))


def _pill(message):
    from companion.ui import components as ui_components
    return ui_components.pill_html(i18n.t(message))


def remove_person_dialog_id(device_id, user_id):
    """The slug of the dialog that asks before one co-manager is removed."""
    return "%s-%d" % (dialog_id("dlg-remove-person", device_id), int(user_id))


def _remove_trigger_html(device_id, user_id, email):
    """The Remove control of a co-manager row: a link that opens that person's
    confirmation (a hash link, so it works without script)."""
    from companion.ui import modal as ui_modal
    return (
        '<span class="co-manager__remove">%s</span>' % ui_modal.trigger_html(
            remove_person_dialog_id(device_id, user_id), _t(_REMOVE_BUTTON),
            "btn btn--ghost co-manager__remove-btn", i18n.t(_REMOVE_ARIA) % email))


def _empty_html(view):
    from companion import layout
    body = _EMPTY_BODY_ADMIN if view.is_admin_viewer else _EMPTY_BODY_OWNER
    return layout.empty_state(
        i18n.t(_EMPTY_HEADING), i18n.t(body), compact=True)


def _field_ids(device_id, prefix="co-manager"):
    slug = dialog_id(prefix, device_id)
    return slug + "-email", slug + "-person", slug + "-email-help"


def _typed_field_html(device_id, prefix="co-manager", helper=True, placeholder=False):
    """The typed e-mail field, with the line saying the person must already be
    invited when `helper`, and its label as the placeholder when `placeholder`
    (where the label itself is hidden)."""
    input_id, _person_id, help_id = _field_ids(device_id, prefix)
    described = ' aria-describedby="%s"' % help_id if helper else ""
    caption = (
        '<p class="text-label section-caption" id="%s">%s</p>' % (help_id, _t(_HELPER_EMAIL))
        if helper else "")
    hint = ' placeholder="%s"' % _t(_LABEL_EMAIL) if placeholder else ""
    return (
        '<p><label for="%s">%s</label>'
        '<input type="email" id="%s" name="%s" autocomplete="off" '
        'data-1p-ignore data-lpignore="true" data-bwignore="true" data-form-type="other" '
        'autocapitalize="none" spellcheck="false" required maxlength="%d"%s%s%s></p>%s' % (
            input_id, _t(_LABEL_EMAIL), input_id, FIELD_EMAIL,
            _MAX_EMAIL_CHARS, described, hint, validation_attrs("email"), caption))


def _select_field_html(device_id, candidates, prefix="co-manager"):
    _input_id, person_id, _help_id = _field_ids(device_id, prefix)
    options = '<option value="">%s</option>' % _t(_CHOOSE_PERSON) + "".join(
        '<option value="%s">%s</option>' % (_esc(email), _esc(email))
        for email in candidates)
    return (
        '<p><label for="%s">%s</label>'
        '<select id="%s" name="%s" required%s>%s</select></p>' % (
            person_id, _t(_LABEL_PERSON), person_id, FIELD_EMAIL,
            validation_attrs("select"), options))


def _inline_remove_html(device_id, user_id, email):
    return _remove_trigger_html(device_id, user_id, email).replace(
        'class="co-manager__remove"', 'class="co-manager__remove row__trailing"', 1)


def _pills_html(pills):
    return "".join(_pill(p) for p in pills)


def _add_form_html(view, device_id, return_to, prefix, short, lead_html="", note_free=False):
    """The Add form as one list item. `short` is the Frame settings form: the
    button reads "Add" and is an outline button, and the picker of an
    administrator shares one line with it. `lead_html` is what stands before
    the field inside the form (the empty state's label and line); `note_free`
    drops the typed address's helper line (the lead already says it)."""
    from companion.ui import components as ui_components
    if view.is_admin_viewer:
        field = _select_field_html(device_id, view.candidates, prefix)
    else:
        field = _typed_field_html(
            device_id, prefix, helper=not note_free, placeholder=note_free)
    if short:
        submit = ui_components.button_html(i18n.t(_ADD_SHORT), "secondary", button_type="submit")
    else:
        submit = '<button type="submit">%s</button>' % _t(_ADD_BUTTON)
    form_class = "row__form row__form--inline" if short else "row__form"
    return (
        '<li class="row row--form%s"><form method="post" action="%s" '
        'class="%s" autocomplete="off">%s%s%s<div class="row__form-field">%s</div>%s'
        "</form></li>" % (
            " access-empty" if lead_html else "",
            _esc(_frame_route(device_id, ADD_ROUTE)), form_class, _csrf_field(),
            _return_field(return_to), lead_html, field, submit))


def _inline_add_row(view, device_id, return_to, prefix, short=False):
    """The Add control as one row: the field, then the Add button."""
    if view.is_admin_viewer and not view.candidates:
        return '<li class="fleet-group__item"><p class="text-label">%s</p></li>' % (
            _t(_NO_CANDIDATES))
    return _add_form_html(view, device_id, return_to, prefix, short)


def _empty_add_row(view, device_id, return_to):
    """The Access group's empty state and its Add control as ONE row: the
    "Co-managers" label with a muted line saying nobody has been added, and the
    picker (or typed address) with its Add button beside it, stacked under the
    text on a narrow card. An administrator with nobody left to add gets the
    label and line, then the note saying so."""
    text = (
        '<div class="row__text"><span class="row__label">%s</span>'
        '<span class="row__detail">%s</span></div>' % (_t(_ROW_TITLE), _t(_EMPTY_INLINE)))
    if view.is_admin_viewer and not view.candidates:
        return '<li class="row access-empty">%s</li>' % text + _inline_add_row(
            view, device_id, return_to, "co-manager", short=True)
    return _add_form_html(
        view, device_id, return_to, "co-manager", True, lead_html=text, note_free=True)


def add_dialog_id(device_id):
    return dialog_id("dlg-add-co-manager", device_id)


def _add_row_html(view, device_id, return_to, prefix, as_dialog):
    """The Add control: the inline form row, or (`as_dialog`) one row that
    opens the Add co-manager dialog."""
    if not as_dialog or (view.is_admin_viewer and not view.candidates):
        return _inline_add_row(view, device_id, return_to, prefix)
    from companion.ui import groups as ui_groups
    row = ui_groups.row(
        i18n.t(_ADD_BUTTON), icon="icon-plus", href="#" + add_dialog_id(device_id),
        chevron=False, extra_class="access-add")
    return row.replace('<a class="row__main"', '<a class="row__main" data-modal-open', 1)


def add_dialog_html(view, device_id, return_to, dismiss_href, frame_name=""):
    """The Add co-manager dialog of one frame (the picker of invited people
    for an administrator, the typed address for an owner); "" when an
    administrator has nobody left to add."""
    from companion.ui import modal as ui_modal
    if view.is_admin_viewer and not view.candidates:
        return ""
    prefix = "co-manager-dialog"
    field = (
        _select_field_html(device_id, view.candidates, prefix) if view.is_admin_viewer
        else _typed_field_html(device_id, prefix, helper=False))
    return ui_modal.dialog_html(
        add_dialog_id(device_id), i18n.t(_ADD_BUTTON),
        _frame_route(device_id, ADD_ROUTE), _csrf_field(),
        _return_field(return_to) + '<div class="modal__field">%s</div>' % field,
        i18n.t(_ADD_BUTTON), i18n.t(_CANCEL), dismiss_href, subtitle=frame_name or None)


def remove_dialogs_html(view, device_id, return_to, dismiss_href):
    """One confirmation dialog per co-manager of the frame: the person's address
    in the title, one line saying what they lose, Cancel and Remove. The form
    posts the same fields the Remove control always posted; `return_to` is the
    page the person lands on and `dismiss_href` where Cancel goes without script."""
    from companion.ui import modal as ui_modal
    body_note = '<div class="modal__box"><p class="text-body">%s<span>%s</span></p></div>' % (
        icon_html("icon-warning", size=20), _t(_REMOVE_PERSON_CONSEQUENCE))
    return "".join(
        ui_modal.dialog_html(
            remove_person_dialog_id(device_id, user_id),
            i18n.t(_REMOVE_PERSON_TITLE) % email,
            _frame_route(device_id, REMOVE_ROUTE), _csrf_field(),
            _return_field(return_to)
            + '<input type="hidden" name="%s" value="%d">' % (FIELD_USER_ID, int(user_id))
            + body_note,
            i18n.t(_REMOVE_BUTTON), i18n.t(_CANCEL), dismiss_href,
            destructive=True, confirm_only=True, variant="confirm")
        for user_id, email, _disabled in view.members)


def _email_html(email):
    """An address as one ellipsised line whose title holds the full value."""
    return '<span class="co-manager__email" title="%s">%s</span>' % (_esc(email), _esc(email))


def access_rows_html(
        view, device_id, return_to, id_prefix="co-manager", compact=False,
        owner_action_html="", add_as_dialog=False):
    """The access content of one frame as the rows of a glass group: the owner
    (with `owner_action_html`, such as Reassign, as its trailing control), each
    co-manager with its Remove action as a trailing control, and the Add control
    as a last row (the inline form, or one row opening the Add co-manager dialog
    when `add_as_dialog`). `compact` is the Fleet page's Access section: the
    people and the actions only, with no empty-state text."""
    from companion.ui import groups as ui_groups
    lead = console_only.row_icon_html(_PERSON_ICON) if compact else ""
    rows = []
    rows.append(ui_groups.row(
        label_html=_email_html(view.owner_email), lead_html=lead,
        value_html=_pills_html((_PILL_OWNER,)), trailing_html=owner_action_html,
        extra_class="access-person" if owner_action_html else ""))
    for user_id, email, disabled in view.members:
        pills = []
        if view.viewer_user_id is not None and user_id == view.viewer_user_id:
            pills.append(_PILL_YOU)
        if disabled:
            pills.append(_PILL_DISABLED)
        rows.append(ui_groups.row(
            label_html=_email_html(email), lead_html=lead,
            value_html=_pills_html(pills),
            trailing_html=_inline_remove_html(device_id, user_id, email),
            extra_class="access-person"))
    if not view.members and not compact:
        rows.append('<li class="fleet-group__item">%s</li>' % _empty_html(view))
    rows.append(_add_row_html(view, device_id, return_to, id_prefix, add_as_dialog))
    return "".join(rows)


def _initials(email):
    """One or two capital letters standing for an address: the first letters of
    the parts of its name (`lea.bernard@x` is LB), else its first letter."""
    local = (email or "").split("@", 1)[0]
    parts = [p for p in local.replace("_", ".").replace("-", ".").split(".") if p]
    letters = "".join(p[0] for p in parts[:2]) or "?"
    return letters.upper()


def _avatar_html(email, owner=False):
    return '<span class="access-avatar%s" aria-hidden="true">%s</span>' % (
        " access-avatar--owner" if owner else "", _esc(_initials(email)))


def _person_row(email, pills, trailing_html="", owner=False):
    from companion.ui import groups as ui_groups
    return ui_groups.row(
        label_html=_email_html(email), value_html=_pills_html(pills),
        lead_html=_avatar_html(email, owner=owner), trailing_html=trailing_html,
        extra_class="access-person")


def access_group_html(view, device_id, return_to, label):
    """The Access group of a frame's settings page: one labelled glass group of
    rows, with no dialog. The owner first (initials chip and an Owner pill), then
    each co-manager with its Remove action as the trailing control, then the Add
    control as the last row (the picker of invited people for an administrator,
    the typed address with its helper line for an owner). With no co-manager the
    Add control and the line saying so are one row. Every form posts to the frame's own routes and
    returns to `return_to`, a whitelisted page path (see `safe_return_to`)."""
    from companion.ui import groups as ui_groups
    rows = [_person_row(view.owner_email, (_PILL_OWNER,), owner=True)]
    for user_id, email, disabled in view.members:
        pills = []
        if view.viewer_user_id is not None and user_id == view.viewer_user_id:
            pills.append(_PILL_YOU)
        if disabled:
            pills.append(_PILL_DISABLED)
        rows.append(_person_row(
            email, pills, _inline_remove_html(device_id, user_id, email)))
    rows.append(
        _inline_add_row(view, device_id, return_to, "co-manager", short=True)
        if view.members else _empty_add_row(view, device_id, return_to))
    return ui_groups.group(
        "".join(rows), label=label, label_id=ACCESS_LABEL_ID,
        extra_class="frame-access group-block--hints")


def remove_frame_dialog_html(device_id, frame_name, keep_href=RETURN_ACCOUNT):
    """The confirmation of an owner removing their frame. The form posts no
    id; the server acts on the frame in the path, for its owner only.
    `keep_href` is where Keep this frame goes without script."""
    from companion.ui import modal as ui_modal
    body = '<p class="text-body">%s%s</p>%s' % (
        _warning_icon(), _t(_REMOVE_FRAME_CONSEQUENCE),
        ui_modal.more_html('<p class="text-body">%s</p>' % _t(_REMOVE_FRAME_DETAIL)))
    return ui_modal.dialog_html(
        remove_frame_dialog_id(device_id), i18n.t(_REMOVE_FRAME_TITLE),
        _frame_route(device_id, REMOVE_FRAME_ROUTE), _csrf_field(), body,
        i18n.t(_REMOVE_FRAME_TEXT), i18n.t(_REMOVE_FRAME_KEEP), keep_href,
        destructive=True, confirm_only=True, subtitle=frame_name)


def leave_dialog_html(device_id, frame_name, return_to=RETURN_ACCOUNT):
    """The confirm-only Leave this frame dialog. The form posts no id; the
    server acts on the caller's own membership."""
    from companion.ui import modal as ui_modal
    body = '<p class="text-body">%s%s</p>%s' % (
        _warning_icon(), _t(_LEAVE_CONSEQUENCE),
        ui_modal.more_html('<p class="text-body">%s</p>' % _t(_LEAVE_DETAIL)))
    return ui_modal.dialog_html(
        leave_dialog_id(device_id), i18n.t(_LEAVE_TITLE),
        _frame_route(device_id, LEAVE_ROUTE), _csrf_field(), body,
        i18n.t(_LEAVE_TEXT), i18n.t(_LEAVE_KEEP), return_to,
        destructive=True, confirm_only=True, subtitle=frame_name)
