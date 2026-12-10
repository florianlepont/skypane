# SPDX-License-Identifier: AGPL-3.0-only
"""The Console scope class is chosen on the server from the page and the principal: Console
pages of an administrator carry `dashboard-shell--console`, and nothing else does (a personal
page, a plain user's page, a bare page, an error page)."""
import re

import pytest

import companion.device_scope as device_scope
import companion.layout as layout
import companion.prefs as prefs

FRAME = device_scope.Device(
    id="abc123", name="Kitchen", hardware_type="x", state_path="devices/abc123",
    state_dir="", owner_user_id=1)

CONSOLE_PAGES = ("fleet", "users", "audit", "airlines/manage", "update", "device")
PERSONAL_PAGES = ("home", "flights", "airlines", "display", "detection", "account")
SHELL = re.compile(r'<div class="(dashboard-shell[^"]*)">')


@pytest.fixture(autouse=True)
def _reset_state():
    prefs.set_request_principal(None)
    prefs.set_request_prefs(lang="en")
    device_scope.set_request_scope(None, ())
    yield
    prefs.set_request_principal(None)
    prefs.set_request_prefs(lang="en")
    device_scope.set_request_scope(None, ())


def _shell_class(active, **kwargs):
    markup = layout.page_shell(title="T", active=active, body="", **kwargs)
    found = SHELL.findall(markup)
    assert len(found) == 1, found
    return found[0]


def _principal(role):
    prefs.set_request_principal(role, role)
    device_scope.set_request_scope(FRAME, [FRAME])


@pytest.mark.parametrize("active", CONSOLE_PAGES)
def test_an_administrators_console_page_carries_the_console_scope(active):
    _principal("admin")
    assert _shell_class(active) == "dashboard-shell dashboard-shell--console"


@pytest.mark.parametrize("role", ("admin", "user"))
@pytest.mark.parametrize("active", PERSONAL_PAGES)
def test_a_personal_page_carries_no_scope_for_any_role(role, active):
    _principal(role)
    assert _shell_class(active) == "dashboard-shell"


@pytest.mark.parametrize("active", CONSOLE_PAGES)
def test_a_plain_user_never_gets_the_console_scope(active):
    _principal("user")
    assert "dashboard-shell--console" not in _shell_class(active)


@pytest.mark.parametrize("active", CONSOLE_PAGES + PERSONAL_PAGES)
def test_a_bare_page_carries_the_bare_modifier_only(active):
    _principal("admin")
    assert _shell_class(active, bare=True) == "dashboard-shell dashboard-shell--bare"


def test_an_error_page_with_no_active_page_carries_no_scope_for_an_administrator():
    prefs.set_request_principal("admin", "admin")
    device_scope.set_request_scope(None, ())
    assert _shell_class("") == "dashboard-shell"
