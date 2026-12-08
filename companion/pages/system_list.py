# SPDX-License-Identifier: AGPL-3.0-only
"""The System view as a compact list of expandable rows, for the Console desktop.

One native `<details>` per System tile: the summary names the block (a 14px decorative icon,
its label, its state in words and its headline) and the body is the block's topic card, so a
click, Enter or Space opens the detail with no script. A block that needs attention is open
on first view. The list is Console-only markup: hidden everywhere except under the Console
sheet from 960px, where the tiles and the topic groups it repeats are the ones hidden; it takes
part in the page opening in their place (the `reveal` class). The cards in the bodies drop their
ids, so the page keeps one element per id.

Every text is escaped; the card markup is the caller's own already-safe markup.
"""
from companion import health_rows, i18n
from companion.layout import escape_html
from companion.pages import system_cards
from companion.ui import console_only
from companion.ui.base import icon_html

ICON_SIZE = 14
_OPEN_STATES = ("warn", "error")


def _summary_html(tile, state):
    """The cells of a row's one line: icon, name, state word and headline."""
    word = i18n.t(health_rows.STATE_WORDS[state])
    return (
        '<span class="system-list__icon" aria-hidden="true">%s</span>'
        '<span class="system-list__name">%s</span>'
        '<span class="system-list__state">%s</span>'
        '<span class="system-list__value">%s</span>'
    ) % (icon_html(tile.icon, ICON_SIZE), escape_html(tile.label), escape_html(word),
         escape_html(tile.value))


def _body_html(key, card_html):
    """The block's card with its id removed: the one id of a single card, or the ids of
    each card of a topic that holds several."""
    if (system_cards.CARD_ID_FORMAT % key) in card_html:
        return system_cards.without_card_id(key, card_html)
    return system_cards.strip_card_ids(card_html)


def _row_html(tile, card_html):
    state = health_rows.resolved_state(tile.state)
    summary = _summary_html(tile, state)
    if card_html is None:
        return ('<div class="system-list__row system-list__row--bare" data-topic="%s" '
                'data-state="%s"><div class="system-list__head">%s</div></div>') % (
                    escape_html(tile.key), state, summary)
    return (
        '<details class="system-list__row" data-topic="%s" data-state="%s"%s>'
        '<summary class="system-list__head">%s</summary><div class="system-list__body">%s</div>'
        '</details>'
    ) % (escape_html(tile.key), state, " open" if state in _OPEN_STATES else "", summary,
         _body_html(tile.key, card_html))


def list_html(tiles, cards):
    """The list for `tiles` (`health_page.SystemTile`) with the bodies in `cards`
    (`(key, label, card_html)` as `system_cards.topics` returns them); "" when there are no
    tiles."""
    if not tiles:
        return ""
    by_key = {key: card_html for key, _label, card_html in cards}
    rows = "".join(_row_html(tile, by_key.get(tile.key)) for tile in tiles)
    return console_only.wrap_html("div", "system-list reveal", rows)
