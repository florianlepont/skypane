# SPDX-License-Identifier: AGPL-3.0-only
"""The read-only Audit log page and the release audit events, over real HTTP."""
import hashlib
import html
import re
import time

import pytest

import fleet_console_support as fx
from companion import prefs, routes, throttle
from companion.console import pairing as console_pairing
from companion.pages import audit_page, update_page
from companion_app_server import get, http_request, login, with_csrf
from server import atomic_io
from server.firmware import registry as fr
from skypane_fw_image import build_image

_NOW = "2026-09-28T12:00:00+00:00"
_RUNNING = "fw-v1.2.0"
_OLDER = "fw-v1.1.0"


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    return server, seed, fx.admin_cookie(server.state_dir)


_FUTURE = int(time.time()) + 100_000


def _append(state_dir, count, action="frame.register", outcome="ok", start=_FUTURE,
            actor=fx.ACTOR, target_id="d_00000001", target_type="device"):
    conn = fx.fleet_db.connect(state_dir)
    try:
        with fx.fleet_db.transaction(conn):
            for index in range(count):
                fx.fleet_db.audit_append(
                    conn, actor, action, target_type, target_id, outcome,
                    {"n": index}, now=start + index)
    finally:
        conn.close()


def _page(server, cookie, query=""):
    return fx.get(server, cookie, "/audit" + query)


def _rows(html):
    return re.findall(r'<li class="audit-event">.*?</li>', html, re.S)


def test_events_are_listed_newest_first_with_every_column(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 3, action="pairing.claim", start=_FUTURE)
    _append(server.state_dir, 1, action="device.retire", outcome="denied", start=_FUTURE + 100)
    status, _headers, html = _page(server, cookie)
    assert status == 200
    rows = _rows(html)
    assert "Frame retired" in rows[0] and "Refused" in rows[0]
    assert "Pairing code claimed" in rows[1] and "Success" in rows[1]
    assert 'class="time-value"' in rows[0]
    for head in ("When", "Who", "Action", "Outcome"):
        assert ">%s</span>" % head in html
    for label in ("Target", "From", "Exact date", "Author"):
        assert "<dt>%s</dt>" % label in rows[0]
    assert "<details" in rows[0] and "<summary" in rows[0]
    assert "127.0.0.1" in rows[0]
    assert "pairing.claim" not in html and "device.retire" not in html


def test_ids_break_ties_newest_first(rig):
    server, _seed, cookie = rig
    conn = fx.fleet_db.connect(server.state_dir)
    try:
        with fx.fleet_db.transaction(conn):
            for action in ("user.invite", "user.role"):
                fx.fleet_db.audit_append(
                    conn, fx.ACTOR, action, "user", "1", "ok", None, now=_FUTURE)
    finally:
        conn.close()
    rows = _rows(_page(server, cookie)[2])
    assert "Role changed" in rows[0] and "User invited" in rows[1]


def test_fifty_rows_per_page_with_older_and_newer_links(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 120)
    count_before = len(fx.audit_rows(server.state_dir))
    html = _page(server, cookie)[2]
    assert len(_rows(html)) == 50
    assert 'href="/audit?page=2"' in html and ">Older<" in html and ">Newer<" not in html
    second = _page(server, cookie, "?page=2")[2]
    assert len(_rows(second)) == 50
    assert 'href="/audit"' in second and ">Newer<" in second and ">Older<" in second
    last = _page(server, cookie, "?page=3")[2]
    assert len(_rows(last)) == count_before - 100
    assert ">Older<" not in last and ">Newer<" in last


@pytest.mark.parametrize("raw", ["abc", "-3", "0", "", "1.5", "99999999999999999999",
                                 "999999", "%00", "%D9%A3"])
def test_odd_page_values_fall_back_safely(rig, raw):
    server, _seed, cookie = rig
    _append(server.state_dir, 60)
    status, _headers, html = _page(server, cookie, "?page=" + raw)
    assert status == 200
    assert 1 <= len(_rows(html)) <= 50


def test_the_chips_are_plain_links_and_filter(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 2, action="pairing.claim")
    _append(server.state_dir, 2, action="user.role")
    _append(server.state_dir, 1, action="release.install", outcome="failed")
    _append(server.state_dir, 1, action="device.retire", outcome="denied")
    html = _page(server, cookie)[2]
    nav = re.search(r'<nav class="filter-bar__chips filter-bar__chips--links".*?</nav>', html, re.S).group(0)
    for label in ("All", "Pairing", "Frames", "Users", "Locations", "Releases", "Failed"):
        assert ">%s<" % label in nav
    assert "<script" not in nav and "<input" not in nav
    assert nav.count('aria-current="true"') == 1
    total = len(fx.audit_rows(server.state_dir))
    assert "%d events" % total in html
    pairing = _page(server, cookie, "?category=pairing")[2]
    assert "2 events" in pairing and len(_rows(pairing)) == 2
    users = _page(server, cookie, "?category=users")[2]
    assert "Role changed" in users and "Pairing code claimed" not in users
    failed = _page(server, cookie, "?category=failed")[2]
    assert "2 events" in failed
    assert "Failed" in failed and "Refused" in failed
    assert _page(server, cookie, "?category=bogus")[2].count('<li class="audit-event">') == min(
        50, total)


def test_one_event_uses_the_singular_count(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action="location.add", target_type="location")
    assert "1 event<" in _page(server, cookie, "?category=locations")[2]


def test_empty_states(app_server_in_process):
    server = app_server_in_process
    fx.seed_users(server.state_dir)
    cookie = fx.admin_cookie(server.state_dir)
    html = _page(server, cookie)[2]
    assert "Nothing recorded yet" in html
    assert "Actions such as pairing, role changes and releases will appear here." in html
    filtered = _page(server, cookie, "?category=releases")[2]
    assert "No events match this filter" in filtered
    assert "empty-state--filter" in filtered
    assert "Choose All to see every event." in filtered


def test_a_failed_claim_row_shows_no_target_and_never_the_guess(rig, monkeypatch):
    server, seed, cookie = rig
    monkeypatch.setattr(
        console_pairing, "SESSION_THROTTLE", throttle.LockoutThrottle(limit=5, lockout_s=300))
    monkeypatch.setattr(
        console_pairing, "GLOBAL_THROTTLE", throttle.LockoutThrottle(limit=20, lockout_s=900))
    fx.issue_code(server.state_dir, seed.pending_id)
    guess = "WXYZ7654"
    status, _headers, _body = fx.post(server, cookie, "/pair-frame", {
        "code": guess, "owner_user_id": str(seed.owner_id)})
    assert status == 303
    status, _headers, html = _page(server, cookie)
    assert status == 200
    assert guess not in html and fx.FAKE_CODE not in html
    row = _rows(html)[0]
    assert "Pairing code claimed" in row and "Failed" in row
    assert '<span class="cell-primary">-</span>' in row


def test_actor_and_target_texts(rig):
    server, seed, cookie = rig
    _append(server.state_dir, 1, actor=fx.fleet_db.AuditActor(None, "cli", None),
            action="frame.register", target_type="pending", target_id=seed.pending_id)
    _append(server.state_dir, 1, actor=fx.fleet_db.AuditActor(None, "frame:p_00000000", None),
            action="pairing.issue", target_type="pending", target_id="p_00000000")
    _append(server.state_dir, 1, actor=fx.fleet_db.AuditActor(seed.admin_id, fx.ADMIN_EMAIL, "1.2.3.4"),
            action="device.reassign", target_id=seed.owned_id, start=_FUTURE + 1000)
    rows = _rows(_page(server, cookie)[2])
    assert fx.ADMIN_EMAIL in rows[0] and "Kitchen" in rows[0] and seed.owned_id in rows[0]
    assert '<span class="audit-event__who">Frame</span>' in rows[1]
    assert '<span class="audit-event__who">System</span>' in rows[2]


def test_unknown_action_keys_get_a_generic_label(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action="mystery.thing")
    html = _page(server, cookie)[2]
    assert "Other action" in html and "mystery.thing" not in html


def test_stored_text_is_escaped(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, actor=fx.fleet_db.AuditActor(
        None, "<script>alert(1)</script>", "<img src=x>"),
        target_id="<b>bold</b>")
    html = _page(server, cookie)[2]
    assert "<script>alert(1)" not in html and "<img src=x>" not in html
    assert "<b>bold</b>" not in html
    assert "&lt;script&gt;" in html


def test_the_page_is_read_only(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 3)
    html = _page(server, cookie)[2]
    body = html[html.index('<main'):html.index('</main>')]
    # The only form is the search: a GET that changes nothing, with no button of its own.
    forms = re.findall(r"<form[^>]*>", body)
    assert len(forms) == 1 and 'method="get"' in forms[0] and 'role="search"' in forms[0], forms
    assert "<button" not in body
    audit_routes = [
        route for route in routes.ROUTES
        if (route.matcher.path if isinstance(route.matcher, routes.Exact)
            else route.matcher.prefix).startswith("/audit")]
    assert [(route.method, route.matcher) for route in audit_routes] == [
        ("GET", routes.Exact("/audit"))]
    status, _headers, _body = fx.post(server, cookie, "/audit", {})
    unknown = http_request(server.url("/no-such-path"), "POST", data=with_csrf(cookie, {}),
                           cookie=cookie)
    assert status == unknown[0] == 404


def test_users_and_anonymous_callers(rig):
    server, _seed, _cookie = rig
    assert fx.get(server, fx.user_cookie(server.state_dir), "/audit")[0] == 404
    status, headers, _ = http_request(server.url("/audit"))
    assert status in (302, 303) and headers["Location"]


def test_the_audit_page_has_french_text(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action="pairing.claim")
    status, _headers, html = fx.get(server, cookie + "; sp_ui_lang=fr", "/audit")
    assert status == 200
    assert "Code d’association utilisé" in html
    assert "Activité" in html
    assert "Pairing code claimed" not in html


_HISTORY_ACTIONS = (
    ("device.history_archive", "History archived", "Historique archivé"),
    ("device.history_export", "Battery history downloaded",
     "Historique de batterie téléchargé"),
    ("device.battery_clean_since", "Clean battery date recorded",
     "Date de début propre enregistrée"),
)


@pytest.mark.parametrize("action,label,_french", _HISTORY_ACTIONS)
def test_history_actions_are_named_in_english(rig, action, label, _french):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action=action)
    html = _page(server, cookie)[2]
    assert label in _rows(html)[0]
    assert "Other action" not in html and action not in html


@pytest.mark.parametrize("action,_label,french", _HISTORY_ACTIONS)
def test_history_actions_are_named_in_french(rig, action, _label, french):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action=action)
    html = fx.get(server, cookie + "; sp_ui_lang=fr", "/audit")[2]
    assert french in _rows(html)[0]
    assert "Autre action" not in html


_POLICY_ACTIONS = (
    ("release.recommend", "Release promoted", "Version promue"),
    ("release.recommend_clear", "Promotion stopped", "Promotion arrêtée"),
    ("release.pause", "Release paused", "Version mise en pause"),
    ("release.resume", "Release resumed", "Version reprise"),
    ("release.critical", "Release marked critical", "Version marquée critique"),
    ("release.retry", "Frame retried", "Cadre relancé"),
)


@pytest.mark.parametrize("action,label,_french", _POLICY_ACTIONS)
def test_release_policy_actions_are_named_in_english(rig, action, label, _french):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action=action, target_type="release", target_id="legacy")
    html = _page(server, cookie)[2]
    assert label in _rows(html)[0]
    assert "Other action" not in html and action not in html


@pytest.mark.parametrize("action,_label,french", _POLICY_ACTIONS)
def test_release_policy_actions_are_named_in_french(rig, action, _label, french):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action=action, target_type="release", target_id="legacy")
    html = fx.get(server, cookie + "; sp_ui_lang=fr", "/audit")[2]
    assert french in _rows(html)[0]
    assert "Autre action" not in html


def test_the_releases_chip_lists_the_policy_rows(rig):
    server, _seed, cookie = rig
    for action, _label, _french in _POLICY_ACTIONS:
        _append(server.state_dir, 1, action=action, target_type="release", target_id="legacy")
    _append(server.state_dir, 1, action="user.role")
    releases = _page(server, cookie, "?category=releases")[2]
    assert "6 events<" in releases and "Role changed" not in releases


def test_the_frames_and_failed_chips_list_the_history_rows(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action="device.history_archive")
    _append(server.state_dir, 1, action="device.history_export")
    _append(server.state_dir, 1, action="device.battery_clean_since")
    _append(server.state_dir, 1, action="device.history_archive", outcome="failed")
    _append(server.state_dir, 3, action="user.role")
    frames = _page(server, cookie, "?category=frames")[2]
    assert "Other action" not in frames and "Role changed" not in frames
    for label in ("History archived", "Battery history downloaded",
                  "Clean battery date recorded"):
        assert label in frames
    failed = _page(server, cookie, "?category=failed")[2]
    assert "1 event<" in failed
    assert "History archived" in _rows(failed)[0] and "Failed" in _rows(failed)[0]


_PREPARE_ACTIONS = (
    ("frame.prepare", "Frame prepared", "Cadre préparé"),
    ("frame.reset", "Frame reset", "Cadre réinitialisé"),
    ("frame.selftest", "Frame self-test", "Autotest du cadre"),
)


def _prepare_events(state_dir):
    """A prepared frame, a reset frame and a refused preparation, written by
    the operation itself."""
    actor = fx.ACTOR
    conn = fx.fleet_db.connect(state_dir)
    try:
        fx.fleet_ops.prepare_commit(
            conn, state_dir, "02:00:00:00:00:01", fx.hardware.LEGACY_KEY, _RUNNING,
            "ab" * 32, actor, profile="plane")
        fx.fleet_ops.prepare_commit(
            conn, state_dir, fx.MAC_PENDING, fx.hardware.LEGACY_KEY, _RUNNING,
            "cd" * 32, actor, replace=True)
        with pytest.raises(fx.fleet_ops.PrepareRefused):
            fx.fleet_ops.prepare_commit(
                conn, state_dir, fx.MAC_LIVE, fx.hardware.LEGACY_KEY, _RUNNING,
                "ef" * 32, actor, profile="plane")
    finally:
        conn.close()


@pytest.mark.parametrize("action,label,_french", _PREPARE_ACTIONS)
def test_prepare_actions_are_named_in_english(rig, action, label, _french):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action=action)
    html = _page(server, cookie)[2]
    assert label in _rows(html)[0]
    assert "Other action" not in html and action not in html


@pytest.mark.parametrize("action,_label,french", _PREPARE_ACTIONS)
def test_prepare_actions_are_named_in_french(rig, action, _label, french):
    server, _seed, cookie = rig
    _append(server.state_dir, 1, action=action)
    html = fx.get(server, cookie + "; sp_ui_lang=fr", "/audit")[2]
    assert french in _rows(html)[0]
    assert "Autre action" not in html and action not in html


def test_prepare_events_written_by_the_operation_show_under_the_frames_filter(rig):
    server, _seed, cookie = rig
    _prepare_events(server.state_dir)
    frames = _page(server, cookie, "?category=frames")[2]
    rows = _rows(frames)
    # The seeded fleet registered its pending frame, then three events above.
    assert len(rows) == 4
    assert sum("Frame prepared" in row for row in rows) == 2
    assert sum("Frame reset" in row for row in rows) == 1
    denied = [row for row in rows if "Refused" in row]
    assert len(denied) == 1 and "Frame prepared" in denied[0]
    assert "Other action" not in frames
    assert "frame.prepare" not in frames and "frame.reset" not in frames
    for secret in ("ab" * 32, "cd" * 32, "ef" * 32):
        assert secret not in frames
    pairing = _page(server, cookie, "?category=pairing")[2]
    assert "Frame prepared" not in pairing


def test_a_refused_prepare_row_is_refused_in_french_too(rig):
    server, _seed, cookie = rig
    _prepare_events(server.state_dir)
    html = fx.get(server, cookie + "; sp_ui_lang=fr", "/audit?category=frames")[2]
    denied = [row for row in _rows(html) if "Refusé" in row]
    assert len(denied) == 1 and "Cadre préparé" in denied[0]
    assert any("Cadre réinitialisé" in row for row in _rows(html))


def _record_selftest(state_dir, label_id, **words):
    conn = fx.fleet_db.connect(state_dir)
    try:
        return fx.fleet_ops.record_selftest(
            conn, fx.ACTOR, label_id, **{"wifi": "ok", "battery": "ok", "display": "ok", **words})
    finally:
        conn.close()


def _prepared_label(state_dir):
    conn = fx.fleet_db.connect(state_dir)
    try:
        done = fx.fleet_ops.prepare_commit(
            conn, state_dir, "02:00:00:00:00:01", fx.hardware.LEGACY_KEY, _RUNNING,
            "ab" * 32, fx.ACTOR, profile="plane")
    finally:
        conn.close()
    return done.label_id


def _detail_words(row):
    """The (check name, word) pairs a row shows behind its chevron."""
    return re.findall(
        r'<div class="audit-event__item audit-event__item--check"><dt>([^<]*)</dt>'
        r'<dd>([^<]*)</dd></div>', row)


def test_selftest_rows_show_the_action_and_the_three_words_in_english(rig):
    server, _seed, cookie = rig
    label = _prepared_label(server.state_dir)
    assert _record_selftest(server.state_dir, label, battery="confirmed", display="failed")
    frames = _page(server, cookie, "?category=frames")[2]
    row = [r for r in _rows(frames) if "Frame self-test" in r][0]
    assert _detail_words(row) == [
        ("Wi-Fi", "Passed"), ("Battery", "Confirmed"), ("Display", "Failed")]
    assert "Failed" in row.split("audit-event__outcome")[1]
    assert "Other action" not in frames and "frame.selftest" not in frames
    every = _page(server, cookie)[2]
    assert any("Frame self-test" in r for r in _rows(every))


def test_selftest_rows_show_the_three_words_in_french(rig):
    server, _seed, cookie = rig
    label = _prepared_label(server.state_dir)
    assert _record_selftest(server.state_dir, label, battery="confirmed", display="failed")
    html = fx.get(server, cookie + "; sp_ui_lang=fr", "/audit?category=frames")[2]
    row = [r for r in _rows(html) if "Autotest du cadre" in r][0]
    assert _detail_words(row) == [
        ("Wi-Fi", "Réussi"), ("Batterie", "Confirmé"), ("Écran", "Échec")]


def test_selftest_a_row_with_anything_but_the_three_words_shows_no_value(rig):
    server, _seed, cookie = rig
    stored = [
        {"wifi": "ok", "battery": "ok", "display": "ok", "ssid": "HomeNet-7731"},
        {"wifi": "ok", "battery": "ok", "display": "ok", "mv": 3871},
        {"wifi": "ok", "battery": "ok", "display": "ok", "extra": "ok"},
        {"wifi": "ok", "battery": "HomeNet-7731", "display": "ok"},
        {"wifi": "ok", "battery": "unknown", "display": "ok"},
        {"wifi": "ok", "battery": "ok"},
        ["ok", "ok", "ok"],
    ]
    conn = fx.fleet_db.connect(server.state_dir)
    try:
        with fx.fleet_db.transaction(conn):
            for index, detail in enumerate(stored):
                fx.fleet_db.audit_append(
                    conn, fx.ACTOR, "frame.selftest", "pending", "p_00000001", "failed",
                    detail, now=_FUTURE + index)
    finally:
        conn.close()
    html = _page(server, cookie, "?category=frames")[2]
    rows = [r for r in _rows(html) if "Frame self-test" in r]
    assert len(rows) == len(stored)
    for row in rows:
        assert _detail_words(row) == []
    for leaked in ("HomeNet", "7731", "3871", "unknown"):
        assert leaked not in html


def _append_calibration(state_dir, detail, start=_FUTURE):
    conn = fx.fleet_db.connect(state_dir)
    try:
        with fx.fleet_db.transaction(conn):
            fx.fleet_db.audit_append(
                conn, fx.ACTOR, "frame.calibration", "device", "d_00000001", "ok",
                detail, now=start)
    finally:
        conn.close()


def _margin_items(row):
    """The (label, value) pairs a calibration row shows behind its chevron."""
    return [(html.unescape(label), html.unescape(value)) for label, value in re.findall(
        r'<div class="audit-event__item audit-event__item--margins"><dt>([^<]*)</dt>'
        r'<dd>([^<]*)</dd></div>', row)]


def test_a_calibration_row_is_named_in_both_languages_and_never_other_action(rig):
    server, _seed, cookie = rig
    _append_calibration(server.state_dir, {"old": None, "new": [40, 20, 44, 6]})
    for query in ("", "?category=frames"):
        html = _page(server, cookie, query)[2]
        assert any("Frame calibration" in row for row in _rows(html)), query
        assert "Other action" not in html and "frame.calibration" not in html
    french = fx.get(server, cookie + "; sp_ui_lang=fr", "/audit?category=frames")[2]
    assert any("Calibrage du cadre" in row for row in _rows(french))
    assert "Autre action" not in french


def test_a_calibration_row_shows_the_old_and_new_values_in_the_page_language(rig):
    server, _seed, cookie = rig
    _append_calibration(server.state_dir, {"old": [48, 30, 50, 2], "new": None})
    row = _rows(_page(server, cookie, "?category=frames")[2])[0]
    assert _margin_items(row) == [
        ("Before", "Left 48, top 30, right 50, bottom 2"), ("After", "Type's window")]
    french = fx.get(server, cookie + "; sp_ui_lang=fr", "/audit?category=frames")[2]
    assert _margin_items(_rows(french)[0]) == [
        ("Avant", "Gauche 48, haut 30, droite 50, bas 2"), ("Après", "Fenêtre du type")]


@pytest.mark.parametrize("detail", [
    {"old": None, "new": [1, 2, 3, 4], "mac": "aa:bb:cc:00:00:01"},
    {"old": None},
    {"old": [1, 2, 3], "new": None},
    {"old": [1, 2, 3, "4"], "new": None},
    {"old": [1, 2, 3, 4.0], "new": None},
    {"old": [1, 2, 3, True], "new": None},
    {"old": [1, 2, 3, 201], "new": None},
    {"old": [1, 2, 3, -1], "new": None},
    {"old": {"left": 1}, "new": None},
    {"old": "1,2,3,4", "new": None},
])
def test_a_calibration_detail_that_is_not_exactly_two_margin_values_shows_nothing(rig, detail):
    server, _seed, cookie = rig
    _append_calibration(server.state_dir, detail)
    row = _rows(_page(server, cookie, "?category=frames")[2])[0]
    assert "Frame calibration" in row and _margin_items(row) == []
    assert "aa:bb:cc:00:00:01" not in row


def test_every_action_label_has_a_french_string():
    from companion import i18n_fr
    for message in audit_page.ACTION_LABELS.values():
        assert message.msg_id in i18n_fr.BY_ID


# --- release events -----------------------------------------------------------


def _seed_releases(state_dir):
    import os
    os.makedirs(str(state_dir), exist_ok=True)
    for version in (_OLDER, _RUNNING):
        image_path = os.path.join(str(state_dir), version + ".bin")
        image = build_image(version)
        with open(image_path, "wb") as fh:
            fh.write(image)
        fr.publish_release(str(state_dir), {
            "version": version, "sha256": hashlib.sha256(image).hexdigest(),
            "size": len(image), "released_at": _NOW, "commit": "a" * 40,
            "hardware_type": fr.hardware.LEGACY_KEY, "notes": ["release " + version],
        }, image_path, now=_NOW)
    atomic_io.atomic_write(fr.device_report_path(str(state_dir)), (
        '{"schema": 1, "next_seq": 1, "devices": {"dev1": {"fw_version": "%s", '
        '"reported_at": "%s", "events": []}}}' % (_RUNNING, _NOW)))


@pytest.fixture
def release_server(make_app_server):
    return make_app_server(seed=_seed_releases)


def _post(server, path, cookie, data=None):
    return http_request(
        server.base_url() + path, method="POST", data=with_csrf(cookie, data), cookie=cookie,
        extra_headers={"Origin": server.base_url()})


def test_install_and_cancel_write_audit_rows(release_server):
    server = release_server
    cookie = login(server)
    status, headers, _ = _post(
        server, update_page.INSTALL_ROUTE, cookie, {"version": _OLDER, "confirm": "yes"})
    assert status == 303 and headers["Location"] == "/fleet?frame=%s&view=versions" % server.frame_id
    status, headers, _ = _post(server, update_page.CANCEL_ROUTE, cookie)
    assert status == 303 and headers["Location"] == "/fleet?frame=%s&view=versions" % server.frame_id
    rows = fx.audit_rows(server.state_dir)
    install = [r for r in rows if r["action"] == "release.install"]
    cancel = [r for r in rows if r["action"] == "release.cancel"]
    assert len(install) == 1 and len(cancel) == 1
    assert install[0]["outcome"] == "ok" and cancel[0]["outcome"] == "ok"
    assert install[0]["target_id"] == fr.hardware.LEGACY_KEY
    assert install[0]["actor_label"] and install[0]["actor_user_id"] is not None
    assert _OLDER in install[0]["detail"]
    page = get(server, "/audit", cookie=cookie)[2].decode("utf-8")
    assert "Release install scheduled" in page and "Release install cancelled" in page


def test_a_refused_install_is_audited_as_failed(release_server):
    server = release_server
    cookie = login(server)
    status, headers, _ = _post(
        server, update_page.INSTALL_ROUTE, cookie, {"version": "fw-v9.9.9", "confirm": "yes"})
    assert status == 303 and headers["Location"].startswith(
        "/fleet?frame=%s&view=versions&flash=" % server.frame_id)
    rows = [r for r in fx.audit_rows(server.state_dir) if r["action"] == "release.install"]
    assert [r["outcome"] for r in rows] == ["failed"]


def test_the_confirm_step_writes_no_audit_row(release_server):
    server = release_server
    cookie = login(server)
    status, _headers, _ = _post(
        server, update_page.INSTALL_ROUTE, cookie, {"version": _OLDER})
    assert status == 200
    assert fx.audit_rows(server.state_dir, "release.install") == []


def test_a_search_narrows_the_list_and_keeps_the_chip_and_the_text(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 3, action="frame.register", target_id="d_aaaa1111")
    _append(server.state_dir, 2, action="device.rename", target_id="d_bbbb2222")
    html = _page(server, cookie, "?q=renamed")[2]
    assert len(_rows(html)) == 2
    assert re.search(r"2 of \d+ events", html)
    assert 'name="q" value="renamed"' in html
    # The pager and the chips carry the text.
    assert "q=renamed" in html[html.index('data-tabs="audit"'):]


def test_a_search_with_no_match_says_so_and_offers_to_clear(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 2)
    html = _page(server, cookie, "?q=zzz%3Cb%3E")[2]
    assert not _rows(html)
    assert "No event matches" in html and "zzz&lt;b&gt;" in html
    assert 'href="/audit"' in html


def test_a_search_text_is_cleaned_and_bounded(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 1)
    html = _page(server, cookie, "?q=" + "a%00%0a" * 100)[2]
    value = re.search(r'name="q" value="([^"]*)"', html).group(1)
    assert len(value) <= audit_page.MAX_SEARCH_CHARS and "\x00" not in value


def test_events_are_grouped_under_a_heading_for_each_day(rig):
    server, _seed, cookie = rig
    _append(server.state_dir, 2, start=_FUTURE)
    _append(server.state_dir, 2, start=_FUTURE - 3 * 86400)
    html = _page(server, cookie)[2]
    # The rig's own sign-in event may add a third day; the two seeded days are always there.
    assert html.count('class="audit-day"') >= 2
