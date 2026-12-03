# Phase 73: Fleet-Aware Update Policy and Release Safety - Research

**Researched:** 2026-12-03
**Domain:** Python server (stdlib only): OTA release registry, pure offer decision, device server display path, companion pages (owner card, admin Releases)
**Confidence:** HIGH on code facts (every in-repo value below was read this session); MEDIUM on thresholds (battery margin, breaker window are engineering judgement, flagged)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Fixed by the owner earlier (2026-11-29, not reopened)**
- **D-01:** Updates are automatic for every frame, the live one included (UPD-01).
- **D-02:** Automatic frames follow only the administrator-promoted `recommended` release of their hardware type (UPD-06). On the day the policy ships no type has a recommended release, so no frame (the live one included) starts an installation the owner did not choose.
- **D-03:** Pause per release and type, even after frames acknowledged it (UPD-03). A critical release overrides a frame's mode but never the low-battery rule or quiet hours (UPD-04).
- **D-04:** With several frames of one type, the first completed installation must not cancel the offer for the others (UPD-08); one frame's repeated failures must not fail the whole type (UPD-05).
- **D-05:** Every migration is forward-only and expand-only; the previous release must still run on post-migration state.

**Decided in this discussion (2026-12-03)**
- **D-06:** Per-frame update settings (`update_mode`, accepted version, postpone-until) live in `device_config.json`, read fail-open, not in `fleet.db` — **Reversibility:** costly — moving to `fleet.db` later needs a schema migration that the previous release cannot open; accepted for now, revisit when the fleet exceeds a few dozen frames.
- **D-07:** The "ask me" postpone ceiling is 30 days. After it the release is offered again and the owner must postpone again. Postpone only, never a permanent refusal.
- **D-08:** An automatic install starts at the next wake that is allowed (outside quiet hours, battery above the gate). No calm-state or night-only window.
- **D-09:** The breaker pauses a release for a hardware type when two different frames of that type report an early failure or rollback on it. The administrator sees the reason. One frame's failures alone only stop that frame after its own attempts (max 3 per device and release), never the type.

### Claude's Discretion
- The low-battery margin for installs: sourced by research from `hardware/BATTERY-MODEL.md` and the device gate `FP_OTA_MIN_BATTERY_MV` (3500 mV); the server-side gate must be at least as strict as the device one.
- "Early" window length for the breaker, the exact counted failure tokens (reuse `COUNTED_FAILURES`), the data layout of the persistent per-type target, per-device attempts, the pure offer function and its offer-table test.
- The initial recommended release of each type: none (see D-02).
- Companion UI layout: the "update available" card and the admin Releases page follow the existing design system (`sketch-findings-skypane`), bilingual in `companion/i18n_fr/`.

### Deferred Ideas (OUT OF SCOPE)
- Moving update settings to `fleet.db` once the fleet is large (revisit after a few dozen frames).
- Staged rollout, soak delay (SOAK-01), update notifications: out of scope (v2).

Phase boundary (also locked): server and companion only, no firmware change; no staged rollout or test groups, no soak delay, no update e-mail or push, no permanent refusal. This phase must not deploy and must not trigger the deploy workflow (production waits for the Phase 47.1 gate or the owner's explicit release).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| UPD-01 | Owner sets a frame's update mode: automatic (default, live frame included) or ask me | `server/update_settings.py` + `device_config.json` keys carried by `save_device_config`; owner card mode switch (Sections 1, 6) |
| UPD-02 | Ask-me: "update available" card with notes in EN and FR; accept or postpone (bounded) | `frame_update_state()` pure facts, owner card, accept/postpone routes, admin-authored EN/FR owner summary (Sections 2, 6) |
| UPD-03 | Admin pauses a release per type at any time, even after frames acknowledged it | `policy.paused[version]` checked first by the offer function; admin pause/resume routes (Sections 1, 2, 6) |
| UPD-04 | Admin marks a release critical: overrides frame mode, never low battery or quiet hours | `recommended.critical` flag; critical skips only the mode gate (Section 2) |
| UPD-05 | Breaker pauses a release after too many early failures/rollbacks across frames; one frame no longer fails the type | per-(device, release) attempts + breaker in `reconcile()` (Sections 1, 3) |
| UPD-06 | Admin sets a recommended release per type; automatic frames follow only it | `policy.recommended` pointer, upgrade-only automatic source (Sections 1, 2) |
| UPD-07 | Installed version and last install result on the frame's page; failure shown, previous firmware kept | per-device `last_result` + `update_view(device_id=)` + owner card (Sections 1, 6) |
| UPD-08 | First completed install no longer cancels the offer for other frames of the type | persistent recommended pointer (no one-shot dependency); schedule path already partly fixed, residual gaps and tests listed (Section 2) |
</phase_requirements>

## Summary

The registry is not yet fleet-aware, but two roadmap assumptions are out of date and change the plan. (1) UPD-08's headline defect ("`reconcile()` clears the schedule on the first install") was already fixed for frames present in `device_report.json` by PR #694 (`installed_by` plus `_a_frame_is_still_due`, `server/firmware/offer.py:243-331`, tests `server/firmware/test_firmware_registry.py:747-966`). What is still open is: attempts shared across frames (UPD-05), a frame with no report entry yet being invisible to the "still due" check, stale entries of removed frames keeping a schedule alive, and the fact that automatic offers need a persistent target rather than a one-shot schedule. (2) The freeze test named in the roadmap, `stub-server/test_phase47_freeze.py`, was renamed to `stub-server/test_measured_fields_freeze.py` (commit 6c6e2a66) and reads `stub-server/measured_fields_freeze.json`; plans must use the new name.

Recommended design: add one top-level `policy` object to each per-type registry document (persistent `recommended` pointer with `critical`, `paused` per version with reason, per-(device, release) attempts/installed/last-result, breaker evidence), add three per-frame keys to `device_config.json` (written only when non-default), and put the whole decision in a new typed pure module `server/firmware/offer_policy.py` (`eligibility()` for policy gates, `decide_offer()` adding battery and quiet hours). `compute_offer()` stays as the schedule-source rule set and delegates shared gates. Day-one safety is structural: with no `policy.recommended` the automatic path has no target, so `firmware` stays `null` for every frame, live frame included; nothing is migrated or written at deploy.

Three things the planner must not miss: the previous release strips unknown keys on rewrite (registry normaliser and `save_device_config` both rebuild from a fixed key list), so loss of new state after a rollback must be fail-safe (it is: no pointer means no automatic offer); the companion `Device` tuple deliberately carries no MAC while `device_report.json` is keyed by MAC, so owner-facing per-frame facts need a server-side id-to-MAC resolver, never a template field; and `_record_device_report_and_offer`, `_handle_display` and `reconcile` are at 55, 65 and 64 of 80 allowed code lines, so each must be split before it grows.

**Primary recommendation:** Build bottom-up and tests first: typed version helpers, then the pure offer table, then the `policy` document and the per-device `reconcile`, then the byos wiring, then the two UIs; keep every step expand-only and prove day-one inertness with a byte-identity test on a legacy-shaped registry plus a live-like frame.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Offer decision (what a frame is offered at this wake) | API / Backend (pure module in `server/firmware`) | Device (`fp_ota_decide` stays the final authority) | Server decides eligibility; device re-checks battery, floor, trial; no firmware change |
| Recommended pointer, pause, critical, breaker state | Database / Storage (`firmware/registry*.json` under `registry_lock`) | API (reconcile in poll loop writes breaker trips) | One locked read-modify-write per type document, atomic with `reconciled_seq` |
| Per-frame mode, accepted version, postpone | Database / Storage (`device_config.json` of the frame) | API (byos reads fail-open, companion writes under the config lock) | Locked decision D-06 |
| Quiet-hours and battery evaluation at offer time | API (byos, from this request's `X-Battery-Mv` and the frame's config) | Device | Server clock and the frame's timezone; no new header |
| Owner card, mode switch, accept/postpone | Frontend Server (companion, `OWNER_DEVICE` routes) | API (pure `frame_update_state`) | Server-rendered, works without script |
| Admin Releases controls and breaker display | Frontend Server (companion, `ADMIN_ONLY`) | API (`registry` setters) | Admin-only mutations, CSRF, audit |
| Release notes in EN and FR | Database / Storage (admin-authored summary in `policy.recommended`) | Frontend Server | Manifest notes are English commit subjects; no French source exists in CI |

## Standard Stack

### Core
Stdlib only, as the repository's server tier requires (`server/requirements.txt` is stdlib + Pillow + requests; this phase adds nothing).

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib (`dataclasses`, `typing`, `datetime`, `json`) | 3.14 (production), 3.14.7 local | Pure offer module, typed at birth | Matches the strict mypy override group in `pyproject.toml` |
| `server.atomic_io` (`atomic_write`, `exclusive_lock`) | in repo | Every registry and config write | The module docstring forbids a second lock or hand-rolled temp-rename |
| pytest 9 + xdist, ruff, mypy in `server/.venv/bin` | present | Tests and gates | [VERIFIED: ran `server/.venv/bin/python3 -m pytest` on this branch: 172 passed in 0.60 s for `server/firmware/test_firmware_registry.py`; 69 passed in 3.3 s for `stub-server/test_ota_offer.py`, `test_ota_fleet_regression.py`, `test_measured_fields_freeze.py`] |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `policy` object inside each type document | Separate `firmware/policy.json` | Separate file survives a server rollback intact, but a breaker trip must be atomic with `reconciled_seq` (two files can lose a trip on a crash between writes). Recommended: same document, because every loss mode on rollback is fail-safe (Section 1.5) |
| Hypothesis property tests | `itertools.product` sweep | `hypothesis` is not a dependency; a full cross-product sweep over small enums is exhaustive and dependency-free |
| Per-frame settings in `fleet.db` | (locked out by D-06) | n/a |

**Installation:** none. **Package legitimacy audit:** not applicable, no external package is added (`gsd-tools package-legitimacy` not run for that reason).

## Architecture Patterns

### System Architecture Diagram

```
 frame wake -> GET /device/v1/display  (X-Fw-Version, X-Ota-Result, X-Battery-Mv)
        |
        v
 byos _handle_display -> _record_device_report_and_offer
        |   [registry_lock then _device_report_lock, order kept]
        |-- load type doc (registry*.json: releases, schedule, policy)  fail-open
        |-- read frame settings (device_config.json: mode, accepted, postponed, quiet hours)  fail-open
        |-- append events to device_report.json (fw_version, result, offered)
        v
 offer_policy.decide_offer(inputs)            pure, no I/O, no clock
   eligibility():  source pick (scheduled | recommended | none)
                   -> integrity -> paused -> same version -> floor -> upgrade-only(recommended)
                   -> per-(device,release) attempts -> trial pending -> mode/accept/postpone (critical skips)
   then transient:  quiet hours -> battery (unknown, low flag, below install gate)
        |
        v
 offer dict {version,url,sha256,size} or None  -> "firmware" key (response shape unchanged)

 poll loop (30 s) -> apply_reconcile_all -> reconcile(registry, report, now)   pure
        |   per result event (seq > reconciled_seq), by event.version:
        |   installed -> policy.devices[V][mac].installed_at, release.installed_at, last_result
        |   COUNTED_FAILURES -> attempts+1, last_result, breaker evidence (early window)
        |   >=2 distinct frames -> policy.paused[V] = {by: breaker, reason, at}
        v
 registry doc saved only if the document changed

 companion (admin, ADMIN_ONLY):  recommend / pause / resume / critical / retry  -> registry setters
 companion (owner, OWNER_DEVICE): mode / accept / postpone -> save_device_config
 owner card, Home note <- frame_update_state(registry, report, mac, settings, now)  pure facts
```

### Recommended Project Structure
```
server/firmware/
  versions.py          # NEW typed leaf: VERSION_RE, VERSION_MAX_LEN, parse_version, at_or_above_floor, RESULT_TOKENS, COUNTED_FAILURES, MAX_ATTEMPTS
  offer_policy.py      # NEW typed pure: eligibility(), decide_offer(), reason codes, OfferInputs/Decision
  frame_update.py      # NEW typed pure: frame_update_state() facts for the owner card and admin table
  offer.py             # compute_offer (schedule rules, per-device attempts), reconcile (split), update_view(device_id=)
  registry.py          # policy normaliser/serialiser, set_recommended / pause / resume / set_critical / reset_attempts
server/update_settings.py   # NEW typed leaf: mode/accepted/postponed normalisers, read_update_settings(state_dir)
server/device_config.py     # carries the three keys through load/merge/save (written only when non-default)
stub-server/byos_server.py  # thin wiring; helpers extracted to keep functions < 80 code lines
companion/
  release_policy.py            # NEW: admin POST handlers + ROUTES (recommend, pause, resume, critical, retry)
  pages/release_policy_card.py # NEW: type header, breaker banner, per-release actions, per-frame table
  frame_update.py              # NEW: owner POST handlers + ROUTES (mode, accept, postpone)
  pages/update_card.py         # NEW: owner card (installed version, last result, ask-me card)
  pages/home_update_note.py    # NEW (small): Home note when an update waits or the last install failed
  i18n_fr/update_policy.py     # NEW: French strings (auto-merged by pkgutil)
```
`companion/pages/update_page.py` (885 lines, limit 1500) only gains chips on rows and a hook for the admin card; it is not extended with the owner card.

### 1. Registry data model (forward-only, expand-only)

**Existing document** [VERIFIED: server/firmware/registry.py:355-362]:
```
    doc = {
        "schema": 1,
        "floor_version": floor_version,
        "releases": releases,
        "schedule": _normalise_schedule(data.get("schedule")),
        "last_outcome": _normalise_last_outcome(data.get("last_outcome")),
        "reconciled_seq": reconciled_seq,
    }
```
The normaliser builds a fresh dict, so every unknown key is dropped on the next rewrite by the previous release. Same for `device_config.json` [VERIFIED: server/device_config.py:281-284]: "The loader returns only the registry's own keys, so a key an older file still carries ... never reaches a caller, and `save_device_config()` rewrites the file from that dict, which drops it on the next save."

**Proposed additions (schema stays 1; nothing is ever renamed or retyped):**

```jsonc
// registry[.<type>].json, new optional top-level key; omitted from disk while empty
"policy": {
  "recommended": {                       // absent/null: no automatic target
    "version": "fw-v1.3.0", "sha256": "<64 hex>", "set_at": "<ISO>",
    "critical": false,                   // cleared whenever the pointer moves
    "summary": {"en": "...", "fr": "..."} // admin-authored owner note, <= 300 chars each
  },
  "paused": {                            // keyed by release version
    "fw-v1.3.0": {"by": "admin|breaker", "at": "<ISO>", "reason": "admin|early_failures",
                  "frames": 2, "tokens": ["fail-hash", "rollback"]}
  },
  "devices": {                           // keyed by release version, then by device id (MAC, as device_report.json)
    "fw-v1.3.0": {"<mac>": {"attempts": 1, "last_token": "fail-hash", "last_at": "<ISO>", "installed_at": null}}
  },
  "last_result": {"<mac>": {"kind": "installed|failed|rollback", "version": "...", "token": null, "at": "<ISO>"}},
  "breaker": {"fw-v1.3.0": {"<mac>": {"token": "rollback", "at": "<ISO>"}}}
}
```
Rules:
1. **Readers are tolerant** (same contract as every loader): wrong type, bad version string, bad ISO, negative counts are dropped field by field; caps (versions per type <= 64, devices per version <= 512, summary <= 300 chars) so a hostile file cannot grow `reconcile()` work.
2. **Old code reading the new document**: unknown `policy` key ignored; `schedule`, `releases`, `floor_version` unchanged, so previous-release offers behave as before. The previous release has no automatic path, so a `recommended` pointer is simply ignored.
3. **New code reading an old document**: no `policy` means the default (`recommended` None, nothing paused, no records). That is the live frame's state today (no recommended release, no `update_mode` key) and yields no offer from the automatic source.
4. **Per-device attempts stored persistently**, not derived from the event ring. [VERIFIED: stub-server/byos_server.py:710 `entry["events"] = entry["events"][-_DEVICE_REPORT_EVENTS_KEEP:]`, keep 50] Every served offer appends an `offered` event, so a frame that keeps being offered can push old result events out of a 50-slot ring; `reconcile()` consumes events (seq > `reconciled_seq`) into `policy.devices` before that happens, and `compute_offer` adds only the unreconciled tail, exactly the pattern the schedule counter uses today.
5. **Rollback behaviour of the previous release on post-migration state**: its next registry rewrite (`publish_release`, `schedule_release`, `cancel_schedule`, `apply_reconcile` when `reconciled_seq` moves) drops `policy`. Consequence on roll-forward: pointer, pauses, breaker evidence and per-device history are gone. Every one of these losses is fail-safe (no pointer means no automatic offer; the admin re-promotes). Document it in the deploy runbook: after any server rollback, re-check the Releases page before trusting the pointer. Same for `device_config.json`: an old-release settings save drops `update_mode`, which then reads as `auto`; harmless without a pointer, and the owner re-selects ask-me (mention in the runbook).
6. **Serialisation**: `_serialisable()` omits `policy` while it equals the empty default, so a legacy document stays byte-identical until the first promotion, pause or recorded result. `apply_reconcile` must compare the whole document (`new_registry != registry`), not only `reconciled_seq`, because setters and breaker trips are policy changes.
7. **Per-frame settings** in `device_config.json`, written only when non-default (the existing `timezone`/`layout` precedent, [VERIFIED: server/device_config.py:435-447]), read by one shared normaliser module:
   - `update_mode`: `"ask"` stored only for ask-me. Reader rule: key absent or file unreadable gives `auto`; a present but unrecognised string gives `ask` (conservative: nothing installs without the owner's accept) [ASSUMED].
   - `update_accepted_version`: a version string matching `VERSION_RE` (length <= 31) or absent.
   - `update_postponed`: `{"version": V, "until": ISO}` or absent. Server clamps `until <= now + 30 days` on write and on read.
   `load_device_config()` must return the three keys and `_merged_config()` must carry them forward, otherwise any unrelated settings save (theme) would wipe them. `load_device_config` docstring says "thirteen keys"; update it and any test that pins the key set (find with `grep -rn load_device_config`).
8. **Schedule** keeps its shape. `schedule.attempts`/`state` are no longer used for gating (see 3.4). `schedule_release` for a version resets `policy.devices[V]` attempts (an explicit admin retry, same meaning as today's fresh schedule with `attempts = 0`).

### 2. The pure offer function

**Signature (typed, no I/O, no clock; every timestamp is an input):**
```python
@dataclass(frozen=True)
class OfferInputs:
    registry: Mapping[str, Any]      # normalised type document (releases, floor_version, schedule, policy, reconciled_seq)
    hardware_type: str
    device_id: str
    device_entry: Mapping[str, Any] | None   # device_report entry: fw_version, events
    update_mode: str                 # "auto" | "ask"
    accepted_version: str | None
    postponed: tuple[str, str] | None  # (version, until ISO)
    now: str                         # ISO, supplied by the caller
    battery_mv: int | None           # this request's X-Battery-Mv; None = unknown
    battery_low_active: bool         # poll_state latch (kept as an extra signal)
    battery_min_mv: int              # profile.battery.critical_recover_mv (3700 today)
    in_quiet_hours: bool
    base_url: str

@dataclass(frozen=True)
class OfferDecision:
    offer: dict[str, Any] | None     # exactly the existing shape {"version","url","sha256","size"}
    reason: str                      # closed set below
    source: str | None               # "scheduled" | "recommended" | None
    target: str | None               # release version considered

def eligibility(i: OfferInputs) -> OfferDecision        # policy gates only (UI uses this)
def decide_offer(i: OfferInputs) -> OfferDecision       # eligibility + quiet hours + battery (byos uses this)
```
The response shape is frozen: [VERIFIED: stub-server/measured_fields_freeze.json] `"keys": ["firmware", "image_hash", "image_url", "led_enabled", "reset", "sleep_s"]` and `"firmware": null`; no new response key may be added (critical, reason and so on stay server-side).

**Source selection.** `scheduled` when `schedule.state == "scheduled"` and the device is not in `schedule.installed_by`; else `recommended` when `policy.recommended` exists; else `reason = "no_target"`. A schedule is the administrator's explicit push: it ignores the frame's mode and postponement (today's behaviour, since no mode existed), it allows downgrades (today's "voluntary downgrade"), and it lets a device with no reported version through. The recommended source is **upgrade-only**: it requires a parsed running version strictly below the pointer's `(major, minor, patch)`; ties (a bench build of the same number) and unknown running versions are not offered. This keeps an owner's soak of an unpromoted newer build (installed through a schedule) from being reverted the moment the schedule clears [ASSUMED, owner confirmation requested]. A fleet rollback is an admin schedule of the older release.

**Reason codes and order (first failing gate names the reason; the outcome is the conjunction, so order only affects the reason):**
`no_target`, `integrity` (release missing, `release.hardware_type != hardware_type`, pointer sha differs from the release sha, bench pointer), `paused`, `same_version`, `below_floor` (target below floor, or reported version known and below floor, existing refusal), `not_newer` (recommended source only), `attempts` (per-(device, release) persisted plus unreconciled counted failures >= `MAX_ATTEMPTS`), `trial_pending` (device's newest result event is `trial` for its running version; the device would refuse with `FP_OTA_REFUSE_TRIAL_PENDING` anyway), `ask_not_accepted`, `postponed`, then transient: `quiet_hours`, `battery`, finally `offered`.
Mode gate: `auto` passes. `ask` passes when `accepted_version == target` or the recommended pointer is `critical`; otherwise `postponed` if `postponed.version == target and postponed.until > now` and not critical, else `ask_not_accepted`. `critical` therefore skips only the mode gate; it never touches `quiet_hours` or `battery`.

**Where `reconcile()` cancels the schedule today** [VERIFIED: server/firmware/offer.py:329-330]:
```
    if installed_seen and not _a_frame_is_still_due(new_registry, device_report, doc_type):
        new_registry["schedule"] = None
```
It does not cancel on the first install any more: it waits while any known same-type frame would still be offered the schedule [VERIFIED: server/firmware/offer.py:228-240]. Residual UPD-08 gaps and the fix:
| Gap | Cause | Fix |
|-----|-------|-----|
| Automatic offers depend on a one-shot object | schedule clears when nobody known is due | recommended pointer is persistent; installs never touch it |
| Frame with no report entry yet is not "due" | `_a_frame_is_still_due` iterates `device_report` only | not a problem for the pointer path; document the schedule-path limit; a late frame follows the pointer |
| Removed frame's stale entry holds a schedule open | entries are never pruned | accept and document, or ignore entries older than a bound (planner choice, low value) |
| Attempts shared across frames (UPD-05) | `schedule["attempts"]` increments on any frame's counted failure; `MAX_ATTEMPTS` flips the whole schedule to `failed` [VERIFIED: offer.py:293-308] | per-(device, release) attempts; stop writing `state = "failed"` from one frame |
Integrity checks preserved: `decide_offer` re-checks release membership and type, so the byos `_offer_for_type` guard moves into the pure function (keep the byos check until the move is proven by the existing tests `test_hardware_release_of_another_type_in_the_document_is_never_offered`). "No older build offered" is a publish-time rule (`_apply_build_gate`), untouched.

**`fp_ota_decide()` coupling** [VERIFIED: firmware/main/ota_policy.c:99-111]: same version skip, then `trial_pending` refuse, then `battery_mv <= FP_OTA_MIN_BATTERY_MV` refuse (also covers unknown 0), then floor, then start. Server rules to stay consistent: never rely on device refusal for safety; the server withholds on unknown battery, on a pending trial, and below the floor. The device records `deferred-battery;<offered>` on a battery refusal and `fail-floor` on a floor refusal [VERIFIED: firmware/main/state_machine.c:207-213], and silently records nothing on trial-pending [VERIFIED: state_machine.c:200-206], so server-side suppression of a trial-pending offer avoids useless `offered` events.

**Offer-table test matrix** (file `server/firmware/test_offer_policy.py`, tests first):
1. Named-row table (about 50 rows, one assert on `reason` and on offer identity each). Dimensions: source (none, scheduled, recommended) x mode (auto, ask) x accepted (none, == target, other) x postponed (none, active, expired) x paused (no, admin, breaker) x critical (no, yes) x battery (unknown, 3499, 3500, 3699, 3700, flag only) x quiet (no, yes) x attempts (0, 2, 3 persisted, 3 via unreconciled tail) x installed (none, same, older, newer, bench tie, garbage version) x trial pending x floor.
2. Exhaustive cross-product sweep with invariants (no dependency): I1 no target gives no offer; I2 paused gives no offer in every combination including critical; I3 battery unknown or below `battery_min_mv` gives no offer including critical and scheduled; I4 quiet hours gives no offer including critical; I5 attempts >= 3 for this (device, release) gives no offer; I6 any offer carries a release whose `hardware_type` equals the document type and whose sha matches; I7 ask without accept and without critical gives no recommended offer; I8 automatic never offers a downgrade; I9 independence: changing another device's `policy.devices` records or events never changes this device's decision.
3. Several-frames-of-one-type table (pure and HTTP): A installed, B older and eligible, C never reported, D three failures, E low battery, F ask-me not accepted: each decision computed independently; A's install changes nothing for B.
4. Pointer-moves cases: critical cleared on pointer change; accepted version no longer equal to a new pointer returns to `ask_not_accepted`.

### 3. Breaker design (D-09)

3.1 **Counted tokens.** Reuse `COUNTED_FAILURES` unchanged for per-device attempts and for the breaker. [VERIFIED: server/firmware/offer.py:32-42]
```
RESULT_TOKENS = (
    "trial", "installed", "rollback", "deferred-battery",
    "fail-download", "fail-size", "fail-hash", "fail-image",
    "fail-floor", "fail-interrupted",
)
COUNTED_FAILURES = frozenset(
    token for token in RESULT_TOKENS
    if token == "rollback" or token.startswith("fail-")
)
```
`trial` and `deferred-battery` never count. `fail-download` can be frame-local (weak Wi-Fi) but is also what every frame reports when a published image file is missing on the server, so it stays in; a false trip only pauses (fail-safe) and the admin sees the tokens. Alternative (exclude `fail-download` from the breaker only) is listed as an owner question.
3.2 **Which version an event belongs to.** Every result token carries the target version: `rollback;<ota_try>`, `fail-interrupted;<ota_try>`, `installed;<ota_try>` [VERIFIED: firmware/main/ota.c:252-271] and `fail-*;<offered>` [VERIFIED: state_machine.c:258]. Accounting therefore keys on `event.version`, not `event.schedule_id` (which byos sets only when the version equals the current schedule's, [VERIFIED: byos_server.py:682]), so the recommended path (no schedule id) is counted too.
3.3 **"Early" window.** A failure counts toward the breaker only when `event.at` is within `BREAKER_EARLY_WINDOW_S = 72 * 3600` of the anchor for that version: `policy.recommended.set_at` when the version is the pointer, else `schedule.scheduled_at` when it is the schedule target, else not early. Reasoning: wake interval is bounded 60 to 3600 s [VERIFIED: server/device_policy.py:214-215], quiet hours are at most about 8 h, so every online frame wakes outside quiet hours inside 72 h; a rollback is reported within one wake of the install. Later failures (a frame back from holiday) are frame-local and only consume that frame's attempts [ASSUMED threshold; named constant, tested at the boundary].
3.4 **Where it runs.** Inside `reconcile()` (pure; the poll loop already calls `apply_reconcile_all` every cycle, [VERIFIED: server/poll_cycle.py:333 and server/polling/fleet_cycle.py:456]). For each counted failure: increment `policy.devices[V][mac].attempts`, set `last_result`, and if early set `policy.breaker[V][mac] = {token, at}`. After the batch, any V with `len(breaker[V]) >= BREAKER_DISTINCT_FRAMES (2)` and no existing pause gets `policy.paused[V] = {"by": "breaker", "reason": "early_failures", "frames": n, "tokens": sorted set, "at": now}` and an outcome `("paused", V, "early_failures")`. Distinct frames, never events (device resends make duplicate events). One frame's three failures alone never trips it (D-09). Single-frame hardware types are protected only by the per-device limit and the manual pause; that is inherent to D-09.
3.5 **Pause reason shown to the admin.** Releases page banner: which release, "paused automatically", how many frames, which tokens (not device identifiers in logs; the admin page may show frame names resolved through `fleet.db`). The poll loop logs `type name + version + reason` only (existing rule "logged by type name only").
3.6 **Admin clears it.** `Resume` (POST, `ADMIN_ONLY`, CSRF, two-step server-side confirm, audited): removes `paused[V]`, and for a breaker pause also clears `breaker[V]` and `devices[V]` attempts so evidence is not re-read; events already consumed (seq <= `reconciled_seq`) are never replayed. Admin pause is one click without confirmation (the safe direction); resume and promote need confirmation. `reconcile` must stay under 80 code lines: split into `_fold_event`, `_apply_installed`, `_apply_failure`, `_trip_breakers` (today it is 64 lines [VERIFIED: ran `scripts/check_function_size.py report`]).

### 4. Low-battery margin for server-side install gating

Facts [VERIFIED: server/device_policy.py:49-50 and 52-58, comment lines abridged]:
```
BATTERY_LOW_THRESHOLD_MV = 3500
BATTERY_LOW_CLEAR_MV = 3600
...
# buffer than the badge's, since a false recovery risks dying mid-refresh.
BATTERY_CRITICAL_MV = 3300
BATTERY_CRITICAL_RECOVER_MV = 3700
```
Device gate [VERIFIED: firmware/main/ota_policy.h:25] `#define FP_OTA_MIN_BATTERY_MV 3500u`, refusal at `<=` including unknown. Measured figures in `hardware/BATTERY-MODEL.md` [VERIFIED: lines 305 and 296-298]: about 0.488 mAh per wake at about 14 s awake and about 125 mA while awake; no OTA energy and no voltage-sag measurement exist. Repo curve: 3500 mV = 15 %, 3600 = 25 %, 3700 = 33 % [VERIFIED: ran `device_policy.battery_percent`]. Both real hardware profiles carry a per-type value `critical_recover_mv` [VERIFIED: server/hardware.py:71-79 (`critical_recover_mv: int` in `BatteryProfile`) and the legacy profile's `critical_recover_mv=device_policy.BATTERY_CRITICAL_RECOVER_MV`].

**Recommendation: refuse any install offer unless `battery_mv >= profile.battery.critical_recover_mv` (3700 mV today), and also when the reading is unknown or `battery_low_active` is true.**
- At least as strict as the device (3700 > 3500; unknown refused like the device's 0 sentinel), and it uses this request's own `X-Battery-Mv` instead of the stale poll-state latch that lags one cycle.
- Source of the number: the only existing repo value that says "enough charge to risk a mid-refresh operation" is `BATTERY_CRITICAL_RECOVER_MV`; an update does two panel refreshes, a 1.4 MB TLS download and a flash write, strictly more than one refresh. Per-type via the profile, so a measured EE04 value can replace it without code change.
- Energy is not the constraint (a few mAh against 3000 to 10000 mAh packs [ASSUMED: OTA energy not measured]); voltage sag under Wi-Fi plus flash write is, and it is unmeasured, so the margin is judgement [ASSUMED]. Cost: installs wait while a frame sits between 3500 and 3700 mV (about 15 to 33 % on the legacy curve), at most days on the 10000 mAh pack.
- Critical never overrides it nor quiet hours (decision D-03); the gate is evaluated after eligibility for every source (scheduled, recommended, critical).
- The device-side refusal stays authoritative; the server gate is an additional, earlier one.

### 5. Quiet-hours data source and evaluation (D-08)

Source: the frame's own `device_config.json` (`quiet_hours_enabled`, `quiet_hours_start`, `quiet_hours_end`, `timezone`). byos already reads it per request through `read_quiet_hours`/`read_timezone` [VERIFIED: stub-server/byos_sleep.py:148-185]. The pure helper `device_policy.quiet_hours_status(config, now_epoch)` returns `(seconds_remaining, end_hm)` or `(None, None)` and never raises [VERIFIED: server/device_policy.py:340-357], with the timezone from `timezone_for(config)`. Evaluate once at offer time on the server clock: `in_quiet_hours = quiet_hours_status(cfg, time.time())[0] is not None`. One config read feeds quiet hours and the three update keys (add `read_update_inputs(state_dir)` to the shared leaf module, not to the Apache-licensed `byos_sleep.py`).
"Next allowed wake" needs no scheduler: `quiet_hours_sleep_s` already extends `sleep_s` to the window end [VERIFIED: byos_sleep.py:235-257], so the next wake after a withheld offer lands at the window's end, where the same decision offers it. Display-off does not withhold (unchanged). A wake that lands a few seconds before the boundary is withheld and re-wakes (existing behaviour, no new loop).
**Behaviour change to flag:** today quiet hours never withhold any offer, pinned by [VERIFIED: stub-server/test_ota_offer.py:345-347] "Quiet hours and display-off still change sleep_s, but never withhold the offer." Recommended rule: one gate for every source (an admin schedule waits for quiet hours to end as well). That test must be rewritten deliberately in the wiring PR (offer present with display-off, withheld inside quiet hours). Owner confirmation requested.

### 6. Owner and admin UI

**Facts that shape it.** The old Update page is retired to the Console Fleet "Versions" view of a frame; its route is `ADMIN_ONLY` [VERIFIED: companion/routes.py:194-201 and companion/fleet_moves.py:74-90]. Owners see no firmware information today. `Device` "Never carries a MAC, token or secret" [VERIFIED: companion/device_scope.py:30-33], while `device_report.json` and `policy.devices` are keyed by MAC. File ceilings [VERIFIED: companion/test_structure_guards.py:40-41]: `FILE_LINE_LIMIT = 1500`, `FUNCTION_LINE_LIMIT = 80`; `update_page.py` is 885 lines, so the real driver for new modules is concern separation and test locality, not the file ceiling.
**Resolver:** a server-side function `frame_update_state(registry, report, mac, settings, now) -> FrameUpdateState` in `server/firmware/frame_update.py`; the companion maps the device id to the MAC through its fleet connection inside the handler or view-model builder and passes only facts (running version, reported_at, last result, available release with direction and notes, mode, accepted, postponed until) to templates. A leakage test (like Phase 72's non-admin leakage test) asserts no MAC, token, other frame's data and no raw token string appears on any non-admin page.
**Update-view per frame:** `update_view()` currently picks `_most_recent_device_entry()` of the type (comment: "single-frame UI") [VERIFIED: offer.py:334-350], so a frame's Versions page can show another same-type frame's running version. Add `update_view(registry, report, now, device_id=None)` (default keeps old behaviour and tests) and pass the selected frame's MAC.

| Surface | Module | Route (access) | Notes |
|---------|--------|----------------|-------|
| Owner card: installed version, last install result, mode switch, ask-me card | `companion/pages/update_card.py`, placed on the frame's Device page | GET existing page | "Update available" with EN/FR summary, Accept and Postpone; failed install worded "stays on X"; works without script (two forms) |
| Mode, accept, postpone | `companion/frame_update.py` `ROUTES` | `POST /frame-update/mode|accept|postpone` (`OWNER_DEVICE`, `csrf=True`) | Distinct from the global admin `/update/*`; accept only when the posted version equals the current recommended; postpone presets 1, 7, 30 days, clamped to 30 |
| Home note | `companion/pages/home_update_note.py`, chained like `home_diag_note` in `home_page.render` | none | Only when an ask-me update waits or the last install failed; one calm sentence, link to the card |
| Admin controls: recommended (set/clear), pause, resume, critical, retry frame | `companion/release_policy.py` `ROUTES`, `companion/pages/release_policy_card.py` | `POST /update/recommend|pause|resume|critical|retry` (`ADMIN_ONLY`, `csrf=True`, audited) | Rendered inside the existing Versions view; promote and resume use the server-side confirm page that lists affected frames (count and names, per mode); pause is one click |
| Per-frame table (admin) | same card | none | name, running version, mode, last result, attempts, accepted/postponed |
| Release chips | small edit in `update_page._history_row_html` / `_status_chip_html` | none | "Recommended", "Paused", "Critical" |

Requirements for each new route: a row in the route x role x owner matrix (`companion/test_access_matrix.py` dictionary near `("POST", "/update/install"): ADMIN_ONLY` and the `test-support/matrix_rows_*.py` files), an entry in `_PAGE_AND_IMAGE_KEYS` or `CSRF_ROUTE_KEYS` equivalent (or `csrf=True` on the Route), an Activity label per new audit action (`companion/pages/audit_page.py`, same table as `release.install`) with French text, and no secret in logs. i18n: every string through `i18n.msg("update_policy.<slug>", "English")` with the French in `companion/i18n_fr/update_policy.py`; the catalogue tests enforce French for every id, typographic apostrophe (U+2019), a no-break space before `:` `;` `?` `!`, and matching placeholders [VERIFIED: companion/test_i18n.py test names `test_every_message_id_has_english_and_french`, `test_every_catalog_value_uses_the_typographic_apostrophe`, `test_every_catalog_value_uses_nbsp_before_punctuation`, `test_catalog_placeholders_match_between_key_and_value`].
**Release notes in two languages (UPD-02):** manifest notes are English commit subjects [VERIFIED: scripts/fw_release_manifest.py:126-155 `clean_notes`/`commit_notes`] and unsuited to owners. Store an admin-authored `summary: {en, fr}` on the recommended pointer, entered on the promote confirm page (required for ask-me visibility, optional otherwise); the card falls back to the English first note if the summary is empty. Language chosen with `i18n.current_lang()`.

### 7. Day-one safety

On deploy no document changes and no frame starts an installation:
1. No `policy.recommended` in any type document, so `source` is none for every frame and `firmware` is `null` (live frame and EE04 included). An active manual schedule, if the owner had one at deploy time, keeps working as today (owner-chosen), now with the battery and quiet-hours gates added; check the Versions view for an active schedule before any deploy.
2. No write at deploy: nothing in `activate.sh` or `fleet_migrate` changes; no `device_config.json` migration (frames default to automatic, which is inert without a pointer). The earlier research proposed writing ask-me to existing frames; locked decision D-01 supersedes it, so no per-frame migration exists.
3. First promotion is the real go-live for every automatic frame of the type: the promote confirm page lists the affected frames; the owner follows the runbook (EE04 first, then the live frame via an explicit schedule, then promote).
4. Pause withdraws offers, not images: `/fw/<sha>.bin` stays served for any registered release [VERIFIED: stub-server/byos_server.py:580-591 `_is_registered_release` and docstring "Downloads are content-addressed and unauthenticated; which device may fetch a binary is decided by the offer"]. A frame already downloading when the admin pauses finishes (unavoidable race; document).
**Interaction with the freeze test:** `stub-server/test_measured_fields_freeze.py` pins the display keys, `firmware: null`, and which headers reach `device_report.json` (`probe_effects`). The wiring PR must keep: a plain poll with no header and no offer writes nothing (existing `test_nothing_written_when_no_header_and_no_offer`), and no new header is parsed. Run it in every PR touching byos.
**Proof tests:** (a) legacy-shaped registry (`test-support/skypane_legacy_registry.py write_legacy_registry`) plus a live-like frame (`seed_live_like_state`) and a `device_config.json` with no update keys: poll returns `firmware: null`, `registry.json` bytes unchanged after load and after polls; (b) the I1 sweep invariant; (c) previous-release emulation: a literal copy of the previous `_normalise_registry` key set reads a new document and still yields the same schedule, releases and floor; the previous writer drops `policy` and new code then reads the default without error; same for the previous `load_device_config` key list.

### 8. Plan slicing (one concern per PR, tests first)

| # | PR | Concern | Depends on | Notes |
|---|----|---------|-----------|-------|
| 1 | Typed version helpers | Extract `server/firmware/versions.py` (typed leaf) and re-export from `offer.py`; no behaviour change; add module to mypy `files` and the strict override | none | Avoids `warn_return_any` errors when the new typed module would import untyped `offer.py` functions |
| 2 | Settings keys | `server/update_settings.py`; carry the three keys through `device_config` load/merge/save; write only when non-default; fail-open reader; previous-writer-drops-keys test | none | Parallel with 1 |
| 3 | Offer table (pure) | `offer_policy.py` plus `test_offer_policy.py` (table, sweep, several-frames); unused by production yet | 1 | Tests written first |
| 4 | Policy document | `policy` normaliser/serialiser, `set_recommended` (refuses bench, below floor, missing image file, wrong type), `pause`, `resume`, `set_critical`, `reset_attempts`, `schedule_release` reset; apply_reconcile whole-document compare; previous-release and day-one byte tests | 1 | Locked under `registry_lock` |
| 5 | Per-device reconcile and breaker | restructure `reconcile`; per-(device, release) accounting by version; `last_result`; breaker; `compute_offer` per-device attempts; deliberately rewrite the type-wide failure tests (`test_reconcile_still_counts_failures_of_the_second_frame_after_the_first_installed` and the schedule `failed` cases) | 3, 4 | UPD-05, UPD-08 pure proofs |
| 6 | byos wiring | `_record_device_report_and_offer` calls `decide_offer` with battery, quiet hours, settings; helpers extracted to stay < 80 code lines; rewrite the quiet-hours test; HTTP multi-frame tests; day-one HTTP proof; freeze test | 2, 3, 4, 5 | The tracer: "promote, frame A offered, A installs, B still offered, one frame's three failures leave the others offered" |
| 7 | Per-frame views | `update_view(device_id=)`, `frame_update_state`, admin policy facts in the view | 4, 5 | Pure |
| 8 | Admin Releases UI | routes, confirm pages, banner, per-frame table, chips, audit labels, matrix rows, EN/FR, browser test | 4, 7 | `ADMIN_ONLY` |
| 9 | Owner card | card, mode/accept/postpone routes, Home note, EN/FR, matrix rows, leakage test, browser test | 2, 7 | `OWNER_DEVICE` |
| 10 | Docs and gates | `ARCHITECTURE.md` persistent-state map and module list, `deploy/README.md` promotion/pause/rollback runbook, CLI `list` showing policy, mypy list additions, rollout note stating no deploy | all | No deploy, no workflow trigger |

Parallel waves: (1, 2) then (3, 4) then 5 then 6 then 7 then (8, 9) then 10. Keep the phase off `stub-server/byos_server.py` conflicts with other phases (Phase 72 is complete; Phase 74 touches `server/firmware/frame_set.py` and console pages, so rebase `companion/console/fleet_view.py` edits).

### Anti-Patterns to Avoid
- **Reusing `cancel_schedule()` as pause:** it refuses once any frame acknowledged the offer; pause must not depend on `acknowledged()`.
- **A default-valued key at read time that starts installs** (`.get("update_mode", "auto")` is fine only because no pointer exists; never add a pointer default).
- **Deriving attempts from the 50-event ring** (offered events churn it).
- **Counting events instead of distinct frames** for the breaker.
- **Putting the MAC in a template or a log line.**
- **Adding a response key** for critical or reason (frozen set of six keys).
- **Growing the three over-budget functions in place** (`_handle_display` 65, `_record_device_report_and_offer` 55, `reconcile` 64 code lines of 80).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Atomic, locked writes | temp-file-rename or a new lock | `atomic_io.atomic_write` under `registry_lock` / `exclusive_lock` | Module docstring rule; crash safety and cross-process exclusion already solved |
| Quiet-hours arithmetic | your own window/DST logic | `device_policy.quiet_hours_status` / `seconds_until_quiet_hours_end` | DST-safe, wraps midnight, never raises |
| Battery curve or thresholds | new constants | `hardware.get_profile(type).battery.critical_recover_mv` | Per-type, provenance-tracked |
| Version ordering and floor | regexes in new places | `parse_version`, `at_or_above_floor`, `VERSION_RE` (from `versions.py`) | One definition; device `fp_ota_version_parse` mirrors it |
| CSRF, access, audit | custom checks | `Route(..., csrf=True)`, `Access` constants, `audit.record_standalone` | Default-deny matrix test enforces completeness |
| Two-step confirmation | JS-only dialog | the server-side confirm page pattern of `update_install_confirm_page` | Works with scripts blocked; it is the real gate |
| Translation | inline French strings | `i18n.msg(id, english)` plus `i18n_fr/<area>.py` | Catalogue tests enforce coverage and typography |

**Key insight:** every part of this phase is a composition of existing, tested primitives; the risk is in state shape and compatibility, not in algorithms.

## Runtime State Inventory

Not a rename or migration phase, but it adds persistent state, so the five categories are answered explicitly:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `firmware/registry*.json` gains optional `policy`; `device_config.json` of each frame gains up to three optional keys; `device_report.json` unchanged | Expand-only code; no data migration; both loaders tolerant |
| Live service config | None outside git (no external service config) | None |
| OS-registered state | None (no new unit or timer; reconcile already runs in the existing poll loop) | None |
| Secrets and env vars | None new | None |
| Build artifacts | None (stdlib only, no package change) | Add new typed modules to the mypy `files` list and the strict override group |

## Common Pitfalls

### Pitfall 1: Previous release strips the new state on its next write
**What goes wrong:** after a server rollback, `publish_release` or `apply_reconcile` rewrites the registry and drops `policy`; a settings save drops `update_mode`. **Why:** both normalisers rebuild from a fixed key list. **Avoid:** accept loss because it is fail-safe; test it; runbook line "re-check the Releases page after a rollback". **Signs:** pointer missing after a rollback and roll-forward.

### Pitfall 2: A pause that does not reach the frame that is already waiting
**What goes wrong:** the offer was served on the last wake; the frame starts the download after the pause. **Avoid:** document; breaker and pause remove offers at the next wake only. The release image stays downloadable by design.

### Pitfall 3: Promotion is the go-live for everyone
**What goes wrong:** promoting a release makes every automatic frame of the type install at its next allowed wake. **Avoid:** confirm page listing affected frames; promote refuses bench builds, releases below the floor, releases whose image file is missing or wrong size (otherwise every frame reports `fail-download` and the breaker fires on a server fault), and a wrong-type release.

### Pitfall 4: Per-frame table shows another frame's version
`update_view` selects the most recently reported same-type frame. Pass `device_id`.

### Pitfall 5: Event ring churn and attempts
Offered events for a frame that keeps being offered flood the 50-event ring; counts must come from the persisted per-device record. Optional hardening: skip appending an `offered` event when the newest event is already `offered` for the same version (keep the first-offer event the cancel-race test relies on).

### Pitfall 6: mypy `warn_return_any` through untyped imports
A strict-typed new module importing untyped `offer.py` helpers gets `Any` returns. Extract `versions.py` first (slice 1) or wrap in `bool()`/`cast`.

### Pitfall 7: CI gates that bite this phase
`scripts/check_function_size.py` 80 code lines (production Python under server, stub-server, companion, deploy, scripts; tests exempt); `scripts/check_comment_history.py` (no requirement, decision, phase or seed ids in comments or docstrings: write "the administrator's explicit schedule", never "D-03" or "UPD-05"); `scripts/check_spdx_headers.py` (new Python files carry `# SPDX-License-Identifier: AGPL-3.0-only`; do not add code to the Apache-licensed `stub-server/byos_sleep.py`); ruff E4/E7/E9/F; coverage `fail_under = 96`; the behaviour-over-source rule (`companion/test_suite_guards.py`: tests assert served HTML or behaviour, never source text or `.planning/`); typographic apostrophes in French.

### Pitfall 8: Stale references in planning text
The roadmap and workstream docs say `stub-server/test_phase47_freeze.py`; the file is `stub-server/test_measured_fields_freeze.py`. Use the real name in every plan and verification command.

### Pitfall 9: Quiet-hours change is a behaviour change
It changes today's pinned manual-schedule behaviour; the existing test and the (admin) copy "installs at the next wake" on the Update page (`SCHEDULED_SENTENCE_*`) should say when quiet hours end; those strings already have a held variant (`SCHEDULED_SENTENCE_HELD_TEMPLATE`) driven by next-wake state.

## Code Examples

Proposed design (new code, not existing code). Constants and tokens quoted from the verified blocks above.

### Decision skeleton
```python
def decide_offer(i: OfferInputs) -> OfferDecision:
    decision = eligibility(i)
    if decision.offer is None:
        return decision
    if i.in_quiet_hours:
        return replace(decision, offer=None, reason="quiet_hours")
    if not _battery_ok(i):
        return replace(decision, offer=None, reason="battery")
    return decision

def _battery_ok(i: OfferInputs) -> bool:
    return (i.battery_mv is not None and not i.battery_low_active
            and i.battery_mv >= i.battery_min_mv)   # critical never bypasses this
```

### Breaker core (inside the pure reconcile helper)
```python
def _trip_breakers(policy, now):
    for version, evidence in policy["breaker"].items():
        if version in policy["paused"] or len(evidence) < BREAKER_DISTINCT_FRAMES:
            continue
        policy["paused"][version] = {
            "by": "breaker", "reason": "early_failures", "at": now,
            "frames": len(evidence),
            "tokens": sorted({e["token"] for e in evidence.values()}),
        }
```

### byos wiring shape (keeps the lock order, adds one helper)
```python
with firmware_registry.registry_lock(state_dir), _device_report_lock:
    registry = _registry_for_type(state_dir, hardware_type)
    inputs = _offer_inputs(registry, entry, device_id, hardware_type, headers,
                           device_state_dir or state_dir, base_url)   # reads config once, fail-open
    offer = None if withhold_offer else offer_policy.decide_offer(inputs).offer
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| One schedule per type, cleared on first install | `installed_by` + still-due check | PR #694 | UPD-08 mostly satisfied for known frames |
| Type-wide attempt counter | per-(device, release) attempts + fleet breaker | this phase | UPD-05 |
| Quiet hours never gate an offer | one gate for every source | this phase | behaviour change flagged |
| Offer by "differs from running" | automatic source upgrade-only; schedule keeps downgrades | this phase | protects soaks |

**Deprecated/outdated:** the architecture research's claim that `reconcile()` "sets it to None on the first installed event" (superseded by #694); the phrase "update_page.py under a size guard" (the file ceiling is 1500, the function ceiling 80).

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Install battery gate of 3700 mV (profile `critical_recover_mv`) is sufficient; voltage sag during OTA is unmeasured | 4 | Too low risks mid-update brownout (device rolls back, but the redraw is lost); too high delays updates |
| A2 | Breaker early window 72 h from promotion/schedule | 3.3 | Too short misses slow failures; too long trips on unrelated frame-local failures |
| A3 | Automatic source is upgrade-only | 2 | If the owner wants the pointer to downgrade frames, rollback needs a different tool |
| A4 | Unrecognised `update_mode` string reads as `ask` | 1.7 | A typo would hold a frame back instead of updating it |
| A5 | OTA energy is a few mAh and not the limiting factor | 4 | Gate rationale shifts to energy |
| A6 | Co-managers may change mode and accept (`OWNER_DEVICE`), like other settings | 6 | Product choice; `OWNER_ONLY_DEVICE` is the alternative |
| A7 | Quiet hours should also hold admin-scheduled installs | 5 | Changes a pinned manual behaviour |
| A8 | Postpone presets 1, 7, 30 days | 6 | Cosmetic |
| A9 | Retry-frame admin action is wanted for a frame that exhausted 3 attempts | 1.8 | Without it a stuck frame waits for the next release |

## Open Questions

1. **Frames that exhaust three attempts** — what we know: attempts are per (device, release), no decay; what's unclear: whether the owner wants a manual retry; recommendation: add an admin `retry` action (A9).
2. **Admin-scheduled installs and ask-me frames** — a schedule ignores mode (legacy); recommendation: keep, and word it "administrator install" on the page.
3. **Stale device entries** — removed frames keep a schedule open; recommendation: accept now, revisit if noticed.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | all | yes | 3.14.7 | none needed |
| pytest, xdist, ruff, mypy | tests and gates | yes (`server/.venv/bin`) | present | none needed |
| Playwright Chromium (browser tests) | owner/admin UI tests | not probed locally | CI installs it (a missing browser fails CI) | run browser tests in CI |
| Real hardware | none (no firmware change) | n/a | n/a | n/a |

Missing dependencies with no fallback: none.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9 (+ xdist, cov) via `server/.venv/bin/python3 -m pytest`; ruff; mypy; two repo gate scripts |
| Config file | `pyproject.toml` (testpaths, `fail_under = 96`, mypy `files` list) |
| Quick run command | `server/.venv/bin/python3 -m pytest -q -n 4 server/firmware stub-server/test_ota_offer.py stub-server/test_ota_fleet_regression.py stub-server/test_measured_fields_freeze.py` |
| Full suite command | `./scripts/run-all-tests.sh` |
| Gates | `server/.venv/bin/ruff check .`, `server/.venv/bin/mypy`, `python3 scripts/check_function_size.py check ...`, `python3 scripts/check_comment_history.py check`, `python3 scripts/check_spdx_headers.py` |

### Phase Requirements to Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| UPD-01 | mode default auto incl. live frame; ask stored only when chosen; settings save carries keys; fail-open reader | unit + route | `pytest server/test_update_settings.py companion/test_frame_update_routes.py` | Wave 0 |
| UPD-02 | ask-me card shows EN/FR summary; accept requires current pointer; postpone clamps to 30 days, expired postpone re-offers | pure + page | `pytest server/firmware/test_frame_update.py companion/test_update_card.py` | Wave 0 |
| UPD-03 | paused first in decision, withheld after acknowledgement, per release and type; resume restores | pure + HTTP | `pytest server/firmware/test_offer_policy.py stub-server/test_update_policy_offer.py` | Wave 0 |
| UPD-04 | critical skips only the mode gate; never battery or quiet hours (sweep I3, I4) | pure | `pytest server/firmware/test_offer_policy.py` | Wave 0 |
| UPD-05 | one frame's 3 failures never pause the type; two distinct frames inside 72 h do; boundary at 72 h; resume clears evidence | pure | `pytest server/firmware/test_reconcile_policy.py` | Wave 0 |
| UPD-06 | no pointer gives no offer (I1); pointer offers automatic frames only; bench, below-floor, missing image refused at promotion | pure + registry | `pytest server/firmware/test_registry_policy.py` | Wave 0 |
| UPD-07 | owner card shows installed version, last result, failed install with "stays on"; per-frame `update_view(device_id)`; no MAC or other frame data on non-admin pages | page + leak | `pytest companion/test_update_card.py companion/test_update_leakage.py` | Wave 0 |
| UPD-08 | A installs, B and never-reported C still offered; schedule path regression retained | pure + HTTP | `pytest server/firmware/test_offer_policy.py stub-server/test_update_policy_offer.py` | Wave 0 |
| D-05 | previous release reads new docs; new code reads old docs byte-identically; previous writer drops keys safely | unit | `pytest server/firmware/test_policy_compat.py` | Wave 0 |
| Day-one | legacy registry + live-like frame + config without keys: `firmware: null`, registry bytes unchanged | HTTP | `pytest stub-server/test_update_policy_offer.py stub-server/test_measured_fields_freeze.py` | Wave 0 |

### Sampling Rate
- **Per task commit:** the quick run command (about 4 s).
- **Per wave merge:** quick run plus `pytest companion -n auto -k "update or frame_update or release_policy or access_matrix or i18n"` and the gates.
- **Phase gate:** full suite green, mypy, ruff, size, comment-history, SPDX gates, coverage >= 96, before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `server/firmware/test_offer_policy.py` — table, cross-product sweep, several-frames cases (UPD-03/04/06/08)
- [ ] `server/firmware/test_registry_policy.py`, `test_reconcile_policy.py`, `test_policy_compat.py` — document, breaker, previous-release emulation (extend `test-support/skypane_legacy_registry.py` with a previous-release reader/writer emulator and a policy-bearing document builder)
- [ ] `server/test_update_settings.py` — settings keys and carry-forward
- [ ] `stub-server/test_update_policy_offer.py` — HTTP multi-frame and day-one tests (reuse `seed_fleet`/`FrameServer`, N frames of one type)
- [ ] `companion/test_release_policy_routes.py`, `companion/test_frame_update_routes.py`, `companion/test_update_card.py`, `companion/test_update_leakage.py`, a browser test for the card and the admin controls; matrix rows
- [ ] mypy `files` and strict override: `server/firmware/versions.py`, `offer_policy.py`, `frame_update.py`, `server/update_settings.py`
- Rewrites (not new): `stub-server/test_ota_offer.py::test_offer_present_during_quiet_hours_and_display_off`; `server/firmware/test_firmware_registry.py::test_reconcile_still_counts_failures_of_the_second_frame_after_the_first_installed` and the `failed`-state cases; `companion/test_update_page.py` for new chips

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no change | existing Auth0 sign-in |
| V3 Session Management | no change | existing session and CSRF token |
| V4 Access Control | yes | `ADMIN_ONLY` for pointer/pause/critical/resume/retry; `OWNER_DEVICE` for mode/accept/postpone; default-deny matrix rows for every new route; owner may touch only a frame they have access to |
| V5 Input Validation | yes | version matches `VERSION_RE` and length cap before any use; mode is a closed enum; postpone duration is a closed preset set and clamped; summary length-capped and escaped; accepted version must equal the current pointer |
| V6 Cryptography | no | images stay signed and verified by the device (`firmware/SIGNING.md`); no new crypto |
| V7 Logging | yes | log type name and version only; no MAC, token or secret; audit rows for admin actions |
| V8 Data protection | yes | MACs live only in the existing firmware documents; templates never receive a MAC |

### Known Threat Patterns for stdlib Python server + companion
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Co-manager or other user posts accept/mode for another frame (IDOR) | Elevation | device-scoped route with ownership gate; matrix rows |
| Forged accept of a version that is not the pointer | Tampering | server compares to the current pointer; offer also requires `accepted == target` |
| CSRF on promote or pause | Tampering | `csrf=True`; server-side confirm page for promote and resume |
| Hostile or corrupt `policy` document growth | Denial of service | tolerant loader with caps, field-by-field drops |
| Promoting a missing or wrong-type image | Denial of service | promotion checks image file, size, type, floor, bench |
| Information leak of other frames' state or MACs to an owner | Information disclosure | facts-only view model; leakage test over every non-admin page |

## Sources

### Primary (HIGH confidence: read this session)
- `server/firmware/registry.py`, `server/firmware/offer.py`, `server/firmware/frame_set.py` (imports only), `server/firmware/cli.py` (header, `cmd_list`)
- `stub-server/byos_server.py` (offer composition, display handler), `stub-server/byos_sleep.py`, `stub-server/measured_fields_freeze.json`, `stub-server/test_measured_fields_freeze.py`, `stub-server/test_ota_offer.py`, `stub-server/test_ota_fleet_regression.py`
- `server/device_config.py`, `server/device_policy.py`, `server/hardware.py`, `server/poll_cycle.py` (reconcile call), `server/polling/fleet_cycle.py`
- `firmware/main/ota_policy.c`, `ota_policy.h`, `state_machine.c` (OTA branch), `ota.c` (boot check)
- `hardware/BATTERY-MODEL.md`
- `companion/pages/update_page.py`, `companion/routes.py`, `companion/console/fleet_view.py`, `companion/fleet_moves.py`, `companion/device_scope.py`, `companion/test_structure_guards.py`, `companion/pages/home_page.py`, `home_diag_note.py`, `companion/i18n.py`, `companion/i18n_fr/`
- `pyproject.toml`, `scripts/check_function_size.py` (ran `report`), `test-support/skypane_legacy_registry.py`, `test-support/skypane_frame_server.py`
- Planning: 73-CONTEXT, REQUIREMENTS, STATE, ROADMAP (Phase 73 and coordination), research SUMMARY/ARCHITECTURE/PITFALLS, SEED-018, 72-02-PLAN (previous-release proof pattern)

### Secondary / Tertiary
- None; no web source was needed, the phase is internal design over this repository.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH (stdlib only, existing primitives)
- Architecture: HIGH on integration points and compatibility facts; MEDIUM on the breaker window and battery number (judgement, flagged A1 and A2)
- Pitfalls: HIGH (each cites a read file or a ran command)

**Research date:** 2026-12-03
**Valid until:** 30 days, or until Phase 74 changes `server/firmware` or `companion/console` (re-check merge points)
