# SPDX-License-Identifier: AGPL-3.0-only
"""The Account page body: the caller's own frames first, then who is signed
in and the browser preferences. Pure markup: it takes the signed-in identity
and a sequence of the caller's own frame summaries as arguments and reads
nothing else, so it carries no other account's frame and no MAC, token or
device id beyond the frame's own address and the forms of its dialogs. A frame
shows no battery, hardware or last-contact figure, only its status dot and the
last-seen word. Each frame row opens the frame's Home and carries one icon
button to its Frame settings page, where the frame's name, access and updates
are changed.
"""
import time
from typing import NamedTuple

from companion import build_info, frame_status, i18n, layout, prefs
from companion.ui import components as ui_components, groups as ui_groups, shell as ui_shell
from companion.pages import account_address_page, account_delete_page, account_name_page, account_password_page, co_managers_card, pair_frame_page

ACCOUNT_TITLE = i18n.msg("account.account", "Account")
ACCOUNT_PURPOSE = i18n.msg(
    "account.your_skypane_sign_in_and_preferences",
    "Your SkyPane sign-in and preferences.")
_IDENTITY_TEXT = i18n.msg("account.identity", "Identity")
_EMAIL_TEXT = i18n.msg("account.email", "Email")
_ROLE_TEXT = i18n.msg("account.role", "Role")
_ROLE_USER_TEXT = i18n.msg("account.user", "User")
_ROLE_ADMIN_TEXT = i18n.msg("account.administrator", "Administrator")
_PREFERENCES_TEXT = i18n.msg("account.preferences", "Preferences")
_LANGUAGE_TEXT = i18n.msg("account.language", "Language")
_LANGUAGE_HINT = i18n.msg(
    "account.language_hint", "The language of the companion pages.")
_THEME_TEXT = i18n.msg("account.theme", "Theme")
_THEME_HINT = i18n.msg(
    "account.theme_hint", "Light, dark, or follow the system.")
_MY_FRAMES_TEXT = i18n.msg("account.my_frames", "My frames")
_ADD_FRAME_SOON_TEXT = i18n.msg("account.add_frame_soon", "Coming soon")
UNNAMED_FRAME_TEXT = i18n.msg("account.unnamed_frame", "Unnamed frame")
_SHARED_BY_TEXT = i18n.msg("account.shared_by", "Shared by %s")
_FRAME_SETTINGS_ARIA = i18n.msg("account.frame_settings_aria", "Frame settings: %s")
_PILL_OWNER_TEXT = i18n.msg("account.frame_owner", "Owner")
_PILL_CO_MANAGER_TEXT = i18n.msg("account.frame_co_manager", "Co-manager")
_CO_MANAGER_OF_ONE_TEXT = i18n.msg("account.co_manager_of_one", "Co-manager of 1 frame")
_CO_MANAGER_OF_MANY_TEXT = i18n.msg("account.co_manager_of_many", "Co-manager of %d frames")
_SIGN_OUT_TEXT = i18n.msg("common.sign_out", "Sign out")
_CREDITS_TEXT = i18n.msg("credits.credits", "Credits")
_ABOUT_TEXT = i18n.msg("account.about", "About")
_CREDITS_ROW_DETAIL = i18n.msg("account.credits_detail", "Data sources and licences")
_BUILD_LINE = i18n.msg("account.build_line", "SkyPane build %s")
_BUILD_HINT = i18n.msg("account.build_hint", "Tap to copy for support")
_BUILD_COPIED = i18n.msg("account.build_copied", "Copied")
CREDITS_ROUTE = "/credits"

ROLE_USER = "user"
ROLE_ADMIN = "admin"


class Identity(NamedTuple):
    """What the page shows about the signed-in person: the email, the
    role ("user" or "admin") and the stored (first, last) names, None when
    the person has no account row to keep them in (no Name row then)."""
    email: str
    role: str
    names: tuple[str, str] | None = None


class FrameSummary(NamedTuple):
    """One of the caller's own frames as the page shows it: the name, the
    hardware label (not shown), the address of its Home and the frame id its
    Frame settings address is built from. `last_seen` (epoch seconds, None when never), `battery_percent`,
    `offline`, `state` and `screen_off` only feed the status dot. A frame the
    caller co-manages is `shared` and carries its owner's address in
    `owner_email`."""
    name: str
    hardware: str
    href: str
    device_id: str
    last_seen: float | None = None
    battery_percent: int | None = None
    offline: bool = False
    state: str | None = None
    screen_off: bool = False
    shared: bool = False
    owner_email: str = ""


def _role_text(identity):
    return _ROLE_ADMIN_TEXT if identity.role == ROLE_ADMIN else _ROLE_USER_TEXT


def _preference_row(label, hint, control_html):
    """One labelled preference as a row: its name and a one-line hint, then
    a segmented control sized to its content as the trailing control (it
    drops under the text when the row is too narrow for both)."""
    return ui_groups.row(
        i18n.t(label), detail=i18n.t(hint), trailing_html=control_html,
        extra_class="pref-row")


def _value_row(label, value):
    """A row that only shows a value; a long value ellipsises and keeps its
    full text as the tooltip."""
    return ui_groups.row(
        i18n.t(label),
        value_html='<span title="%s">%s</span>' % (
            layout.escape_html(value), layout.escape_html(value)))


def _role_row(identity, frames):
    """The Role row: the role, and under it how many frames the person
    co-manages when there are any (a plain User is often a co-manager)."""
    shared = sum(1 for frame in frames if frame.shared)
    detail = ""
    if shared:
        detail = i18n.t(_CO_MANAGER_OF_ONE_TEXT if shared == 1 else _CO_MANAGER_OF_MANY_TEXT)
        detail = detail % shared if shared > 1 else detail
    role = i18n.t(_role_text(identity))
    return ui_groups.row(
        i18n.t(_ROLE_TEXT), detail=detail,
        value_html='<span title="%s">%s</span>' % (
            layout.escape_html(role), layout.escape_html(role)))


def _frame_action_html(frame):
    """The row's one action, a 44px icon button named for assistive technology:
    the gear that opens the frame's Frame settings page."""
    name = i18n.t(_FRAME_SETTINGS_ARIA) % frame.name
    return (
        '<a class="account-frame__action" href="%s" aria-label="%s" title="%s">%s</a>' % (
            layout.escape_html(co_managers_card.frame_settings_path(frame.device_id)),
            layout.escape_html(name), layout.escape_html(name),
            layout.icon_html("icon-settings", 20)))


def _frame_line(frame):
    """The muted second line: who shared the frame. The hardware model is
    shown to nobody on this page."""
    return i18n.t(_SHARED_BY_TEXT) % frame.owner_email if frame.shared else ""


def _frame_detail_html(frame, now):
    """The row's detail: who shared the frame, then the status dot with the
    last-seen word."""
    line = _frame_line(frame)
    return (
        '%s<span class="account-frame__status">%s<span>%s</span></span>' % (
            '<span class="account-frame__line">%s</span>' % layout.escape_html(line)
            if line else "",
            frame_status.status_dot_html(frame),
            layout.escape_html(ui_shell.seen_text(frame, now))))


def _frame_row_html(frame, now):
    """One frame: the drawn frame, its name with its role pill and its status,
    the row opening the frame's Home, and its Frame settings gear at the
    right."""
    pill = i18n.t(_PILL_CO_MANAGER_TEXT if frame.shared else _PILL_OWNER_TEXT)
    # One affordance per row: the row itself opens the frame's Home, and the
    # gear beside it replaces the chevron.
    return ui_groups.row(
        label_html='%s %s' % (
            layout.escape_html(frame.name),
            ui_components.pill_html(pill, extra_class="account-frame__role")),
        lead_html=ui_shell.frame_pic_html("account-frame"),
        detail_html=_frame_detail_html(frame, now), href=frame.href,
        trailing_html=_frame_action_html(frame), chevron=False, extra_class="account-frame")


def _add_frame_soon_row():
    """Add a frame for anyone but an administrator: shown, greyed and inert,
    with a "Coming soon" value."""
    return ui_groups.row(
        i18n.t(pair_frame_page.ADD_LINK_TEXT), icon="icon-plus",
        value_html="<span>%s</span>" % layout.escape_html(i18n.t(_ADD_FRAME_SOON_TEXT)),
        extra_class="account-add-frame account-add-frame--soon", attrs='aria-disabled="true"')


def _frames_card(frames, now, admin):
    """The My frames group: the empty state with no frames, else one row per
    frame ordered by name, then the Add a frame row: a link for an
    administrator (pairing by code), greyed for anyone else, whose frames are
    claimed from their QR code."""
    if not frames:
        return ui_groups.group_panel(
            pair_frame_page.empty_state_html(admin), label=i18n.t(_MY_FRAMES_TEXT),
            label_id="account-frames")
    rows = sorted(frames, key=lambda frame: (frame.name.casefold(), frame.href))
    add_row = ui_groups.row(
        i18n.t(pair_frame_page.ADD_LINK_TEXT), icon="icon-plus",
        href=pair_frame_page.PAIR_FRAME_ROUTE,
        extra_class="account-add-frame") if admin else _add_frame_soon_row()
    return ui_groups.group(
        "".join(_frame_row_html(f, now) for f in rows) + add_row,
        label=i18n.t(_MY_FRAMES_TEXT), label_id="account-frames")


def _build_line_html():
    """The quiet build caption that ends the page: the build id and a hint line.
    account-build.js copies the text and swaps the hint line for the copied word.
    The id is validated hex."""
    text = i18n.t(_BUILD_LINE) % build_info.build_id()
    escape = layout.escape_html
    return (
        '<p class="account-build-wrap"><button type="button" class="account-build" '
        'data-build-copy="%s" data-copied-text="%s">'
        '<span class="account-build__id">%s</span>'
        '<span class="account-build__hint" data-build-hint>%s</span></button>'
        '<span class="visually-hidden" role="status" data-build-status></span></p>' % (
            escape(text), escape(i18n.t(_BUILD_COPIED)), escape(text),
            escape(i18n.t(_BUILD_HINT))))


def _deletion_html(deletion):
    if deletion is None:
        return ""
    owned, shared, has_places = deletion
    return account_delete_page.row_html() + account_delete_page.dialog_html(
        owned, shared, has_places)


def render(identity, ui_theme="auto", frames=(), now=None, deletion=None, password=False,
           address=False):
    """The Account page body for `identity`, listing `frames` (the caller's
    own `FrameSummary` values). `now` (epoch seconds) dates the last-seen
    words. `deletion` (owned names, co-managed names, has places), when
    given, adds the Delete my account row and its confirmation; `password`
    adds the Password row and its sheet; `address` makes the Email row open
    the "Change your email address" sheet."""
    frames = tuple(frames)
    name_row = dialog = ""
    if identity.names is not None:
        name_row = account_name_page.row_html(*identity.names)
        dialog = account_name_page.dialog_html(*identity.names)
    password_row = account_password_page.row_html() if password else ""
    if password:
        dialog += account_password_page.dialog_html()
    if address:
        email_row = account_address_page.row_html(i18n.t(_EMAIL_TEXT), identity.email)
        dialog += account_address_page.dialog_html()
    else:
        email_row = _value_row(_EMAIL_TEXT, identity.email)
    identity_html = (
        name_row
        + email_row
        + password_row
        + _role_row(identity, frames))
    resolved_theme = ui_theme if ui_theme in layout.UI_THEME_CHOICES else "auto"
    preferences_html = (
        _preference_row(
            _LANGUAGE_TEXT, _LANGUAGE_HINT, layout._lang_form_html(prefs.current_lang()))
        + _preference_row(
            _THEME_TEXT, _THEME_HINT, layout._theme_form_html(resolved_theme)))
    about_html = ui_groups.group(
        ui_groups.row(
            i18n.t(_CREDITS_TEXT), detail=i18n.t(_CREDITS_ROW_DETAIL),
            href=CREDITS_ROUTE, extra_class="account-credits"),
        label=i18n.t(_ABOUT_TEXT), label_id="account-about")
    sign_out_html = ui_groups.group(
        '<li class="row row--action row--danger">'
        '<form method="post" action="/logout" class="logout-form account-sign-out">%s'
        '<button type="submit" class="row__main">%s</button></form></li>'
        % (layout.csrf_field(), layout.escape_html(i18n.t(_SIGN_OUT_TEXT))),
        extra_class="account-sign-out-group")
    return (
        layout.page_header(i18n.t(ACCOUNT_TITLE), purpose=i18n.t(ACCOUNT_PURPOSE))
        + _frames_card(frames, time.time() if now is None else now,
                       identity.role == ROLE_ADMIN)
        + ui_groups.group(
            identity_html, label=i18n.t(_IDENTITY_TEXT), label_id="account-identity",
            extra_class="account-identity")
        + ui_groups.group(
            preferences_html, label=i18n.t(_PREFERENCES_TEXT), label_id="account-preferences")
        + about_html
        + sign_out_html
        + _deletion_html(deletion)
        + _build_line_html()
        + dialog)
