# SPDX-License-Identifier: AGPL-3.0-only
"""Home of a frame that shows photos in a real browser: the empty card keeps
the frame's shape (portrait 13.3 in, landscape 7.3 in), its texts read at
4.5:1 in Light and Dark, nothing scrolls sideways on a phone or a desktop,
nothing moves under reduced motion, and the background refresh swaps the
card in place without bringing any flight markup back."""
import datetime

import pytest

import fleet_console_support as fx
import frame_profile_support
from companion import device_scope
from companion_app_server import InProcessAppServer
from ink_contrast import ink_contrast
from server import device_dirs, fleet_db, hardware, history_db

pytestmark = pytest.mark.browser

SECOND_HARDWARE_ENV = {hardware.SECOND_ENV_VAR: "1"}
WIDE_MAC = "aa:bb:cc:0a:00:02"
CARD = 'section[aria-labelledby="home-flight"]'
WIDTHS = (390, 1440)
SCHEMES = ("light", "dark")
# Width over height of the picture slot, as the flight picture draws it.
ASPECTS = {"tall": 3 / 4, "wide": 5 / 3}
# One 30 s tick of companion/static/freshness.js, plus margin.
_TICK_MS = 31000


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    """A portrait and a landscape frame that show photos, owned by one user."""
    state_dir = str(tmp_path_factory.mktemp("photo-home-browser") / "state")
    server = InProcessAppServer(state_dir)
    server.apply_env(SECOND_HARDWARE_ENV)
    seed = fx.seed_fleet(state_dir)
    (tall_id,) = fx.add_frames(state_dir, 1, seed.owner_id, prefix="Salon")
    conn = fleet_db.connect(state_dir)
    try:
        wide_id = fleet_db.add_device(
            conn, WIDE_MAC, fx.SECRET_HASH, hardware.EVALUATION_KEY, seed.owner_id,
            name="Desk", state_path="auto", environ=SECOND_HARDWARE_ENV)
    finally:
        conn.close()
    frames = {"tall": tall_id, "wide": wide_id}
    for frame_id in frames.values():
        device_dirs.provision_device_dir(state_dir, frame_id, 2, 2)
        frame_profile_support.set_frame_profile(state_dir, frame_id, "photo")
    server.frames = frames
    server.cookie = fx.user_cookie(state_dir, email=fx.OWNER_EMAIL)
    yield server
    server.stop()


def _open(new_context, rig, kind, width, scheme="light", reduced_motion="no-preference",
          clock=False):
    context = new_context(
        viewport={"width": width, "height": 900}, color_scheme=scheme,
        reduced_motion=reduced_motion)
    base = rig.base_url()
    name, value = rig.cookie.split("=", 1)
    context.add_cookies([
        {"name": name, "value": value, "url": base, "httpOnly": True, "sameSite": "Strict"}])
    page = context.new_page()
    if clock:
        page.clock.install()
    page.goto(base + "/devices/%s/" % rig.frames[kind])
    page.wait_for_load_state("networkidle")
    return context, page


@pytest.mark.parametrize("scheme", SCHEMES)
@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("kind", ["tall", "wide"])
def test_the_empty_card_keeps_its_shape_and_reads_clearly(new_context, rig, kind, width, scheme):
    context, page = _open(new_context, rig, kind, width, scheme)
    try:
        slot = page.locator(CARD + " .photo-empty")
        assert slot.count() == 1
        box = slot.bounding_box()
        assert box["width"] > 0
        assert box["width"] / box["height"] == pytest.approx(ASPECTS[kind], rel=0.03)
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth")
        for selector in (".photo-empty__text", ".home-flight__details", ".home-flight__badge"):
            ratio = ink_contrast(page.locator(CARD + " " + selector))
            assert ratio >= 4.5, (selector, round(ratio, 2))
        styles = slot.evaluate(
            "e => { const s = getComputedStyle(e);"
            " return [s.backgroundImage, s.animationName]; }")
        assert styles == ["none", "none"]
    finally:
        context.close()


def test_the_empty_card_does_not_move_under_reduced_motion(new_context, rig):
    context, page = _open(new_context, rig, "tall", 390, reduced_motion="reduce")
    try:
        running = page.evaluate(
            "s => document.querySelector(s).getAnimations({subtree: true})"
            ".filter(a => a.playState === 'running').length", CARD)
        assert running == 0
    finally:
        context.close()


def _record_reading(rig, kind):
    directory = next(
        d.state_dir for d in device_scope.load_devices(rig.state_dir)
        if d.id == rig.frames[kind])
    with history_db.open_db(directory) as conn:
        history_db.record_device_health(
            conn, datetime.datetime.now(datetime.timezone.utc).isoformat(),
            battery_mv=4000, fw_version="1.0.0", boot_reason="wake", rssi="-60")


def test_a_refresh_swaps_the_empty_card_in_place(new_context, rig):
    context, page = _open(new_context, rig, "wide", 1440, clock=True)
    errors = []
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        # A new battery reading changes the page, so the refresh fetches it
        # whole; a mark on the live card makes it differ from the fetched
        # one, so the refresh replaces it and the replacement has no mark.
        _record_reading(rig, "wide")
        page.evaluate("s => document.querySelector(s).dataset.mark = 'old'", CARD)
        with page.expect_response(lambda r: r.url.endswith("/devices/%s/" % rig.frames["wide"])):
            page.clock.run_for(_TICK_MS)
        page.wait_for_function(
            "s => !document.querySelector(s).dataset.mark", arg=CARD, timeout=10000)
        assert page.locator(CARD).count() == 1
        assert page.locator(CARD + " .photo-empty").count() == 1
        assert page.locator(
            ".home-flight__call, .home-ring, .home-pill--place, .home-strip, .home-stats").count() == 0
        assert errors == []
    finally:
        context.close()
