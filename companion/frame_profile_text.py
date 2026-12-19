# SPDX-License-Identifier: AGPL-3.0-only
"""The words for a frame's profile (what it shows: photos, planes or both),
declared once so Prepare, the Console's Profile row and the Activity page
name a profile the same way. The French text is in
companion/i18n_fr/frame_profile.py.
"""
from companion import i18n
from server import frame_profile

NAME_PHOTO = i18n.msg("frame_profile.name_photo", "Photo")
NAME_PLANE = i18n.msg("frame_profile.name_plane", "Plane")
NAME_BOTH = i18n.msg("frame_profile.name_both", "Both")

OPTION_PHOTO = i18n.msg("frame_profile.option_photo", "Photo")
OPTION_PLANE = i18n.msg("frame_profile.option_plane", "Plane")
OPTION_BOTH = i18n.msg("frame_profile.option_both", "Both – early testers only")

ROW_NAME = i18n.msg("frame_profile.row_name", "Profile")
ROW_DESCRIPTION = i18n.msg("frame_profile.row_description", "What the frame shows")
HINT_BOTH = i18n.msg("frame_profile.hint_both", "early testers")

# The Activity label of a profile change, and its detail: old → new names.
ACTION_CHANGED = i18n.msg("frame_profile.action_changed", "Profile changed")
AUDIT_CHANGE = i18n.msg("frame_profile.audit_change", "%s → %s")
# The detail Prepare's own audit row carries for the chosen profile.
AUDIT_PREPARE = i18n.msg("frame_profile.audit_prepare", "Profile: %s")

_NAMES = {
    frame_profile.PROFILE_PHOTO: NAME_PHOTO,
    frame_profile.PROFILE_PLANE: NAME_PLANE,
    frame_profile.PROFILE_BOTH: NAME_BOTH,
}
_OPTIONS = {
    frame_profile.PROFILE_PHOTO: OPTION_PHOTO,
    frame_profile.PROFILE_PLANE: OPTION_PLANE,
    frame_profile.PROFILE_BOTH: OPTION_BOTH,
}


def name(profile):
    """The short name of `profile` in the request's language; anything that
    is not a known profile is named as plane."""
    return i18n.t(_NAMES[frame_profile.normalise_profile(profile)])


def option_text(profile):
    """The text of `profile`'s choice in a list, with the early-testers
    qualifier on Both; anything unknown reads as plane."""
    return i18n.t(_OPTIONS[frame_profile.normalise_profile(profile)])
