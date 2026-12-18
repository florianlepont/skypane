# Wake energy

Every figure in this document is an energy estimate from voltage and timing, or a duration reported by the device. None is a current measurement. Battery ratings and the voltage-to-charge curve are not measurements either.

## Telemetry contract

The frame reports how long each phase of a wake took. It sends this in one request header, `X-Wake-Stats`, on `GET /device/v1/display`. There is no second request.

### Header grammar

The value is a semicolon-separated `key=value` list that starts with `v=1`, for example `v=1;seq=812;bt=420;wf=1900;att=1;p_seq=811;p_aw=1480;p_rq=310;p_dl=0;p_dr=0;p_sp=0;p_tls=650;p_rd=0;p_out=ok`.

| Key | Meaning | Unit | Bound |
|-----|---------|------|-------|
| v | format version, validated, not stored | none | must be 1 |
| seq | boot counter of this wake (NVS) | count | 0 to 4294967295 |
| bt | app start to Wi-Fi start | ms | 0 to 3600000 |
| wf | Wi-Fi connect plus time sync | ms | 0 to 3600000 |
| att | Wi-Fi attempts | count | 0 to 16 |
| p_seq | boot counter of the previous wake | count | 0 to 4294967295 |
| p_aw | previous wake, total awake time at sleep entry | ms | 0 to 3600000 |
| p_rq | previous wake, display request | ms | 0 to 3600000 |
| p_dl | previous wake, image download | ms | 0 to 3600000 |
| p_dr | previous wake, panel draw | ms | 0 to 3600000 |
| p_sp | SPI transfer inside the draw (timer reads only) | ms | 0 to 3600000 |
| p_tls | previous wake, first TLS connect | ms | 0 to 3600000 |
| p_rd | previous wake redraw: 0 no draw, 1 drawn, 2 deferred | code | 0 to 2 |
| p_out | previous wake outcome: `ok` or the failure step; lowercase letters, digits, hyphen, 1 to 16 characters | token | token |

The `p_` keys describe the previous wake because the device writes them in RTC memory just before deep sleep and sends them on the next wake.

The whole value is at most 192 bytes. The worst case with every field at its bound is 173 bytes. The cap is `WAKE_STATS_MAX_BYTES` in `server/wake_stats.py` and `FP_WAKE_STATS_MAX_LEN` in `firmware/main/wake_telemetry.h`; a check compares the two.

Any violation (unknown key, duplicate key, out-of-range value, bad token, unknown version, oversize) makes the server ignore the whole header and store NULL in every wake column. The battery reading and the other telemetry are still stored.

### Stored columns

Thirteen nullable columns on `device_health`, one row per wake. They are added by a guarded `ALTER TABLE ADD COLUMN` at schema initialisation; a "duplicate column name" error from a concurrent process counts as already migrated.

| Header key | Column | Type |
|------------|--------|------|
| seq | wake_seq | integer |
| bt | boot_ms | integer |
| wf | wifi_ms | integer |
| att | wifi_attempts | integer |
| p_seq | prev_seq | integer |
| p_aw | prev_awake_ms | integer |
| p_rq | prev_request_ms | integer |
| p_dl | prev_download_ms | integer |
| p_dr | prev_draw_ms | integer |
| p_sp | prev_spi_ms | integer |
| p_tls | prev_tls_ms | integer |
| p_rd | prev_redraw | integer |
| p_out | prev_outcome | text |

### Export keys

The read-only battery-history export returns eighteen keys per row: the five existing keys followed by the thirteen column names above. All are always present and null when absent. Before the columns exist (before the first migration after a deploy) the export falls back to the five existing keys and does not fail.

### What NULL means

NULL means unknown, not zero. It appears when the frame sent no header (older firmware), when the header was rejected, or when the wake had no previous record.

### Gap after an OTA

After a successful over-the-air update the firmware restarts without entering deep sleep. The update wake's own record is never written, and RTC memory is reinitialised. The next wake therefore sends no `p_` keys, and its `seq` need not follow the previous row's `seq` by one, because every app start increments the counter. Readers treat a missing `p_` block or a gap in `seq` as unknown wakes, never as an error and never as zeros.

## Model

`hardware/wakemodel.py` estimates what one wake costs from a battery-history export. It reads the export, joins each row's previous-wake fields to the previous wake by sequence number, and classifies every wake from the device-reported fields (never from the time between rows): no-change (`p_rd=0`, outcome `ok`), redraw (`p_rd=1`), deferred (`p_rd=2`), failed (any other outcome with `p_rd=0`) or unknown. A row without a previous-wake block, a block that names another sequence number, and a jump in sequence numbers all make the wakes concerned unknown. They are never guessed and never counted as zeros.

The export is cut into consecutive segments (48 h by default) after the first 24 h are ignored. Each segment gives the charge used, from the fall of the rated-curve charge fraction between two median end points (12 h windows, quiet-hour polls left out, the same curve and quiet-hour test as `logtools.py`), the hours between those end points, and the count of no-change and redraw wakes between them. A segment that starts above 4000 mV (the uncalibrated part of the curve), has fewer than 5 non-quiet polls in an end window, or has more than a quarter of its wakes unknown, deferred or failed, is dropped and reported.

Three unknowns are fitted by exact non-negative least squares:

    charge used (mAh) = standing_mA x hours + no_change_mAh x no-change wakes + redraw_mAh x redraw wakes

None of the three is ever printed negative. A standing draw near zero is a result, not a refusal: it is always printed as an upper bound ("at most N mA, 95 percent upper bound") with the best fit shown only as "may be zero".

### Run

    python3 hardware/wakemodel.py fit EXPORT --capacity-mah N [--out FILE.json]

`--capacity-mah` is the pack rating, not a measurement. Exit code 0 is a fit, 2 is a refusal, 1 is a usage or file error. `--out` writes a deterministic JSON report (sorted keys, no run time, no absolute path).

### Device filter

An export can mix devices (the owner frame has `wake_seq` around 21000 to 22000, a second device is below 1000). `fit` and `rates` take `--seq-min`, `--seq-max`, `--since` and `--until` (ISO 8601; a time without an offset means UTC; `--since` is inclusive, `--until` exclusive). As soon as any of the four is given, a row with no integer `wake_seq` is dropped, because it cannot be placed on a device. Each dropped row is counted once and the output prints "device filter: kept N of M rows; X outside the wake_seq range, Y with null wake_seq, Z outside the time range". A filter that leaves no row is a refusal; a bad time or an inverted range is a usage error (exit 1). Without a filter option nothing changes: same output, same JSON.

### Refusals

The tool refuses, prints the reason and "No wake energy figure is given.", and still prints the device-reported awake-time breakdown (a direct measurement) when:

| Reason | Default limit |
|--------|---------------|
| no row carries per-wake fields | none |
| too few usable segments | at least 6 |
| the redraw share barely varies across segments | spread of at least 0.15 |
| the design is ill-conditioned (hours and wake counts nearly proportional) | scaled condition number at most 100 |
| the redraw wake energy is not resolved above zero | 95 percent range above zero |
| the implied mean current during awake time conflicts with the reported timing | at most 500 mA no-change, 200 mA redraw |

Each reason names what would separate the unknowns. With one check-in interval, hours and wake counts are exactly proportional, so a baseline needs a window at another interval, or a period with a different redraw share. A baseline of at least 14 days at one interval gives six 48 h segments; a second window at another interval is likely needed as well. The limits can be changed with flags, and the output states them.

### Reading the output

The ranges are approximate 95 percent ranges from the unconstrained least-squares covariance and a t table; they ignore curve and capacity error. The implied current is the fitted energy divided by the device-reported mean awake time; it is a plausibility check on the fit, not a measurement. Every output states that the figures are energy estimates from voltage and timing on a rated capacity, not current measurements.

### What was not fittable before

The aggregates of the old-pack runs could not be fitted: a three-parameter solve on them (the researcher's arithmetic on rough inputs) gave negative coefficients, which are not physical. They also carry no per-wake fields, so the tool refuses the committed old-pack export with "no per-wake telemetry in this export".

### Release notes

The firmware release that starts this telemetry carries instrumentation only:

- One new request header, `X-Wake-Stats`, on the existing display request.
- A small record kept in RTC memory across deep sleep (it is not written to flash).
- No behavioural change: the picture, the wake interval, hash-skip, quiet hours, display-off and the battery-critical overrides are untouched.
- No extra request, no extra flash write and no added delay. The panel code gains two timer reads and nothing else.

Not yet established: the firmware has not been compiled for the target in the authoring environment, so the container build in CI must be green before a version is tagged, and the on-target cost of the additions is unmeasured. The first wake after an update has no `p_` keys (see "Gap after an OTA").

Rollback: the previous release stays offerable from the Update page, above the version floor. Scheduling it again is allowed; the refusal of a lower build number applies at publish time only. The frame still refuses any install at or below 3500 mV. The owner steps, in French, are in `hardware/WAKE-ENERGY-FR.md`.

### Fixtures

`hardware/fixtures/wakemodel-synthetic.jsonl` and `wakemodel-collinear.jsonl` are synthetic. The truth values (standing draw, no-change and redraw energy, pack rating) are in the builder in `hardware/test_wakemodel.py`, which also regenerates both fixtures and `wakemodel-synthetic-output.json` byte for byte in a test. `python3 hardware/wakemodel.py selftest` runs the tool on the two fixtures.

The relative mode has three more synthetic fixtures, written by the generator `build_rates_export` in the same test file (its docstring gives the generator rules; the truth is s = 0.05 mV/h, C = 0.01 mV per check, R = 0.06 mV per redraw): `wakemodel-rates-3regime.jsonl` (three regimes at two check intervals, a power-on and a firmware change inside windows a and b), `wakemodel-rates-collinear.jsonl` (one check interval, three redraw cadences, which the tool refuses) and `wakemodel-two-device.jsonl` (the 3-regime rows mixed with a second device and rows without `wake_seq`, for the device filter). A test reproduces each file byte for byte.

## Relative mode

`python3 hardware/wakemodel.py rates` is for the case where `fit` has to refuse: the battery sits above 4000 mV, where the rated curve is uncalibrated, and no rated capacity is trusted. It compares regimes by the slope of the raw voltage. It takes no capacity and uses no curve.

    python3 hardware/wakemodel.py rates EXPORT --window NAME=START,END [--window ...] [--reference NAME] [--out FILE.json]

### What it computes

For each window (a regime held for 24 to 72 h):

- usable hours: UTC hours holding at least 3 polls (`--min-hour-polls`), outside the quiet window and outside the restart exclusion;
- each usable hour is one sample: the median voltage of its polls at the median time of those polls (the median blunts the whole-millivolt quantisation);
- the voltage fall in mV per hour, from an ordinary least-squares line through those samples, with an approximate 95 percent range;
- check wakes and redraw wakes per hour, from the device-reported previous-wake fields. A check is a wake with no panel draw (no-change, deferred or failed), a redraw is a wake that drew. The time base is wall-clock time with the quiet hours included, because the battery drains through them; the quiet window only leaves polls out of the voltage samples. Unknown wakes are counted, printed and left out;
- the median voltage of the usable polls.

A restart (a `boot_reason` other than a timer or button wake, or a change of `fw_version`) excludes `--reset-hours` (3 h by default) after it from that window, and the excluded hours are printed.

With three or more windows the tool solves, by the same exact non-negative least squares as `fit`:

    fall (mV/h) = s + C x checks per hour + R x redraws per hour

`s` is in mV per hour (the standing draw), `C` and `R` are in mV per wake. It also prints R/C and R over the fall of the reference window (the first window unless `--reference` says otherwise), each with an approximate 95 percent range. The ranges propagate the per-window slope errors through the unconstrained least-squares map; with three windows the solve has no spare degrees of freedom, so they ignore model error.

### Refusals

Exit code 0 is a solve, 2 is a refusal (with the reason and the data that would fix it), 1 is a usage or file error. The tool refuses when:

| Reason | Default limit | What fixes it |
|--------|---------------|---------------|
| fewer than three windows | 3 | more regimes, each held 24 to 72 h |
| a window has too few usable hours | at least 24 (`--min-usable-hours`) | hold the regime longer, or fewer restarts |
| the median voltages of the windows are far apart | within 60 mV (`--band-mv`) | windows closer in time or voltage |
| a slope is not resolved (its range is wider than its value) | none | a longer window |
| the design is rank-deficient or ill-conditioned | condition number at most 100 (`--max-condition`) | a window at another check interval |

The 60 mV band keeps the windows on one part of the curve, where a slope in mV per hour means roughly the same thing. It is an option, and the band in force is printed in the Inputs of every output. Consecutive 48 h windows can drift past it as the battery falls; widening it is allowed and is visible in the output.

### What two windows give

With exactly two windows the tool prints both falls, their ratio with an approximate 95 percent range, and says that C, R and the standing draw cannot be separated. It exits 2.

### Windows at one check interval cannot be separated

If every window uses the same check interval, every wake is either a check or a redraw, so checks plus redraws per hour is the same in all windows. The standing draw, the check cost and the redraw cost then cannot be told apart: the three-window solve is rank-deficient and the tool refuses it. What such a schedule supports is each window's slope and the ratio between two windows. Separating the three needs a window at another check interval, for example the 60 s experiment cleared so that the frame wakes every 5 minutes and redraws at every wake.

### Reading the output

Every output states that these are relative voltage-slope comparisons on the rated, uncalibrated top-of-charge region of the curve, in mV per hour, and that they are not mAh and not a current measurement. A slope says which regime drains faster and by what ratio; it does not say how much charge a wake costs.

### The owner's two windows

The owner confirmed two windows, both at a 60 s check interval:

| Window | Regime | Period |
|--------|--------|--------|
| 1 | check 60 s, redraw 5 min | from 2026-11-15T07:55Z, 48 h |
| 2 | check 60 s, redraw 60 min | from about 2026-11-17T08:00Z, 48 h |

A third window is a requirement for separating the three unknowns, not an agreed schedule. If wanted, a window at another check interval (see above) supplies it. An earlier stretch (check 60 s, redraw 15 min, 2026-11-13T17:45Z to 2026-11-15T07:55Z) exists in the export and can be added as a further window at the same check interval; it adds a slope, not separation.

Points to handle in the data: the first hours after the 2026-11-12 charge are relaxation, so windows start later; firmware versions changed on 2026-11-15 at 11:19, 13:33 and 14:51 UTC, and the restart exclusion removes those hours when `fw_version` changes (or pick windows on one version); the second device is filtered out with `--seq-min` and `--seq-max`. Example for window 1 against window 2, once window 2 has run:

    python3 hardware/wakemodel.py rates EXPORT.jsonl \
        --seq-min 20000 --seq-max 30000 \
        --window w1=2026-11-15T07:55Z,2026-11-17T07:55Z \
        --window w2=2026-11-17T08:00Z,2026-11-19T08:00Z

With two windows this exits 2 by design and prints the two falls and their ratio.

## Baseline (interim, December 2026)

Source: exports of two frames downloaded by the owner on 2026-12-03 and 2026-12-06, committed under `hardware/logs/wake-interim-*` with the tool outputs verbatim. Windows are the owner's regime periods, three per frame (check 60 s with redraw 5 min, check 60 s with redraw 60 min, then 5 min / 5 min without the experiment). Every figure is an estimate from voltage and device-reported timing, not a current measurement; the rated capacities (3000 and 10000 mAh) are not measurements.

Device-reported awake time, mean: no-change wake 1.4 s on both frames; redraw wake 33.5 s on the first frame (draw 31.2 s) and 37.7 s on the second (draw 32.6 s, SPI 3.5 s).

Voltage fall (mV/h): first frame 1.25, 0.63, 0.75; second frame 1.62, 0.21, 0.48 over the three periods. With a widened voltage band (80 and 100 mV, printed in the outputs) `rates` gives a redraw wake about 11 to 12 times a check wake (ranges 9.6 to 14.5) on both frames. The fitted costs reproduce the windows poorly and the ranges ignore model error, so this is an order of magnitude, not a result. `fit` (mAh) refuses on both frames: it needs six 48 h segments at one interval.

Redraw share of daytime wakes (06:00 to 23:30 Paris): 83 to 88 percent at 5 min / 5 min, 19 percent at check 60 s with redraw 5 min, 2 percent at redraw 60 min. At a 5 minute cadence almost every daytime wake finds a new image; this does not show a plane every 30 s.

Gap hypothesis (the gap between wakes minus the configured sleep as awake time): the gap minus device awake time minus sleep is about -0.5 s per 100 s of sleep (median -1.4 s at 300 s on both frames; between -0.3 and +0.4 s at 60 s). The sleep timer runs about 0.5 percent short, which fits the earlier hypothesis; time outside the app's own clock is at most a fraction of a second at 60 s. Not tested at 900 s and 3600 s.

## Claim rules

These rules were fixed before any reduction was built. A reduction stays on only if it is demonstrated under them; a reduction that does nothing is switched off again. No figure below is a current measurement: every claim is on a device-reported duration or on a voltage slope.

### What is judged together

Three changes to the frame are judged as one bundle: the compressed image, the cached Wi-Fi channel (channel only, never the access point's address) and a cheaper panel wait. They ship in one firmware release and are measured once. The verdict is global: a change that does nothing stays on with the others, its effect on its own is never attributed, and if the bundle as a whole is not demonstrated all three are switched off again in a settle release.

The redraw period (a short check interval with a long redraw interval, server and companion only, default off) changes the number of redraws and would hide the other effects, so it is tested apart, before the bundle, and its window never overlaps the bundle window on the same frame. Its outcome decides only the redraw-period setting.

Static IP is not built: the owner dropped it on 2026-12-07.

### Duration comparison

    python3 hardware/wakeclaim.py duration EXPORT --pre START,END --post START,END \
        --metric {p_aw,wifi_ms} [--frame {13.3,7.3} | --d-min-ms N] [--out FILE]

It compares two windows of one export on a device-reported duration: the awake time of redraw wakes (`p_aw`, from the previous-wake record of the next row) or the Wi-Fi time of every wake (`wifi_ms`). The download, draw and SPI medians are printed but never decide.

| Element | Rule |
|---------|------|
| Window | at least 48 h, at least 100 redraw wakes (`p_aw`) or 200 wakes (`wifi_ms`) |
| Left out and counted | wakes within 3 h after a firmware change or a restart that is not a timer wake |
| Same regime | the median gap between polls within 5 percent and the daytime redraw share (06:00 to 23:30 Paris) within 10 percentage points; otherwise the tool refuses |
| Demonstrated | `median(reference) - median(test) >= max(3 x SE, minimum effect)`, `SE = 1.2533 x sigma x sqrt(1/n_reference + 1/n_test)`, `sigma = 1.4826 x MAD(reference)` |
| Minimum effect | `p_aw`: 1000 ms on the 13.3 inch frame, 300 ms on the 7.3 inch frame; `wifi_ms`: 50 ms. Each is at least five times the day-to-day wander of the daily medians and at least the smallest worthwhile saving |
| Failure share | the share of wakes that did not end `ok` may not exceed the larger of twice the reference share and the reference share plus one percentage point |
| New failure outcome | no failure outcome may appear that the reference sample lacks |
| Retry share | the share of wakes that needed more than one Wi-Fi attempt may not exceed the reference share plus one percentage point |
| On-glass check, behaviour suites | the owner's check of the first refreshes and the green hash-skip, quiet-hours, display-off, battery-critical and freeze-list suites are recorded outside the tool |

Exit code 0 is a verdict (`demonstrated`, `not demonstrated` or `rejected`: any breach above gives `rejected`), 2 a refusal (a window too short, too few wakes, a different regime, or an export that cannot be read as wakes), 1 a usage error. A refusal is not a verdict and counts as not demonstrated. `--out` writes JSON that is byte-identical on two runs. The functions behind it take two lists of wakes, so the same statistics apply to the two arms of one interleaved window.

On the committed export of the 13.3 inch frame the two halves of 2026-11-28 to 2026-12-06 give `not demonstrated`.

### Telemetry cost check (DIAG-05)

    python3 hardware/wakeclaim.py bound EXPORT --pre START,END --post START,END \
        --metric {p_aw,p_aw_check,wifi_ms} [--out FILE]

The other direction from the duration comparison: it checks that a release did not make a device-reported duration longer than the owner accepted for the `X-Diag` telemetry (owner's decision of 2026-12-08). It reads the same windows, leaves out the same wakes after a firmware change, and refuses on the same rules (each window at least 48 h, at least 100 redraw wakes for `p_aw` and 200 wakes otherwise, same regime). `p_aw_check` is the awake time of no-change wakes, the one most sensitive to a longer request.

| Element | Rule |
|---------|------|
| Statistics | median and 95th percentile (nearest rank) of each window, and their rise `(post - pre) / pre` |
| Within | median rise at most 5 percent and 95th-percentile rise at most 10 percent |
| Exceeded | either rise above its bound |
| Rejected | any of the guard rails G1 to G3 above breached |

Run it for `p_aw`, `p_aw_check` and `wifi_ms` on each of the owner's frames, the pre window being the 48 h before the update and the post window the 48 h after it. With one day of observation before promotion (owner's decision of the same day), the post windows close after the promotion; an `exceeded` or `rejected` verdict on either frame pauses the release.

### Energy comparison

The panel wait cannot change the device-reported draw time, which is set by the panel controller, so its effect can only show in the voltage fall. The bundle is therefore compared with the days interleaved: the bundle acts on odd UTC days and not on even days, by one runtime switch for the three changes. Per arm, the voltage fall is the pooled within-day slope of hourly medians; polls within 1 h of a day boundary, the 3 h after a restart and the 24 h after a charge are left out; the voltage stays within 30 mV in every day. The energy comparison is demonstrated if the 95 percent range of the difference of the falls (off minus on) excludes zero and the difference is at least 10 percent of the fall with the bundle off. The smallest effect this can resolve in 96 h is about 25 to 30 percent of the fall on the 13.3 inch frame and 15 to 20 percent on the 7.3 inch frame; that is an assumption, not a result.

### Bundle claim, per frame

- Interleaved by default: both arms share the same weeks, traffic, weather and battery level, so one window gives one clean comparison of the bundle on against off. The window starts 3 h after the bundle's firmware version first appears on the frame, holds at least four usable 24 h days (two on, two off), is extended day by day until the minimum counts are reached, and is capped at 14 days. The check interval, the redraw period and the quiet hours stay constant, and no charge is planned inside.
- Three components, each with its own threshold fixed in advance: the duration comparison of redraw wakes, the duration comparison of Wi-Fi time, and the energy comparison. A component short of its counts at the cap is refused and the verdict rests on the others.
- Any breach of the failure share, the new failure outcome, the retry share, the on-glass check of the first three refreshes, the behaviour suites, a draw longer with the bundle on by more than 0.3 s, or a watchdog or panic reset in the window gives `rejected`; so does a component that is worse with the bundle on by at least its own threshold.
- Otherwise the bundle is `demonstrated` if at least one of the three components is demonstrated, and `not demonstrated` if none is. The chance of a wrong "demonstrated" under this union rule is at most about 3 percent (arithmetic, not a measured rate), and it is accepted.
- Only if the interleaved form cannot be released is a sequential form used (a pre window of at least 48 h under the previous release against a post window of at least 48 h from 3 h after the install, same regime). That is decided before the release, never after seeing data. The sequential energy comparison on a falling pack is biased towards a saving; the check-only hours of the same window are the control and reduce this bias but do not remove it.
- After the interleaved form a short settle release always follows. If the bundle is demonstrated, the three changes stay on every day; otherwise all three are removed. The settle release measures nothing.

### Redraw-period claim

Before the setting is switched on for a frame, the predicted voltage fall of a 48 h window and its range are written down, computed from the fitted relative costs of a check wake and a redraw wake. It is demonstrated if the observed 95 percent range overlaps the predicted range, or the observed fall lies below the reference window's range by at least the combined half-widths. The counts must also match: redraws per active hour within 10 percent of 3600 divided by the period in seconds, checks per hour within 10 percent of 3600 divided by the check interval. An active hour is an hour of the day in which the frame's reference window recorded at least one redraw, so a frame that never changes image overnight is not expected to redraw then.

### Panel-wait mechanism and the bench check

Two ways of making the panel wait cheaper are built and host-checked: light sleep woken by the panel's BUSY line, and a reduced CPU clock (80 MHz) during the wait. Both default off. Before the bundle release, the owner's bench check on the 7.3 inch frame decides which one the bundle carries. It passes if the owner sees at least three consecutive refreshes correct on the glass, the device-reported draw of every redraw stays within 0.3 s of the frame's baseline median (31.171 s), and no watchdog or panic reset occurs while the frame keeps waking normally for at least an hour. Light sleep is checked first; if it fails the reduced clock is checked the same way; if neither passes the bundle carries no panel-wait mechanism. A failure that points at the compressed image or the channel hint (a download or verify failure, or a glass that keeps the previous picture) stops the bench session and never makes the reduced clock the carried mechanism. If the owner declines the bench session, the bundle carries no panel-wait mechanism.

### Releases and batteries

Each release is the owner's own action with approval at each gate. At most one firmware release is in flight at a time, and none lands inside an open measurement window on that frame without the owner's agreement. The 7.3 inch frame is installed first; the 13.3 inch frame follows only after three correct refreshes on the 7.3 inch frame on a day with the bundle on. An explicit install is offered only when the battery reports at least 3700 mV, and the update is refused at or below 3500 mV. A charge is a break in a window (24 h left out), so a recharge is placed just before an install, never inside a window.

## Bundle of three frame changes

The bundle is the compressed image container, the cached Wi-Fi channel and a cheaper panel wait, shipped in one firmware release and measured once (see "What is judged together"). Every one of them is a Kconfig switch that defaults off, and the release turns them on together. Two ways of making the panel wait cheaper exist, and only one can ride in the bundle; the bench check below decides which.

### Bench check

The owner runs this check on the 7.3 inch frame before the bundle release. Claude writes the steps, reads the export and applies the rule; it builds, signs, flashes and installs nothing. The owner's steps, in plain French, are in WAKE-ENERGY-FR.md, "Partie C".

**Why first.** A panel wait that is wrong shows on the glass (stripes, a half-drawn picture, a stale picture) or as a reset, and the bundle release would carry that into both frames. The 7.3 inch frame is the smaller risk: it is checked alone, on the cable, by the person who can see it.

**When it may start.** All of these hold, and the owner has said go:

- the redraw-period window of this frame is closed and its setting has been in its final state for at least 48 h, so no measurement window is open on the frame;
- the server change that serves the compressed image only to a frame that announces it is online (the bench image announces it); the owner's deploy is the first step if it is not;
- no other firmware release is in flight (no open release pull request, no tag newer than the last published one);
- the CI "Firmware Build" of main is green for both boards.

**Pass rule** (fixed beforehand, the same as under "Panel-wait mechanism and the bench check"). All three:

1. the owner sees three consecutive refreshes correct on the glass: whole picture, right colours, no stripes, no half-drawn image;
2. the device-reported draw of every redraw of the session is within 0.3 s of the frame's baseline median draw (31.171 s);
3. no watchdog or panic reset, and the frame keeps waking normally for at least one hour.

**Order.** Light sleep first. The reduced clock is tried only if light sleep failed for a reason of its own, with the same rule. If neither passes, the bundle carries no panel-wait mechanism. A download or verify failure, or a glass that keeps the previous picture, is a defect of the compressed image or of the channel hint, not of the mechanism: the session stops, the bundle waits for the fix, and such a failure never makes the reduced clock the carried mechanism. If the owner declines the check, the bundle carries no panel-wait mechanism.

**Build.** The bench image is the dev profile of the second board, built with `SKYPANE_BENCH_PANEL_WAIT=light-sleep` (then `reduced-clock`). That option selects the mechanism, the compressed image and the channel hint, and sets the shared day switch to "on every wake", so the check does not depend on the UTC day. The image is built from a clean, separate clone of main without tags, with a local tag equal to the last published firmware tag and the version label `bench1` (light sleep) or `bench2` (reduced clock), so the frame reports for instance `fw-v1.2.2-bench1`. A clone is used because a published tag of that name already points at another commit, and moving it in the owner's own clone would corrupt it; in the separate clone the tag is local to it. The build refuses a tree that is not clean and a HEAD that does not carry exactly the tag.

**Why the frame is not offered an update meanwhile.** The device server offers a frame a release in two ways only (`server/firmware/offer_policy.py`, tested in `stub-server/test_ota_offer.py` and `server/firmware/test_offer_policy.py`): an explicit schedule that the owner made on the Update page, offered to a frame whose reported version differs from the scheduled one; and the recommended release of the hardware type, which is only ever a newer number than the running one. The version ordering ignores the label, so a bench build of the last published number is "not newer" and is offered nothing. So no offer arrives unless the owner has a scheduled update open or a release with a higher number has been recommended; neither exists while the check is allowed to start (no release is in flight), and the owner can cancel a schedule on the Update page. The Update page is looked at before the install, and the frame's update mode stays as it is.

**Signing.** The image is signed on the owner's Mac with the release key, in the pinned container with the network off and the key mounted read-only, as "Local signing for bench images" in `firmware/SIGNING.md` describes, and checked against the committed public key. It is never signed with a bench key: a frame running a bench-key image refuses every release-signed update until a USB reflash. The decrypted copy of the key, if one was made, is deleted right after.

**Cable flash.** `firmware/flash-second.sh` in the dev profile, without `SKYPANE_BENCH_PUBKEY`. It prints the chip MAC, needs it typed back, refuses the live frame by `SKYPANE_LIVE_FRAME_MAC` or `SKYPANE_LIVE_FRAME_PORT` when they are set, verifies the signature against the release key and writes only the files that the build's `flasher_args.json` lists: the bootloader, the partition table, the OTA data and the app. None of them is an NVS or secret partition image, and none of their ranges touches the `nvs` partition (0x9000) or the `secret` partition (0x13000). Before flashing, the owner prints the list and stops if it holds anything else. There is no provisioning step, so the frame keeps its Wi-Fi, server address and enrolment. The console's "Prepare a frame" page is never used here: it erases the main configuration region and writes a new enrolment. The 13.3 inch frame is never connected to the bench computer.

**Server.** The frame stays on the production server, so its wakes appear in the export. This differs from the throwaway-server rule that `SECOND-HARDWARE-BENCH-RUNBOOK.md` wrote for a unit that was not yet in the fleet. The cable stays plugged during the session and the battery charges; that is expected, and it is a break in any battery measurement (24 h left out), which is why the check sits between the redraw-period window and the bundle window.

**What is read.** From the export, for every redraw of the session: the device-reported draw time, the download outcome and the boot reason; and the regularity of the wakes over at least one hour. The reported version shows the bench label while the bench image runs.

**End of the session.** The published release for the second board goes back by cable: its release-signed assets are downloaded from the GitHub Release, laid out in the build directory that `flash-second.sh` reads in the production profile (the flash list is copied from the bench build, the file names are the standard ones) and flashed the same way. The export then shows the published version again. Local copies of the images and the clone are deleted.

**Length.** About 2 h 15 min for one image: 10 to 20 min for the build (not measured), 5 min to sign, 10 min to install, at least 1 h of watching from the first boot (three refreshes inside it, the last two forced by a theme change, which makes the next wake redraw), 15 min to put the release back, and some margin. If the second image is needed, about 1 h 45 min more.

### Bench outcome

The check ran on the 7.3 inch frame on 2026-12-11, with two images built from a clean copy of main, each carrying the three bundle changes together (compressed image, cached channel, panel wait with the 7.3 inch one-tick wait) and differing only in the panel-wait mechanism. Both were installed by cable and followed by the published release put back by cable. The rows are committed unmodified as `hardware/logs/bundle-bench-frame-b-export.jsonl` (41 rows, 09:07:15 to 10:49:54 UTC); every figure below is read from them.

| Image | First bench row (UTC) | Redraws in the rows | Draw time of each redraw | Download | Outcome | Resets | Glass |
|-------|-----------------------|---------------------|--------------------------|----------|---------|--------|-------|
| light sleep, `bench1` | 09:08:13 | 6 (09:09 to 09:23) | 20269 ms five times, 20270 ms once | 99 to 128 ms | `ok` every time | none | the screen stayed on the previous picture, also after a change of the departures look |
| published release, between the two | 09:26:41 | 2 (09:28, 09:29) | 30896 ms, 30897 ms | 670 and 711 ms | `ok` | none | the new picture at once |
| reduced clock, `bench2` | 09:35:15 | 7 (09:40 to 10:32) | 30910, 30911, 30911, 30911, 30916, 30922, 31191 ms | 64 to 122 ms | `ok` every time | none | three refreshes, each forced by a change of the departures look, all correct |
| published release, after | 10:44:23 | 1 (10:49) | 30898 ms | 611 ms | `ok` | none | not looked at |

**Light sleep failed.** Its draw time was the same 20.27 s on every redraw, against about 30.9 s on the published release at the frame's own baseline of 31.171 s, and the glass kept the previous picture. The download and the verification were fine on every wake (outcome `ok`, a download of about 0.1 s), so by the fixed rule the failure is the mechanism's own. The reading of the code is that the busy wait ends after its first 20 s slice while the panel needs about 31 s, so the frame goes back to sleep before the panel has finished; that is an inference from the code and the constant duration, not a measurement of the line. The next image, with the same compressed image and the same channel hint and only the panel wait changed, drew correctly, which agrees with the mechanism and not the other two changes being the cause. The owner's answer on 2026-12-11: the picture did not change.

**Reduced clock passed.** (a) The owner saw three consecutive refreshes correct on 2026-12-11 (whole picture, right colours, no stripes, no half-drawn area); each appeared within about 2 to 5 minutes of the change that forced it. (b) The seven draw times lie between 30910 and 31191 ms; the largest distance to the baseline median of 31.171 s is 261 ms, inside 0.3 s. (c) From the first bench row at 09:35:15 to the last at 10:42:59 UTC (about 67 minutes) every wake has the boot reason `rtc`, so no watchdog, panic or brownout restart, and the wakes follow each other about 5 minutes apart without a gap from 09:46. The `power-on` and `other` rows in the file are the cable installs and are not resets of the firmware.

**Rule applied.** Light sleep first; it failed for its own reason; the reduced clock was then checked the same way and passed. The bundle therefore carries the reduced-clock panel wait, and not light sleep.

**Mechanism carried: reduced clock** (`CONFIG_SKYPANE_PANEL_WAIT_REDUCED_CLOCK=y`).

Limits of this evidence. Only the 7.3 inch frame was tested; the 13.3 inch frame is never connected to the bench computer, so the 13.3 inch panel wait rests on the host tests until the update reaches it, and its first three refreshes are checked on the glass before it counts. The bench shows that the frame still draws completely and wakes regularly, not that energy is saved: no energy figure is read from the session. The pack was on the cable during the session, so those hours are charge hours and are left out of any energy comparison.

### Bundle release

**What the release turns on.** In both board defaults files, and nothing else: the compressed image (`CONFIG_SKYPANE_IMAGE_V2=y`), the Wi-Fi channel hint (`CONFIG_SKYPANE_WIFI_CHANNEL_HINT=y`), the reduced-clock panel wait (`CONFIG_SKYPANE_PANEL_WAIT_REDUCED_CLOCK=y`) and the interleaved day switch (`CONFIG_SKYPANE_LEVER_ARM_INTERLEAVED=y`). The three changes act only on odd UTC days (`floor(unix_time / 86400)` odd); on even days the frame does what it always did. The sequential form, with the day switch left at "on every wake", was not needed: the CI build of the interleaved configuration passed on both boards, so the interleaved form applies. The panel-wait choice is shared by the two boards: the reduced clock is selected on both, but it was bench-checked on the 7.3 inch frame only (see "Bench outcome").

**What changes on each frame.**

- On an odd UTC day the frame announces the compressed image container and accepts a deflate-compressed body, inflates it once the radio is off, checks the length and the CRC and only then draws.
- On an odd UTC day the frame starts its Wi-Fi scan on the channel of its last good join, kept in RTC memory only (never flash, lost at power-on) and without anything that identifies the network or the access point.
- On an odd UTC day the processor is allowed to drop to 80 MHz in slices of at most 20 s while the panel draws, and the clock is put back to its default before the driver goes on.
- At every UTC midnight, while the days alternate, each frame makes one extra redraw, because the served image changes format (compressed on odd days, uncompressed on even days) and a changed image is drawn again. That is one redraw per frame per day, on top of the normal ones, and it is part of the cost of the alternation.
- The install itself costs one install wake per frame.

**Also carried: the diagnostic firmware.** The release is cut from main, so it also carries the diagnostic changes merged since fw-v1.2.2: the diagnostic header sent with every check-in (always on, no switch), the ring that remembers recent failed wakes, and the bench brownout simulation. The owner chose on 2026-12-11 to ship them in this one update together with the three energy changes. Their cost is part of what the bundle verdict measures: the verdict is one verdict per frame for everything the release changes, and there is no separate verdict for the diagnostic work. The diagnostic work acts on every day, so both arms of the interleaved comparison carry it; its cost is therefore never measured on its own and never attributed to it.

**What does not change.** The picture the frame shows, the wake interval, the hash-skip (an unchanged image is still not redrawn), the quiet hours, the display-off behaviour and the battery-critical overrides. The behaviour suites for those (hash-skip, quiet hours, display-off, battery-critical, freeze list) are part of the guard rails below and must be green on the release commit.

**How it is judged.** Once per frame, as one verdict, under the bundle claim above: the redraw awake time (at least 100 redraw wakes per arm), the Wi-Fi time (at least 200 wakes per arm) and the energy comparison, on at least four usable 24 h blocks (two on, two off), extended block by block to the minimum counts and capped at 14 days per frame. The window starts 3 h after the release's `fw_version` first appears on the frame, with one constant regime (check interval, redraw period, quiet hours) and no charge inside. The guard rails are the failure share, the new failure outcome, the retry share, the owner's on-glass check of the first three refreshes on a day with the bundle on, the green behaviour suites, a median draw with the bundle on not longer than with it off by more than 0.3 s, and no watchdog or panic reset in the window; any breach, or a component worse by at least its own threshold, gives `rejected`. Otherwise it is `demonstrated` if at least one component is, and `not demonstrated` if none is. Component figures are facts of the window and are never read as the effect of one change.

**Fallbacks inside the frame.** A compressed image that fails its length or CRC check keeps the last picture and makes the frame ask for the uncompressed image from the next wake on. A stale channel only costs the normal scan, and any disconnect or failed join forgets it.

**Way back.** The frame goes back to the previous release from the Versions page (a voluntary rollback to an older release above the battery floor is allowed, see `firmware/SIGNING.md`), and a frame that cannot start the new release returns to the old one by itself. Nothing is switched off remotely: the three changes are compiled in and active on odd days.

**What follows in every case.** Because the days alternate, a last short update follows whatever the verdict: where the bundle is demonstrated the day switch goes back to "on every wake" and the three changes stay on every day; where it is not demonstrated, rejected, refused or not tested, all three are switched off. That update carries no measurement. Until then, nothing is changed on the frames.

**Release sequence.** The release is the owner's own action at every gate (tag, signing on the Mac, deploy, install). The 7.3 inch frame is installed first and the 13.3 inch frame only after three correct refreshes on the 7.3 inch frame on a day with the bundle on; each install time is read from the export and recorded, and opens that frame's window 3 h later. If anything is wrong on the glass, or a watchdog or panic reset appears, the 13.3 inch frame is not installed and the 7.3 inch frame goes back to the previous release. An explicit install is offered only when the battery reports at least 3700 mV, and the frame refuses an update at or below 3500 mV; a recharge is placed just before an install, never inside a window. The owner's steps, in plain French, are in WAKE-ENERGY-FR.md, "Partie D".

### Bundle outcome

Judged on 2026-12-18 with the data that existed, without a new measurement window, at the owner's request (the frames had to be ready for delivery, and the owner chose to conclude rather than measure again).

**Why the windows are short.** Each frame's window runs on the bundle's release, fw-v1.2.3, from its install (plus the frame's first rows) to the next firmware release, fw-v1.2.6, installed on both frames on 2026-12-14 at about 06:27 UTC for unrelated work. Every later release also carried the alternating days, but each one changed other firmware too, so a window on fw-v1.2.3 alone is the only one the pre-fixed rule accepts. That gives about two and a half days per frame instead of the four usable 24 h blocks the rule needs.

**13.3 inch frame** (`hardware/logs/bundle-frame-a-export.jsonl`, claim output `hardware/logs/bundle-frame-a-claim-output.txt`, report `bundle-frame-a-claim.json`). Interleaved form, window 2026-12-11 13:38 to 2026-12-14 06:27 UTC on fw-v1.2.3.

- Redraw awake time: refused, 90 redraw wakes off and 63 on, at least 100 per arm needed.
- Wi-Fi time: 273 wakes off and 223 on, both medians 1146 ms, shift 0 ms against a 50 ms threshold: not demonstrated.
- Energy: refused, 3 usable 24 h blocks (4 needed), 1 usable block with the bundle on (2 needed).
- Guard rails: failure share, new failure outcome, retry share, draw time (median 32629 ms off, 32634 ms on) and watchdog or panic restarts all `ok`; the owner's on-glass check (G4) passed on 2026-12-12; the CI of the release commit (G5) was green.
- Global verdict, quoted: `bundle verdict: not demonstrated`.

**7.3 inch frame** (`hardware/logs/bundle-frame-b-export.jsonl`, claim output `hardware/logs/bundle-frame-b-claim-output.txt`, report `bundle-frame-b-claim.json`). Interleaved form, window 2026-12-11 23:27 to 2026-12-14 06:28 UTC on fw-v1.2.3. The frame was flashed by cable on 2026-12-11 at about 23:27 for other work, which gave it a new identity on the server; its rows before that, and the identities it got later, are outside the window. The rows were read from that identity's own history file on the server, read-only, with the same eighteen keys as the export route, because the identity is no longer registered.

- Redraw awake time: refused, 59 redraw wakes per arm, at least 100 needed.
- Wi-Fi time: refused, 187 wakes off and 195 on, at least 200 needed.
- Energy: refused, 2 usable 24 h blocks (4 needed), 1 per arm (2 needed).
- Guard rails: all `ok` in the tool (draw time median 31166 ms off, 31181 ms on); G4 passed on 2026-12-12; G5 green.
- Global verdict, quoted: `bundle verdict: refused` (exit status 2).

**Facts outside the rule (descriptive only, not a verdict).** On the 13.3 inch frame, across all releases from 2026-12-11 13:38 to 2026-12-18 14:00 UTC (fw-v1.2.3 to fw-v1.2.10, each carrying the alternating days), the median redraw wake was 37.3 s on days with the bundle off (235 redraw wakes) and 36.2 s on days with it on (223), with median downloads of 3014 ms and 492 ms; the median Wi-Fi join was 1143 ms and 1144 ms. Those days mix several releases and changing settings, so they prove nothing under the claim rule; they only agree with what the bench showed, a shorter download and an unchanged picture and draw time. Component figures are facts of the bundle window and no effect is attributed to any one of the three changes.

**Switch state that follows, and the owner's decision.** The pre-fixed rule switches the three changes off on a board without a demonstrated verdict. Neither verdict is `rejected`, no guard rail was breached and no mechanism was found bad, so no correction was needed. On 2026-12-18 the owner decided instead to record the outcome as inconclusive and keep the three changes on every day on both boards: the evidence shows no harm (picture, draw time, failures and restarts unchanged on both frames) and a download about five to six times shorter, and the frames were about to be delivered. This is a recorded departure from the rule, taken by the owner once the outcome was known; it is not a demonstrated saving.

### Settle release

The settle release is needed: both board defaults files on main carried the interleaved day switch.

| Board | Change | Bundle verdict (committed output) | Final state |
|-------|--------|-----------------------------------|-------------|
| 13.3 inch (`sdkconfig.ee02.defaults`) | compressed image, Wi-Fi channel hint, reduced-clock panel wait | `not demonstrated` (`hardware/logs/bundle-frame-a-claim-output.txt`) | on every wake, by the owner's decision of 2026-12-18 |
| 7.3 inch (`sdkconfig.second.defaults`) | the same three | `refused` (`hardware/logs/bundle-frame-b-claim-output.txt`) | on every wake, by the owner's decision of 2026-12-18 |
| both | interleaved day switch | not a measured change | removed; the default (always) applies |
| server | redraw period (check 5 min, redraw 1 h) | `demonstrated` on both frames, judged apart (`hardware/REDRAW-PERIOD.md`) | unchanged by this release |

Panel-wait mechanism carried: the reduced clock (see "Bench outcome"). Light sleep is not carried.

What the release changes on each board: the line `CONFIG_SKYPANE_LEVER_ARM_INTERLEAVED=y` is removed and the comment above the three change lines says they act on every wake. Nothing else in the firmware changes for this work. The extra redraw at every UTC midnight ends with the alternation. The release is cut from main and goes out as the next firmware version with whatever else main carries; the owner has asked that firmware releases go out once the CI is green, without a separate go.

## Claim tools

Four tools judge the changes under the claim rules above. They use the standard library only, exit 0 for any verdict, 2 for a refusal and 1 for a usage error, and `--out` writes JSON that is byte-identical on two runs. Every voltage figure they print is a relative estimate, not a current measurement, and no tool gives a charge or capacity figure; durations are device-reported.

### wakeclaim.py (duration)

Compares a device-reported duration of two windows; see "Duration comparison" above. Its statistics, exclusions, regime check and guard rails are plain functions that the bundle tool applies to the two arms of one interleaved window.

### wakeclaim_arms.py (energy, by UTC day)

    python3 hardware/wakeclaim_arms.py energy EXPORT --since START --until END [--fw VERSION] [--out FILE]
    python3 hardware/wakeclaim_arms.py energy EXPORT --sequential --pre START,END --post START,END [--pre-fw V] [--post-fw V]

The bundle acts on odd UTC days: a day is ON when `floor(unix_time / 86400)` is odd and the time is on or after 2026-01-01T00:00:00Z. The arm comes from each poll's own server timestamp, so no telemetry key or header field carries it. The panel wait cannot change any device-reported duration, because the panel controller sets the draw time, so the energy comparison is the only component that can see it; the duration components see the download and the Wi-Fi join.

Per 24 h block the hourly median voltages are fitted by a line, the blocks of one arm are pooled (one common slope, one level per block) and the two falls are compared. It is demonstrated if the 95 percent range of the difference (off minus on) excludes zero and the difference is at least 10 percent of the off fall. Left out and counted: polls within 1 h of a block boundary, within 3 h after a restart or firmware change, within 24 h after a charge (a rise above 30 mV within one hour) and inside the quiet hours (`--no-quiet-hours` keeps them). A block whose hourly medians span more than 30 mV, or that has fewer than 6 usable hours, is left out and reported. Fewer than four usable blocks (two of each arm) is a refusal that names how many are missing. The usable blocks must also have run one regime (median gap between polls and daytime redraw share within the duration comparison's limits); the whole committed export of the 7.3 inch frame, which changes regime from day to day, is therefore refused instead of being read as a bundle effect.

The sequential form divides each window's fall by the fall of its own check-only hours (fitted inside runs of consecutive hours without a redraw) and compares the post and pre ratios; it needs 24 usable control hours per window and windows within 60 mV (`--seq-band-mv`). It is demonstrated if the 95 percent range of the post over pre ratio lies below 1 and the point is at most 0.9. It prints the bias statement: a falling pack gives a smaller fall lower on the curve for the same current, so sequential windows are biased towards a saving and the control reduces but does not remove it.

The day cases are listed in `firmware/tests/fixtures/lever_arm/arm-cases.txt` (unix time, expected arm, comment). The tool's tests read every line, and the firmware day switch is tested against the same lines, so the frame and the analysis cannot disagree about which days are on.

### wakeclaim_bundle.py (global verdict per frame)

    python3 hardware/wakeclaim_bundle.py EXPORT --frame {a,b} --since START --until END --fw VERSION [--out FILE]
    python3 hardware/wakeclaim_bundle.py EXPORT --frame {a,b} --sequential --pre START,END --post START,END [--pre-fw V] [--post-fw V]

Frame `a` is the 13.3 inch frame, `b` the 7.3 inch frame. It computes the redraw awake-time comparison (minimum effect 1000 ms on `a`, 300 ms on `b`, at least 100 redraw wakes per arm), the Wi-Fi time comparison (50 ms, at least 200 wakes per arm) and the energy comparison, applies the failure share, new failure outcome and retry share rails over the whole arms, a draw-time rail (the on arm's median draw not longer by more than 300 ms) and a rail for any watchdog or panic restart in the window, and prints one line per component, one per rail and the single verdict. A component that is worse with the bundle on by at least its own threshold gives `rejected`. A component short of its counts is refused and the verdict rests on the others; with every component refused the tool exits 2. Component figures are facts of the bundle window: no output attributes an effect to one change.

### wakeclaim_regime.py (redraw period)

    python3 hardware/wakeclaim_regime.py predict --frame {a,b} --check-s N --redraw-s N [--out FILE]
    python3 hardware/wakeclaim_regime.py judge EXPORT --window NAME=START,END --reference NAME=START,END --prediction FILE

`predict` writes the predicted fall of a regime pair from `hardware/wake-relative-costs.json` (the standing fall and the check and redraw wake costs per frame, each with a range and the committed output line it comes from; the values are relative fits with widened bands, not measurements), the wake counts it assumed and the SHA-256 of the costs file. The prediction must be written down and committed before the setting is switched on for a frame, because a prediction made after seeing the window would prove nothing; `judge` prints the costs hash it read and refuses a prediction made with different costs. `judge` is demonstrated if the observed 95 percent range overlaps the predicted range, or the observed fall is below the reference window's fall by at least the two half-widths; it is `rejected` if redraws per active hour are not within 10 percent of 3600 divided by the redraw period, or wakes per daytime hour not within 10 percent of 3600 divided by the check interval. An active hour is an hour of the day (Europe/Paris clock) in which the reference window of the same export recorded at least one redraw; the tool prints the set, and refuses a reference without any redraw or a window without any active hour. Windows need at least 24 usable hours and a span within 60 mV, otherwise it refuses. Its outcome decides only the redraw-period setting. The function `relative_rate()` is importable by other tools.

### Compression ratios

`server/.venv/bin/python3 scripts/measure_panel_compression.py` renders every shipped production screen (138 panels), packs each and raw-deflates it at levels 1, 6 and 9. Its full output is committed as `hardware/logs/panel-compression-output.txt`; no compression ratio is quoted anywhere that is not in that file. The report says per case whether the rendered bytes equal the golden render manifest; a report with cases that do not must be regenerated in the build image (`--require-golden` exits 2 on any such case) before its ratios are quoted as final.
