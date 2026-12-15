# SPDX-License-Identifier: AGPL-3.0-only
"""The document every page of the getting-started wizard sits in: the brand
line, the step bar with "Step N of 8", then the page. No navigation bar: the
person is not in the site yet, and the wizard leads one page at a time.

The first parts of the bar are the frame's own Wi-Fi pages, which the frame
served before the person reached this site; they show as done. Pure markup.
"""
from companion import i18n, layout, prefs
from companion.ui import base as ui_base

TOTAL_STEPS = 8
STEP_OF = i18n.msg("wizard.step_of", "Step %d of %d")

_TEMPLATE = (
    "<!DOCTYPE html>\n"
    '<html lang="{lang}" data-ui-theme="{ui_theme}">\n'
    "<head>\n"
    '<meta charset="utf-8">\n'
    "{head_meta}\n"
    "<title>{title} - {site_title}</title>\n"
    '<link rel="stylesheet" href="/static/style.css">\n'
    "{favicon_link}\n"
    "</head>\n"
    "<body>\n"
    '<main class="wizard-shell">\n'
    "{chrome}\n"
    "{body}\n"
    "</main>\n"
    "</body>\n"
    "</html>\n"
)


def _chrome_html(step):
    """The brand line and the step bar for step `step` (1 to TOTAL_STEPS)."""
    parts = "".join(
        '<span%s></span>' % (' class="is-done"' if k <= step else "")
        for k in range(1, TOTAL_STEPS + 1))
    return (
        '<p class="wizard-brand">%s<span>%s</span></p>'
        '<div class="wizard-progress">'
        '<div class="wizard-steps" aria-hidden="true">%s</div>'
        '<p class="wizard-step-no">%s</p></div>'
    ) % (
        layout.logo_mark_html(26), layout.escape_html(ui_base.SITE_TITLE), parts,
        layout.escape_html(i18n.t(STEP_OF) % (step, TOTAL_STEPS)))


def page_head_html(title, subtitle):
    """The page's title and its one muted line."""
    return (
        '<header class="wizard-head"><h1 class="page-title">%s</h1>'
        '<p class="text-body">%s</p></header>'
    ) % (layout.escape_html(title), layout.escape_html(subtitle))


def document(title, body, step, ui_theme="auto"):
    """The whole wizard document for a page titled `title` (already
    translated) at step `step`, around `body` (already safe markup)."""
    theme = ui_theme if ui_theme in layout.UI_THEME_CHOICES else "auto"
    return _TEMPLATE.format_map({
        "lang": layout.escape_html(prefs.current_lang()),
        "ui_theme": layout.escape_html(theme),
        "head_meta": ui_base.head_meta_html(theme),
        "title": layout.escape_html(title),
        "site_title": layout.escape_html(ui_base.SITE_TITLE),
        "favicon_link": ui_base.FAVICON_LINK_HTML,
        "chrome": _chrome_html(step),
        "body": body,
    })
