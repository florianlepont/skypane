# SPDX-License-Identifier: AGPL-3.0-only
"""Every screen follows a frame's own window, with no drawing code of its own.

Proves, for a frame with margins and for one without:
- the active screen and the four hold screens (watching, quiet hours, display
  off, battery empty) are drawn inside the window, with the hidden strips
  repeating the window's edge pixels, through `build_canvas` and through the
  poll's `run_once`;
- a frame with margins differs from one without in every state;
- the parked battery-empty screen keeps its bytes while the margins change,
  and the new window appears at the next screen change.
"""
import json
import os

import pytest
from PIL import Image

from server import device_config, frame_window, hardware, poll_cycle
from server import panel_format as pf
from server.plane.render import layout

HERE = os.path.dirname(os.path.abspath(__file__))
GEOFENCE_PATH = os.path.join(HERE, "data", "runway3.json")

PANEL_BYTES = 192000
WIDTH, HEIGHT = 800, 480
CLOCK_BASE = 1_700_000_000.0

TYPE_WITH_WINDOW = hardware.get_profile(
    hardware.EVALUATION_KEY, {hardware.SECOND_ENV_VAR: "1"})
TYPE_WITHOUT_WINDOW = hardware.get_profile(
    hardware.SIM_LANDSCAPE_KEY, {hardware.SIM_ENV_VAR: "1"})

M = frame_window.Margins
CALIBRATED = M(40, 20, 44, 6)
OTHER = M(47, 31, 49, 3)

WINDOWS = {
    "type_own": None,
    "typical": CALIBRATED,
    "none_hidden": M(0, 0, 0, 0),
    "half_panel": M(200, 120, 200, 120),
    "odd": OTHER,
}

FLIGHT = {"hex": "3985a7", "callsign": "AF1380", "aircraft_type": "B738"}
ROUTE = {
    "airline_name": "Air France", "origin_iata": "ORY", "origin_city": "Paris",
    "destination_iata": "JFK", "destination_city": "New York", "callsign_iata": "AF1380",
}
CANVAS_STATES = ("departing", "empty", "quiet_hours", "display_off", "battery_empty")


def _resolved(profile, margins):
    return frame_window.resolve_profile(profile, margins)


def _canvas(profile, state):
    flight = FLIGHT if state == "departing" else None
    route = ROUTE if flight else None
    return layout.build_canvas(flight, state, route=route, profile=profile)


def _unpack(packed):
    """The colour index of every pixel of a packed panel, as an image."""
    to_index = {nibble: index for index, nibble in pf.INDEX_TO_NIBBLE.items()}
    high = packed.translate(bytes(to_index.get(b >> 4, 0) for b in range(256)))
    low = packed.translate(bytes(to_index.get(b & 15, 0) for b in range(256)))
    pixels = bytearray(len(packed) * 2)
    pixels[0::2] = high
    pixels[1::2] = low
    return Image.frombytes("L", (WIDTH, HEIGHT), bytes(pixels))


def _window_of(profile):
    window = profile.visible_window
    if window is None:
        return hardware.VisibleWindow(0, 0, profile.width, profile.height)
    return window


def _repeat_edge(strip, size):
    return strip.resize(size, Image.NEAREST)


def _outside_repeats_the_window_edge(image, window):
    """True when every pixel outside the window equals the nearest window
    edge pixel (the strips a mat hides repeat the screen's edge)."""
    left, top = window.x, window.y
    right, bottom = left + window.width, top + window.height
    rebuilt = Image.new("L", (WIDTH, HEIGHT))
    rebuilt.paste(image.crop((left, top, right, bottom)), (left, top))
    if left:
        rebuilt.paste(_repeat_edge(rebuilt.crop((left, top, left + 1, bottom)), (left, window.height)), (0, top))
    if WIDTH - right:
        rebuilt.paste(
            _repeat_edge(rebuilt.crop((right - 1, top, right, bottom)), (WIDTH - right, window.height)),
            (right, top))
    if top:
        rebuilt.paste(_repeat_edge(rebuilt.crop((0, top, WIDTH, top + 1)), (WIDTH, top)), (0, 0))
    if HEIGHT - bottom:
        rebuilt.paste(
            _repeat_edge(rebuilt.crop((0, bottom - 1, WIDTH, bottom)), (WIDTH, HEIGHT - bottom)),
            (0, bottom))
    return rebuilt.tobytes() == image.tobytes()


@pytest.mark.parametrize("window_name", sorted(WINDOWS))
@pytest.mark.parametrize("state", CANVAS_STATES)
def test_every_screen_is_drawn_inside_the_frames_window(state, window_name):
    profile = _resolved(TYPE_WITH_WINDOW, WINDOWS[window_name])

    canvas = _canvas(profile, state)
    packed = pf.pack_panel(canvas)

    assert canvas.size == (WIDTH, HEIGHT)
    assert len(packed) == PANEL_BYTES
    assert _outside_repeats_the_window_edge(_unpack(packed), _window_of(profile))


def test_the_edge_check_refuses_a_screen_drawn_on_the_whole_panel():
    whole = pf.pack_panel(_canvas(TYPE_WITHOUT_WINDOW, "departing"))
    window = _window_of(_resolved(TYPE_WITHOUT_WINDOW, CALIBRATED))
    assert not _outside_repeats_the_window_edge(_unpack(whole), window)


@pytest.mark.parametrize("state", CANVAS_STATES)
def test_a_frames_window_changes_the_screen_it_draws(state):
    typical = pf.pack_panel(_canvas(_resolved(TYPE_WITH_WINDOW, CALIBRATED), state))
    own = pf.pack_panel(_canvas(TYPE_WITH_WINDOW, state))
    assert typical != own


def _write_battery(state_dir, mv):
    with open(os.path.join(state_dir, "battery_state.json"), "w") as fh:
        json.dump({"battery_mv": mv, "received_at": 1.0}, fh)


def _snapshot(name):
    with open(os.path.join(HERE, "fixtures", name)) as fh:
        return json.load(fh)


def _panel(state_dir):
    with open(os.path.join(state_dir, "panel.bin"), "rb") as fh:
        return fh.read()


def _prepare_active(state_dir):
    return _snapshot("geofence_multi_aircraft.json")


def _prepare_watching(state_dir):
    return _snapshot("geofence_empty.json")


def _prepare_quiet_hours(state_dir):
    device_config.save_device_config(
        state_dir, quiet_hours_enabled=True, quiet_hours_start="23:00", quiet_hours_end="07:00")
    return None


def _prepare_display_off(state_dir):
    device_config.save_device_config(state_dir, display_enabled=False)
    return None


def _prepare_battery_empty(state_dir):
    _write_battery(state_dir, 3290)
    return None


CYCLE_STATES = {
    "arriving": _prepare_active,
    "empty": _prepare_watching,
    "quiet_hours": _prepare_quiet_hours,
    "display_off": _prepare_display_off,
    "battery_empty": _prepare_battery_empty,
}


@pytest.fixture
def fixed_clock(monkeypatch):
    monkeypatch.setattr(poll_cycle, "now_s", lambda: CLOCK_BASE)


def _cycle(tmp_path, name, state, profile):
    state_dir = str(tmp_path / name)
    os.makedirs(state_dir)
    snapshot = CYCLE_STATES[state](state_dir)
    result = poll_cycle.run_once(
        snapshot=snapshot, state_dir=state_dir, geofence=GEOFENCE_PATH, profile=profile)
    assert result["state"] == state
    return state_dir


@pytest.mark.parametrize("state", sorted(CYCLE_STATES))
def test_the_poll_draws_every_state_inside_the_frames_window(tmp_path, fixed_clock, state):
    own = _resolved(TYPE_WITHOUT_WINDOW, CALIBRATED)

    with_margins = _panel(_cycle(tmp_path, "calibrated", state, own))
    without = _panel(_cycle(tmp_path, "plain", state, TYPE_WITHOUT_WINDOW))

    assert len(with_margins) == PANEL_BYTES
    assert len(without) == PANEL_BYTES
    assert with_margins != without
    assert _outside_repeats_the_window_edge(_unpack(with_margins), own.visible_window)


def _run_parked(state_dir, profile):
    return poll_cycle.run_once(
        snapshot=None, state_dir=state_dir, geofence=GEOFENCE_PATH, profile=profile)


def test_a_parked_battery_empty_screen_keeps_its_bytes_when_the_margins_change(
        tmp_path, fixed_clock):
    state_dir = str(tmp_path / "parked")
    os.makedirs(state_dir)
    _write_battery(state_dir, 3290)
    before = _resolved(TYPE_WITHOUT_WINDOW, CALIBRATED)
    after = _resolved(TYPE_WITHOUT_WINDOW, OTHER)

    entered = _run_parked(state_dir, before)
    assert entered["state"] == "battery_empty" and entered["panel_changed"] is True
    parked = _panel(state_dir)
    panel_path = os.path.join(state_dir, "panel.bin")
    os.utime(panel_path, (1, 1))

    again = _run_parked(state_dir, after)

    assert again["state"] == "battery_empty"
    assert again["panel_changed"] is False
    assert _panel(state_dir) == parked
    assert os.stat(panel_path).st_mtime == 1

    _write_battery(state_dir, 3900)
    recovered = poll_cycle.run_once(
        snapshot=_snapshot("geofence_empty.json"), state_dir=state_dir,
        geofence=GEOFENCE_PATH, profile=after)
    assert recovered["state"] == "empty"
    assert recovered["panel_changed"] is True
    assert _outside_repeats_the_window_edge(_unpack(_panel(state_dir)), after.visible_window)
    assert _panel(state_dir) != parked
