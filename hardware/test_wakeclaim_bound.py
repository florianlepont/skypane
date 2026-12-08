# SPDX-License-Identifier: AGPL-3.0-only
"""The `bound` subcommand of wakeclaim.py: the owner's accepted rise of awake
and Wi-Fi time for the X-Diag telemetry (median +5 percent, p95 +10 percent).
Synthetic exports come from test_wakeclaim's generator."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_wakeclaim import (  # noqa: E402
    POST, PRE, export_path, run_in_process, seg, wc,
)

__all__ = ["export_path"]  # the fixture is used by name


def bound(path, metric="p_aw", *extra):
    return run_in_process(["bound", path, "--pre", ",".join(PRE), "--post", ",".join(POST),
                           "--metric", metric, *extra])


def windows(**post_kw):
    return (seg(0, 48, seed=1), seg(48, 24, seed=7),
            seg(72, 48, seed=2, **post_kw), seg(120, 2, seed=9))


def test_no_change_is_within(export_path):
    code, out, _ = bound(export_path(*windows()))
    assert code == 0
    assert "verdict: within" in out
    assert "median: pre" in out and "p95: pre" in out


def test_a_rise_of_three_percent_is_within(export_path):
    code, out, _ = bound(export_path(*windows(awake_ms=38100)))
    assert code == 0 and "verdict: within" in out


def test_a_median_rise_above_five_percent_is_exceeded(export_path):
    code, out, _ = bound(export_path(*windows(awake_ms=39500)))
    assert code == 0 and "verdict: exceeded" in out


def test_a_wider_tail_alone_exceeds_the_p95_bound(export_path):
    code, out, _ = bound(export_path(*windows(sigma_ms=4000)))
    assert code == 0 and "verdict: exceeded" in out


def test_no_change_wakes_are_their_own_metric(export_path):
    code, out, _ = bound(export_path(*windows(awake_ms=60000)), "p_aw_check")
    assert code == 0 and "verdict: within" in out
    assert "no-change wakes" in out


def test_wifi_time_rise_is_exceeded(export_path):
    code, out, _ = bound(export_path(*windows(wifi_ms=1260)), "wifi_ms")
    assert code == 0 and "verdict: exceeded" in out


def test_a_window_shorter_than_48_hours_is_refused(export_path):
    path = export_path(*windows())
    code, out, _ = run_in_process(["bound", path, "--pre", ",".join(PRE), "--post",
                                   "2026-03-05T00:00:00,2026-03-06T00:00:00",
                                   "--metric", "p_aw"])
    assert code == 2
    assert "refused: post window is 24.0 h" in out


def test_a_regime_change_is_refused(export_path):
    code, out, _ = bound(export_path(*windows(gap_s=900)))
    assert code == 2 and "regime mismatch" in out


def test_a_new_failure_outcome_is_rejected(export_path):
    code, out, _ = bound(export_path(*windows(fail_every=50, fail_token="blit")))
    assert code == 0 and "verdict: rejected" in out


def test_report_json_carries_the_bounds_and_rises(export_path, tmp_path):
    out_file = tmp_path / "bound.json"
    code, _, _ = bound(export_path(*windows(awake_ms=39500)), "p_aw", "--out", str(out_file))
    assert code == 0
    report = json.loads(out_file.read_text(encoding="utf-8"))
    assert report["bound_median"] == wc.BOUND_MEDIAN == 0.05
    assert report["bound_p95"] == wc.BOUND_P95 == 0.10
    assert report["stats"]["median_rise"] > 0.05
    assert report["energy_or_current"] is False


def test_nearest_rank_percentile():
    assert wc.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    assert wc.percentile(list(range(1, 101)), 95) == 95
    assert wc.percentile([7], 95) == 7
