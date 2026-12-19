# SPDX-License-Identifier: AGPL-3.0-only
"""Home of a frame that shows photos, read from served pages: the usual
flight card drawn empty with the photo wording, no flight blocks and no link
to a plane page, the Quiet hours sentence without its Location link, in
English and French, for the owner and a co-manager. Home of a Plane or Both
frame is the same page as with no stored profile."""
import difflib
import json
import os
import re
from datetime import datetime, timezone

import pytest

import fleet_console_support as fx
import frame_profile_support
from companion import auth, device_scope
from companion_app_server import InProcessAppServer, http_request
from companion_markup import parse_html
from server import device_dirs, fleet_db, hardware, history_db

CO_EMAIL = "co-manager@example.test"
SECOND_HARDWARE_ENV = {hardware.SECOND_ENV_VAR: "1"}
WIDE_MAC = "aa:bb:cc:0a:00:01"
HIDDEN_PATHS = ("/detection", "/flights", "/display", "/airlines")

TEXTS = {
    "en": {
        "empty": "This frame will show your photos", "label": "No photo yet",
        "pill": "Photos", "soon": "Uploading photos is coming soon.",
        "zone": "Time zone: Metropolitan France (Paris).",
        "pills": ("Settings", "Screen", "Battery"),
    },
    "fr": {
        "empty": "Ce cadre affichera vos photos", "label": "Aucune photo pour l’instant",
        "pill": "Photos", "soon": "L’envoi de photos arrive bientôt.",
        "zone": "Fuseau : Métropole (Paris).",  # text() folds the no-break space
        "pills": ("Réglages", "Écran", "Batterie"),
    },
}


class Rig:
    def __init__(self, server, seed, cookies, frames):
        self.server = server
        self.seed = seed
        self.cookies = cookies
        self.frames = frames

    def home(self, who, kind, lang="en"):
        cookie = "%s; %s=%s" % (self.cookies[who], auth.UI_LANG_COOKIE_NAME, lang)
        status, _headers, body = http_request(
            self.server.url("/devices/%s/" % self.frames[kind]), cookie=cookie)
        assert status == 200, (kind, status)
        return body.decode("utf-8")


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    """A plane frame, a portrait photo frame and a landscape (7.3 in) photo
    frame, each owned by one user and co-managed by another."""
    state_dir = str(tmp_path_factory.mktemp("photo-home") / "state")
    server = InProcessAppServer(state_dir)
    server.apply_env(SECOND_HARDWARE_ENV)
    seed = fx.seed_fleet(state_dir)
    (photo_id,) = fx.add_frames(state_dir, 1, seed.owner_id, prefix="Salon")
    conn = fleet_db.connect(state_dir)
    try:
        wide_id = fleet_db.add_device(
            conn, WIDE_MAC, fx.SECRET_HASH, hardware.EVALUATION_KEY, seed.owner_id,
            name="Desk", state_path="auto", environ=SECOND_HARDWARE_ENV)
    finally:
        conn.close()
    frames = {"plane": seed.owned_id, "photo": photo_id, "wide": wide_id}
    for frame_id in (photo_id, wide_id):
        device_dirs.provision_device_dir(state_dir, frame_id, 2, 2)
        frame_profile_support.set_frame_profile(state_dir, frame_id, "photo")
    cookies = {
        "owner": fx.user_cookie(state_dir, email=fx.OWNER_EMAIL),
        "co": fx.user_cookie(state_dir, email=CO_EMAIL),
    }
    conn = fleet_db.connect(state_dir)
    try:
        co_id = fleet_db.get_user_by_email(conn, CO_EMAIL)["id"]
        for frame_id in frames.values():
            fleet_db.add_co_manager(conn, frame_id, co_id, None)
    finally:
        conn.close()
    built = Rig(server, seed, cookies, frames)
    yield built
    server.stop()


def _cards(markup):
    return parse_html(markup).select('section[aria-labelledby="home-flight"]')


def _text(node):
    return node.text()


def _classes(node):
    return node.attrs.get("class", "").split()


def _with_class_prefix(doc, prefix):
    return [n for n in doc.select("*") if any(c.startswith(prefix) for c in _classes(n))]


@pytest.mark.parametrize("who", ["owner", "co"])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_photo_frame_s_home_shows_the_empty_card(rig, who, lang):
    texts = TEXTS[lang]
    markup = rig.home(who, "photo", lang)
    cards = _cards(markup)
    assert len(cards) == 1
    card = cards[0]
    assert {"home-flight", "home-flight--portrait"} <= set(_classes(card))
    assert len(card.select("h2#home-flight.visually-hidden")) == 1
    empty = card.select_one(
        ".home-flight__picture > figure.preview-frame > .preview-frame__image.photo-empty")
    assert empty.attrs["role"] == "img"
    assert empty.attrs["aria-label"] == texts["label"]
    assert "data-frame-shape" not in empty.attrs
    mat = empty.select_one(".photo-empty__mat")
    assert mat.select_one("svg use").attrs["href"] == "#icon-picture"
    assert _text(mat.select_one(".photo-empty__text")) == texts["empty"]
    badge = card.select_one(".home-flight__meta .home-flight__badge")
    assert badge.select_one("svg use").attrs["href"] == "#icon-picture"
    assert _text(badge) == texts["pill"]
    assert _text(card.select_one(".home-flight__meta .home-flight__details")) == texts["soon"]


def test_a_landscape_photo_frame_keeps_its_shape(rig):
    card = _cards(rig.home("owner", "wide"))[0]
    assert "home-flight--landscape" in _classes(card)
    assert card.select_one(".photo-empty").attrs["data-frame-shape"] == "landscape"


@pytest.mark.parametrize("who", ["owner", "co"])
def test_a_photo_frame_s_home_has_no_flight_block(rig, who):
    doc = parse_html(rig.home(who, "photo"))
    for selector in (
            ".home-ring", "[data-cycle-ring]", ".home-pill--place", ".home-flight__call",
            ".home-flight__airline", ".preview-empty"):
        assert doc.select(selector) == [], selector
    for prefix in ("home-stats", "home-strip"):
        assert _with_class_prefix(doc, prefix) == [], prefix


@pytest.mark.parametrize("who", ["owner", "co"])
def test_a_photo_frame_s_home_links_no_plane_page(rig, who):
    doc = parse_html(rig.home(who, "photo"))
    frame = "/devices/%s" % rig.frames["photo"]
    hrefs = [a.attrs["href"] for a in doc.select("[href]")]
    actions = [form.attrs.get("action", "") for form in doc.select("form")]
    for target in hrefs + actions:
        for hidden in HIDDEN_PATHS:
            assert not target.startswith(frame + hidden), target
            assert not target.startswith(hidden), target


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_a_photo_frame_s_home_keeps_its_title_and_pills(rig, lang):
    doc = parse_html(rig.home("owner", "photo", lang))
    assert _text(doc.select_one("h1")) == "Salon 00"
    assert doc.select(".home-state")
    (pills,) = doc.select("section.home-pills")
    for kind in ("settings", "switch", "quiet"):
        assert len(pills.select(".home-pill--" + kind)) == 1, kind
    pill_text = _text(pills)
    for word in TEXTS[lang]["pills"][:2]:
        assert word in pill_text


def test_a_photo_frame_s_home_shows_its_battery(rig):
    directory = next(
        d.state_dir for d in device_scope.load_devices(rig.server.state_dir)
        if d.id == rig.frames["wide"])
    with history_db.open_db(directory) as conn:
        history_db.record_device_health(
            conn, datetime.now(timezone.utc).isoformat(), battery_mv=4000,
            fw_version="1.0.0", boot_reason="wake", rssi="-60")
    doc = parse_html(rig.home("owner", "wide"))
    (pills,) = doc.select("section.home-pills")
    assert len(pills.select(".home-battery-pill")) == 1
    assert doc.select(".home-pill--place") == []


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_quiet_hours_sentence_of_a_photo_frame_has_no_link(rig, lang):
    doc = parse_html(rig.home("owner", "photo", lang))
    note = doc.select_one(".quiet-timezone-note")
    assert _text(note) == TEXTS[lang]["zone"]
    assert note.select("a") == []


def test_the_quiet_hours_sentence_of_a_plane_frame_keeps_its_link(rig):
    note = parse_html(rig.home("owner", "plane")).select_one(".quiet-timezone-note")
    assert note.select_one("a").attrs["href"] == "/devices/%s/detection#details" % rig.frames["plane"]


def _normalised(markup):
    """`markup` without what changes from one request to the next."""
    markup = re.sub(r'(name="csrf_token" value=")[^"]*"', r'\1"', markup)
    markup = re.sub(r'(nonce=")[^"]*"', r'\1"', markup)
    markup = re.sub(r'(data-csrf(?:-token)?=")[^"]*"', r'\1"', markup)
    markup = re.sub(r'"\d{13}"', '"0"', markup)  # epoch milliseconds
    markup = re.sub(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?', "T", markup)
    return markup


def _diff(before, after):
    return "\n".join(difflib.unified_diff(
        before.replace(">", ">\n").splitlines(), after.replace(">", ">\n").splitlines(),
        lineterm="", n=1))


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_plane_and_both_frames_keep_today_s_home(rig, lang):
    state_dir = rig.server.state_dir
    frame_id = rig.frames["plane"]
    frame_profile_support.clear_frame_profile(state_dir, frame_id)
    try:
        baseline = _normalised(rig.home("owner", "plane", lang))
        assert len(_cards(baseline)) == 1
        assert "photo-empty" not in baseline
        for profile in ("plane", "both"):
            frame_profile_support.set_frame_profile(state_dir, frame_id, profile)
            page = _normalised(rig.home("owner", "plane", lang))
            assert page == baseline, (profile, _diff(baseline, page))
    finally:
        frame_profile_support.clear_frame_profile(state_dir, frame_id)


def _set_display_mode(directory, mode):
    """Store `mode` as the frame's display mode in its raw config file (the
    companion has no writer for it yet); None removes the key."""
    path = os.path.join(directory, device_dirs.CONFIG_FILENAME)
    with open(path, encoding="utf-8") as handle:
        stored = json.load(handle)
    if mode is None:
        stored.pop("display_mode", None)
    else:
        stored["display_mode"] = mode
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(stored, handle)


def test_a_both_frame_set_to_photo_shows_the_empty_card(rig):
    state_dir = rig.server.state_dir
    frame_id = rig.frames["plane"]
    directory = next(
        d.state_dir for d in device_scope.load_devices(state_dir) if d.id == frame_id)
    frame_profile_support.set_frame_profile(state_dir, frame_id, "both")
    try:
        _set_display_mode(directory, "photo")
        assert len(_cards(rig.home("owner", "plane"))[0].select(".photo-empty")) == 1
    finally:
        _set_display_mode(directory, None)
        frame_profile_support.clear_frame_profile(state_dir, frame_id)
