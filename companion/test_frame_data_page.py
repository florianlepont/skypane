# SPDX-License-Identifier: AGPL-3.0-only
"""The frame-data disclosure page (`/frame-data`) over real HTTP: who may open
it, that it lists every item a frame reports in English and French, that it
is tied to the stored columns and to the retention constants of the code, and
that it carries nothing about a person or a frame. COMPLIANCE.md holds the
matching draft section, checked at the end of this file.
"""
import html
import os
import re

import pytest

import backup_constants
from companion import i18n
from companion import feedback_snapshot, frame_health
from companion.pages import frame_data_page
from companion_app_server import InProcessAppServer, http_request, session_cookie_for_state_dir
from provisioned_fleet import (
    ADMIN_EMAIL, FRAMELESS_EMAIL, USER_A_EMAIL, USER_B_EMAIL, provision_fleet)
from skypane_test_support import REPO_ROOT
from server import diag_report, feedback, fleet_db, history_db, history_diag

PAGE = "/frame-data"
_LANGS = ("en", "fr")


class _Rig:
    def __init__(self, state_dir):
        self.state_dir = str(state_dir)
        self.server = InProcessAppServer(self.state_dir)
        self.fleet = provision_fleet(self.state_dir)
        conn = fleet_db.connect(self.state_dir)
        try:
            fleet_db.add_co_manager(
                conn, self.fleet.a1, self.fleet.b_id, self.fleet.a_id)
        finally:
            conn.close()
        self.cookies = {
            "owner": session_cookie_for_state_dir(self.state_dir, USER_A_EMAIL, "user"),
            "co": session_cookie_for_state_dir(self.state_dir, USER_B_EMAIL, "user"),
            "frameless": session_cookie_for_state_dir(self.state_dir, FRAMELESS_EMAIL, "user"),
            "admin": session_cookie_for_state_dir(self.state_dir, ADMIN_EMAIL),
        }

    def get(self, who, lang="en", path=PAGE):
        cookie = self.cookies.get(who)
        status, headers, body = http_request(
            self.server.url(path), cookie=cookie,
            extra_headers={"Accept-Language": lang})
        return status, headers, body.decode("utf-8", "replace")

    def text(self, who, lang):
        status, _headers, body = self.get(who, lang)
        assert status == 200, (who, lang, status)
        return body


@pytest.fixture
def rig(tmp_path):
    built = _Rig(tmp_path / "state")
    yield built
    built.server.stop()


def _visible(body):
    """The page's text with markup removed and entities decoded."""
    return html.unescape(re.sub(r"<[^>]+>", " ", body))


def _flat(text):
    """Whitespace, no-break spaces included, collapsed to single spaces."""
    return " ".join(text.split())


def _main(body):
    """The page's own content; the navigation around it is the shell every
    signed-in page shares and carries the caller's own frame links."""
    return re.search(r"<main.*?</main>", body, re.S).group(0)


_backup_default_keep = backup_constants.default_keep


# --- access -------------------------------------------------------------------

@pytest.mark.parametrize("who", ("owner", "co", "frameless", "admin"))
def test_every_signed_in_person_opens_the_page(rig, who):
    status, _headers, body = rig.get(who)
    assert status == 200
    assert "<h1" in body


@pytest.mark.parametrize("lang", _LANGS)
def test_an_anonymous_visitor_reads_the_page_without_navigation(rig, lang):
    """The wizard and the frame label link here before sign-up: a visitor with
    no session gets the whole page, with no navigation and no way into
    Account."""
    status, _headers, body = rig.get(None, lang)
    assert status == 200
    signed_in = _main(rig.text("owner", lang))
    anonymous = _main(body)
    assert anonymous == signed_in.replace(_back_link(signed_in), "")
    assert frame_data_page.CONTACT_ADDRESS in anonymous
    assert 'href="/account"' not in body
    assert "sidebar-nav" not in body
    assert 'href="/account"' in signed_in


def _back_link(main):
    return re.search(r'<p class="credits-back[^"]*">.*?</p>', main, re.S).group(0)


def test_a_signed_in_person_keeps_the_navigation_and_the_back_link(rig):
    body = rig.text("owner", "en")
    assert 'href="/account"' in _main(body)
    assert "sidebar-nav" in body


@pytest.mark.parametrize("who", ("owner", "frameless", "admin"))
def test_a_post_is_refused_like_any_unknown_route(rig, who):
    unknown, _h, _b = http_request(
        rig.server.url("/zz-no-such-page"), method="POST", data=b"", cookie=rig.cookies[who])
    posted, _h, _b = http_request(
        rig.server.url(PAGE), method="POST", data=b"", cookie=rig.cookies[who])
    assert posted == unknown
    assert posted != 200


# --- english and french -------------------------------------------------------

@pytest.mark.parametrize("lang", _LANGS)
def test_the_page_lists_every_group_and_item(rig, lang):
    text = _visible(rig.text("frameless", lang))
    wanted = [
        frame_data_page.FRAME_DATA_TITLE, frame_data_page.FRAME_DATA_PURPOSE,
        frame_data_page._WAKE_GROUP, frame_data_page._HEALTH_GROUP,
        frame_data_page._NEVER_GROUP, frame_data_page._SEEN_GROUP,
        frame_data_page._COPIES_GROUP, frame_data_page._FOOTER]
    for item in frame_data_page.REPORTED_ITEMS:
        wanted += [item.label, item.purpose]
    for message in wanted:
        assert _flat(i18n.t_lang(message, lang)) in _flat(text), (lang, message)


def test_the_french_page_has_no_english_item_text(rig):
    text = _visible(rig.text("owner", "fr"))
    for item in frame_data_page.REPORTED_ITEMS:
        for message in (item.label, item.purpose):
            assert str(message) not in text, str(message)
    assert "Never sent" not in text
    assert "Who can see it" not in text


@pytest.mark.parametrize("lang", _LANGS)
def test_the_title_and_the_one_h1_agree(rig, lang):
    body = rig.text("owner", lang)
    title = i18n.t_lang(frame_data_page.FRAME_DATA_TITLE, lang)
    assert len(re.findall(r"<h1[ >]", body)) == 1
    assert html.unescape(re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S).group(1)).strip() == title
    assert title in html.unescape(re.search(r"<title>(.*?)</title>", body, re.S).group(1))


# --- decorative icons ----------------------------------------------------------

def test_every_item_declares_an_icon_from_the_shared_set():
    from companion.ui import base
    for item in frame_data_page.REPORTED_ITEMS:
        assert item.icon in base.ICON_IDS, item.key
    for icon, _label in frame_data_page.NEVER_SENT:
        assert icon in base.ICON_IDS, icon
    for feedback_item in frame_data_page.FEEDBACK_ITEMS:
        assert feedback_item.icon in base.ICON_IDS, feedback_item.keys


@pytest.mark.parametrize("lang", _LANGS)
def test_every_row_has_a_hidden_icon_chip_and_every_group_a_hidden_heading_icon(rig, lang):
    main = _main(rig.text("frameless", lang))
    rows = main.count('<li class="row')
    assert rows >= 25
    assert main.count('class="row__chip" aria-hidden="true"') == rows
    headings = re.findall(r'<h2 class="section-label section-label--icon"[^>]*>(.*?)</h2>', main)
    assert len(headings) == 6
    for heading in headings:
        assert heading.startswith("<svg") and 'aria-hidden="true"' in heading
    svgs = re.findall(r"<svg[^>]*>", main)
    assert len(svgs) == rows + 6 + 1  # row chips, group headings, the back chevron
    for tag in svgs:
        assert 'aria-hidden="true"' in tag and "aria-label" not in tag and "role=" not in tag


def test_the_icons_add_no_words_to_the_page(rig):
    main = _main(rig.text("frameless", "en"))
    without_icons = re.sub(r"<svg.*?</svg>", "", main, flags=re.S)
    assert "<title" not in main and "<title" not in without_icons
    assert _flat(_visible(without_icons)) == _flat(_visible(main))


# --- parity with the code -----------------------------------------------------

def _declared(field):
    return {name for item in frame_data_page.REPORTED_ITEMS for name in getattr(item, field)}


def test_every_stored_column_is_disclosed():
    columns = _declared("columns")
    assert set(history_db.DEVICE_HEALTH_COLUMNS) <= columns
    assert set(diag_report.DIAG_COLUMNS) <= columns


def test_every_event_kind_and_the_refused_counter_is_disclosed():
    assert {history_diag.EVENT_CRASH, history_diag.EVENT_FAILED_WAKE,
            history_diag.EVENT_UPDATE_OK, history_diag.EVENT_UPDATE_FAILED} <= _declared("events")
    assert history_diag.META_DIAG_DROPPED in _declared("counters")


def test_an_undisclosed_column_is_reported(monkeypatch):
    monkeypatch.setattr(diag_report, "DIAG_COLUMNS", diag_report.DIAG_COLUMNS + ("diag_new",))
    assert "diag_new" not in _declared("columns")
    assert not set(diag_report.DIAG_COLUMNS) <= _declared("columns")


def test_no_item_declares_a_column_that_is_not_stored():
    stored = set(history_db.DEVICE_HEALTH_COLUMNS) | set(diag_report.DIAG_COLUMNS)
    assert _declared("columns") <= stored


def test_the_retention_figures_come_from_the_code_constants(rig):
    text = " ".join(_visible(rig.text("owner", "en")).split())
    raw, diag = history_db.RAW_RETENTION_DAYS, history_diag.DIAG_RETENTION_DAYS
    assert "Kept in full for %d days, then as one summary per hour" % raw in text
    assert "Kept for %d days, then deleted automatically." % diag in text
    assert "The newest %d stay on the server" % _backup_default_keep() in text


def test_each_reported_item_shows_its_retention_in_its_own_box(rig):
    html = rig.text("owner", "en")
    boxes = html.count('class="frame-data-kept"')
    assert boxes == len(frame_data_page.REPORTED_ITEMS)


def test_the_figures_follow_a_changed_constant(rig, monkeypatch):
    monkeypatch.setattr(frame_data_page, "BACKUP_COPIES_KEPT", 21)
    text = " ".join(_visible(rig.text("owner", "en")).split())
    assert "The newest 21 stay on the server" in text


def test_the_backup_count_equals_the_backup_scripts_constant():
    assert frame_data_page.BACKUP_COPIES_KEPT == _backup_default_keep()


def test_the_item_figures_equal_the_two_constants():
    days = {item.days for item in frame_data_page.REPORTED_ITEMS}
    assert days <= {0, history_db.RAW_RETENTION_DAYS, history_diag.DIAG_RETENTION_DAYS}
    for item in frame_data_page.HEALTH_ITEMS:
        assert item.days in (0, history_diag.DIAG_RETENTION_DAYS)


def test_the_update_result_states_its_history_retention(rig):
    text = " ".join(_visible(rig.text("owner", "en")).split())
    assert ("and for %d days in the frame's history, then deleted automatically."
            % history_diag.DIAG_RETENTION_DAYS) in text


# --- what is sent with a feedback message -------------------------------------

_FEEDBACK_EN = (
    "What is sent with your message",
    "Your message goes to the SkyPane team with a short snapshot of your frame: "
    "battery level, last contact, software version and recent problems. Your Wi-Fi "
    "name, network details and location are never attached. Messages are kept for "
    "%d months. Only the people who run SkyPane can read them.",
    ("Battery level", "Last contact", "Software version", "Recent problems"),
    "Never attached", "Your Wi-Fi name, network details and location.")
_FEEDBACK_FR = (
    "Ce qui est envoyé avec votre message",
    "Votre message est transmis à l’équipe SkyPane avec un court état de votre "
    "cadre : niveau de batterie, dernier contact, version du logiciel et problèmes "
    "récents. Le nom de votre Wi-Fi, les détails du réseau et votre position ne "
    "sont jamais joints. Les messages sont conservés %d mois. Seules les personnes "
    "qui gèrent SkyPane peuvent les lire.",
    ("Niveau de batterie", "Dernier contact", "Version du logiciel", "Problèmes récents"),
    "Jamais joint", "Le nom de votre Wi-Fi, les détails du réseau et votre position.")


def _months_kept():
    """The feedback retention in whole months, from the store's own constant."""
    return round(feedback.FEEDBACK_RETENTION_DAYS * 12 / 365)


def _feedback_group_text(body):
    match = re.search(
        r'<section class="group-block[^"]*" aria-labelledby="frame-data-feedback">.*?</section>',
        _main(body), re.S)
    assert match, "the feedback group is missing"
    return _flat(_visible(match.group(0)))


@pytest.mark.parametrize("lang,copy", (("en", _FEEDBACK_EN), ("fr", _FEEDBACK_FR)))
def test_the_feedback_group_says_what_goes_with_a_message(rig, lang, copy):
    heading, paragraph, items, never_label, never_detail = copy
    group = _feedback_group_text(rig.text("frameless", lang))
    assert group.startswith(heading)
    assert _flat(paragraph % _months_kept()) in group
    for name in items + (never_label, never_detail):
        assert _flat(name) in group, name


def test_the_feedback_retention_reads_twelve_months_from_the_constant(rig):
    assert feedback.FEEDBACK_RETENTION_DAYS == 365 and _months_kept() == 12
    assert "Messages are kept for 12 months." in _flat(_visible(rig.text("owner", "en")))
    assert "Les messages sont conservés 12 mois." in _flat(_visible(rig.text("owner", "fr")))


def test_the_feedback_months_follow_a_changed_constant(rig, monkeypatch):
    monkeypatch.setattr(frame_data_page, "FEEDBACK_RETENTION_MONTHS", 6)
    assert "Messages are kept for 6 months." in _flat(_visible(rig.text("owner", "en")))


def test_the_feedback_items_cover_exactly_the_snapshot_keys():
    keys = [key for item in frame_data_page.FEEDBACK_ITEMS for key in item.keys]
    assert sorted(keys) == sorted(feedback_snapshot.KEYS)
    assert len(keys) == len(set(keys))


def test_the_feedback_group_names_no_snapshot_key_or_route(rig):
    group = _feedback_group_text(rig.text("owner", "en"))
    for key in feedback_snapshot.KEYS:
        assert key not in group, key
    assert "/feedback" not in group


# --- what is never sent, and who sees it --------------------------------------

NEVER_EN = (
    "Your Wi-Fi network name", "Your router's identifier", "Your Wi-Fi password",
    "The address of your frame on your network", "Where you live",
    "Free text from the frame itself")
NEVER_FR = (
    "Le nom de votre réseau Wi-Fi", "L’identifiant de votre box",
    "Votre mot de passe Wi-Fi", "L’adresse de votre cadre sur votre réseau",
    "L’endroit où vous habitez", "Du texte libre venant du cadre lui-même")


@pytest.mark.parametrize("lang,names", (("en", NEVER_EN), ("fr", NEVER_FR)))
def test_the_never_sent_group_names_each_thing(rig, lang, names):
    text = " ".join(_visible(rig.text("owner", lang)).split())
    for name in names:
        assert _flat(name) in text


@pytest.mark.parametrize("lang,runner", (
    ("en", "The person who runs SkyPane"), ("fr", "La personne qui gère SkyPane")))
@pytest.mark.parametrize("who", ("owner", "co", "frameless"))
def test_a_plain_user_reads_who_sees_it_with_no_administrator_concept(rig, who, lang, runner):
    body = rig.text(who, lang)
    assert runner in html.unescape(body)
    lowered = html.unescape(body).lower()
    for word in ("administrator", "administrateur", "diag_"):
        assert word not in lowered, word


@pytest.mark.parametrize("lang", _LANGS)
def test_the_copies_and_logs_are_named(rig, lang):
    text = " ".join(_visible(rig.text("owner", lang)).split())
    for message in (
            frame_data_page._COPY_BACKUP_LABEL, frame_data_page._COPY_ARCHIVE_LABEL,
            frame_data_page._COPY_WEB_LABEL, frame_data_page._COPY_APP_LABEL):
        assert _flat(i18n.t_lang(message, lang)) in text


@pytest.mark.parametrize("lang", _LANGS)
def test_the_footer_says_it_is_not_legal_advice(rig, lang):
    text = " ".join(_visible(rig.text("frameless", lang)).split())
    assert _flat(i18n.t_lang(frame_data_page._FOOTER, lang)) in text
    assert ("not legal advice" if lang == "en" else "pas un avis juridique") in text


@pytest.mark.parametrize("lang", _LANGS)
def test_the_page_gives_an_address_for_requests(rig, lang):
    text = " ".join(_visible(rig.text("frameless", lang)).split())
    sentence = i18n.t_lang(frame_data_page._CONTACT, lang) % frame_data_page.CONTACT_ADDRESS
    assert _flat(sentence) in text


@pytest.mark.parametrize("lang", _LANGS)
def test_the_page_says_how_to_delete_an_account(rig, lang):
    """Anyone reading the page, signed in or not, learns that the account and its
    data are deleted from Account and when the backups follow."""
    _status, _headers, body = rig.get(None, lang)
    text = " ".join(_visible(body).split())
    sentence = i18n.t_lang(frame_data_page._DELETE, lang) % frame_data_page.BACKUP_COPIES_KEPT
    assert _flat(sentence) in text
    assert ("Delete my account" if lang == "en" else "Supprimer mon compte") in text


# --- nothing about a person or a frame ----------------------------------------

@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize("who", ("owner", "co", "admin"))
def test_the_page_carries_no_frame_person_or_token(rig, who, lang):
    body = _main(rig.text(who, lang))
    secrets = [
        rig.fleet.a1, rig.fleet.a2, rig.fleet.b1,
        USER_A_EMAIL, USER_B_EMAIL, ADMIN_EMAIL, rig.cookies[who].split("=", 1)[1]]
    for secret in secrets:
        assert secret not in body, secret
    assert not re.search(r"\b[0-9a-f]{2}(:[0-9a-f]{2}){5}\b", body, re.I)
    # The published contact address is the one e-mail the page may show.
    visible = re.sub(r'"[^"]*"', "", body).replace(frame_data_page.CONTACT_ADDRESS, "")
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", visible)


def test_the_page_is_the_same_for_every_role(rig):
    bodies = {who: re.sub(r"csrf[^\"]*\"[^\"]*\"", "", rig.text(who, "en"))
              for who in ("owner", "co", "frameless")}
    main = {who: _main(body) for who, body in bodies.items()}
    assert main["owner"] == main["co"] == main["frameless"]


# --- COMPLIANCE.md -------------------------------------------------------------

def _compliance():
    with open(os.path.join(REPO_ROOT, "COMPLIANCE.md"), encoding="utf-8") as handle:
        return handle.read()


def _frame_telemetry_section():
    text = _compliance()
    match = re.search(r"^## Frame telemetry.*?(?=^## |\Z)", text, re.S | re.M)
    assert match, "the Frame telemetry section is missing"
    return match.group(0)


def test_the_compliance_section_exists_and_is_marked_as_a_draft():
    section = _frame_telemetry_section()
    assert section.startswith("## Frame telemetry and privacy")
    lowered = section.lower()
    assert "not legal advice" in lowered
    assert "draft" in lowered
    assert "before the first frame leaves home" in lowered


def test_the_compliance_status_table_has_the_frame_telemetry_row():
    rows = [line for line in _compliance().splitlines()
            if line.startswith("| Frame telemetry")]
    assert len(rows) == 1
    assert "Draft, read by the owner; no lawyer's review" in rows[0]


def test_the_compliance_section_names_the_headers_and_the_page():
    section = _frame_telemetry_section()
    for name in ("X-Diag", "X-Wake-Stats", PAGE):
        assert name in section, name


def test_the_compliance_section_states_the_figures_of_the_code():
    section = _frame_telemetry_section()
    assert str(history_db.RAW_RETENTION_DAYS) + " days" in section
    assert str(history_diag.DIAG_RETENTION_DAYS) + " days" in section
    assert str(_backup_default_keep()) in section
    assert str(diag_report.DIAG_MAX_BYTES) + "-byte" in section


def test_the_compliance_section_lists_questions_and_a_checklist():
    section = _frame_telemetry_section()
    assert "### Questions for the reviewer" in section
    questions = section.split("### Questions for the reviewer", 1)[1].split("###", 1)[0]
    assert questions.count("?") >= 8
    assert "### Before the first frame leaves home" in section


def test_the_compliance_section_names_no_host_address_or_hardware_address():
    section = _frame_telemetry_section()
    assert not re.search(r"\b[0-9a-f]{2}(:[0-9a-f]{2}){5}\b", section, re.I)
    assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", section)
    assert ".nip.io" not in section
    assert ".ovh.net" not in section


def _subsection(title):
    section = _frame_telemetry_section()
    match = re.search(r"^### %s\n.*?(?=^### |\Z)" % re.escape(title), section, re.S | re.M)
    assert match, title
    return match.group(0)


def test_the_compliance_retention_table_has_the_feedback_row():
    rows = [line for line in _subsection("Retention").splitlines()
            if line.startswith("| Tester feedback")]
    assert len(rows) == 1
    row = rows[0]
    assert "%d days" % feedback.FEEDBACK_RETENTION_DAYS in row
    for words in ("fleet.db", "nightly prune", "backups", "FEEDBACK_RETENTION_DAYS"):
        assert words in row, words


def test_the_compliance_section_describes_tester_feedback():
    text = " ".join(_subsection("Tester feedback").split())
    assert "Deleting an account deletes its feedback" in text
    assert "administrators only" in text.lower()
    for route in ("/console/export/feedback.csv", "/fleet/export/health.csv",
                  "/console/feedback", "/feedback/dismiss"):
        assert route in text, route
    assert "e-mail address" in text
    assert "%d days" % feedback.FEEDBACK_RETENTION_DAYS in text


def test_the_compliance_section_lists_the_update_events():
    section = _frame_telemetry_section()
    for kind in (history_diag.EVENT_UPDATE_OK, history_diag.EVENT_UPDATE_FAILED):
        assert "`%s`" % kind in section, kind


def test_the_compliance_left_out_list_matches_the_field_use_table():
    listed = set(re.findall(r"`(\w+)`", "".join(
        line.split(":", 1)[0] for line in _subsection("Telemetry fields left out by choice")
        .splitlines() if line.startswith("- "))))
    left_out = {name for name, use in frame_health.FIELD_USE.items()
                if use.startswith(frame_health.LEFT_OUT)}
    assert listed == left_out


def test_the_owners_legal_reading_of_feedback_is_a_recorded_checklist_item():
    checklist = _subsection("Before the first frame leaves home")
    items = [item for item in re.split(r"^- ", checklist, flags=re.M)[1:]
             if "CNIL/GDPR" in item]
    assert len(items) == 1
    item = " ".join(items[0].split())
    assert item.startswith("[x] ")
    for words in ("tester feedback", "other households", "owner's decision", "Recorded"):
        assert words in item, words
