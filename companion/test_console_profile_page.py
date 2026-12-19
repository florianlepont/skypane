# SPDX-License-Identifier: AGPL-3.0-only
"""The Profile row of a frame's Console page as served: three tiles in their
own form, first in a live frame's Settings, alone in a pending frame's
Settings, the stored tile checked, the no-script submit, one confirmation
dialog per other profile with its effects, in English and French; nothing on
a retired frame's page or the Fleet list."""
import html
from html.parser import HTMLParser

import pytest

import fleet_console_support as fx
import provisioned_fleet as pf
from companion import auth, prefs
from frame_profile_support import set_frame_profile
from server import fleet_db, frame_profile, hardware


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    fleet = pf.provision_fleet(server.state_dir)
    return server, fleet, fx.admin_cookie(server.state_dir)


def _page(server, cookie, frame_id, lang="en"):
    full = "%s; %s=%s" % (cookie, auth.UI_LANG_COOKIE_NAME, lang)
    status, _headers, body = fx.get(server, full, "/fleet?frame=%s" % frame_id)
    assert status == 200
    return body


class _Inputs(HTMLParser):
    """The radio inputs named `profile` and the forms around them."""

    def __init__(self):
        super().__init__()
        self.radios = []
        self.forms = []
        self._form = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self._form = attrs.get("action")
            self.forms.append(attrs)
        if tag == "input" and attrs.get("type") == "radio" and attrs.get("name") == "profile":
            self.radios.append((attrs["value"], "checked" in attrs, self._form))

    def handle_endtag(self, tag):
        if tag == "form":
            self._form = None


def _radios(body):
    parser = _Inputs()
    parser.feed(body)
    return parser.radios


def _settings(body):
    start = body.index('id="fleet-section-settings"')
    return body[start:body.index("</section>", start)]


def _dialog(body, dialog_id):
    start = body.index('<dialog class="modal" id="%s"' % dialog_id)
    return html.unescape(body[start:body.index("</dialog>", start)])


def _slug(frame_id):
    return frame_id.replace("_", "-")


# --- a live frame ------------------------------------------------------------


def test_profile_is_the_first_settings_row_with_three_tiles(rig):
    server, fleet, cookie = rig
    body = _page(server, cookie, fleet.live)
    settings = _settings(body)
    assert settings.index('name="profile"') < settings.index('name="wake_interval_min"')
    radios = _radios(settings)
    action = "/fleet/frames/%s/profile" % fleet.live
    assert radios == [("photo", False, action), ("plane", True, action), ("both", False, action)]
    assert 'role="radiogroup"' in settings
    assert "#icon-eye" in settings and "#icon-picture" in settings and "#icon-plane" in settings
    text = html.unescape(settings)
    for word in ("Profile", "What the frame shows", "Photo", "Plane", "Both", "early testers"):
        assert word in text


def test_the_profile_form_posts_with_its_anti_forgery_field(rig):
    server, fleet, cookie = rig
    settings = _settings(_page(server, cookie, fleet.live))
    start = settings.index('class="profile-choice-form"')
    form = settings[settings.rindex("<form", 0, start):settings.index("</form>", start)]
    assert 'method="post"' in form
    assert 'name="csrf_token"' in form
    assert "<noscript><button type=\"submit\" class=\"profile-choice__submit\">Change</button>" in form


def test_a_stored_photo_profile_checks_the_photo_tile(rig):
    server, fleet, cookie = rig
    set_frame_profile(server.state_dir, fleet.live, frame_profile.PROFILE_PHOTO)
    radios = _radios(_settings(_page(server, cookie, fleet.live)))
    assert [value for value, checked, _ in radios if checked] == ["photo"]


def test_one_dialog_per_other_profile_with_its_effects(rig):
    server, fleet, cookie = rig
    body = _page(server, cookie, fleet.live)
    slug = _slug(fleet.live)
    assert 'id="profile-to-plane-%s"' % slug not in body
    photo = _dialog(body, "profile-to-photo-" + slug)
    assert "Change “Live frame” to Photo?" in photo
    assert '<input type="hidden" name="profile" value="photo">' in photo
    assert 'action="/fleet/frames/%s/profile"' % fleet.live in photo
    assert "modal__effect--warn" in photo and "Stops showing flights." in photo
    assert "only hidden from the owner." in photo
    assert "Change profile" in photo and "Cancel" in photo
    assert "btn--danger" not in photo
    assert 'data-modal-return-focus="profile-plane-%s"' % slug in photo
    both = _dialog(body, "profile-to-both-" + slug)
    assert "Keeps showing flights for now." in both
    assert "modal__effect--warn" not in both


def test_effects_from_photo_and_from_both(rig):
    server, fleet, cookie = rig
    slug = _slug(fleet.live)
    set_frame_profile(server.state_dir, fleet.live, frame_profile.PROFILE_PHOTO)
    body = _page(server, cookie, fleet.live)
    assert 'id="profile-to-photo-%s"' % slug not in body
    for target in ("plane", "both"):
        dialog = _dialog(body, "profile-to-%s-%s" % (target, slug))
        assert "Shows flights again from its next check-in." in dialog
        assert "Location, style and colours are kept." in dialog
    set_frame_profile(server.state_dir, fleet.live, frame_profile.PROFILE_BOTH)
    plane = _dialog(_page(server, cookie, fleet.live), "profile-to-plane-" + slug)
    assert "Keeps showing flights." in plane and "for now" not in plane


def test_the_row_reads_in_french(rig):
    server, fleet, cookie = rig
    body = _page(server, cookie, fleet.live, lang="fr")
    text = html.unescape(_settings(body))
    for word in ("Profil", "Ce que le cadre affiche", "premiers testeurs", "Avion", "Les deux",
                 "Modifier"):
        assert word in text
    photo = _dialog(body, "profile-to-photo-" + _slug(fleet.live))
    assert "Passer «\u00a0Live frame\u00a0» en Photo\u00a0?" in photo
    assert "Changer de profil" in photo and "Annuler" in photo
    assert "N’affiche plus les vols." in photo


def test_a_frame_name_is_escaped_in_the_dialog_title(rig):
    server, fleet, cookie = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.rename_device(conn, fleet.live, '<b>"x"</b>')
    finally:
        conn.close()
    body = _page(server, cookie, fleet.live)
    start = body.index('id="profile-to-photo-%s-title"' % _slug(fleet.live))
    title = body[start:body.index("</h2>", start)]
    assert "<b>" not in title and "&lt;b&gt;" in title


# --- a pending frame ---------------------------------------------------------


def test_a_pending_frame_has_the_same_tiles_in_its_settings(rig):
    server, fleet, cookie = rig
    body = _page(server, cookie, fleet.pending)
    assert body.index('id="fleet-section-settings"') > body.index('fleet-block--state')
    settings = _settings(body)
    action = "/fleet/frames/%s/profile" % fleet.pending
    assert _radios(settings) == [
        ("photo", False, action), ("plane", True, action), ("both", False, action)]
    assert "Settings" in settings and "early testers" in settings and ">Change<" in settings
    assert 'id="profile-to-photo-%s"' % _slug(fleet.pending) in body
    assert 'id="profile-to-both-%s"' % _slug(fleet.pending) in body


def test_a_pending_frame_has_no_profile_row_in_its_state(rig):
    server, fleet, cookie = rig
    body = _page(server, cookie, fleet.pending)
    start = body.index("fleet-block--state")
    state = html.unescape(body[start:body.index("</section>", start)])
    assert "Profile" not in state


def test_the_no_script_form_changes_a_pending_frame(rig):
    server, fleet, cookie = rig
    status, headers, _ = fx.post(
        server, cookie, "/fleet/frames/%s/profile" % fleet.pending, {"profile": "photo"})
    assert status == 303
    assert headers["Location"] == "/fleet?frame=%s" % fleet.pending
    radios = _radios(_settings(_page(server, cookie, fleet.pending)))
    assert [value for value, checked, _ in radios if checked] == ["photo"]


# --- no profile ----------------------------------------------------------------


def test_a_retired_frame_shows_no_profile(rig):
    server, fleet, cookie = rig
    body = _page(server, cookie, fleet.retired)
    assert 'name="profile"' not in body
    assert 'class="profile-choice' not in body and "early testers" not in body
    assert "/fleet/frames/%s/profile" % fleet.retired not in body
    assert 'id="profile-to-' not in body


def test_the_fleet_list_shows_no_profile(rig):
    server, _fleet, cookie = rig
    status, _headers, body = fx.get(server, cookie, "/fleet")
    assert status == 200
    assert 'name="profile"' not in body and 'class="profile-choice' not in body
    assert "early testers" not in body
