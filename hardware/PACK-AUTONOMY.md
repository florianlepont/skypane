# Pack autonomy: relative comparison per wake interval, and what is still missing

The plain-French reading for the owner is `hardware/PACK-AUTONOMY-FR.md`. The tool is `hardware/autonomy.py` (parameters in `hardware/autonomy-params.json`, tests in `hardware/test_autonomy.py`); its verbatim outputs are `hardware/logs/autonomy-output.txt` and `hardware/logs/pack-curve-top-output.txt`. Every figure below is a relative estimate from voltage slopes, not a current measurement. The rated 10000 mAh and 3000 mAh are labels printed with the packs, not measurements, and no figure here comes from a rated discharge curve.

## What is stated now

The table compares wake intervals with one another, relative to the measured 5 minute regime, with a range on every row. It cannot yet answer how many months a charge lasts: that needs the time to empty of one full discharge of this pack, which does not exist yet (see "Pending data").

Frame a is the 13.3 inch frame (10000 mAh pack, rated, not measured; quiet hours 23:30 to 06:00 Paris). Frame b is the 7.3 inch frame (3000 mAh pack, rated, not measured; no quiet hours). The tables below are frame a, quoted from `hardware/logs/autonomy-output.txt`; frame b is in the same file and its factors differ from frame a's by at most 0.7. A factor of 2 reads "the battery should last twice as long as at 5 minutes"; below 1 it reads "less long".

Wake interval (check and redraw at the same interval), relative estimate:

| Wake interval | Run on an instrumented frame | Factor vs 300 s (range, widened where flagged) |
|---|---|---|
| 60 s | yes (wake costs; its redraw share was not, see below) | 0.46 (0.28 to 0.79) |
| 300 s | yes, the reference | 1.00 |
| 600 s | no | 1.76 (1.27 to 2.35) |
| 900 s | no | 2.59 (1.57 to 3.65) |
| 1800 s | no | 5.17 (2.06 to 8.43) |
| 3600 s | no | 10.35 (2.45 to 19.10) |

Check interval 5 minutes with a longer redraw interval (the redraw-period setting), relative estimate:

| Redraw interval | Run as this pair | Factor vs 300 s (range) |
|---|---|---|
| 15 min | no | 2.22 (1.53 to 2.90) |
| 30 min | no | 3.66 (2.04 to 5.08) |
| 1 h | no | 5.42 (2.46 to 8.14) |
| 2 h | no | 7.13 (2.74 to 11.64) |
| 3 h | no | 7.97 (2.85 to 13.58) |
| 6 h | no | 9.03 (2.97 to 16.30) |
| 12 h | no | 9.68 (3.03 to 18.12) |

Check interval 60 s with redraw interval 1 h: yes, run on both frames; 1.76 (1.16 to 2.73). The days column of the tool reads "pending (needs the time to empty of a full discharge)" on every row.

How a range is made. For each row the tool takes the smallest and the largest factor over the ends of every parameter's range (the standing fall, the check wake cost, the redraw wake cost, and the redraw share of the wakes), then, for a regime never run on an instrumented frame, divides the low end and multiplies the high end by a stated width. The widths are 1.2 (600 s), 1.3 (900 s), 1.5 (1800 s), 1.7 (3600 s) and 1.15 for a pair. They are assumptions: they grow with the distance from the measured 5 minute regime and were not derived. The owner asked for wider ranges on intervals never measured, not for a particular width. Why these rows are wider:

- no window on an instrumented frame ran at this interval;
- TLS session resumption after a long sleep is untested;
- the sleep timer runs about 0.5 percent short, measured only at 60 s and 300 s;
- the redraw share at this interval is assumed, not observed (83 to 88 percent of daytime wakes at 5 min / 5 min is measured; near 1 from 900 s up is assumed from the owner-reported fact of 2026-11-03 that a plane can pass about every 30 s);
- for a pair, the pair itself never ran, although both kinds of wake were measured at 60 s and 300 s checks.

The 60 s row is flagged measured because the cost of a wake was measured at 60 s checks. The redraw share at a single 60 s interval was not (the measured 60 s regimes held redraws back to 5 min or 60 min), so that row's share carries a wide range, 0.19 to 0.55.

The only rows that can be set against a measurement are the 60 s check with 1 h redraw: the observed fall of the 5 minute regime over that regime's fall is 0.483 / 0.212 = 2.28 on frame a and 0.753 / 0.627 = 1.20 on frame b (arithmetic on the committed outputs, `wake-interim-2026-12-06-frame-{a,b}-rates-*-output.txt`), and the table says 1.76 (1.16 to 2.73) and 1.66 (1.09 to 2.56). Both observed values lie inside the range.

### Known limits of the ranges

- **The costs reproduce the windows they were fitted on poorly.** The tool prints, under the table, the drain the costs predict for each of the three measured windows against the observed fall: predicted over observed is 0.74, 2.44 and 1.81 on frame a (the 5 minute window is overpredicted by about a factor 1.8). The ranges of the table carry the ranges of the costs and of the redraw share only; this model error is on top of them, so a factor is less certain than its range says.
- **A mV of fall is not a fixed amount of charge along the curve.** Over the observed top part of the pack's curve (below) the voltage fell 265 mV while the costs predict 681 mV of fall (range 557 to 891). The windows the costs were fitted on lie at different voltages, so ratios of voltage slopes taken at one voltage may not hold at another. The table assumes the ratio of drains holds over the whole discharge; this is an assumption, not a result.
- **The standing draw is bounded only from above** (0 to 0.1457 mV/h on frame a). It decides most of the width at the long intervals: at 900 s it moves the factor more than any other fitted parameter (2.59 to 2.13 between its ends), and at 3600 s it alone moves the factor from 10.35 to 4.59.

## The observed top part of the pack's curve

From `hardware/logs/pack-curve-top-output.txt`: the 13.3 inch frame's rows from the full history export of the 10000 mAh pack (`hardware/logs/pack-10000-full-history-export.jsonl`, 19878 rows, 2026-11-11 to 2026-12-07, filter and uncertainty in its `.sha256` record), since 2026-11-13T00:00:00Z. The rows before it hold the charge of 2026-11-12 and its relaxation and are left out; the export has no later charge. Voltage is the hourly median, quiet hours left out, against cumulative relative use in mV of fall the fitted costs predict (check wakes and redraw wakes counted by the frame itself, standing fall per hour), with its range. A selection of rows, relative estimate:

| Hour (UTC) | Median mV | Cumulative relative use (range) |
|---|---|---|
| 2026-11-13 05:00 | 4128 | 1.3 (1.0 to 1.7) |
| 2026-11-16 18:00 | 4062 | 84.9 (67.3 to 115.3) |
| 2026-11-20 18:00 | 4024 | 190.2 (152.1 to 255.2) |
| 2026-11-24 18:00 | 4018 | 344.1 (280.0 to 449.3) |
| 2026-11-28 18:00 | 4008 | 498.7 (408.5 to 644.1) |
| 2026-11-30 06:00 | 3980 | 546.8 (448.4 to 705.9) |
| 2026-12-01 12:00 | 3919 | 588.6 (482.5 to 759.7) |
| 2026-12-02 18:00 | 3894 | 617.0 (504.8 to 798.6) |
| 2026-12-06 05:00 | 3868 | 661.3 (540.4 to 863.9) |

The curve is steep at the start (4128 to 4062 mV), nearly flat from about 4024 to 4008 mV over some 310 units of use, then falls about 115 mV over about 120 units (4008 to 3894 mV), and flattens again. The tool does not fit this or extrapolate below the lowest observed voltage (3862 mV); the total use down to the 3300 mV park is unknown until a full discharge. Hours within 3 h after a restart or firmware change are marked (16 hours), and a rise above 30 mV in one hour would mark 24 hours and start a new segment (none occurs after the start). 51 wakes whose record could not be joined are counted as unknown and left out.

## Per-wake cost sources

In this order:

1. **Device-reported awake seconds per wake class** (direct): about 1.4 s for a wake without redraw and 33.5 s and 37.7 s for a redraw wake on the two frames (`hardware/WAKE-ENERGY.md`, "Baseline"). These are durations, not charge.
2. **The relative costs of the rates windows** (`hardware/wake-relative-costs.json`, each value with its range and the committed output line it comes from): a redraw wake costs about 12 times a check wake (range 9.6 to 14.5) and the standing fall is 0 to 0.1457 mV/h on frame a. The autonomy tool reads them from that file; it does not copy them.

The old 3000 mAh pack's aggregates are not used to make a number for this pack, and the old pack's rated discharge curve is never applied to it: the tool does not read a discharge curve, and a test changes the curve and checks that the output does not move. The rated capacities stay labels. A uniform awake current would give a redraw to check cost ratio of about 26 against about 12 from the slopes; that disagreement is one reason no charge figure is given.

## Method

The drain of a regime is the standing fall plus the cost of each check wake and of each redraw wake, per hour, computed by `relative_rate()` in `hardware/wakeclaim_regime.py`, the function the redraw-period prediction also uses. Autonomy at an interval T is the time to empty at a reference regime times the ratio of drains (reference over T). This needs no mAh once one full discharge has been observed: that discharge supplies the reference time to empty, and the table then turns every factor into days with `python3 hardware/autonomy.py table --frame a --t-ref-days D [--t-ref-interval S]`. It is not run in this work, and no committed output uses it. The assumption behind it is that the charge a wake costs does not change along the discharge.

## Pending data

What is still needed, and nothing else:

- (a) **a mAh anchor**: the time to empty of a full discharge of this pack, the run planned with the battery validation work and shared with it;
- (b) **the pack's voltage below about 3870 mV down to the 3300 mV park** (the observed curve ends at 3862 mV);
- (c) **instrumented windows at 900 s and 3600 s**, so that those rows can leave the widened group;
- (d) **the standing draw**, bounded only from above today (about 1 mA from the old pack and 0 to 0.1457 mV/h here); a window long enough at a long interval would bound it from below.

The 7.3 inch frame's 3000 mAh pack has no anchor at all and stays relative.

## Status

The model check on the replacement pack closes with relative comparisons per wake interval, with ranges and no number of months, recorded as pending data with this reason. This is the closure the owner agreed on 2026-11-03 and confirmed in the answer of 2026-12-07. It can become a number of days only once (a) exists, by running the tool with `--t-ref-days`, which is not done in this work.
