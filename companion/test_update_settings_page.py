# SPDX-License-Identifier: AGPL-3.0-only
"""The Updates part of a frame's Frame settings page as served, in English and
French: the version the frame runs, how its last installation ended, the
automatic-updates switch and the card for an update that waits for the owner or
installs at the next wake. There is no way to postpone an update. The page also
works with scripts blocked: its switch and its Install button are plain forms.
"""
import re

import pytest

import update_settings_support as uss
from companion_markup import parse_html

PAGE = "/frame-settings"
ACTION_PREFIX = "/update-settings/"


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    yield built
    built.server.stop()


def _page(rig, who="owner", lang=None, device_id=None):
    status, _headers, body = rig.get(who, rig.path(PAGE, device_id), lang=lang)
    assert status == 200, body[:300]
    return body, parse_html(body)


def _switch(tree):
    switches = tree.select("button.switch")
    assert len(switches) == 1
    return switches[0]


def _visible(tree):
    return " ".join(tree.text().split())


# --- the heading and the running version -------------------------------------------------


def test_the_page_is_headed_frame_settings_and_names_no_software_page(rig):
    _body, tree = _page(rig)
    assert [h.text().strip() for h in tree.select("h1")] == ["Frame settings"]
    assert "Software page" not in _visible(tree)


def test_the_page_states_the_version_the_frame_runs_in_mono(rig):
    _body, tree = _page(rig)
    assert "Installed version" in _visible(tree)
    assert [m.text() for m in tree.select(".mono") if m.text() == uss.OLD]


def test_a_frame_that_has_not_reported_a_version_says_so(rig):
    rig.write_report({})
    _body, tree = _page(rig)
    assert "Not reported yet" in _visible(tree)
    assert not [m for m in tree.select(".mono") if m.text().startswith("fw-v")]


# --- the last installation ---------------------------------------------------------------


def _installed_row(tree):
    (row,) = [
        r for r in tree.select("li.row")
        if r.select(".row__label") and r.select_one(".row__label").text() == "Installed version"]
    return row


def test_a_frame_that_never_installed_has_no_result_to_show(rig):
    _body, tree = _page(rig)
    text = _visible(tree)
    row = _installed_row(tree)
    assert not row.select(".row__detail") and not row.select(".banner__pill")
    assert "Last install" not in text and "Last installation" not in text
    assert "did not complete" not in text and "stays on" not in text


def test_a_successful_installation_is_one_row_with_the_version_and_a_badge(rig):
    rig.write_report({uss.OWNED_MAC: (uss.NEW, [uss.event(2, "installed", uss.NEW)])})
    _body, tree = _page(rig)
    row = _installed_row(tree)
    assert row.select_one(".row__detail").text().startswith("Last install on ")
    assert [m.text() for m in row.select(".row__value .mono")] == [uss.NEW]
    assert row.select_one(".row__value .banner__pill").text() == "Succeeded"
    assert "Last installation" not in _visible(tree)


def test_the_one_row_reads_in_french(rig):
    rig.write_report({uss.OWNED_MAC: (uss.NEW, [uss.event(2, "installed", uss.NEW)])})
    _body, tree = _page(rig, lang="fr")
    (row,) = [
        r for r in tree.select("li.row")
        if r.select(".row__label") and r.select_one(".row__label").text() == "Version installée"]
    assert row.select_one(".row__detail").text().startswith("Dernière installation le ")
    assert row.select_one(".row__value .banner__pill").text() == "Réussie"


def test_install_automatically_keeps_its_own_row_with_a_short_caption(rig):
    _body, tree = _page(rig)
    (row,) = [
        r for r in tree.select("li.row")
        if r.select(".row__label") and r.select_one(".row__label").text() == "Install automatically"]
    assert row.select_one(".row__detail").text() == (
        "Installs the recommended version at the next allowed wake.")
    assert row.select_one('button[role="switch"]')
    assert not row.select(".mono")


def test_a_failed_installation_says_the_frame_stays_on_its_version(rig):
    rig.write_report({uss.OWNED_MAC: (uss.OLD, [uss.event(2, "fail-hash", uss.NEW)])})
    _body, tree = _page(rig)
    text = _visible(tree)
    assert "The update to %s did not complete" % uss.NEW in text
    assert "Your frame stays on %s" % uss.OLD in text
    row = _installed_row(tree)
    assert row.select_one(".row__value .banner__pill").text() == "Failed"
    assert [m.text() for m in row.select(".row__value .mono")] == [uss.OLD]
    assert tree.select(".toast")


def test_a_rolled_back_installation_reads_the_same_way(rig):
    rig.write_report({uss.OWNED_MAC: (uss.OLD, [uss.event(2, "rollback", uss.NEW)])})
    _body, tree = _page(rig)
    text = _visible(tree)
    assert "The update to %s was rolled back" % uss.NEW in text
    assert "Your frame stays on %s" % uss.OLD in text


# --- the switch --------------------------------------------------------------------------


def test_automatic_updates_are_on_for_a_frame_that_never_chose(rig):
    _body, tree = _page(rig)
    switch = _switch(tree)
    assert switch.attrs["role"] == "switch"
    assert switch.attrs["aria-checked"] == "true"
    assert "Install automatically" in _visible(tree)


def test_an_ask_me_frame_shows_the_switch_off(rig):
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    assert _switch(tree).attrs["aria-checked"] == "false"
    assert "stays offered on this page" in _visible(tree)
    assert "Updates" in [h.text().strip() for h in tree.select("h2")]


def test_an_unknown_stored_mode_reads_as_off(rig):
    import json
    import os
    path = os.path.join(rig.frame_dir, "device_config.json")
    with open(path, "w") as fh:
        json.dump({"update_mode": "sometimes"}, fh)
    _body, tree = _page(rig)
    assert _switch(tree).attrs["aria-checked"] == "false"


def test_the_switch_is_a_form_that_posts_the_opposite_mode_to_this_frame(rig):
    body, tree = _page(rig)
    form = [f for f in tree.select("form") if f.select("button.switch")][0]
    assert form.attrs["action"] == rig.path("/update-settings/mode")
    assert form.attrs["method"] == "post"
    modes = [i.attrs["value"] for i in form.select("input") if i.attrs.get("name") == "mode"]
    assert modes == ["ask"]
    assert [i for i in form.select("input") if i.attrs.get("name") == "csrf_token"]
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    form = [f for f in tree.select("form") if f.select("button.switch")][0]
    assert [i.attrs["value"] for i in form.select("input") if i.attrs.get("name") == "mode"] \
        == ["auto"]


def test_the_switch_carries_an_accessible_name(rig):
    _body, tree = _page(rig)
    switch = _switch(tree)
    label_id = switch.attrs["aria-labelledby"]
    labels = [n for n in tree.select("span") if n.attrs.get("id") == label_id]
    assert labels and labels[0].text().strip() == "Install automatically"


# --- the card ----------------------------------------------------------------------------


def _card(tree):
    cards = tree.select(".update-cta")
    assert len(cards) == 1
    return cards[0]


def test_with_nothing_promoted_there_is_no_card(rig):
    _body, tree = _page(rig)
    assert not tree.select(".update-cta")


def test_an_ask_me_frame_sees_the_promoted_release_with_its_notes_and_install(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    card = _card(tree)
    assert "Update available" in card.text()
    assert uss.NEW in card.text() and "Wi-Fi reading and a clearer health log" in card.text()
    forms = card.select("form")
    assert len(forms) == 1
    assert forms[0].attrs["action"] == rig.path("/update-settings/accept")
    assert [i.attrs["value"] for i in forms[0].select("input") if i.attrs.get("name") == "version"] \
        == [uss.NEW]
    button = forms[0].select_one("button")
    assert button.attrs["type"] == "submit" and uss.NEW in button.attrs["aria-label"]


def test_the_card_has_no_later_choice_and_no_postponement_anywhere(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    for lang in (None, "fr"):
        body, _tree = _page(rig, lang=lang)
        # The dialogs of the Frame group (leave, remove this frame) say "again later".
        lowered = re.sub(r"<dialog.*?</dialog>", "", body, flags=re.S).lower()
        for word in ("later", "postpone", "plus tard", "reporter", "reporté", "1 day", "30 days"):
            assert word not in lowered, word


def test_the_administrators_summary_is_not_on_the_owner_card_in_either_language(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    for lang, summary in ((None, uss.SUMMARY_EN), ("fr", uss.SUMMARY_FR)):
        body, tree = _page(rig, lang=lang)
        assert summary not in _card(tree).text()
        assert not tree.select(".update-card__summary")
        assert summary not in body


def test_an_accepted_release_reads_as_installing_at_the_next_wake(rig):
    rig.promote()
    rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)
    _body, tree = _page(rig)
    card = _card(tree)
    text = " ".join(card.text().split())
    assert uss.NEW in text
    assert "will install it at the next wake, outside quiet hours and with enough battery" in text
    assert [f.attrs["action"] for f in card.select("form")] == [
        rig.path("/update-settings/cancel")]


def test_an_accepted_release_offers_a_cancel_form_that_names_the_version(rig):
    rig.promote()
    rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)
    _body, tree = _page(rig)
    forms = _card(tree).select("form")
    assert len(forms) == 1
    assert forms[0].attrs["method"] == "post"
    assert forms[0].attrs["action"] == rig.path("/update-settings/cancel")
    names = {i.attrs.get("name"): i.attrs.get("value") for i in forms[0].select("input")}
    assert names["version"] == uss.NEW and names["csrf_token"]
    button = forms[0].select_one("button")
    assert button.attrs["type"] == "submit" and button.text().strip() == "Cancel"
    assert uss.NEW in button.attrs["aria-label"]


def test_an_automatic_frame_has_no_cancel_because_it_accepted_nothing(rig):
    rig.promote()
    _body, tree = _page(rig)
    assert not _card(tree).select("form") and not _card(tree).select("button")


def test_an_accepted_release_that_is_important_has_no_cancel(rig):
    rig.promote(critical=True)
    rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)
    _body, tree = _page(rig)
    assert not _card(tree).select("form")


def test_the_cancel_is_named_in_french(rig):
    rig.promote()
    rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)
    _body, tree = _page(rig, lang="fr")
    button = _card(tree).select_one("form button")
    assert button.text().strip() == "Annuler"
    assert uss.NEW in button.attrs["aria-label"] and "Annuler" in button.attrs["aria-label"]


def test_an_automatic_frame_reads_the_same_sentence(rig):
    rig.promote()
    _body, tree = _page(rig)
    text = " ".join(_card(tree).text().split())
    assert "will install it at the next wake, outside quiet hours and with enough battery" in text


def test_quiet_hours_are_named_when_they_hold_the_install(rig):
    rig.promote()
    rig.save_config(
        quiet_hours_enabled=True, quiet_hours_start="00:00", quiet_hours_end="23:59")
    _body, tree = _page(rig)
    text = " ".join(_card(tree).text().split())
    assert "when quiet hours end" in text


def test_a_critical_release_installs_without_asking_and_offers_no_button(rig):
    rig.promote(critical=True)
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    card = _card(tree)
    text = " ".join(card.text().split())
    assert "Important update" in text
    assert "without your approval at the next wake" in text
    assert "outside quiet hours and with enough battery" in text
    assert not card.select("form")


def test_a_critical_release_overrides_the_mode_and_never_offers_a_later_choice(rig):
    rig.promote(critical=True)
    for mode in ("ask", "auto"):
        rig.save_config(update_mode=mode)
        for lang in (None, "fr"):
            body, tree = _page(rig, lang=lang)
            card = _card(tree)
            assert not card.select("button") and not card.select("form")
            lowered = re.sub(r"<dialog.*?</dialog>", "", body, flags=re.S).lower()
            assert "later" not in lowered and "plus tard" not in lowered


def test_the_french_critical_card_says_when_it_installs(rig):
    rig.promote(critical=True)
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig, lang="fr")
    text = " ".join(_card(tree).text().split())
    assert "sans votre accord au prochain réveil" in text
    assert "hors heures calmes" in text and "batterie est suffisante" in text


def test_a_frame_already_on_the_promoted_release_shows_no_card(rig):
    rig.promote()
    rig.write_report({uss.OWNED_MAC: (uss.NEW, [])})
    _body, tree = _page(rig)
    assert not tree.select(".update-cta")


# --- the release notes -------------------------------------------------------------------


@pytest.fixture
def long_rig(tmp_path):
    built = uss.build(tmp_path, new_notes=uss.LONG_NOTES)
    built.promote()
    built.save_config(update_mode="ask")
    yield built
    built.server.stop()


def _closed_notes(card):
    details = card.select("details.update-notes")
    assert len(details) == 1 and "open" not in details[0].attrs
    return details[0]


def test_even_one_short_note_sits_behind_a_closed_whats_new_bar(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    notes = _closed_notes(_card(tree))
    assert notes.select_one("summary").text().strip() == "What's new"
    assert [li.text().strip() for li in notes.select("ul.update-notes__list > li")] \
        == ["Wi-Fi reading and a clearer health log"]
    # Nothing but the bar is outside the closed details: no note text in plain view.
    assert "Wi-Fi reading and a clearer health log" not in _visible_outside(notes, _card(tree))


def _visible_outside(details, card):
    """The card's text without the contents of its details element."""
    return " ".join(card.text().split()).replace(" ".join(details.text().split()), "")


def test_long_notes_are_all_behind_the_closed_bar_and_none_is_in_plain_view(long_rig):
    _body, tree = _page(long_rig)
    card = _card(tree)
    notes = _closed_notes(card)
    assert len(notes.select("ul.update-notes__list > li")) == len(uss.LONG_NOTES)
    outside = _visible_outside(notes, card)
    for note in uss.LONG_NOTES:
        assert note.split("\n")[0][:30] not in outside
    assert not card.select(".update-notes__more") and not card.select(".update-notes__title")
    assert not card.select(".update-card__summary")


def test_a_note_of_two_paragraphs_keeps_both_paragraphs(long_rig):
    _body, tree = _page(long_rig)
    paragraphs = [p.text().strip() for p in _card(tree).select("li p")]
    assert "The frame now keeps the last good picture while it checks for news." in paragraphs
    assert "If the network drops mid-way, it tries again at the next wake." in paragraphs


def test_release_notes_are_shown_as_text_never_as_markup(long_rig):
    body, tree = _page(long_rig)
    assert "<script>alert(1)</script>" not in body and "<b>bold</b>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "<b>bold</b>" in _card(tree).text()


def test_the_notes_title_and_disclosure_are_in_french_and_the_notes_keep_their_own_text(long_rig):
    _body, tree = _page(long_rig, lang="fr")
    card = _card(tree)
    assert card.select_one("details.update-notes summary").text().strip() == "Nouveautés"
    assert len(card.select("ul.update-notes__list > li")) == len(uss.LONG_NOTES)
    assert uss.SUMMARY_FR not in card.text()


def test_the_notes_also_show_on_the_pending_card(long_rig):
    long_rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)
    _body, tree = _page(long_rig)
    assert "Update on its way" in _card(tree).text()
    assert len(_card(tree).select("ul.update-notes__list > li")) == len(uss.LONG_NOTES)


def test_the_notes_also_show_on_the_important_card(tmp_path):
    rig = uss.build(tmp_path, new_notes=uss.LONG_NOTES)
    try:
        rig.promote(critical=True)
        rig.save_config(update_mode="ask")
        _body, tree = _page(rig)
        assert "Important update" in _card(tree).text()
        assert len(_card(tree).select("ul.update-notes__list > li")) == len(uss.LONG_NOTES)
    finally:
        rig.server.stop()


# --- the card's look ---------------------------------------------------------------------


def test_the_card_has_an_icon_badge_a_title_and_the_version_as_a_pill(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    card = _card(tree)
    assert "update-card--neutral" in card.attrs["class"]
    assert card.select_one(".update-card__badge svg")
    assert card.select_one(".update-card__badge").attrs.get("aria-hidden") == "true"
    assert card.select_one("h2.update-card__title").text().strip() == "Update available"
    pill = card.select_one(".update-card__version .banner__pill")
    assert pill.text().strip() == uss.NEW


def test_an_important_update_has_its_own_calm_tone_and_no_button(rig):
    rig.promote(critical=True)
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    card = _card(tree)
    assert "update-card--important" in card.attrs["class"]
    assert not card.select("form") and not card.select("button")


def test_the_helper_sentences_are_hints_on_the_whole_page(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    assert tree.select_one("p.page-header__purpose.text-hint")
    assert _card(tree).select_one("p.update-card__hint.text-hint")
    for label_id in ("frame-settings-frame", "update-updates", "frame-settings-data"):
        group = tree.select_one('section[aria-labelledby="%s"]' % label_id)
        assert "group-block--hints" in group.attrs["class"]


# --- French ------------------------------------------------------------------------------


def test_the_french_page_is_translated_and_typeset(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    rig.write_report({uss.OWNED_MAC: (uss.OLD, [uss.event(2, "fail-hash", uss.NEW)])})
    body, tree = _page(rig, lang="fr")
    text = _visible(tree)
    for expected in (
            "Réglages du cadre", "Mises à jour", "Installer automatiquement", "Version installée",
            "Échec", "Mise à jour disponible", "Installer"):
        assert expected in text, expected
    assert "La mise à jour vers %s n’a pas abouti" % uss.NEW in text
    assert "Install automatically" not in text and "Update available" not in text
    assert "Votre cadre reste sur %s" % uss.OLD in text


def test_every_french_string_of_the_page_follows_the_typography_rules():
    from companion import i18n_fr
    own = {k: v for k, v in i18n_fr.BY_ID.items() if k.startswith(("update_settings.", "frame_settings."))}
    assert own
    for key, text in own.items():
        assert "'" not in text, key
        assert not re.search(r"[^\u00a0\s\d][;:?!]", text), key
        assert not re.search(r" [;:?!]", text), key


def test_no_label_on_the_page_is_uppercase(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    for node in tree.select(".row__label") + tree.select("h1") + tree.select("h2"):
        text = node.text().strip()
        assert not (len(text) > 2 and text.isupper()), text


# --- the page works without scripts ------------------------------------------------------


def test_every_action_is_a_plain_form_with_the_anti_forgery_token(rig):
    rig.promote()
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig)
    forms = [f for f in tree.select("form") if ACTION_PREFIX in f.attrs["action"]]
    assert len(forms) == 2
    for form in forms:
        assert form.attrs["method"] == "post"
        assert [i for i in form.select("input") if i.attrs.get("name") == "csrf_token"]


# --- who sees it -------------------------------------------------------------------------


@pytest.mark.parametrize("who", ["co", "admin"])
def test_a_co_manager_and_an_administrator_see_the_same_page(rig, who):
    rig.promote()
    rig.save_config(update_mode="ask")
    _body, tree = _page(rig, who)
    assert "Update available" in _visible(tree)
    assert _switch(tree).attrs["aria-checked"] == "false"


def test_the_page_is_the_named_frames_not_another_frames(rig):
    rig.write_report({uss.OWNED_MAC: (uss.OLD, []), uss.OTHER_MAC: (uss.NEW, [])})
    _body, tree = _page(rig)
    assert uss.NEW not in _visible(tree)
    _body, tree = _page(rig, "admin", device_id=rig.seed.live_id)
    assert uss.NEW in _visible(tree) and "Installed version" in _visible(tree)


def test_a_failed_installation_says_the_frame_keeps_its_previous_firmware_in_both_languages(rig):
    rig.write_report({uss.OWNED_MAC: (uss.OLD, [uss.event(2, "fail-hash", uss.NEW)])})
    _body, tree = _page(rig)
    assert "Your frame stays on %s and keeps working." % uss.OLD in _visible(tree)
    _body, tree = _page(rig, lang="fr")
    assert "Votre cadre reste sur %s et continue de fonctionner." % uss.OLD in _visible(tree)
    rig.write_report({uss.OWNED_MAC: (uss.OLD, [uss.event(3, "rollback", uss.NEW)])})
    _body, tree = _page(rig)
    assert "Your frame stays on %s and keeps working." % uss.OLD in _visible(tree)


def test_the_accepted_state_has_two_plain_forms_the_switch_and_the_cancel(rig):
    rig.promote()
    rig.save_config(update_mode="ask", update_accepted_version=uss.NEW)
    _body, tree = _page(rig)
    forms = [f for f in tree.select("form") if ACTION_PREFIX in f.attrs["action"]]
    assert sorted(f.attrs["action"].rsplit("/", 1)[1] for f in forms) == ["cancel", "mode"]
    for form in forms:
        assert form.attrs["method"] == "post"
        assert [i for i in form.select("input") if i.attrs.get("name") == "csrf_token"]


def test_the_off_description_has_a_hidden_one_sentence_console_form_only_when_asked_for():
    """the Versions view of the Console carries a short off description beside the full one;
    Frame settings and a switched-on row carry neither"""
    from companion.pages import update_settings_page as page
    off, on = {"mode": page.MODE_ASK}, {"mode": page.MODE_AUTO}
    assert "update-mode__brief" not in page.mode_row_html(off, "/x")
    assert "update-mode__brief" not in page.mode_row_html(on, "/x", console_brief=True)
    html = page.mode_row_html(off, "/x", console_brief=True)
    assert 'class="update-mode__brief" data-console-only hidden>Off: the update stays offered' in html
    assert "update-mode__full" in html
