# Redraw period: design, visible cost and evidence

Status: the server side (`server/redraw_policy.py`, the `redraw_interval_s` key in `device_config.json`, the hold in `server/poll_cycle.py`) and the companion control (a list beside the wake interval) are built and merged; the key accepts only the offered periods and is absent by default. Putting them online and testing the setting on both frames is the owner's own action, described in "Release and test" below. The owner-facing statement in plain French is `hardware/REDRAW-PERIOD-FR.md`.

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

## Release and test

This section covers putting the change online and testing one setting on both frames in parallel, the 7.3 inch frame (frame b) and the 13.3 inch frame (frame a). Nothing in it is done by the assistant: the deploy, the settings and the start of each window are the owner's actions, and the assistant only reads (the deploy run result and the export).

### What goes online

- The server rule (the hold) and the companion control. Both are off by default: a frame whose setting is absent behaves exactly as today.
- A deploy ships everything merged on the main branch, not only these two changes. That includes the server side of the compressed image container, which is window-neutral: a frame that does not announce container version 2 receives the same bytes as before. It has to be online before the bench check of the firmware levers anyway.
- No firmware changes and nothing is flashed.
- The deploy is the manual workflow described in `deploy/README.md` ("Production deploy (started by hand)"), approved by the owner on the `production` environment. Skip it if the deployed commit already contains the server rule and the companion control.

### The test setting and why

Check every 5 min and redraw period 1 h on both frames, each in its own 48 h window. The relative costs of both frames are committed (`hardware/wake-relative-costs.json`). The 7.3 inch frame has no quiet hours, so its counts are simple. The 13.3 inch frame keeps its quiet hours (23:30 to 06:00 Paris), so it wakes 17.5 h a day and not at all at night. The two frames are independent: each has its own prediction, its own window, its own reference recording and its own verdict.

### Predictions, committed first

`python3 hardware/wakeclaim_regime.py predict --frame b --check-s 300 --redraw-s 3600` gives the predicted fall of the 7.3 inch test window. The output is committed verbatim as `hardware/logs/redraw-period-prediction-frame-b-output.txt`, and the same prediction as JSON (the form `judge` reads, written with `--out`) as `hardware/logs/redraw-period-prediction-frame-b.json`; both are byte-identical on a rerun. The 13.3 inch frame has the same pair of files with `--frame a`: `hardware/logs/redraw-period-prediction-frame-a-output.txt` and `hardware/logs/redraw-period-prediction-frame-a.json`.

#### Frame b, 7.3 inch

Prediction: 0.216 mV/h, range 0.166 to 0.428 mV/h, for 11 checks and 1 redraw per hour. It is a prediction, a relative voltage-based estimate, not a current measurement and not a charge figure; no mAh figure is given because the energy fit refuses on the available data. For comparison, the same frame fell 0.753 mV/h in its 5 min / 5 min recording. The prediction records the SHA-256 of the costs file it used (`b9019e77...b853`); `judge` refuses a prediction made with different costs. A different setting needs a new prediction, committed before the setting is switched on.

#### Frame a, 13.3 inch

Prediction: 0.173 mV/h, range 0.135 to 0.358 mV/h, for 11 checks and 1 redraw per daytime hour, 17.5 daytime hours a day and no wake at night (8.02 checks and 0.73 redraws per wall-clock hour). It is a relative voltage-based estimate, not a current measurement and not a charge figure, and no mAh figure is given. For comparison, the same frame fell 0.483 mV/h in its 5 min / 5 min recording. The prediction records the same costs-file SHA-256 as frame b (`b9019e77...b853`), so `judge` refuses it if the costs file changed.

Assumption of the frame a prediction: the 13.3 inch frame KEEPS its quiet hours during the window. The night count of 0 wakes per hour is part of the prediction. Switching the quiet hours off would invalidate it; that needs a new prediction, committed before the change.

### The window and the rule it is judged by

Each frame has its own window and its own verdict; the rules below apply to each frame separately.

- 48 h from the saved time of that frame, one regime, nothing else changed on that frame.
- The two windows may overlap each other, because the two frames are independent. A window must not overlap any firmware measurement window or bench session; the bench check and the bundle release wait until both outcomes are recorded.
- A recharge needed soon is placed before the window: the tool leaves out the 24 h after a charge and the 3 h after a restart.
- `judge` is run once per frame, with that frame's prediction and that frame's reference window. The reference windows committed with the exports are 2026-12-02T18:00Z to 2026-12-04T17:38Z for the 7.3 inch frame (`hardware/logs/wake-interim-2026-12-06-frame-b-export.jsonl`) and 2026-12-04T22:00Z to 2026-12-06T21:03Z for the 13.3 inch frame (`hardware/logs/wake-interim-2026-12-06-frame-a-export.jsonl`); `judge` reads one export file per frame, which has to contain both that frame's reference window and its new window.
- Judged by `wakeclaim_regime.py judge` against the 5 min / 5 min recording of the same frame: demonstrated if the observed 95 percent range overlaps the predicted range, or the observed fall is below the reference by at least the two half-widths. The outcome decides only the redraw-period setting.
- Functional proof from counts: wakes per hour within 10 percent of 12 and redraws per active hour within 10 percent of 1. Otherwise the verdict is rejected, whatever the fall.
- Active hours: the hours of the day (Europe/Paris clock) in which the same frame's reference window (5 min / 5 min) recorded at least one redraw. This frame never changes image overnight, so it cannot redraw then whatever its period; counting the night would reject a correct test on counts alone (the replay at 60 min gives about 34 redraws in 47.7 h, 0.71 per hour over all hours). The set is derived by `judge` from the export it already reads, printed in its output, and never chosen by hand. On the committed 7.3 inch recording it is the hours 1 and 6 to 23; on the committed 13.3 inch recording it is the hours 6 to 23, because that frame keeps its quiet hours and never redraws between 23:30 and 06:00. Redraws outside these hours are not counted and neither is their time. Wake counts per hour are unchanged. A reference with no redraw, or a window with no active hour, is refused, not judged.
- This refines the counts check only. The fall comparison (overlap with the predicted range, or below the reference by the half-widths) is unchanged, and so are the committed prediction and the costs file it records.

### The way back

Choose Off in the companion's redraw period list and save. The next check shows the newest picture. A settings change (theme, layout, mode) is shown within one check interval whatever the period.

## Measured

Both frames are judged demonstrated, each against its own reference and prediction, with `wakeclaim_regime.py judge` over one export per frame (`hardware/logs/redraw-period-frame-a-export.jsonl`, `hardware/logs/redraw-period-frame-b-export.jsonl`). The judge outputs are committed as written (`hardware/logs/redraw-period-judge-frame-a-output.txt`, `hardware/logs/redraw-period-judge-frame-b-output.txt`, and the matching `.json`).

| Frame | Window (UTC) | Predicted (mV/h) | Observed (mV/h) | Reference (mV/h) | Wakes per daytime hour | Redraws per active hour | Verdict |
|-------|--------------|------------------|-----------------|------------------|------------------------|-------------------------|---------|
| 13.3 inch (a) | 2026-12-07 21:28 to 2026-12-09 21:28 | 0.173 (0.135 to 0.358) | 0.021 (-0.004 to 0.047) | 0.483 | 11.89 | 1.03 | demonstrated |
| 7.3 inch (b) | 2026-12-07 22:42 to 2026-12-09 22:42 | 0.216 (0.166 to 0.428) | 0.202 (0.176 to 0.227) | 0.753 | 11.93 | 0.93 | demonstrated |

Frame a is demonstrated by the fall being below the reference by more than the two half-widths; its observed range sits below the predicted range and does not overlap it. Frame b is demonstrated by both rules. These are relative voltage-based estimates, not currents, and they carry no charge figure and no autonomy in months.

What happened in the windows, so the record is complete:

- The 7.3 inch frame first ran with quiet hours switched on by mistake, so it did not wake from about 23:03 to 23:36 Paris on 2026-12-07. Its window was restarted at its first normal wake after the restart (22:42 UTC), and the same setting was judged from there.
- The 13.3 inch frame kept its quiet hours (23:30 to 06:00 Paris) for the whole window, as predicted, so it did not wake for about 6 h 25 min each night.
- Both frames ran fw-v1.2.2 throughout the test windows, and fw-v1.2.1 throughout their reference windows. The comparison to the reference therefore also carries that firmware difference; the prediction does not depend on it.
- On 2026-12-09 at 20:24 UTC a deploy moved the 13.3 inch frame's history from the legacy single-frame file to its own per-frame file. Wakes went on every 5 min without a gap; the export was read from the new file.
- The export of the 7.3 inch frame starts on 2026-12-02 so that it holds its whole reference window.
- Two more deploys ran during the windows (2026-12-08 20:41 UTC and 2026-12-09 12:29 UTC) and shipped other work; the wakes stayed every 5 min on both frames and no redraw pattern changed at those times.
