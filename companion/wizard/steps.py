# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's internet steps, in order, and which of them are done.

Each step is done or not from real state only: the claim (the frame is the
person's), the account's names, the choices the owner saved (kept in the
frame's wizard file, `server.wizard_state`), and the first picture the frame
was served after them. Nothing records "the person saw this page". A new
step (a photo mode, say) is one more entry in `STEPS`.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from companion.pages import (
    welcome_email_page, wizard_frame_name_page, wizard_look_page, wizard_name_page,
    wizard_place_page, wizard_ready_page)

START_ROUTE = "/start"
EMAIL_ROUTE = START_ROUTE + "/address"


class State(NamedTuple):
    """What the steps are read from: the owner's (first, last) names, the
    steps whose choice was saved, and whether the frame was served its
    picture after the last choice. `photo`: the frame shows photos, so the
    plane choices (place, style, colour) are not asked and count as done."""
    names: tuple[str, str]
    chosen: frozenset[str]
    first_image: bool = False
    photo: bool = False


class Step(NamedTuple):
    key: str
    route: str
    number: int  # its part of the 9-part step bar
    done: Callable[[State], bool]


# The steps that choose how planes are shown: skipped for a frame that shows
# photos.
PLANE_STEP_KEYS = frozenset({"place", "style", "colour"})


def _plane_choice(key: str) -> Callable[[State], bool]:
    """Done once the owner saved the choice, or at once for a photo frame."""
    return lambda state: state.photo or key in state.chosen


def _named(state: State) -> bool:
    first, last = state.names
    return bool(first.strip()) and bool(last.strip())


STEPS: tuple[Step, ...] = (
    # Done by construction: the wizard only opens for a frame its owner
    # claimed through the email page.
    Step("email", EMAIL_ROUTE, welcome_email_page.STEP, lambda state: True),
    Step("name", wizard_name_page.NAME_ROUTE, wizard_name_page.STEP, _named),
    Step("frame_name", wizard_frame_name_page.FRAME_NAME_ROUTE, wizard_frame_name_page.STEP,
         lambda state: "frame_name" in state.chosen),
    Step("place", wizard_place_page.PLACE_ROUTE, wizard_place_page.STEP,
         _plane_choice("place")),
    Step("style", wizard_look_page.STYLE_ROUTE, wizard_look_page.STYLE_STEP,
         _plane_choice("style")),
    Step("colour", wizard_look_page.COLOUR_ROUTE, wizard_look_page.COLOUR_STEP,
         _plane_choice("colour")),
    # Last: done once the frame was served its own picture; leaving the page
    # earlier with "See my frame" closes the wizard too.
    Step("ready", wizard_ready_page.READY_ROUTE, wizard_ready_page.STEP,
         lambda state: state.first_image),
)
READY_KEY = "ready"


def first_open(state: State) -> Step | None:
    """The first step not done yet, or None when every step is done."""
    for step in STEPS:
        if not step.done(state):
            return step
    return None


def for_path(path: str) -> Step | None:
    """The step whose page (or one of its sub-pages) is at `path`."""
    for step in STEPS:
        if path == step.route or path.startswith(step.route + "/"):
            return step
    return None


def _walked(key: str, photo: bool) -> tuple[list[Step], int]:
    """The steps the person walks through, and the index of `key` in them.
    A photo frame skips the plane steps; `key` itself always stays."""
    walked = [step for step in STEPS
              if not (photo and step.key in PLANE_STEP_KEYS) or step.key == key]
    return walked, [step.key for step in walked].index(key)


def previous_route(key: str, photo: bool = False) -> str | None:
    """The page Back leads to from step `key`; None for the first step."""
    walked, index = _walked(key, photo)
    return walked[index - 1].route if index > 0 else None


def next_route(key: str, photo: bool = False) -> str:
    """Where Continue leads from step `key`: the next step, or the wizard's
    start for the last one (which then sends the person on)."""
    walked, index = _walked(key, photo)
    return walked[index + 1].route if index + 1 < len(walked) else START_ROUTE
