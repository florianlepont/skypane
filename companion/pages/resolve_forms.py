# SPDX-License-Identifier: AGPL-3.0-only
"""The resolve and lightbox forms the Airlines page and the Health page's resolve dialog share.

Holds the one shared `<dialog>` (the airline sheet, the name and artwork steps of the resolve
flow, the replace-artwork zone and the manual-name delete form), the forms and controls it is
built from (the sighting context, the name form with its datalist, the aircraft-type control, the
upload form with its drag-and-drop frame and constraint list), and the `data-view-panel-*`
attribute vocabulary that `companion/static/panel-lookup.js` reads. `companion/pages/airlines_page.py`
renders the same forms in its page; `companion/resolve_dialog.py` emits the dialog for another
page. This module imports neither of them: it depends only on the lower layout, i18n and sheet
modules, so any page can take the forms from here.
"""
import companion.i18n as i18n
from companion.layout import escape_html

UPLOAD_CONSTRAINTS = (
    i18n.msg("airlines.constraint_transparent_png", "Transparent PNG"),
    i18n.msg("airlines.constraint_min_width", "At least 1200 px wide"),
    i18n.msg("airlines.constraint_landscape", "Landscape"),
)


def _upload_constraints_html():
    """The compact list of what the picture must be."""
    return '<ul class="upload-constraints">%s</ul>' % "".join(
        "<li>%s</li>" % escape_html(i18n.t(text)) for text in UPLOAD_CONSTRAINTS)
