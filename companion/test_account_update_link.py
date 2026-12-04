# SPDX-License-Identifier: AGPL-3.0-only
"""The Account page is the way to a frame's Update page: one row per frame the
person owns or co-manages, labelled with the frame's name, showing the version
it runs, and linking to that frame's own Update page. A person sees no row for
a frame they cannot reach.
"""
import pytest

import update_settings_support as uss
from companion_markup import parse_html


@pytest.fixture
def rig(tmp_path):
    built = uss.build(tmp_path)
    yield built
    built.server.stop()


def _update_group(tree):
    groups = [g for g in tree.select("section.group-block") if g.attrs.get("aria-labelledby") == "account-updates"]
    return groups[0] if groups else None


def _links(tree):
    return [a.attrs["href"] for a in tree.select("a.row__main") if "update-settings" in a.attrs.get("href", "")]


def _account(rig, who, lang=None):
    status, _headers, body = rig.get(who, "/account", lang=lang)
    assert status == 200
    return body, parse_html(body)


def test_the_owner_reaches_the_update_page_of_their_frame_from_account(rig):
    _body, tree = _account(rig, "owner")
    assert _links(tree) == [rig.path("/update-settings")]
    group = _update_group(tree)
    assert group is not None
    assert "Kitchen" in group.text() and uss.OLD in group.text()
    status, _headers, _page = rig.get("owner", _links(tree)[0])
    assert status == 200


def test_the_row_is_a_standard_row_with_a_chevron(rig):
    _body, tree = _account(rig, "owner")
    group = _update_group(tree)
    assert len(group.select("li.row")) == 1
    assert group.select("a.row__main") and group.select(".row__chevron")


def test_a_co_manager_reaches_the_page_of_the_shared_frame(rig):
    _body, tree = _account(rig, "co")
    assert _links(tree) == [rig.path("/update-settings")]


def test_a_stranger_with_no_frame_sees_no_update_row(rig):
    _body, tree = _account(rig, "stranger")
    assert _links(tree) == []
    assert _update_group(tree) is None


def test_the_row_does_not_show_another_frames_version(rig):
    rig.write_report({uss.OWNED_MAC: (uss.OLD, []), uss.OTHER_MAC: ("fw-v7.7.7", [])})
    body, _tree = _account(rig, "owner")
    assert "fw-v7.7.7" not in body


def test_the_row_is_translated(rig):
    _body, tree = _account(rig, "owner", lang="fr")
    group = _update_group(tree)
    assert group is not None
    assert "Mises à jour" in group.text()
