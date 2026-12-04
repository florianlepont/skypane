# SPDX-License-Identifier: AGPL-3.0-only
"""The device address setting in deploy/skypane.env.example is documented as a
commented-out example, so a copied template cannot prepare frames for an
address nobody chose, and its example value is one the companion accepts."""

from pathlib import Path

from companion.console import prepare as console_prepare

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_EXAMPLE = _REPO_ROOT / "deploy" / "skypane.env.example"
_NAME = console_prepare.DEVICE_BASE_URL_ENV


def _assignments():
    found = []
    for raw in _ENV_EXAMPLE.read_text().splitlines():
        line = raw.lstrip("# ").strip()
        name, sep, value = line.partition("=")
        if sep and name == _NAME:
            found.append((raw, value))
    return found


def test_the_setting_is_documented_once_and_only_commented_out():
    found = _assignments()
    assert len(found) == 1
    assert found[0][0].startswith("#")


def test_the_example_value_is_accepted_by_the_companion():
    (_raw, value), = _assignments()
    assert console_prepare.device_api_base({_NAME: value}) == value


def _comment_block():
    """The comment lines directly above the setting's line."""
    lines = _ENV_EXAMPLE.read_text().splitlines()
    index = next(i for i, line in enumerate(lines) if line.lstrip("# ").startswith(_NAME + "="))
    block = []
    while index > 0 and lines[index - 1].startswith("#"):
        index -= 1
        block.append(lines[index])
    return " ".join(reversed(block))


def test_the_documentation_says_what_the_setting_is_not_and_when_it_is_read():
    block = _comment_block()
    assert "SKYPANE_PUBLIC_HOST" in block
    assert "never shows the address" in block
    assert "restart skypane-companion" in block
    assert "127 bytes" in block
