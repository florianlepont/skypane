# SPDX-License-Identifier: AGPL-3.0-only
"""What the browser tests of the calibration step of the two preparation pages share: a
7.3 inch frame registered through the page's own routes, the Factory reset page driven up
to the step, and the reads of fleet.db that say where the calibration screen and the
window stand. The first fetch of the screen by the frame is stood for by
`frame_calibration.mark_shown` on the same fleet.db, the exact call the device server
makes."""
import functools
import json
import os
import struct
import time
import urllib.parse

import calibration_photo_fixtures as fixtures
import fleet_console_support as fx
import frame_prep_browser_support as fp
from server import fleet_db, fleet_ops, frame_calibration, frame_window, hardware
from server.firmware import frame_set

SECOND = hardware.EVALUATION_KEY
WHOLE = hardware.LEGACY_KEY
TAG = fp.RELEASE_TAG
MAC = fp.CHIP_MAC
STEP = "[data-prepare-step=calibration]"
RESET_PAGE = "/fleet/reset"
# The state route is polled every five seconds by the page, so a wait on it is longer.
WAIT_MS = 20000
SIDES = ("left", "top", "right", "bottom")
M = frame_window.Margins
STORED = M(40, 20, 44, 6)
PHOTO_MARGINS = tuple(STORED)
OLD_HASH = "b" * 64
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")


def with_comment(jpeg, text):
    """The JPEG `jpeg` with a comment segment holding `text` right after its start marker, so a
    request that carried the file, in any form, would carry the text."""
    body = text.encode("ascii")
    return jpeg[:2] + b"\xff\xfe" + struct.pack(">H", len(body) + 2) + body + jpeg[2:]


@functools.cache
def good_photo():
    """A synthetic JPEG of the calibration screen behind a mat hiding PHOTO_MARGINS, which the
    reader reads exactly."""
    return fixtures.synthetic_photo(
        PHOTO_MARGINS, scale=0.8, mat="black", jpeg_quality=90, seed=3).data


def type_window_values(hardware_type=SECOND):
    """The four hidden-pixel counts of a type's own window, as the step's fields show them for a
    frame with no margins of its own."""
    panel = hardware.REGISTRY[hardware_type]
    window = panel.visible_window
    return {
        "left": str(window.x), "top": str(window.y),
        "right": str(panel.width - window.x - window.width),
        "bottom": str(panel.height - window.y - window.height)}


def flash_mb(server):
    """The flash size of the second type's published release, for the simulated chip."""
    return frame_set.manifest(server.state_dir, SECOND, TAG)["chip"]["flash_mb"]


def _in_fleet(server, work):
    conn = fleet_db.connect(server.state_dir)
    try:
        return work(conn)
    finally:
        conn.close()


def mode(server, mac=MAC):
    return _in_fleet(server, lambda conn: frame_calibration.calibration_mode(
        conn, mac, int(time.time())))


def wait_mode(rig, state, timeout=WAIT_MS):
    """Wait until fleet.db records the calibration screen in `state`. The page's own
    requests are only served while the browser driver is being used, so the wait goes
    through it and not through sleeping."""
    waited = 0
    while mode(rig.server).state != state:
        assert waited < timeout, "the screen never became %s (it is %s)" % (
            state, mode(rig.server).state)
        rig.page.wait_for_timeout(50)
        waited += 50


def shown(server, mac=MAC):
    assert _in_fleet(server, lambda conn: frame_calibration.mark_shown(
        conn, mac, int(time.time())))


def stored(server, mac=MAC):
    return _in_fleet(server, lambda conn: frame_calibration.margins_for(conn, mac))


def audit(server):
    return fx.audit_rows(server.state_dir, frame_calibration.ACTION_CALIBRATION)


def state(page):
    return page.locator(STEP).get_attribute("data-calibration-state")


def wait_calibration(page, *states, timeout=WAIT_MS):
    page.wait_for_function(
        "(wanted) => wanted.includes(document.querySelector('%s')"
        ".dataset.calibrationState)" % STEP, arg=list(states), timeout=timeout)


def field_values(page):
    return {side: page.locator("#prepare-calibration-" + side).input_value() for side in SIDES}


def fill(page, values):
    for side, value in values.items():
        page.fill("#prepare-calibration-" + side, str(value))


def to_calibration(page):
    """Leave the self-test with Skip, which a frame that prints nothing allows."""
    page.click("#prepare-selftest-skip")


def register_paired(server, mac=MAC, hardware_type=SECOND, margins=None):
    """A frame the console prepared and its owner paired (a registered device with a label),
    with `margins` stored for it as data, without an audit line. Returns the label id."""
    state_dir = server.state_dir
    conn = fleet_db.connect(state_dir)
    try:
        done = fleet_ops.prepare_commit(
            conn, state_dir, mac, hardware_type, TAG, OLD_HASH, ACTOR, profile="plane")
    finally:
        conn.close()
    directory = fleet_ops.pairing_dir(state_dir, done.pending_id)
    os.makedirs(directory)
    with open(os.path.join(directory, "state.json"), "w", encoding="utf-8") as handle:
        handle.write("{}")
    owner = _in_fleet(server, lambda conn: conn.execute(
        "SELECT id FROM users WHERE email = ?", (fx.OWNER_EMAIL,)).fetchone()[0])
    fx.issue_code(state_dir, done.pending_id)
    conn = fleet_db.connect(state_dir)
    try:
        fleet_ops.claim_pairing_code(conn, state_dir, fx.FAKE_CODE, owner, ACTOR)
        if margins is not None:
            fleet_db.meta_set(
                conn, frame_calibration.WINDOW_META_PREFIX + mac, frame_window.dump_margins(margins))
    finally:
        conn.close()
    return done.label_id


def reset_to_calibration(rig, mac=MAC, hardware_type=SECOND):
    """Factory reset the registered frame `mac` on the Reset page (with the link's fragment,
    as the frame page's own link opens it) and leave the self-test, so the page waits at the
    calibration step. Returns the rig's page."""
    page = rig.page
    fragment = "#" + urllib.parse.urlencode(
        {"type": hardware_type, "release": TAG, "address": mac})
    page.goto(rig.server.url(RESET_PAGE + fragment))
    fp.wait_registered(page, "idle")
    fp.press_continue(page)
    assert fp.choose_port(rig, "ready") == "ready"
    page.fill("#prepare-confirm", mac)
    page.click("#prepare-go")
    assert fp.wait_registered(page, "done", "failed") == "done"
    to_calibration(page)
    return page


def result(page):
    return json.loads(page.evaluate(
        "() => document.getElementById('prepare').dataset.calibrationResult"))
