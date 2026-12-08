# SPDX-License-Identifier: AGPL-3.0-only
"""The `console` section of the drift manifest (`companion/testdata/design_system_tokens.json`):
the Console's own tokens with their Light and Dark values. The section is checked by the Console
tests (`test_console_stylesheet.py` for completeness, `test_browser_console_tokens.py` for the
served values), not by the drift test, which reads only its own named sections."""
import json
import os

MANIFEST_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "companion", "testdata", "design_system_tokens.json")


def console_manifest():
    """The `console` section: `colors.light`, `colors.dark` and `lengths`."""
    with open(MANIFEST_PATH, encoding="utf-8") as fh:
        return json.load(fh)["console"]


def console_checks(section, theme):
    """The `{"kind", "token", "expected"}` checks of one theme (`light` or `dark`) of a console
    section: its colours for that theme and its lengths."""
    colours = [{"kind": "color", "token": token, "expected": value}
               for token, value in section["colors"][theme].items()]
    lengths = [{"kind": "length", "token": token, "expected": value}
               for token, value in section["lengths"].items()]
    return colours + lengths
