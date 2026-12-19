# SPDX-License-Identifier: AGPL-3.0-only
"""Home's card for a frame that shows photos: the usual flight card drawn
empty until the frame has photos to show.

The card keeps the flight card's section, heading id and orientation classes,
so it sits where the flight card sits and `freshness.js` swaps it in place.
The picture slot is an empty mat in the frame's own shape with one short
line; beside it a "Photos" pill in the flight badge's style and a line saying
uploads are coming. Every text is a fixed translated string.
"""
import companion.device_scope as device_scope
import companion.i18n as i18n
import companion.layout as layout
from companion.layout import escape_html
from companion.pages import home_flight_card

EMPTY_TEXT = i18n.msg("home.photo_empty_text", "This frame will show your photos")
EMPTY_LABEL = i18n.msg("home.photo_empty_label", "No photo yet")
PILL_TEXT = i18n.msg("home.photo_pill", "Photos")
COMING_SOON_TEXT = i18n.msg("home.photo_coming_soon", "Uploading photos is coming soon.")


def card_html(ctx):
    """The empty photo card for the frame in scope. `ctx` is accepted like
    the flight card's builder; the card reads nothing from it."""
    del ctx
    profile = device_scope.profile_for(device_scope.current_device())
    landscape = profile.width > profile.height
    css = "home-flight home-flight--%s reveal" % ("landscape" if landscape else "portrait")
    picture = (
        '<figure class="preview-frame"><div class="preview-frame__image photo-empty" '
        'role="img" aria-label="%s"%s><div class="photo-empty__mat">%s'
        '<span class="photo-empty__text">%s</span></div></div></figure>'
    ) % (
        escape_html(i18n.t(EMPTY_LABEL)), device_scope.frame_shape_attr(profile),
        layout.icon_html("icon-picture", 24, "photo-empty__icon"),
        escape_html(i18n.t(EMPTY_TEXT)))
    meta = (
        '<div class="home-flight__meta"><span class="home-flight__badge">%s%s</span>'
        '<div class="home-flight__details">%s</div></div>'
    ) % (
        layout.icon_html("icon-picture", 16), escape_html(i18n.t(PILL_TEXT)),
        escape_html(i18n.t(COMING_SOON_TEXT)))
    return (
        '<section class="%s" aria-labelledby="%s"><h2 class="visually-hidden" id="%s">%s</h2>'
        '<div class="home-flight__picture">%s</div>%s</section>'
    ) % (
        css, home_flight_card.HEADING_ID, home_flight_card.HEADING_ID,
        escape_html(i18n.t(PILL_TEXT)), picture, meta)
