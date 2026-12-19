# SPDX-License-Identifier: AGPL-3.0-only
"""The Activity page names a frame's profile: the one a preparation chose and
the old and new profile of a change, in English and French, from the served
page."""
import re
import time

import pytest

import fleet_console_support as fx
from companion import prefs
from server import frame_profile

_FUTURE = int(time.time()) + 100_000
_PREPARED_MAC = "02:00:00:00:00:01"


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    return server, fx.admin_cookie(server.state_dir)


def _append(state_dir, action, detail, target_type="device", target_id="d_00000001"):
    conn = fx.fleet_db.connect(state_dir)
    try:
        with fx.fleet_db.transaction(conn):
            fx.fleet_db.audit_append(
                conn, fx.ACTOR, action, target_type, target_id, "ok", detail, now=_FUTURE)
    finally:
        conn.close()


def _append_raw(state_dir, action, detail_text):
    """A row whose stored detail is exactly `detail_text`, JSON or not."""
    conn = fx.fleet_db.connect(state_dir)
    try:
        with fx.fleet_db.transaction(conn):
            conn.execute(
                "INSERT INTO audit_log (ts, actor_user_id, actor_label, source_ip, action,"
                " target_type, target_id, outcome, detail)"
                " VALUES (?, NULL, 'cli', NULL, ?, 'device', 'd_00000001', 'ok', ?)",
                (_FUTURE, action, detail_text))
    finally:
        conn.close()


def _prepare(state_dir, profile):
    conn = fx.fleet_db.connect(state_dir)
    try:
        fx.fleet_ops.prepare_commit(
            conn, state_dir, _PREPARED_MAC, fx.hardware.LEGACY_KEY, "fw-v1.2.0",
            "ab" * 32, fx.ACTOR, profile=profile)
    finally:
        conn.close()


def _page(server, cookie, lang="en", query="?category=frames"):
    if lang == "fr":
        cookie += "; sp_ui_lang=fr"
    status, _headers, html = fx.get(server, cookie, "/audit" + query)
    assert status == 200
    return html


def _rows(html):
    return re.findall(r'<li class="audit-event">.*?</li>', html, re.S)


def _profile_items(row):
    """The (label, value) of each profile line a row shows behind its chevron."""
    return re.findall(
        r'<div class="audit-event__item audit-event__item--profile"><dt>([^<]*)</dt>'
        r'<dd>([^<]*)</dd></div>', row)


def _rows_with(html, label):
    return [row for row in _rows(html) if label in row]


@pytest.mark.parametrize("lang,action,expected", [
    ("en", "Frame prepared", [("Profile", "Photo")]),
    ("fr", "Cadre préparé", [("Profil", "Photo")]),
])
def test_a_preparation_names_the_profile_it_chose(rig, lang, action, expected):
    server, cookie = rig
    _prepare(server.state_dir, "photo")
    [row] = [r for r in _rows_with(_page(server, cookie, lang), action) if _profile_items(r)]
    assert _profile_items(row) == expected


def test_a_preparation_with_each_profile_shows_its_name_in_french(rig):
    server, cookie = rig
    _append(server.state_dir, "frame.prepare", {"mac": "02:00:00:00:00:09", "profile": "both"})
    _append(server.state_dir, "frame.prepare", {"mac": "02:00:00:00:00:0a", "profile": "plane"})
    rows = _rows_with(_page(server, cookie, "fr"), "Cadre préparé")
    shown = sorted(item for row in rows for item in _profile_items(row))
    assert shown == [("Profil", "Avion"), ("Profil", "Les deux")]


def test_a_preparation_written_before_profiles_shows_no_profile_line(rig):
    server, cookie = rig
    _append(server.state_dir, "frame.prepare", {"mac": "02:00:00:00:00:09", "mode": "new"})
    html = _page(server, cookie)
    rows = _rows_with(html, "Frame prepared")
    assert rows and all(_profile_items(row) == [] for row in rows)
    assert "audit-event__item--profile" not in html


@pytest.mark.parametrize("lang,action,expected", [
    ("en", "Profile changed", [("Profile", "Plane → Photo")]),
    ("fr", "Profil modifié", [("Profil", "Avion → Photo")]),
])
def test_a_profile_change_names_the_old_and_new_profile(rig, lang, action, expected):
    server, cookie = rig
    _append(server.state_dir, "frame.profile", {"old": None, "new": "photo"})
    html = _page(server, cookie, lang)
    [row] = _rows_with(html, action)
    assert _profile_items(row) == expected
    assert "frame.profile" not in html
    assert "Other action" not in html and "Autre action" not in html


def test_a_change_written_by_the_profile_operation_is_listed_with_its_names(rig):
    server, cookie = rig
    conn = fx.fleet_db.connect(server.state_dir)
    try:
        frame_profile.set_profile(conn, fx.ACTOR, fx.MAC_OWNED, "both")
    finally:
        conn.close()
    [row] = _rows_with(_page(server, cookie), "Profile changed")
    assert _profile_items(row) == [("Profile", "Plane → Both")]


@pytest.mark.parametrize("detail_text", [
    '{"old": "photo"}',
    '{"old": "<script>", "new": 7}',
    '{}',
    '["photo", "both"]',
    'not json',
    None,
])
def test_a_malformed_profile_change_renders_and_reads_as_plane(rig, detail_text):
    server, cookie = rig
    _append_raw(server.state_dir, "frame.profile", detail_text)
    html = _page(server, cookie)
    [row] = _rows_with(html, "Profile changed")
    [(label, value)] = _profile_items(row)
    assert label == "Profile"
    old, new = value.split(" → ")
    assert {old, new} <= {"Photo", "Plane"}
    assert "<script>" not in html.split('class="audit-event"', 1)[1]
    assert "Plane" in value


def test_the_frames_chip_lists_profile_changes_and_the_users_chip_does_not(rig):
    server, cookie = rig
    _append(server.state_dir, "frame.profile", {"old": "plane", "new": "both"})
    assert _rows_with(_page(server, cookie, query="?category=frames"), "Profile changed")
    assert not _rows_with(_page(server, cookie, query="?category=users"), "Profile changed")
    assert _rows_with(_page(server, cookie, query=""), "Profile changed")
