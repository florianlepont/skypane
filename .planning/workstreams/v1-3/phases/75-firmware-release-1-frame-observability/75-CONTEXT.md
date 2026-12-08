# Phase 75: Firmware Release 1 (Frame Observability) - Context

**Gathered:** 2026-12-08
**Status:** D-01 to D-04 settled by the owner

<domain>
## Phase Boundary

The first v1.3 firmware release. Each frame sends the `X-Diag` header the server already accepts since Phase 72 (crash stage and reset reason with count, heap low-water marks, Wi-Fi disconnect reason and channel, a ring of recent failed wakes, panel fault codes), at a measured and accepted energy cost. The release carries observability only and is the first one to travel through the Phase 73 update policy: the owner's EE04 first, then the live frame, then promoted to recommended. DIAG-02, DIAG-05.

Not in this phase: Wi-Fi setup (Phase 76), on-request log upload (LOG-01, v2), core dumps, any partition-table change, a program-counter capture, any change to the `X-Diag` grammar on the server.
</domain>

<decisions>
## Implementation Decisions

- **D-01 Crash cause (owner, 2026-12-08): stage breadcrumb only.** A `RTC_NOINIT_ATTR` record with magic and checksum holds the current stage (`STAGE_TOKENS` of `server/diag_report.py`), written at each stage entry and at the existing `fp_wake_checkpoint()` calls; plus `esp_reset_reason()` and an abnormal-reset count. No `--wrap=esp_panic_handler`, no private IDF header, no `.elf` asset needed. A breadcrumb that fails its checksum (power loss, possibly a brownout) is sent as `cs=none` with the real reset reason.
- **D-02 Failed-wake ring (owner, 2026-12-08): NVS (flash).** At most 8 entries (step token, backoff count) under a new key in the `skypane` namespace, written only on a failed wake, from normal task context, never from the panic path; the newest 4 are sent; cleared with one write after a check-in the server answered with 200. Existing NVS key names unchanged.
- **D-03 Energy bound (owner, 2026-12-08), DIAG-05.** `awake_ms` and `wifi_ms` from `X-Wake-Stats`, check wakes and redraw wakes reported separately, at least 48 h before and 48 h after on each of the owner's frames at the same interval (Phase 47.1 method). Accepted: median at most +5 percent and 95th percentile at most +10 percent. Above either bound on either frame, the release is not promoted.
- **D-04 Soak before promotion (owner, 2026-12-08): one day of observation in total.** The owner has no fleet yet and wants no heavier precaution. Order kept by the success criteria: EE04 first, then the live frame, then promotion, all within about one day (for example half a day each). The 48 h "after" windows of D-03 therefore end after the promotion: the energy verdict is given when they close, and a breach of the bound pauses the release with the Phase 73 pause and is reported to the owner. With no other frame on the policy, a promotion before that verdict reaches no one else.

### Claude's Discretion

- Whether `rc` is monotonic or reset after a reported clean wake (show it on the card either way).
- Where in the wake heap minima are read (before the request, carried in RTC to the next wake, per research).
- File split: `diag_state.c` (RTC breadcrumb, NVS ring), `diag_format.c` (pure formatter, host-tested and compiled by `server/test_diag_firmware_agreement.py` in place of its reference formatter).
</decisions>

<canonical_refs>
## Canonical References

- `75-RESEARCH.md` (this directory)
- `server/diag_report.py` (grammar, bounds, vocabularies), `server/test_diag_firmware_agreement.py`
- `../72-diagnostics-server-and-privacy-disclosure/72-CONTEXT.md` D-01, D-07 (`X-Diag` joins the measured-fields freeze file in this phase)
- `firmware/main/wake_record.c`, `wake_telemetry.c`, `reset_reason.c`, `wifi_hint.c`, `api_client.c`, `state_machine.c`, `fault_inject.c`, `nvs_schema.h`
- `hardware/WAKE-ENERGY.md` (baseline and method), `.planning/phases/47.1-*/47.1-09-SUMMARY.md`
</canonical_refs>

<specifics>
## Specific Ideas

- Bench proof of success criterion 1: panic, task watchdog and interrupt watchdog through the existing `CONFIG_SKYPANE_FAULT_INJECT_*` choices; the brownout has no software trigger and needs a lab power-supply sag on the EE04 or a spare board, with the owner at the bench, recorded in `hardware/BRINGUP-LOG.md`.
- Header capture for success criterion 2 on both hardware types (EE02 and EE04).
- Pause drill on the first release through the policy (pause, no new offer, unpause).
</specifics>

<deferred>
## Deferred Ideas

- Program-counter capture with `--wrap=esp_panic_handler` and a per-release `.elf` asset: possible later, with a server grammar version bump. Re-check at the IDF 5.5 bump.
</deferred>
