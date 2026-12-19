# SPDX-License-Identifier: AGPL-3.0-only
"""companion/ui/nav.py: the two navigation renderers (desktop sidebar, sub-960px
bottom tab bar and its hamburger preferences panel) plus the language/theme
switch forms and sign-out control they share, and the freshness-swap
registry (`REFRESH_*` constants, `REFRESH_SWAP_SELECTORS_BY_PAGE`) that
companion/static/freshness.js mirrors. Depends on companion.ui.base for the
route/label tables, icon lookup and escaping, plus companion.i18n/
companion.prefs and companion.auth's theme-cookie name; no import from
ui_components or ui_shell.
"""
from typing import NamedTuple
from urllib.parse import parse_qs

import companion.console.routes as console_routes
import companion.device_scope as device_scope
import companion.i18n as i18n
import companion.prefs as prefs
from companion.ui import segmented as ui_segmented
from companion.ui.components import csrf_field, link_card_html
from companion.auth import UI_THEME_COOKIE_NAME
from companion.ui.base import (
    AIRLINES_ROUTE,
    DETECTION_ROUTE,
    DISPLAY_ROUTE,
    FLIGHTS_ROUTE,
    HEALTH_ALERT_SUFFIX_TEXT,
    HEALTH_ANOMALY_CLASS,
    HEALTH_SOURCE_FAULT_CLASS,
    HOME_ROUTE,
    NAV_ICON_IDS,
    NAV_NOTIFICATION_CLASS,
    NAV_TABS,
    UI_THEME_CHOICES,
    _DEFAULT_STATUS_DOT_CLASS,
    _STATUS_DOT_CLASSES,
    escape_html,
    icon_html,
    nav_slug,
)

# Hoisted from what used to be inline i18n.t() literals below, so every
# string this module passes to i18n.t()/i18n.t_lang() is a module-level
# Message.
_PRIMARY_NAVIGATION_TEXT = i18n.msg("nav.primary_navigation", "Primary navigation")
_THEME_TEXT = i18n.msg("nav.theme", "Theme")
_LANGUAGE_TEXT = i18n.msg("nav.language", "Language")
_SIGN_OUT_TEXT = i18n.msg("common.sign_out", "Sign out")

# The one destination a plain user can reach. The nav a user sees is built
# from this table instead of NAV_TABS, so a link exists only for a route
# that role can open.
ACCOUNT_ROUTE = "/account"
ACCOUNT_NAV_SLUG = nav_slug(ACCOUNT_ROUTE)
USER_NAV = (
    (ACCOUNT_ROUTE, i18n.msg("account.account", "Account")),
)

USER_ROLE = "user"

# The personal space's frame pages, in order: the sidebar and the phone bar
# both list them from this one table, so the two can never disagree. Health
# and Device are Console pages and never appear here.
_PERSONAL_PAGES = (
    HOME_ROUTE, FLIGHTS_ROUTE, AIRLINES_ROUTE, DISPLAY_ROUTE, DETECTION_ROUTE)


def is_user_principal():
    """True when the request's principal is a plain user (role "user")."""
    principal = prefs.current_principal()
    return principal is not None and principal[1] == USER_ROLE


ADMIN_ROLE = "admin"


def is_admin_principal():
    """True when the request's principal is an administrator."""
    principal = prefs.current_principal()
    return principal is not None and principal[1] == ADMIN_ROLE


# The two spaces an administrator moves between. The space follows the page
# being rendered (its nav slug), never anything the request carries.
CONSOLE_SPACE = "console"
PERSONAL_SPACE = "personal"

_AIRLINES_BAR_LABEL = i18n.msg("nav.airlines_short", "Editor")
_USERS_BAR_LABEL = i18n.msg("nav.users_short", "Users")
_CONSOLE_BAR_LABELS = {
    "editor": _AIRLINES_BAR_LABEL, "users": _USERS_BAR_LABEL}
_CONSOLE_BAR_KEYS = ("fleet", "users", "editor", "system")
_PERSONAL_SHORTCUT_LABEL = i18n.msg("nav.my_frames", "My frames")
_CONSOLE_LABEL = i18n.msg("nav.console", "Console")
# The landmark name of the single link that leads into the Console.
_CONSOLE_LINK_NAV_LABEL = i18n.msg("nav.console_link", "Console navigation")
# The Console sidebar's way back to the administrator's own frames.
_BACK_TO_PERSONAL_LABEL = i18n.msg("nav.back_to_my_frames", "My frames")
_BACK_TO_PERSONAL_ICON_ID = "icon-chevron-left"
# Marks the link as a way out of the space, like the Console link: its destination is
# resolved by the server (the administrator's own frame), not scoped to the frame in view.
_BACK_TO_PERSONAL_CLASS = "sidebar-link--to-personal"
_CONSOLE_SUBTITLE = i18n.msg("nav.console_subtitle", "Fleet, users, audit")
_SWITCH_TO_PERSONAL_TEXT = i18n.msg(
    "nav.switch_to_personal", "Switch to your own frame pages")
_SWITCH_TO_CONSOLE_TEXT = i18n.msg(
    "nav.switch_to_console", "Switch to the administration console")
_ACCOUNT_ICON_ID = "icon-person"
_CONSOLE_ICON_IDS = {
    "fleet": "icon-device",
    "users": "icon-corroboration",
    "feedback": "icon-message",
    "audit": "icon-nav-history",
    "releases": "icon-nav-update",
    "release_policy": "icon-nav-update",
    "editor": "icon-nav-airlines",
    "system": "icon-nav-health",
}
# Releases has no navigation entry: its content lives in the Fleet view, so
# its page marks Fleet as current. So does the device settings form, redrawn
# in place when a save is refused.
_FLEET_FOLDED_SLUGS = frozenset(("device", "update"))
_FLEET_SLUG = nav_slug(console_routes.FLEET_ROUTE)
# The Console components page is reached from the System view: it marks System.
_SYSTEM_FOLDED_SLUGS = frozenset((nav_slug(console_routes.COMPONENTS_CONSOLE_ROUTE),))
_CONSOLE_SLUGS = _FLEET_FOLDED_SLUGS | _SYSTEM_FOLDED_SLUGS | frozenset(
    nav_slug(path) for _key, path, _label in console_routes.CONSOLE_NAV_ENTRIES)


class _Entry(NamedTuple):
    """One navigation destination: a final href, a label Message (or text),
    the slug that marks it current, an icon id and its current state."""
    href: str
    label: object
    slug: str
    icon: str
    is_active: bool


def current_space(active):
    """The space the page `active` belongs to, or None for a plain user.
    Console pages are the administration routes, Health, Device and the
    airline editor included; every other page is the personal space.
    """
    if is_user_principal():
        return None
    if active in _CONSOLE_SLUGS:
        return CONSOLE_SPACE
    # An administrator with no frame in scope has no personal destinations: a
    # page outside both spaces (the not-found page of an unknown address) is
    # then shown in the Console, the only space with pages to go to.
    if (active != ACCOUNT_NAV_SLUG and is_admin_principal()
            and not _personal_routes(_PERSONAL_PAGES)):
        return CONSOLE_SPACE
    return PERSONAL_SPACE


def _frame_entry(route, active):
    labels = dict(NAV_TABS)
    slug = nav_slug(route)
    return _Entry(
        device_scope.scoped(route), labels[route], slug,
        NAV_ICON_IDS.get(slug, ""), slug == active)


def _account_entry(active):
    return _Entry(
        device_scope.scoped(ACCOUNT_ROUTE), USER_NAV[0][1], ACCOUNT_NAV_SLUG,
        _ACCOUNT_ICON_ID, ACCOUNT_NAV_SLUG == active)


def _on_system_view():
    """True when this request is the Fleet page's System view (`view=system`
    exactly); that view marks the System entry, not Fleet, as current."""
    values = parse_qs(prefs.current_request_query()).get(console_routes.SYSTEM_VIEW_QUERY)
    return values == [console_routes.SYSTEM_VIEW_VALUE]


def _console_entries(active):
    """The Console destinations whose GET page exists, by key."""
    entries = {}
    for key, path, label in console_routes.available_nav_entries():
        slug = nav_slug(path)
        href = path
        if key == "system":
            is_active = active in _SYSTEM_FOLDED_SLUGS or (
                active == _FLEET_SLUG and _on_system_view())
        elif key == "fleet":
            is_active = active in _FLEET_FOLDED_SLUGS or (
                slug == active and not _on_system_view())
        else:
            is_active = slug == active
        # One full name per page (its title); the sidebar and the tab bar name
        # the editor with the same single word, so it never wraps.
        entries[key] = _Entry(
            href, _CONSOLE_BAR_LABELS.get(key, label) if key == "editor" else label, slug,
            _CONSOLE_ICON_IDS.get(key, ""), is_active)
    return entries


def _switch_target(space):
    """(href, label, aria-label) of the link leading out of `space`, or None
    when the destination page does not exist."""
    if space == CONSOLE_SPACE:
        return (HOME_ROUTE, _PERSONAL_SHORTCUT_LABEL, _SWITCH_TO_PERSONAL_TEXT)
    if console_routes.available_nav_entries():
        return (console_routes.ADMIN_TAB_ROUTE, _CONSOLE_LABEL, _SWITCH_TO_CONSOLE_TEXT)
    return None


def console_link_html(active=None):
    """The administrator's way into the Console: one plain GET link to the
    Console home, shown in the personal sidebar's bottom group right above
    Account. "" for every other caller and when the Console has no page to go
    to. The way back is the Console sidebar's own "My frames" entry."""
    if not is_admin_principal() or not console_routes.available_nav_entries():
        return ""
    return (
        '<nav class="console-link" aria-label="%s">'
        '<a class="sidebar-link sidebar-link--to-console" href="%s">%s%s</a></nav>') % (
        escape_html(i18n.t(_CONSOLE_LINK_NAV_LABEL)),
        escape_html(console_routes.ADMIN_TAB_ROUTE),
        icon_html("icon-shield", extra_class="sidebar-link__icon"),
        escape_html(i18n.t(_CONSOLE_LABEL)))


def _switch_row_html(space):
    """The More panel's space switch row for an administrator: a plain GET
    link to the other space, with that space's glyph and name. "" for
    everyone else and when the destination page does not exist."""
    target = _switch_target(space) if is_admin_principal() else None
    if target is None:
        return ""
    href, label, aria = target
    to_console = space != CONSOLE_SPACE
    return link_card_html(
        href, "icon-shield" if to_console else "icon-device", i18n.t(label),
        i18n.t(_CONSOLE_SUBTITLE) if to_console else "", i18n.t(aria),
        "tab-bar__space-link")


def ui_theme_from_cookie(cookies):
    """Return the UI theme named by `cookies`, or "auto" when the cookie is
    missing or holds a value outside UI_THEME_CHOICES.

    Membership test before use: a client-controlled cookie value is never
    trusted as-is.
    """
    if not isinstance(cookies, dict):
        return "auto"
    value = cookies.get(UI_THEME_COOKIE_NAME)
    return value if value in UI_THEME_CHOICES else "auto"


# The navigation renderers, sidebar_nav() and _tab_bar_html(), are fed by
# the same per-space entry lists, so the two can never disagree about which
# destinations a space holds. A horizontally-scrollable nav strip used to
# render here; real-device testing found it hid most tabs behind an
# undiscoverable swipe, so it was replaced rather than repaired.


def _health_alert_markup(severity):
    """The Health nav-tab notification dot plus its visually-hidden
    screen-reader suffix, built once so every nav renderer shares one
    markup source. `severity` is "warn" or "error"; the dot class comes
    from the same `_STATUS_DOT_CLASSES` dict status_dot() uses.

    Appends a visually-hidden text suffix rather than an `aria-label`:
    an `aria-label` would replace the link's accessible name, dropping
    the word "Health". The absence of this markup is the all-clear
    signal: nothing renders when everything is fine.
    """
    dot_class = _STATUS_DOT_CLASSES.get(severity, _DEFAULT_STATUS_DOT_CLASS)
    return (
        '<span class="dot %s %s"></span>'
        '<span class="visually-hidden">%s</span>'
    ) % (dot_class, NAV_NOTIFICATION_CLASS, escape_html(i18n.t(HEALTH_ALERT_SUFFIX_TEXT)))


def _user_can_open(route):
    """True when a GET route for `route` exists and a plain user may open
    it, so a link is emitted only for a page that is reachable."""
    from companion import access, routes
    found = routes.match("GET", route, "")
    if found is None:
        return False
    return access.RANK[found[0].access.min_role] <= access.RANK[access.USER]


def _personal_routes(pages):
    """Each of `pages` a user may open, in order. A signed-in principal sees
    them only while the request scope holds at least one frame; a render
    with no principal is a bare shell and lists them unscoped. A frame that
    shows photos keeps Home alone."""
    if prefs.current_principal() is not None and not device_scope.current_devices():
        return []
    # A frame that shows photos has no plane pages to go to: Home only.
    if device_scope.photo_mode(device_scope.current_device()):
        pages = tuple(route for route in pages if route == HOME_ROUTE)
    return [route for route in pages if _user_can_open(route)]


def space_destinations(active):
    """The routes the space of page `active` offers, whoever the viewer is:
    the personal pages (when the scope holds a frame) or the Console pages,
    then Account. Empty without a signed-in principal."""
    if prefs.current_principal() is None:
        return []
    if current_space(active) == CONSOLE_SPACE:
        routes = [path.partition("?")[0] for _key, path, _label in console_routes.available_nav_entries()]
    else:
        routes = _personal_routes(_PERSONAL_PAGES)
    return routes + [ACCOUNT_ROUTE]


def user_brand_href():
    """Where a user's wordmark leads: the request-scope frame's Home when
    the user can open it, else Account."""
    if _personal_routes((HOME_ROUTE,)):
        return device_scope.scoped(HOME_ROUTE)
    return ACCOUNT_ROUTE


def _sidebar_link_html(entry, alert_html="", extra_class=""):
    css_class = (
        "sidebar-link sidebar-link--active" if entry.is_active else "sidebar-link")
    if extra_class:
        css_class += " " + extra_class
    aria_current = ' aria-current="page"' if entry.is_active else ""
    return '<a class="%s" href="%s"%s>%s%s%s</a>' % (
        css_class, escape_html(entry.href), aria_current,
        icon_html(entry.icon, extra_class="sidebar-link__icon"),
        escape_html(i18n.t(entry.label)), alert_html)


def _nav_landmark_html(parts):
    # "Primary navigation" is the one nav landmark exposed to the
    # accessibility tree at any given viewport width (see this module's own
    # comment above _mobile_nav_html()).
    return '<nav class="sidebar-nav" aria-label="%s">%s</nav>' % (
        escape_html(i18n.t(_PRIMARY_NAVIGATION_TEXT)), "".join(parts))


def _group_html(links, label_html="", extra_class=""):
    """A bordered sidebar group: an optional small label above its links."""
    label = (
        '<span class="nav-group__label text-label">%s</span>' % label_html
        if label_html else "")
    return '<div class="nav-group%s">%s%s</div>' % (extra_class, label, "".join(links))


def _health_dot(health_alert):
    """The Health severity dot markup, or "" unless the frame is warn or error."""
    return _health_alert_markup(health_alert) if health_alert in ("warn", "error") else ""


_FEEDBACK_SLUG = nav_slug(console_routes.FEEDBACK_ROUTE)


def _unread_hidden_html():
    """", 3 unread" in visually-hidden text while feedback is unread, else ""."""
    count = prefs.current_unread_feedback()
    if not count:
        return ""
    return '<span class="visually-hidden">%s</span>' % escape_html(
        i18n.t(console_routes.FEEDBACK_UNREAD_HIDDEN) % count)


def _unread_count_html(css_class):
    """The plain unread numeral at the end of the Feedback entry (decorative: the
    hidden text says it), or "" with nothing unread."""
    count = prefs.current_unread_feedback()
    if not count:
        return ""
    return '<span class="%s" aria-hidden="true">%d</span>%s' % (
        css_class, count, _unread_hidden_html())


def _unread_dot_html():
    """The More cell's Unread dot and the hidden end of its name while feedback is
    unread, else ""."""
    if not prefs.current_unread_feedback():
        return ""
    return '<span class="dot %s nav-notification--unread" aria-hidden="true"></span>%s' % (
        NAV_NOTIFICATION_CLASS, _unread_hidden_html())


def _console_sidebar_parts(active, health_alert):
    entries = _console_entries(active)
    eyebrow = escape_html(i18n.t(console_routes.ADMINISTRATION_LABEL))

    def alert(key):
        if key == "fleet":
            return _health_dot(health_alert)
        if key == "feedback":
            return _unread_count_html("sidebar-link__count")
        return ""

    def links(*keys):
        return [_sidebar_link_html(entries[key], alert(key)) for key in keys if key in entries]

    parts = [_group_html(links("fleet", "users", "feedback"), eyebrow, " nav-group--console")]
    parts.append(_group_html(links("editor", "audit", "release_policy", "system")))
    # The bottom group: the way back to the personal space, then Account. It replaces the
    # Console link, which the Console sidebar does not render.
    back = _Entry(
        HOME_ROUTE, _BACK_TO_PERSONAL_LABEL, "", _BACK_TO_PERSONAL_ICON_ID, False)
    parts.append(_group_html([
        _sidebar_link_html(back, extra_class=_BACK_TO_PERSONAL_CLASS),
        _sidebar_link_html(_account_entry(active))]))
    return parts


def _personal_sidebar_parts(active, console_link=True):
    """The personal sidebar: the reachable frame pages, then the bottom group,
    which holds an administrator's Console link right above Account. No Health
    dot. `console_link` is false where the link would be a second, ambiguous
    way out (consulting another owner's frame)."""
    links = [
        _sidebar_link_html(_frame_entry(route, active))
        for route in _personal_routes(_PERSONAL_PAGES)]
    bottom = [console_link_html() if console_link else "",
              _sidebar_link_html(_account_entry(active))]
    return links + [_group_html([part for part in bottom if part])]


# The desktop sidebar's refresh counter: freshness.js reveals it on the
# pages it refreshes and writes its age every second. "#" stands for the
# age ("12 s"), which the script renders bold.
REFRESH_COUNTER_AGO_TEXT = i18n.msg("common.refreshed_ago", "Updated # ago")
REFRESH_COUNTER_ATTR = "data-refresh-counter"
# On <body>, beside freshness.js's other wordings, so the sidebar itself
# carries no text the script has not written.
REFRESH_COUNTER_AGO_ATTR = "data-refresh-ago-text"


def refresh_counter_html():
    """The hidden refresh counter: a ring that fills until the next check and
    its one line of text, empty until freshness.js writes it from <body>'s
    wordings (REFRESH_COUNTER_AGO_ATTR, the reconnecting one) and the
    refresh pill's own "Updating…"."""
    ring = (
        '<svg class="refresh-counter__ring" width="12" height="12" viewBox="0 0 12 12" '
        'aria-hidden="true" focusable="false">'
        '<circle class="refresh-counter__track" cx="6" cy="6" r="5"/>'
        '<circle class="refresh-counter__arc" data-refresh-counter-arc cx="6" cy="6" r="5" '
        'pathLength="100" stroke-dasharray="100" stroke-dashoffset="100" '
        'transform="rotate(-90 6 6)"/></svg>')
    return (
        '<p class="refresh-counter" %s hidden>%s<span data-refresh-counter-text></span></p>'
    ) % (REFRESH_COUNTER_ATTR, ring)


def sidebar_nav(active, health_alert=None, device_config=None, console_link=True):
    """The vertical Primary-navigation landmark shown by page_shell()'s
    dashboard sidebar column at desktop width. Its content follows the
    caller's space (see current_space()); the 960px CSS media query, not this
    function, decides whether sidebar_nav() or _mobile_nav_html() is
    visible.

    `health_alert` is `None`/`"ok"` for no dot, or `"warn"`/`"error"` to
    append _health_alert_markup() after the Console Health link's label; the
    personal sidebar never carries it. The active link's `<a>` carries
    `aria-current="page"` and the inactive ones never do.

    `device_config` remains accepted because page_shell() provides one shared
    rendering context to both navigation variants.

    The refresh counter sits just above the sidebar's foot line: before the
    Console's last group, after the personal navigation (whose foot is the
    Sign out block that follows it).
    """
    if current_space(active) == CONSOLE_SPACE:
        parts = _console_sidebar_parts(active, health_alert)
        if len(parts) > 1:
            parts = parts[:-1] + [refresh_counter_html()] + parts[-1:]
        return _nav_landmark_html(parts)
    return (_nav_landmark_html(_personal_sidebar_parts(active, console_link))
            + refresh_counter_html())


# The bottom tab bar's "More" cell label. Sentence case, and not the
# label voice — a nav destination is a destination, not a label, which
# is why companion/static/style.css's `.tab-bar__label` declares no
# uppercase and no tracking.
TAB_BAR_MORE_LABEL = i18n.msg("nav.more", "More")

# The glyph on that cell. A whitelist member (ICON_IDS above), so
# icon_html()'s own fallback contract applies unchanged.
TAB_BAR_MORE_ICON_ID = "icon-more"

# The `<body>` marker page_shell() adds only when the tab bar really
# renders. companion/static/style.css scopes the sub-960px page-foot
# clearance to it, so pages that render no bar reserve no space for
# one.
TAB_BAR_BODY_CLASS = "has-tab-bar"
# An empty marker right after the tab bar. The shell's head asks the browser to
# hold the first paint until it is parsed, so a page change's new snapshot always
# holds the whole bar (and its active pill) instead of a half-parsed page.
TAB_BAR_END_ID = "tab-bar-end"
TAB_BAR_END_HTML = '<span id="%s" hidden></span>' % TAB_BAR_END_ID

# companion/static/freshness.js shows a visible neutral badge when its
# refresh loop is retrying or idle, instead of stopping dead. The badge
# is built client-side, so its two strings are server-rendered onto
# <body> and read with getAttribute().

# They live on <body> rather than on the pill: the pill's freshness
# wrapper is a swap target, and an attribute there would be replaced out
# from under the script on every refresh.

# Emitted unconditionally, like the deferred scripts below: most pages
# carry no refresh loop, and the attributes are inert there.
REFRESH_PAUSED_TEXT = i18n.msg("common.paused", "Paused")
REFRESH_RECONNECTING_TEXT = i18n.msg("common.reconnecting", "Reconnecting…")

# Must equal the attribute names companion/static/freshness.js reads.
REFRESH_PAUSED_ATTR = "data-refresh-paused-text"
REFRESH_RECONNECTING_ATTR = "data-refresh-reconnecting-text"

# The pull-to-refresh indicator's two prompts (motion.js reads them off
# <body>; the third state reuses the refresh pill's own "Updating…").
PULL_HINT_TEXT = i18n.msg("common.pull_to_refresh", "Pull to refresh")
PULL_RELEASE_TEXT = i18n.msg("common.release_to_refresh", "Release to refresh")
PULL_HINT_ATTR = "data-pull-text"
PULL_RELEASE_ATTR = "data-pull-release-text"

# The bottom sheets' grabber label (modal.js reads it off <body>).
SHEET_GRAB_TEXT = i18n.msg("common.sheet_grabber", "Drag down to close")
SHEET_GRAB_ATTR = "data-sheet-grab-text"


# freshness.js used to carry a hard-coded selector list, duplicated and
# pinned equal elsewhere — three hand-maintained copies is a shape this
# codebase has learned not to build: they drift silently after the day
# they are written.

# One mapping here, one page key rendered on <body>, and one object
# literal in the script mirroring this, pinned entry-for-entry and
# key-for-key by companion/test_status_pages.py in both directions. The
# keys are nav_slug()'s own values, never a second vocabulary.
# The freshness token: a conditional GET on the page's own URL,
# computed from its inputs without ever rendering it, rather than a new
# route or a body-hash ETag. Rendered on <body> - never on
# the freshness wrapper itself, which is a swap target - so a swap can
# never carry it out from under companion/static/freshness.js.
REFRESH_TOKEN_ATTR = "data-refresh-token"
REFRESH_PAGE_ATTR = "data-refresh-page"
REFRESH_PAGE_HOME = nav_slug(HOME_ROUTE)
REFRESH_PAGE_DISPLAY = nav_slug(DISPLAY_ROUTE)
REFRESH_PAGE_FLIGHTS = nav_slug(FLIGHTS_ROUTE)
# The Console Fleet page refreshes its health rows and the Fleet navigation
# dot in place; it carries no freshness token (every tick is a full 200).
REFRESH_PAGE_FLEET = nav_slug(console_routes.FLEET_ROUTE)
# Frame settings sits under Account in the navigation but refreshes its
# Wi-Fi block on its own key (page_shell()'s `refresh_page`); the value is
# the page's route without its slash (companion/pages/co_managers_card.py's
# FRAME_SETTINGS_ROUTE). No freshness token: every tick is a full 200.
REFRESH_PAGE_FRAME_SETTINGS = "frame-settings"

# The two cross-file literals the new-row highlight is built on,
# duplicated into freshness.js rather than imported, and pinned equal by
# companion/test_status_pages.py.

# REFRESH_ROW_ID_ATTR carries a stable identity for the EVENT a row
# describes, not its position: a highlight keyed to position would light
# up every row below an insertion. Rendered from the runway_events row's
# own primary key.
REFRESH_ROW_ID_ATTR = "data-flight-id"
# The class freshness.js adds to a row whose identity was not in the
# set it knew before the swap. One-shot by construction: the node it
# lands on was itself just inserted, and the next swap replaces that
# node entirely.
REFRESH_NEW_ROW_CLASS = "is-new-row"

# The marker a region carries while it holds an OPTIMISTIC control whose
# server confirmation has not arrived. The swap skips it, since
# repainting with the server's older answer would make the control
# appear to bounce back. Duplicated into freshness.js, pinned by
# companion/test_status_pages.py.
REFRESH_PENDING_ATTR = "data-pending"

# The single, greppable definition of every DOM region freshness.js
# swaps wholesale, replacing each node with its fetched equivalent.
# Duplicated rather than imported — freshness.js is a static asset, not
# a Python module.

# HEALTH: swaps each row's <summary> (state icon, verdict, value) and the
# battery view's section whole (level, chart, readings): battery-trend.js
# wires a replaced chart again on the swap event and keeps the visitor's
# unit and period. Other rows' <details> are never replaced: a replaced
# <details> would close a row the visitor had opened. The registry card
# and its filter bar are excluded for list-filter.js's sake.

# HOME: the regions that change between polls, plus the silent refresh
# marker. The recent-flights SECTION, not its <ul>, is the target so the
# empty-state-to-list transition is covered too. The frame-state card is
# swapped whole: its two buttons are plain POST forms with no half-typed
# value to lose. The statistics card swaps its two panels only, never the
# Day/Week radios above them, so the visitor's chosen period stays. Not
# nested.

# FLIGHTS: both renderings of the list (phone cards, desktop table) plus
# the count and freshness line — a swap replacing only one would leave
# the other stale after a resize. The filter chips' counts are swapped as
# bare spans, never the chips themselves, which hold the radio inputs.

# Deliberately excluded: list-filter.js resolves four elements once at
# load and holds those references; replacing any detaches the node it
# writes to, silently killing the filter. `[data-filter-count]` is here
# since the script now looks it up fresh on every keystroke.

# The rows themselves were never captured (list-filter.js queries them
# fresh), so swapping them costs nothing; the filter's applied state
# does need list-filter.js to re-run after a swap, since the server
# renders the list unfiltered.

# FRAME SETTINGS: the Change Wi-Fi block only (its group and the
# confirmation dialog it opens, a dialog skipped while open), so a request's wait, the
# frame's refusal or success and the return to "Change" show without a
# reload. Every other block of the page is a form and is never swapped.

# DISPLAY: only the strip and freshness line — a deliberate asymmetry
# with Home. Everything else on that page is a form, and a swap must
# never touch a form: it would discard a half-typed value silently.
REFRESH_SWAP_SELECTORS_BY_PAGE = {
    REFRESH_PAGE_HOME: (
        ".page-header__freshness",
        'section[aria-labelledby="home-frame-state"]',
        'section[aria-labelledby="home-flight"]',
        'section[aria-labelledby="home-frame-controls"]',
        'section[aria-labelledby="home-flights"]',
        ".home-facts",
        ".home-stats__panel",
    ),
    REFRESH_PAGE_DISPLAY: (
        ".page-header__freshness",
        ".frame-strip",
    ),
    REFRESH_PAGE_FLEET: (
        "#fleet-section-state",
        ".health-row__summary",
        "#fleet-section-battery",
        ".sys-card__head",
        "div." + HEALTH_ANOMALY_CLASS,
        "section." + HEALTH_SOURCE_FAULT_CLASS,
        'a[href$="/fleet"]',
        ".fleet-wifi-list",
    ),
    REFRESH_PAGE_FRAME_SETTINGS: (
        'section[aria-labelledby="frame-settings-wifi"]',
        "#wifi-change-confirm",
    ),
    REFRESH_PAGE_FLIGHTS: (
        ".page-header__freshness",
        ".history-cards",
        ".data-table-wrap",
        "[data-filter-count]",
        ".filter-chip__count",
    ),
}


def _tab_bar_cell_link(entry, label=None, extra_html=""):
    """One bar cell for an _Entry. `label` overrides the entry's label with
    its short bar form."""
    css_class = (
        "tab-bar__link tab-bar__link--active" if entry.is_active else "tab-bar__link")
    aria_current = ' aria-current="page"' if entry.is_active else ""
    return '<a class="%s" href="%s"%s>%s</a>' % (
        css_class, escape_html(entry.href), aria_current,
        _tab_bar_cell_body(
            entry.icon, escape_html(i18n.t(label or entry.label)), extra_html))


def _console_bar(active, health_alert):
    """(cells, sheet entries) of the Console bar: Fleet (carrying the severity
    dot), Users, the airline editor and System, with Account, Feedback, the audit log
    and the release policy in More, followed by the switch back to the personal space."""
    entries = _console_entries(active)
    cells = [
        _tab_bar_cell_link(
            entries[key], _CONSOLE_BAR_LABELS.get(key),
            extra_html=_health_dot(health_alert) if key == "fleet" else "")
        for key in _CONSOLE_BAR_KEYS if key in entries]
    more = [entries[key] for key in ("feedback", "audit", "release_policy") if key in entries]
    return cells, [_account_entry(active)] + more


def _personal_bar(active):
    """(cells, sheet entries) of the personal bar, identical for an
    administrator and a user: Home, Flights, Airlines, Style and Place, with
    Account in More."""
    cells = [
        _tab_bar_cell_link(_frame_entry(route, active))
        for route in _personal_routes(_PERSONAL_PAGES)]
    return cells, [_account_entry(active)]


def _account_sheet_link(entry):
    """The More sheet's Account row: a circle with the person's initial (a
    person glyph when no e-mail is known), the page name over the signed-in
    e-mail, and a chevron at the end."""
    css_class = "mobile-nav__link tab-bar__account"
    aria_current = ""
    if entry.is_active:
        css_class += " mobile-nav__link--active"
        aria_current = ' aria-current="page"'
    email = prefs.current_principal_email()
    initial = next((ch for ch in email if ch.isalnum()), "") if email else ""
    avatar = escape_html(initial.upper()) if initial else icon_html("icon-person", 22)
    detail = (
        '<span class="tab-bar__account-email">%s</span>' % escape_html(email) if email else "")
    return (
        '<a class="%s" href="%s"%s><span class="tab-bar__avatar" aria-hidden="true">%s</span>'
        '<span class="tab-bar__account-text"><span class="tab-bar__account-name">%s</span>%s</span>'
        '%s</a>' % (
            css_class, escape_html(entry.href), aria_current, avatar,
            escape_html(i18n.t(entry.label)), detail,
            icon_html("icon-chevron-right", 20, "tab-bar__account-chevron")))


def _sheet_page_link(entry):
    """A More sheet row for a page of the current space, drawn like the Account
    row: the page's glyph in the round tile, its name, a chevron (Feedback adds its
    unread count before the chevron)."""
    css_class = "mobile-nav__link tab-bar__account"
    aria_current = ""
    if entry.is_active:
        css_class += " mobile-nav__link--active"
        aria_current = ' aria-current="page"'
    count = _unread_count_html("tab-bar__count") if entry.slug == _FEEDBACK_SLUG else ""
    return (
        '<a class="%s" href="%s"%s><span class="tab-bar__avatar" aria-hidden="true">%s</span>'
        '<span class="tab-bar__account-text"><span class="tab-bar__account-name">%s</span>'
        "</span>%s%s</a>" % (
            css_class, escape_html(entry.href), aria_current, icon_html(entry.icon, 22),
            escape_html(i18n.t(entry.label)), count,
            icon_html("icon-chevron-right", 20, "tab-bar__account-chevron")))


def _more_panel_html(active, sheet, space, consulting=False):
    """The More sheet, top to bottom: for an administrator, the row that
    switches to the other space (above Account when it leads to the Console,
    below it when it leads back); the Account row; Sign out. The theme and the
    language are on the Account page.
    The Account page already carries all of its own controls, so there the
    sheet holds the links alone and a second Sign out never appears."""
    switch = "" if consulting else _switch_row_html(space)
    to_console = space != CONSOLE_SPACE
    links = (
        (switch if to_console else "")
        + _account_sheet_link(sheet[0])
        + "".join(_sheet_page_link(entry) for entry in sheet[1:])
        + ("" if to_console else switch))
    links_html = '<div class="tab-bar__links">%s</div>' % links
    grab = '<span class="tab-bar__grab" aria-hidden="true"></span>'
    if active == ACCOUNT_NAV_SLUG:
        return grab + links_html
    return (
        '%s<div class="tab-bar__settings">%s'
        '<form method="post" action="/logout" class="logout-form tab-bar__sign-out">%s'
        '<button type="submit">%s%s</button></form></div>' % (
            grab, links_html, csrf_field(),
            icon_html("icon-sign-out", 18), escape_html(i18n.t(_SIGN_OUT_TEXT))))


def _tab_bar_html(
        active, health_alert=None, device_config=None, ui_theme="auto", no_tab=False,
        consulting=False):
    """Bottom tab bar shown below 960px, the sub-960px nav.

    The destination cells and a "More" overflow are chosen by the caller's
    space (see current_space()); an administrator's switch to the other space
    is a row of the overflow. A plain user gets an Account cell instead of the
    overflow. The overflow uses a native <details>/<summary>
    so it works with scripts blocked. The Fleet severity dot is drawn on the
    Fleet cell, never on More.
    `consulting` (an administrator on someone else's frame) drops the row that
    switches space: the page's own Back to Fleet is the way out.
    `no_tab` marks a page that is in no tab and is not reached through More
    either (an error page): no cell is selected there.
    Returns "" when there is no session context: no device_config and no
    signed-in administrator (login pages, or a 404 before sign-in). An
    administrator's own Account page carries no device_config but still needs
    the bar to reach the rest of the app.
    """
    if not device_config and not is_admin_principal() and not is_user_principal():
        return ""
    space = current_space(active)
    if space == CONSOLE_SPACE:
        cells, sheet = _console_bar(active, health_alert)
    else:
        space = PERSONAL_SPACE
        cells, sheet = _personal_bar(active)
        if not cells and is_user_principal():
            return ""
        if not cells:
            # No frame in scope (the not-found page of an unknown address): the
            # Console's destinations need none, so the bar is not just More. Such
            # a page carries no Health dot.
            space = CONSOLE_SPACE
            cells, sheet = _console_bar(active, None)
    if is_user_principal():
        # A plain user's overflow would hold only Account (theme, language and
        # Sign out live on the Account page), so the last cell is Account itself.
        cells.append(_tab_bar_cell_link(sheet[0]))
        return _tab_bar_nav_html(cells)
    # A page that belongs to no bar cell (Credits, the component catalogue, an
    # error page) is reached through More, so More carries the pill there and
    # the sliding pill is on every page.
    in_bar = any("tab-bar__link--active" in cell for cell in cells)
    more_selected = any(entry.is_active for entry in sheet) or (not in_bar and not no_tab)
    summary_class = (
        "tab-bar__link tab-bar__link--active" if more_selected else "tab-bar__link")
    # A bar that holds nothing else (the not-found page of a frame) marks More so the
    # stylesheet keeps it one cell wide instead of the whole bar.
    alone = " tab-bar__more--alone" if not cells else ""
    cells.append(
        '<details class="tab-bar__more%s">'
        '<summary class="%s">%s</summary>'
        '<div class="tab-bar__more-panel">%s</div>'
        "</details>"
        % (alone, summary_class,
           _tab_bar_cell_body(
               TAB_BAR_MORE_ICON_ID, escape_html(i18n.t(TAB_BAR_MORE_LABEL)),
               _unread_dot_html() if space == CONSOLE_SPACE else ""),
           _more_panel_html(active, sheet, space, consulting)))
    return _tab_bar_nav_html(cells)


def _tab_bar_nav_html(cells):
    return (
        '<nav class="tab-bar" aria-label="%s">%s</nav>'
    ) % (
        # Same translated landmark name as sidebar_nav(); the 960px CSS breakpoint sets
        # display: none on the losing copy, so only one is ever in the accessibility
        # tree.
        escape_html(i18n.t(_PRIMARY_NAVIGATION_TEXT)),
        "".join(cells))


def _tab_bar_cell_body(icon_id, label, extra_html=""):
    """One tab cell's icon-above-label stack, wrapped in a pill span for the
    active/hover tint.

    The pill wraps the cell rather than replacing it, so the cell keeps its full
    78x56px tap area while the active tint is inset from the edge. `label` and
    `extra_html` arrive already escaped/safe and are interpolated verbatim.
    """
    return (
        '<span class="tab-bar__pill">%s'
        '<span class="tab-bar__label">%s</span>%s</span>'
    ) % (
        icon_html(icon_id, extra_class="tab-bar__icon"), label, extra_html)


# Longer accessible names for segments whose visible label is a short
# abbreviation; each begins with the visible text (label-in-name).
_THEME_ACCESSIBLE_TEXT = {
    "auto": i18n.msg("nav.auto_full", "Auto (follows the system)"),
}

_THEME_LABEL_TEXT = {
    "auto": i18n.msg("nav.auto", "Auto"),
    "light": i18n.msg("nav.light", "Light"),
    "dark": i18n.msg("nav.dark", "Dark"),
}


def _theme_form_html(resolved_theme):
    # An aria-label disambiguates this segmented group from its siblings below;
    # the theme ids ("Auto"/"Light"/"Dark") are identifiers, so only the group
    # label is translated. `choice` is the form's own value and stays an
    # untranslated identifier; only the rendered label text goes through i18n.t().
    buttons = []
    for choice in UI_THEME_CHOICES:
        accessible = _THEME_ACCESSIBLE_TEXT.get(choice)
        buttons.append((
            "ui_theme", choice, i18n.t(_THEME_LABEL_TEXT[choice]), choice == resolved_theme,
            (' aria-label="%s"' % escape_html(i18n.t(accessible))) if accessible else "", ""))
    return ui_segmented.segmented_buttons_html(
        'method="post" action="/ui-theme" aria-label="%s"' % escape_html(i18n.t(_THEME_TEXT)),
        buttons, hidden_html=csrf_field())


def _lang_form_html(resolved_lang):
    """The FR/EN language switch, a sibling of _theme_form_html() in shape.
    "FR"/"EN" are identifiers and are never passed through i18n.t().
    """
    buttons = [
        ("ui_lang", choice, choice.upper(), choice == resolved_lang, "", "")
        for choice in prefs.LANG_CHOICES]
    return ui_segmented.segmented_buttons_html(
        'method="post" action="/ui-lang" aria-label="%s"' % escape_html(i18n.t(_LANGUAGE_TEXT)),
        buttons, hidden_html=csrf_field())


def _logout_form_html():
    """The POST /logout control, shared verbatim by the sidebar and mobile-nav
    footers.

    The `/logout` path is hard-coded rather than imported from companion.app to
    avoid a circular import. method="post" matters: a GET logout can be
    triggered by a stray prefetch, crawler or `<img src="/logout">`, silently
    ending a session.
    """
    return (
        '<form method="post" action="/logout" class="logout-form">%s'
        '<button type="submit">%s</button>'
        "</form>"
    ) % (csrf_field(), escape_html(i18n.t(_SIGN_OUT_TEXT)))
