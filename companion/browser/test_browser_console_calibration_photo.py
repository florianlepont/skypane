# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser checks of the photo input in the Screen window dialog of a frame's Console
page: an administrator picks a photo of the frame showing the calibration screen, the four
fields hold the proposed counts (editable, labelled an aid to check against the rulers), and
Save stores whatever the fields hold. The photo is read in the browser and goes nowhere: the
tests watch every request the page makes.

The photos are synthetic (`calibration_photo_fixtures`): the repository holds no real photo.
"""
import pytest

import calibration_photo_fixtures as fixtures
from companion.browser.test_browser_console_calibration_helpers import (
    SIDES, TYPE_WINDOW, WIDE, calibration_rig, dialog_id as _dialog_id,
    frame_path as _frame_path, open_dialog as _open_dialog, stored as _stored,
    field_values as _values)
from companion.browser.test_browser_console_helpers import console_page
from server import frame_window

pytestmark = pytest.mark.browser


@pytest.fixture
def rig(app_server_in_process):
    """A fresh server per test: the Console fleet plus one 7.3 inch frame that takes a window."""
    return calibration_rig(app_server_in_process)


PHOTO_MARGINS = (40, 20, 44, 6)
TYPED = {"left": "12", "top": "34", "right": "56", "bottom": "7"}


def _photo_file(photo, name=None):
    suffix = "jpg" if photo.mime == fixtures.JPEG_MIME else "png"
    return {"name": name or "frame." + suffix, "mimeType": photo.mime, "buffer": photo.data}


def _good_photo():
    return fixtures.synthetic_photo(
        PHOTO_MARGINS, scale=0.8, mat="black", jpeg_quality=90, seed=3)


class Wire:
    """Every request the page makes from the moment it is created: method, address, body."""

    def __init__(self, page):
        self.requests = []
        page.on("request", self._record)

    def _record(self, request):
        self.requests.append((request.method, request.url, request.post_data or ""))

    def mark(self):
        return len(self.requests)

    def since(self, mark):
        return self.requests[mark:]


def _photo_input(page, frame_id):
    return page.locator("#%s [data-calibration-photo] input[type=file]" % _dialog_id(frame_id))


def _status(page, frame_id):
    return page.locator("#%s [data-photo-status]" % _dialog_id(frame_id))


def _choose(page, frame_id, file):
    _photo_input(page, frame_id).set_input_files(file)


def _wait_for_status(page, frame_id, text=None):
    status = _status(page, frame_id)
    page.wait_for_function(
        "([selector, text]) => { const e = document.querySelector(selector);"
        " return e && e.textContent.trim() !== '' && (!text || e.textContent.includes(text)); }",
        arg=["#%s [data-photo-status]" % _dialog_id(frame_id), text], timeout=20000)
    return status.inner_text()


def _save(page, frame_id):
    page.locator("#%s button[type=submit]" % _dialog_id(frame_id)).first.click()
    page.wait_for_url("**/fleet?frame=" + frame_id + "*")


def test_a_photo_chosen_in_the_dialog_fills_the_four_fields_and_labels_them_an_aid(
        new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        assert _values(page, wall) == TYPE_WINDOW
        _choose(page, wall, _photo_file(_good_photo()))
        text = _wait_for_status(page, wall)
        assert "check each number against the rulers" in text, text
        assert _values(page, wall) == {
            side: str(count) for side, count in zip(SIDES, PHOTO_MARGINS)}
        for side in SIDES:
            field = page.locator("#%s-%s" % (_dialog_id(wall), side))
            assert field.is_editable()
        assert _stored(rig.server) is None


def test_save_after_a_photo_stores_exactly_the_proposed_counts(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        _open_dialog(page, wall)
        _choose(page, wall, _photo_file(_good_photo()))
        _wait_for_status(page, wall, "rulers")
        _save(page, wall)
        row = page.locator("li[data-frame-window]")
        assert row.get_attribute("data-frame-window") == "calibrated"
    assert _stored(rig.server) == frame_window.Margins(*PHOTO_MARGINS)


def test_the_page_makes_no_request_between_choosing_the_photo_and_saving(new_context, rig):
    wall = rig.seed.wall_id
    with console_page(new_context, rig.server, _frame_path(wall), WIDE) as page:
        wire = Wire(page)
        _open_dialog(page, wall)
        before = wire.mark()
        _choose(page, wall, _photo_file(_good_photo()))
        _wait_for_status(page, wall, "rulers")
        page.wait_for_timeout(300)
        assert wire.since(before) == []
        assert _photo_input(page, wall).input_value() == ""
