# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check that the action of a retired frame's page (Re-activate) and of a pending
frame's page (Pair frame) is drawn like the Tools rows under it: from 960px its button ends on
the same edge as theirs, and on a phone the whole row is the action."""
import pytest

import fleet_console_support as fx
from companion import auth
from companion.browser.test_browser_ux_helpers import _login
from server import device_config, device_dirs

pytestmark = pytest.mark.browser

VIEWPORTS = {"phone": {"width": 390, "height": 844}, "desktop": {"width": 1440, "height": 900}}
_EDGES = (
    "() => { const row = document.querySelector('.fleet-other .group > .row.fleet-option--main');"
    " const btn = row.querySelector('.fleet-option__button');"
    " const tool = document.querySelector('#fleet-other-options ~ .group .fleet-option__button,"
    " [aria-labelledby=\"fleet-other-options\"] .fleet-option__button');"
    " const r = row.getBoundingClientRect(), b = btn.getBoundingClientRect();"
    " const t = tool.getBoundingClientRect();"
    " return {row: [r.left, r.right, r.top, r.bottom], button: [b.left, b.right, b.top, b.bottom],"
    "  toolRight: t.right, width: b.width}; }")


def _frame_dir(server, device_id):
    """The directory of one frame of the seeded fleet."""
    return device_dirs.resolve_state_dir(
        server.state_dir, device_dirs.state_path_for(device_id))


@pytest.mark.parametrize("lang", ["en", "fr"])
@pytest.mark.parametrize("viewport", sorted(VIEWPORTS))
@pytest.mark.parametrize("which", ["retired_id", "pending_id"])
def test_other_frame_action_lines_up_with_the_tools(
        app_server_in_process, new_context, which, viewport, lang):
    server = app_server_in_process
    seed = fx.seed_fleet(server.state_dir)
    device_config.save_device_config(_frame_dir(server, seed.live_id), wake_interval_s=600)
    context = new_context(viewport=VIEWPORTS[viewport])
    context.add_cookies([{
        "name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": server.base_url()}])
    page = context.new_page()
    try:
        _login(page, server.base_url())
        page.goto(server.base_url() + "/fleet?frame=" + getattr(seed, which))
        page.locator(".fleet-other .fleet-option--main .fleet-option__button").wait_for(state="visible")
        edges = page.evaluate(_EDGES)
        assert edges["width"] > 0, edges
        if viewport == "phone":
            assert all(abs(x - y) <= 1 for x, y in zip(edges["row"], edges["button"])), edges
        else:
            assert abs(edges["button"][1] - edges["toolRight"]) <= 1, edges
    finally:
        context.close()
