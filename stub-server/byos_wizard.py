# SPDX-License-Identifier: AGPL-3.0-only
"""The device server's side of the getting-started wizard: the "continue on
your phone" screen a frame shows from its first check-in on its new network
until its owner finishes the wizard.

- A pending frame prepared for the wizard shows it with a QR code to
  `<companion>/welcome?c=<code>`: its pairing code, issued, stored (salted
  hash only) and rotated exactly like the pairing screen's. The frame's
  claim token never leaves the frame.
- Once claimed, while its wizard is open and its owner has not reached the
  last page, it shows it with a QR code to `<companion>/start`, which signs
  the person in and opens the first unfinished step. From the last page on
  it shows its own picture, and the first one served is recorded: that is
  the wizard's "first image".

The companion's address comes from configuration only
(`server.companion_origin`); without it the screen has no QR code.
"""
import threading

from server import companion_origin, wizard_state
from server.pairing import image as pairing_image

import byos_calibration

CONTINUE_PANEL = "continue.bin"
RESUME_PATH = "/welcome?c="
START_PATH = "/start"
SCREEN_LANG = "fr"

_cache = {}
_cache_lock = threading.Lock()


def resume_text(code):
    """The QR code's text for a pending frame showing `code`, or None."""
    origin = companion_origin.origin()
    return None if origin is None else origin + RESUME_PATH + code.replace("-", "").upper()


def render_pending(profile, code):
    """The pending frame's screen for `code`, packed (the pairing screen's
    render signature)."""
    return pairing_image.render_continue_image(profile, resume_text(code), SCREEN_LANG)


def shows_continue(state_dir):
    return wizard_state.shows_continue(state_dir)


def note_picture(state_dir):
    """The frame is being served its own picture: the wizard's first image
    once its owner reached the last page (nothing for a frame with no open
    wizard)."""
    wizard_state.note_first_image(state_dir)


def claimed_panel(root_state_dir, mac, hardware_type):
    """The claimed frame's screen in its own window, rendered once per
    window and address and kept in memory; None when the frame's profile
    cannot be resolved."""
    profile = byos_calibration.drawn_profile(root_state_dir, mac, hardware_type)
    if profile is None:
        return None
    origin = companion_origin.origin()
    text = None if origin is None else origin + START_PATH
    key = (profile.key, profile.width, profile.height, profile.visible_window, text)
    with _cache_lock:
        panel = _cache.get(key)
        if panel is None:
            panel = pairing_image.render_continue_image(profile, text, SCREEN_LANG)
            if len(_cache) > 16:
                _cache.clear()
            _cache[key] = panel
        return panel
