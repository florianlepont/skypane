# SPDX-License-Identifier: AGPL-3.0-only
"""The promotion history of the release policy page: one row per promotion with
its version, who promoted it, how it ended and when. Console only (960px and
up); the phone page does not list it."""
from companion import i18n, release_history
from companion.ui import (
    components as ui_components, console_only, groups as ui_groups, time as ui_time)
from companion.ui.base import escape_html
_LABEL = i18n.msg("release_policy.history_label", "Promotion history")
_BY = i18n.msg("release_policy.history_by", "Promoted by %s")
_CURRENT = i18n.msg("release_policy.history_current", "current")
_REPLACED = i18n.msg("release_policy.history_replaced", "replaced by %s")
_STOPPED = i18n.msg("release_policy.history_stopped", "stopped")
_CRITICAL = i18n.msg("release_policy.history_critical", "Critical")


def _ending(promotion):
    if promotion.end == release_history.END_REPLACED and promotion.replaced_by:
        return i18n.t(_REPLACED) % promotion.replaced_by
    if promotion.end == release_history.END_STOPPED:
        return i18n.t(_STOPPED)
    return i18n.t(_CURRENT)


def _row(promotion):
    label = '<span class="mono">%s</span>' % escape_html(promotion.version)
    if promotion.critical:
        label += " " + ui_components.pill_html(i18n.t(_CRITICAL), tone="warn")
    detail = " · ".join(
        part for part in (
            i18n.t(_BY) % promotion.by if promotion.by else "", _ending(promotion)) if part)
    return ui_groups.row(
        label_html=label, detail=detail, value_html=ui_time.absolute_time_html(promotion.at))


def history_html(hardware_type, history):
    """The history section of one type; "" with no promotion on record."""
    if not history:
        return ""
    group = ui_groups.group(
        "".join(_row(promotion) for promotion in history), i18n.t(_LABEL),
        "release-history-label-%s" % hardware_type, "release-history")
    return console_only.wrap_html("div", "release-history-wrap", group)
