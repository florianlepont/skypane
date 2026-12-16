# SPDX-License-Identifier: AGPL-3.0-only
"""The three info panels of Home: screen off, quiet hours on, and battery.

Each one is a `<dialog class="modal modal--info">` with an animated
illustration (inline SVG, animated by `style-home.css` only when the reader
has not asked for reduced motion), a title, one or two sentences and one
button that closes it. They say how often the frame checks the server in that
state, so a slower frame does not look broken.

- Screen off: shown every time the screen is switched off from Home. With
  script, `quick-switch.js` opens it once the server confirms the switch;
  without script, the redirect's `display_off` flash renders it open.
- Quiet hours on: shown every time quiet hours are switched on, rendered open
  by the `quiet_window_saved` (Home dialog) or `quiet_on` flash.
- Battery: opened by the battery pill, always; the slow-cadence block and its
  sentence appear only when the battery is low or very low.

A panel the address opened replaces that flash's toast (`replaces_toast`).
Every interpolated value is escaped here.
"""
import companion.device_scope as device_scope
import companion.i18n as i18n
import companion.layout as layout
import companion.user_view as user_view
from companion.layout import escape_html
from companion.pages import home_battery_row
from server import device_config

SCREEN_OFF_DIALOG_ID = "dlg-screen-off"
QUIET_ON_DIALOG_ID = "dlg-quiet-on"
BATTERY_DIALOG_ID = "dlg-battery"

# quick-switch.js opens the dialog this attribute names after a confirmed
# switch to off. Must equal PANEL_OFF_ATTR there.
PANEL_OFF_ATTR = "data-quick-panel-off"

_SCREEN_FLASH_KEYS = ("display_off",)
_QUIET_FLASH_KEYS = ("quiet_on", "quiet_window_saved")

SCREEN_TITLE = i18n.msg("home.panel_screen_title", "Screen off")
SCREEN_TEXT = i18n.msg(
    "home.panel_screen_text",
    "The frame saves its battery: it now checks the server only every %d "
    "minutes. Switch the screen back on here and it resumes at its next contact.")
QUIET_TITLE = i18n.msg("home.panel_quiet_title", "Quiet hours on")
QUIET_TEXT = i18n.msg(
    "home.panel_quiet_text",
    "From %s to %s, the frame sleeps and does not check the server. To wake "
    "it, press any button on the back of the frame.")
QUIET_BACK_TEXT = i18n.msg("home.panel_quiet_back", "On the back")
BATTERY_TITLE = i18n.msg("home.panel_battery_title", "Battery")
LIFE_LABEL = i18n.msg("home.panel_battery_life", "Estimated battery life")
LIFE_DAYS = i18n.msg("home.panel_battery_days", "about %d days")
LIFE_ONE_DAY = i18n.msg("home.panel_battery_one_day", "about 1 day")
LIFE_UNDER_DAY = i18n.msg("home.panel_battery_under_day", "less than a day")
LIFE_UNKNOWN = i18n.msg("home.panel_battery_unknown", "Not enough readings yet")
LOW_NOTE = i18n.msg(
    "home.panel_battery_low_note",
    "The frame checks the server every %d minutes, without speeding up after your "
    "changes. Remember to charge it.")
CRITICAL_NOTE = i18n.msg(
    "home.panel_battery_critical_note",
    "The frame now checks the server only once an hour. Charge it so it "
    "resumes.")
EVERY_TEXT = i18n.msg("home.panel_every", "every")
GOT_IT = i18n.msg("home.panel_got_it", "Got it")
CLOSE = i18n.msg("home.panel_close", "Close")
NO_READING = home_battery_row.NONE_TEXT
PERCENT_TEXT = home_battery_row.PERCENT_TEXT
_LEVEL_WORDS = home_battery_row.LEVEL_WORDS


def replaces_toast(flash_key):
    """Whether Home shows a panel instead of this flash's toast."""
    return user_view.is_personal_view() and flash_key in (
        _SCREEN_FLASH_KEYS + _QUIET_FLASH_KEYS)


def rhythm_text(seconds):
    """A cadence as "15 min" or "1 h"; the units read the same in English and
    French."""
    minutes = max(1, int(round(seconds / 60.0)))
    if minutes < 60 or minutes % 60:
        return "%d min" % minutes
    return "%d h" % (minutes // 60)


def _rhythm_html(seconds):
    """The dark block: a turning clock hand, "every" and the cadence large."""
    return (
        '<div class="info-rhythm">'
        '<svg class="info-rhythm__clock" viewBox="0 0 20 20" width="40" height="40" '
        'aria-hidden="true"><circle cx="10" cy="10" r="8"/>'
        '<path class="info-anim-sweep" d="M10 10V4.5"/></svg>'
        '<span class="info-rhythm__label">%s</span>'
        '<span class="info-rhythm__value">%s</span></div>'
    ) % (escape_html(i18n.t(EVERY_TEXT)), escape_html(rhythm_text(seconds)))


_PLANE_PATH = "M40 112 L104 92 L112 96 L84 108 L98 126 L90 128 L72 112 L52 118 L48 126 L42 126 Z"


def _screen_art_html():
    return (
        '<div class="info-art info-art--screen">'
        '<svg class="info-art__frame" viewBox="0 0 150 190" width="120" height="152" '
        'aria-hidden="true">'
        '<rect x="4" y="4" width="142" height="182" rx="6" fill="#fff" stroke="#1F2430" '
        'stroke-width="6"/><rect x="18" y="18" width="114" height="154" fill="#2A2F3A"/>'
        '<g class="info-anim-fade"><rect x="18" y="18" width="114" height="154" '
        'fill="#CFE3F3"/><path d="%s" fill="#1F2430"/></g></svg>%s</div>'
    ) % (_PLANE_PATH, _rhythm_html(device_config.DISPLAY_OFF_SLEEP_S))


_STARS = ((30, 30, 1.6, 1), (90, 56, 1.1, 2), (300, 24, 1.6, 3), (250, 150, 1.1, 4),
          (40, 140, 1.1, 2), (200, 40, 1.1, 1))
_KEYS_Y = (78, 96, 114)


def _casing_back_svg():
    """The back of the casing: screws, the board with its three small keys on
    the edge, the switch, and a ring that moves from key to key."""
    screws = "".join(
        '<circle cx="%d" cy="%d" r="3" fill="#8A93AB"/>' % (x, y)
        for x, y in ((14, 14), (136, 14), (14, 186), (136, 186)))
    keys = "".join(
        '<rect x="103" y="%d" width="8" height="9" rx="1.5" fill="#1B2340"/>' % y
        for y in _KEYS_Y)
    rings = "".join(
        '<circle class="info-anim-glow info-anim-glow--%d" cx="107" cy="%.1f" r="11" '
        'fill="none" stroke="#FFD66B" stroke-width="3.5"/>' % (n, y + 4.5)
        for n, y in enumerate(_KEYS_Y, 1))
    return (
        '<g transform="translate(222 14) scale(0.72)">'
        '<rect x="4" y="4" width="142" height="192" rx="8" fill="#DDE2EC" stroke="#F2EFE9" '
        'stroke-width="4"/>%s'
        '<rect x="48" y="44" width="54" height="30" fill="#4A5478"/>'
        '<rect x="64" y="44" width="38" height="110" fill="#4A5478"/>'
        '<rect x="101" y="44" width="3" height="110" fill="#2E7D4F"/>%s'
        '<rect x="96" y="136" width="9" height="8" fill="#F2EFE9" stroke="#1B2340" '
        'stroke-width="1.5"/>%s</g>'
    ) % (screws, keys, rings)


def _quiet_art_html():
    stars = "".join(
        '<circle class="info-anim-twinkle info-anim-twinkle--%d" cx="%d" cy="%d" r="%.1f" '
        'fill="#fff"/>' % (n, x, y, r) for x, y, r, n in _STARS)
    zs = "".join(
        '<text class="info-anim-zzz info-anim-zzz--%d" x="122" y="74" font-size="%d">%s</text>'
        % (n, size, letter)
        for n, size, letter in ((1, 16, "z"), (2, 20, "z"), (3, 24, "Z")))
    return (
        '<div class="info-art info-art--night">'
        '<svg viewBox="0 0 346 200" width="100%%" aria-hidden="true" '
        'preserveAspectRatio="xMidYMid meet">%s'
        '<g class="info-anim-float"><path transform="translate(150 18) scale(2.3)" '
        'd="M15.5 12.5A6.5 6.5 0 017.5 4.5a6.5 6.5 0 108 8z" fill="#F2EFE9"/></g>'
        '<g transform="translate(30 52) scale(0.64)">'
        '<rect x="4" y="4" width="142" height="182" rx="6" fill="#3A4366" stroke="#F2EFE9" '
        'stroke-width="6"/><rect x="18" y="18" width="114" height="154" fill="#252C48"/>'
        '<path d="M50 100q12 8 24 0M80 100q12 8 24 0" stroke="#F2EFE9" stroke-width="5" '
        'fill="none" stroke-linecap="round"/></g>'
        '<g class="info-art__zzz">%s</g>%s'
        '<text class="info-art__back" x="276" y="190" text-anchor="middle">%s</text>'
        '</svg></div>'
    ) % (stars, zs, _casing_back_svg(), escape_html(i18n.t(QUIET_BACK_TEXT).upper()))


def _panel_html(dialog_id, title, art_html, body_html, done_label, open_):
    """One panel: the illustration, the title, the body and one button that
    closes it. A panel the address opened forgets its flash when closed."""
    home = escape_html(device_scope.scoped(layout.HOME_ROUTE))
    return (
        '<dialog class="modal modal--info" id="%(id)s" aria-labelledby="%(id)s-title"%(open)s>'
        '%(art)s<header class="modal__head"><h2 class="modal__title text-heading" '
        'id="%(id)s-title">%(title)s</h2></header>'
        '<div class="modal__body">%(body)s</div>'
        '<div class="modal__actions"><a class="btn btn--primary modal__done" href="%(home)s" '
        'data-modal-close autofocus>%(done)s</a></div></dialog>\n'
    ) % {
        "id": dialog_id, "open": (' open data-modal-return="%s"' % home) if open_ else "",
        "art": art_html, "title": escape_html(title), "body": body_html, "home": home,
        "done": escape_html(i18n.t(done_label)),
    }


def screen_off_panel_html(flash_key):
    """The screen-off panel, open when the address carries its flash."""
    text = i18n.t(SCREEN_TEXT) % (device_config.DISPLAY_OFF_SLEEP_S // 60)
    return _panel_html(
        SCREEN_OFF_DIALOG_ID, i18n.t(SCREEN_TITLE), _screen_art_html(),
        '<p class="text-body">%s</p>' % escape_html(text), GOT_IT,
        flash_key in _SCREEN_FLASH_KEYS)


def quiet_on_panel_html(flash_key, start, end):
    """The quiet-hours panel, rendered only when the address carries one of
    its flashes (it has no opener of its own)."""
    if flash_key not in _QUIET_FLASH_KEYS:
        return ""
    return _panel_html(
        QUIET_ON_DIALOG_ID, i18n.t(QUIET_TITLE), _quiet_art_html(),
        '<p class="text-body">%s</p>' % escape_html(i18n.t(QUIET_TEXT) % (start, end)),
        GOT_IT, True)


def life_text(days):
    """The estimated battery life in words; `days` is None when the readings
    do not support a figure."""
    if days is None:
        return i18n.t(LIFE_UNKNOWN)
    if days < 1:
        return i18n.t(LIFE_UNDER_DAY)
    if days == 1:
        return i18n.t(LIFE_ONE_DAY)
    return i18n.t(LIFE_DAYS) % days


_GAUGE_INNER_W = 128


def _gauge_html(percent, level):
    """The battery drawn large, its fill growing to the level (blinking when
    low or very low), with the level in figures and words beside it."""
    fill_w = 0 if percent is None else max(8, round(_GAUGE_INNER_W * percent / 100.0))
    fill = (
        '<rect class="info-gauge__fill info-anim-fill info-gauge__fill--%s" x="11" y="11" '
        'width="%d" height="52" rx="8"/>' % (level, fill_w)) if fill_w else ""
    if percent is None:
        figure = escape_html(i18n.t(NO_READING))
    else:
        word = _LEVEL_WORDS[level]
        figure = escape_html(i18n.t(PERCENT_TEXT) % percent) + (
            '<span class="info-gauge__word info-gauge__word--%s">%s</span>' % (
                level, escape_html(i18n.t(word))) if word else "")
    return (
        '<div class="info-gauge"><svg viewBox="0 0 162 74" width="150" height="69" '
        'aria-hidden="true"><rect class="info-gauge__case" x="3" y="3" width="146" '
        'height="68" rx="15"/>%s<rect class="info-gauge__cap" x="151" y="25" width="9" '
        'height="24" rx="3"/></svg><p class="info-gauge__figure">%s</p></div>'
    ) % (fill, figure)


def battery_panel_html(percent, level, life_days, interval_s):
    """The battery panel. `level` is "ok", "low" or "critical"; `life_days`
    the estimate in whole days or None; `interval_s` the frame's cadence,
    which a low battery keeps without the faster checks after a change."""
    rhythm, note = "", ""
    if percent is not None and level == "critical":
        rhythm = _rhythm_html(device_config.BATTERY_CRITICAL_SLEEP_S)
        note = i18n.t(CRITICAL_NOTE)
    elif percent is not None and level == "low" and interval_s:
        rhythm = _rhythm_html(interval_s)
        note = i18n.t(LOW_NOTE) % max(1, round(interval_s / 60.0))
    art = '<div class="info-art info-art--battery">%s%s</div>' % (
        _gauge_html(percent, level), rhythm)
    body = (
        '<div class="info-row"><span class="info-row__label">%s</span>'
        '<span class="info-row__value">%s</span></div>%s'
    ) % (escape_html(i18n.t(LIFE_LABEL)), escape_html(life_text(life_days)),
         '<p class="text-body">%s</p>' % escape_html(note) if note else "")
    return _panel_html(
        BATTERY_DIALOG_ID, i18n.t(BATTERY_TITLE), art, body, CLOSE, False)
