# Redraw period: design, visible cost and evidence

Status: the server side is built (`server/redraw_policy.py`, the `redraw_interval_s` key in `device_config.json`, the hold in `server/poll_cycle.py`); the key accepts only the offered periods and is absent by default. The companion control and the release are separate steps and not part of this change. The owner-facing statement in plain French is `hardware/REDRAW-PERIOD-FR.md`.

## What the feature does

The frame keeps waking at its wake interval, which keeps meaning "how often the frame checks". A new redraw period, absent by default, makes the server keep serving the same picture until the period has passed. The frame's hash-skip then leaves the panel alone at every check in between. There is no firmware change.

Absent, or not longer than the wake interval, the setting changes nothing: the behaviour is today's.

## What never changes

- Hash-skip on the frame, quiet hours, display-off and battery-critical overrides.
- Hold and status screens (battery empty, display off, quiet-hours entry and exit, setup) are never delayed.
- The measured-fields freeze list and the golden hashes.
- The default, which equals today's behaviour.

## Server rules

- A settings change (theme, layout, mode) releases the hold within one check interval; the owner does not wait for the period.
- When the period ends, the freshest detection is shown, not the oldest queued one.
- Floor 300 s, cap 12 h. A period not longer than the wake interval behaves as today.
- The server's existing check-interval experiment yields to the saved setting.

## Visible cost

Between two redraws the screen shows an older plane. A plane passes about every 30 s (owner-reported, 2026-11-03), so at long periods most planes are never shown. This is the design, not a fault. Settings changes still appear within one check interval.

## Replay

`hardware/redraw_replay.py` replays a period over a recorded window. An image change is a wake whose record reports a redraw. For a period P the first image change at least P after the last redraw is drawn and every other is not. Only daytime wakes (06:00 to 23:30 Paris) count. The figures are an upper bound of savings and staleness on a recorded window: counts and durations, not energy.

Committed outputs, reproduced byte for byte by `hardware/test_redraw_replay.py`:

- 13.3 inch frame, 5 min / 5 min window 2026-12-04T22:00Z to 2026-12-06T21:03Z: `hardware/logs/redraw-replay-frame-a-output.txt`
- 7.3 inch frame, 5 min / 5 min window 2026-12-02T18:00Z to 2026-12-04T17:38Z: `hardware/logs/redraw-replay-frame-b-output.txt`

Daytime redraws removed, share of image changes never shown, and age of the picture on the glass (maximum, mean), in minutes:

| Period | 13.3 inch removed | never shown | age max / mean | 7.3 inch removed | never shown | age max / mean |
|--------|------|------|------------|------|------|------------|
| 15 min | 64.0% | 64.0% | 26.9 / 6.3 | 62.8% | 62.8% | 61.0 / 7.5 |
| 30 min | 81.5% | 81.2% | 43.0 / 14.4 | 80.3% | 79.9% | 61.0 / 14.9 |
| 60 min | 89.5% | 89.2% | 64.3 / 28.0 | 89.0% | 88.7% | 96.5 / 29.8 |
| 120 min | 94.5% | 94.2% | 122.3 / 56.9 | 93.9% | 93.5% | 166.8 / 59.8 |
| 180 min | 96.0% | 95.7% | 179.5 / 84.6 | 95.8% | 95.5% | 179.9 / 84.1 |
| 360 min | 97.8% | 97.5% | 359.9 / 166.3 | 97.7% | 97.4% | 359.2 / 168.3 |
| 720 min | 98.8% | 98.5% | 718.4 / 399.7 | 98.7% | 98.4% | 727.4 / 318.3 |

The maximum age can exceed the period when the frame missed wakes or no image change arrived for a while. The 5 min / 5 min recording itself has 325 (13.3 inch) and 309 (7.3 inch) daytime redraws; the image changes at nearly every daytime wake, so the share never shown equals the share removed up to the last pending change.

An earlier one-off scratch run reported 307 redraws for the 7.3 inch window; the committed tool counts 309 and its output is the reference.

## Energy reading

Relative voltage-fall estimates from the committed rates outputs (`hardware/logs/wake-interim-2026-12-06-frame-*-rates-output.txt`), not current measurements and not mAh:

- 13.3 inch frame: 1.617 mV/h at 60 s checks with 5 min redraws; 0.212 mV/h at 60 s checks with 60 min redraws; 0.483 mV/h at 5 min / 5 min.
- 7.3 inch frame: 0.627 mV/h at 60 s checks with 60 min redraws against 0.753 mV/h at 5 min / 5 min.

Reading: at a 60 s check the checks themselves cost most (about 57 checks per hour on the 7.3 inch frame), so a long redraw period saves little there. A long redraw period saves most with a check of 5 min or more. The windows are sequential on a falling pack, so these are comparisons, not a prediction.

## Owner questions

1. Form and range of the setting: a short list of named choices, a free number of minutes between 5 min and 12 h, or another definition.
2. Battery floor: no separate floor, or switch the period off below a battery voltage.

Both are asked one at a time, later; the release is asked separately with the visible cost restated.
