# SPDX-License-Identifier: AGPL-3.0-only
"""The page that tells anyone what a frame reports: every item a
frame sends at a wake, what it is for, how long it is kept and who sees it,
what is never sent, and the copies and logs that also hold the values.

Pure markup and static: it reads no state, so it carries no frame, no person
and no value from the data, only fixed messages and three integers (the
retention figures and the backup count), formatted with `%d` and escaped.

The disclosure is tied to the code. `REPORTED_ITEMS` declares for every item
the stored `device_health` columns, the event kinds and the counters it
covers; a test compares them with `history_db.DEVICE_HEALTH_COLUMNS` and
`diag_report.DIAG_COLUMNS`, so a field added later without an item fails the
build. The retention figures come from the retention constants of the code
that deletes the data. The feedback group is tied the same way: its
`FEEDBACK_ITEMS` cover every key of `feedback_snapshot.KEYS`, and its
months come from `feedback.FEEDBACK_RETENTION_DAYS`.
"""
from typing import NamedTuple

from companion import i18n, layout
from companion.ui import groups as ui_groups
from server import feedback, history_db, history_diag

FRAME_DATA_ROUTE = "/frame-data"  # equals frame_settings_page.FRAME_DATA_ROUTE (a test compares them)
ACCOUNT_ROUTE = "/account"
# Marks the page's groups: their row labels wrap in full instead of clipping after two lines.
GROUP_CLASS = "frame-data-group"

# The number of nightly backups kept on the server. It must equal
# `DEFAULT_KEEP` of deploy/backup/skypane_backup.py (a test compares them).
BACKUP_COPIES_KEPT = 14

FRAME_DATA_TITLE = i18n.msg("frame_data.what_your_frame_reports", "What your frame reports")
FRAME_DATA_PURPOSE = i18n.msg(
    "frame_data.purpose",
    "What your frame sends to SkyPane each time it wakes, why, how long it is kept "
    "and who can see it.")
_BACK_TEXT = i18n.msg("frame_data.back_to_account", "Back to Account")

_WAKE_GROUP = i18n.msg("frame_data.group_wake", "Sent at every wake")
_HEALTH_GROUP = i18n.msg(
    "frame_data.group_health", "Health report (frames with newer software)")
_FEEDBACK_GROUP = i18n.msg(
    "frame_data.feedback_group", "What is sent with your message")
_NEVER_GROUP = i18n.msg("frame_data.group_never", "Never sent")
_SEEN_GROUP = i18n.msg("frame_data.group_seen", "Who can see it")
_COPIES_GROUP = i18n.msg("frame_data.group_copies", "Copies and logs")

_FOOTER = i18n.msg(
    "frame_data.footer",
    "This page describes what SkyPane does. It is not legal advice. Questions: ask "
    "the person who runs SkyPane.")
# How a person deletes their account and its data themselves.
_DELETE = i18n.msg(
    "frame_data.delete",
    "To delete your account and its data: Account, then Delete my account. Your "
    "sign-in, names, places and frames' data are erased at once. The server's "
    "backups erase themselves within %d days.")
# Where a household sends a request about its data; the person who runs the service answers.
CONTACT_ADDRESS = "florian@algernon.is"
_CONTACT = i18n.msg(
    "frame_data.contact",
    "To see, erase or object to the data of your frame, write to %s.")

# Retention sentences. The ones with "%d" take the number of days of the
# constant named in the item.
_KEPT_HOURLY = i18n.msg(
    "frame_data.kept_hourly",
    "Kept in full for %d days, then as one summary per hour, with no end date.")
_KEPT_VERSION = i18n.msg(
    "frame_data.kept_version",
    "Kept in full for %d days, then the version seen in each hour, with no end date.")
_KEPT_TIMINGS = i18n.msg(
    "frame_data.kept_timings",
    "Kept in full for %d days, then as totals and highest values per hour, with no end date.")
_KEPT_DELETED = i18n.msg("frame_data.kept_deleted", "Kept for %d days, then deleted.")
_KEPT_HOUR_ONLY = i18n.msg(
    "frame_data.kept_hour_only", "Kept for %d days; after that only the hour is kept.")
_KEPT_DIAG = i18n.msg(
    "frame_data.kept_diag", "Kept for %d days, then deleted automatically.")
_KEPT_UPDATE = i18n.msg(
    "frame_data.kept_update",
    "Kept in the frame's update record, which holds only its most recent entries, "
    "and for %d days in the frame's history, then deleted automatically.")
_NOT_KEPT = i18n.msg(
    "frame_data.not_kept", "Used on the spot; not kept in the frame's history.")
_KEPT_COUNT = i18n.msg(
    "frame_data.kept_count",
    "A running count with no content, kept with the frame's history.")


class Item(NamedTuple):
    """One thing a frame reports. `columns` are the stored `device_health`
    columns it covers, `events` the `device_events` kinds and `counters` the
    running counts; `retention` is a sentence that takes `days` through
    `%d` when `days` is not zero. `icon` is the decorative glyph of its row."""
    key: str
    columns: tuple[str, ...]
    events: tuple[str, ...]
    counters: tuple[str, ...]
    label: i18n.Message
    purpose: i18n.Message
    retention: i18n.Message
    days: int = 0
    icon: str = ""


_RAW = history_db.RAW_RETENTION_DAYS
_DIAG = history_diag.DIAG_RETENTION_DAYS


def _wake(key, columns, label, purpose, retention, icon, days=_RAW):
    return Item(key, columns, (), (), label, purpose, retention, days, icon)


def _health(key, columns, events, label, purpose, icon):
    return Item(key, columns, events, (), label, purpose, _KEPT_DIAG, _DIAG, icon)


WAKE_ITEMS = (
    _wake("battery", ("battery_mv",),
          i18n.msg("frame_data.battery_label", "Battery level"),
          i18n.msg(
              "frame_data.battery_purpose",
              "To show your battery percentage and warn you when it is low."),
          _KEPT_HOURLY, "icon-battery"),
    _wake("signal", ("rssi",),
          i18n.msg("frame_data.signal_label", "Wi-Fi signal strength"),
          i18n.msg(
              "frame_data.signal_purpose",
              "To tell whether the frame sits where the signal is good."),
          _KEPT_DELETED, "icon-radio"),
    _wake("software", ("fw_version",),
          i18n.msg("frame_data.software_label", "Software version"),
          i18n.msg("frame_data.software_purpose", "To know what the frame runs."),
          _KEPT_VERSION, "icon-nav-update"),
    Item("update_result", (), (history_diag.EVENT_UPDATE_OK, history_diag.EVENT_UPDATE_FAILED),
         ("update_result",),
         i18n.msg(
             "frame_data.update_label", "Result of the last software update"),
         i18n.msg("frame_data.update_purpose", "To know whether an update worked."),
         _KEPT_UPDATE, _DIAG, "icon-check"),
    _wake("start_reason", ("boot_reason",),
          i18n.msg("frame_data.start_label", "Why the frame last started"),
          i18n.msg(
              "frame_data.start_purpose",
              "To tell a normal wake from a restart."),
          _KEPT_DELETED, "icon-power"),
    _wake("timings",
          ("boot_ms", "wifi_ms", "wifi_attempts", "prev_awake_ms", "prev_request_ms",
           "prev_download_ms", "prev_draw_ms", "prev_spi_ms", "prev_tls_ms",
           "prev_redraw"),
          i18n.msg(
              "frame_data.timings_label",
              "How long each step of the previous wake took"),
          i18n.msg(
              "frame_data.timings_purpose", "To make the battery last longer."),
          _KEPT_TIMINGS, "icon-bolt"),
    _wake("wake_result", ("wake_seq", "prev_seq", "prev_outcome"),
          i18n.msg("frame_data.result_label", "Wake number and result"),
          i18n.msg(
              "frame_data.result_purpose",
              "To notice wakes that never arrived and to see how the previous one ended."),
          _KEPT_DELETED, "icon-nav-history"),
    Item("frame_kind", (), (), (),
         i18n.msg("frame_data.kind_label", "Kind of frame and image format"),
         i18n.msg(
             "frame_data.kind_purpose", "To send a picture that fits the screen."),
         _NOT_KEPT, 0, "icon-device"),
    _wake("report_time", ("ts",),
          i18n.msg("frame_data.time_label", "Time of each report"),
          i18n.msg("frame_data.time_purpose", "To place every value in time."),
          _KEPT_HOUR_ONLY, "icon-calendar"),
)

HEALTH_ITEMS = (
    _health("restart", ("diag_crash_stage", "diag_reset_reason", "diag_reset_count"),
            (history_diag.EVENT_CRASH,),
            i18n.msg("frame_data.restart_label", "Last restart"),
            i18n.msg(
                "frame_data.restart_purpose",
                "The step it was in, the kind of restart and how many restarts, to find "
                "the cause when a frame stops responding."),
            "icon-refresh"),
    _health("memory", ("diag_heap_min", "diag_psram_min"), (),
            i18n.msg("frame_data.memory_label", "Lowest free memory"),
            i18n.msg(
                "frame_data.memory_purpose",
                "The lowest level it reached, to spot a slow memory problem."),
            "icon-server"),
    _health("wifi", ("diag_wifi_reason", "diag_wifi_channel", "diag_wifi_refused",
                     "diag_wifi_new"), (),
            i18n.msg("frame_data.wifi_label", "Why its Wi-Fi last dropped"),
            i18n.msg(
                "frame_data.wifi_purpose",
                "The reason code and the Wi-Fi channel it used, to tell a wrong password "
                "from a weak signal, and whether a new network was refused or joined."),
            "icon-radio"),
    _health("failed_wakes", (), (history_diag.EVENT_FAILED_WAKE,),
            i18n.msg("frame_data.failed_label", "Last failed wakes"),
            i18n.msg(
                "frame_data.failed_purpose",
                "Which step failed and how many times in a row, to explain a silent "
                "period afterwards."),
            "icon-warning"),
    _health("screen", ("diag_panel_busy", "diag_panel_driver"), (),
            i18n.msg("frame_data.screen_label", "Screen faults"),
            i18n.msg(
                "frame_data.screen_purpose",
                "Two counters, to spot a failing screen."),
            "icon-picture"),
    Item("refused", (), (), (history_diag.META_DIAG_DROPPED,),
         i18n.msg("frame_data.refused_label", "Reports the server refused"),
         i18n.msg(
             "frame_data.refused_purpose",
             "To notice a fault in the reporting itself."),
         _KEPT_COUNT, 0, "icon-close"),
)

REPORTED_ITEMS = WAKE_ITEMS + HEALTH_ITEMS

# (icon id, label) of what a frame never sends.
NEVER_SENT = (
    ("icon-radio", i18n.msg("frame_data.never_wifi_name", "Your Wi-Fi network name")),
    ("icon-server", i18n.msg("frame_data.never_router", "Your router's identifier")),
    ("icon-key", i18n.msg("frame_data.never_password", "Your Wi-Fi password")),
    ("icon-globe", i18n.msg(
        "frame_data.never_address", "The address of your frame on your network")),
    ("icon-pin", i18n.msg("frame_data.never_location", "Where you live")),
    ("icon-pencil", i18n.msg(
        "frame_data.never_text", "Free text from the frame itself")),
)
_NEVER_GUARD_LABEL = i18n.msg(
    "frame_data.never_guard_label", "Anything else is refused")
_NEVER_GUARD_DETAIL = i18n.msg(
    "frame_data.never_guard_detail",
    "A report may only hold numbers and short fixed words. The server drops a whole "
    "report that holds anything else.")

# Feedback a person writes on Home. The snapshot the server attaches is the
# fixed key list of companion/feedback_snapshot.py; each item names the keys
# it covers, and a test compares them with `feedback_snapshot.KEYS`.
FEEDBACK_RETENTION_MONTHS = round(feedback.FEEDBACK_RETENTION_DAYS * 12 / 365)


class FeedbackItem(NamedTuple):
    """One part of the frame state attached to a message: the snapshot
    `keys` it covers, its name and the decorative glyph of its row."""
    keys: tuple[str, ...]
    label: i18n.Message
    icon: str


FEEDBACK_ITEMS = (
    FeedbackItem(("battery_percent",),
                 i18n.msg("frame_data.feedback_battery", "Battery level"), "icon-battery"),
    FeedbackItem(("last_checkin_at",),
                 i18n.msg("frame_data.feedback_contact", "Last contact"), "icon-calendar"),
    FeedbackItem(("firmware_version",),
                 i18n.msg("frame_data.feedback_software", "Software version"),
                 "icon-nav-update"),
    FeedbackItem(("crashes_24h", "failed_wakes_24h", "update_failed"),
                 i18n.msg("frame_data.feedback_problems", "Recent problems"), "icon-warning"),
)
_FEEDBACK_MESSAGE_LABEL = i18n.msg("frame_data.feedback_message_label", "Your message")
# The paragraph of the group; "%d" takes FEEDBACK_RETENTION_MONTHS.
_FEEDBACK_PARAGRAPH = i18n.msg(
    "frame_data.feedback_paragraph",
    "Your message goes to the SkyPane team with a short snapshot of your frame: "
    "battery level, last contact, software version and recent problems. Your Wi-Fi "
    "name, network details and location are never attached. Messages are kept for "
    "%d months. Only the people who run SkyPane can read them.")
_FEEDBACK_NEVER_LABEL = i18n.msg("frame_data.feedback_never_label", "Never attached")
_FEEDBACK_NEVER_DETAIL = i18n.msg(
    "frame_data.feedback_never_detail",
    "Your Wi-Fi name, network details and location.")
_FEEDBACK_DELETE_LABEL = i18n.msg(
    "frame_data.feedback_delete_label", "Deleted with your account")
_FEEDBACK_DELETE_DETAIL = i18n.msg(
    "frame_data.feedback_delete_detail",
    "Deleting your account deletes the messages you sent. The backups follow as "
    "they roll over.")

_SEEN_RUNNER_LABEL = i18n.msg(
    "frame_data.seen_runner_label", "The person who runs SkyPane")
_SEEN_RUNNER_DETAIL = i18n.msg(
    "frame_data.seen_runner_detail",
    "Sees every value, in detail, on a private console.")
_SEEN_HOUSEHOLD_LABEL = i18n.msg(
    "frame_data.seen_household_label",
    "You and the people you share the frame with")
_SEEN_HOUSEHOLD_DETAIL = i18n.msg(
    "frame_data.seen_household_detail",
    "See the battery level, and a short sentence when something seems wrong. "
    "Nothing more.")
_SEEN_NOBODY_LABEL = i18n.msg("frame_data.seen_nobody_label", "Nobody else")
_SEEN_NOBODY_DETAIL = i18n.msg(
    "frame_data.seen_nobody_detail",
    "Nothing is passed on to other companies or services. The values stay on the "
    "server SkyPane runs on, which is rented from a hosting company.")

_COPY_BACKUP_LABEL = i18n.msg("frame_data.copy_backup_label", "Nightly backups")
_COPY_BACKUP_DETAIL = i18n.msg(
    "frame_data.copy_backup_detail",
    "They hold these values for as long as a copy lasts. The newest %d stay on the "
    "server. A copy is also pulled each night to a private computer of the person who "
    "runs SkyPane, which keeps older ones for a limited time.")
_COPY_ARCHIVE_LABEL = i18n.msg(
    "frame_data.copy_archive_label", "Removed or handed-over frames")
_COPY_ARCHIVE_DETAIL = i18n.msg(
    "frame_data.copy_archive_detail",
    "When a frame is removed or given to someone else, a copy of its history is kept "
    "so it can be restored. These copies have no end date.")
_COPY_WEB_LABEL = i18n.msg("frame_data.copy_web_label", "Web server log")
_COPY_WEB_DETAIL = i18n.msg(
    "frame_data.copy_web_detail",
    "It records each request with the internet address it came from and the values "
    "sent in its headers, such as the battery level and the software version. The "
    "health report and the wake timings are left out. Only the person who runs "
    "SkyPane can read it. It is rolled over at a fixed size and only the newest files "
    "are kept.")
_COPY_APP_LABEL = i18n.msg("frame_data.copy_app_label", "Server log")
_COPY_APP_DETAIL = i18n.msg(
    "frame_data.copy_app_detail",
    "It notes the battery level, software version, restart reason, Wi-Fi signal "
    "strength and update result of each wake, and nothing else from the report. Only "
    "the person who runs SkyPane can read it. The system's log service rolls it over "
    "by size.")


def _item_row(item):
    """One reported item: its name, then its purpose and, in a tinted box
    below it, how long it is kept."""
    retention = i18n.t(item.retention)
    if item.days:
        retention = retention % int(item.days)
    detail_html = '%s<span class="frame-data-kept">%s</span>' % (
        layout.escape_html(i18n.t(item.purpose)), layout.escape_html(retention))
    return ui_groups.row(i18n.t(item.label), detail_html=detail_html, icon=item.icon)


def _plain_rows(triples):
    """Rows of (icon id, label, detail); a None detail is a label only."""
    return "".join(
        ui_groups.row(
            i18n.t(label), detail=i18n.t(detail) if detail else "", icon=icon)
        for icon, label, detail in triples)


def _back_link_html():
    return (
        '<p class="credits-back credits-back--top"><a class="text-link" href="%s">'
        '%s%s</a></p>' % (
            layout.escape_html(ACCOUNT_ROUTE), layout.icon_html("icon-chevron-left", 20),
            layout.escape_html(i18n.t(_BACK_TEXT))))


def _items_group(items, label, label_id, label_icon):
    return ui_groups.group(
        "".join(_item_row(item) for item in items), label=i18n.t(label), label_id=label_id,
        label_icon=label_icon, extra_class=GROUP_CLASS)


def _copies_rows():
    backup = i18n.t(_COPY_BACKUP_DETAIL) % int(BACKUP_COPIES_KEPT)
    rows = (
        ("icon-cloud-upload", _COPY_BACKUP_LABEL, backup),
        ("icon-undo", _COPY_ARCHIVE_LABEL, i18n.t(_COPY_ARCHIVE_DETAIL)),
        ("icon-globe", _COPY_WEB_LABEL, i18n.t(_COPY_WEB_DETAIL)),
        ("icon-server", _COPY_APP_LABEL, i18n.t(_COPY_APP_DETAIL)))
    return "".join(
        ui_groups.row(i18n.t(label), detail=detail, icon=icon)
        for icon, label, detail in rows)


def _feedback_group():
    """The group that says what a feedback message carries, how long it is
    kept and who reads it."""
    paragraph = i18n.t(_FEEDBACK_PARAGRAPH) % int(FEEDBACK_RETENTION_MONTHS)
    rows = (
        ui_groups.row(i18n.t(_FEEDBACK_MESSAGE_LABEL), detail=paragraph, icon="icon-message")
        + "".join(
            ui_groups.row(i18n.t(item.label), icon=item.icon) for item in FEEDBACK_ITEMS)
        + _plain_rows((
            ("icon-shield", _FEEDBACK_NEVER_LABEL, _FEEDBACK_NEVER_DETAIL),
            ("icon-close", _FEEDBACK_DELETE_LABEL, _FEEDBACK_DELETE_DETAIL))))
    return ui_groups.group(
        rows, label=i18n.t(_FEEDBACK_GROUP), label_id="frame-data-feedback",
        label_icon="icon-message", extra_class=GROUP_CLASS)


def render(back=True):
    """The page body for the request language set through prefs. `back`
    adds the link back to Account, for a signed-in person only."""
    never_rows = _plain_rows(
        [(icon, label, None) for icon, label in NEVER_SENT]
        + [("icon-shield", _NEVER_GUARD_LABEL, _NEVER_GUARD_DETAIL)])
    seen_rows = _plain_rows((
        ("icon-person", _SEEN_RUNNER_LABEL, _SEEN_RUNNER_DETAIL),
        ("icon-nav-home", _SEEN_HOUSEHOLD_LABEL, _SEEN_HOUSEHOLD_DETAIL),
        ("icon-shield", _SEEN_NOBODY_LABEL, _SEEN_NOBODY_DETAIL)))
    title = i18n.t(FRAME_DATA_TITLE)
    title_html = (_back_link_html() if back else "") + '<h1 class="page-title">%s</h1>' % layout.escape_html(title)
    return (
        layout.page_header(
            title, purpose=i18n.t(FRAME_DATA_PURPOSE), title_html=title_html)
        + _items_group(WAKE_ITEMS, _WAKE_GROUP, "frame-data-wake", "icon-upload")
        + _items_group(HEALTH_ITEMS, _HEALTH_GROUP, "frame-data-health", "icon-nav-health")
        + _feedback_group()
        + ui_groups.group(
            never_rows, label=i18n.t(_NEVER_GROUP), label_id="frame-data-never",
            label_icon="icon-shield", extra_class=GROUP_CLASS)
        + ui_groups.group(
            seen_rows, label=i18n.t(_SEEN_GROUP), label_id="frame-data-seen",
            label_icon="icon-eye", extra_class=GROUP_CLASS)
        + ui_groups.group(
            _copies_rows(), label=i18n.t(_COPIES_GROUP), label_id="frame-data-copies",
            label_icon="icon-server", extra_class=GROUP_CLASS)
        + ui_groups.group_panel(
            '<p class="text-label">%s</p><p class="text-label">%s</p>'
            '<p class="text-label">%s</p>' % (
                layout.escape_html(i18n.t(_FOOTER)),
                layout.escape_html(i18n.t(_DELETE) % int(BACKUP_COPIES_KEPT)),
                layout.escape_html(i18n.t(_CONTACT) % CONTACT_ADDRESS))))
