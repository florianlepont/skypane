# SPDX-License-Identifier: AGPL-3.0-only
"""The frame button and popover in the personal space: which frames it lists for a
user and for an administrator, the same-page links, the Add a frame row and
the escaping of names and owner emails. Rendered in-process over a
seeded fleet.
"""
import pytest

from access_matrix_support import (
    ADMIN_EMAIL, OTHER_EMAIL, OWNER_EMAIL, seed_matrix_fleet)
from companion import access, device_scope, frame_menu, prefs
from companion_markup import parse_html
from server import fleet_db, hardware

_SECRET = "d" * 64


@pytest.fixture(autouse=True)
def _reset_scope():
    yield
    device_scope.set_request_scope(None, ())
    prefs.set_request_principal(None)


@pytest.fixture
def fleet(tmp_path):
    (tmp_path / "state").mkdir()
    state_dir = str(tmp_path / "state")
    return state_dir, seed_matrix_fleet(state_dir)


def _add_device(state_dir, owner_id, suffix, name):
    conn = fleet_db.connect(state_dir)
    try:
        return fleet_db.add_device(
            conn, "aa:bb:cc:dd:ee:%02x" % suffix, _SECRET, hardware.LEGACY_KEY,
            owner_id, name=name, state_path="auto")
    finally:
        conn.close()


def _principal(seeded, who):
    ids = {"owner": seeded.owner_id, "other": seeded.other_id, "admin": seeded.admin_id}
    emails = {"owner": OWNER_EMAIL, "other": OTHER_EMAIL, "admin": ADMIN_EMAIL}
    role = "admin" if who == "admin" else "user"
    return access.Principal(access.KIND_USER, ids[who], emails[who], role)


def _enter(state_dir, principal, current_id):
    devices = device_scope.load_devices_for(state_dir, principal)
    current = next(d for d in devices if d.id == current_id)
    prefs.set_request_principal(principal.role, principal.role)
    device_scope.set_request_scope(current, devices, principal.user_id, state_dir)
    return current


def _frame_tiles(root):
    """The frame tiles of the strip, without the Add a frame tile."""
    return [
        a for a in root.select("ul.frame-menu__list a.frame-row")
        if "frame-row--add" not in a.attrs.get("class", "")]


def _rows(html):
    return _frame_tiles(parse_html(html))


def test_one_frame_still_shows_the_button_with_only_the_add_row(fleet):
    state_dir, seeded = fleet
    _enter(state_dir, _principal(seeded, "owner"), seeded.owner_device)
    html = frame_menu.personal_menu_html("display")
    root = parse_html(html)
    assert root.select_one("details.frame-menu > summary.frame-menu__button") is not None
    assert len(_rows(html)) == 1
    assert not root.select("a.frame-row--add") and len(root.select("span.frame-row--soon")) == 1


def test_no_signed_in_person_and_one_frame_renders_nothing(fleet):
    state_dir, seeded = fleet
    principal = _principal(seeded, "owner")
    devices = device_scope.load_devices_for(state_dir, principal)
    device_scope.set_request_scope(devices[0], devices, principal.user_id, state_dir)
    prefs.set_request_principal(None)
    assert frame_menu.personal_menu_html("display") == ""


def test_two_frames_list_both_with_the_current_one_marked(fleet):
    state_dir, seeded = fleet
    second = _add_device(state_dir, seeded.owner_id, 0x11, "Desk")
    _enter(state_dir, _principal(seeded, "owner"), seeded.owner_device)
    rows = _rows(frame_menu.personal_menu_html("display"))
    assert len(rows) == 2
    assert {r.attrs["href"] for r in rows} == {
        "/devices/%s/display" % seeded.owner_device, "/devices/%s/display" % second}
    current = [r for r in rows if r.attrs.get("aria-current") == "true"]
    assert [r.attrs["href"] for r in current] == [
        "/devices/%s/display" % seeded.owner_device]


def test_the_link_keeps_the_page(fleet):
    state_dir, seeded = fleet
    second = _add_device(state_dir, seeded.owner_id, 0x11, "Desk")
    _enter(state_dir, _principal(seeded, "owner"), seeded.owner_device)
    for page, slug in (("flights", "/flights"), ("airlines", "/airlines")):
        hrefs = {r.attrs["href"] for r in _rows(frame_menu.personal_menu_html(page))}
        assert "/devices/%s%s" % (second, slug) in hrefs


def _add_tile(html):
    # Greyed and inert ("Coming soon"): a span, never a link.
    assert not parse_html(html).select("a.frame-row--add")
    found = parse_html(html).select("span.frame-row--add.frame-row--soon")
    return found[0] if found else None


def test_a_user_gets_an_add_tile_to_their_own_page_and_no_fleet_link(fleet):
    state_dir, seeded = fleet
    _add_device(state_dir, seeded.owner_id, 0x11, "Desk")
    _enter(state_dir, _principal(seeded, "owner"), seeded.owner_device)
    html = frame_menu.personal_menu_html("display")
    add = _add_tile(html)
    assert add.attrs["aria-disabled"] == "true" and "Coming soon" in add.text()
    assert "/pair-frame" not in html
    assert "/fleet" not in html and "Add a screen" not in html and "Add a frame" in html
    assert parse_html(html).select("ul.frame-menu__list > li")[-1].select_one(
        "span.frame-row--add") is not None
    assert "/account#account-frames" not in html


def test_an_administrator_gets_the_add_row_in_the_personal_space_and_no_frame_button_in_the_console(fleet):
    state_dir, seeded = fleet
    _add_device(state_dir, seeded.admin_id, 0x12, "Mine")
    _add_device(state_dir, seeded.admin_id, 0x13, "Mine too")
    mine = [d for d in device_scope.load_devices(state_dir) if d.owner_user_id == seeded.admin_id]
    _enter(state_dir, _principal(seeded, "admin"), mine[0].id)
    html = frame_menu.personal_menu_html("display")
    add = _add_tile(html)
    assert add.attrs["aria-disabled"] == "true" and "Add a frame" in add.text()
    assert "All frames" not in html
    assert frame_menu.personal_menu_html("health") == ""
    items = parse_html(html).select("ul.frame-menu__list > li")
    assert items[-1].select_one("span.frame-row--add") is not None


def test_an_administrators_list_is_their_own_frames_plus_the_one_viewed(fleet):
    state_dir, seeded = fleet
    mine_a = _add_device(state_dir, seeded.admin_id, 0x12, "Mine")
    mine_b = _add_device(state_dir, seeded.admin_id, 0x13, "Mine too")
    admin = _principal(seeded, "admin")
    _enter(state_dir, admin, mine_a)
    ids = {r.attrs["href"] for r in _rows(frame_menu.personal_menu_html("display"))}
    assert ids == {"/devices/%s/display" % mine_a, "/devices/%s/display" % mine_b}
    html = _enter_foreign_and_render(state_dir, seeded, admin)
    rows = _rows(html)
    assert len(rows) == 3
    note = parse_html(html).select_one(
        'a[href="/devices/%s/display"] .frame-row__note' % seeded.owner_device)
    assert note.text().strip() == OWNER_EMAIL
    assert "/devices/%s/display" % seeded.other_device not in html


def _enter_foreign_and_render(state_dir, seeded, admin):
    _enter(state_dir, admin, seeded.owner_device)
    return frame_menu.personal_menu_html("display")


def test_an_administrator_viewing_one_frame_sees_it_and_the_add_row(fleet):
    state_dir, seeded = fleet
    _enter(state_dir, _principal(seeded, "admin"), seeded.owner_device)
    html = frame_menu.personal_menu_html("display")
    assert len(_rows(html)) == 1
    assert _add_tile(html).attrs["aria-disabled"] == "true"


def test_a_co_managed_frame_is_marked_shared_with_its_owner(fleet):
    state_dir, seeded = fleet
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.add_co_manager(conn, seeded.other_device, seeded.owner_id, seeded.admin_id)
    finally:
        conn.close()
    _enter(state_dir, _principal(seeded, "owner"), seeded.owner_device)
    html = frame_menu.personal_menu_html("display")
    note = parse_html(html).select_one(
        'a[href="/devices/%s/display"] .frame-row__note' % seeded.other_device)
    assert note is not None and note.text().strip() == "Shared by " + OTHER_EMAIL
    owned = parse_html(html).select(
        'a[href="/devices/%s/display"] .frame-row__note' % seeded.owner_device)
    assert not owned


def test_names_are_escaped(fleet):
    state_dir, seeded = fleet
    _add_device(state_dir, seeded.owner_id, 0x11, '<img src=x onerror="y">')
    _enter(state_dir, _principal(seeded, "owner"), seeded.owner_device)
    html = frame_menu.personal_menu_html("display")
    assert "<img" not in html
    assert "&lt;img" in html


def test_a_global_page_has_no_switcher(fleet):
    state_dir, seeded = fleet
    _add_device(state_dir, seeded.owner_id, 0x11, "Desk")
    _enter(state_dir, _principal(seeded, "owner"), seeded.owner_device)
    assert frame_menu.personal_menu_html("update") == ""


def test_each_tile_is_a_picture_a_name_a_dot_and_a_last_seen_word(fleet):
    state_dir, seeded = fleet
    _add_device(state_dir, seeded.owner_id, 0x11, "Desk")
    _enter(state_dir, _principal(seeded, "owner"), seeded.owner_device)
    for tile in _rows(frame_menu.personal_menu_html("display")):
        assert tile.select_one(".frame-row__pic i") is not None
        assert tile.select_one(".frame-row__name").text().strip()
        assert tile.select_one('.frame-row__dot [role="img"]') is not None
        assert tile.select_one(".frame-row__seen").text().strip() == "Not seen yet"
