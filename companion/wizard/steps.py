# SPDX-License-Identifier: AGPL-3.0-only
"""The wizard's internet steps, in order, and which of them are done.

Each step is done or not from real state only: the claim (the frame is the
person's), the account's names, later the frame's saved settings. Nothing
records "the person saw this page". A new step (a photo mode, say) is one
more entry in `STEPS`.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from companion.pages import welcome_email_page, wizard_name_page

START_ROUTE = "/start"
EMAIL_ROUTE = START_ROUTE + "/address"


class State(NamedTuple):
    """What the steps are read from: the owner's (first, last) names and the
    config keys the frame's settings file holds."""
    names: tuple[str, str]
    chosen: frozenset[str]


class Step(NamedTuple):
    key: str
    route: str
    number: int  # its part of the 8-part step bar
    done: Callable[[State], bool]


def _named(state: State) -> bool:
    first, last = state.names
    return bool(first.strip()) and bool(last.strip())


STEPS: tuple[Step, ...] = (
    # Done by construction: the wizard only opens for a frame its owner
    # claimed through the email page.
    Step("email", EMAIL_ROUTE, welcome_email_page.STEP, lambda state: True),
    Step("name", wizard_name_page.NAME_ROUTE, wizard_name_page.STEP, _named),
)


def first_open(state: State) -> Step | None:
    """The first step not done yet, or None when every step is done."""
    for step in STEPS:
        if not step.done(state):
            return step
    return None


def previous_route(key: str) -> str | None:
    """The page Back leads to from step `key`; None for the first step."""
    keys = [step.key for step in STEPS]
    index = keys.index(key)
    return STEPS[index - 1].route if index > 0 else None


def next_route(key: str) -> str:
    """Where Continue leads from step `key`: the next step, or the wizard's
    start for the last one (which then sends the person on)."""
    keys = [step.key for step in STEPS]
    index = keys.index(key)
    return STEPS[index + 1].route if index + 1 < len(STEPS) else START_ROUTE
