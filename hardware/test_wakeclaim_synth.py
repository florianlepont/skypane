# SPDX-License-Identifier: AGPL-3.0-only
"""Synthetic export generator shared by the claim-tool tests, and a check of
the generator itself. A row is one wake as a frame reports it: the voltage and
the current wake's Wi-Fi fields, plus the previous wake's record. The voltage
integrates a falling rate chosen per time, with a per-hour offset (the hourly
median noise) and a small per-poll noise.
"""
import datetime
import json
import random

UTC = datetime.timezone.utc


def build_export(start, hours, *, gap_s=300, rate=lambda ts: 0.8,
                 redraw=lambda ts, i: i % 3 == 0, awake=lambda ts, rd: 37000 if rd else 1400,
                 draw=lambda ts, rd: 32600 if rd else 0, wifi=lambda ts: 1140,
                 fw=lambda ts: "fw-a", boot=lambda ts: "rtc",
                 outcome=lambda ts, i: "ok", attempts=lambda ts, i: 1,
                 hour_sigma=1.2, poll_sigma=0.4, sigma_ms=60, charges=(), mv0=4000.0,
                 seed=3, seq_start=100):
    rng = random.Random(seed)
    hour_off = {}
    volts = mv0
    wakes = []
    now = start
    end = start + datetime.timedelta(hours=hours)
    i = 0
    while now < end:
        rd = redraw(now, i)
        key = int(now.timestamp() // 3600)
        if key not in hour_off:
            hour_off[key] = random.Random(seed * 100003 + key).gauss(0, hour_sigma)
        volts -= rate(now) * gap_s / 3600
        for when, jump in charges:
            if when <= now < when + datetime.timedelta(seconds=gap_s):
                volts += jump
        wakes.append({
            "ts": now, "mv": int(round(volts + hour_off[key] + rng.gauss(0, poll_sigma))),
            "redraw": 1 if rd else 0, "outcome": outcome(now, i),
            "awake": int(rng.gauss(awake(now, rd), sigma_ms)), "draw": draw(now, rd),
            "wifi": int(rng.gauss(wifi(now), 12)), "attempts": attempts(now, i),
            "fw": fw(now), "boot": boot(now)})
        now += datetime.timedelta(seconds=gap_s)
        i += 1
    lines, prev = [], None
    for i, w in enumerate(wakes):
        row = {"ts": w["ts"].isoformat(), "battery_mv": w["mv"], "fw_version": w["fw"],
               "boot_reason": w["boot"], "rssi": "-60", "wake_seq": seq_start + i,
               "boot_ms": 35, "wifi_ms": w["wifi"], "wifi_attempts": w["attempts"]}
        if prev is not None:
            row.update({"prev_seq": seq_start + i - 1, "prev_awake_ms": prev["awake"],
                        "prev_request_ms": 300, "prev_download_ms": 3000 if prev["redraw"] else 0,
                        "prev_draw_ms": prev["draw"], "prev_spi_ms": 3500 if prev["redraw"] else 0,
                        "prev_tls_ms": 70, "prev_redraw": prev["redraw"],
                        "prev_outcome": prev["outcome"]})
        lines.append(json.dumps(row, sort_keys=True))
        prev = w
    return "\n".join(lines) + "\n"


def test_generator_rows_follow_the_rate():
    start = datetime.datetime(2026, 3, 2, tzinfo=UTC)
    rows = [json.loads(x) for x in build_export(start, 10, rate=lambda ts: 2.0,
                                                hour_sigma=0, poll_sigma=0).splitlines()]
    assert len(rows) == 120
    assert abs((rows[0]["battery_mv"] - rows[-1]["battery_mv"]) - 19.8) <= 1
    assert rows[5]["prev_seq"] == rows[4]["wake_seq"]
