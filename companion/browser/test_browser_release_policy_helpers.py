# SPDX-License-Identifier: AGPL-3.0-only
"""Holds no tests (`__test__ = False`); it is imported by the browser checks of the fleet Versions
page: the seeded rollout of the simulated hardware type, the page's viewports and 44px floor, and
a signed-in page opened on the route."""
import json

import release_policy_support as rps
from skypane_two_device_fleet import sim_hardware_env

from companion import auth
from companion.browser.test_browser_ux_helpers import VIEWPORT_DESKTOP, VIEWPORT_MIN_SUPPORTED
from server import atomic_io, hardware
from server.firmware import registry as firmware_registry

__test__ = False

SIM = hardware.SIM_CLONE_KEY
OLD = "fw-v1.1.0"
NEW = "fw-v1.2.0"
PAUSED = "fw-v1.3.0"
ROUTE = "/console/versions"
HIT_FLOOR = 44
VIEWPORTS = (
    ("360", VIEWPORT_MIN_SUPPORTED),
    ("1280", VIEWPORT_DESKTOP),
)


def seed_rollout(fleet):
    """The simulated type with a promoted release, a paused release and one frame
    (sim-1) that used its three attempts on the promoted release; sim-2 is waiting."""
    root = fleet.live.state_dir
    with sim_hardware_env():
        for version in (OLD, NEW, PAUSED):
            rps.publish(root, version, notes=["note of %s" % version], hardware_type=SIM)
        assert firmware_registry.set_recommended(
            root, NEW, now=rps.NOW, hardware_type=SIM, summary_en="note", summary_fr="note",
        ) == "recommended"
        assert firmware_registry.pause_release(
            root, PAUSED, now=rps.NOW, hardware_type=SIM) == "paused"
        devices = {
            mac: {"fw_version": OLD, "reported_at": rps.NOW, "events": [], "hardware_type": SIM}
            for mac in (fleet.dev_a.mac, fleet.dev_b.mac)}
        atomic_io.atomic_write(
            firmware_registry.device_report_path(root),
            json.dumps({"schema": 1, "next_seq": 40, "devices": devices}))
        path = firmware_registry.registry_path(root, SIM)
        with open(path) as fh:
            document = json.load(fh)
        document["policy"]["devices"].setdefault(NEW, {})[fleet.dev_a.mac] = {
            "attempts": 3, "last_token": "fail-hash", "last_at": rps.NOW, "installed_at": None}
        atomic_io.atomic_write(path, json.dumps(document))


def open_page(new_context, app, viewport, lang="en", route=ROUTE):
    from companion_app_server import session_cookie_for_state_dir
    context = new_context(viewport=viewport)
    base = app.server.base_url()
    name, value = session_cookie_for_state_dir(app.server.state_dir).split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"},
        {"name": auth.UI_LANG_COOKIE_NAME, "value": lang, "url": base}])
    page = context.new_page()
    page.goto(base + route)
    page.locator(".release-policy").first.wait_for(state="visible")
    return context, page
