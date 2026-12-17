# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the wizard's style, colour and last pages: the
picture tiles fit a 360px phone and a 1280px desktop in both themes and
languages, a tap on a tile picks it, Continue saves it, and "See my frame"
ends on the frame's Home."""
import os

import pytest

from co_manager_browser_support import Rig, _no_sideways_scroll, _open
from server import device_config, device_dirs, fleet_db, wizard_state

pytestmark = pytest.mark.browser

VIEWPORTS = ({"width": 360, "height": 640}, {"width": 1280, "height": 800})
STYLE = {"en": "Choose a style", "fr": "Choisissez un style"}
COLOUR = {"en": "Choose a colour", "fr": "Choisissez une couleur"}
READY = {"en": "It's ready", "fr": "C’est prêt"}
NOSE = {"en": "Nose and tail", "fr": "Nez et queue"}
GREY = {"en": "Grey", "fr": "Gris"}
CONTINUE = {"en": "Continue", "fr": "Continuer"}
SEE = {"en": "See my frame", "fr": "Voir mon cadre"}


@pytest.fixture
def rig(app_server_in_process):
    rig = Rig(app_server_in_process)
    wizard_state.start(_directory(rig))
    # The place step has its own browser test.
    wizard_state.mark_chosen(_directory(rig), "frame_name")
    wizard_state.mark_chosen(_directory(rig), "place")
    conn = fleet_db.connect(rig.state_dir)
    try:
        fleet_db.set_user_names(conn, rig.seed.owner_id, "Camille", "Martin")
        conn.commit()
    finally:
        conn.close()
    return rig


def _directory(rig):
    return os.path.join(rig.state_dir, device_dirs.DEVICES_DIRNAME, rig.seed.owned_id)


def _loaded(page):
    """Every tile picture loaded (the server draws them on demand)."""
    page.wait_for_function(
        "() => [...document.querySelectorAll('.wizard-tile img')]"
        ".every(i => i.complete && i.naturalWidth > 0)", timeout=30000)


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: str(v["width"]))
def test_style_colour_and_ready_fit_and_save(rig, new_context, viewport, scheme, lang):
    context, page = _open(new_context, rig, "owner", path="/start", lang=lang,
                          viewport=viewport, color_scheme=scheme)
    try:
        page.wait_for_url("**/start/style")
        assert page.locator("h1").inner_text() == STYLE[lang]
        _loaded(page)
        assert _no_sideways_scroll(page)
        tiles = page.locator(".wizard-tile")
        boxes = [tiles.nth(k).bounding_box() for k in range(2)]
        assert abs(boxes[0]["y"] - boxes[1]["y"]) < 1  # two columns
        page.locator(".wizard-tile", has_text=NOSE[lang]).click()
        assert page.locator('input[value="a"]').is_checked()
        page.get_by_role("button", name=CONTINUE[lang]).click()
        page.wait_for_url("**/start/colour")
        assert page.locator("h1").inner_text() == COLOUR[lang]
        _loaded(page)
        assert _no_sideways_scroll(page)
        boxes = [tiles.nth(k).bounding_box() for k in range(3)]
        assert abs(boxes[0]["y"] - boxes[2]["y"]) < 1  # three columns
        page.locator(".wizard-tile", has_text=GREY[lang]).click()
        page.get_by_role("button", name=CONTINUE[lang]).click()
        page.wait_for_url("**/start/ready")
        assert page.locator("h1").inner_text() == READY[lang]
        assert _no_sideways_scroll(page)
        cfg = device_config.load_device_config(_directory(rig))
        assert (cfg["layout"], cfg["theme"]) == ("a", "grey")
        page.get_by_role("button", name=SEE[lang]).click()
        page.wait_for_url("**/devices/%s/" % rig.seed.owned_id)
        assert not wizard_state.is_open(_directory(rig))
    finally:
        context.close()
