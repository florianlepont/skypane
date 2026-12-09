# SPDX-License-Identifier: AGPL-3.0-only
"""Reassign, re-activate, reset settings and delete history over real HTTP: data handling, the live
frame guard, access loss for the previous owner, refusals and CSRF/role gates."""
import hashlib
import html
import json
import os

import pytest

import fleet_console_support as fx
import provisioned_fleet as pf
from companion import auth, device_scope, prefs
from companion.console import lifecycle as console_lifecycle, routes as console_routes
from companion_app_server import http_request
from server import device_dirs, fleet_db, history_archive, history_db, state_store


@pytest.fixture(autouse=True)
def _english():
    prefs.set_request_prefs(lang="en")
    yield


@pytest.fixture
def rig(app_server_in_process):
    server = app_server_in_process
    fleet = pf.provision_fleet(server.state_dir)
    return server, fleet, fx.admin_cookie(server.state_dir)


def _root_snapshot(state_dir):
    """Relative path -> sha256 of every file under the state
    directory except the database and its journal files."""
    out = {}
    for root, _dirs, names in os.walk(state_dir):
        for name in names:
            if name.startswith("fleet.db") or name.endswith(("-wal", "-shm", "-journal")):
                continue
            full = os.path.join(root, name)
            with open(full, "rb") as fh:
                out[os.path.relpath(full, state_dir)] = hashlib.sha256(fh.read()).hexdigest()
    return out


def _device_row(state_dir, device_id):
    conn = fleet_db.connect(state_dir)
    try:
        row = fleet_db.get_device(conn, device_id)
        return None if row is None else dict(row)
    finally:
        conn.close()


def _pending_row(state_dir, pending_id):
    conn = fleet_db.connect(state_dir)
    try:
        row = fleet_db.get_pending(conn, pending_id)
        return None if row is None else dict(row)
    finally:
        conn.close()


def _frame_post(server, cookie, frame_id, action, **form):
    return fx.post(server, cookie, "/fleet/frames/%s/%s" % (frame_id, action), form)


def _flash_page(server, cookie, headers):
    cookies = [value.split(";")[0] for key, value in headers.items()
               if key.lower() == "set-cookie" and value.startswith("sp_flash=")]
    return fx.get(server, cookie + "; " + cookies[0], "/fleet")[2]


def _files(directory):
    found = set()
    for root, _dirs, names in os.walk(directory):
        for name in names:
            found.add(os.path.relpath(os.path.join(root, name), directory))
    return found


def _dirty(state_dir, device_id):
    """Fill the frame's directory with every kind of per-owner data."""
    directory = pf.device_dir(state_dir, device_id)
    with history_db.open_db(directory):
        pass
    state_store.save_poll_state(directory, {"hold": None})
    for name in ("calendar_secret.json", "name_overrides.json", "rules.json"):
        with open(os.path.join(directory, name), "w") as fh:
            fh.write('{"marker": "previous-owner"}')
    return directory


def _identity(state_dir, device_id):
    conn = fleet_db.connect(state_dir)
    try:
        row = conn.execute(
            "SELECT mac, secret_sha256, token FROM devices WHERE id = ?",
            (device_id,)).fetchone()
        return tuple(row)
    finally:
        conn.close()


# --- reassign ---------------------------------------------------------------


def test_reassign_wipes_the_previous_owners_data_and_keeps_the_identity(rig):
    server, fleet, cookie = rig
    directory = _dirty(server.state_dir, fleet.a1)
    assert {"history.db", "poll_state.json", "calendar_secret.json",
            "gallery/sample.png"} <= _files(directory)
    before = _identity(server.state_dir, fleet.a1)
    status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
    assert status == 303 and headers["Location"] == "/fleet?frame=%s&tab=access" % fleet.a1
    assert "Frame reassigned" in _flash_page(server, cookie, headers)
    assert _files(directory) == {device_dirs.CONFIG_FILENAME, device_dirs.PANEL_FILENAME}
    with open(os.path.join(directory, device_dirs.CONFIG_FILENAME)) as fh:
        assert json.load(fh) == {"wake_interval_s": 900}
    row = _device_row(server.state_dir, fleet.a1)
    assert row["owner_user_id"] == fleet.b_id
    assert row["location_id"] is None and row["name"] is None
    assert _identity(server.state_dir, fleet.a1) == before
    audit_rows = fx.audit_rows(server.state_dir, "device.reassign")
    assert audit_rows[-1]["outcome"] == "ok" and audit_rows[-1]["target_id"] == fleet.a1


def test_the_previous_owner_loses_access_and_the_new_owner_gains_it(rig):
    server, fleet, cookie = rig
    old_cookie = fx.user_cookie(server.state_dir, pf.USER_A_EMAIL)
    new_cookie = fx.user_cookie(server.state_dir, pf.USER_B_EMAIL)
    path = "/devices/%s/" % fleet.a1
    assert fx.get(server, old_cookie, path)[0] == 200
    assert fx.get(server, new_cookie, path)[0] == 404
    _frame_post(server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
    assert fx.get(server, old_cookie, path)[0] == 404
    status, _headers, body = fx.get(server, new_cookie, path)
    assert status == 200
    assert pf.NAME_A1 not in body


def test_reassigning_the_live_frame_changes_only_the_owner(rig):
    server, fleet, cookie = rig
    before = _root_snapshot(server.state_dir)
    status, headers, _ = _frame_post(
        server, cookie, fleet.live, "reassign", owner_user_id=str(fleet.a_id))
    assert status == 303
    assert _device_row(server.state_dir, fleet.live)["owner_user_id"] == fleet.a_id
    after = _root_snapshot(server.state_dir)
    assert after == before


# --- re-activate -------------------------------------------------------------


def test_reactivate_returns_the_frame_to_pairing_with_a_wiped_directory(rig):
    server, fleet, cookie = rig
    source = fleet.retired
    pending = _pending_row(server.state_dir, source)
    previous = pending["previous_state_path"]
    directory = device_dirs.resolve_state_dir(server.state_dir, previous)
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, "calendar_secret.json"), "w") as fh:
        fh.write("{}")
    status, headers, _ = _frame_post(server, cookie, source, "reactivate")
    assert status == 303
    assert "Frame re-activated" in _flash_page(server, cookie, headers)
    row = _pending_row(server.state_dir, source)
    assert row["status"] == "pending" and row["code_hash"] is None
    assert not os.path.exists(directory)
    assert fx.audit_rows(server.state_dir, "device.reactivate")[-1]["outcome"] == "ok"


@pytest.mark.parametrize("lang,expected", [
    (None, ("Frame re-activated", "Press Reset on the frame to show its pairing code now.",
            "up to 24 hours from now")),
    ("fr", ("Cadre réactivé", "appuyez sur Reset pour afficher tout de suite son code",
            "dans 24\u00a0h au plus")),
])
def test_the_reactivation_flash_explains_the_wake_and_how_to_wake_the_frame(
        rig, lang, expected):
    server, fleet, cookie = rig
    status, headers, _ = _frame_post(server, cookie, fleet.retired, "reactivate")
    assert status == 303
    if lang:
        cookie += "; %s=%s" % (auth.UI_LANG_COOKIE_NAME, lang)
    page = html.unescape(_flash_page(server, cookie, headers))
    for part in expected:
        assert part in page


def test_reactivating_a_row_that_is_not_retired_changes_nothing(rig):
    server, fleet, cookie = rig
    before = _pending_row(server.state_dir, fleet.pending)
    status, headers, _ = _frame_post(server, cookie, fleet.pending, "reactivate")
    assert status == 303
    assert "Frame not found" in _flash_page(server, cookie, headers)
    assert _pending_row(server.state_dir, fleet.pending) == before
    assert fx.audit_rows(server.state_dir, "device.reactivate") == []


# --- failures ---------------------------------------------------------------


def _fail_the_ok_audit(monkeypatch, action):
    real = fleet_db.audit_append

    def failing(conn, actor, act, *args, **kwargs):
        if act == action and (args[2] if len(args) > 2 else kwargs.get("outcome")) == "ok":
            raise OSError("simulated failure before commit")
        return real(conn, actor, act, *args, **kwargs)

    monkeypatch.setattr(fleet_db, "audit_append", failing)


def _without_lock_files(files):
    """The poll-cycle lock file is created by the busy guard itself, and the
    history archive is the deliberate copy taken before a wipe."""
    return {
        k: v for k, v in files.items()
        if not k.endswith("poll.lock") and not k.startswith("history-archive/")
    }


def _only_new_audit_rows(rows, before):
    return [r for r in rows if r["id"] not in {b["id"] for b in before}]


def _without_archive_rows(rows):
    """The audit rows of the lifecycle action itself, minus the archive rows
    that precede it."""
    return [r for r in rows if r["action"] != "device.history_archive"]


def test_a_failed_reassign_restores_everything_and_flashes_instead_of_a_500(
        rig, monkeypatch):
    server, fleet, cookie = rig
    directory = _dirty(server.state_dir, fleet.a1)
    tables, files = _state_fingerprint(server)
    before_audit = fx.audit_rows(server.state_dir)
    _fail_the_ok_audit(monkeypatch, "device.reassign")
    status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
    assert status == 303 and headers["Location"] == "/fleet"
    after_tables, after_files = _state_fingerprint(server)
    assert "Action failed" in _flash_page(server, cookie, headers)
    assert _without_lock_files(after_files) == _without_lock_files(files)
    assert after_tables["devices"] == tables["devices"]
    assert "calendar_secret.json" in _files(directory)
    new = _only_new_audit_rows(fx.audit_rows(server.state_dir), before_audit)
    assert [r["outcome"] for r in new if r["action"] == "device.history_archive"] == ["ok"]
    new = _without_archive_rows(new)
    assert [(r["action"], r["outcome"]) for r in new] == [("device.reassign", "failed")]
    assert json.loads(new[0]["detail"]) == {"reason": "storage_error"}
    assert not [n for n in os.listdir(os.path.dirname(directory)) if n.startswith(".wipe-")]


def test_a_failed_reactivate_restores_everything_and_flashes_instead_of_a_500(
        rig, monkeypatch):
    server, fleet, cookie = rig
    pending = _pending_row(server.state_dir, fleet.retired)
    directory = device_dirs.resolve_state_dir(
        server.state_dir, pending["previous_state_path"])
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, "calendar_secret.json"), "w") as fh:
        fh.write("{}")
    tables, files = _state_fingerprint(server)
    before_audit = fx.audit_rows(server.state_dir)
    _fail_the_ok_audit(monkeypatch, "device.reactivate")
    status, headers, _ = _frame_post(server, cookie, fleet.retired, "reactivate")
    assert status == 303
    after_tables, after_files = _state_fingerprint(server)
    assert "Action failed" in _flash_page(server, cookie, headers)
    assert _without_lock_files(after_files) == _without_lock_files(files)
    assert after_tables["pending_devices"] == tables["pending_devices"]
    new = _only_new_audit_rows(fx.audit_rows(server.state_dir), before_audit)
    new = _without_archive_rows(new)
    assert [(r["action"], r["outcome"]) for r in new] == [("device.reactivate", "failed")]


def test_a_reassign_with_a_foreign_state_path_is_refused_and_audited(rig):
    server, fleet, cookie = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        conn.execute(
            "UPDATE devices SET state_path = ? WHERE id = ?",
            ("devices/" + fleet.b1, fleet.a1))
    finally:
        conn.close()
    files = _root_snapshot(server.state_dir)
    status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
    assert status == 303
    assert _root_snapshot(server.state_dir) == files
    assert "Action failed" in _flash_page(server, cookie, headers)
    last = fx.audit_rows(server.state_dir, "device.reassign")[-1]
    assert last["outcome"] == "failed"
    assert json.loads(last["detail"]) == {"reason": "refused"}


# --- history archive refusal ------------------------------------------------


def _block_archive_directory(state_dir):
    """A file where the archive directory belongs: every archive fails."""
    with open(os.path.join(state_dir, history_archive.ARCHIVE_DIRNAME), "w") as fh:
        fh.write("a file where the archive directory belongs")


def _retired_directory_with_history(state_dir, pending_id):
    pending = _pending_row(state_dir, pending_id)
    directory = device_dirs.resolve_state_dir(state_dir, pending["previous_state_path"])
    os.makedirs(directory, exist_ok=True)
    with history_db.open_db(directory):
        pass
    return directory


def _tree_bytes(directory):
    """File bytes under a frame directory, minus the poll lock the busy guard
    creates."""
    out = {}
    for name in _files(directory) - {"poll.lock"}:
        with open(os.path.join(directory, name), "rb") as fh:
            out[name] = fh.read()
    return out


def _archive_refusal_texts(server, cookie, headers, lang=None):
    if lang:
        cookie += "; %s=%s" % (auth.UI_LANG_COOKIE_NAME, lang)
    return html.unescape(_flash_page(server, cookie, headers))


def test_archive_refusal_on_reactivate_changes_nothing_and_says_so(rig):
    server, fleet, cookie = rig
    directory = _retired_directory_with_history(server.state_dir, fleet.retired)
    _block_archive_directory(server.state_dir)
    before_dir = _tree_bytes(directory)
    before_pending = _pending_row(server.state_dir, fleet.retired)
    before_audit = fx.audit_rows(server.state_dir)
    status, headers, _ = _frame_post(server, cookie, fleet.retired, "reactivate")
    assert status == 303 and headers["Location"] == "/fleet"
    page = _archive_refusal_texts(server, cookie, headers)
    assert "History not archived" in page
    assert "Nothing was changed" in page
    assert "Action failed" not in page and "Frame re-activated" not in page
    assert _tree_bytes(directory) == before_dir
    assert _pending_row(server.state_dir, fleet.retired) == before_pending
    new = _only_new_audit_rows(fx.audit_rows(server.state_dir), before_audit)
    assert [(r["action"], r["outcome"]) for r in new] == [("device.history_archive", "failed")]


def test_archive_refusal_on_reassign_changes_nothing_and_says_so(rig):
    server, fleet, cookie = rig
    directory = _dirty(server.state_dir, fleet.a1)
    _block_archive_directory(server.state_dir)
    before_dir = _tree_bytes(directory)
    before_row = _device_row(server.state_dir, fleet.a1)
    before_audit = fx.audit_rows(server.state_dir)
    status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
    assert status == 303 and headers["Location"] == "/fleet"
    page = _archive_refusal_texts(server, cookie, headers)
    assert "History not archived" in page and "Nothing was changed" in page
    assert "Frame reassigned" not in page and "Action failed" not in page
    assert _tree_bytes(directory) == before_dir
    assert _device_row(server.state_dir, fleet.a1) == before_row
    new = _only_new_audit_rows(fx.audit_rows(server.state_dir), before_audit)
    assert [(r["action"], r["outcome"]) for r in new] == [("device.history_archive", "failed")]


def test_the_archive_refusal_text_is_fixed_and_leaks_no_path(rig):
    server, fleet, cookie = rig
    _dirty(server.state_dir, fleet.a1)
    _block_archive_directory(server.state_dir)
    _status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
    page = _archive_refusal_texts(server, cookie, headers)
    assert history_archive.ARCHIVE_DIRNAME not in page
    assert str(server.state_dir) not in page


@pytest.mark.parametrize("action", ["reactivate", "reassign"])
def test_the_archive_refusal_is_in_french(rig, action):
    server, fleet, cookie = rig
    _dirty(server.state_dir, fleet.a1)
    _retired_directory_with_history(server.state_dir, fleet.retired)
    _block_archive_directory(server.state_dir)
    if action == "reactivate":
        _status, headers, _ = _frame_post(server, cookie, fleet.retired, action)
    else:
        _status, headers, _ = _frame_post(
            server, cookie, fleet.a1, action, owner_user_id=str(fleet.b_id))
    page = _archive_refusal_texts(server, cookie, headers, lang="fr")
    assert "Historique non archivé" in page
    assert "Rien n’a été modifié\u00a0:" in page
    assert "History not archived" not in page


def test_a_usable_archive_directory_still_reactivates_and_reassigns(rig):
    server, fleet, cookie = rig
    _retired_directory_with_history(server.state_dir, fleet.retired)
    _dirty(server.state_dir, fleet.a1)
    _status, headers, _ = _frame_post(server, cookie, fleet.retired, "reactivate")
    assert "Frame re-activated" in _flash_page(server, cookie, headers)
    _status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
    assert "Frame reassigned" in _flash_page(server, cookie, headers)
    assert [r["outcome"] for r in fx.audit_rows(server.state_dir, "device.history_archive")] == [
        "ok", "ok"]


# --- guards -----------------------------------------------------------------


def _state_fingerprint(server):
    conn = fleet_db.connect(server.state_dir)
    try:
        tables = {
            name: [tuple(r) for r in conn.execute("SELECT * FROM %s" % name)]
            for name in ("devices", "pending_devices", "audit_log")}
    finally:
        conn.close()
    files = _root_snapshot(server.state_dir)
    return tables, files


@pytest.mark.parametrize("action", ["reactivate", "reassign"])
@pytest.mark.parametrize("frame_id", [
    "d_ffffffff", "p_ffffffff", "..", "d_ZZZZZZZZ", "d_" + "0" * 40, "x"])
def test_unknown_or_malformed_ids_change_nothing(rig, action, frame_id):
    server, fleet, cookie = rig
    before = _state_fingerprint(server)
    status, headers, _ = _frame_post(
        server, cookie, frame_id, action, owner_user_id=str(fleet.b_id))
    assert status in (303, 404)
    assert _state_fingerprint(server) == before


@pytest.mark.parametrize("owner", ["", "abc", "999999", "-1", "1; DROP"])
def test_a_bad_target_owner_changes_nothing(rig, owner):
    server, fleet, cookie = rig
    before = _state_fingerprint(server)
    status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=owner)
    assert status == 303
    assert _state_fingerprint(server) == before
    assert "Choose an active owner" in _flash_page(server, cookie, headers)


def test_a_disabled_target_owner_changes_nothing(rig):
    server, fleet, cookie = rig
    conn = fleet_db.connect(server.state_dir)
    try:
        with fleet_db.transaction(conn):
            conn.execute("UPDATE users SET disabled = 1 WHERE id = ?", (fleet.b_id,))
    finally:
        conn.close()
    before = _state_fingerprint(server)
    status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
    assert status == 303
    assert _state_fingerprint(server) == before
    assert "Choose an active owner" in _flash_page(server, cookie, headers)


def test_reassigning_to_the_same_owner_changes_nothing(rig):
    server, fleet, cookie = rig
    before = _state_fingerprint(server)
    status, headers, _ = _frame_post(
        server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.a_id))
    assert status == 303
    assert _state_fingerprint(server) == before
    assert "Already the owner" in _flash_page(server, cookie, headers)


def test_a_busy_frame_is_refused_without_changes(rig):
    server, fleet, cookie = rig
    directory = pf.device_dir(server.state_dir, fleet.a1)
    lock = device_scope.poll_lock_for(directory)
    assert lock.acquire(blocking=False)
    try:
        before = _state_fingerprint(server)
        status, headers, _ = _frame_post(
            server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
        assert status == 303
        assert _state_fingerprint(server) == before
        assert "Frame is busy" in _flash_page(server, cookie, headers)
    finally:
        lock.release()


def test_a_poll_cycle_in_another_process_blocks_the_wipe(rig):
    from server import poll_cycle
    server, fleet, cookie = rig
    directory = pf.device_dir(server.state_dir, fleet.a1)
    with poll_cycle.poll_cycle_lock(directory):
        before = _state_fingerprint(server)
        status, headers, _ = _frame_post(
            server, cookie, fleet.a1, "reassign", owner_user_id=str(fleet.b_id))
        assert status == 303
        assert _state_fingerprint(server) == before
        assert "Frame is busy" in _flash_page(server, cookie, headers)


def test_the_busy_guard_releases_both_locks(rig):
    _server, fleet, _cookie = rig
    directory = pf.device_dir(_server.state_dir, fleet.a1)
    with console_lifecycle.busy_guard(directory) as free:
        assert free is True
    lock = device_scope.poll_lock_for(directory)
    assert lock.acquire(blocking=False)
    lock.release()
    with console_lifecycle.busy_guard(directory) as free:
        assert free is True


# --- access gates -----------------------------------------------------------


@pytest.mark.parametrize("action", ["reactivate", "reassign"])
def test_the_routes_are_admin_only_and_need_the_csrf_token(rig, action):
    server, fleet, cookie = rig
    before = _state_fingerprint(server)[0]
    path = "/fleet/frames/%s/%s" % (fleet.a1, action)
    user = fx.user_cookie(server.state_dir, pf.USER_A_EMAIL)
    assert fx.post(server, user, path, {"owner_user_id": str(fleet.b_id)})[0] == 404
    body = ("owner_user_id=%s" % fleet.b_id).encode()
    status, headers, _ = http_request(server.url(path), "POST", data=body)
    assert status in (302, 303) and "/" in headers["Location"]
    status, _headers, _body = http_request(
        server.url(path), "POST", data=body, cookie=cookie)
    assert status == 403
    assert _state_fingerprint(server)[0] == before


def test_the_paths_match_the_console_route_constants():
    assert console_lifecycle.FRAME_ACTION_PREFIX == console_routes.FRAME_ACTION_PREFIX
    assert console_lifecycle.REACTIVATE_SUFFIX == console_routes.FRAME_REACTIVATE_SUFFIX
    assert console_lifecycle.REASSIGN_SUFFIX == console_routes.FRAME_REASSIGN_SUFFIX
    assert console_lifecycle.RESET_SETTINGS_SUFFIX == console_routes.FRAME_RESET_SETTINGS_SUFFIX
    assert console_lifecycle.DELETE_HISTORY_SUFFIX == console_routes.FRAME_DELETE_HISTORY_SUFFIX
    assert console_lifecycle.FLEET_PATH == console_routes.FLEET_ROUTE
    assert console_lifecycle.AUDIT_PATH == console_routes.AUDIT_ROUTE


def test_the_french_flash_strings_exist():
    from companion import i18n_fr
    keys = [k for k in i18n_fr.BY_ID if k.startswith("admin_lifecycle.")]
    assert len(keys) >= 15


# --- frame options: reset settings and delete history -------------------------


def _seed_flights(state_dir, device_id):
    directory = pf.device_dir(state_dir, device_id)
    conn = history_db.connect(directory)
    try:
        for n in range(2):
            history_db.record_runway_event(
                conn, ts="2026-02-0%dT10:00:00Z" % (n + 1), hex="abc%d" % n,
                callsign="AFR%d" % n, airline="Air France")
        history_db.record_device_health(conn, "2026-02-01T10:00:00Z", battery_mv=4000)
    finally:
        conn.close()
    return directory


def _flight_count(directory):
    conn = history_db.connect(directory)
    try:
        return conn.execute("SELECT count(*) FROM runway_events").fetchone()[0]
    finally:
        conn.close()


def test_reset_settings_restores_the_defaults_and_keeps_owner_and_history(rig):
    from server import device_config
    server, fleet, cookie = rig
    directory = _seed_flights(server.state_dir, fleet.a1)
    device_config.save_device_config(
        directory, wake_interval_s=1200, redraw_interval_s=3600, led_enabled=False)
    status, headers, _ = _frame_post(server, cookie, fleet.a1, "reset-settings")
    assert status == 303 and headers["Location"] == "/fleet?frame=%s" % fleet.a1
    assert "Settings reset" in _flash_page(server, cookie, headers)
    config = device_config.load_device_config(directory)
    assert config["wake_interval_s"] is None and config["redraw_interval_s"] is None
    assert config["led_enabled"] is True
    assert _device_row(server.state_dir, fleet.a1)["owner_user_id"] == fleet.a_id
    assert _flight_count(directory) == 2
    assert [r["outcome"] for r in fx.audit_rows(
        server.state_dir, "device.reset_settings")] == ["ok"]


def test_delete_history_erases_flights_for_good_and_keeps_the_settings(rig):
    from server import device_config
    server, fleet, cookie = rig
    directory = _seed_flights(server.state_dir, fleet.a1)
    device_config.save_device_config(directory, wake_interval_s=1200)
    before = _identity(server.state_dir, fleet.a1)
    status, headers, _ = _frame_post(server, cookie, fleet.a1, "delete-history")
    assert status == 303 and headers["Location"] == "/fleet?frame=%s" % fleet.a1
    assert "History deleted" in _flash_page(server, cookie, headers)
    assert _flight_count(directory) == 0
    assert device_config.load_device_config(directory)["wake_interval_s"] == 1200
    assert _identity(server.state_dir, fleet.a1) == before
    assert not os.path.exists(os.path.join(server.state_dir, "history-archive"))
    rows = fx.audit_rows(server.state_dir, "device.delete_history")
    assert [r["outcome"] for r in rows] == ["ok"]
    assert "AFR" not in (rows[0]["detail"] or "")


@pytest.mark.parametrize("action", ["reset-settings", "delete-history"])
def test_a_busy_frame_refuses_a_frame_option_without_changes(rig, action):
    server, fleet, cookie = rig
    directory = _seed_flights(server.state_dir, fleet.a1)
    lock = device_scope.poll_lock_for(directory)
    assert lock.acquire(blocking=False)
    try:
        status, headers, _ = _frame_post(server, cookie, fleet.a1, action)
    finally:
        lock.release()
    assert status == 303
    assert "Frame is busy" in _flash_page(server, cookie, headers)
    assert _flight_count(directory) == 2
    assert fx.audit_rows(server.state_dir, "device." + action.replace("-", "_")) == []


@pytest.mark.parametrize("action", ["reset-settings", "delete-history"])
@pytest.mark.parametrize("frame_id", ["d_ffffffff", "p_ffffffff", "..", "x"])
def test_a_frame_option_on_an_unknown_frame_changes_nothing(rig, action, frame_id):
    server, _fleet, cookie = rig
    before = _state_fingerprint(server)
    status, headers, _ = _frame_post(server, cookie, frame_id, action)
    assert status in (303, 404)
    assert _state_fingerprint(server) == before


@pytest.mark.parametrize("action", ["reset-settings", "delete-history"])
def test_the_frame_option_routes_are_admin_only_and_need_the_csrf_token(rig, action):
    server, fleet, cookie = rig
    directory = _seed_flights(server.state_dir, fleet.a1)
    path = "/fleet/frames/%s/%s" % (fleet.a1, action)
    user = fx.user_cookie(server.state_dir, pf.USER_A_EMAIL)
    assert fx.post(server, user, path, {})[0] == 404
    status, headers, _ = http_request(server.url(path), "POST", data=b"")
    assert status in (302, 303) and "/" in headers["Location"]
    status, _headers, _body = http_request(server.url(path), "POST", data=b"", cookie=cookie)
    assert status == 403
    assert _flight_count(directory) == 2


def test_the_frame_option_flashes_are_in_french(rig):
    server, fleet, cookie = rig
    _seed_flights(server.state_dir, fleet.a1)
    _status, headers, _ = _frame_post(server, cookie, fleet.a1, "delete-history")
    text = _archive_refusal_texts(server, cookie, headers, lang="fr")
    assert "Historique supprimé" in text
