# SPDX-License-Identifier: AGPL-3.0-only
"""The seeded Console every closing sweep opens: the fleet, a published release (so Prepare a
frame shows its steps), one prepared frame (so its label page exists) and the release pages'
rollout and three tester messages, with every swept route and the path that names each seeded
page. Shared by the desktop
sweep and the phone sweep so a page joins both by being added to `SWEPT_CONSOLE_ROUTES`."""
import json
import time

import console_release_support as crs
import fleet_console_support as fx
import frame_prep_browser_support as fp
import skypane_frame_set as built
from companion import oidc
from companion.browser.test_browser_console_helpers import SWEPT_CONSOLE_ROUTES, ConsoleRig
from companion.browser.test_browser_ux_helpers import seed_state_dir
from companion.console import prepare as console_prepare
from server import device_config, device_dirs, feedback, fleet_db, fleet_ops

ORIGIN = "https://frames.example.test"

# Pages that need the seeded fleet to name them, by the word that stands for each.
SEEDED_ROUTES = (
    "frame", "pending", "retired", "battery", "label", "versions", "feedback",
    "feedback_message")

# The tester who sent the seeded feedback, and the message whose markup must show as text.
FEEDBACK_SENDER = ("Claire", "Dubois")
MARKUP_MESSAGE = "<b>hi</b>\nThe picture froze this morning."
_FEEDBACK_STATE = {
    "battery_percent": 42, "crashes_24h": 1, "failed_wakes_24h": 2,
    "firmware_version": "1.4.0", "update_failed": False}


def seed_feedback(state_dir, seed):
    """Three tester messages, newest first: an unread one on the owned frame (its text holds
    markup), an unread one from the administrator on the live frame and a done one on the owned
    frame. The owner is named; the administrator is not. Returns their ids, newest first."""
    now = int(time.time())
    state = json.dumps(dict(_FEEDBACK_STATE, last_checkin_at=now - 720), sort_keys=True)
    rows = (
        (seed.owner_id, seed.owned_id, "Kitchen", MARKUP_MESSAGE, feedback.UNREAD, 120),
        (seed.admin_id, seed.live_id, "Orly frame", "Lovely on the wall.", feedback.UNREAD, 7200),
        (seed.owner_id, seed.owned_id, "Kitchen", "Battery seems fine.", feedback.DONE, 90000),
    )
    conn = fleet_db.connect(state_dir)
    try:
        fleet_db.set_user_names(conn, seed.owner_id, *FEEDBACK_SENDER)
        ids = []
        with fleet_db.transaction(conn):
            for user_id, device_id, name, message, status, ago in rows:
                ids.append(int(conn.execute(
                    "INSERT INTO feedback (user_id, device_id, frame_name, message, state_json,"
                    " status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (user_id, device_id, name, message, state, status, now - ago)).lastrowid))
        return ids
    finally:
        conn.close()
SWEEP_ROUTES = SWEPT_CONSOLE_ROUTES + SEEDED_ROUTES


def sweep_rig(module_app_server_factory, tmp_path_factory):
    """The Console fleet, a published release (so Prepare a frame shows its steps), one prepared
    frame (so its label page exists) and the release pages' rollout."""
    scratch = tmp_path_factory.mktemp("console-sweep-release")
    seeds, prepared, feedback_ids = [], [], []

    def seed(state_dir):
        fleet = fx.seed_fleet(state_dir)
        seeds.append(fleet)
        live_dir = device_dirs.resolve_state_dir(
            state_dir, device_dirs.state_path_for(fleet.live_id))
        seed_state_dir(state_dir, frame=live_dir)
        # The live frame sits on a debugging period, so its page also draws the Debug mode row
        # and the warning field that the sweep checks for size, flatness, touch and French fit.
        device_config.save_device_config(
            live_dir, wake_interval_s=60, redraw_interval_s=120,
            redraw_debug_until_s=time.time() + 24 * 3600)
        built.publish_with_frame_set(state_dir, fp.RELEASE_TAG, fp.LIVE_TYPE, scratch / "scratch")
        crs.seed_release_pages(state_dir)
        feedback_ids.extend(seed_feedback(state_dir, fleet))
        conn = fleet_db.connect(state_dir)
        try:
            prepared.append(fleet_ops.prepare_commit(
                conn, state_dir, "02:00:00:00:00:01", fp.LIVE_TYPE, "fw-v1.2.2", "ab" * 32,
                fx.ACTOR, environ={oidc.ENV_PUBLIC_URL: ORIGIN}, profile="plane").label_id)
        finally:
            conn.close()

    server = module_app_server_factory(
        seed=seed, fake_providers=True,
        env_overrides=dict(
            crs.SECOND_HARDWARE_ENV, **{oidc.ENV_PUBLIC_URL: ORIGIN,
                                        console_prepare.DEVICE_BASE_URL_ENV: fp.API_BASE}))
    started = ConsoleRig(server, seeds[0])
    started.label_id = prepared[0]
    started.feedback_id = feedback_ids[0]
    return started


def sweep_path(rig, route):
    seed = rig.seed
    return {
        "frame": "/fleet?frame=%s" % seed.live_id,
        "pending": "/fleet?frame=%s" % seed.pending_id,
        "retired": "/fleet?frame=%s" % seed.retired_id,
        "battery": "/fleet?frame=%s&view=battery" % seed.live_id,
        "versions": "/fleet?frame=%s&view=versions" % seed.live_id,
        "label": "/fleet/prepare/label/%s" % rig.label_id,
        "feedback": "/console/feedback",
        "feedback_message": "/console/feedback/%d" % rig.feedback_id,
    }.get(route, route)
