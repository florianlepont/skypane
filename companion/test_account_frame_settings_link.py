# SPDX-License-Identifier: AGPL-3.0-only
"""The Account page is the way to a frame's Frame settings page: each frame row
the person owns or co-manages carries one 44px gear button, named for the
frame, to that frame's own settings, while the row itself still opens the
frame's Home. There is no separate Updates group and no version on Account. A
person sees no gear for a frame they cannot reach.
"""
import pytest

import update_settings_support as uss
from companion_markup import parse_html


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    yield built
    built.server.stop()


def _gears(tree):
    return tree.select("li.account-frame a.account-frame__action")


def _frame_dialogs(tree):
    """The dialogs of a page other than the Account page's own "Your name"
    dialog: a frame's dialogs never sit on the Account page."""
    return [d for d in tree.select("dialog") if d.attrs.get("id") not in ("dlg-account-name", "dlg-account-delete")]


def _account(rig, who, lang=None):
    status, _headers, body = rig.get(who, "/account", lang=lang)
    assert status == 200
    return body, parse_html(body)


def test_the_owner_reaches_the_settings_of_their_frame_from_the_gear(rig):
    _body, tree = _account(rig, "owner")
    (gear,) = _gears(tree)
    assert gear.attrs["href"] == rig.path("/frame-settings")
    assert gear.attrs["aria-label"] == "Frame settings: Kitchen"
    status, _headers, _page = rig.get("owner", gear.attrs["href"])
    assert status == 200


def test_the_row_still_opens_the_frames_home_and_the_gear_replaces_the_chevron(rig):
    _body, tree = _account(rig, "owner")
    (row,) = tree.select("li.account-frame")
    assert row.select_one("a.row__main").attrs["href"] == rig.path("/")
    assert not row.select(".row__chevron")
    assert len(row.select("a")) == 2


def test_there_is_no_updates_group_and_no_version_on_account(rig):
    body, tree = _account(rig, "owner")
    assert not [g for g in tree.select("section.group-block")
                if g.attrs.get("aria-labelledby") == "account-updates"]
    assert "update-settings" not in body
    assert uss.OLD not in body


def test_a_co_manager_reaches_the_settings_of_the_shared_frame(rig):
    _body, tree = _account(rig, "co")
    (gear,) = _gears(tree)
    assert gear.attrs["href"] == rig.path("/frame-settings")
    assert not _frame_dialogs(tree)


def test_a_stranger_with_no_frame_sees_no_gear(rig):
    _body, tree = _account(rig, "stranger")
    assert _gears(tree) == []


def test_the_gear_is_named_in_french(rig):
    _body, tree = _account(rig, "owner", lang="fr")
    (gear,) = _gears(tree)
    assert gear.attrs["aria-label"] == "Réglages du cadre : Kitchen"
