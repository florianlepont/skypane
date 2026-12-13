# SPDX-License-Identifier: AGPL-3.0-only
"""One frame's own window: the margins, their validation, the resolved profile,
and a screen drawn inside it, on a real fleet.db."""
import dataclasses
import json

import pytest
from PIL import Image

from server import fleet_db, frame_calibration, frame_window, hardware
from server import panel_format as pf
from server.plane.render import layout

SECOND_ON = {hardware.SECOND_ENV_VAR: "1"}
EE04 = hardware.get_profile(hardware.EVALUATION_KEY, SECOND_ON)
PORTRAIT = hardware.get_profile(hardware.LEGACY_KEY)
SIM_LANDSCAPE = hardware.get_profile(hardware.SIM_LANDSCAPE_KEY, {hardware.SIM_ENV_VAR: "1"})
ACTOR = fleet_db.AuditActor(None, "test", "127.0.0.1")
MAC = "aa:bb:cc:dd:ee:01"
OTHER_MAC = "aa:bb:cc:dd:ee:02"
SECRET = "ab" * 32
M = frame_window.Margins


@pytest.fixture
def conn(tmp_path):
    c = fleet_db.connect(str(tmp_path))
    yield c
    c.close()


@pytest.fixture
def device_mac(conn):
    owner = fleet_db.add_user(conn, "admin@example.test", "admin")
    fleet_db.add_device(
        conn, MAC, SECRET, hardware.EVALUATION_KEY, owner, state_path="auto", environ=SECOND_ON)
    return MAC


def _audit_rows(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY id")]


def _unpack(data, width, height):
    nibble_to_index = {v: k for k, v in pf.INDEX_TO_NIBBLE.items()}
    out = bytearray()
    for byte in data:
        out.append(nibble_to_index[byte >> 4])
        out.append(nibble_to_index[byte & 15])
    return Image.frombytes("P", (width, height), bytes(out))


def _strips_repeat_the_window_edge(image, window):
    left, top = window.x, window.y
    right, bottom = window.x + window.width, window.y + window.height
    for y in range(top, bottom):
        if any(image.getpixel((x, y)) != image.getpixel((left, y)) for x in range(left)):
            return False
        if any(image.getpixel((x, y)) != image.getpixel((right - 1, y))
               for x in range(right, image.width)):
            return False
    for x in range(image.width):
        if any(image.getpixel((x, y)) != image.getpixel((x, top)) for y in range(top)):
            return False
        if any(image.getpixel((x, y)) != image.getpixel((x, bottom - 1))
               for y in range(bottom, image.height)):
            return False
    return True


# ---- the tracer: store, read back, resolve, draw ------------------------


def test_margins_saved_for_one_mac_are_read_back_for_that_mac_only(conn, device_mac):
    change = frame_calibration.save_margins(conn, ACTOR, device_mac, M(40, 20, 44, 6))

    assert change == frame_calibration.Change(None, M(40, 20, 44, 6))
    assert frame_calibration.margins_for(conn, device_mac) == (40, 20, 44, 6)
    assert frame_calibration.margins_for(conn, OTHER_MAC) is None
    windows = frame_calibration.fleet_windows(conn, now=1000)
    assert windows == {device_mac: frame_calibration.FrameWindow(M(40, 20, 44, 6), False)}


def test_margins_resolve_to_the_window_they_leave(device_mac):
    resolved = frame_window.resolve_profile(EE04, M(40, 20, 44, 6))

    assert resolved.visible_window == hardware.VisibleWindow(40, 20, 716, 454)
    assert dataclasses.replace(resolved, visible_window=EE04.visible_window) == EE04


def test_a_screen_is_drawn_inside_the_resolved_window(device_mac):
    resolved = frame_window.resolve_profile(EE04, M(40, 20, 44, 6))

    canvas = layout.build_canvas(None, "empty", profile=resolved)

    assert canvas.size == (800, 480)
    packed = pf.pack_panel(canvas)
    assert len(packed) == 192000
    window = resolved.visible_window
    assert _strips_repeat_the_window_edge(_unpack(packed, 800, 480), window)
    # The window holds the screen drawn at the window's own size, and the
    # type's registry window is not where it sits.
    whole = layout.build_canvas(
        None, "empty",
        profile=dataclasses.replace(
            resolved, width=window.width, height=window.height, visible_window=None))
    box = (window.x, window.y, window.x + window.width, window.y + window.height)
    assert canvas.crop(box).tobytes() == whole.tobytes()
    assert canvas.tobytes() != layout.build_canvas(None, "empty", profile=EE04).tobytes()


def test_a_frame_without_margins_gets_the_registry_profile_itself():
    assert frame_window.resolve_profile(EE04, None) is EE04
    assert frame_window.resolve_profile(PORTRAIT, None) is PORTRAIT


def test_saving_margins_writes_one_audit_row_with_only_old_and_new(conn, device_mac):
    frame_calibration.save_margins(conn, ACTOR, device_mac, M(40, 20, 44, 6))

    rows = _audit_rows(conn)
    assert len(rows) == 1
    row = rows[0]
    assert (row["action"], row["target_type"], row["outcome"]) == (
        "frame.calibration", "device", "ok")
    assert json.loads(row["detail"]) == {"old": None, "new": [40, 20, 44, 6]}


def test_nothing_is_stored_for_an_unknown_mac(conn):
    assert frame_calibration.save_margins(conn, ACTOR, MAC, M(1, 2, 3, 4)) is None
    assert frame_calibration.fleet_windows(conn, now=0) == {}
    assert _audit_rows(conn) == []


def test_other_meta_keys_are_never_read_as_margins(conn, device_mac):
    fleet_db.meta_set(conn, "frame_prep:" + device_mac, '{"l":1,"t":2,"r":3,"b":4}')
    fleet_db.meta_set(conn, "frame_label_of:" + device_mac, '{"l":1,"t":2,"r":3,"b":4}')
    fleet_db.meta_set(conn, "frameXwindow:" + device_mac, '{"l":1,"t":2,"r":3,"b":4}')
    fleet_db.meta_set(conn, "frame_window:not-a-mac", '{"l":1,"t":2,"r":3,"b":4}')

    assert frame_calibration.fleet_windows(conn, now=0) == {}
    assert frame_calibration.margins_for(conn, device_mac) is None


def test_the_audit_detail_holds_no_key_but_old_and_new(conn, device_mac):
    frame_calibration.save_margins(conn, ACTOR, device_mac, M(1, 2, 3, 4))
    frame_calibration.save_margins(conn, ACTOR, device_mac, M(5, 6, 7, 8))

    details = [json.loads(r["detail"]) for r in _audit_rows(conn)]
    assert [sorted(d) for d in details] == [["new", "old"], ["new", "old"]]
    assert details[1] == {"old": [1, 2, 3, 4], "new": [5, 6, 7, 8]}


def test_a_pending_frame_takes_margins_and_is_audited_as_pending(conn):
    pending_id = fleet_db.register_pending(
        conn, OTHER_MAC, SECRET, hardware.EVALUATION_KEY, None, SECOND_ON)

    change = frame_calibration.save_margins(conn, ACTOR, OTHER_MAC, M(10, 10, 10, 10))

    assert change is not None
    row = _audit_rows(conn)[0]
    assert (row["target_type"], row["target_id"]) == ("pending", pending_id)



# ---- every range check --------------------------------------------------

SIDES = ("left", "top", "right", "bottom")


def _with(side, value):
    values = {name: 0 for name in SIDES}
    values[side] = value
    return M(**values)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("bad", [-1, 201, 1.5, "10", True, None])
def test_a_margin_that_is_not_an_integer_from_0_to_200_is_refused_by_field(side, bad):
    assert frame_window.validate(EE04, _with(side, bad)) == [(side, "range")]
    assert frame_window.resolve_profile(EE04, _with(side, bad)) is EE04


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("good", [0, 200])
def test_the_bounds_of_the_range_are_accepted(side, good):
    assert frame_window.validate(EE04, _with(side, good)) == []


def test_several_bad_fields_are_all_named():
    assert frame_window.validate(EE04, M(-1, 0, 201, 0)) == [("left", "range"), ("right", "range")]


def test_a_window_under_half_the_panel_height_is_refused():
    assert frame_window.validate(EE04, M(0, 200, 0, 41)) == [("window", "window_too_small")]
    assert frame_window.validate(EE04, M(0, 120, 0, 120)) == []


def test_a_window_under_half_the_panel_width_is_refused_on_another_size():
    wide = dataclasses.replace(SIM_LANDSCAPE, width=300, height=100, visible_window=None)

    assert frame_window.validate(wide, M(100, 0, 51, 0)) == [("window", "window_too_small")]
    assert frame_window.validate(wide, M(100, 0, 50, 0)) == []


def test_a_window_outside_a_narrow_panel_is_refused_by_the_registry_check():
    narrow = dataclasses.replace(SIM_LANDSCAPE, width=100, height=100, visible_window=None)

    assert frame_window.validate(narrow, M(60, 0, 60, 0)) == [("window", "outside_panel")]
    assert frame_window.resolve_profile(narrow, M(60, 0, 60, 0)) is narrow


def test_the_portrait_type_never_takes_margins_all_zero_included():
    for margins in (M(0, 0, 0, 0), M(10, 10, 10, 10)):
        assert frame_window.validate(PORTRAIT, margins) == [("window", "not_landscape")]
        assert frame_window.resolve_profile(PORTRAIT, margins) is PORTRAIT
    assert not frame_window.takes_window(PORTRAIT)
    assert frame_window.takes_window(EE04)


def test_all_zero_is_a_window_of_the_whole_panel_and_is_not_no_calibration():
    zero = frame_window.resolve_profile(EE04, M(0, 0, 0, 0))

    assert zero.visible_window == hardware.VisibleWindow(0, 0, 800, 480)
    assert zero.visible_window != EE04.visible_window
    assert frame_window.resolve_profile(EE04, None).visible_window == EE04.visible_window


def test_all_zero_is_stored_and_read_back_distinct_from_absent(conn, device_mac):
    assert frame_calibration.margins_for(conn, device_mac) is None

    frame_calibration.save_margins(conn, ACTOR, device_mac, M(0, 0, 0, 0))

    assert frame_calibration.margins_for(conn, device_mac) == (0, 0, 0, 0)


def test_the_type_own_window_is_valid_and_reproduced_exactly():
    default = frame_window.default_margins(EE04)

    assert default == (48, 30, 50, 2)
    assert frame_window.validate(EE04, default) == []
    assert frame_window.window_of(EE04, default) == hardware.VisibleWindow(48, 30, 702, 448)
    assert frame_window.resolve_profile(EE04, default) == EE04
    assert frame_window.default_margins(PORTRAIT) is None
    assert frame_window.default_margins(SIM_LANDSCAPE) is None


@pytest.mark.parametrize("text", [
    "not json", "", "[1,2,3,4]", '{"l":1,"t":2,"r":3}', '{"l":1,"t":2,"r":3,"b":4,"x":5}',
    '{"l":1.5,"t":2,"r":3,"b":4}', '{"l":"1","t":2,"r":3,"b":4}',
    '{"l":true,"t":2,"r":3,"b":4}', '{"l":-1,"t":2,"r":3,"b":4}',
    '{"l":1,"t":2,"r":3,"b":201}', '{"l":null,"t":2,"r":3,"b":4}', "null", "7",
])
def test_a_malformed_stored_value_reads_as_not_calibrated(text):
    assert frame_window.parse_stored(text) is None


def test_a_non_text_stored_value_reads_as_not_calibrated():
    assert frame_window.parse_stored(None) is None
    assert frame_window.parse_stored(b'{"l":1,"t":2,"r":3,"b":4}') is None


def test_a_stored_form_round_trips():
    margins = M(48, 30, 50, 2)

    assert frame_window.parse_stored(frame_window.dump_margins(margins)) == margins
    assert json.loads(frame_window.dump_margins(margins)) == {"l": 48, "t": 30, "r": 50, "b": 2}


def test_resolving_values_that_fail_validation_returns_the_type_profile_without_raising():
    for margins in (M(1, 2, 3, "4"), M(300, 0, 0, 0), (1, 2), M(0, 200, 0, 200)):
        assert frame_window.resolve_profile(EE04, margins) is EE04


def test_a_hand_edited_stored_value_is_ignored_by_the_batched_read(conn, device_mac):
    fleet_db.meta_set(conn, "frame_window:" + device_mac, '{"l":999,"t":2,"r":3,"b":4}')

    assert frame_calibration.fleet_windows(conn, now=0) == {}


def test_the_registry_is_intact_and_validate_uses_its_inside_the_panel_check():
    assert hardware.registry_problems() == []
    assert hardware.window_problems(EE04) == []
    bad = dataclasses.replace(EE04, visible_window=hardware.VisibleWindow(0, 0, 801, 480))
    assert hardware.window_problems(bad)
    assert hardware._window_problems(bad) == hardware.window_problems(bad)


def test_margins_refused_on_save_write_nothing(conn, device_mac):
    with pytest.raises(frame_calibration.MarginsRefused) as refused:
        frame_calibration.save_margins(conn, ACTOR, device_mac, M(201, 0, 0, 0))

    assert refused.value.problems == [("left", "range")]
    assert frame_calibration.margins_for(conn, device_mac) is None
    assert _audit_rows(conn) == []


def test_a_frame_of_the_portrait_type_refuses_margins_on_save(conn):
    owner = fleet_db.add_user(conn, "admin@example.test", "admin")
    fleet_db.add_device(conn, MAC, SECRET, hardware.LEGACY_KEY, owner, state_path="auto")

    with pytest.raises(frame_calibration.MarginsRefused) as refused:
        frame_calibration.save_margins(conn, ACTOR, MAC, M(0, 0, 0, 0))

    assert refused.value.problems == [("window", "not_landscape")]
    assert frame_calibration.margins_for(conn, MAC) is None
