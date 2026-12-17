# SPDX-License-Identifier: AGPL-3.0-only
"""The Fleet list's Needs attention group, as served: it comes first, each
frame carries one reason line and a red or amber dot, it is not repeated
under Live, the zebra runs on after it, search reads the reason, pending and
retired frames never join it, and the phone sheet gives the reason a line of
its own."""
import datetime
import json
import os
import re

import pytest

import fleet_console_support as fx
import health_seed
from companion import battery, prefs
from companion_app_server import InProcessAppServer, http_request
from server import device_config, device_dirs, history_diag, update_result


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


@pytest.fixture(autouse=True)
def _english(monkeypatch):
    monkeypatch.delenv("SKYPANE_SLEEP_S", raising=False)
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def fleet(tmp_path):
    server = InProcessAppServer(str(tmp_path / "state"), default_frame=False)
    seed = fx.seed_fleet(server.state_dir)
    yield server, seed, fx.admin_cookie(server.state_dir)
    server.stop()


def _dir(server, device_id):
    return device_dirs.resolve_state_dir(
        server.state_dir, device_dirs.state_path_for(device_id))


def _check_in(server, device_id, ago_s=0):
    """A check-in `ago_s` seconds ago at a 300 s cadence, no quiet hours."""
    moment = _now() - datetime.timedelta(seconds=ago_s)
    fx.make_live_online(server.state_dir, moment.isoformat(timespec="seconds"), device_id)
    device_config.save_device_config(_dir(server, device_id), wake_interval_s=300)


def _missed_three(server, device_id):
    # Due 300 s after the check-in, then one more miss per 300 s: 3 at 1020 s.
    _check_in(server, device_id, ago_s=1020)


def _failed_update_and_crash(server, device_id):
    _check_in(server, device_id)
    frame = _dir(server, device_id)
    update_result.note_result(frame, "rollback", "fw-v1.3.0", _now().timestamp())
    health_seed.seed_event(
        frame, _now() - datetime.timedelta(hours=1), history_diag.EVENT_CRASH, "draw")


def _low_battery(server, device_id):
    _check_in(server, device_id)
    mv = battery.LOW_BATTERY_DISPLAY_MV - 40
    with open(os.path.join(_dir(server, device_id), "battery_state.json"), "w") as fh:
        json.dump({"battery_mv": mv}, fh)
    return battery.percent(mv)


def _page(server, cookie, lang="en"):
    status, _headers, body = fx.get(
        server, cookie, "/fleet", headers={"Accept-Language": lang})
    assert status == 200
    return body


def _group(page, slug):
    """The markup of one list group, or None when it is not served."""
    start = page.find('id="fleet-list-%s"' % slug)
    if start < 0:
        return None
    end = page.find("</ul>", start)
    return page[start:end]


def _rows(markup):
    return re.findall(r'<li class="row row--action fleet-frame-row.*?</li>', markup, re.S)


def _text(markup):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup)).strip()


def _label(page, slug):
    match = re.search(r'id="fleet-list-%s"[^>]*>(.*?)</' % slug, page, re.S)
    return _text(match.group(1)) if match else None


def test_a_frame_with_three_missed_check_ins_leads_the_list_in_english(fleet):
    server, seed, cookie = fleet
    _missed_three(server, seed.live_id)
    _check_in(server, seed.owned_id)
    page = _page(server, cookie)
    assert page.index('id="fleet-list-attention"') < page.index('id="fleet-list-live"')
    assert _label(page, "attention") == "Needs attention · 1"
    flagged = _rows(_group(page, "attention"))
    assert len(flagged) == 1 and "Orly frame" in flagged[0]
    state = re.search(r'<span class="fleet-frame-state" data-status="attention"[^>]*>(.*?)</span>',
                      flagged[0]).group(1)
    assert state == "3 missed check-ins in a row"
    assert "Orly frame" not in _group(page, "live")
    # Already past the no-contact delay: the dot takes the status's red.
    assert "dot--error" in flagged[0] and 'aria-label="No contact"' in flagged[0]


def test_the_group_and_reason_in_french(fleet):
    server, seed, cookie = fleet
    _missed_three(server, seed.live_id)
    page = _page(server, cookie, "fr")
    assert _label(page, "attention") == "À surveiller · 1"
    assert "3 contacts manqués d’affilée" in _group(page, "attention")


def test_a_frame_silent_for_days_reads_days_and_a_red_dot(fleet):
    server, seed, cookie = fleet
    _check_in(server, seed.live_id, ago_s=3 * 86400 + 600)
    _check_in(server, seed.owned_id)
    flagged = _rows(_group(_page(server, cookie), "attention"))
    assert len(flagged) == 1 and "No contact for 3 days" in _text(flagged[0])
    assert "dot--error" in flagged[0]
    assert "Aucun contact depuis 3 jours" in _group(_page(server, cookie, "fr"), "attention")


def test_several_reasons_show_the_first_and_a_count(fleet):
    server, seed, cookie = fleet
    _failed_update_and_crash(server, seed.owned_id)
    _check_in(server, seed.live_id)
    english = _rows(_group(_page(server, cookie), "attention"))
    assert len(english) == 1 and "Kitchen" in english[0]
    assert "Update failed · +1" in _text(english[0])
    assert "dot--error" in english[0]
    french = _group(_page(server, cookie, "fr"), "attention")
    assert "Mise à jour échouée · +1" in _text(french)


def test_no_frame_needing_attention_serves_no_group(fleet):
    server, seed, cookie = fleet
    _check_in(server, seed.live_id)
    _check_in(server, seed.owned_id)
    page = _page(server, cookie)
    assert _group(page, "attention") is None
    assert "Needs attention" not in page


def test_the_zebra_runs_on_from_the_attention_group(fleet):
    server, seed, cookie = fleet
    _missed_three(server, seed.live_id)
    _check_in(server, seed.owned_id)
    page = _page(server, cookie)
    assert "fleet-frame-row--zebra" not in _rows(_group(page, "attention"))[0]
    assert "fleet-frame-row--zebra" in _rows(_group(page, "live"))[0]


def test_search_reads_the_reason_line(fleet):
    server, seed, cookie = fleet
    percent = _low_battery(server, seed.live_id)
    english = _rows(_group(_page(server, cookie), "attention"))[0]
    filter_text = re.search(r'data-filter-text="([^"]*)"', english).group(1)
    assert "battery at %d%%" % percent in filter_text
    french = _rows(_group(_page(server, cookie, "fr"), "attention"))[0]
    assert "batterie" in re.search(r'data-filter-text="([^"]*)"', french).group(1)


def test_pending_and_retired_frames_never_join_the_group(fleet):
    server, seed, cookie = fleet
    retired = _dir(server, seed.retired_device_id)
    update_result.note_result(retired, "rollback", "fw-v1.3.0", _now().timestamp())
    health_seed.seed_event(
        retired, _now() - datetime.timedelta(hours=1), history_diag.EVENT_CRASH, "draw")
    _check_in(server, seed.live_id)
    _check_in(server, seed.owned_id)
    page = _page(server, cookie)
    assert _group(page, "attention") is None
    assert _group(page, "retired") is not None and _group(page, "pending") is not None


def test_a_frame_never_seen_is_not_flagged(fleet):
    server, seed, cookie = fleet
    update_result.note_result(
        _dir(server, seed.live_id), "rollback", "fw-v1.3.0", _now().timestamp())
    assert _group(_page(server, cookie), "attention") is None


def test_the_phone_sheet_puts_the_reason_on_its_own_line(fleet):
    server, _seed, _cookie = fleet
    status, _headers, body = http_request(server.url("/static/style-console-phone.css"))
    assert status == 200
    sheet = body.decode("utf-8")
    rule = re.search(
        r"\.fleet-frame-row--attention \.row__text \{([^}]*)\}", sheet)
    assert rule is not None and "flex-direction: column" in rule.group(1)
    assert sheet.index(rule.group(0)) > sheet.index("@media screen and (max-width: 959.98px)")
