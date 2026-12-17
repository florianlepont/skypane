# SPDX-License-Identifier: AGPL-3.0-only
"""The document every page of the getting-started wizard sits in: the brand
line, the step bar with the Back link and "Step N of 8", then the page. No navigation bar: the
person is not in the site yet, and the wizard leads one page at a time.

The first parts of the bar are the frame's own Wi-Fi pages, which the frame
served before the person reached this site; they show as done. Pure markup.
"""
from companion import i18n, layout, prefs
from companion.ui import base as ui_base

TOTAL_STEPS = 8
STEP_OF = i18n.msg("wizard.step_of", "Step %d of %d")
BACK = i18n.msg("wizard.back", "Back")

_BACK_ICON = (
    '<svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" '
    'focusable="false"><path d="M10 3.5 L5.5 8 L10 12.5"></path></svg>')

_TEMPLATE = (
    "<!DOCTYPE html>\n"
    '<html lang="{lang}" data-ui-theme="{ui_theme}">\n'
    "<head>\n"
    '<meta charset="utf-8">\n'
    "{head_meta}\n"
    "{refresh}"
    "<title>{title} - {site_title}</title>\n"
    '<link rel="stylesheet" href="/static/style.css">\n'
    "{styles}"
    "{favicon_link}\n"
    "{scripts}"
    "</head>\n"
    "<body>\n"
    '<main class="wizard-shell{shell_class}">\n'
    "{chrome}\n"
    "{body}\n"
    "</main>\n"
    "</body>\n"
    "</html>\n"
)


def _back_html(back_href):
    """The "Back" link to the previous page, or an empty placeholder that
    keeps "Step N of 8" on the right."""
    if back_href is None:
        return "<span></span>"
    return '<a class="wizard-back" href="%s">%s%s</a>' % (
        layout.escape_html(back_href), _BACK_ICON, layout.escape_html(i18n.t(BACK)))


def _chrome_html(step, back_href):
    """The brand line, the step bar for step `step` (1 to TOTAL_STEPS) and
    the row under it: the Back link, then "Step N of 8"."""
    parts = "".join(
        '<span%s></span>' % (' class="is-done"' if k <= step else "")
        for k in range(1, TOTAL_STEPS + 1))
    return (
        '<p class="wizard-brand">%s<span>%s</span></p>'
        '<div class="wizard-progress">'
        '<div class="wizard-steps" aria-hidden="true">%s</div>'
        '<div class="wizard-nav">%s<p class="wizard-step-no">%s</p></div></div>'
    ) % (
        layout.logo_mark_html(26), layout.escape_html(ui_base.SITE_TITLE), parts,
        _back_html(back_href), layout.escape_html(i18n.t(STEP_OF) % (step, TOTAL_STEPS)))


def page_head_html(title, subtitle):
    """The page's title and its one muted line."""
    return (
        '<header class="wizard-head"><h1 class="page-title">%s</h1>'
        '<p class="text-body">%s</p></header>'
    ) % (layout.escape_html(title), layout.escape_html(subtitle))


def document(title, body, step, ui_theme="auto", back_href=None, refresh_s=None,
             scripts=(), styles=(), shell_class="", refresh_url=None):
    """The whole wizard document for a page titled `title` (already
    translated) at step `step`, around `body` (already safe markup), with a
    Back link to `back_href` unless it is None; a page that waits on the
    frame reloads itself every `refresh_s` seconds, or goes to the fixed
    address `refresh_url` after them. `scripts` and `styles`
    are the page's own fixed static addresses, deferred scripts in order;
    `shell_class` is one fixed modifier class of the page's column."""
    theme = ui_theme if ui_theme in layout.UI_THEME_CHOICES else "auto"
    return _TEMPLATE.format_map({
        "lang": layout.escape_html(prefs.current_lang()),
        "ui_theme": layout.escape_html(theme),
        "head_meta": ui_base.head_meta_html(theme),
        "refresh": "" if refresh_s is None else (
            '<meta http-equiv="refresh" content="%d%s">\n' % (
                int(refresh_s),
                "" if refresh_url is None else ";url=" + layout.escape_html(refresh_url))),
        "title": layout.escape_html(title),
        "site_title": layout.escape_html(ui_base.SITE_TITLE),
        "favicon_link": ui_base.FAVICON_LINK_HTML,
        "styles": "".join(
            '<link rel="stylesheet" href="%s">\n' % layout.escape_html(href) for href in styles),
        "scripts": "".join(
            '<script src="%s" defer></script>\n' % layout.escape_html(src) for src in scripts),
        "shell_class": " " + layout.escape_html(shell_class) if shell_class else "",
        "chrome": _chrome_html(step, back_href),
        "body": body,
    })
