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
    return [a.attrs["href"] for a in tree.select("a.row__main") if "data-modal-open" in a.attrs]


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
    assert sorted(o.split("-")[1] for o in _openers(tree)) == ["remove", "rename"]
    data = _row(tree, "What your frame reports")
    assert data.select_one("a.row__main").attrs["href"] == "/frame-data"
    assert not [r for r in tree.select("li.row") if "Leave" in r.text()]


def test_the_frame_data_link_is_here_in_both_languages_and_the_page_is_still_open(rig):
    _body, tree = _page(rig)
    row = _row(tree, "What your frame reports")
    assert "What it sends, how long it is kept, who sees it" in row.text()
    assert row.select_one("a.row__main").attrs["href"] == frame_settings_page.FRAME_DATA_ROUTE
    assert frame_settings_page.FRAME_DATA_ROUTE == frame_data_page.FRAME_DATA_ROUTE
    _body, fr_tree = _page(rig, lang="fr")
    fr_row = _row(fr_tree, "Ce que transmet votre cadre")
    assert "Ce qu’il envoie, combien de temps c’est conservé, qui le voit" in fr_row.text()
    assert fr_row.select_one("a.row__main").attrs["href"] == "/frame-data"
    assert rig.get("owner", "/frame-data")[0] == 200


def test_a_co_manager_sees_a_plain_name_updates_and_leave_but_no_access(rig):
    _body, tree = _page(rig, "co")
    name = _row(tree, "Name")
    assert "Kitchen" in name.text() and not name.select("a")
    assert not [
        r for r in tree.select("li.row")
        if r.select(".row__label") and r.select_one(".row__label").text() == "Access"]
    leave = _row(tree, "Leave this frame")
    assert leave.select_one("a.row__main").attrs["href"].startswith("#dlg-leave-")
    assert "row--danger" in leave.attrs["class"] and not leave.select(".row__chevron")
    assert "Updates" in _labels(tree)
    assert [d.attrs["id"].split("-")[1] for d in tree.select("dialog")] == ["leave"]


def test_an_administrator_not_in_the_frame_can_rename_and_manage_access_but_not_leave(rig):
    _body, tree = _page(rig, "admin")
    assert [o.split("-")[1] for o in _openers(tree)] == ["rename"]
    assert tree.select_one('section[aria-labelledby="frame-settings-access"]')
    assert not [r for r in tree.select("li.row") if "Leave" in r.text()]


def test_the_row_order_is_the_frame_group_then_updates_then_data_then_leave(rig):
    _body, tree = _page(rig, "co")
    order = [
        r.select_one(".row__label").text().strip() for r in tree.select("li.row")
        if r.select(".row__label")]
    assert order.index("Name") < order.index("Installed version") < order.index(
        "What your frame reports") < order.index("Leave this frame")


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
