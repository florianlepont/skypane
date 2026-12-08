---
phase: 75-firmware-release-1-frame-observability
plan: 03
status: complete
requirements: [DIAG-02]
---

# 75-03 Summary: X-Diag wired into the wake

Every display request now carries `X-Diag`, built by `fp_diag_format()` from `fp_diag_snapshot()`, next to `X-Wake-Stats` and deleted with the other per-request headers. What a report carried is cleared once, by `fp_diag_delivered()`, only after a 200 with a valid body (same rule as `X-Ota-Result`).

- **Crash cause.** `fp_diag_boot()` is the first call of `app_main()`. The breadcrumb is set before Wi-Fi, enrolment, the display request, an OTA attempt, the download, the body check and the draw. Design change found while wiring: the wake after an abnormal reset sleeps without polling (`fail_and_sleep("reset")`), so a crash can only be reported by a later wake. `fp_diag_note_boot()` therefore stores the crash in NVS on a boot after an abnormal reset: new key `diag_crash` (u16 = stage index, reset reason), written in the same NVS session as `diag_rst_n` and `boot_count`. It is reported as `cs`/`rr` until delivered. A healthy report sends `cs=none` and this boot's reset reason, as the Phase 72 reference did. `rc` is monotonic since provisioning.
- **Ring.** `fail_and_sleep()` appends `(step, next backoff_n)` to the NVS ring once per failed wake, deadline and reset included.
- **Heap.** Internal and PSRAM low-water marks are read at the deep-sleep exit (`fp_diag_before_sleep()`), kept in RTC memory and sent by the next wake. They are absent on the first wake after a reset or power-on.
- **Wi-Fi.** `wifi.c` keeps the reason of the last disconnect before an IP was obtained and the joined access point's primary channel, in RTC memory. The access-point record is now read after every join, whatever the channel-hint switch says, and only `primary` is kept.
- **Panel.** The drivers and `panel.c` are untouched (`check_panel_diff.sh` passes). `panel_wait.c` counts busy waits whose remaining time crosses below 10 ms, which is the pass after which both drivers give up (`pb`, RTC, cleared on delivery). `state_machine.c` records the error code of a draw that failed for a reason other than the panel guard (`pd`). Known limit: a driver busy timeout returns `ESP_ERR_TIMEOUT`, which the state machine already treats as a panel-guard deferral. So `pb` is the only signal for it and `pd` stays 0, and the existing ambiguity is unchanged.
- **Freeze.** `X-Diag` was added to `stub-server/measured_fields_freeze.json` (headers and `stored_in_history_db`), as planned in Phase 72. The probe in `test_measured_fields_freeze.py` now also reads three diagnostic columns, and removing the entry makes the test fail (checked).
- `firmware/VENDOR.md` lists the changes to `app_main.c`, `state_machine.c`, `api_client.c`, `wifi.c` and `panel_wait.c`.

Checks: EE02 and EE04 builds, with no warning and `X-Diag` in both images (0x150000 bytes, 43 percent of the slot free); `check_shared_boot_files.sh`; 29 host firmware suites, panel diff and log contract included; the core pytest group, 16,587 passed; ruff, mypy, function size, comment history and SPDX. Not run here: browser tests (CI), and any run on hardware (plan 75-05).
