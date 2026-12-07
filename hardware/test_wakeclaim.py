# SPDX-License-Identifier: AGPL-3.0-only
"""Behaviour tests for the duration claim tool in `wakeclaim.py`.

Every export here is synthetic except one test that reads the committed
interim export. `build_export` is the generator: it lays down wakes in
consecutive segments, each with its own spacing, redraw share, durations and
failure rate, and writes one row per wake the way a frame reports it (the
current wake's Wi-Fi fields and the previous wake's record). Tests assert
returned values, printed text and exit codes only.
"""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import random
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "wakeclaim.py")
REAL_EXPORT = os.path.join(HERE, "logs", "wake-interim-2026-12-06-frame-a-export.jsonl")

_spec = importlib.util.spec_from_file_location("wakeclaim_under_test", SCRIPT)
wc = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = wc
_spec.loader.exec_module(wc)

UTC = datetime.timezone.utc
T0 = datetime.datetime(2026, 3, 2, 0, 0, 0, tzinfo=UTC)
PRE = ("2026-03-02T00:00:00", "2026-03-04T00:00:00")
POST = ("2026-03-05T00:00:00", "2026-03-07T00:00:00")


def seg(start_h, hours, **kw):
    """One segment of wakes beginning `start_h` hours after T0."""
    spec = {"start": T0 + datetime.timedelta(hours=start_h), "hours": hours,
            "gap_s": 300, "redraw_every": 3, "awake_ms": 37000, "sigma_ms": 400,
            "wifi_ms": 1140, "wifi_sigma": 12, "fail_every": 0, "fail_token": "http",
            "retry_every": 0, "fw": "fw-a", "boot_reason": "rtc", "seed": 1,
            "fw_at": None}
    spec.update(kw)
    return spec


def _wakes(spec):
    rng = random.Random(spec["seed"])
    out = []
    now = spec["start"]
    end = now + datetime.timedelta(hours=spec["hours"])
    i = 0
    while now < end:
        redraw = i % spec["redraw_every"] == 0
        fail = spec["fail_every"] and i % spec["fail_every"] == 1
        awake = spec["awake_ms"] if redraw else 1400
        out.append({
            "ts": now, "redraw": 1 if redraw else 0,
            "outcome": spec["fail_token"] if fail else "ok",
            "awake_ms": int(rng.gauss(awake, spec["sigma_ms"] if redraw else 60)),
            "dl_ms": 3000 if redraw else 0, "draw_ms": 32600 if redraw else 0,
            "spi_ms": 3500 if redraw else 0,
            "wifi_ms": int(rng.gauss(spec["wifi_ms"], spec["wifi_sigma"])),
            "attempts": 2 if spec["retry_every"] and i % spec["retry_every"] == 1 else 1,
            "fw": spec["fw"], "boot_reason": spec["boot_reason"]})
        now += datetime.timedelta(seconds=spec["gap_s"])
        i += 1
    return out


def build_export(*specs, seq_start=100):
    """JSON Lines text, one row per wake across all segments in order."""
    wakes = [w for spec in specs for w in _wakes(spec)]
    lines = []
    prev = None
    for i, w in enumerate(wakes):
        row = {"ts": w["ts"].isoformat(), "battery_mv": 3900, "fw_version": w["fw"],
               "boot_reason": w["boot_reason"], "rssi": "-60", "wake_seq": seq_start + i,
               "boot_ms": 35, "wifi_ms": w["wifi_ms"], "wifi_attempts": w["attempts"]}
        if prev is not None:
            row.update({
                "prev_seq": seq_start + i - 1, "prev_awake_ms": prev["awake_ms"],
                "prev_request_ms": 300, "prev_download_ms": prev["dl_ms"],
                "prev_draw_ms": prev["draw_ms"], "prev_spi_ms": prev["spi_ms"],
                "prev_tls_ms": 70, "prev_redraw": prev["redraw"],
                "prev_outcome": prev["outcome"]})
        lines.append(json.dumps(row, sort_keys=True))
        prev = w
    return "\n".join(lines) + "\n"


@pytest.fixture
def export_path(tmp_path):
    def write(*specs, name="export.jsonl"):
        path = tmp_path / name
        path.write_text(build_export(*specs), encoding="utf-8")
        return str(path)
    return write


def run_in_process(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = wc.main(args)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def duration(path, pre=PRE, post=POST, *extra):
    return run_in_process(["duration", path, "--pre", ",".join(pre), "--post", ",".join(post),
                           "--metric", "p_aw", "--d-min-ms", "300", *extra])


# Two 48 h windows (PRE and POST above) with a 24 h gap between them, 5 minute
# spacing and a redraw every third wake: 192 redraws in each window.
def two_windows(post_awake=37000, **post_kw):
    return (seg(0, 48, awake_ms=37000, seed=1),
            seg(48, 24, awake_ms=37000, seed=7),
            seg(72, 48, awake_ms=post_awake, seed=2, **post_kw),
            seg(120, 2, seed=9))  # the export's last row reports no wake of its own


def test_shift_of_two_seconds_is_demonstrated(export_path):
    path = export_path(*two_windows(post_awake=35000))
    code, out, _ = duration(path)
    assert code == 0
    assert "verdict: demonstrated" in out
    assert "device-reported durations, not energy or current measurements" in out


def test_no_shift_is_not_demonstrated(export_path):
    path = export_path(*two_windows())
    code, out, _ = duration(path)
    assert code == 0
    assert "verdict: not demonstrated" in out


def test_threshold_is_the_larger_of_three_se_and_d_min(export_path):
    path = export_path(*two_windows(post_awake=36500))
    code, out, _ = run_in_process(["duration", path, "--pre", ",".join(PRE), "--post",
                                   ",".join(POST), "--metric", "p_aw", "--d-min-ms", "1000"])
    assert code == 0
    assert "verdict: not demonstrated" in out
    code, out, _ = duration(path)
    assert "verdict: demonstrated" in out


def test_prints_medians_spread_se_threshold_and_guard_rails(export_path):
    path = export_path(*two_windows(post_awake=35000))
    _, out, _ = duration(path)
    for needle in ("median pre", "median post", "robust sigma", "standard error",
                   "threshold", "G1", "G2", "G3", "G4", "recorded outside the tool", "G5"):
        assert needle in out


def test_median_of_components_reported_but_never_decides(export_path):
    path = export_path(*two_windows())
    _, out, _ = duration(path)
    assert "prev_download_ms" in out and "prev_draw_ms" in out and "prev_spi_ms" in out


def test_few_redraw_wakes_are_refused(export_path):
    # 24 minute spacing and a redraw every third wake: 40 redraws per 48 h window
    path = export_path(seg(0, 48, gap_s=1440, seed=1), seg(48, 24, gap_s=1440, seed=3),
                       seg(72, 48, gap_s=1440, seed=2), seg(120, 2, gap_s=1440, seed=9))
    code, out, _ = duration(path)
    assert code == 2
    assert "40 redraw wakes" in out and "verdict:" not in out


def test_window_shorter_than_48_hours_is_refused(export_path):
    path = export_path(*two_windows())
    code, out, _ = duration(path, post=("2026-03-05T00:00:00", "2026-03-06T12:00:00"))
    assert code == 2
    assert "48" in out and "verdict:" not in out


def test_poll_gap_regime_mismatch_is_refused(export_path):
    path = export_path(seg(0, 48, seed=1), seg(48, 24, seed=3),
                       seg(72, 48, gap_s=330, seed=2), seg(120, 2, seed=9))
    code, out, _ = duration(path)
    assert code == 2
    assert "regime" in out


def test_daytime_redraw_share_mismatch_is_refused(export_path):
    path = export_path(seg(0, 48, seed=1), seg(48, 24, seed=3),
                       seg(72, 48, redraw_every=2, seed=2), seg(120, 2, seed=9))
    code, out, _ = duration(path)
    assert code == 2
    assert "regime" in out and "redraw share" in out


def test_failure_share_above_bound_is_rejected(export_path):
    path = export_path(seg(0, 48, seed=1), seg(48, 24, seed=3),
                       seg(72, 48, awake_ms=35000, fail_every=20, seed=2),
                       seg(120, 2, seed=9))
    code, out, _ = duration(path)
    assert code == 0
    assert "verdict: rejected" in out and "G1" in out


def test_new_failure_token_is_rejected(export_path):
    path = export_path(seg(0, 48, fail_every=200, fail_token="http", seed=1),
                       seg(48, 24, seed=3),
                       seg(72, 48, awake_ms=35000, fail_every=200, fail_token="verify", seed=2),
                       seg(120, 2, seed=9))
    code, out, _ = duration(path)
    assert code == 0
    assert "verdict: rejected" in out and "G2" in out and "verify" in out


def test_more_wifi_retries_is_rejected(export_path):
    path = export_path(seg(0, 48, seed=1), seg(48, 24, seed=3),
                       seg(72, 48, awake_ms=35000, retry_every=20, seed=2),
                       seg(120, 2, seed=9))
    code, out, _ = duration(path)
    assert code == 0
    assert "verdict: rejected" in out and "G3" in out


def test_guard_rails_pass_when_nothing_changes(export_path):
    path = export_path(*two_windows(post_awake=35000))
    _, out, _ = duration(path)
    assert "G1 failure share: ok" in out
    assert "G2 new failure outcome: ok" in out
    assert "G3 retry share: ok" in out


def test_wakes_after_firmware_change_are_left_out_and_counted(export_path):
    # the post window opens with a firmware change: 3 h of wakes are dropped
    path = export_path(seg(0, 48, fw="fw-a", seed=1), seg(48, 24, fw="fw-a", seed=3),
                       seg(72, 48, fw="fw-b", awake_ms=35000, seed=2),
                       seg(120, 2, fw="fw-b", seed=9))
    code, out, _ = duration(path, post=("2026-03-05T00:00:00", "2026-03-07T00:00:00"))
    assert code == 0
    assert "left out after a firmware change or reset: 0 pre, 36 post" in out


def test_pre_fw_and_post_fw_keep_only_that_firmware(export_path):
    path = export_path(seg(0, 48, fw="fw-a", seed=1), seg(48, 24, fw="fw-a", seed=3),
                       seg(72, 48, fw="fw-b", awake_ms=35000, seed=2),
                       seg(120, 2, fw="fw-b", seed=9))
    code, out, _ = duration(path, PRE, POST, "--pre-fw", "fw-a", "--post-fw", "fw-b")
    assert code == 0
    assert "verdict: demonstrated" in out
    code, out, _ = duration(path, PRE, POST, "--post-fw", "fw-zzz")
    assert code == 2


def test_wifi_metric_uses_every_wake(export_path):
    path = export_path(seg(0, 48, seed=1), seg(48, 24, seed=3),
                       seg(72, 48, wifi_ms=1040, seed=2), seg(120, 2, seed=9))
    code, out, _ = run_in_process(["duration", path, "--pre", ",".join(PRE), "--post",
                                   ",".join(POST), "--metric", "wifi_ms", "--d-min-ms", "50"])
    assert code == 0
    assert "verdict: demonstrated" in out
    assert "576 wakes" in out


def test_wifi_metric_needs_200_wakes(export_path):
    path = export_path(seg(0, 48, gap_s=1800, seed=1), seg(48, 24, gap_s=1800, seed=3),
                       seg(72, 48, gap_s=1800, seed=2), seg(120, 2, gap_s=1800, seed=9))
    code, out, _ = run_in_process(["duration", path, "--pre", ",".join(PRE), "--post",
                                   ",".join(POST), "--metric", "wifi_ms", "--d-min-ms", "50"])
    assert code == 2 and "wakes" in out


def test_default_d_min_follows_metric_and_frame(export_path):
    path = export_path(*two_windows(post_awake=36400))
    code, out, _ = run_in_process(["duration", path, "--pre", ",".join(PRE), "--post",
                                   ",".join(POST), "--metric", "p_aw", "--frame", "13.3"])
    assert code == 0 and "d_min 1000" in out and "verdict: not demonstrated" in out
    code, out, _ = run_in_process(["duration", path, "--pre", ",".join(PRE), "--post",
                                   ",".join(POST), "--metric", "p_aw", "--frame", "7.3"])
    assert "d_min 300" in out and "verdict: demonstrated" in out
    code, out, err = run_in_process(["duration", path, "--pre", ",".join(PRE), "--post",
                                     ",".join(POST), "--metric", "p_aw"])
    assert code == 1 and "--d-min-ms" in err


def test_out_json_is_byte_identical_on_two_runs(export_path, tmp_path):
    path = export_path(*two_windows(post_awake=35000))
    a, b = str(tmp_path / "a.json"), str(tmp_path / "b.json")
    duration(path, PRE, POST, "--out", a)
    duration(path, PRE, POST, "--out", b)
    assert open(a, "rb").read() == open(b, "rb").read()
    report = json.loads(open(a, encoding="utf-8").read())
    assert report["verdict"] == "demonstrated"
    assert report["energy_or_current"] is False


def test_refusal_still_writes_json(export_path, tmp_path):
    path = export_path(*two_windows())
    out = str(tmp_path / "r.json")
    code, _, _ = duration(path, PRE, ("2026-03-05T00:00:00", "2026-03-06T00:00:00"),
                          "--out", out)
    assert code == 2
    assert json.loads(open(out, encoding="utf-8").read())["refused"] is True


def test_output_never_calls_a_duration_energy_or_current(export_path):
    path = export_path(*two_windows(post_awake=35000))
    _, out, _ = duration(path)
    for line in out.splitlines():
        if "not energy or current measurements" in line:
            continue
        assert "mAh" not in line and " mA" not in line and "energy" not in line.lower()


def test_statistics_apply_to_any_two_samples():
    ref = [100 + (i % 7) for i in range(200)]
    test = [90 + (i % 7) for i in range(200)]
    stats = wc.shift_statistics(ref, test)
    assert stats["median_ref"] == 103 and stats["median_test"] == 93
    assert stats["shift"] == 10
    assert stats["sigma"] == pytest.approx(1.4826 * 2)
    assert stats["se"] == pytest.approx(1.2533 * stats["sigma"] * (2 / 200) ** 0.5)
    assert wc.threshold(stats["se"], 1.0) == pytest.approx(3 * stats["se"])
    assert wc.threshold(stats["se"], 50.0) == 50.0


def test_functions_take_two_lists_of_joined_wakes(export_path):
    path = export_path(seg(0, 12, awake_ms=37000, seed=1), seg(12, 12, awake_ms=35000, seed=2))
    raw = open(path, "rb").read()
    wakes, _resets, _info = wc.load_wakes(raw, None)
    mid = T0 + datetime.timedelta(hours=12)
    off = [w for w in wakes if w["ts"] < mid]
    on = [w for w in wakes if w["ts"] >= mid]
    result = wc.compare_arms(off, on, "p_aw", 300.0, min_wakes=30, check_regime=False)
    assert result["refused"] is False
    assert result["verdict"] == "demonstrated"
    assert result["stats"]["shift"] > 1500
    assert set(result["guard_rails"]) == {"G1", "G2", "G3"}


def test_compare_arms_refuses_below_min_wakes(export_path):
    path = export_path(seg(0, 12, seed=1), seg(12, 12, seed=2))
    wakes, _resets, _info = wc.load_wakes(open(path, "rb").read(), None)
    mid = T0 + datetime.timedelta(hours=12)
    result = wc.compare_arms([w for w in wakes if w["ts"] < mid],
                             [w for w in wakes if w["ts"] >= mid], "p_aw", 300.0,
                             min_wakes=1000, check_regime=False)
    assert result["refused"] is True and result["verdict"] is None


def test_exclusion_helper_counts_dropped_wakes(export_path):
    path = export_path(seg(0, 6, fw="fw-a", seed=1), seg(6, 6, fw="fw-b", seed=2))
    wakes, resets, _ = wc.load_wakes(open(path, "rb").read(), None)
    kept, dropped = wc.exclude_after_resets(wakes, resets, 3.0)
    assert dropped == 36 and len(kept) == len(wakes) - 36


def test_non_timer_reset_is_excluded(export_path):
    path = export_path(seg(0, 6, seed=1), seg(6, 1, boot_reason="poweron", seed=4),
                       seg(7, 5, seed=2))
    wakes, resets, _ = wc.load_wakes(open(path, "rb").read(), None)
    assert len(resets) == 12
    kept, dropped = wc.exclude_after_resets(wakes, resets, 3.0)
    assert dropped >= 36


def test_usage_errors_exit_one(export_path):
    path = export_path(*two_windows())
    assert run_in_process(["duration", path, "--pre", "garbage", "--post", ",".join(POST),
                           "--metric", "p_aw", "--d-min-ms", "300"])[0] == 1
    assert run_in_process(["duration", path, "--pre", ",".join(PRE[::-1]), "--post",
                           ",".join(POST), "--metric", "p_aw", "--d-min-ms", "300"])[0] == 1
    assert run_in_process(["duration", "/nonexistent/export.jsonl", "--pre", ",".join(PRE),
                           "--post", ",".join(POST), "--metric", "p_aw",
                           "--d-min-ms", "300"])[0] == 1
    assert run_in_process(["duration", path, "--pre", ",".join(PRE), "--post", ",".join(POST),
                           "--metric", "p_aw", "--d-min-ms", "-5"])[0] == 1
    assert run_in_process(["duration", path, "--pre", ",".join(PRE), "--post", ",".join(POST),
                           "--metric", "p_aw", "--d-min-ms", "300", "--since", "x"])[0] == 1


def test_unusable_export_is_refused(tmp_path):
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    code, out, _ = duration(str(empty))
    assert code == 2 and "usable rows" in out
    bare = tmp_path / "bare.jsonl"
    bare.write_text(json.dumps({"ts": "2026-03-02T00:00:00+00:00", "battery_mv": 3900}) + "\n",
                    encoding="utf-8")
    code, out, _ = duration(str(bare))
    assert code == 2


def test_runs_as_a_script(export_path):
    path = export_path(*two_windows())
    proc = subprocess.run([sys.executable, SCRIPT, "duration", path, "--pre", ",".join(PRE),
                           "--post", ",".join(POST), "--metric", "p_aw", "--d-min-ms", "300"],
                          capture_output=True, text=True)
    assert proc.returncode == 0 and "verdict: not demonstrated" in proc.stdout


def test_committed_export_halves_are_not_demonstrated():
    # The two halves of the interim export (2026-11-28 to 2026-12-06, one device).
    code, out, _ = run_in_process([
        "duration", REAL_EXPORT, "--seq-min", "20000",
        "--pre", "2026-11-28T04:58:00,2026-12-02T13:44:00",
        "--post", "2026-12-02T13:44:00,2026-12-06T22:31:00",
        "--metric", "p_aw", "--d-min-ms", "1000"])
    assert code == 0, out
    assert "verdict: not demonstrated" in out


def test_device_filter_that_keeps_nothing_is_refused(export_path):
    path = export_path(*two_windows())
    code, out, _ = duration(path, PRE, POST, "--seq-min", "999999")
    assert code == 2 and "no row left" in out


def test_wifi_metric_default_d_min_is_fifty_ms(export_path):
    path = export_path(seg(0, 48, seed=1), seg(48, 24, seed=3),
                       seg(72, 48, wifi_ms=1040, seed=2), seg(120, 2, seed=9))
    code, out, _ = run_in_process(["duration", path, "--pre", ",".join(PRE), "--post",
                                   ",".join(POST), "--metric", "wifi_ms"])
    assert code == 0 and "d_min 50 ms" in out


def test_bad_window_text_and_missing_arguments_exit_one(export_path):
    path = export_path(*two_windows())
    assert run_in_process(["duration", path, "--pre", "x,y", "--post", ",".join(POST),
                           "--metric", "p_aw", "--d-min-ms", "300"])[0] == 1
    assert run_in_process(["duration", path, "--metric", "p_aw"])[0] == 1


def test_guard_rails_on_empty_lists_do_not_breach():
    rails = wc.guard_rails([], [])
    assert not any(g["breach"] for g in rails.values())
