# SPDX-License-Identifier: AGPL-3.0-only
"""The Console download menus in a browser: the Fleet list header's ⋮ and the Feedback list
header's ⋮ open on a click, their one item is on top of everything around it (not covered by the
list below), and following it downloads the CSV file."""

import pytest

from companion.browser.test_browser_console_helpers import console_page
from console_sweep_support import sweep_rig

pytestmark = pytest.mark.browser

VIEWPORTS = (pytest.param({"width": 390, "height": 844}, id="390"),
             pytest.param({"width": 1280, "height": 900}, id="1280"))
MENUS = (
    pytest.param("/fleet", ".fleet-list__title details.export-menu",
                 "/fleet/export/health.csv", "skypane-health-", id="health"),
    pytest.param("/console/feedback", ".page-header details.export-menu",
                 "/console/export/feedback.csv", "skypane-feedback-", id="feedback"),
)

_ON_TOP_JS = """(el) => {
  const box = el.getBoundingClientRect();
  const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
  return hit === el || el.contains(hit);
}"""


@pytest.fixture(scope="module")
def rig(module_app_server_factory, tmp_path_factory):
    return sweep_rig(module_app_server_factory, tmp_path_factory)


@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("path,menu,href,prefix", MENUS)
def test_the_download_menu_opens_on_top_and_downloads_the_file(
        new_context, rig, viewport, path, menu, href, prefix):
    with console_page(new_context, rig.server, path, viewport, accept_downloads=True) as page:
        details = page.locator(menu)
        toggle = details.locator("summary")
        assert toggle.bounding_box()["width"] >= 30
        toggle.click()
        item = details.locator(".row-menu__item")
        assert item.is_visible()
        assert item.get_attribute("href") == href
        assert item.evaluate(_ON_TOP_JS)
        with page.expect_download() as download:
            item.click()
        name = download.value.suggested_filename
        assert name.startswith(prefix) and name.endswith(".csv")
