# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration step's markup and words, as the builder renders them: the structure a
script drives, the number the step bar gives it, the same step in English and in French,
and the completeness of every string the script writes."""
import re

import pytest

from companion import i18n, prefs
from companion.pages import prepare_calibration_step as step
from companion.pages import prepare_page
from companion import i18n_fr

MAC_SHAPE = re.compile(r"(?i)\b[0-9a-f]{2}([:-][0-9a-f]{2}){5}\b")
SIDES = ("left", "top", "right", "bottom")


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(lang="en")


def _rendered(lang):
    prefs.set_request_prefs(lang=lang)
    return step.calibration_step_html()


def _texts(lang):
    prefs.set_request_prefs(lang=lang)
    return {key: i18n.t(message) for key, message in step.SCRIPT_TEXTS.items()}


def test_the_english_markup_holds_the_step_the_four_fields_the_buttons_and_the_lines():
    html = _rendered("en")

    assert 'data-prepare-step="calibration"' in html
    for side in SIDES:
        assert re.search(r'<input[^>]* id="prepare-calibration-%s"[^>]* name="%s"' % (side, side), html)
        assert 'min="0" max="200"' in html
    for ident, label in (("save", "Save the window"), ("skip", "Skip"), ("again", "Run again")):
        assert re.search(r'<button[^>]* id="prepare-calibration-%s" hidden>%s</button>' % (
            ident, label), html)
    assert re.search(r'<p[^>]* id="prepare-calibration-status" role="status"[^>]*hidden', html)
    assert 'id="prepare-calibration-summary"' in html
    assert "Screen calibration" in html
    assert "Hidden pixels on each side, 0 to 200" in html
    assert not MAC_SHAPE.search(html)


def test_the_step_is_inert_until_a_script_gives_it_a_state():
    html = _rendered("en")

    assert 'data-step-state="later"' in html and 'data-reached="false"' in html
    assert step.STATE_ATTRIBUTE not in html and "aria-current" not in html
    assert "<form" not in html and 'name="csrf_token"' not in html
    for key in step.REFUSAL_KEYS:
        assert re.search(r'<p class="field-error" id="prepare-calibration-%s-error" '
                         r'role="alert" hidden></p>' % key, html)


def test_the_step_bar_numbers_the_step_by_its_place_in_the_steps():
    number = prepare_page.STEPS.index(prepare_page.STEP_CALIBRATION) + 1

    assert prepare_page.STEPS.index(prepare_page.STEP_SELFTEST) < number
    assert '<span class="prepare-step__number">%d</span>' % number in _rendered("en")
    assert not re.search(r"\b%d\b" % number, " ".join(
        message for message in _texts("en").values() if "%d" not in message))


def test_the_french_markup_shows_the_french_title_buttons_and_helper_line():
    html = _rendered("fr")

    for word in ("Calibrage de l’écran", "Enregistrer la fenêtre", "Passer", "Relancer",
                 "Pixels cachés de chaque côté"):
        assert word in html
    assert "Save the window" not in html and "Skip" not in html
    assert not MAC_SHAPE.search(html)


def test_the_noscript_listing_names_the_step_and_what_it_does():
    title, help_message = step.noscript_item()

    assert i18n.t(title) == "Screen calibration"
    assert "rulers on the frame" in i18n.t(help_message)


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_every_script_text_resolves_in_both_languages(lang):
    texts = _texts(lang)

    assert set(texts) == set(step.SCRIPT_TEXTS)
    assert all(isinstance(value, str) and value.strip() for value in texts.values())
    assert "<" not in "".join(texts.values())


def test_the_french_words_differ_from_the_english_ones_and_keep_their_placeholders():
    english, french = _texts("en"), _texts("fr")
    placeholders = re.compile(r"%[sd]")

    for key, value in english.items():
        assert french[key] != value, key
        assert placeholders.findall(french[key]) == placeholders.findall(value), key
    assert english["calibration_saved"].count("%d") == 4


def test_every_message_of_the_step_has_a_french_translation_and_every_translation_a_message():
    ids = {msg_id for msg_id in i18n.REGISTRY if msg_id.startswith("prepare_calibration.")}
    translated = {key for key in i18n_fr.BY_ID if key.startswith("prepare_calibration.")}

    assert ids == translated
    assert {"prepare_calibration.step", "prepare_calibration.save", "prepare_calibration.skip",
            "prepare_calibration.run_again", "prepare_calibration.help"} <= ids
