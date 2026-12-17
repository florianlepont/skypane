# SPDX-License-Identifier: AGPL-3.0-only
"""The Console CSV downloads over real HTTP: the health per frame per day
and the tester feedback, their headers, columns and formula-safe cells, the
audit row written before the first byte, the refusals, and the ⋮ menus and
Activity labels that lead to them."""
import csv
import io
import json
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone

import pytest

import health_seed
from companion import health_csv
from companion.console import csv_export
from companion_app_server import InProcessAppServer, http_request, session_cookie_for_state_dir
from companion_markup import parse_html
from provisioned_fleet import (
    ADMIN_EMAIL, NAME_A1, USER_A_EMAIL, device_dir, provision_fleet)
from server import feedback, fleet_db

HEALTH = "/fleet/export/health.csv"
FEEDBACK = "/console/export/feedback.csv"
_STATE = json.dumps({
    "battery_percent": 42, "crashes_24h": 1, "failed_wakes_24h": 2,
    "firmware_version": "1.4.0", "last_checkin_at": 1_765_000_000,
    "update_failed": True, "ssid": "HomeNet"})


class _Rig:
    def __init__(self, state_dir):
        self.state_dir = str(state_dir)
        self.server = InProcessAppServer(self.state_dir)
        self.fleet = provision_fleet(self.state_dir)
        conn = fleet_db.connect(self.state_dir)
        try:
            fleet_db.set_user_names(conn, self.fleet.a_id, "Alice", "Martin")
        finally:
            conn.close()
        self.cookies = {
            "admin": session_cookie_for_state_dir(self.state_dir, ADMIN_EMAIL),
            "user": session_cookie_for_state_dir(self.state_dir, USER_A_EMAIL, "user"),
            None: None,
        }

    def add(self, message, state=_STATE, status=feedback.UNREAD, ago=60):
        conn = fleet_db.connect(self.state_dir)
        try:
            with fleet_db.transaction(conn):
                cursor = conn.execute(
                    "INSERT INTO feedback (user_id, device_id, frame_name, message, state_json,"
                    " status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (self.fleet.a_id, self.fleet.a1, NAME_A1, message, state, status,
                     int(time.time()) - ago))
            return int(cursor.lastrowid)
        finally:
            conn.close()

    def get(self, path, who="admin", method="GET", lang=None):
        headers = {"Accept-Language": lang} if lang else {}
        return http_request(self.server.url(path), method=method, cookie=self.cookies[who],
                            extra_headers=headers)

    def audit_rows(self, action=None):
        conn = fleet_db.connect_readonly(self.state_dir)
        try:
            rows = [dict(row) for row in conn.execute(
                "SELECT * FROM audit_log WHERE action LIKE 'device.%_export' ORDER BY id")]
        finally:
            conn.close()
        return [row for row in rows if action is None or row["action"] == action]


@pytest.fixture
def rig(tmp_path):
    built = _Rig(tmp_path / "state")
    yield built
    built.server.stop()


def _today():
    return datetime.now(health_csv.PARIS).date().isoformat()


def _table(body):
    return list(csv.reader(io.StringIO(body.decode("utf-8"), newline="")))


def test_the_health_download_is_a_csv_with_the_health_columns_and_is_audited(rig):
    start = datetime.now(timezone.utc) - timedelta(days=2)
    health_seed.seed_checkins(
        device_dir(rig.state_dir, rig.fleet.a1), start, start + timedelta(hours=2), 300)

    status, headers, body = rig.get(HEALTH)

    assert status == 200
    assert headers["Content-Type"] == "text/csv; charset=utf-8"
    assert headers["Content-Disposition"] == (
        'attachment; filename="skypane-health-%s.csv"' % _today())
    assert headers["Cache-Control"] == "no-store"
    assert headers["Content-Length"] == str(len(body))
    assert not body.startswith(b"\xef\xbb\xbf")
    assert body.split(b"\n")[0].endswith(b"\r")
    table = _table(body)
    assert tuple(table[0]) == health_csv.HEADER
    assert {row[1] for row in table[1:]} == {rig.fleet.a1}
    assert len(table) - 1 == 3
    rows = rig.audit_rows(csv_export.ACTION_HEALTH_EXPORT)
    assert len(rows) == 1
    assert (rows[0]["target_type"], rows[0]["target_id"], rows[0]["outcome"]) == (
        "fleet", None, "ok")
    assert json.loads(rows[0]["detail"]) == {"scope": "health", "rows": 3}


def test_the_feedback_download_has_the_feedback_columns_and_every_kept_message(rig):
    rig.add("The picture is lovely.", ago=120)
    newest = rig.add("Too dark at night", status=feedback.DONE)

    status, headers, body = rig.get(FEEDBACK)

    assert status == 200
    assert headers["Content-Disposition"] == (
        'attachment; filename="skypane-feedback-%s.csv"' % _today())
    table = _table(body)
    assert tuple(table[0]) == csv_export.FEEDBACK_HEADER == (
        "id", "sent_at", "frame_id", "frame_name", "sender_first_name", "sender_last_name",
        "sender_email", "state", "message", "battery_percent", "last_checkin_at",
        "firmware_version", "recent_problems")
    first = dict(zip(table[0], table[1]))
    assert first["id"] == str(newest)
    assert datetime.fromisoformat(first["sent_at"]).tzinfo is not None
    assert (first["frame_id"], first["frame_name"]) == (rig.fleet.a1, NAME_A1)
    assert (first["sender_first_name"], first["sender_last_name"], first["sender_email"]) == (
        "Alice", "Martin", USER_A_EMAIL)
    assert (first["state"], first["message"]) == ("done", "Too dark at night")
    assert first["battery_percent"] == "42"
    assert first["last_checkin_at"] == "2025-12-06T05:46:40+00:00"
    assert first["firmware_version"] == "1.4.0"
    assert first["recent_problems"] == "crashes=1;failed_wakes=2;update_failed=1"
    assert "HomeNet" not in body.decode("utf-8")
    assert len(table) == 3
    rows = rig.audit_rows(csv_export.ACTION_FEEDBACK_EXPORT)
    assert json.loads(rows[0]["detail"]) == {"scope": "feedback", "rows": 2}


def test_an_unknown_frame_state_leaves_its_cells_empty(rig):
    rig.add("Hello", state="{}")

    table = _table(rig.get(FEEDBACK)[2])

    row = dict(zip(table[0], table[1]))
    assert (row["battery_percent"], row["last_checkin_at"], row["firmware_version"]) == (
        "", "", "")
    assert row["recent_problems"] == "crashes=;failed_wakes=;update_failed=0"


@pytest.mark.parametrize("message,cell", [
    ("=HYPERLINK(\"http://x.test\")", "'=HYPERLINK(\"http://x.test\")"),
    ("-5 stars", "'-5 stars"),
    ("+33 6", "'+33 6"),
    ("@sum", "'@sum"),
    ("plain words", "plain words"),
])
def test_a_message_that_reads_as_a_formula_is_neutralised(rig, message, cell):
    rig.add(message)

    table = _table(rig.get(FEEDBACK)[2])

    assert dict(zip(table[0], table[1]))["message"] == cell


def test_csv_text_prefixes_text_only():
    for text in ("=1", "+1", "-1", "@a", "\tx", "\rx"):
        assert csv_export.csv_text(text) == "'" + text
    assert csv_export.csv_text(-1) == -1
    assert csv_export.csv_text(None) is None
    assert csv_export.render(("a", "b"), [(-1, None)]) == b"a,b\r\n-1,\r\n"


@pytest.mark.parametrize("path", [HEALTH, FEEDBACK])
def test_a_failing_audit_row_gives_503_and_no_csv_byte(rig, monkeypatch, path):
    rig.add("Hello")

    def refuse(*_args, **_kwargs):
        raise sqlite3.OperationalError("attempt to write a readonly database")

    monkeypatch.setattr(fleet_db, "audit_append", refuse)
    status, headers, body = rig.get(path)
    monkeypatch.undo()

    assert status == 503
    assert headers["Content-Type"] == "text/plain; charset=utf-8"
    assert "Content-Disposition" not in headers
    assert body == b"Download unavailable\n"
    assert rig.audit_rows() == []


@pytest.mark.parametrize("path", [HEALTH, FEEDBACK])
def test_head_answers_the_headers_without_an_audit_row(rig, path):
    status, headers, body = rig.get(path, method="HEAD")

    assert status == 200
    assert headers["Content-Type"] == "text/csv; charset=utf-8"
    assert body == b""
    assert rig.audit_rows() == []


@pytest.mark.parametrize("path", [HEALTH, FEEDBACK])
@pytest.mark.parametrize("query", ["?frame=x", "?a", "?type=legacy&frame=d_00000001"])
def test_any_query_string_is_refused(rig, path, query):
    status, headers, _body = rig.get(path + query)

    assert status == 400
    assert headers["Content-Type"] == "text/plain; charset=utf-8"
    assert "Content-Disposition" not in headers
    assert rig.audit_rows() == []


@pytest.mark.parametrize("path", [HEALTH, FEEDBACK])
def test_only_an_administrator_downloads(rig, path):
    rig.add("Hello")

    plain_status, _h, plain_body = rig.get(path, who="user")
    anonymous_status, anonymous_headers, _b = rig.get(path, who=None)

    assert plain_status == 404
    assert b"Hello" not in plain_body
    assert anonymous_status in (302, 303)
    assert "/login" in anonymous_headers["Location"] or "sign" in anonymous_headers["Location"]
    assert rig.audit_rows() == []


@pytest.mark.parametrize("lang,label", [
    ("en", "Download health (CSV)"), ("fr", "Télécharger la santé (CSV)")])
def test_the_fleet_list_header_menu_links_the_health_download(rig, lang, label):
    status, _h, body = rig.get("/fleet", lang=lang)

    assert status == 200
    doc = parse_html(body.decode("utf-8"))
    menu = doc.select_one(".fleet-list__title details.export-menu")
    toggle = menu.select_one("summary")
    assert toggle.attrs["aria-label"] == {"en": "More actions", "fr": "Plus d’actions"}[lang]
    items = menu.select(".row-menu__item")
    assert [(item.attrs["href"], item.text().strip()) for item in items] == [(HEALTH, label)]
    assert items[0].select_one('use[href="#icon-download"]') is not None


@pytest.mark.parametrize("lang,label", [
    ("en", "Download feedback (CSV)"), ("fr", "Télécharger les retours (CSV)")])
def test_the_feedback_list_head_menu_links_the_feedback_download(rig, lang, label):
    rig.add("The picture is lovely.")
    status, _h, body = rig.get("/console/feedback?frame=" + rig.fleet.a1, lang=lang)

    assert status == 200
    doc = parse_html(body.decode("utf-8"))
    menu = doc.select_one(".fleet-list__title .fleet-list__actions details.export-menu")
    items = menu.select(".row-menu__item")
    assert [(item.attrs["href"], item.text().strip()) for item in items] == [(FEEDBACK, label)]
    assert items[0].select_one('use[href="#icon-download"]') is not None


@pytest.mark.parametrize("lang,labels", [
    ("en", ("Health downloaded (CSV)", "Feedback downloaded (CSV)")),
    ("fr", ("Santé téléchargée (CSV)", "Retours téléchargés (CSV)"))])
def test_the_activity_page_names_both_downloads_under_frames(rig, lang, labels):
    rig.get(HEALTH)
    rig.get(FEEDBACK)

    status, _h, body = rig.get("/audit?category=frames", lang=lang)

    text = body.decode("utf-8")
    assert status == 200
    for label in labels:
        assert label in text
    assert "device.health_export" not in text and "device.feedback_export" not in text


def test_health_cells_not_reported_are_empty(rig):
    day = datetime.now(health_csv.PARIS).date() - timedelta(days=1)
    start = datetime.combine(day, datetime.min.time(), health_csv.PARIS)
    health_seed.seed_checkins(
        device_dir(rig.state_dir, rig.fleet.a1), start, start + timedelta(hours=1), 300)

    table = _table(rig.get(HEALTH)[2])

    row = dict(zip(table[0], table[1]))
    assert row["date"] == date.isoformat(day)
    assert row["crashes"] == "" and row["updates_ok"] == "0"
