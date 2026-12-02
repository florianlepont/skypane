# SPDX-License-Identifier: AGPL-3.0-only
"""The plain-language note Home shows when the frame had trouble lately.

One calm sentence and one tip, both fixed texts chosen by
`companion/diag_plain.py`; nothing from a frame's reports (no code, figure,
step name or time) is ever printed. It is an informational docked toast with
no link, no button and no script, shown beside the frame's own notification
only by the caller's choice: Home adds it when that notification is absent.
"""
import companion.diag_plain as diag_plain
import companion.i18n as i18n
import companion.layout as layout
from companion.layout import escape_html


def note_html(ctx):
    """The note for `ctx`'s frame, or "" when its last few days of reports
    say nothing worth telling."""
    state = diag_plain.plain_state(ctx.state_dir, ctx.now)
    if state is None:
        return ""
    tip = '<span class="home-notice__tip">%s</span>' % escape_html(i18n.t(state.tip))
    return layout.toast_html(
        i18n.t(state.sentence), tone=layout.TOAST_TONE_INFO, role="", docked=True,
        extra_html=tip, extra_class="home-notice home-diag", glyph="icon-info")
