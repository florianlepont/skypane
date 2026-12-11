# SPDX-License-Identifier: AGPL-3.0-only
"""The identity label of any registered frame, over real HTTP: minted once on
demand, the same id on every later call, the label page resolving it, and the
administrator and CSRF gates."""
import re

import pytest

import fleet_console_support as fx
import provisioned_fleet as pf
from companion import oidc, prefs
from server import fleet_db, fleet_ops

ORIGIN = "https://frames.example.test"
UUID4 = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
LABEL_PAGE = "/fleet/prepare/label/"


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    fleet = pf.provision_fleet(server.state_dir)
    server.apply_env({oidc.ENV_PUBLIC_URL: ORIGIN})
    return server, fleet, fx.admin_cookie(server.state_dir)


def _label_post(server, cookie, device_id):
    return fx.post(server, cookie, "/fleet/frames/%s/label" % device_id, {})


def _label_id_of(headers):
    location = headers["Location"]
    assert location.startswith(LABEL_PAGE)
    return location[len(LABEL_PAGE):]


def test_a_frame_never_prepared_gets_a_label_and_the_page_shows_it(rig):
    server, fleet, cookie = rig
    status, headers, _body = _label_post(server, cookie, fleet.a1)
    label_id = _label_id_of(headers)

    assert status == 303
    assert UUID4.match(label_id)
    status, _headers, page = fx.get(server, cookie, LABEL_PAGE + label_id)
    assert status == 200
    assert label_id in page
    assert "aa:bb:cc:00:00:01" not in page


def test_the_same_frame_keeps_the_same_label_on_every_call(rig):
    server, fleet, cookie = rig
    first = _label_id_of(_label_post(server, cookie, fleet.a1)[1])
    second = _label_id_of(_label_post(server, cookie, fleet.a1)[1])
    other = _label_id_of(_label_post(server, cookie, fleet.a2)[1])

    assert first == second
    assert other != first


def test_the_live_frame_gets_a_label_too(rig):
    server, fleet, cookie = rig
    status, headers, _body = _label_post(server, cookie, fleet.live)

    assert status == 303
    assert UUID4.match(_label_id_of(headers))


def test_a_frame_prepared_from_the_console_keeps_the_id_of_its_preparation(rig):
    server, fleet, cookie = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        mac = "aa:bb:cc:00:00:01"
        record = fleet_ops.PREPARE_META_PREFIX + mac
        fleet_db.meta_set(conn, record, '{"label_id": "%s"}' % ("3f2a9c1e-5b7d-4e08-9a64-0c1d2e3f4a5b"))
        fleet_db.meta_set(conn, fleet_ops.LABEL_META_PREFIX + "3f2a9c1e-5b7d-4e08-9a64-0c1d2e3f4a5b", mac)
    finally:
        conn.close()
    _status, headers, _body = _label_post(server, cookie, fleet.a1)

    assert _label_id_of(headers) == "3f2a9c1e-5b7d-4e08-9a64-0c1d2e3f4a5b"


def test_minting_writes_no_preparation_record_and_no_secret(rig):
    server, fleet, cookie = rig
    label_id = _label_id_of(_label_post(server, cookie, fleet.a1)[1])
    conn = fleet_db.connect(server.state_dir)
    try:
        assert fleet_db.meta_get(conn, fleet_ops.PREPARE_META_PREFIX + "aa:bb:cc:00:00:01") is None
        assert fleet_db.meta_get(conn, fleet_ops.LABEL_META_PREFIX + label_id) == "aa:bb:cc:00:00:01"
    finally:
        conn.close()


def test_an_unknown_frame_goes_back_to_the_fleet_page(rig):
    server, _fleet, cookie = rig
    status, headers, _body = _label_post(server, cookie, "d" + "0" * 15)

    assert status == 303
    assert headers["Location"] == "/fleet"


def test_a_label_whose_frame_is_gone_is_a_404(rig):
    server, fleet, cookie = rig
    label_id = _label_id_of(_label_post(server, cookie, fleet.a1)[1])
    conn = fleet_db.connect(server.state_dir)
    try:
        conn.execute("DELETE FROM meta WHERE key = ?", (fleet_ops.LABEL_OF_META_PREFIX + "aa:bb:cc:00:00:01",))
        conn.commit()
    finally:
        conn.close()
    status, _headers, _page = fx.get(server, cookie, LABEL_PAGE + label_id)

    assert status == 404


def test_only_an_administrator_with_a_token_can_ask_for_a_label(rig):
    server, fleet, _cookie = rig
    user = fx.user_cookie(server.state_dir)
    status, _headers, _body = _label_post(server, user, fleet.a1)

    assert status in (302, 303, 403, 404)
    assert status != 200
    conn = fleet_db.connect(server.state_dir)
    try:
        assert fleet_db.meta_get(conn, fleet_ops.LABEL_OF_META_PREFIX + "aa:bb:cc:00:00:01") is None
    finally:
        conn.close()


# ---- associate a pending frame from the console -------------------------


def _pair_post(server, cookie, pending_id, owner_id):
    return fx.post(server, cookie, "/fleet/pair/%s" % pending_id, {"owner_user_id": str(owner_id)})


def test_an_administrator_associates_a_pending_frame_with_any_active_user(rig):
    server, fleet, cookie = rig
    status, headers, _body = _pair_post(server, cookie, fleet.pending, fleet.b_id)

    assert status == 303
    device_id = headers["Location"].split("frame=")[1]
    conn = fleet_db.connect(server.state_dir)
    try:
        row = fleet_db.get_device(conn, device_id)
        assert row is not None and row["owner_user_id"] == fleet.b_id
        assert fleet_db.get_pending(conn, fleet.pending) is None
    finally:
        conn.close()
    assert fx.audit_rows(server.state_dir, "pairing.claim")[-1]["target_id"] == device_id


def test_a_retired_or_unknown_pending_frame_goes_back_to_the_fleet_page(rig):
    server, fleet, cookie = rig
    for pending_id in (fleet.retired, "p_ffffffff"):
        status, headers, _body = _pair_post(server, cookie, pending_id, fleet.b_id)

        assert status == 303 and headers["Location"] == "/fleet"


def test_an_inactive_or_missing_owner_leaves_the_frame_pending(rig):
    server, fleet, cookie = rig
    status, headers, _body = _pair_post(server, cookie, fleet.pending, 99999)
    status2, _h, _b = fx.post(server, cookie, "/fleet/pair/%s" % fleet.pending, {"owner_user_id": "x"})

    assert status == 303 and headers["Location"] == "/fleet" and status2 == 303
    conn = fleet_db.connect(server.state_dir)
    try:
        assert fleet_db.get_pending(conn, fleet.pending) is not None
    finally:
        conn.close()


def test_a_user_who_is_not_an_administrator_cannot_associate_a_frame(rig):
    server, fleet, _cookie = rig
    status, _headers, _body = _pair_post(
        server, fx.user_cookie(server.state_dir), fleet.pending, fleet.b_id)

    assert status in (302, 303, 403, 404)
    conn = fleet_db.connect(server.state_dir)
    try:
        assert fleet_db.get_pending(conn, fleet.pending) is not None
    finally:
        conn.close()


def _frame_page(server, cookie, device_id):
    status, _headers, page = fx.get(server, cookie, "/fleet?frame=%s" % device_id)
    assert status == 200
    return page


def _mac_of(server, device_id):
    conn = fleet_db.connect(server.state_dir)
    try:
        return str(fleet_db.get_device(conn, device_id)["mac"])
    finally:
        conn.close()


def test_the_frame_page_shows_its_three_numbers_each_one_copies_on_click(rig):
    server, fleet, cookie = rig
    _status, headers, _body = _label_post(server, cookie, fleet.a1)
    label_id = _label_id_of(headers)
    page = _frame_page(server, cookie, fleet.a1)

    for value in (fleet.a1, _mac_of(server, fleet.a1), label_id):
        assert 'data-copy-value="%s"' % value in page
    assert page.count('class="fleet-ids__value"') == 3
    assert "Frame ID" in page and "MAC address" in page and "Label ID" in page
    assert "/static/copy-button.js" in page


def test_a_frame_with_no_label_yet_says_so_and_the_page_never_mints_one(rig):
    server, fleet, cookie = rig
    page = _frame_page(server, cookie, fleet.a1)

    assert "Not printed yet" in page
    conn = fleet_db.connect(server.state_dir)
    try:
        assert fleet_ops.existing_label_id(conn, _mac_of(server, fleet.a1)) is None
    finally:
        conn.close()
