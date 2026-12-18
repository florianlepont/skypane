# SPDX-License-Identifier: AGPL-3.0-only
"""The Diagnostics block of a frame's page in the Fleet console: what an
administrator reads for a reported, a not-reported, a refused and an
unavailable frame, in English and French, with the 90-day horizon, escaped
values and no reach for anyone but an administrator."""
import os
import re
from datetime import datetime, timedelta, timezone

import pytest

import diag_seed
import fleet_console_support as fx
from companion import auth, diag_view, prefs
from companion.pages import diag_card
from companion_app_server import InProcessAppServer
from server import device_dirs

NBSP = "\u00a0"


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    prefs.set_request_principal(None)
    yield
    prefs.set_request_principal(None)


@pytest.fixture
def fleet(tmp_path):
    """A server over a fleet of its own: no default frame next to the seeded ones."""
    server = InProcessAppServer(str(tmp_path / "state"), default_frame=False)
    seed = fx.seed_fleet(server.state_dir)
    yield server, seed, fx.admin_cookie(server.state_dir)
    server.stop()


def _ago(**delta):
    moment = datetime.now(timezone.utc) - timedelta(**delta)
    return moment.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def _frame_dir(server, frame_id):
    """The state directory of a seeded frame."""
    return os.path.join(server.state_dir, device_dirs.state_path_for(frame_id))


def _block(page):
    match = re.search(
        r'<section class="group-block fleet-block fleet-block--diag"'
        r'.*?</section>', page, re.S)
    assert match, "no Diagnostics block on the page"
    return match.group(0)


def _rows(block, counts=False):
    """[(label, value, detail)] of the block's last-report rows, tags
    removed; of its period count rows instead when `counts`."""
    rows = []
    for row in re.findall(r'<li class="row.*?</li>', block, re.S):
        if ("diag-count" in row.split(">", 1)[0]) != counts:
            continue
        def part(name, row=row):
            found = re.search(
                r'<span class="row__%s">(.*?)</span>(?=<|$)' % name, row, re.S)
            return re.sub(r"<[^>]+>", "", found.group(1)) if found else ""
        rows.append((part("label"), part("value"), part("detail")))
    return rows


def _page(fleet, frame, lang="en"):
    server, seed, cookie = fleet
    frame_id = getattr(seed, frame + "_id")
    cookie = cookie + "; %s=%s" % (auth.UI_LANG_COOKIE_NAME, lang)
    status, _headers, page = fx.get(server, cookie, "/fleet?frame=%s" % frame_id)
    assert status == 200
    return page


def _seed(fleet, frame, ts, header, **kwargs):
    server, seed, _cookie = fleet
    frame_id = getattr(seed, frame + "_id")
    diag_seed.seed_report(
        _frame_dir(server, frame_id), ts, header, **kwargs)


def _row(rows, label):
    return next(row for row in rows if row[0] == label)


def test_english_block_names_every_value_of_a_crash_report(fleet):
    _seed(fleet, "live", _ago(hours=2), diag_seed.CRASH_HEADER)
    page = _page(fleet, "live")
    block = _block(page)
    assert 'id="fleet-section-diagnostics"' in block
    assert re.search(r'<h2 class="section-label"[^>]*>Diagnostics</h2>', block)
    rows = _rows(block)
    assert [row[0] for row in rows] == [
        "Last report", "Last restart", "Lowest free memory", "Wi-Fi connection",
        "Recent failed wakes", "Screen"]
    assert _row(rows, "Last report")[1].endswith("ago")
    restart = _row(rows, "Last restart")
    assert restart[1] == "Crash at step wifi"
    assert restart[2] == "panic (code 4) \u00b7 3 restarts"
    assert _row(rows, "Lowest free memory")[1] == (
        "Internal 40 KB \u00b7 External 6.0 MB")
    wifi = _row(rows, "Wi-Fi connection")
    assert wifi[1] == "no-ap-found (code 201)" and wifi[2] == "Channel 6"
    wakes = _row(rows, "Recent failed wakes")
    assert wakes[1] == "2"
    assert wakes[2] == "wifi, backoff 3 \u00b7 http, backoff 1"
    assert _row(rows, "Screen")[1] == "Busy 2 \u00b7 Driver 1"


def test_the_block_is_the_last_section(fleet):
    _seed(fleet, "live", _ago(hours=2), diag_seed.CRASH_HEADER)
    page = _page(fleet, "live")
    order = [page.index('id="fleet-section-%s"' % name)
             for name in ("state", "settings", "access", "diagnostics")]
    assert order == sorted(order)


def test_the_block_is_plain_rows_with_nothing_to_click_or_run(fleet):
    _seed(fleet, "live", _ago(hours=2), diag_seed.CRASH_HEADER)
    block = _block(_page(fleet, "live"))
    rows = block[block.index("<ul"):]
    for tag in ("<script", "<a ", "<button", "<form", "<input", "<select", "<style"):
        assert tag not in rows, tag
    assert block.count("<ul") == 1
    # The one control is the period choice on the heading line, a GET form.
    assert block.count("<form") == 1 and 'method="get"' in block
    assert "<script" not in block and "<a " not in block


def test_a_healthy_report_says_no_crash_no_disconnect_and_no_faults(fleet):
    _seed(fleet, "live", _ago(hours=2), diag_seed.HEALTHY_HEADER)
    rows = _rows(_block(_page(fleet, "live")))
    restart = _row(rows, "Last restart")
    assert restart[1] == "Normal start"
    assert restart[2] == "deep-sleep (code 8) \u00b7 0 restarts"
    assert _row(rows, "Wi-Fi connection") == ("Wi-Fi connection", "No disconnect recorded", "")
    assert _row(rows, "Recent failed wakes")[1] == "None"
    assert _row(rows, "Screen")[1] == "No faults"


def test_an_unlisted_code_is_shown_once_and_never_as_code_in_code(fleet):
    _seed(fleet, "live", _ago(hours=2), "v=1;cs=boot;rr=31;rc=1;wr=77;ch=11")
    rows = _rows(_block(_page(fleet, "live")))
    assert _row(rows, "Last restart")[2] == "code 31 \u00b7 1 restart"
    assert _row(rows, "Wi-Fi connection")[1] == "code 77"
    assert "31 (code 31)" not in str(rows) and "77 (code 77)" not in str(rows)


def test_french_block_has_french_labels_units_and_typography(fleet):
    _seed(fleet, "live", _ago(hours=2), diag_seed.CRASH_HEADER)
    block = _block(_page(fleet, "live", "fr"))
    assert re.search(r'<h2 class="section-label"[^>]*>Diagnostic</h2>', block)
    rows = _rows(block)
    assert [row[0] for row in rows] == [
        "Dernier rapport", "Dernier redémarrage", "Mémoire libre minimale",
        "Connexion Wi-Fi", "Réveils échoués récents", "Écran"]
    assert _row(rows, "Dernier redémarrage")[1] == "Plantage à l’étape wifi"
    assert _row(rows, "Dernier redémarrage")[2] == (
        "panic (code\u00a04) \u00b7 3 redémarrages")
    assert _row(rows, "Mémoire libre minimale")[1] == (
        "Interne 40%sKo \u00b7 Externe 6,0%sMo" % (NBSP, NBSP))
    assert _row(rows, "Connexion Wi-Fi")[2] == "Canal 6"
    assert _row(rows, "Réveils échoués récents")[2] == (
        "wifi, attente 3 \u00b7 http, attente 1")
    assert "Recent failed" not in block and "Lowest free" not in block


def test_a_frame_that_never_sent_the_header_says_so_in_one_row(fleet):
    rows = _rows(_block(_page(fleet, "owned")))
    assert rows == [(
        "Diagnostics", "Not reported by this firmware",
        "This frame does not send diagnostics yet.")]


def test_the_not_reported_sentence_in_french(fleet):
    rows = _rows(_block(_page(fleet, "owned", "fr")))
    assert rows == [(
        "Diagnostic", "Non communiqué par ce firmware",
        "Ce cadre n’envoie pas encore de diagnostic.")]


def test_a_frame_whose_reports_were_all_refused_shows_count_and_age(fleet):
    server, seed, _cookie = fleet
    directory = _frame_dir(server, seed.owned_id)
    diag_seed.seed_refused(directory, _ago(hours=5), battery_mv=3801)
    diag_seed.seed_refused(directory, _ago(hours=3), battery_mv=3802)
    diag_seed.seed_refused(directory, _ago(hours=1), battery_mv=3803)
    rows = _rows(_block(_page(fleet, "owned")))
    assert len(rows) == 1
    label, value, detail = rows[0]
    assert (label, value) == ("Diagnostics", "3 reports refused")
    assert detail.startswith("Last refused ") and detail.endswith("ago")


def test_one_refusal_reads_in_the_singular_and_in_french(fleet):
    server, seed, _cookie = fleet
    directory = _frame_dir(server, seed.owned_id)
    diag_seed.seed_refused(directory, _ago(hours=2))
    assert _rows(_block(_page(fleet, "owned")))[0][1] == "1 report refused"
    french = _rows(_block(_page(fleet, "owned", "fr")))[0]
    assert french[1] == "1 rapport refusé" and french[2].startswith("Dernier refus ")


def test_a_report_older_than_ninety_days_is_not_shown(fleet):
    _seed(fleet, "live", _ago(days=100), diag_seed.CRASH_HEADER)
    block = _block(_page(fleet, "live"))
    assert "Not reported by this firmware" in block
    for gone in ("Crash at step", "no-ap-found", "panic"):
        assert gone not in block


def test_each_frame_page_shows_only_its_own_diagnostics(fleet):
    _seed(fleet, "live", _ago(hours=2), diag_seed.CRASH_HEADER)
    _seed(fleet, "owned", _ago(hours=2), diag_seed.HEALTHY_HEADER)
    owned = _block(_page(fleet, "owned"))
    live = _block(_page(fleet, "live"))
    assert "no-ap-found" not in owned and "Crash at step" not in owned
    assert "Normal start" in owned
    assert "no-ap-found" in live and "Normal start" not in live


def test_an_unreadable_history_shows_a_neutral_sentence(fleet, monkeypatch):
    monkeypatch.setattr(
        diag_view, "read_admin_diag",
        lambda state_dir, now: diag_view.AdminDiag(state=diag_view.UNAVAILABLE))
    rows = _rows(_block(_page(fleet, "owned")))
    assert rows == [(
        "Diagnostics", "Not available right now", "")]


def test_a_plain_user_gets_the_unknown_path_answer_for_a_frame_page(fleet):
    server, seed, _cookie = fleet
    _seed(fleet, "owned", _ago(hours=2), diag_seed.CRASH_HEADER)
    user = fx.user_cookie(server.state_dir)
    refused = fx.get(server, user, "/fleet?frame=%s" % seed.owned_id)
    unknown = fx.get(server, user, "/no-such-page-anywhere")
    assert refused[0] == 404 and refused[2] == unknown[2]
    assert "Crash at step" not in refused[2]


def test_the_builder_returns_nothing_for_a_user_principal():
    diag = diag_view.AdminDiag(
        state=diag_view.REPORTED, last_report_ts="2026-12-02T10:00:00+00:00",
        crash_stage="wifi")
    now = "2026-12-02T12:00:00+00:00"
    prefs.set_request_principal("user", "user", "plain@example.test")
    assert diag_card.items_html(diag, now) == ""
    prefs.set_request_principal("admin", "admin", "admin@example.test")
    assert "Crash at step wifi" in diag_card.items_html(diag, now)


def test_markup_in_a_value_is_rendered_inert():
    hostile = '<script>alert(1)</script>'
    diag = diag_view.AdminDiag(
        state=diag_view.REPORTED, last_report_ts="2026-12-02T10:00:00+00:00",
        crash_stage=hostile, reset_reason=4, reset_reason_name='<b onclick="x">',
        reset_count=1, wifi_reason=7, wifi_reason_name="<img src=x>",
        wifi_channel=1,
        failed_wakes=(diag_view.FailedWake(
            "<iframe>", 2, "2026-12-02T10:00:00+00:00"),))
    out = diag_card.items_html(diag, "2026-12-02T12:00:00+00:00")
    for raw in ("<script", "<b onclick", "<img", "<iframe"):
        assert raw not in out, raw
    assert "&lt;script&gt;" in out and "&lt;iframe&gt;" in out


def test_a_hostile_refused_time_is_rendered_inert():
    diag = diag_view.AdminDiag(
        state=diag_view.REFUSED, refused_count=2,
        refused_last_ts="<script>alert(1)</script>")
    out = diag_card.items_html(diag, "2026-12-02T12:00:00+00:00")
    assert "<script" not in out
