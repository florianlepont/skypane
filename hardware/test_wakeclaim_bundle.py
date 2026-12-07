# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for the global bundle verdict in `wakeclaim_bundle.py`.
Exports are synthetic (generator in test_wakeclaim_synth.py)."""
import contextlib
import datetime
import importlib.util
import io
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


bundle = _load("wakeclaim_bundle_under_test", "wakeclaim_bundle.py")
synth = _load("wakeclaim_synth_for_bundle", "test_wakeclaim_synth.py")
arms = bundle.arms
UTC = datetime.timezone.utc
START = datetime.datetime(2026, 3, 2, tzinfo=UTC)
HOURS = 192
FW = "fw-b"


def is_on(ts):
    return arms.arm_of_ts(ts) == "ON"


def make(**kw):
    """Export text of 8 UTC days with no difference between the arms unless a
    keyword says so."""
    kw.setdefault("rate", lambda ts: 0.8)
    kw.setdefault("fw", lambda ts: FW)
    return synth.build_export(START, kw.pop("hours", HOURS), **kw)


def run(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = bundle.main(args)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def export(tmp_path):
    def write(text, name="export.jsonl"):
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        return str(path)
    return write


def verdict(path, frame="b", hours=HOURS, *extra):
    end = START + datetime.timedelta(hours=hours)
    return run([path, "--frame", frame, "--since", START.isoformat(), "--until", end.isoformat(),
                "--fw", FW, *extra])


def test_shorter_redraws_on_on_days_demonstrate_through_d1(export):
    text = make(awake=lambda ts, rd: (36400 if is_on(ts) else 37000) if rd else 1400)
    code, out, _ = verdict(export(text))
    assert code == 0
    assert "bundle verdict: demonstrated" in out
    d1 = out.split("D1")[1].split("D2")[0]
    assert "component verdict: demonstrated" in d1
    e = out.split("E energy")[1].split("G1")[0]
    assert "component verdict: not demonstrated" in e


def test_no_difference_is_not_demonstrated(export):
    code, out, _ = verdict(export(make()))
    assert code == 0
    assert "bundle verdict: not demonstrated" in out


def test_shorter_wifi_demonstrates_through_d2(export):
    text = make(wifi=lambda ts: 1080 if is_on(ts) else 1140)
    code, out, _ = verdict(export(text))
    assert code == 0
    assert "bundle verdict: demonstrated" in out


def test_lower_fall_demonstrates_through_energy(export):
    text = make(rate=lambda ts: 0.56 if is_on(ts) else 0.8)
    code, out, _ = verdict(export(text))
    assert code == 0
    assert "bundle verdict: demonstrated" in out
    assert "OFF fall" in out and "ON fall" in out


@pytest.mark.parametrize("kwargs,line", [
    ({"draw": lambda ts, rd: (33000 if is_on(ts) else 32600) if rd else 0},
     "G6 draw time: BREACH"),
    ({"boot": lambda ts: "task_wdt" if ts == START + datetime.timedelta(hours=100) else "rtc"},
     "G7 watchdog or panic restart: BREACH"),
    ({"outcome": lambda ts, i: "http" if is_on(ts) and ts.hour == 12 and ts.minute == 0 else "ok"},
     "G2 new failure outcome: BREACH"),
    ({"outcome": lambda ts, i: "ok" if not is_on(ts) or i % 10 else "http"},
     "G1 failure share: BREACH"),
    ({"attempts": lambda ts, i: 2 if is_on(ts) and i % 10 == 0 else 1},
     "G3 retry share: BREACH"),
])
def test_guard_rail_breach_gives_rejected(export, kwargs, line):
    kwargs.setdefault("wifi", lambda ts: 1080 if is_on(ts) else 1140)
    code, out, _ = verdict(export(make(**kwargs)))
    assert code == 0
    assert line in out
    assert "bundle verdict: rejected" in out


def test_longer_redraws_on_on_days_are_rejected_as_worse(export):
    text = make(awake=lambda ts, rd: (37600 if is_on(ts) else 37000) if rd else 1400)
    code, out, _ = verdict(export(text))
    assert code == 0
    assert "worse than reference" in out
    assert "bundle verdict: rejected" in out


def test_energy_worse_on_on_days_is_rejected(export):
    text = make(rate=lambda ts: 1.2 if is_on(ts) else 0.8)
    code, out, _ = verdict(export(text))
    assert "bundle verdict: rejected" in out


def test_too_few_redraws_refuse_d1_and_the_verdict_rests_on_the_rest(export):
    text = make(redraw=lambda ts, i: i % 50 == 0,
                wifi=lambda ts: 1080 if is_on(ts) else 1140)
    code, out, _ = verdict(export(text))
    assert code == 0
    assert "refused" in out.split("D1")[1].split("D2")[0]
    assert "bundle verdict: demonstrated" in out


def test_every_component_refused_exits_two(export):
    code, out, _ = verdict(export(make()), "b", 24)
    assert code == 2
    assert "bundle verdict: refused" in out


def test_frame_defaults_are_printed(export):
    path = export(make())
    _, out_a, _ = verdict(path, "a")
    _, out_b, _ = verdict(path, "b")
    assert "D1 p_aw, d_min 1000 ms" in out_a and "D1 p_aw, d_min 300 ms" in out_b
    assert "D2 wifi_ms, d_min 50 ms" in out_b


def test_output_never_attributes_to_one_lever_nor_claims_current(export, tmp_path):
    path = export(make())
    outs = []
    for name in ("a.json", "b.json"):
        code, out, _ = verdict(path, "b", HOURS, "--out", str(tmp_path / name))
        assert code == 0
        outs.append(out)
    assert "no effect is attributed to any single change" in outs[0]
    assert "not current measurements" in outs[0] and "mAh" not in outs[0]
    assert (tmp_path / "a.json").read_bytes() == (tmp_path / "b.json").read_bytes()
    assert b"mAh" not in (tmp_path / "a.json").read_bytes()
    assert "about 3 percent" in outs[0]


def test_usage_and_read_errors(export, tmp_path):
    path = export(make())
    assert run([path, "--frame", "b"])[0] == 1
    assert run([path, "--frame", "b", "--sequential"])[0] == 1
    assert run([path, "--frame", "b", "--sequential", "--pre", "x", "--post", "y"])[0] == 1
    assert run([path, "--frame", "b", "--since", "2026-03-05", "--until", "2026-03-03",
                "--fw", FW])[0] == 1
    assert run([path, "--frame", "b", "--since", "bad", "--until", "worse", "--fw", FW])[0] == 1
    assert run([str(tmp_path / "gone.jsonl"), "--frame", "b", "--since", "2026-03-02",
                "--until", "2026-03-05", "--fw", FW])[0] == 1
    assert run([path, "--frame", "b", "--seq-min", "5", "--seq-max", "1", "--since",
                "2026-03-02", "--until", "2026-03-05", "--fw", FW])[0] == 1
    assert run([path, "--frame", "c"])[0] == 1


def test_export_that_cannot_be_read_as_wakes_is_a_refusal(export):
    code, out, _ = verdict(export("not json\n", "bad.jsonl"))
    assert code == 2 and "refused" in out


# --- Sequential form --------------------------------------------------------------


def redraw_hours(ts, i):
    return 8 <= ts.hour < 16 and i % 2 == 0


def seq_text(pre_awake, post_awake, pre_extra=0.6, post_extra=0.0, hours_each=60):
    def rate(extra):
        return lambda ts: 0.2 + (extra if 8 <= ts.hour < 16 else 0.0)

    def awake(value):
        return lambda ts, rd: value if rd else 1400
    later = START + datetime.timedelta(hours=hours_each + 12)
    pre = synth.build_export(START, hours_each, rate=rate(pre_extra), redraw=redraw_hours,
                             awake=awake(pre_awake), fw=lambda ts: "fw-a", hour_sigma=0.6, seed=5)
    post = synth.build_export(later, hours_each, rate=rate(post_extra), redraw=redraw_hours,
                              awake=awake(post_awake), fw=lambda ts: "fw-b", hour_sigma=0.6,
                              mv0=3960, seed=6, seq_start=5000)
    return pre + post, later


def sequential(path, later, hours_each=60, *extra):
    pre = "%s,%s" % (START.isoformat(), (START + datetime.timedelta(hours=hours_each)).isoformat())
    post = "%s,%s" % (later.isoformat(), (later + datetime.timedelta(hours=hours_each)).isoformat())
    return run([path, "--frame", "b", "--sequential", "--no-quiet-hours", "--pre", pre,
                "--post", post, "--pre-fw", "fw-a", "--post-fw", "fw-b", *extra])


def test_sequential_form_gives_a_verdict_and_states_the_bias(export):
    text, later = seq_text(37000, 36000)
    code, out, _ = sequential(export(text), later)
    assert code == 0
    assert "sequential form" in out
    assert "biased towards a saving" in out
    assert "bundle verdict: demonstrated" in out


def test_sequential_equal_windows_are_not_demonstrated(export):
    text, later = seq_text(37000, 37000, 0.6, 0.6)
    code, out, _ = sequential(export(text), later)
    assert code == 0
    assert "bundle verdict: not demonstrated" in out


def test_sequential_short_window_refuses_the_duration_components(export):
    text, later = seq_text(37000, 36000, hours_each=40)
    code, out, _ = sequential(export(text), later, 40)
    assert "window is 40.0 h, at least 48 h are needed" in out
    assert "D1 p_aw" in out
