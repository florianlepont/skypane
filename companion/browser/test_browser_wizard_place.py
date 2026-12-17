# SPDX-License-Identifier: AGPL-3.0-only
"""Real-browser check of the wizard's "Which planes?" step at 360 and 1280,
light and dark, English and French: around me (address search answered by a
stand-in for the search service, then the slider on the map) and an
airport (the list filter, then a runway button on the map). No request
leaves the machine: the search service and the map pictures are answered
locally."""
import json
import os

import pytest

from co_manager_browser_support import Rig, _no_sideways_scroll, _open
from server import detection, device_config, device_dirs, fleet_db, wizard_state

pytestmark = pytest.mark.browser

VIEWPORTS = ({"width": 360, "height": 640}, {"width": 1280, "height": 800})
NEAR = {"en": "The ones around me", "fr": "Ceux autour de moi"}
AIRPORT = {"en": "The ones at an airport", "fr": "Ceux d’un aéroport"}
CONTINUE = {"en": "Continue", "fr": "Continuer"}
ADDRESS = {"en": "Address", "fr": "Adresse"}
ANSWER = [{"lat": "48.7262", "lon": "2.3652",
           "display_name": "12 Rue des Lilas, Orly, Val-de-Marne, France"}]
PIXEL = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
         b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe"
         b"\x02\xfe\xa7\x35\x81\x84\x00\x00\x00\x00IEND\xaeB`\x82")


@pytest.fixture
def rig(app_server_in_process):
    rig = Rig(app_server_in_process)
    wizard_state.start(_directory(rig))
    wizard_state.mark_chosen(_directory(rig), "frame_name")
    conn = fleet_db.connect(rig.state_dir)
    try:
        fleet_db.set_user_names(conn, rig.seed.owner_id, "Camille", "Martin")
        conn.commit()
    finally:
        conn.close()
    return rig


def _directory(rig):
    return os.path.join(rig.state_dir, device_dirs.DEVICES_DIRNAME, rig.seed.owned_id)


def _offline(page):
    """The search service and the map pictures, answered here."""
    page.context.route("https://nominatim.openstreetmap.org/**", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(ANSWER)))
    page.context.route("https://tile.openstreetmap.org/**", lambda route: route.fulfill(
        status=200, content_type="image/png", body=PIXEL))


@pytest.mark.parametrize("lang", ("en", "fr"))
@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: str(v["width"]))
def test_around_me_with_the_address_search_and_the_slider(
        rig, new_context, viewport, scheme, lang):
    context, page = _open(new_context, rig, "owner", path="/start", lang=lang,
                          viewport=viewport, color_scheme=scheme)
    try:
        _offline(page)
        page.wait_for_url("**/start/place")
        assert _no_sideways_scroll(page)
        page.get_by_role("link", name=NEAR[lang]).click()
        page.wait_for_url("**/start/place/near")
        assert page.locator("form[data-near-manual]").is_hidden()
        page.get_by_label(ADDRESS[lang]).fill("12 rue des Lilas")
        page.locator(".wizard-rows a.wizard-row").first.click()
        page.wait_for_url("**/start/place/radius?*")
        page.wait_for_function("document.documentElement.classList.contains('wizard-map-ready')")
        assert _no_sideways_scroll(page)
        page.locator("[data-radius-input]").fill("15")
        assert page.locator("[data-radius-readout]").inner_text() == "15 km"
        page.get_by_role("button", name=CONTINUE[lang]).click()
        page.wait_for_url("**/start/style")
        cfg = device_config.load_device_config(_directory(rig))
        assert detection.current_selection(cfg) == {"mode": "position", "radius_km": 15}
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS, ids=lambda v: str(v["width"]))
def test_an_airport_with_the_filter_and_a_runway_button(rig, new_context, viewport):
    context, page = _open(new_context, rig, "owner", path="/start/place", lang="fr",
                          viewport=viewport)
    try:
        _offline(page)
        page.get_by_role("link", name=AIRPORT["fr"]).click()
        page.wait_for_url("**/start/place/airport")
        assert page.locator("[data-airport-submit]").is_hidden()
        page.get_by_label("Aéroport").fill("orly")
        rows = page.locator("a.wizard-row:visible")
        assert rows.count() == 1
        rows.first.click()
        page.wait_for_url("**/start/place/runway?airport=LFPO")
        page.wait_for_function("document.documentElement.classList.contains('wizard-map-ready')")
        assert _no_sideways_scroll(page)
        page.locator(".wizard-chip", has_text="02/20").click()
        page.get_by_role("button", name=CONTINUE["fr"]).click()
        page.wait_for_url("**/start/style")
        cfg = device_config.load_device_config(_directory(rig))
        assert detection.current_selection(cfg)["runway"] == "02/20"
    finally:
        context.close()
