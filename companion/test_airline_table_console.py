# SPDX-License-Identifier: AGPL-3.0-only
"""The Editor's Console-only leading thumbnail: every airline row of `/airlines/manage` carries
one hidden, marked span right after its expand control, holding the default type's picture or
the dashed empty frame; type rows get no such element and keep their inherited picture."""
import re

import pytest

import fleet_console_support as fx
from companion.browser.test_browser_airline_helpers import seed_airline_editor

NAMEBOX = re.compile(r'<div class="airlines-namebox">(.*?)</div></th>', re.S)
LEAD = re.compile(r'<span class="airlines-thumb--lead" data-console-only hidden>'
                  r'(.*?)</span>(?=<span class="airlines-name)', re.S)
ROW = re.compile(r'<tr class="airlines-row">.*?</tr>', re.S)
SUBROW = re.compile(r'<tr class="airlines-subrow">.*?</tr>(?=<tr class="airlines-subrow"|</tbody>)', re.S)


@pytest.fixture
def editor(app_server_in_process):
    server = app_server_in_process
    seed_airline_editor(server.state_dir)
    fx.seed_fleet(server.state_dir)
    status, _headers, body = fx.get(
        server, fx.admin_cookie(server.state_dir), "/airlines/manage?types=all")
    assert status == 200
    return body.decode() if isinstance(body, bytes) else body


def _rows(editor):
    return ROW.findall(editor)


def test_every_airline_row_has_exactly_one_hidden_lead_thumbnail_after_the_expand_control(editor):
    rows = _rows(editor)
    assert len(rows) > 5
    for row in rows:
        namebox = NAMEBOX.search(row).group(1)
        assert namebox.count("airlines-thumb--lead") == 1, namebox
        assert namebox.count("data-console-only hidden") == 1, namebox
        expand_end = max(namebox.find("</details>"), namebox.find('airlines-expand--none'))
        assert 0 <= expand_end < namebox.find("airlines-thumb--lead"), namebox
        assert LEAD.search(namebox), namebox


def test_the_lead_thumbnail_is_the_default_types_picture(editor):
    for row in _rows(editor):
        name = re.search(r'<span class="airlines-name[^>]*>([^<]*)</span>', row).group(1)
        if name == "Transavia France":
            lead = LEAD.search(NAMEBOX.search(row).group(1)).group(1)
            assert 'class="airlines-thumb__image"' in lead
            assert "airline-card__placeholder" not in lead
            return
    raise AssertionError("Transavia France has no row")


def test_an_airline_without_any_picture_gets_the_dashed_frame(tmp_path):
    from companion.pages import airline_table, airlines_page
    row = {"default_key": "", "key": "no-such-airline", "state_dir": str(tmp_path)}
    lead = airline_table._lead_thumb_html(airlines_page, row)
    assert 'class="airlines-thumb--lead" data-console-only hidden' in lead
    assert 'class="airline-card__placeholder" aria-hidden="true"' in lead
    assert "<img" not in lead


def test_the_lead_picture_is_decorative_and_has_no_text_of_its_own(editor):
    for row in _rows(editor):
        lead = LEAD.search(NAMEBOX.search(row).group(1)).group(1)
        assert 'alt=""' in lead or "airline-card__placeholder" in lead
        assert re.sub(r"<[^>]+>", "", lead).strip() == ""


def test_type_rows_get_no_lead_thumbnail_and_keep_their_inherited_picture(editor):
    subrows = SUBROW.findall(editor)
    assert subrows
    assert all("airlines-thumb--lead" not in sub for sub in subrows)
    without_own = [sub for sub in subrows if "airlines-thumb--inherited" in sub]
    assert without_own
    assert all('class="airlines-thumb__image"' in sub for sub in without_own)


def test_the_page_has_no_other_lead_thumbnail_than_the_airline_rows(editor):
    assert editor.count("airlines-thumb--lead") == len(_rows(editor))
