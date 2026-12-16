# SPDX-License-Identifier: AGPL-3.0-only
"""While a frame's reactive window is armed or open, its pages carry the
window's end (`data-fast-until`) and freshness.js refreshes them every 10 s
instead of 30 s; without a window the page keeps its 30 s cadence."""
import os
import time

import pytest

import companion.app as app
from companion import auth, device_scope, layout
from companion.browser.test_browser_ux_helpers import _login, seed_state_dir
from companion_app_server import http_request, login
from server import fast_checkins


def _live_state_dir(state_dir):
    devices = device_scope.load_devices(state_dir)
    return devices[0].state_dir if devices else state_dir


def _disarm(state_dir):
    try:
        os.unlink(os.path.join(_live_state_dir(state_dir), fast_checkins.FILENAME))
    except FileNotFoundError:
        pass


def test_an_armed_frame_page_carries_the_window_end(app_server_in_process):
    server = app_server_in_process
    seed_state_dir(server.state_dir)
    session = login(server)
    _disarm(server.state_dir)
    _status, _h, body = http_request(server.url(layout.FLIGHTS_ROUTE), cookie=session)
    assert b"data-fast-until" not in body
    _status, _h, body = http_request(server.url(layout.DISPLAY_ROUTE), cookie=session)
    assert b"data-fast-until=" in body
    until = fast_checkins.fast_until(_live_state_dir(server.state_dir))
    assert until is not None and until > time.time()


def _freshness_hits(page, recorded, run_ms):
    recorded.clear()
    page.clock.run_for(run_ms)
    deadline = time.time() + 3
    while time.time() < deadline and not [r for r in recorded if r == "freshness"]:
        page.wait_for_timeout(50)
    return [r for r in recorded if r == "freshness"]


def _record(monkeypatch):
    recorded = []
    original = app.Handler.send_response

    def wrapper(self, code, message=None):
        recorded.append(self.headers.get("X-Requested-With"))
        return original(self, code, message)
    monkeypatch.setattr(app.Handler, "send_response", wrapper)
    return recorded


@pytest.mark.browser
@pytest.mark.parametrize("route, fast", ((layout.FLIGHTS_ROUTE, False), (layout.DISPLAY_ROUTE, True)))
def test_the_page_refreshes_every_10_s_only_while_the_window_is_armed(
        app_server_in_process, monkeypatch, page, route, fast):
    monkeypatch.setenv(auth.INSECURE_COOKIES_ENV_VAR, "1")
    server = app_server_in_process
    seed_state_dir(server.state_dir)
    recorded = _record(monkeypatch)
    _login(page, server.base_url())
    _disarm(server.state_dir)
    page.clock.install()
    page.goto(server.url(route))
    page.wait_for_load_state("networkidle")
    hits = _freshness_hits(page, recorded, 11000)
    assert bool(hits) is fast
