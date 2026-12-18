# SPDX-License-Identifier: AGPL-3.0-only
"""A frame's "Change Wi-Fi" request over real HTTP: the row on Frame
settings and in the Console in English and French, who may make and cancel
a request, where each person is sent back, that a frame whose firmware cannot
open its setup page refuses the request, and the audit rows.
"""
import datetime
import json
import os
import time

import pytest

from companion import static_files

import fleet_console_support as fx
import update_settings_support as uss

from server import fleet_db, history_db, wifi_setup_request, wifi_setup_result

PAGE = "/frame-settings"
ASK = "/wifi-change"
CANCEL = "/wifi-change/cancel"
CAPABLE = "fw-v1.3.0"
SENT = "?flash=wifi_change_requested"
ACK = "/wifi-change/ack"


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    built.write_report({uss.OWNED_MAC: (CAPABLE, [])})
    yield built
    built.server.stop()


def _pending(rig):
    return wifi_setup_request.read(rig.frame_dir)


def _audit_rows(rig):
    conn = fleet_db.connect(rig.state_dir)
    try:
        rows = conn.execute(
            "SELECT action, target_id, outcome, actor_label FROM audit_log "
            "WHERE action LIKE 'device.wifi_change%' ORDER BY id").fetchall()
    finally:
        conn.close()
    return [tuple(r) for r in rows]


def test_frame_settings_shows_one_change_row_in_a_wifi_group(rig):
    _status, _headers, body = rig.get("owner", rig.path(PAGE))
    assert 'class="group-block wifi-change"' in body
    assert "Change Wi-Fi" in body
    assert 'action="%s"' % rig.path(ASK) in body
    assert "Pending" not in body


def test_frame_settings_speaks_french(rig):
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang="fr")
    assert "Changer de Wi-Fi" in body
    rig.post("owner", rig.path(ASK), {})
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang="fr")
    assert "Changement de Wi-Fi" in body
    assert "Le cadre dort, il se réveille bientôt." in body
    assert "Demande envoyée" in body and "Réveil du cadre" in body
    assert "Annuler la demande" in body


@pytest.mark.parametrize("who", ["owner", "co", "admin"])
def test_everyone_who_can_reach_the_frame_can_ask_and_cancel(rig, who):
    status, headers, _body = rig.post(who, rig.path(ASK), {})
    assert (status, headers["Location"]) == (303, rig.path(PAGE) + SENT)
    assert _pending(rig) is not None
    _status, _headers, body = rig.get(who, rig.path(PAGE))
    assert "Changing Wi-Fi" in body and "wifi-progress--pending" in body
    assert 'action="%s"' % rig.path(CANCEL) in body
    status, headers, _body = rig.post(who, rig.path(CANCEL), {})
    assert (status, headers["Location"]) == (303, rig.path(PAGE))
    assert _pending(rig) is None


def test_the_request_records_who_asked_and_is_audited(rig):
    rig.post("co", rig.path(ASK), {})
    assert _pending(rig).requested_by == uss.CO_EMAIL
    rig.post("co", rig.path(CANCEL), {})
    rig.post("co", rig.path(CANCEL), {})
    assert _audit_rows(rig) == [
        ("device.wifi_change_request", rig.device_id, "ok", uss.CO_EMAIL),
        ("device.wifi_change_cancel", rig.device_id, "ok", uss.CO_EMAIL),
    ]


def test_a_stranger_changes_nothing(rig):
    unknown = rig.get("stranger", "/no-such-page-anywhere")
    status, _headers, body = rig.post("stranger", rig.path(ASK), {})
    assert (status, body) == (unknown[0], unknown[2])
    assert _pending(rig) is None


def test_a_post_without_the_anti_forgery_token_is_refused(rig):
    from urllib.parse import urlencode
    import companion_app_server as cas
    status, _headers, _body = cas.http_request(
        rig.server.url(rig.path(ASK)), "POST", data=urlencode({}).encode(),
        cookie=rig.cookies["owner"])
    assert status == 403
    assert _pending(rig) is None


def test_an_older_firmware_cannot_be_asked(rig):
    rig.write_report({uss.OWNED_MAC: (uss.OLD, [])})
    _status, _headers, body = rig.get("owner", rig.path(PAGE))
    assert "This frame needs a firmware update first." in body
    assert 'action="%s"' % rig.path(ASK) not in body
    rig.post("owner", rig.path(ASK), {})
    assert _pending(rig) is None
    assert _audit_rows(rig)[-1][2] == "denied"


@pytest.mark.parametrize("lang, sentence", (
    ("en", "Available after the frame's next check-in."),
    ("fr", "Disponible après le prochain contact du cadre.")))
def test_a_frame_without_a_reported_version_says_when_it_can_be_asked(rig, lang, sentence):
    rig.write_report({})
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang=lang)
    assert sentence.replace("'", "&#x27;") in body
    assert "firmware update first" not in body and "mis à jour" not in body
    assert 'action="%s"' % rig.path(ASK) not in body


def test_the_console_row_closes_the_settings_section_and_returns_there(rig):
    fleet = "/fleet?frame=%s" % rig.device_id
    back = fleet + "&tab=settings"
    _status, _headers, body = rig.get("admin", fleet)
    row = body.index("wifi-change-option")
    assert body.index("fleet-block--settings") < row < body.index("fleet-block--access")
    assert body.index("fleet-block--options") > row
    assert "console-row-icon" in body[row:row + 400]
    status, headers, _body = rig.post("admin", rig.path(ASK), {"from": "console"})
    assert (status, headers["Location"]) == (303, back)
    _status, _headers, body = rig.get("admin", fleet, lang="fr")
    assert "Demandé par %s" % fx.ADMIN_EMAIL in body
    assert "Annuler la demande" in body
    status, headers, _body = rig.post("admin", rig.path(CANCEL), {"from": "console"})
    assert (status, headers["Location"]) == (303, back)
    assert _pending(rig) is None


def test_only_an_administrator_is_sent_back_to_the_console(rig):
    status, headers, _body = rig.post("owner", rig.path(ASK), {"from": "console"})
    assert (status, headers["Location"]) == (303, rig.path(PAGE) + SENT)


def test_a_sent_request_is_confirmed_with_a_success_toast(rig):
    _status, headers, _body = rig.post("owner", rig.path(ASK), {})
    _status, _headers, body = rig.get("owner", headers["Location"])
    assert "toast--success" in body
    assert "Reconfiguration request sent" in body
    _status, _headers, body = rig.get("owner", headers["Location"], lang="fr")
    assert "Demande de reconfiguration envoyée" in body
    assert "Le cadre affichera son écran Wi-Fi à sa prochaine connexion." in body


def test_a_cancel_shows_no_request_toast(rig):
    rig.post("owner", rig.path(ASK), {})
    _status, headers, _body = rig.post("owner", rig.path(CANCEL), {})
    assert "flash=" not in headers["Location"]


def test_the_console_confirms_a_sent_request_with_its_toast(rig):
    fleet = "/fleet?frame=%s" % rig.device_id
    _status, headers, _body = rig.post("admin", rig.path(ASK), {"from": "console"})
    assert headers["Location"] == fleet + "&tab=settings"
    cookie = headers["Set-Cookie"].split(";", 1)[0]
    _status, _headers, body = fx.get(rig.server, rig.cookies["admin"] + "; " + cookie, fleet)
    assert "Reconfiguration request sent" in body


def test_the_request_file_holds_no_network_detail(rig):
    rig.post("owner", rig.path(ASK), {"ssid": "Home", "password": "hunter22"})
    with open(os.path.join(rig.frame_dir, wifi_setup_request.FILE_NAME)) as fh:
        stored = json.load(fh)
    assert set(stored) == {"requested_at", "requested_by", "lang"}


def _console_row(rig):
    _status, _headers, body = rig.get("admin", "/fleet?frame=%s" % rig.device_id, lang="fr")
    start = body.index('<li class="row fleet-option wifi-change-option')
    return body[start:body.index("</li>", start)]


def _checked_in(rig, seconds_ago):
    moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=seconds_ago)
    with history_db.open_db(rig.frame_dir) as conn:
        history_db.record_device_health(
            conn, moment.isoformat(), battery_mv=4000 + seconds_ago % 97, fw_version=CAPABLE)


def test_a_pending_request_waits_with_a_turning_mark(rig):
    assert "data-wifi-wait" not in _console_row(rig)
    rig.post("admin", rig.path(ASK), {"from": "console"})
    row = _console_row(rig)
    assert "data-wifi-wait" in row and 'class="wifi-wait"' in row
    assert "Annuler la demande" in row


def test_a_handed_request_waits_until_the_frame_is_back_on_a_network(rig):
    rig.post("admin", rig.path(ASK), {"from": "console"})
    handed = time.time() - 120
    assert wifi_setup_request.take(rig.frame_dir, CAPABLE, now=handed)
    _checked_in(rig, 121)
    row = _console_row(rig)
    assert "data-wifi-wait" in row and 'class="wifi-wait"' in row
    assert "En attente de sa reconnexion" in row
    assert "<form" not in row
    _checked_in(rig, 10)
    row = _console_row(rig)
    assert "data-wifi-wait" not in row
    assert "Reconnecté à un réseau à" in row
    assert 'action="%s"' % rig.path(ASK) in row


def test_a_frame_back_long_ago_shows_the_plain_row(rig):
    rig.post("admin", rig.path(ASK), {"from": "console"})
    assert wifi_setup_request.take(rig.frame_dir, CAPABLE, now=time.time() - 3 * 3600)
    _checked_in(rig, 2 * 3600)
    row = _console_row(rig)
    assert "data-wifi-wait" not in row and "Reconnecté" not in row


def test_frame_settings_waits_for_a_frame_on_its_setup_screen(rig):
    rig.post("owner", rig.path(ASK), {})
    assert wifi_setup_request.take(rig.frame_dir, CAPABLE, now=time.time() - 60)
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang="fr")
    assert "À vous\u00a0: scannez le code du cadre." in body
    assert "wifi-progress--setup" in body and "jusqu’à " in body
    assert "/static/wifi-setup-portrait-fr.png" in body


def test_the_change_row_opens_a_confirmation_with_the_frame_screen(rig):
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang="fr")
    assert 'href="#wifi-change-confirm"' in body and "data-modal-open" in body
    assert 'id="wifi-change-confirm"' in body and "Changer de Wi-Fi\u00a0?" in body
    assert "/static/wifi-setup-portrait-fr.png" in body
    assert "Scannez-le avec votre téléphone." in body
    assert 'action="%s"' % rig.path(ASK) in body

@pytest.mark.parametrize("landscape", [True, False])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_every_setup_screen_picture_is_served(landscape, lang):
    route = static_files.wifi_setup_preview_route(landscape, lang)
    with open(static_files.STATIC_ROUTES[route].path, "rb") as f:
        assert f.read(4) == b"\x89PNG"


def _refused(rig, reason=15):
    wifi_setup_result.note_report(rig.frame_dir, {"diag_wifi_refused": reason}, "fr")


def _joined(rig):
    wifi_setup_result.note_report(rig.frame_dir, {"diag_wifi_new": 1}, "fr")


def test_a_refused_password_shows_on_the_wifi_row_until_acknowledged(rig):
    _refused(rig)
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang="fr")
    assert "Mot de passe incorrect" in body and "Refusé" in body
    assert "Le cadre est resté sur l’ancien Wi-Fi." in body
    assert "Réessayer la configuration" in body and "J’ai compris" in body
    assert 'action="%s"' % rig.path(ACK) in body
    _status, _headers, body = rig.get("owner", rig.path(PAGE))
    assert "Wrong password" in body or "Refused" in body


def test_the_acknowledgement_clears_the_alert_and_is_audited(rig):
    _refused(rig)
    status, headers, _body = rig.post("owner", rig.path(ACK), {})
    assert (status, headers["Location"]) == (303, rig.path(PAGE))
    assert wifi_setup_result.read(rig.frame_dir) is None
    assert _audit_rows(rig)[-1][:3] == ("device.wifi_change_ack", rig.device_id, "ok")
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang="fr")
    assert "Refusé" not in body and "Changer de Wi-Fi" in body


def test_a_stranger_cannot_acknowledge(rig):
    _refused(rig)
    rig.post("stranger", rig.path(ACK), {})
    assert wifi_setup_result.read(rig.frame_dir) is not None


def test_a_retry_after_a_refusal_asks_again_and_clears_the_result(rig):
    _refused(rig)
    rig.post("owner", rig.path(ASK), {})
    assert _pending(rig) is not None
    assert wifi_setup_result.read(rig.frame_dir) is None


def test_a_joined_network_shows_a_connected_pill(rig):
    _joined(rig)
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang="fr")
    assert "Wi-Fi connecté" in body and "Connecté" in body
    assert "Le cadre utilise maintenant le nouveau réseau." in body
    assert 'action="%s"' % rig.path(ACK) not in body


def test_the_console_row_shows_the_refusal_its_reason_and_both_actions(rig):
    _refused(rig)
    row = _console_row(rig)
    assert "wifi-change-option--refused" in row
    assert "four-way-handshake-timeout" in row
    assert "wifi-change__ack-button" in row
    assert 'action="%s"' % rig.path(ASK) in row and 'action="%s"' % rig.path(ACK) in row
    status, headers, _body = rig.post("admin", rig.path(ACK), {"from": "console"})
    assert (status, headers["Location"]) == (
        303, "/fleet?frame=%s&tab=settings" % rig.device_id)
    assert "wifi-change-option--refused" not in _console_row(rig)


def test_the_console_row_shows_a_joined_network(rig):
    _joined(rig)
    row = _console_row(rig)
    assert "wifi-change-option--joined" in row and "Connecté" in row


def test_an_older_result_than_the_last_handover_is_not_shown(rig):
    wifi_setup_result.note_report(
        rig.frame_dir, {"diag_wifi_refused": 15}, "fr", now=time.time() - 300)
    rig.post("owner", rig.path(ASK), {})
    assert wifi_setup_request.take(rig.frame_dir, CAPABLE, now=time.time() - 60)
    _status, _headers, body = rig.get("owner", rig.path(PAGE), lang="fr")
    assert "Refusé" not in body
