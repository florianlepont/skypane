# SPDX-License-Identifier: AGPL-3.0-only
"""The Frame settings page as served: the one place that groups what a person
can change about a frame (its name, who can manage it, its updates, a link to
what it reports, and leaving a shared frame), shaped by the person's role, in
English and French. Home carries none of it.
"""
import re

import pytest

import update_settings_support as uss
from companion.pages import frame_data_page, frame_settings_page
from companion_markup import parse_html
from server import device_dirs, fleet_db, frame_calibration, frame_window, hardware

MAC_PATTERN = re.compile(r"(?i)\b[0-9a-f]{2}(?::[0-9a-f]{2}){5}\b")


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    yield built
    built.server.stop()


def _page(rig, who="owner", lang=None, device_id=None):
    status, _headers, body = rig.get(who, rig.path("/frame-settings", device_id), lang=lang)
    assert status == 200, body[:300]
    return body, parse_html(body)


def _labels(tree):
    return [h.text().strip() for h in tree.select("h2")]


def _row(tree, label):
    rows = [
        r for r in tree.select("li.row")
        if r.select(".row__label") and r.select_one(".row__label").text().strip() == label]
    assert len(rows) == 1, (label, len(rows))
    return rows[0]


def _openers(tree):
    return [a.attrs["href"] for a in tree.select("a[data-modal-open]")]


def _danger(tree, kind):
    """The danger zone section (`remove` or `leave`) as parsed, or None."""
    found = tree.select("section.frame-settings-%s" % kind)
    return found[0] if found else None


def test_the_page_is_headed_frame_settings_with_a_way_back_to_account(rig):
    _body, tree = _page(rig)
    assert [h.text().strip() for h in tree.select("h1")] == ["Frame settings"]
    back = [a for a in tree.select("a.text-link") if a.attrs["href"] == "/account"]
    assert back and "Back to Account" in back[0].text()
    assert "Everything you can change about Kitchen." in " ".join(tree.text().split())


def test_the_owner_groups_name_access_updates_and_what_the_frame_reports(rig):
    _body, tree = _page(rig)
    labels = _labels(tree)
    assert [x for x in labels if x in ("Frame", "Access", "Updates", "Your frame's data")] == [
        "Frame", "Access", "Updates", "Your frame's data"]
    name = _row(tree, "Name")
    assert "Kitchen" in name.text()
    assert name.select_one("a.row__main").attrs["href"].startswith("#dlg-rename-")
    # Access is a group of rows on the page, not a row that opens a dialog.
    group = tree.select_one('section[aria-labelledby="frame-settings-access"]')
    assert group.select_one("h2").text().strip() == "Access"
    assert [n.text() for n in group.select("span.co-manager__email")][0] == "owner@example.test"
    assert not [o for o in _openers(tree) if "access" in o]
    # The dialogs left are Rename and the removal confirmation.
    assert sorted(o.split("-")[1] for o in _openers(tree)) == ["remove", "remove", "rename"]
    data = _row(tree, "What your frame reports")
    assert data.select_one("a.row__main").attrs["href"] == "/frame-data"
    assert not [r for r in tree.select("li.row") if "Leave" in r.text()]


def test_the_frame_data_link_is_here_in_both_languages_and_the_page_is_still_open(rig):
    _body, tree = _page(rig)
    row = _row(tree, "What your frame reports")
    assert row.select_one(".row__label").text().strip() == "What your frame reports"
    assert not row.select(".row__detail") and "What it sends" not in row.text()
    assert row.select_one("a.row__main").attrs["href"] == frame_settings_page.FRAME_DATA_ROUTE
    assert frame_settings_page.FRAME_DATA_ROUTE == frame_data_page.FRAME_DATA_ROUTE
    _body, fr_tree = _page(rig, lang="fr")
    fr_row = _row(fr_tree, "Ce que transmet votre cadre")
    assert not fr_row.select(".row__detail") and "Ce qu’il envoie" not in fr_row.text()
    assert fr_row.select_one("a.row__main").attrs["href"] == "/frame-data"
    assert rig.get("owner", "/frame-data")[0] == 200


def test_a_co_manager_sees_a_plain_name_updates_and_leave_but_no_access(rig):
    _body, tree = _page(rig, "co")
    name = _row(tree, "Name")
    assert "Kitchen" in name.text() and not name.select("a")
    assert not [
        r for r in tree.select("li.row")
        if r.select(".row__label") and r.select_one(".row__label").text() == "Access"]
    assert not [r for r in tree.select("li.row") if "Leave" in r.text()]
    leave = _danger(tree, "leave")
    assert leave.select_one("h2").text() == "Leave this frame"
    assert leave.select_one("a.btn.btn--danger").attrs["href"].startswith("#dlg-leave-")
    assert "data-modal-open" in leave.select_one("a.btn").attrs
    assert "Updates" in _labels(tree)
    assert [d.attrs["id"].split("-")[1] for d in tree.select("dialog")] == ["leave"]


def test_an_administrator_not_in_the_frame_can_rename_and_manage_access_but_not_leave(rig):
    _body, tree = _page(rig, "admin")
    assert [o.split("-")[1] for o in _openers(tree)] == ["rename", "remove"]
    assert tree.select_one('section[aria-labelledby="frame-settings-access"]')
    assert not [r for r in tree.select("li.row") if "Leave" in r.text()]


@pytest.mark.parametrize("who, kind", [("co", "leave"), ("owner", "remove")])
def test_the_danger_zone_closes_the_page_after_every_card(rig, who, kind):
    body, tree = _page(rig, who)
    order = [
        r.select_one(".row__label").text().strip() for r in tree.select("li.row")
        if r.select(".row__label")]
    assert order.index("Name") < order.index("Installed version") < order.index(
        "What your frame reports")
    zone = _danger(tree, kind)
    assert body.index('class="frame-danger') > body.index("What your frame reports")
    assert body.index('class="frame-danger') > body.index("Install automatically")
    assert zone.select_one("p").text() == "It will no longer be linked to your account."
    assert not zone.select("li.row")
    # Not a card: the zone is a sibling of the groups, never inside one.
    assert not [g for g in tree.select("section.group-block") if g.select(".frame-danger")]


def test_an_administrator_who_is_not_the_owner_sees_no_danger_zone(rig):
    _body, tree = _page(rig, "admin")
    assert not tree.select(".frame-danger")


def test_the_french_danger_zone_is_translated(rig):
    _body, tree = _page(rig, "owner", lang="fr")
    zone = _danger(tree, "remove")
    assert zone.select_one("h2").text() == "Retirer ce cadre"
    assert zone.select_one("a.btn").text() == "Retirer ce cadre"
    assert zone.select_one("p").text() == "Il ne sera plus lié à votre compte."
    _body, tree = _page(rig, "co", lang="fr")
    assert _danger(tree, "leave").select_one("h2").text() == "Quitter ce cadre"


def test_with_no_co_manager_the_access_card_has_one_co_managers_row(rig):
    conn = uss.fleet_db.connect(rig.state_dir)
    try:
        conn.execute("DELETE FROM device_co_managers WHERE device_id = ?", (rig.device_id,))
        conn.commit()
    finally:
        conn.close()
    _body, tree = _page(rig)
    group = tree.select_one('section[aria-labelledby="frame-settings-access"]')
    assert len(group.select("li.row")) == 2
    row = _row(group, "Co-managers")
    assert row.select_one(".row__detail").text() == (
        "None yet. An invited person can also manage this frame.")
    assert row.select_one("form").attrs["action"].endswith("/co-managers/add")
    assert row.select_one('button[type="submit"]').text() == "Add"
    _body, fr_tree = _page(rig, lang="fr")
    fr_row = _row(fr_tree, "Cogestionnaires")
    assert "Aucun pour l’instant. Une personne invitée peut aussi gérer ce cadre." in (
        fr_row.text())
    assert fr_row.select_one('button[type="submit"]').text() == "Ajouter"


def test_a_person_without_access_gets_the_unknown_page_answer(rig):
    unknown = rig.get("stranger", "/no-such-page-anywhere")
    status, _headers, body = rig.get("stranger", rig.path("/frame-settings"))
    assert (status, body) == (unknown[0], unknown[2])
    unknown_owner = rig.get("owner", "/no-such-page-anywhere")
    other = rig.get("owner", rig.path("/frame-settings", rig.seed.live_id))
    assert (other[0], other[2]) == (unknown_owner[0], unknown_owner[2])


def test_an_anonymous_visitor_is_sent_to_sign_in(rig):
    import companion_app_server as cas
    status, headers, _body = cas.http_request(rig.server.url(rig.path("/frame-settings")))
    assert status == 303 and headers["Location"].startswith("/login")


@pytest.mark.parametrize("who", ["owner", "co", "admin"])
def test_the_page_carries_no_hardware_address_and_no_other_frame(rig, who):
    body, _tree = _page(rig, who)
    assert not MAC_PATTERN.search(body)
    assert uss.OWNED_MAC not in body and uss.OTHER_MAC not in body
    assert rig.seed.live_id not in body
    assert body.count(rig.device_id) == body.count("/devices/%s/" % rig.device_id)


def test_the_french_page_is_translated(rig):
    _body, tree = _page(rig, lang="fr")
    text = " ".join(tree.text().split())
    for expected in (
            "Réglages du cadre", "Tout ce que vous pouvez modifier pour Kitchen.", "Cadre",
            "Nom", "Accès", "Propriétaire", "Ajouter", "Mises à jour",
            "Les données de votre cadre", "Ce que transmet votre cadre", "Retour au compte"):
        assert expected in text, expected
    assert "Frame settings" not in text and "Owner" not in text
    _body, tree = _page(rig, "co", lang="fr")
    assert "Quitter ce cadre" in " ".join(tree.text().split())


def test_the_name_of_an_unnamed_frame_reads_like_account(rig):
    conn = uss.fleet_db.connect(rig.state_dir)
    try:
        conn.execute("UPDATE devices SET name = id WHERE id = ?", (rig.device_id,))
        conn.commit()
    finally:
        conn.close()
    _body, tree = _page(rig)
    assert "Unnamed frame" in _row(tree, "Name").text()
    assert rig.device_id not in _row(tree, "Name").text()


def test_home_carries_no_way_to_the_settings_or_the_dialogs(rig):
    status, _headers, body = rig.get("owner", rig.path("/"))
    assert status == 200
    assert "frame-settings" not in body
    assert not [
        d for d in parse_html(body).select("dialog")
        if d.attrs["id"].startswith(("dlg-rename-", "dlg-access-", "dlg-leave-", "dlg-remove-frame-"))]


# --- the Screen window row, read-only ---------------------------------------------------------

DEN_MAC = "aa:bb:cc:00:00:31"


def _den(rig, monkeypatch, margins=None):
    """A 7.3 inch frame ("Den", takes a window) owned by the owner and managed by the
    co-manager, calibrated with `margins` when given; its device id."""
    monkeypatch.setenv(hardware.SECOND_ENV_VAR, "1")
    conn = fleet_db.connect(rig.state_dir)
    try:
        den = fleet_db.add_device(
            conn, DEN_MAC, uss.fx.SECRET_HASH, hardware.EVALUATION_KEY, rig.seed.owner_id,
            name="Den", state_path="auto", environ={hardware.SECOND_ENV_VAR: "1"})
        fleet_db.add_co_manager(
            conn, den, fleet_db.get_user_by_email(conn, uss.CO_EMAIL)["id"], None)
        if margins is not None:
            frame_calibration.save_margins(conn, uss.fx.ACTOR, DEN_MAC, margins)
    finally:
        conn.close()
    device_dirs.provision_device_dir(rig.state_dir, den, 800, 480)
    return den


def _controls(node):
    return [c for tag in ("a", "button", "form", "input", "select") for c in node.select(tag)]


def _window_row(tree):
    found = tree.select("li[data-frame-window]")
    return found[0] if found else None


@pytest.mark.parametrize("who", ["co", "owner", "admin"])
def test_a_calibrated_frame_shows_one_read_only_screen_window_row(rig, monkeypatch, who):
    den = _den(rig, monkeypatch, frame_window.Margins(40, 20, 44, 6))
    _body, tree = _page(rig, who, device_id=den)
    row = _window_row(tree)
    assert row.attrs["data-frame-window"] == "calibrated"
    assert row.select_one(".row__label").text().strip() == "Screen window"
    assert row.select_one(".row__detail").text().strip() == "Calibrated for this frame"
    assert not _controls(row)
    assert "row--action" not in row.attrs["class"]
    assert len(tree.select("li[data-frame-window]")) == 1
    order = [
        r.select_one(".row__label").text().strip() for r in tree.select("li.row")
        if r.select(".row__label")]
    assert order.index("Screen window") == order.index("Name") + 1


@pytest.mark.parametrize("who", ["co", "owner"])
def test_an_uncalibrated_frame_says_it_uses_the_window_of_its_type(rig, monkeypatch, who):
    den = _den(rig, monkeypatch)
    _body, tree = _page(rig, who, device_id=den)
    row = _window_row(tree)
    assert row.attrs["data-frame-window"] == "type"
    assert row.select_one(".row__detail").text().strip() == "Uses the window of its frame type"
    assert not _controls(row)


def test_the_screen_window_row_reads_in_french(rig, monkeypatch):
    den = _den(rig, monkeypatch, frame_window.Margins(40, 20, 44, 6))
    _body, tree = _page(rig, "co", lang="fr", device_id=den)
    row = _window_row(tree)
    assert row.select_one(".row__label").text().strip() == "Fenêtre d’affichage"
    assert row.select_one(".row__detail").text().strip() == "Calibrée pour ce cadre"


def test_the_portrait_frame_has_no_screen_window_row(rig):
    for who in ("co", "owner", "admin"):
        body, tree = _page(rig, who)
        assert _window_row(tree) is None and "Screen window" not in body


def test_the_row_adds_no_form_or_route_to_the_page(rig, monkeypatch):
    den = _den(rig, monkeypatch, frame_window.Margins(40, 20, 44, 6))
    _body, with_row = _page(rig, "co", device_id=den)
    _body, without = _page(rig, "co")
    assert ([f.attrs.get("action") for f in with_row.select("form")]
            == [f.attrs.get("action").replace(rig.device_id, den) for f in without.select("form")])
    assert not [a for a in with_row.select("a") if "calibration" in a.attrs.get("href", "")]
