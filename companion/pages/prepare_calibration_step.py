# SPDX-License-Identifier: AGPL-3.0-only
"""The calibration step of the guided preparation: markup and wording only.

The step comes after the self-test and asks for the calibration screen of the frame that
was just prepared: rulers drawn on the frame show how many pixels its mat hides on each
side, the administrator types the four counts, and Save the window stores them. Skip keeps
the window of the frame's type. It is built through `prepare_page.step_html`, so the step
bar numbers it by its place in `STEPS`; no number appears in this module or its strings.

The step is inert until a script (`static/frame-prep/calibration-step.js`) gives it a
state: it has no state attribute before, every button but none is hidden, and every value
the script shows is written with `textContent`. The four fields come from the builder
the frame page's dialog uses, under their own id prefix, so the same wording and limits
serve both. The markup names the frame nowhere: the script knows only the frame's label
id and the routes answer by it.
"""
from companion import i18n
from companion.pages import frame_calibration, prepare_page
from companion.ui import components as ui_components
from companion.ui.base import escape_html as _esc
from companion.ui.base import escaped_message as _t

# The prefix of every id of the step, and the id prefix the four fields are built under
# (their ids are `<prefix>-left`, `-top`, `-right` and `-bottom`).
PREFIX = "prepare-calibration"
FIELDS_ID = PREFIX + "-fields"
STATUS_ID = PREFIX + "-status"
LATER_ID = PREFIX + "-later"
NOTICE_ID = PREFIX + "-notice"
SAVE_ID = PREFIX + "-save"
SKIP_ID = PREFIX + "-skip"
AGAIN_ID = PREFIX + "-again"
SUMMARY_ID = PREFIX + "-summary"
# The attribute a script sets on the step to say where the calibration stands: waiting,
# requested, showing, ended, saved, skipped or not_needed.
STATE_ATTRIBUTE = "data-calibration-state"
STATES = ("waiting", "requested", "showing", "ended", "saved", "skipped", "not_needed")
# What each refused field or the window as a whole is told by: one paragraph per key.
REFUSAL_KEYS = frame_calibration.SIDES + (frame_calibration.WINDOW_KEY,)

HELP = i18n.msg(
    "prepare_calibration.help",
    "Shows rulers on the frame to read how many pixels its mat hides on each side, then "
    "saves them for this frame.")
_LATER = i18n.msg(
    "prepare_calibration.later",
    "You can skip and calibrate this frame later from its page in the Console.")
_SAVE = i18n.msg("prepare_calibration.save", "Save the window")
_SKIP = i18n.msg("prepare_calibration.skip", "Skip")
_RUN_AGAIN = i18n.msg("prepare_calibration.run_again", "Run again")

# The wording the script writes, by key. `%d` stands for one of the four saved counts.
SCRIPT_TEXTS = {
    "calibration_waiting": i18n.msg(
        "prepare_calibration.waiting",
        "Waiting for the frame's first contact. It shows the calibration screen as soon "
        "as it connects."),
    "calibration_requested": i18n.msg(
        "prepare_calibration.requested",
        "The frame has connected: it shows the calibration screen at its next wake, "
        "within a minute."),
    "calibration_showing": i18n.msg(
        "prepare_calibration.showing",
        "The calibration screen is on the frame. On each side, type the number of the "
        "first tick you can see in full."),
    "calibration_ended": i18n.msg(
        "prepare_calibration.ended",
        "The calibration screen has ended. Run again to show it once more."),
    "calibration_later": _LATER,
    "calibration_saved": i18n.msg(
        "prepare_calibration.saved",
        "Calibrated: left %d, top %d, right %d, bottom %d"),
    "calibration_skipped": i18n.msg(
        "prepare_calibration.skipped", "Not calibrated: uses the window of its type"),
    "calibration_not_needed": i18n.msg(
        "prepare_calibration.not_needed",
        "Not needed: this frame type draws on the whole screen"),
    "calibration_unavailable": i18n.msg(
        "prepare_calibration.unavailable",
        "The calibration could not be reached. Skip, or try again."),
    "calibration_unknown_frame": i18n.msg(
        "prepare_calibration.unknown_frame",
        "This frame could not be found any more. Skip this step."),
    "calibration_throttled": i18n.msg(
        "prepare_calibration.throttled",
        "Too many refused attempts. Wait a little, then try again, or skip."),
    # The frame holds itself off its screens: the same sentences as the frame page.
    "calibration_held_off": i18n.msg(
        "frame_calibration.refused_off",
        "The frame is switched off: switch it on to show the calibration screen."),
    "calibration_held_quiet": i18n.msg(
        "frame_calibration.refused_quiet",
        "The frame is in quiet hours: try again after them."),
    "calibration_held_battery": i18n.msg(
        "frame_calibration.refused_battery",
        "The frame's battery is empty: charge it first."),
    # The refusals of the four counts: the frame page's own sentences and side names.
    "calibration_refusal_range": frame_calibration.REFUSAL_RANGE,
    "calibration_refusal_too_small": frame_calibration.REFUSAL_TOO_SMALL,
    "calibration_refusal_outside": frame_calibration.REFUSAL_OUTSIDE,
    **{"calibration_" + side: frame_calibration.SIDE_LABELS[side]
       for side in frame_calibration.SIDES},
}


def noscript_item():
    """The (title, help) pair the page's noscript listing shows for this step."""
    return prepare_page.step_title(prepare_page.STEP_CALIBRATION), HELP


def _refusals_html():
    """One empty alert paragraph per refusable field and one for the window as a whole;
    the script fills and shows the ones a save was refused for."""
    return "".join(
        '<p class="field-error" id="%s-%s-error" role="alert" hidden></p>' % (PREFIX, key)
        for key in REFUSAL_KEYS)


def _buttons_html():
    """The step's three buttons, all hidden: the script shows the ones a state needs."""
    def button(label, variant, ident):
        return ui_components.button_html(
            i18n.t(label), variant, attrs=' id="%s" hidden' % ident)
    return '<div class="prepare-actions">%s</div>' % "".join((
        button(_SAVE, "primary", SAVE_ID),
        button(_RUN_AGAIN, "secondary", AGAIN_ID),
        button(_SKIP, "secondary", SKIP_ID)))


def _schematic_html():
    """A decorative picture of the frame: the visible window dashed inside the screen and the
    four sides named at its edges. It carries no number and is hidden from assistive
    technology; the labelled fields below say everything it shows."""
    tags = "".join(
        '<span class="calibration-schematic__tag calibration-schematic__tag--%s">%s</span>' % (
            side, _t(frame_calibration.SIDE_LABELS[side])) for side in frame_calibration.SIDES)
    return (
        '<div class="calibration-schematic" aria-hidden="true">'
        '<div class="calibration-schematic__screen"><span class="calibration-schematic__window">'
        '</span>%s</div></div>' % tags)


def calibration_step_html():
    """The calibration step: what it does in one sentence, the status line, the sentence
    that says Skip is always possible, the four number fields, the photo block that
    can fill them (hidden until the script attaches it), the places of the refusals
    and the buttons. It starts hidden from the step bar (`later`) and carries
    no state until the script gives it one; the collapsed line it leaves is written by
    the script."""
    body = (
        '<p class="text-label">%s</p>'
        '<p class="text-label" id="%s" role="status" aria-live="polite" hidden></p>'
        '<p class="field-error" id="%s" role="alert" hidden></p>'
        '<div class="calibration-stage">%s<div id="%s">%s</div></div>%s%s%s'
        '<p class="text-label" id="%s" hidden>%s</p>'
    ) % (
        _t(HELP), STATUS_ID, NOTICE_ID, _schematic_html(), FIELDS_ID,
        frame_calibration.fields_html(PREFIX, {}, {}), frame_calibration.photo_html(PREFIX),
        _refusals_html(), _buttons_html(), LATER_ID, _t(_LATER))
    return prepare_page.step_html(
        prepare_page.STEP_CALIBRATION, body, False,
        collapsed_html='<span id="%s"></span>' % _esc(SUMMARY_ID))
