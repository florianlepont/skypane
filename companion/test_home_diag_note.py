# SPDX-License-Identifier: AGPL-3.0-only
"""The plain-language note on Home: shown to an owner and a co-manager in
both languages when the last days warrant it, absent when they do not, never
a second banner beside the frame's own notification, a calm informational
toast with no link or script, and picked up by the open page's refresh."""
import re
from datetime import datetime, timedelta, timezone

import pytest

import diag_seed
from companion import diag_plain, i18n
from companion_app_server import InProcessAppServer, http_request, session_cookie_for_state_dir
from companion_markup import parse_html
from provisioned_fleet import (
    ADMIN_EMAIL, USER_A_EMAIL, USER_B_EMAIL, device_dir, provision_fleet)
from server import fleet_db, history_db

WIFI = "v=1;wr=15;ch=6"
BROWNOUT = "v=1;cs=boot;rr=9;rc=1"
_TOKEN_ATTR_RE = re.compile(r'data-refresh-token="([0-9a-f]{32})"')


def _ago(**delta):
    return (datetime.now(timezone.utc) - timedelta(**delta)).isoformat()


def _checkin(directory, ago=None, header=None, mv=4000):
    """One wake of a frame, `ago` (timedelta kwargs) before now, with an
    optional X-Diag header; `mv` 3381 makes the battery low."""
    stamp = _ago(**(ago or {"minutes": 1}))
    if header is None:
        with history_db.open_db(directory) as conn:
            history_db.record_device_health(
                conn, stamp, battery_mv=mv, fw_version="1.0.0",
                boot_reason="wake", rssi="-60")
    else:
        diag_seed.seed_report(directory, stamp, header, battery_mv=mv)


class _Rig:
    def __init__(self, state_dir):
        self.state_dir = str(state_dir)
        self.server = InProcessAppServer(self.state_dir)
        self.fleet = provision_fleet(self.state_dir)
        self.directory = device_dir(self.state_dir, self.fleet.a1)
        self.cookies = {
            "owner": session_cookie_for_state_dir(self.state_dir, USER_A_EMAIL, "user"),
            "admin": session_cookie_for_state_dir(self.state_dir, ADMIN_EMAIL),
        }
        conn = fleet_db.connect(self.state_dir)
        try:
            fleet_db.add_co_manager(
                conn, self.fleet.a1, self.fleet.b_id, self.fleet.a_id)
        finally:
            conn.close()
        self.cookies["co"] = session_cookie_for_state_dir(
            self.state_dir, USER_B_EMAIL, "user")

    def raw(self, who, lang=None):
        extra = {"Accept-Language": lang} if lang else None
        status, _headers, body = http_request(
            self.server.url("/devices/%s/" % self.fleet.a1),
            cookie=self.cookies[who], extra_headers=extra)
        assert status == 200
        return body.decode("utf-8")

    def home(self, who, lang=None):
        return parse_html(self.raw(who, lang))

    def note(self, who="owner", lang=None):
        found = self.home(who, lang).select(".home-diag")
        return found[0] if found else None

    def token(self, who="owner"):
        match = _TOKEN_ATTR_RE.search(self.raw(who))
        assert match
        return match.group(1)

    def stop(self):
        self.server.stop()


@pytest.fixture
def rig(tmp_path):
    built = _Rig(tmp_path / "state")
    yield built
    built.stop()


@pytest.mark.parametrize("who", ("owner", "co"))
def test_shown_in_english_to_an_owner_and_a_co_manager(rig, who):
    _checkin(rig.directory, header=WIFI)
    note = rig.note(who)
    assert note is not None
    assert note.select(".toast__title")[0].text() == (
        "Your frame had trouble joining your Wi-Fi network in the last few days.")
    assert note.select(".home-notice__tip")[0].text() == (
        "Check that your router is on and that the Wi-Fi password has not changed.")


@pytest.mark.parametrize("who", ("owner", "co"))
def test_shown_in_french_to_an_owner_and_a_co_manager(rig, who):
    _checkin(rig.directory, header=WIFI)
    note = rig.note(who, lang="fr")
    assert note.select(".toast__title")[0].text() == (
        "Votre cadre a eu du mal à rejoindre votre réseau Wi-Fi ces derniers jours.")
    assert note.select(".home-notice__tip")[0].text() == (
        "Vérifiez que votre box est allumée et que le mot de passe du Wi-Fi "
        "n’a pas changé.")


@pytest.mark.parametrize("header,key", (
    ("v=1;cs=wifi;rr=4;rc=1", "restarted"), (BROWNOUT, "power"),
    (WIFI, "wifi"), ("v=1;pb=1", "screen")))
@pytest.mark.parametrize("lang", ("en", "fr"))
def test_each_state_shows_its_own_fixed_text(rig, header, key, lang):
    _checkin(rig.directory, header=header)
    state = {"restarted": diag_plain._RESTARTED, "power": diag_plain._POWER,
             "wifi": diag_plain._WIFI, "screen": diag_plain._SCREEN}[key]
    note = rig.note(lang=None if lang == "en" else lang)
    assert note.select(".toast__title")[0].text() == i18n.t_lang(state.sentence, lang)
    assert note.select(".home-notice__tip")[0].text() == i18n.t_lang(state.tip, lang)


def test_the_note_sits_in_the_facts_block_between_title_and_flight_card(rig):
    _checkin(rig.directory, header=WIFI)
    raw = rig.raw("owner")
    title = raw.index('aria-labelledby="home-frame-state"')
    facts = raw.index('<div class="home-facts">')
    note = raw.index("home-diag")
    card = raw.index('aria-labelledby="home-flight"')
    assert title < facts < note < card
    assert len(parse_html(raw).select(".home-facts .home-diag")) == 1


def test_calm_no_report(rig):
    _checkin(rig.directory)
    assert rig.note() is None


def test_calm_a_healthy_report(rig):
    _checkin(rig.directory, header=diag_seed.HEALTHY_HEADER)
    assert rig.note() is None
    assert rig.note(lang="fr") is None


def test_calm_a_report_older_than_three_days(rig):
    _checkin(rig.directory, ago={"days": 4}, header=WIFI)
    _checkin(rig.directory, header=diag_seed.HEALTHY_HEADER, mv=4001)
    assert rig.note() is None


def test_calm_an_unreadable_history_still_serves_home(rig):
    with open(rig.directory + "/history.db", "wb") as fh:
        fh.write(b"this is not a database" * 64)
    raw = rig.raw("owner")
    assert "home-diag" not in raw


def test_one_voice_a_low_battery_notification_suppresses_the_note(rig):
    _checkin(rig.directory, header=WIFI, mv=3381)
    page = rig.home("owner")
    notices = page.select(".home-notice")
    assert len(notices) == 1
    assert "battery is low" in notices[0].text()
    assert page.select(".home-diag") == []


def test_one_voice_a_silent_frame_shows_only_its_own_notification(rig):
    _checkin(rig.directory, ago={"days": 1}, header=WIFI)
    page = rig.home("owner")
    assert len(page.select(".home-notice")) == 1
    assert page.select(".home-diag") == []


def test_one_voice_a_frame_silent_past_two_intervals_shows_only_its_own_notification(rig):
    _checkin(rig.directory, ago={"minutes": 50}, header=WIFI)
    page = rig.home("owner")
    assert len(page.select(".home-notice")) == 1
    assert page.select(".home-diag") == []


def test_tone_is_a_docked_polite_information_without_link_or_script(rig):
    _checkin(rig.directory, header=WIFI)
    note = rig.note()
    classes = note.attrs["class"].split()
    assert "toast--info" in classes and "toast--docked" in classes
    assert "toast--warning" not in classes and "toast--error" not in classes
    assert "role" not in note.attrs
    for tag in ("a", "button", "input", "script", "form"):
        assert note.select(tag) == [], tag
    assert "data-toast" not in str(note) and "toast__dismiss" not in str(note)
    assert "icon-warning" not in str(note) and "icon-alert" not in str(note)


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("header", (
    "v=1;cs=wifi;rr=4;rc=37;hi=41234;hp=7340031;wr=204;ch=11;pb=2;pd=1;fw=blit:53",
    WIFI, BROWNOUT, "v=1;pb=3"))
def test_words_no_data_digit_no_administrator_no_diag(rig, header, lang):
    _checkin(rig.directory, header=header)
    note = rig.note(lang=None if lang == "en" else lang)
    text = note.text()
    assert not re.search(r"\d", text), text
    lowered = text.lower()
    for word in ("administrator", "administrateur", "diag", "code", "heap"):
        assert word not in lowered
    assert "41234" not in str(note) and "7340031" not in str(note)


def test_the_administrator_sees_the_same_note_on_the_personal_page(rig):
    _checkin(rig.directory, header=WIFI)
    page = rig.home("admin")
    assert len(page.select(".home-diag")) == 1
    assert page.select(".fleet-block--diag") == []


def test_the_note_follows_the_frame_over_http(rig):
    _checkin(rig.directory, header=WIFI)
    assert rig.note() is not None
    _checkin(rig.directory, header=diag_seed.HEALTHY_HEADER, mv=4001)
    # The Wi-Fi reason is read from the newest report only, and the
    # healthy one carries none, so the note clears.
    assert rig.note() is None


def test_refresh_the_freshness_token_changes_when_a_report_arrives(rig):
    _checkin(rig.directory)
    before = rig.token()
    _checkin(rig.directory, header=WIFI, mv=4001)
    after = rig.token()
    assert before != after


def test_refresh_a_conditional_request_gets_the_new_page_after_a_report(rig):
    _checkin(rig.directory)
    status, headers, _ = http_request(
        rig.server.url("/devices/%s/" % rig.fleet.a1), cookie=rig.cookies["owner"],
        extra_headers={"X-Requested-With": "freshness"})
    assert status == 200
    etag = headers["ETag"]
    status, _, _ = http_request(
        rig.server.url("/devices/%s/" % rig.fleet.a1), cookie=rig.cookies["owner"],
        extra_headers={"X-Requested-With": "freshness", "If-None-Match": etag})
    assert status == 304
    _checkin(rig.directory, header=WIFI, mv=4001)
    status, _, body = http_request(
        rig.server.url("/devices/%s/" % rig.fleet.a1), cookie=rig.cookies["owner"],
        extra_headers={"X-Requested-With": "freshness", "If-None-Match": etag})
    assert status == 200
    assert "home-diag" in body.decode("utf-8")


def _direct_render(state_dir, health_state):
    from companion import prefs
    from companion.pages import home_page
    prefs.set_request_prefs(lang="en")
    now = datetime.now(timezone.utc).isoformat()
    return home_page.render({
        "state_dir": str(state_dir), "now": now, "gallery_entries": [],
        "last_checkin_ts": _ago(minutes=1), "device": None,
        "device_config": {"wake_interval_s": 900, "display_enabled": True},
        "health_state": health_state,
    })


def test_one_voice_the_administrator_attention_row_keeps_its_place(tmp_path):
    diag_seed.seed_report(tmp_path, _ago(minutes=1), WIFI)
    calm = {"device_state": "ok", "pipeline_state": "ok", "battery_state": "ok"}
    assert "home-diag" in _direct_render(tmp_path, calm)
    attention = dict(calm, pipeline_state="error")
    page = parse_html(_direct_render(tmp_path, attention))
    assert len(page.select(".home-action")) == 1
    assert page.select(".home-diag") == []
