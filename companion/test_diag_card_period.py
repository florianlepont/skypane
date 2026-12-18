# SPDX-License-Identifier: AGPL-3.0-only
"""The period choice and the count rows of the Diagnostics block on a
frame's page in the Fleet console: the served select and its GET form, the
six counts in their order with their status, "Not reported", "No contact
yet", the Since delivery caption, English and French."""
import os
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import diag_seed
import fleet_console_support as fx
import health_seed
from companion import auth, frame_health, prefs
from companion.pages import diag_card
from companion_app_server import InProcessAppServer
from server import device_dirs, history_diag

NNBSP = "\u202f"
NBSP = "\u00a0"
COUNT_LABELS = [
    "Check-ins received", "Crashes", "Failed wakes", "Wi-Fi failures", "Updates", "Redraws"]


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    prefs.set_request_principal(None)
    yield
    prefs.set_request_prefs(lang="en")
    prefs.set_request_principal(None)


@pytest.fixture
def fleet(tmp_path):
    server = InProcessAppServer(str(tmp_path / "state"), default_frame=False)
    seed = fx.seed_fleet(server.state_dir)
    yield server, seed, fx.admin_cookie(server.state_dir)
    server.stop()


def _now():
    return datetime.now(timezone.utc)


def _dir(fleet, frame="live"):
    server, seed, _cookie = fleet
    return os.path.join(
        server.state_dir, device_dirs.state_path_for(getattr(seed, frame + "_id")))


def _page(fleet, query="", lang="en", frame="live"):
    server, seed, cookie = fleet
    cookie = cookie + "; %s=%s" % (auth.UI_LANG_COOKIE_NAME, lang)
    status, _headers, page = fx.get(
        server, cookie, "/fleet?frame=%s%s" % (getattr(seed, frame + "_id"), query))
    assert status == 200
    return page


def _block(page):
    match = re.search(
        r'<section class="group-block fleet-block fleet-block--diag".*?</section>', page, re.S)
    assert match, "no Diagnostics block on the page"
    return match.group(0)


def _text(html):
    return re.sub(r"<[^>]+>", "", html)


def _rows(html):
    """[(classes, label, value, detail)] of every row in `html`."""
    found = []
    for row in re.findall(r'<li class="row.*?</li>', html, re.S):
        def part(name, row=row):
            hit = re.search(r'<span class="row__%s">(.*?)</span>(?=<|$)' % name, row, re.S)
            return _text(hit.group(1)) if hit else ""
        classes = re.match(r'<li class="([^"]*)"', row).group(1)
        found.append((classes, part("label"), part("value"), part("detail")))
    return found


def _counts(html):
    return [row for row in _rows(html) if "diag-count" in row[0]]


def _count(html, label):
    return next(row for row in _counts(html) if row[1] == label)


def _selected(block):
    return re.findall(r'<option value="([^"]+)" selected>', block)


def _seed_week(fleet, crash_days_ago=3):
    """Five days of half-hourly check-ins carrying a healthy diagnostic
    report, and one crash at the Wi-Fi step `crash_days_ago` days back."""
    directory = _dir(fleet)
    now = _now()
    health_seed.seed_epoch(directory, now - timedelta(days=6), 1800)
    health_seed.seed_checkins(
        directory, now - timedelta(days=5), now, 1800,
        diag_header=diag_seed.HEALTHY_HEADER)
    health_seed.seed_event(
        directory, now - timedelta(days=crash_days_ago), history_diag.EVENT_CRASH, "wifi")
    return directory


# --- the period choice --------------------------------------------------------------


def test_the_period_defaults_to_seven_days_and_follows_the_query(fleet):
    _seed_week(fleet)
    assert _selected(_block(_page(fleet))) == ["7d"]
    assert _selected(_block(_page(fleet, "&period=24h"))) == ["24h"]
    assert _selected(_block(_page(fleet, "&period=all"))) == ["all"]
    bogus = _block(_page(fleet, "&period=%3Cscript%3E"))
    assert _selected(bogus) == ["7d"] and "<script" not in bogus


def test_the_choice_is_a_get_form_on_the_heading_line_that_keeps_the_anchor(fleet):
    _server, seed, _cookie = fleet
    _seed_week(fleet)
    block = _block(_page(fleet))
    head = re.search(r'<section [^>]*>(<h2 .*?</form>)', block, re.S)
    assert head, "the period choice does not follow the heading"
    head = head.group(1)
    assert re.search(r'<h2 class="section-label"[^>]*>Diagnostics</h2>', head)
    assert '<form class="diag-period" method="get" action="/fleet#fleet-section-diagnostics">' in head
    assert '<input type="hidden" name="frame" value="%s">' % seed.live_id in head
    assert re.search(r'<select name="period" aria-label="Period" data-autosubmit>', head)
    assert '<noscript><button type="submit">Apply</button></noscript>' in head
    assert [_text(o) for o in re.findall(r"<option[^>]*>.*?</option>", head)] == [
        "Last 24 hours", "Last 7 days", "Since delivery"]


def test_the_choice_in_french(fleet):
    _seed_week(fleet)
    block = _block(_page(fleet, lang="fr"))
    assert 'aria-label="Période"' in block
    assert '<noscript><button type="submit">Appliquer</button></noscript>' in block
    assert [_text(o) for o in re.findall(r"<option[^>]*>.*?</option>", block)] == [
        "24 dernières heures", "7 derniers jours", "Depuis la livraison"]


# --- the counts on the page -----------------------------------------------------------


def test_six_counts_come_first_in_order_then_the_last_report_rows(fleet):
    _seed_week(fleet)
    rows = _rows(_block(_page(fleet)))
    labels = [row[1] for row in rows]
    assert labels[:6] == COUNT_LABELS
    assert labels[6] == "Last report"
    assert "Battery" not in labels


def test_a_crash_counts_for_seven_days_and_not_for_the_last_day(fleet):
    directory = _seed_week(fleet)
    week = _block(_page(fleet))
    crashes = _count(week, "Crashes")
    assert crashes[2] == "1" and crashes[3] == "last: step wifi"
    assert "diag-count--error" in crashes[0]
    day = _block(_page(fleet, "&period=24h"))
    crashes = _count(day, "Crashes")
    assert crashes[2] == "0" and crashes[3] == ""
    assert "diag-count--error" not in crashes[0] and "diag-count--warn" not in crashes[0]
    summary = frame_health.summarize(directory, _now(), "7d")
    checkins = _count(week, "Check-ins received")
    assert checkins[2] == "%d of %d" % (summary.checkins_received, summary.checkins_expected)


def test_a_frame_without_diagnostics_reads_not_reported_never_zero(fleet):
    directory = _dir(fleet)
    now = _now()
    health_seed.seed_checkins(directory, now - timedelta(days=2), now, 3600)
    block = _block(_page(fleet))
    for label in ("Crashes", "Failed wakes", "Wi-Fi failures", "Redraws"):
        row = _count(block, label)
        assert row[2] == "Not reported" and "diag-count--none" in row[0], label
    assert _count(block, "Updates")[2] == "None"
    # Check-ins came, so the section is shown with its counts.
    assert "diag-row--none" not in block
    french = _block(_page(fleet, lang="fr"))
    assert _count(french, "Plantages")[2] == "Non communiqué"
    assert _count(french, "Mises à jour")[2] == "Aucune"


def test_a_frame_that_never_checked_in_and_reports_nothing_is_left_out(fleet):
    block = _block(_page(fleet, frame="owned"))
    assert _counts(block) == []
    assert "diag-row--none" in block


def test_since_delivery_names_the_first_day(fleet):
    directory = _dir(fleet)
    first = (_now() - timedelta(days=3)).replace(hour=12, minute=0, second=0, microsecond=0)
    health_seed.seed_checkins(directory, first, _now(), 3600)
    local = first.astimezone(ZoneInfo("Europe/Paris"))
    english = _block(_page(fleet, "&period=all"))
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    assert '<p class="diag-period__caption">Since %d %s</p>' % (
        local.day, months[local.month - 1]) in english
    french = _block(_page(fleet, "&period=all", lang="fr"))
    assert re.search(r'<p class="diag-period__caption">Depuis le %d [a-zéû.]+</p>' % local.day, french)
    assert "diag-period__caption" not in _block(_page(fleet))
    assert "diag-period__caption" not in _block(_page(fleet, "&period=24h"))


def test_since_delivery_capped_by_retention(fleet):
    directory = _dir(fleet)
    now = _now()
    health_seed.seed_rows(directory, [{"ts": now - timedelta(days=100)}])
    health_seed.seed_checkins(directory, now - timedelta(days=1), now, 3600)
    english = _block(_page(fleet, "&period=all"))
    assert "Since delivery \u00b7 last 90 days" in english
    french = _block(_page(fleet, "&period=all", lang="fr"))
    assert "Depuis la livraison \u00b7 90 derniers jours" in french


# --- the count rows, built from a summary ----------------------------------------------


def _summary(**fields):
    values = dict(
        start=_now() - timedelta(days=7), end=_now(), checkins_received=412,
        checkins_expected=480, crashes=0, failed_wakes=0, wifi_failures=0,
        updates_ok=0, updates_failed=0, redraws=12)
    values.update(fields)
    return frame_health.PeriodSummary(frame_health.OK, **values)


def test_check_ins_read_received_of_expected_with_the_share():
    rows = _counts(diag_card.counts_items_html(_summary()))
    assert [row[1] for row in rows] == COUNT_LABELS
    assert rows[0][2:] == ("412 of 480", "86%")
    assert "diag-count--warn" not in rows[0][0]


def test_check_ins_in_french_group_thousands_with_a_narrow_space():
    prefs.set_request_prefs(lang="fr")
    rows = _counts(diag_card.counts_items_html(
        _summary(checkins_received=1412, checkins_expected=1480, quiet_excluded=True)))
    assert rows[0][1] == "Contacts reçus"
    assert rows[0][2] == "1%s412 sur 1%s480" % (NNBSP, NNBSP)
    assert rows[0][3] == "95%s%% \u00b7 hors heures calmes" % NNBSP


def test_outside_quiet_hours_shows_only_when_hours_were_left_out():
    plain = _counts(diag_card.counts_items_html(_summary()))[0]
    quiet = _counts(diag_card.counts_items_html(_summary(quiet_excluded=True)))[0]
    assert "outside quiet hours" not in plain[3]
    assert quiet[3] == "86% \u00b7 outside quiet hours"


def test_few_check_ins_are_amber():
    row = _counts(diag_card.counts_items_html(
        _summary(checkins_received=300, checkins_expected=480)))[0]
    assert "diag-count--warn" in row[0] and row[3] == "62%"


def test_problems_colour_their_rows_and_name_their_cause():
    html = diag_card.counts_items_html(_summary(
        crashes=2, last_crash_stage="wifi", failed_wakes=3, wifi_failures=1,
        wifi_top_reason="beacon-timeout", updates_ok=2, updates_failed=1,
        last_failed_version="1.4.2"))
    crashes = _count(html, "Crashes")
    assert crashes[2:] == ("2", "last: step wifi") and "diag-count--error" in crashes[0]
    wakes = _count(html, "Failed wakes")
    assert wakes[2:] == ("3", "") and "diag-count--warn" in wakes[0]
    wifi = _count(html, "Wi-Fi failures")
    assert wifi[2:] == ("1", "beacon-timeout") and "diag-count--warn" in wifi[0]
    updates = _count(html, "Updates")
    assert updates[2:] == ("2 succeeded \u00b7 1 failed", "last failed: 1.4.2")
    assert "diag-count--error" in updates[0]
    redraws = _count(html, "Redraws")
    assert redraws[2] == "12" and redraws[0] == "row diag-count"


def test_problems_in_french():
    prefs.set_request_prefs(lang="fr")
    html = diag_card.counts_items_html(_summary(
        crashes=1, last_crash_stage="http", updates_ok=2, updates_failed=1,
        last_failed_version="1.4.2"))
    assert _count(html, "Plantages")[3] == "dernier%s: étape http" % NBSP
    assert _count(html, "Mises à jour")[2:] == (
        "2 réussies \u00b7 1 échouée", "dernier échec%s: 1.4.2" % NBSP)
    single = diag_card.counts_items_html(_summary(updates_ok=1))
    assert _count(single, "Mises à jour")[2] == "1 réussie"
    assert [row[1] for row in _counts(html)] == [
        "Contacts reçus", "Plantages", "Réveils échoués", "Échecs Wi-Fi",
        "Mises à jour", "Redessins"]


def test_zero_counts_keep_the_muted_icon():
    for row in _counts(diag_card.counts_items_html(_summary())):
        assert "diag-count--warn" not in row[0] and "diag-count--error" not in row[0]
    assert _count(diag_card.counts_items_html(_summary()), "Updates")[2] == "None"


def test_no_contact_yet_replaces_the_counts():
    html = diag_card.counts_items_html(frame_health.PeriodSummary(frame_health.NO_CONTACT))
    assert [row[1:3] for row in _counts(html)] == [("Check-ins received", "No contact yet")]
    prefs.set_request_prefs(lang="fr")
    html = diag_card.counts_items_html(frame_health.PeriodSummary(frame_health.NO_CONTACT))
    assert _counts(html)[0][2] == "Pas encore de contact"


def test_values_from_the_history_are_rendered_inert():
    html = diag_card.counts_items_html(_summary(
        updates_failed=1, last_failed_version="<img src=x>",
        crashes=1, last_crash_stage="<b>"))
    assert "<img" not in html and "<b>" not in html
    assert "&lt;img src=x&gt;" in html


def test_a_plain_user_reads_nothing(tmp_path):
    prefs.set_request_principal("user", "user")
    assert diag_card.frame_parts(str(tmp_path), "2026-12-02T12:00:00+00:00") == ("", "")
