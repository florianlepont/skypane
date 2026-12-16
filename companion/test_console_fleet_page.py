# SPDX-License-Identifier: AGPL-3.0-only
"""The admin Fleet page: the list of frames, the pages of a pending and a retired
frame, dialogs by state, absence of secret material, the empty state, role
gating and French rendering."""
import datetime
import re

import pytest

import fleet_console_support as fx
from companion_app_server import InProcessAppServer
from companion import prefs
from companion.console import routes as console_routes
from server import fleet_db


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def bare_server(tmp_path):
    """A server whose state root holds no frame; a test seeds the fleet it needs."""
    server = InProcessAppServer(str(tmp_path / "state"), default_frame=False)
    yield server
    server.stop()


def _check_in(server, device_id):
    """Give `device_id` a check-in now: a frame that never checked in shows fewer rows."""
    fx.make_live_online(server.state_dir, datetime.datetime.now(
        datetime.timezone.utc).isoformat(timespec="seconds"), device_id)


@pytest.fixture
def fleet(bare_server):
    server = bare_server
    seed = fx.seed_fleet(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.set_device_token(conn, fx.MAC_OWNED, "tok-fake-owned")
        fleet_db.set_pending_token(conn, fx.MAC_PENDING, "tok-fake-pending")
    finally:
        conn.close()
    fx.issue_code(server.state_dir, seed.pending_id)
    return server, seed, fx.admin_cookie(server.state_dir)


def _rows(page):
    """{frame id: row markup} for every row of the list of frames."""
    rows = {}
    for row in re.findall(r'<li class="row row--action fleet-frame-row.*?</li>', page, re.S):
        link = re.search(r'href="/fleet\?frame=([^"]+)"', row)
        if link:
            rows[link.group(1)] = row
    return rows


def _main(page):
    """The main column of the Fleet page, without the dialogs after it."""
    main = page[page.index('class="fleet-split__main"'):]
    return main[:main.index("<dialog")] if "<dialog" in main else main


def _dialog(page, dialog_id):
    match = re.search(
        r'<dialog class="modal" id="%s".*?</dialog>' % re.escape(dialog_id), page, re.S)
    return match.group(0) if match else None


def _slug(frame_id):
    return frame_id.lower().replace("_", "-")


def _text(markup):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup)).strip()


def _header(page):
    """The selected frame's header markup (title, state, icon buttons), or None."""
    match = re.search(r'<div class="fleet-head">.*?</div></div>', page, re.S)
    return match.group(0) if match else None


def test_the_frame_list_holds_every_frame_and_the_pages_of_the_others(fleet):
    server, seed, cookie = fleet
    status, _headers, page = fx.get(server, cookie, "/fleet?frame=%s" % seed.owned_id)
    assert status == 200
    assert "<table" not in page and "<th" not in page
    rows = _rows(page)
    assert set(rows) == {seed.owned_id, seed.live_id, seed.pending_id, seed.retired_id}
    header = _header(page)
    # The header is the frame's name, its state and two icon buttons (its personal view and
    # Rename), each named for assistive technology; it repeats neither the owner nor the id.
    assert 'class="fleet-head__title">Kitchen<' in header
    assert 'aria-label="Open the personal view of Kitchen"' in header
    assert 'aria-label="Rename Kitchen"' in header
    assert fx.OWNER_EMAIL not in _text(header) and seed.owned_id not in _text(header)
    # The ids are in the Identity section that opens the page, one copy row each.
    identity = re.search(r'<section[^>]*fleet-block--ids.*?</section>', page, re.S).group(0)
    assert "Identity" in identity and seed.owned_id in identity
    assert identity.count("data-copy-value=") == 2, "the label id is not minted yet"
    pending = rows[seed.pending_id]
    # Its code was issued 20 minutes ago (the expiry minus the fixed code lifetime).
    assert "Code shown 20m ago" in pending and "dot--hollow" in pending
    # A frame that is not paired is named by its MAC address, in its row and nowhere else.
    assert fx.MAC_PENDING in pending and _text(pending).count(fx.MAC_PENDING) == 1
    retired = rows[seed.retired_id]
    assert fx.MAC_RETIRED in retired
    assert re.search(
        r"%s \u00b7 Retired \d{1,2} \S+" % re.escape(fx.OWNER_EMAIL), _text(retired))
    assert "/devices/" not in retired
    assert "Other frames" not in page
    assert "Retired frames" not in page and "need attention" not in page


def test_prepare_a_frame_lives_in_the_list_header_and_there_is_no_register_form(fleet):
    server, _seed, cookie = fleet
    _status, _headers, page = fx.get(server, cookie, "/fleet")
    head = re.search(r'<div class="fleet-list__head">.*?<div class="fleet-list__body">',
                     page, re.S).group(0)
    # An administrator's header has the one primary Prepare button and no Reset link (the
    # factory reset is a row of each frame) and no Add a frame control (adding a frame is on
    # the person's own pages).
    assert 'class="fleet-prepare-button" href="/fleet/prepare"' in head
    assert "/fleet/reset" not in head and "fleet-prepare-link" not in page
    assert page.count('class="fleet-prepare-button"') == 1
    assert "fleet-add-button" not in page and "Add a frame" not in head
    assert "frame-menu" not in page
    assert '<h1 class="fleet-list__heading fleet-list__heading--narrow">Fleet</h1>' in head
    assert '<h2 class="fleet-list__heading fleet-list__heading--wide">Fleet</h2>' in head
    for text in ("Register a frame", "Register frame", 'name="mac"', 'name="secret_sha256"',
                 'action="/fleet/register"', "MAC address"):
        assert text not in page, text


def test_one_status_dot_per_row_with_the_shared_vocabulary(fleet):
    server, seed, cookie = fleet
    _status, _headers, page = fx.get(server, cookie, "/fleet?frame=%s" % seed.owned_id)
    rows = _rows(page)
    assert 'aria-label="Not seen yet"' in rows[seed.owned_id]
    assert 'aria-label="Waiting for pairing"' in rows[seed.pending_id]
    assert "dot--hollow" in rows[seed.pending_id] and "dot--hollow" in rows[seed.retired_id]
    assert 'aria-label="Retired"' in rows[seed.retired_id]


def test_each_frame_state_offers_only_its_useful_action(fleet):
    server, seed, cookie = fleet
    _status, _headers, page = fx.get(server, cookie, "/fleet?frame=%s" % seed.owned_id)
    owned = _header(page)
    prefix = "/devices/%s" % seed.owned_id
    assert 'href="%s/"' % prefix in owned
    assert 'href="#dlg-rename-%s"' % seed.owned_id.replace("_", "-") in owned
    # Health and Device are sections of the page; access and reassign are inline in the Access
    # section and the frame options in the Frame section (each link opens its confirmation).
    assert "/health" not in owned and '/device"' not in owned
    assert "dlg-access" not in page
    assert 'href="#dlg-reassign-%s" class="row-action"' % _slug(seed.owned_id) in page
    for dialog in ("reset-settings", "factory-reset", "unpair"):
        assert 'href="#dlg-%s-%s"' % (dialog, _slug(seed.owned_id)) in page
    assert "dlg-retire" not in page and "fleet-retire" not in page
    assert 'action="%s%s%s"' % (
        console_routes.FRAME_ACTION_PREFIX, seed.owned_id,
        console_routes.FRAME_REASSIGN_SUFFIX) in page
    _status, _headers, live_page = fx.get(server, cookie, "/fleet?frame=%s" % seed.live_id)
    assert "dlg-retire-%s" % _slug(seed.live_id) not in live_page
    assert _dialog(live_page, "dlg-retire-%s" % _slug(seed.live_id)) is None
    _status, _headers, pending_page = fx.get(
        server, cookie, "/fleet?frame=%s" % seed.pending_id)
    pending = _main(pending_page)
    # The one action is the first section's button; the Tools offer only the factory reset.
    assert re.findall(r'fleet-option--main.*?class="fleet-option__button"[^>]*>([^<]*)<', pending) == ["Pair frame"]
    assert 'href="/fleet/pair/%s"' % seed.pending_id in pending
    _status, _headers, retired_page = fx.get(
        server, cookie, "/fleet?frame=%s" % seed.retired_id)
    retired = _main(retired_page)
    assert re.findall(r'fleet-option--main.*?class="fleet-option__button"[^>]*>([^<]*)<', retired) == ["Re-activate"]
    assert 'href="#dlg-reactivate-%s"' % _slug(seed.retired_id) in retired
    assert "dlg-retire" not in retired and "dlg-reassign" not in retired
    assert "{owner_email}" not in page


def test_dialogs_post_to_the_unchanged_routes_with_csrf(fleet):
    server, seed, cookie = fleet
    _check_in(server, seed.owned_id)
    _status, _headers, page = fx.get(server, cookie, "/fleet")
    prefix = console_routes.FRAME_ACTION_PREFIX
    # A live frame's dialogs dismiss back to that frame's view.
    _status, _headers, frame_page = fx.get(server, cookie, "/fleet?frame=" + seed.owned_id)
    frame_dismiss = "/fleet?frame=" + seed.owned_id
    cases = (
        (page, "dlg-reactivate-" + _slug(seed.retired_id),
         prefix + seed.retired_id + console_routes.FRAME_REACTIVATE_SUFFIX, "/fleet"),
        (frame_page, "dlg-reset-settings-" + _slug(seed.owned_id),
         prefix + seed.owned_id + console_routes.FRAME_RESET_SETTINGS_SUFFIX, frame_dismiss),
        (frame_page, "dlg-delete-history-" + _slug(seed.owned_id),
         prefix + seed.owned_id + console_routes.FRAME_DELETE_HISTORY_SUFFIX, frame_dismiss),
        (frame_page, "dlg-unpair-" + _slug(seed.owned_id),
         prefix + seed.owned_id + console_routes.FRAME_RETIRE_SUFFIX, frame_dismiss))
    for source, dialog_id, action, dismiss in cases:
        dialog = _dialog(source, dialog_id)
        assert dialog is not None, dialog_id
        assert 'action="%s"' % action in dialog and 'name="csrf_token"' in dialog
        assert ' open' not in dialog.split(">", 1)[0]
        assert 'href="%s" data-modal-close' % dismiss in dialog
    delete = _dialog(frame_page, "dlg-delete-history-" + _slug(seed.owned_id))
    assert "Delete the history of \u201cKitchen\u201d?" in delete
    assert "btn--danger" in delete and "erased for good" in delete
    reset = _dialog(frame_page, "dlg-reset-settings-" + _slug(seed.owned_id))
    assert "Reset the settings of \u201cKitchen\u201d?" in reset and "btn--danger" not in reset
    factory = _dialog(frame_page, "dlg-factory-reset-" + _slug(seed.owned_id))
    assert "Factory reset \u201cKitchen\u201d?" in factory and "btn--danger" in factory
    unpair = _dialog(frame_page, "dlg-unpair-" + _slug(seed.owned_id))
    assert "Unpair \u201cKitchen\u201d?" in unpair and "btn--danger" in unpair
    assert "Its owner and co-managers lose access to it." in unpair and "retired" in unpair
    assert "it must be paired again: its settings and history will be erased." in unpair
    assert "data is kept" not in unpair
    assert unpair.count("modal__effect--warn") == 2 and "modal__effect--ok" not in unpair
    # Reassign is a button beside the owner that opens one confirmation dialog.
    reassign = _dialog(frame_page, "dlg-reassign-" + _slug(seed.owned_id))
    assert reassign is not None
    assert 'action="%s"' % (
        prefix + seed.owned_id + console_routes.FRAME_REASSIGN_SUFFIX) in reassign
    assert 'name="csrf_token"' in reassign
    assert "Only the owner changes." not in reassign and "modal__more" not in reassign
    assert "<select" in reassign and " required" in reassign
    assert "Reassign \u201cKitchen\u201d?" in reassign and "Cancel" in reassign
    assert "Keep current owner" not in reassign and "modal__subtitle" not in reassign
    reactivate = _dialog(page, "dlg-reactivate-" + _slug(seed.retired_id))
    assert "Keep retired" in reactivate and "Re-activate frame" in reactivate
    assert "{owner_email}" not in page


def test_the_reassign_dialog_has_one_variant_for_every_frame(fleet):
    server, seed, cookie = fleet
    for frame_id in (seed.owned_id, seed.live_id):
        _status, _headers, page = fx.get(server, cookie, "/fleet?frame=" + frame_id)
        dialog = _dialog(page, "dlg-reassign-" + _slug(frame_id))
        assert dialog is not None
        tick = re.search(
            r'<li class="modal__effect modal__effect--ok">.*?</li>', dialog, re.S).group(0)
        assert "icon-check" in tick and "Settings, history and gallery are kept." in tick
        warn = re.search(
            r'<li class="modal__effect modal__effect--warn">.*?</li>', dialog, re.S).group(0)
        assert "Co-managers lose their access to this frame." in warn
        # The two effects, listed once in the box under the picker.
        lists = re.findall(r'<ul class="modal__effects">(.*?)</ul>', dialog, re.S)
        assert [item.count("modal__effect--") for item in lists] == [2]
        for gone in ("erased", "restarts like a new one", "Nothing is erased", "btn--danger"):
            assert gone not in dialog, gone


def test_ordering_puts_problems_first_then_others_by_name_then_pending(fleet):
    from companion.pages import fleet_page
    base = fleet_page.FleetRow(
        kind="live", frame_id="d_a", name="Zeta", mono_id="d_a", owner_email="a@x",
        previous_owner=False, hardware="h", last_seen=1.0, battery_percent=90,
        offline=False)
    rows = [
        base,
        base._replace(frame_id="d_b", name="Alpha"),
        base._replace(frame_id="d_c", name="Mid", last_seen=None),
        base._replace(frame_id="d_d", name="Gone", offline=True),
        base._replace(frame_id="p_e", name="x", kind="pending", last_seen=None),
        base._replace(frame_id="p_f", name="Attic", kind="retired"),
        base._replace(frame_id="d_g", name="Low", battery_percent=3),
    ]
    ordered = [row.frame_id for row in fleet_page.sort_rows(rows)]
    assert ordered == ["d_d", "d_g", "d_c", "d_b", "d_a", "p_e", "p_f"]


def test_the_markup_carries_no_secret_material(fleet):
    server, seed, cookie = fleet
    _status, _headers, page = fx.get(server, cookie, "/fleet")
    conn = fleet_db.connect(server.state_dir)
    try:
        stored_code_hash = conn.execute(
            "SELECT code_hash FROM pending_devices WHERE id = ?", (seed.pending_id,)
        ).fetchone()[0]
    finally:
        conn.close()
    for secret in (
            fx.SECRET_HASH, "tok-fake-owned", "tok-fake-pending", fx.FAKE_CODE,
            "ABCD-2345", stored_code_hash, "code_expires_at", "code_hash", "code_salt"):
        assert secret not in page, secret


def test_the_empty_state_and_the_owner_choice_of_the_add_page(bare_server):
    server = bare_server
    seed = fx.seed_users(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        fleet_db.set_user_disabled(conn, fx.USER_EMAIL, True)
    finally:
        conn.close()
    cookie = fx.admin_cookie(server.state_dir)
    _status, _headers, page = fx.get(server, cookie, "/fleet")
    assert "No frames yet" in page and "<table" not in page
    assert "Switch a frame on. When its pairing code appears" in page
    assert "dlg-add-frame" not in page and "confirm(" not in page
    assert "Register a frame" not in page
    status, headers, _body = fx.get(server, cookie, "/pair-frame")
    assert (status, headers["Location"]) == (303, "/fleet")
    # The refusal page of the old form still lists active owners only.
    _status, _headers, add = fx.post(server, cookie, "/pair-frame", {"code": ""})
    owners = re.search(r'<select id="pair-owner".*?</select>', add, re.S).group(0)
    assert fx.ADMIN_EMAIL in owners and fx.OWNER_EMAIL in owners
    assert fx.USER_EMAIL not in owners
    assert 'value="%d"' % seed.user_id not in owners


def test_a_user_gets_the_unknown_path_404_and_anonymous_the_sign_in_redirect(fleet):
    server, _seed, _cookie = fleet
    user = fx.user_cookie(server.state_dir)
    refused = fx.get(server, user, "/fleet")
    unknown = fx.get(server, user, "/no-such-page-anywhere")
    assert refused[0] == 404 and refused[2] == unknown[2]
    status, headers, _body = fx.get(server, None, "/fleet")
    assert status == 303 and "/login" in headers["Location"]


def test_french_rendering_uses_the_console_terms(fleet):
    server, seed, cookie = fleet
    _check_in(server, seed.owned_id)
    _status, _headers, page = fx.get(
        server, cookie, "/fleet?frame=%s" % seed.owned_id,
        headers={"Accept-Language": "fr"})
    for term in ("Flotte", "Préparer un cadre", "Retiré",
                 "Code affich\u00e9 il y a 20\u00a0min",
                 "Tous les cadres (4)", "En service", "Retirés", "Outils",
                 "Laisser retiré", "Réinitialiser les paramètres",
                 "Supprimer l’historique", "Réglages d’usine…", "Dissocier…", "Renommer Kitchen",
                 "Retiré le ", fx.MAC_PENDING, fx.MAC_RETIRED):
        assert term in page, term
    assert "Pair frame" not in page and "Code shown" not in page
    assert "Other frames" not in page and "Autres cadres" not in page


def test_a_long_frame_name_is_escaped_into_the_row_and_dialog_titles(fleet):
    server, seed, cookie = fleet
    conn = fleet_db.connect(server.state_dir)
    try:
        conn.execute(
            "UPDATE devices SET name = ? WHERE id = ?", ('<i>x</i>' * 20, seed.owned_id))
        conn.commit()
    finally:
        conn.close()
    _status, _headers, page = fx.get(server, cookie, "/fleet")
    assert "<i>x</i>" not in page and "&lt;i&gt;x&lt;/i&gt;" in page


def test_every_frame_page_has_its_frame_options_in_order(fleet):
    server, seed, cookie = fleet
    # The owned frame never checked in: it has no history to delete and no Wi-Fi to change.
    _check_in(server, seed.live_id)
    for frame_id, contacted in ((seed.owned_id, False), (seed.live_id, True)):
        _status, _headers, page = fx.get(server, cookie, "/fleet?frame=%s" % frame_id)
        section = page.split('id="fleet-section-options"', 1)[1].split("</section>", 1)[0]
        keys = re.findall(r'<span class="row__label">([^<]*)</span>', section)
        assert keys == [
            "Calibrate the screen", "Label", "Reset settings", "Unpair"] + (
            ["Delete history"] if contacted else []) + ["Factory reset"]
        settings = page.split('id="fleet-section-settings"', 1)[1].split("</section>", 1)[0]
        assert ("Change Wi-Fi" in settings and "wifi-change-option" in settings) == contacted
        # The label button posts to the entry point and opens the label in a new tab.
        form = re.search(r'<form method="post" action="([^"]*)" target="_blank"[^>]*>(.*?)</form>',
                         section, re.S)
        assert form.group(1) == "/fleet/frames/%s/label" % frame_id
        assert 'name="csrf_token"' in form.group(2) and "Print…" in form.group(2)
    _status, _headers, french = fx.get(
        server, cookie, "/fleet?frame=%s" % seed.owned_id, headers={"Accept-Language": "fr"})
    for text in ("Étiquette", "La réimprimer", "Imprimer…"):
        assert text in french, text
