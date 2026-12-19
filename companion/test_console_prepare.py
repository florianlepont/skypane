# SPDX-License-Identifier: AGPL-3.0-only
"""The frame-preparation routes over real HTTP: the page, the manifest, the
file bytes, the verdict and the commit. What is checked is the answers and
what ends up in fleet.db; the browser flow itself is in
companion/browser/test_browser_frame_prep_tracer.py."""
import hashlib
import html
import json
import re
import sqlite3
import urllib.parse

import pytest

import fleet_console_support as fx
import skypane_frame_set as built
from companion import auth, page_policy, prefs
from companion.console import prepare as console_prepare
from companion.console import prepare_calibration as console_prepare_calibration
from companion.console import prepare_label
from companion_app_server import DEFAULT_PUBLIC_URL, http_request
from server import fleet_db, fleet_ops, hardware
from server.firmware import frame_set

LIVE = hardware.LEGACY_KEY
TAG = "fw-v1.2.2"
API_BASE = "https://devices.example.test"
# The companion origin the test app server is configured with.
COMPANION_ORIGIN = DEFAULT_PUBLIC_URL
MAC = "02:00:00:00:00:01"
SECRET_HASH = "ab" * 32


@pytest.fixture(autouse=True)
def _english_and_fresh_throttle():
    prefs.set_request_prefs(lang="en")
    console_prepare.THROTTLE.reset()
    yield
    console_prepare.THROTTLE.reset()


@pytest.fixture
def device_address(monkeypatch):
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, API_BASE)


@pytest.fixture
def rig(app_server_in_process, tmp_path, device_address):
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    files = built.publish_with_frame_set(server.state_dir, TAG, LIVE, tmp_path / "scratch")
    return server, fx.admin_cookie(server.state_dir), files


def _check(server, cookie, **fields):
    form = {"mac": MAC, "hardware_type": LIVE, "release": TAG}
    form.update(fields)
    status, headers, body = fx.post(server, cookie, console_prepare.CHECK_PATH, form)
    return status, headers, body


def _commit(server, cookie, **fields):
    form = {"mac": MAC, "hardware_type": LIVE, "release": TAG, "secret_sha256": SECRET_HASH,
            "profile": "plane"}
    form.update(fields)
    return fx.post(server, cookie, console_prepare.COMMIT_PATH, form)


def _pending_count(state_dir, mac=MAC):
    conn = fleet_db.connect_readonly(state_dir)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM pending_devices WHERE mac = ?", (mac,)).fetchone()[0]
    finally:
        conn.close()


# ---- the page --------------------------------------------------------------


def test_the_page_offers_the_release_and_two_buttons_and_no_typed_field(rig):
    server, cookie, _files = rig
    status, headers, page = fx.get(server, cookie, console_prepare.PREPARE_PATH)

    assert status == 200
    assert headers["Content-Security-Policy"] == page_policy.CONTENT_SECURITY_POLICY
    assert headers["Permissions-Policy"] == page_policy.PREPARE_PERMISSIONS_POLICY
    assert 'id="prepare-type"' in page and 'id="prepare-release"' in page
    assert ">%s<" % TAG in page
    assert 'id="prepare-connect"' in page
    assert 'id="prepare-go"' in page and re.search(r'id="prepare-go"[^>]*disabled', page)
    assert 'role="status"' in page and 'aria-live="polite"' in page
    assert re.search(r'<input type="hidden" name="csrf_token" value="[^"]+">', page)
    assert "<noscript>" in page
    assert "/static/frame-prep-boot.js" in page
    # Nothing is typed: no text, password, search, email or address input and
    # no textarea.
    # The calibration step holds four number fields of its own (counts of pixels) and the photo
    # chooser that fills them in the browser: nothing else.
    calibration = re.search(
        r'<li class="pair-step prepare-step" data-prepare-step="calibration".*?</li>', page, re.S)
    assert re.findall(r'<input[^>]+type="([a-z]+)"', calibration.group(0)) == (
        ["number"] * 4 + ["file"])
    flow = page.replace(calibration.group(0), "")
    typed = [kind for kind in re.findall(r'<input[^>]+type="([a-z]+)"', flow) if kind != "hidden"]
    assert typed == []
    assert 'name="note"' not in page and "<textarea" not in page
    # The configured device address is never rendered.
    assert API_BASE not in page


def test_the_page_says_so_when_no_release_can_be_flashed(app_server_in_process, device_address):
    server = app_server_in_process
    fx.seed_fleet(server.state_dir)
    _status, _headers, page = fx.get(
        server, fx.admin_cookie(server.state_dir), console_prepare.PREPARE_PATH)
    assert "No release can be flashed yet" in page
    assert 'id="prepare-release"' not in page


def test_the_page_carries_no_secret_mac_or_hash_in_its_markup(rig):
    server, cookie, _files = rig
    _status, _headers, page = fx.get(server, cookie, console_prepare.PREPARE_PATH)
    for text in (fx.MAC_LIVE, fx.MAC_OWNED, fx.MAC_PENDING, fx.SECRET_HASH):
        assert text not in page


def _script_config(page):
    attribute = re.search(r'data-prepare="([^"]*)"', page).group(1)
    return json.loads(html.unescape(attribute))


def test_the_page_and_every_script_text_are_served_in_french_on_request(rig):
    server, cookie, _files = rig
    _status, _headers, page = fx.get(
        server, cookie + "; %s=fr" % auth.UI_LANG_COOKIE_NAME, console_prepare.PREPARE_PATH)

    assert "Préparer un cadre" in page and "Connecter le cadre" in page and "Choisir le port USB" not in page
    texts = _script_config(page)["texts"]
    assert texts["done"] == "Cadre préparé. Il attend son premier contact."
    assert "%s" in texts["failed_verify"]
    english = _script_config(fx.get(server, cookie, console_prepare.PREPARE_PATH)[2])["texts"]
    assert set(texts) == set(english)
    # Two region names, the two type-and-version lines and the Wi-Fi check name are the
    # same words in both languages.
    same = {"region_app", "region_secret", "summary_type", "summary_type_profile", "check_network"}
    assert all(texts[key] != english[key] for key in texts if key not in same)


def test_the_script_config_names_only_routes_and_wording(rig):
    server, cookie, _files = rig
    config = _script_config(fx.get(server, cookie, console_prepare.PREPARE_PATH)[2])
    assert {k: v for k, v in config.items() if k != "texts"} == {
        "manifestUrl": console_prepare.MANIFEST_PATH, "filesPrefix": console_prepare.FILES_PREFIX,
        "filesSuffix": console_prepare.FILES_SUFFIX, "checkUrl": console_prepare.CHECK_PATH,
        "commitUrl": console_prepare.COMMIT_PATH,
        "statusPrefix": console_prepare.STATUS_PREFIX,
        "labelPrefix": prepare_label.LABEL_PREFIX, "resetUrl": "/fleet/reset",
        "selftestUrl": console_prepare.SELFTEST_PATH,
        "calibrationPrefix": console_prepare_calibration.CALIBRATION_PREFIX,
        "calibrationUrl": console_prepare_calibration.CALIBRATION_PATH}


# ---- the manifest and the files --------------------------------------------


def _manifest_url(**query):
    return console_prepare.MANIFEST_PATH + "?" + urllib.parse.urlencode(
        {"type": LIVE, "release": TAG, **query})


def test_the_manifest_is_the_frame_sets_and_is_never_cached(rig):
    server, cookie, files = rig
    status, headers, body = fx.get(server, cookie, _manifest_url())

    assert status == 200
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    assert json.loads(body) == frame_set.manifest(server.state_dir, LIVE, TAG)
    by_name = {f["name"]: f for f in json.loads(body)["files"]}
    assert by_name["bootloader"]["sha256"] == hashlib.sha256(files["bootloader"]).hexdigest()


@pytest.mark.parametrize("query", [
    {"release": "fw-v9.9.9"}, {"type": "nope"}, {"release": "../etc"}, {"type": hardware.SIM_CLONE_KEY},
])
def test_the_manifest_of_something_that_cannot_be_flashed_is_a_fixed_404(rig, query):
    server, cookie, _files = rig
    status, _headers, body = fx.get(server, cookie, _manifest_url(**query))
    assert status == 404
    assert json.loads(body) == {"error": "unavailable"}


def test_every_file_of_the_frame_set_is_served_by_its_hash_with_its_exact_bytes(rig):
    server, cookie, files = rig
    for name, data in files.items():
        digest = hashlib.sha256(data).hexdigest()
        status, headers, body = http_request(
            server.url(console_prepare.FILES_PREFIX + digest + console_prepare.FILES_SUFFIX),
            cookie=cookie)
        assert (status, body) == (200, data), name
        assert headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("name", [
    "0" * 64, "A" * 64, "abc", "../../fleet", "a" * 63, "a" * 65, "%2e%2e%2ffleet.db",
])
def test_a_file_name_that_is_not_a_registered_hash_is_a_404(rig, name):
    server, cookie, _files = rig
    status, _headers, body = http_request(
        server.url(console_prepare.FILES_PREFIX + name + console_prepare.FILES_SUFFIX),
        cookie=cookie)
    assert status == 404
    assert b"root:" not in body


# ---- the verdict -----------------------------------------------------------


def test_check_answers_new_with_the_device_address_for_an_unknown_chip(rig):
    server, cookie, _files = rig
    status, headers, body = _check(server, cookie)
    assert status == 200
    assert headers["Cache-Control"] == "no-store"
    assert json.loads(body) == {
        "verdict": "new", "reset_allowed": False, "api_base": API_BASE,
        "companion_origin": COMPANION_ORIGIN}


@pytest.mark.parametrize("mac, verdict", [
    (fx.MAC_LIVE, "registered"), (fx.MAC_OWNED, "registered"),
    (fx.MAC_PENDING, "pending"), (fx.MAC_RETIRED, "retired"),
])
def test_check_names_every_kind_of_known_frame(rig, mac, verdict):
    server, cookie, _files = rig
    status, _headers, body = _check(server, cookie, mac=mac)
    assert status == 200
    assert json.loads(body)["verdict"] == verdict


def test_check_writes_nothing(rig):
    server, cookie, _files = rig
    before = fx.dump_database_text(server.state_dir)
    _check(server, cookie)
    assert fx.dump_database_text(server.state_dir) == before
    assert _pending_count(server.state_dir) == 0


@pytest.mark.parametrize("value", [
    "", "http://devices.example.test", "https://" + "a" * 120, "https://a,b.example.test",
    'https://a.example.test\nb', '"https://a.example.test', "devices.example.test",
])
def test_an_unset_or_invalid_device_address_is_withheld(rig, monkeypatch, value):
    server, cookie, _files = rig
    monkeypatch.setenv(console_prepare.DEVICE_BASE_URL_ENV, value)
    body = json.loads(_check(server, cookie)[2])
    assert body == {"verdict": "new", "reset_allowed": False, "api_base": None,
                    "companion_origin": COMPANION_ORIGIN}


def test_a_missing_device_address_is_withheld(rig, monkeypatch):
    server, cookie, _files = rig
    monkeypatch.delenv(console_prepare.DEVICE_BASE_URL_ENV, raising=False)
    assert json.loads(_check(server, cookie)[2])["api_base"] is None


def test_the_public_host_setting_is_not_a_device_address(rig, monkeypatch):
    server, cookie, _files = rig
    monkeypatch.setenv("SKYPANE_PUBLIC_HOST", "https://public.example.test")
    monkeypatch.delenv(console_prepare.DEVICE_BASE_URL_ENV, raising=False)
    assert json.loads(_check(server, cookie)[2])["api_base"] is None


@pytest.mark.parametrize("fields", [
    {"mac": "not-a-mac"}, {"mac": ""}, {"hardware_type": "nope"},
    {"hardware_type": hardware.SIM_CLONE_KEY}, {"surprise": "1"},
])
def test_check_refuses_a_malformed_request_with_a_fixed_400(rig, fields):
    server, cookie, _files = rig
    status, _headers, body = _check(server, cookie, **fields)
    assert status == 400
    assert json.loads(body) == {"error": "invalid_request"}
    assert "surprise" not in body and "not-a-mac" not in body


# ---- the commit ------------------------------------------------------------


def test_commit_registers_the_frame_and_answers_without_the_hash(rig):
    server, cookie, _files = rig
    status, headers, body = _commit(server, cookie)

    assert status == 200
    assert headers["Cache-Control"] == "no-store"
    answer = json.loads(body)
    assert set(answer) == {"label_id", "state", "pack_mah", "frame_id"}
    assert answer["state"] == "waiting"
    assert SECRET_HASH not in body
    assert _pending_count(server.state_dir) == 1
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        stored = conn.execute(
            "SELECT secret_sha256, hardware_type FROM pending_devices WHERE mac = ?", (MAC,)
        ).fetchone()
        assert answer["frame_id"] == fleet_db.get_pending_by_mac(conn, MAC)["id"]
        record = json.loads(fleet_db.meta_get(conn, "frame_prep:" + MAC))
    finally:
        conn.close()
    assert (stored["secret_sha256"], stored["hardware_type"]) == (SECRET_HASH, LIVE)
    assert record["label_id"] == answer["label_id"] and record["release"] == TAG
    rows = fx.audit_rows(server.state_dir, fleet_ops.ACTION_PREPARE)
    assert [r["outcome"] for r in rows] == ["ok"]
    assert SECRET_HASH not in rows[0]["detail"]


@pytest.mark.parametrize("mac, reason", [
    (fx.MAC_LIVE, "already_registered"), (fx.MAC_OWNED, "already_registered"),
    (fx.MAC_PENDING, "already_registered"), (fx.MAC_RETIRED, "retired"),
])
def test_commit_refuses_a_known_mac_with_a_409_and_the_reason_word(rig, mac, reason):
    server, cookie, _files = rig
    status, _headers, body = _commit(server, cookie, mac=mac)
    assert status == 409
    assert json.loads(body) == {"error": "refused", "reason": reason}
    assert SECRET_HASH not in body
    assert SECRET_HASH not in fx.dump_database_text(server.state_dir)
    # The seeded pending and retired frames keep their one row; nothing else appears.
    assert _pending_count(server.state_dir, mac) == (
        1 if mac in (fx.MAC_PENDING, fx.MAC_RETIRED) else 0)


def test_the_second_commit_for_one_mac_keeps_the_first_hash(rig):
    server, cookie, _files = rig
    assert _commit(server, cookie)[0] == 200
    status, _headers, _body = _commit(server, cookie, secret_sha256="cd" * 32)
    assert status == 409
    conn = fleet_db.connect_readonly(server.state_dir)
    try:
        hashes = [r[0] for r in conn.execute(
            "SELECT secret_sha256 FROM pending_devices WHERE mac = ?", (MAC,))]
    finally:
        conn.close()
    assert hashes == [SECRET_HASH]


@pytest.mark.parametrize("fields", [
    {"secret_sha256": "AB" * 32}, {"secret_sha256": "ab" * 31}, {"secret_sha256": ""},
    {"mac": "nope"}, {"surprise": "1"}, {"secret": "ab" * 32},
])
def test_commit_refuses_a_malformed_request_with_a_fixed_400(rig, fields):
    server, cookie, _files = rig
    status, _headers, body = _commit(server, cookie, **fields)
    assert status == 400
    assert json.loads(body) == {"error": "invalid_request"}
    assert _pending_count(server.state_dir) == 0


@pytest.mark.parametrize("send", [_check, _commit])
def test_a_release_that_cannot_be_flashed_is_a_404_not_a_malformed_request(rig, send):
    server, cookie, _files = rig
    status, _headers, body = send(server, cookie, release="fw-v9.9.9")
    assert status == 404
    assert json.loads(body) == {"error": "unavailable"}
    assert _pending_count(server.state_dir) == 0


def test_commit_without_a_hash_field_is_a_400(rig):
    server, cookie, _files = rig
    status, _headers, _body = fx.post(server, cookie, console_prepare.COMMIT_PATH, {
        "mac": MAC, "hardware_type": LIVE, "release": TAG, "profile": "plane"})
    assert status == 400
    assert _pending_count(server.state_dir) == 0


def test_a_database_failure_is_a_fixed_503_and_registers_nothing(rig, monkeypatch):
    server, cookie, _files = rig

    def broken(*_args, **_kwargs):
        raise sqlite3.OperationalError("disk I/O error " + SECRET_HASH)

    monkeypatch.setattr(fleet_ops, "prepare_commit", broken)
    status, _headers, body = _commit(server, cookie)
    assert (status, json.loads(body)) == (503, {"error": "unavailable"})
    assert SECRET_HASH not in body and "disk" not in body
    assert _pending_count(server.state_dir) == 0


def test_an_unreadable_fleet_database_makes_check_a_fixed_503(rig, monkeypatch):
    server, cookie, _files = rig

    def broken(*_args, **_kwargs):
        raise fleet_db.FleetDbError("cannot open")

    monkeypatch.setattr(fleet_ops, "prepare_verdict", broken)
    status, _headers, body = _check(server, cookie)
    assert (status, json.loads(body)) == (503, {"error": "unavailable"})


# ---- who may reach it ------------------------------------------------------


def test_a_post_without_the_anti_forgery_token_does_nothing(rig):
    server, cookie, _files = rig
    body = urllib.parse.urlencode({
        "mac": MAC, "hardware_type": LIVE, "release": TAG, "secret_sha256": SECRET_HASH,
        "profile": "plane"}).encode()
    status, _headers, _page = http_request(
        server.url(console_prepare.COMMIT_PATH), "POST", data=body, cookie=cookie)
    assert status != 200
    assert _pending_count(server.state_dir) == 0


def test_a_plain_user_and_an_anonymous_caller_reach_none_of_it(rig):
    server, _cookie, _files = rig
    user = fx.user_cookie(server.state_dir)
    for path in (console_prepare.PREPARE_PATH, _manifest_url()):
        assert fx.get(server, user, path)[0] == 404
        assert http_request(server.url(path))[0] == 303
    assert fx.post(server, user, console_prepare.CHECK_PATH, {"mac": MAC})[0] == 404
    assert fx.post(server, user, console_prepare.COMMIT_PATH, {"mac": MAC})[0] == 404
    assert _pending_count(server.state_dir) == 0
