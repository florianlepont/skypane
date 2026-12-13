# SPDX-License-Identifier: AGPL-3.0-only
"""The identity label of a prepared frame: the public-origin accessor, the
label markup (content, escaping, the QR target, the printed address and
both languages) and the admin-only route over real HTTP.

A printed QR cannot be decoded here, so the tests pin the encoder's matrix for
the exact text the label must encode; one person scans a printed label at the
bench."""
import html
import re
import uuid

import pytest

import fleet_console_support as fx
from companion import auth, i18n, oidc, prefs
from companion.console import pairing as console_pairing
from companion.console import prepare_label as console_label
from companion.pages import frame_data_page, prepare_label_page as label_page
from companion_app_server import http_request
from server import fleet_db, fleet_ops, hardware, label_qr

LIVE = hardware.LEGACY_KEY
TAG = "fw-v1.2.2"
MAC = "02:00:00:00:00:01"
SECRET_HASH = "ab" * 32
ORIGIN = "https://frames.example.test"
LABEL_ID = "3f2a9c1e-5b7d-4e08-9a64-0c1d2e3f4a5b"
PAIRING_URL = ORIGIN + console_pairing.PAIR_FRAME_PATH
HEX64 = re.compile(r"[0-9a-fA-F]{64}")
SAMPLE_TYPE = "XIAO ePaper EE02 13.3in Spectra 6"


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield
    prefs.set_request_prefs(lang="en")


def _label(**fields):
    args = {"label_id": LABEL_ID, "type_name": SAMPLE_TYPE, "mac": MAC,
            "pairing_url": PAIRING_URL, "origin": ORIGIN}
    args.update(fields)
    return label_page.label_html(**args)


def _svg_of(markup):
    found = re.findall(r"<svg\b.*?</svg>", markup, re.S)
    assert len(found) == 1
    return found[0]


def _label_region(page):
    found = re.findall(r'<article class="prepare-label".*?</article>', page, re.S)
    assert len(found) == 1
    return found[0]


def _main_of(page):
    found = re.findall(r"<main\b.*?</main>", page, re.S)
    assert len(found) == 1
    return found[0]


def _mac_forms(mac):
    bare = mac.replace(":", "")
    return {mac, mac.upper(), mac.replace(":", "-"), mac.replace(":", "-").upper(),
            bare, bare.upper(), mac.replace(":", ".")}


# ---- public_origin ----------------------------------------------------------


def test_public_origin_is_the_configured_url_without_a_trailing_slash():
    env = {oidc.ENV_PUBLIC_URL: "https://frames.example.test/"}
    assert oidc.public_origin(env) == "https://frames.example.test"


def test_public_origin_prefers_the_configured_url_over_the_host():
    env = {oidc.ENV_PUBLIC_URL: "https://one.example.test", oidc.ENV_HOST: "two.example.test"}
    assert oidc.public_origin(env) == "https://one.example.test"


def test_public_origin_is_derived_from_the_host_over_https():
    assert oidc.public_origin({oidc.ENV_HOST: "frames.example.test"}) == ORIGIN


@pytest.mark.parametrize("env", [
    {},
    {oidc.ENV_HOST: "  "},
    {oidc.ENV_PUBLIC_URL: "http://frames.example.test"},
    {oidc.ENV_PUBLIC_URL: "https://frames.example.test/path"},
    {oidc.ENV_PUBLIC_URL: "https://frames.example.test?x=1"},
    {oidc.ENV_PUBLIC_URL: "ftp://frames.example.test"},
    {oidc.ENV_PUBLIC_URL: "frames.example.test"},
])
def test_public_origin_is_none_when_nothing_usable_is_configured(env):
    assert oidc.public_origin(env) is None


def test_public_origin_allows_plain_http_on_loopback_only_behind_the_test_flag():
    env = {oidc.ENV_PUBLIC_URL: "http://127.0.0.1:8080"}
    assert oidc.public_origin(env) is None
    env[oidc.ENV_ALLOW_INSECURE] = "1"
    assert oidc.public_origin(env) == "http://127.0.0.1:8080"
    env[oidc.ENV_PUBLIC_URL] = "http://frames.example.test"
    assert oidc.public_origin(env) is None


def test_public_origin_reads_the_process_environment_by_default(monkeypatch):
    monkeypatch.setenv(oidc.ENV_PUBLIC_URL, "https://env.example.test")
    assert oidc.public_origin() == "https://env.example.test"


# ---- label_content ----------------------------------------------------------


def test_label_content_shows_the_id_the_type_name_and_one_svg():
    markup = _label()
    assert LABEL_ID in markup
    assert html.escape(SAMPLE_TYPE) in markup
    assert _svg_of(markup).startswith("<svg")


def test_label_content_carries_its_mac_upper_case_with_colons_in_mono():
    markup = _label(mac=MAC.lower())
    assert '<p class="prepare-label__mac mono">%s</p>' % MAC.upper() in markup


def test_label_content_carries_no_secret_hash_name_or_owner():
    markup = _label()
    assert not HEX64.search(markup)
    assert "csrf" not in markup.lower()
    assert "<script" not in markup
    assert "<form" not in markup
    assert "<a " not in markup


def test_label_content_escapes_every_dynamic_value():
    markup = _label(
        label_id='"><img src=x onerror=alert(1)>', type_name="<b>&\"'",
        origin="https://a.example.test/<i>")
    assert "<img" not in markup
    assert "<b>" not in markup
    assert "<i>" not in markup
    assert "&lt;b&gt;" in markup


def test_label_content_says_what_the_qr_is_for_in_text_for_a_screen_reader():
    markup = _label()
    assert 'role="img"' in markup
    assert "QR code" in markup


# ---- qr_target --------------------------------------------------------------


def test_qr_target_is_the_pairing_page_of_the_configured_origin():
    assert _svg_of(_label()) == label_qr.qr_svg(ORIGIN + "/pair-frame")


def test_qr_target_changes_with_the_url_it_is_given():
    other = _svg_of(_label(pairing_url="https://other.example.test/pair-frame"))
    assert other != _svg_of(_label())
    assert other == label_qr.qr_svg("https://other.example.test/pair-frame")


def test_the_label_never_prints_the_pairing_url_text_or_a_scheme():
    markup = _label()
    assert "https://" not in markup
    assert "pair-frame" not in markup


# ---- the printed address ----------------------------------------------------


def test_the_address_is_the_origin_without_scheme_plus_the_frame_data_path():
    assert label_page.address_text(ORIGIN) == "frames.example.test/frame-data"
    assert label_page.address_text("http://127.0.0.1:8080") == "127.0.0.1:8080/frame-data"
    assert label_page.FRAME_DATA_ROUTE == frame_data_page.FRAME_DATA_ROUTE


def test_the_label_prints_the_address_once_as_a_plain_line_and_not_as_a_second_qr():
    markup = _label()
    assert markup.count("frames.example.test/frame-data") == 1
    assert 'class="prepare-label__address"' in markup
    assert markup.count("<svg") == 1


def test_the_address_is_in_both_languages():
    for lang in ("en", "fr"):
        prefs.set_request_prefs(lang=lang)
        assert "frames.example.test/frame-data" in _label()


# ---- bilingual --------------------------------------------------------------


def test_every_label_string_has_a_french_value():
    ids = [msg_id for msg_id in i18n.REGISTRY if msg_id.startswith("admin_prepare_label.")]
    assert len(ids) >= 5
    for msg_id in ids:
        french = i18n_fr_value(msg_id)
        assert french and french != i18n.REGISTRY[msg_id], msg_id


def i18n_fr_value(msg_id):
    import companion.i18n_fr as i18n_fr
    return i18n_fr.BY_ID.get(msg_id)


def test_the_label_text_follows_the_request_language():
    english = _label()
    prefs.set_request_prefs(lang="fr")
    french = _label()
    assert english != french
    assert "Scan to add this frame" in english
    assert "Scannez" in french


def test_the_page_body_and_the_notice_are_in_both_languages():
    english = label_page.render_body(_label())
    notice = label_page.unavailable_html()
    prefs.set_request_prefs(lang="fr")
    assert label_page.render_body(_label()) != english
    assert label_page.unavailable_html() != notice


# ---- the route --------------------------------------------------------------


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    server.apply_env({oidc.ENV_PUBLIC_URL: ORIGIN})
    return server, seed


def _prepare(state_dir, mac=MAC, hardware_type=LIVE):
    conn = fleet_db.connect(state_dir)
    try:
        return fleet_ops.prepare_commit(
            conn, state_dir, mac, hardware_type, TAG, SECRET_HASH, fx.ACTOR).label_id
    finally:
        conn.close()


def _path(label_id):
    return console_label.LABEL_PREFIX + label_id


def test_route_content_an_administrator_gets_the_label(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    status, headers, page = fx.get(server, fx.admin_cookie(server.state_dir), _path(label_id))

    assert status == 200
    assert headers["Cache-Control"] == "no-store"
    assert label_id in page
    assert html.escape(hardware.get_profile(LIVE).label) in page
    assert _svg_of(_label_region(page)) == label_qr.qr_svg(PAIRING_URL)
    assert "frames.example.test/frame-data" in page


def test_route_content_the_label_page_plays_no_opening_splash(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    _status, _headers, page = fx.get(
        server, fx.admin_cookie(server.state_dir), _path(label_id))

    assert "data-splash-off" in page
    assert 'class="splash' not in page and "data-splash>" not in page


def test_route_content_the_label_holds_its_own_mac_but_no_hash_code_or_other_frame(rig):
    server, seed = rig
    label_id = _prepare(server.state_dir)
    fx.issue_code(server.state_dir, seed.pending_id)

    for lang in ("en", "fr"):
        cookie = "%s; %s=%s" % (fx.admin_cookie(server.state_dir), auth.UI_LANG_COOKIE_NAME, lang)
        status, _headers, page = fx.get(server, cookie, _path(label_id))
        assert status == 200
        assert ("Scannez pour ajouter ce cadre" in page) == (lang == "fr")
        assert ("Scan to add this frame" in page) == (lang == "en")
        assert "frames.example.test/frame-data" in page
        # The shell around the label carries the session's anti-forgery token,
        # which is 64 hex digits; the label itself must hold no such string.
        assert not HEX64.search(_label_region(page))
        assert fx.FAKE_CODE not in page
        assert fx.SECRET_HASH not in page and SECRET_HASH not in page
        assert MAC.upper() in _label_region(page)
        for form in _mac_forms(fx.MAC_PENDING) | _mac_forms(fx.MAC_LIVE):
            assert form not in page
        assert "Orly frame" not in page and "Kitchen" not in page
        region = _label_region(page)
        assert fx.ADMIN_EMAIL not in region and fx.OWNER_EMAIL not in region


def test_route_content_reading_the_label_never_issues_or_changes_a_pairing_code(rig):
    server, seed = rig
    label_id = _prepare(server.state_dir)
    fx.issue_code(server.state_dir, seed.pending_id)

    def snapshot():
        conn = fleet_db.connect(server.state_dir)
        try:
            return [tuple(row) for row in conn.execute(
                "SELECT * FROM pending_devices ORDER BY id")], conn.execute(
                "SELECT COUNT(*) FROM audit_log").fetchone()[0]
        finally:
            conn.close()

    before = snapshot()
    fx.get(server, fx.admin_cookie(server.state_dir), _path(label_id))
    assert snapshot() == before


def test_forged_host_does_not_change_the_qr(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    cookie = fx.admin_cookie(server.state_dir)
    _status, _headers, plain = fx.get(server, cookie, _path(label_id))
    _status, _headers, forged = fx.get(server, cookie, _path(label_id), headers={
        "Host": "attacker.test", "X-Forwarded-Host": "attacker.test",
        "Forwarded": "host=attacker.test", "X-Forwarded-Proto": "http"})

    assert _svg_of(_label_region(forged)) == _svg_of(_label_region(plain))
    assert "attacker" not in forged
    assert "frames.example.test/frame-data" in forged


def test_forged_host_the_qr_follows_the_configuration_when_it_changes(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    cookie = fx.admin_cookie(server.state_dir)
    server.apply_env({oidc.ENV_PUBLIC_URL: "https://elsewhere.example.test"})
    _status, _headers, page = fx.get(server, cookie, _path(label_id))
    assert _svg_of(_label_region(page)) == label_qr.qr_svg(
        "https://elsewhere.example.test/pair-frame")
    assert "elsewhere.example.test/frame-data" in page


def test_forged_host_without_a_public_origin_answers_503_and_no_qr(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    server.apply_env({oidc.ENV_PUBLIC_URL: None, oidc.ENV_HOST: None})
    cookie = fx.admin_cookie(server.state_dir)
    status, headers, page = fx.get(
        server, cookie, _path(label_id), headers={"Host": "attacker.test"})

    assert status == 503
    assert headers["Cache-Control"] == "no-store"
    assert '<article class="prepare-label"' not in page
    assert label_id not in page
    assert "attacker" not in page
    assert "address of this site" in page


@pytest.mark.parametrize("make", [
    lambda real: "not-a-uuid",
    lambda real: real.upper(),
    lambda real: real.replace("-", ""),
    lambda real: str(uuid.uuid4()),
    lambda real: real + "/",
    lambda real: real + "x",
    lambda real: "../" + real,
    lambda real: "",
])
def test_access_a_malformed_upper_case_or_unknown_label_id_is_a_fixed_404(rig, make):
    server, _seed = rig
    real = _prepare(server.state_dir)
    cookie = fx.admin_cookie(server.state_dir)
    status, _headers, page = fx.get(server, cookie, _path(make(real)))
    _status, _headers, nothing = fx.get(server, cookie, "/zz-no-such-page")

    assert status == 404
    assert real not in page
    # The same shared 404 body as any unknown page, whatever was asked for.
    assert _main_of(page) == _main_of(nothing)


def test_access_a_label_id_that_is_not_a_lower_case_uuid_never_reaches_the_lookup(rig, monkeypatch):
    server, _seed = rig
    real = _prepare(server.state_dir)
    looked_up = []
    original = fleet_ops.prepared_record

    def spy(conn, label_id):
        looked_up.append(label_id)
        return original(conn, label_id)

    monkeypatch.setattr(fleet_ops, "prepared_record", spy)
    cookie = fx.admin_cookie(server.state_dir)
    for bad in ("not-a-uuid", real.upper(), real.replace("-", ""), "{%s}" % real):
        assert fx.get(server, cookie, _path(bad))[0] == 404
    assert looked_up == []
    assert fx.get(server, cookie, _path(real))[0] == 200
    assert looked_up == [real]


def test_access_an_administrator_with_a_label_that_is_gone_gets_404(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        conn.execute("DELETE FROM meta WHERE key = ?", (fleet_ops.PREPARE_META_PREFIX + MAC,))
        conn.commit()
    finally:
        conn.close()
    status, _headers, _page = fx.get(server, fx.admin_cookie(server.state_dir), _path(label_id))
    assert status == 404


def test_access_anonymous_goes_to_sign_in_and_people_who_are_not_admins_get_404(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    path = _path(label_id)

    status, headers, _body = http_request(server.url(path))
    assert status in (302, 303)
    assert "/login" in headers["Location"]

    for email in (fx.USER_EMAIL, fx.OWNER_EMAIL):
        cookie = fx.user_cookie(server.state_dir, email)
        status, _headers, page = fx.get(server, cookie, path)
        assert status == 404
        assert label_id not in page


def test_access_a_label_is_read_only_the_other_methods_are_refused(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    status, _headers, _body = http_request(
        server.url(_path(label_id)), "POST", data={}, cookie=fx.admin_cookie(server.state_dir))
    assert status in (403, 404, 405)


def test_the_label_id_in_the_path_is_the_random_one_the_preparation_stored(rig):
    server, _seed = rig
    label_id = _prepare(server.state_dir)
    conn = fleet_db.connect(server.state_dir)
    try:
        record = fleet_ops.prepared_record(conn, label_id)
    finally:
        conn.close()
    assert record is not None and record.mac == MAC
    assert uuid.UUID(label_id).version == 4
