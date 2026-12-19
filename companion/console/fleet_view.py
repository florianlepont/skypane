# SPDX-License-Identifier: AGPL-3.0-only
"""The Console Fleet page: the list of frames and the views it opens.

`/fleet` shows the list of frames (live, pending and retired, each a link to
`/fleet?frame=<id>`). A live frame opens one column of sections: State (four
equal tiles), Settings and Access (owner, co-managers, reassign, retire).
Each section reuses the content of the page that used to hold it (Device,
Manage access) with the same forms and POST routes. The connection tile states
the last and the next connection itself; the battery and firmware tiles lead to
two detail pages of the frame, `view=battery` (the level, the trend and the
readings) and `view=versions` (the installed version, the update and every
earlier version). A pending or retired frame opens its own page with only its
useful action and appears nowhere else. The System view holds the platform-wide
information.

On a phone the list and a frame page are separate screens joined by the frame
switch (a chip row); from 1200 px the list is a full-height column beside the
console sidebar and the frame fills the rest. The System view is reached from the
console navigation, not from the list. With no
frame chosen the list shows, and a wide screen shows a neutral "Select a
frame" pane beside it, never a frame's data.

Selection is read from the query only to pick one of the rows the request
scope already lists; a value matching none shows the list, so no request text
reaches a path, a query or a filesystem call.
"""
from urllib.parse import urlencode

from companion import device_scope, frame_health, frame_status, i18n
from companion.pages import co_managers_card, diag_card, fleet_tiles
from companion.ui import console_only
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t
from companion.ui.base import icon_html
from companion.ui.time import refresh_marker_html
from server import history_db

FRAME_QUERY = "frame"
VIEW_QUERY = "view"
VIEW_SYSTEM = "system"
FOCUS_QUERY = "tab"
SECTION_STATE = "state"
SECTION_SETTINGS = "settings"
SECTION_ACCESS = "access"
SECTION_DIAGNOSTICS = "diagnostics"
VIEW_BATTERY = fleet_tiles.VIEW_BATTERY
VIEW_VERSIONS = fleet_tiles.VIEW_VERSIONS
DETAIL_VIEWS = (VIEW_BATTERY, VIEW_VERSIONS)
FRAME_HREF_PREFIX = "/fleet?%s=" % FRAME_QUERY



def page_scripts(system=False):
    """The scripts the embedded blocks need: the settings form's dirty bar, value
    controls and the Diagnostic LED quick switch, plus the Install and Revert
    question dialog and the Profile row's confirmation on a frame's page, or the System
    view's registry table copy, filter and lookup helpers on the System view."""
    from companion.ui import base as ui_base
    base = (
        ui_base.DIRTY_STATE_SCRIPT_SRC, ui_base.FRESHNESS_SCRIPT_SRC,
        ui_base.QUICK_SWITCH_SCRIPT_SRC, ui_base.VALUE_CONTROLS_SCRIPT_SRC)
    if not system:
        return (
            ui_base.UPDATE_QUESTION_SCRIPT_SRC, ui_base.LIST_FILTER_SCRIPT_SRC,
            ui_base.FLEET_ANCHORS_SCRIPT_SRC, ui_base.COPY_BUTTON_SCRIPT_SRC,
            ui_base.CALIBRATION_PHOTO_SCRIPT_SRC, ui_base.PROFILE_CHOICE_SCRIPT_SRC) + base
    return (
        ui_base.COPY_BUTTON_SCRIPT_SRC, ui_base.LIST_FILTER_SCRIPT_SRC,
        ui_base.PANEL_LOOKUP_SCRIPT_SRC) + base


_SYSTEM_HEADING = i18n.msg("admin_fleet.system_heading", "System")
_STATE_HEADING = i18n.msg("admin_fleet.block_state", "State")
_DIAG_HEADING = i18n.msg("diag_admin.heading", "Diagnostics")
_IDENTITY_HEADING = i18n.msg("admin_fleet.block_identity", "Identity")
_SETTINGS_HEADING = i18n.msg("admin_fleet.block_settings", "Settings")
_ACCESS_HEADING = i18n.msg("admin_fleet.block_access", "Access")
_SECTIONS_LABEL = i18n.msg("admin_fleet.tabs_label", "Frame sections")
_BACK_TO_FRAME = i18n.msg("admin_fleet.back_to_frame", "Back to %s")
_BATTERY_HEADING = i18n.msg("health.row_battery", "Battery")
_VERSIONS_HEADING = i18n.msg("update.version_history", "Versions")
_BATTERY_DOWNLOAD = i18n.msg(
    "admin_fleet.battery_history_download", "Download the history")
SYSTEM_HEADING = _SYSTEM_HEADING
SYSTEM_SUB = i18n.msg(
    "admin_fleet.system_sub",
    "The server behind every frame. Visible to administrators.")
_SYSTEM_EMPTY = i18n.msg(
    "admin_fleet.system_unavailable",
    "No system information is available yet.")
_UNKNOWN_FRAME = i18n.msg("admin_fleet.unknown_frame", "That frame was not found.")
_EMPTY_TITLE = i18n.msg("admin_fleet.select_frame", "Select a frame")
_EMPTY_HINT = i18n.msg(
    "admin_fleet.select_frame_hint",
    "Choose a frame in the list to see its status and settings.")

_ID_PREFIX_INLINE = "access-inline"


def wanted_frame(query):
    """The frame id a query names (`frame=`, or an old `access=` link), or ""."""
    return (query.get(FRAME_QUERY) or query.get("access") or [""])[0]


def selection(query, devices):
    """(selected live device or None, is the System view) for a parsed query.
    The System view is chosen only by the exact `view=system`; a frame is
    chosen only when its id is one of `devices`; otherwise none (the list)."""
    if query.get(VIEW_QUERY) == [VIEW_SYSTEM]:
        return None, True
    wanted = wanted_frame(query)
    for device in devices:
        if device.id == wanted:
            return device, False
    return None, False


def detail_view(query):
    """The detail page a query names for a chosen frame (`view=battery` or
    `view=versions`), or ""."""
    wanted = (query.get(VIEW_QUERY) or [""])[0]
    return wanted if wanted in DETAIL_VIEWS else ""


def section_focus(query):
    """The section a phone brings into view on load: only the exact
    `tab=settings` or `tab=access` (an old `access=` link too); "" otherwise."""
    wanted = (query.get(FOCUS_QUERY) or [""])[0]
    if wanted in (SECTION_SETTINGS, SECTION_ACCESS):
        return wanted
    return SECTION_ACCESS if query.get("access") else ""


def _block(heading_msg, items_html, extra_class="", slug="", heading=""):
    """One block of the selected frame as a grouped list: the section label
    above one glass group. `items_html` is a run of `<li>` items (value rows
    and flush or padded content items)."""
    if not items_html:
        return ""
    from companion.ui import groups as ui_groups
    return ui_groups.group(
        items_html, label=heading or i18n.t(heading_msg), label_id="fleet-block-" + slug,
        extra_class="fleet-block" + extra_class,
        attrs='id="%s%s"' % (fleet_tiles.SECTION_ID_PREFIX, slug)).replace(
            '<ul class="group">', '<ul class="group fleet-group">', 1)


def _tiles_block(heading_msg, content_html, extra_class, slug):
    """One labelled block whose content is its own run of tiles (the Settings
    form), with no glass group around it."""
    from companion.ui import groups as ui_groups
    return '<section class="group-block fleet-block%s" id="%s%s" aria-labelledby="%s">%s%s</section>' % (
        extra_class, fleet_tiles.SECTION_ID_PREFIX, slug, "fleet-block-" + slug,
        ui_groups.section_label(i18n.t(heading_msg), "fleet-block-" + slug), content_html)


def settings_section_html(content_html):
    """A Settings section holding `content_html` (a run of tile lists), for a pending
    frame's page."""
    return _tiles_block(_SETTINGS_HEADING, content_html, " fleet-block--settings", SECTION_SETTINGS)


def _item(content_html, flush=False):
    """Free content (forms, the battery row, version cards) as one item of a
    block's group; the hairline above it is drawn by the group."""
    if not content_html:
        return ""
    return '<li class="fleet-group__item%s">%s</li>' % (
        " fleet-group__item--flush" if flush else "", content_html)


def _access_html(device, access_views, row, view):
    """The Access rows and the dialogs they open: the owner row carries the
    Reassign control and the Add co-manager row opens its own dialog."""
    from companion.pages import fleet_page
    access = dict(access_views).get(device.id)
    if access is None:
        return "", ""
    rows = co_managers_card.access_rows_html(
        access, device.id, co_managers_card.RETURN_FLEET, _ID_PREFIX_INLINE,
        owner_action_html=fleet_page.reassign_action_html(row) if row else "",
        add_as_dialog=True, compact=True)
    dismiss = "%s%s&%s=%s" % (FRAME_HREF_PREFIX, device.id, FOCUS_QUERY, SECTION_ACCESS)
    dialogs = co_managers_card.add_dialog_html(
        access, device.id, co_managers_card.RETURN_FLEET, dismiss)
    dialogs += co_managers_card.remove_dialogs_html(
        access, device.id, co_managers_card.RETURN_FLEET, dismiss)
    if row:
        dialogs += fleet_page.reassign_dialog_html(row, view)
    return rows, dialogs


def _access_block(device, access_views, view):
    """The Access section: the owner (with Reassign) and the co-managers."""
    row = next((r for r in view.rows if r.frame_id == device.id), None)
    rows, dialogs = _access_html(device, access_views, row, view)
    return _block(_ACCESS_HEADING, rows, " fleet-block--access", "access") + dialogs


def _wifi_row_html(ctx, device, view, contacted=True):
    """The Change Wi-Fi row that ends the Settings section: a list of its own, since it
    posts its own form and cannot sit inside the settings form. Left out while the frame
    never `contacted` the server: it has no network to change yet."""
    from companion import firmware_frames, wifi_change
    from companion.pages import fleet_options, wifi_change_card
    row = next((r for r in view.rows if r.frame_id == device.id), None)
    if row is None or not contacted:
        return ""
    wifi = wifi_change.view_for(ctx, device, firmware_frames.frame_update_for(ctx, device))
    item = wifi_change_card.console_row_html(wifi, fleet_options.display_name(row))
    return '<ul class="fleet-wifi-list">%s</ul>' % item if item else ""


def _settings_block(ctx, device, view, settings_html, contacted):
    """The Settings section: the Profile row first (its own form), the settings form, then
    the Change Wi-Fi row. The Profile row's dialogs come from `_profile_dialogs`."""
    from companion.pages import frame_profile_row
    from companion.ui import components as ui_components
    row = next((r for r in view.rows if r.frame_id == device.id), None)
    profile_html = frame_profile_row.row_html(row, ui_components.csrf_field()) if row else ""
    return _tiles_block(
        _SETTINGS_HEADING,
        profile_html + settings_html + _wifi_row_html(ctx, device, view, contacted),
        " fleet-block--settings", SECTION_SETTINGS)


def _profile_dialogs(device, view):
    """The Profile row's confirmation dialogs. They close the list of sections: the page's
    entrance staggers the first six children of that list (`:nth-child`), so a dialog between
    two sections would push a later section out of the entrance."""
    from companion.pages import frame_profile_row
    from companion.ui import components as ui_components
    row = next((r for r in view.rows if r.frame_id == device.id), None)
    return frame_profile_row.dialogs_html(row, ui_components.csrf_field()) if row else ""


def _options_block(ctx, device, view, contacted=True):
    """The Tools section: calibrate the screen, print the label, reset the settings,
    unpair, delete the history, factory reset, each but the label with its dialog."""
    from companion.pages import fleet_options, frame_calibration
    from companion.ui import components as ui_components
    row = next((r for r in view.rows if r.frame_id == device.id), None)
    if row is None:
        return ""
    name = fleet_options.display_name(row)
    csrf = ui_components.csrf_field()
    mode = frame_calibration.mode_of(row)
    return _block(
        fleet_options.HEADING,
        frame_calibration.row_html(device, name, mode)
        + fleet_options.rows_html(row, csrf, contacted),
        " fleet-block--options", "options"
    ) + frame_calibration.dialog_html(
        device, name, csrf, view.calibration, mode) + fleet_options.dialogs_html(
        row, csrf, contacted)


def _ids_block(device, view):
    """The Identity section near the end of the page: the three numbers that name the
    frame, each copied by a click on its value."""
    from companion.pages import fleet_frames_list
    row = next((r for r in view.rows if r.frame_id == device.id), None)
    if row is None:
        return ""
    return _block(
        _IDENTITY_HEADING, fleet_frames_list.ids_rows_html(row), " fleet-block--ids", "ids")


def _diag_block(ctx, device, period):
    """The Diagnostics section, last on the page: its heading line ends with the period
    choice, a muted caption may follow, then the count rows and the last-report rows. Left
    out (empty) for a plain user."""
    from companion.console import routes as console_routes
    from companion.ui import groups as ui_groups
    caption, items = diag_card.frame_parts(device.state_dir, ctx.now, period)
    if not items:
        return ""
    label_id = "fleet-block-" + SECTION_DIAGNOSTICS
    # The choice follows the heading in the markup; the stylesheet puts it at the right end of
    # the heading's line.
    head = ui_groups.section_label(i18n.t(_DIAG_HEADING), label_id) + diag_card.period_select_html(
        period, console_routes.FLEET_ROUTE, ((FRAME_QUERY, device.id),))
    return (
        '<section class="group-block fleet-block fleet-block--diag" aria-labelledby="%s" id="%s%s">'
        '%s%s<ul class="group fleet-group">%s</ul></section>') % (
            label_id, fleet_tiles.SECTION_ID_PREFIX, SECTION_DIAGNOSTICS, head, caption, items)


def _with_list_verdict(tiles, view, device):
    """The connection tile in the colour and word the list gives the same frame: a frame
    the list calls "No contact" is an error here too, never the milder late warning, and
    never a red dot beside "Checking in normally"."""
    row = next((r for r in view.rows if r.frame_id == device.id), None)
    if tiles is None or row is None or not getattr(row, "offline", False):
        return tiles
    if tiles.connection.state not in ("ok", "warn"):
        return tiles
    return tiles._replace(connection=tiles.connection._replace(
        state="error", verdict=i18n.t(frame_status.WORD_NO_CONTACT)))


def frame_html(ctx, device, view, header_html="", focus="", period=None):
    """The selected frame's header and sections. `ctx` is the page context
    built for `device`, whose state directory the History reads must be scoped
    to; `view` is the page's `FleetView`. `focus` names the section a phone
    brings into view (Settings or Access), "" for the top. `period` is the
    Diagnostics period as the query gave it, checked against the known ones."""
    from companion.pages import config_page, health_page, update_page
    with history_db.connection_scope(device.state_dir):
        tiles = health_page.frame_tiles(ctx)
        tiles = _with_list_verdict(tiles, view, device)
        firmware = update_page.firmware_summary(
            ctx, device.hardware_type, device=device)
        settings_html = config_page.render(
            ctx, scope=config_page.SCOPE_DEVICE, embedded=True)
        # A frame that never checked in nor reported a version has no network to change and no
        # history to delete.
        contacted = tiles is not None or bool(firmware.version)
        # Support information (Identity, Diagnostics) comes last, in the markup too, so the
        # keyboard order is the order on screen.
        blocks = (
            fleet_tiles.tiles_section_html(device.id, tiles, firmware)
            + _settings_block(ctx, device, view, settings_html, contacted)
            + _access_block(device, view.access, view)
            + _options_block(ctx, device, view, contacted)
            + _ids_block(device, view)
            + _diag_block(ctx, device, frame_health.parse_period(period))
            + _profile_dialogs(device, view))
    return (
        '<div class="fleet-frame">' + header_html
        + '<div class="fleet-blocks"%s>%s</div></div>' % (
            ' data-fleet-focus="%s"' % focus if focus else "", blocks)
        + config_page.docked_dirty_bar_html())


def detail_head_html(device, name):
    """The head of a detail page: the link back to the frame's page and the
    page's one `<h1>`."""
    from companion.ui import base as ui_base
    return (
        '<a class="fleet-back" href="%s%s" data-compact-label="%s">%s<span>%s</span></a>' % (
            FRAME_HREF_PREFIX, _esc(device.id), _esc(name),
            ui_base.icon_html("icon-chevron-left", 20), _esc(i18n.t(_BACK_TO_FRAME) % name)))


def battery_html(ctx, device):
    """The Battery page of a frame: its level, the trend chart and the readings
    in one card whose header names it (the empty state when the frame never
    checked in). The page's `<h1>` already names it, so no section label
    repeats the word above the card."""
    from companion import health_rows
    from companion.pages import health_page
    with history_db.connection_scope(device.state_dir):
        parts = health_page.battery_view(ctx)
    if parts.empty_html:
        blocks = _block(
            _BATTERY_HEADING, _item(parts.empty_html, True), "", "battery")
    else:
        card = _item(health_rows.card_html(parts.row_html), True)
        blocks = (
            '<section class="group-block fleet-block" id="%sbattery" aria-label="%s">'
            '<div class="fleet-cards"><ul class="group fleet-group">%s</ul></div></section>' % (
                fleet_tiles.SECTION_ID_PREFIX, _t(_BATTERY_HEADING), card))
    return '<div class="fleet-blocks fleet-blocks--detail">%s</div>%s' % (
        blocks, _battery_download_html(device))


def _battery_download_href(device):
    """The address that downloads this frame's battery history; empty for a principal who
    may not read the history of the platform (the route is for administrators)."""
    # Imported here: these modules import this one through the page chain.
    from companion import user_view
    from companion.console import export as console_export
    if not user_view.platform_visible():
        return ""
    return "%s?%s" % (
        console_export.BATTERY_HISTORY_EXPORT_ROUTE, urlencode({"frame": device.id}))


def _battery_download_html(device):
    """The link under the Battery card that downloads this frame's battery history."""
    href = _battery_download_href(device)
    if not href:
        return ""
    return '<p class="fleet-system-footer"><a class="text-link" href="%s">%s</a></p>' % (
        _esc(href), _t(_BATTERY_DOWNLOAD))


def _battery_download_action_html(device):
    """The same download as a secondary button at the end of the Battery page's head, drawn
    from 960px in place of the link under the card (which the Console does not draw)."""
    href = _battery_download_href(device)
    if not href:
        return ""
    return console_only.wrap_html(
        "div", "fleet-head__action",
        '<a class="btn btn--secondary" href="%s">%s<span>%s</span></a>' % (
            _esc(href), icon_html("icon-upload", 16, "fleet-head__download-icon"),
            _t(_BATTERY_DOWNLOAD)))


def versions_html(ctx, device):
    """The Versions page of a frame: the installed version and whether an
    update is available (with its install action), what this frame reports
    (version, last installation, attempts), its Install automatically
    switch, then every release with its
    Install or Revert action; an administrator ends on the link to the fleet
    release policy."""
    from companion import firmware_frames, user_view
    from companion.pages import release_policy_card, update_page, update_settings_page
    with history_db.connection_scope(device.state_dir):
        device_html, releases_html, _summary = update_page.render_parts(
            ctx, device.hardware_type, device=device, console_state=True)
        facts = firmware_frames.frame_update_for(ctx, device)
        facts_html = release_policy_card.frame_facts_html(facts)
    mode_html = update_settings_page.mode_group_html(
        facts, update_settings_page.frame_path(device.id, update_settings_page.MODE_ROUTE),
        view=update_settings_page.VIEW_VERSIONS)
    link_html = (
        release_policy_card.fleet_link_html(device.hardware_type)
        if user_view.platform_visible() else "")
    return '<div class="fleet-versions">%s%s%s%s%s</div>' % (
        device_html, facts_html, mode_html, releases_html, link_html)


_SEVERITY_RANK = {"ok": 0, "warn": 1, "error": 2}


def fleet_severity(root, scoped=None, scoped_severity=None):
    """The Fleet navigation dot of an administrator: the worst state across
    every frame that has checked in and the platform. A frame that never
    checked in has nothing to warn about yet. `scoped_severity` is the
    already-computed severity of the frame `scoped` in view, so that frame's
    state is not read twice. "ok" when nothing can be read."""
    from companion import health_signals, page_context
    now = history_db.utc_now_iso()
    worst = "ok"
    for device in device_scope.load_devices(root):
        if device_scope.device_status(device, device_scope.now_epoch()) == (
                device_scope.STATUS_NEVER_SEEN):
            continue
        if scoped is not None and device.id == scoped.id:
            severity = scoped_severity
        else:
            signals = health_signals.safe_health_signals(
                device.state_dir, now, root, page_context.device_curve(device))
            severity = signals["severity"] if signals else "ok"
        if _SEVERITY_RANK[severity] > _SEVERITY_RANK[worst]:
            worst = severity
    return worst


def system_html(ctx):
    """The System view for `ctx` (the live frame's context)."""
    from companion.pages import health_page
    with history_db.connection_scope(ctx.state_dir):
        body = health_page.system_html(ctx)
    from companion.pages import components_console, components_page
    blocks = body or _block(
        _SYSTEM_HEADING, _item('<p class="text-label">%s</p>' % _t(_SYSTEM_EMPTY)),
        " fleet-block--wide", "system")
    return console_only.back_link_html() + (
        '<div class="fleet-blocks fleet-blocks--system">%s</div>'
        '<p class="fleet-system-footer"><a class="text-link" href="%s">%s</a>%s</p>'
    ) % (blocks, components_page.COMPONENTS_ROUTE, _t(components_page.LINK_TEXT),
         console_only.wrap_html(
             "span", "fleet-system-footer__console",
             '<a class="text-link" href="%s">%s</a>' % (
                 components_console.COMPONENTS_CONSOLE_ROUTE, _t(components_console.LINK_TEXT))))


def _unknown_frame_notice(query, found):
    """A docked warning when the address names a frame that does not exist;
    nothing otherwise. The list shows in its place."""
    wanted = wanted_frame(query)
    if not wanted or found:
        return ""
    from companion.ui import components as ui_components
    return ui_components.anomaly_banner(i18n.t(_UNKNOWN_FRAME), "warn")


def _split(mode, list_html, main_html):
    """The list and the main column side by side (from 1200 px; a phone shows
    one of them, by `mode`)."""
    return (
        '<div class="fleet-split" data-fleet-mode="%s"><div class="fleet-split__list">%s'
        '</div><div class="fleet-split__main">%s</div></div>') % (mode, list_html, main_html)


def page_html(h, query, view):
    """The selected view. Sets the request scope to the selected live frame
    (the embedded forms post to its own /devices/<id> routes), or to the
    first one when the list is shown (the page navigation needs a scope; no
    frame data is rendered then)."""
    from companion.pages import fleet_frames_list as frames_list
    root = h.args.state_dir
    principal = h._safe_principal()
    devices = device_scope.load_devices_for(root, principal)
    selected, is_system = selection(query, devices)
    row = frames_list.find_row(view, wanted_frame(query))
    if is_system:
        row = None
    scope_device = selected or (devices[0] if devices else None)
    device_scope.set_request_scope(
        scope_device, devices, getattr(principal, "user_id", None), root)
    # The hidden refresh marker keeps the page on freshness.js's 30 s loop, which swaps the
    # State section, the battery summary and the System cards in place.
    marker = '<div hidden>%s</div>' % refresh_marker_html(history_db.utc_now_iso())
    notice = marker + _unknown_frame_notice(query, selected or row)
    if is_system:
        return marker + system_html(h.page_context(device_scope.default_device(root)))
    if selected is not None:
        live = frames_list.find_row(view, selected.id)
        detail = detail_view(query)
        if detail:
            return notice + _split(
                "detail", "", _detail_html(h, selected, live, detail, frames_list))
        return notice + _split(
            "frame", frames_list.list_panel_html(view, selected.id),
            console_only.back_link_html() + frames_list.switch_html(view, selected.id) + frame_html(
                h.page_context(selected), selected, view,
                frames_list.head_html(live, view) if live else frames_list.plain_head_html(selected),
                section_focus(query), (query.get(diag_card.PERIOD_QUERY) or [None])[0]))
    if row is not None:
        return notice + _split(
            "other", frames_list.list_panel_html(view, row.frame_id),
            console_only.back_link_html() + frames_list.switch_html(view)
            + frames_list.other_page_html(row, view))
    return notice + _split(
        "list", frames_list.list_panel_html(view, landing=True),
        empty_detail_html())


def _detail_html(h, device, row, detail, frames_list):
    """The Battery or Versions page of a frame: the way back to the frame, the
    page's `<h1>` and its content. The list column is not part of it."""
    from companion.pages import fleet_page
    name = fleet_page.display_name(row) if row else device.name
    ctx = h.page_context(device)
    action = ""
    if detail == VIEW_BATTERY:
        title, body = _t(_BATTERY_HEADING), battery_html(ctx, device)
        action = _battery_download_action_html(device)
    else:
        title, body = _t(_VERSIONS_HEADING), versions_html(ctx, device)
    return detail_head_html(device, name) + frames_list.title_head_html(
        title, action_html=action) + body


def empty_detail_html():
    """The neutral pane a wide screen shows beside the list while no frame is
    chosen: an icon, a short heading and one muted line, no frame data. A phone
    hides it (the list mode shows the list only). On a wide screen this heading is
    the page's `<h1>`; the list's title is then an `<h2>`."""
    return (
        '<div class="fleet-empty"><div class="empty-state__halo fleet-empty__halo">%s</div>'
        '<h1 class="fleet-empty__title">%s</h1><p class="fleet-empty__hint">%s</p></div>') % (
            icon_html("icon-device", 28), _t(_EMPTY_TITLE), _t(_EMPTY_HINT))


def query_flash_html(h, query):
    """The toast of a `?flash=` result for the selected frame (the settings
    save and update install redirect here with one) or for the System view
    (a resolved airline prefix), or None. The text is resolved with the
    selected frame's own context, the first frame's for the System view."""
    from companion import flash
    devices = device_scope.load_devices_for(h.args.state_dir, h._safe_principal())
    selected, is_system = selection(query, devices)
    if not query.get("flash"):
        return None
    if is_system:
        selected = device_scope.default_device(h.args.state_dir)
    if selected is None:
        return None
    ctx = h.page_context(selected)
    return flash.flash_toast_html(ctx.flash_key, ctx.flash, h.path)
