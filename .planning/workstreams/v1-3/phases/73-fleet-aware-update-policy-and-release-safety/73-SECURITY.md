---
phase: "73"
slug: "fleet-aware-update-policy-and-release-safety"
status: verified
# threats_open = count of OPEN threats at or above workflow.security_block_on severity (the blocking gate)
threats_open: 0
asvs_level: 1
block_on: high
created: "2026-12-06"
---

# Phase 73 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.
> Audited against the merged code at origin/main 448ecd44. Verdict: **SECURED**.

Method: every threat in the thirteen `<threat_model>` blocks (73-01 to 73-13) was checked
against the implemented code, not against the plans or summaries. A mitigation counts as
closed only when the cited control exists at the cited place and the test named beside it
exercises it. Beyond the register, the auditor ran independent probes (route x role x frame
access matrix, offer rules over hostile device values, hostile and corrupt registry files,
hostile form values, escaping of every administrator- and release-supplied string, response
leakage of addresses and other frames' data). The probes ran against the code with no
modification and wrote nothing to the repository. No gap was found.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| frame -> device server | `X-Fw-Version`, `X-Ota-Result`, `X-Battery-Mv`, `X-Hw-Type` on a token-authenticated poll | untrusted headers; parsed by anchored patterns, the hardware type comes from fleet.db and a claim can only withdraw an offer |
| registry and device-report files -> offer decision | read fail-open on every poll; a corrupt or hostile file must never produce an offer | per-type policy object, per-frame rows |
| owner settings file -> offer decision | `update_mode` and `update_accepted_version` read fail-open each poll | owner choice (two modes, one release tag) |
| administrator browser -> companion POST | form fields (type, version, frame id, confirm, critical) | untrusted text; checked before use or render |
| owner or co-manager browser -> companion POST | mode value and accepted version; frame chosen only by the device-scoped path | untrusted text |
| companion -> registry document | the only person-driven writer of the pointer, pause and critical flag | validated version and type, bounded and locked writes |
| fleet.db and device report -> companion pages | frame addresses exist in both stores | companion frame id and name only reach a page |
| administrator summary and release notes -> owner pages | free text shown to owners | escaped on render, capped on write |
| public repository -> readers | every phase document is public | placeholders only |

---

## Threat Register

Severity is the one declared in the plan. Status is CLOSED for every row; none is open, so
`threats_open` is 0 at the `high` block threshold.

| Threat ID | Category | Component | Severity | Disposition | Mitigation (evidence) | Status |
|-----------|----------|-----------|----------|-------------|-----------------------|--------|
| T-73-01 | Elevation | recommended path offering an install nobody chose | high | mitigate | No pointer gives `no_target` for every frame (`server/firmware/offer_policy.py:406-422`); the default policy has no pointer (`server/firmware/registry.py:251`) and only `set_recommended` writes one (`registry.py:1031`); `stub-server/test_update_policy_offer.py:127` | CLOSED |
| T-73-02 | Tampering | wrong image offered to a type | high | mitigate | Integrity gate: release in this document, same type, same digest, not bench (`offer_policy.py:325-340`); byos re-check of the matched release and type (`stub-server/byos_server.py:546-555`); `server/firmware/test_offer_policy.py:172,179` | CLOSED |
| T-73-03 | Denial of service | install on a low battery | high | mitigate | Recommended offers need this request's own reading at or above the profile recover level; unknown is refused; the latch also refuses (`offer_policy.py:425-454`); profile level passed at `byos_server.py:1131`; reading parsed to 1-10000 mV digits only (`byos_server.py:370-387`); `test_offer_policy.py:208`, `test_update_policy_offer.py:165` | CLOSED |
| T-73-04 | Tampering | hostile `policy.recommended` in the file | medium | mitigate | Field-by-field normaliser; a malformed pointer reads as none; summaries cut at 300 (`registry.py:263-297`, `441-455`); `test_recommended_pointer.py:52,152` | CLOSED |
| T-73-05 | Information disclosure | address or token in new log lines | low | mitigate | The one log line added by the phase names version, type and reason only (`registry.py:1214-1219`); a scan of the phase's added lines finds no other print or logger call; fixture addresses only in tests | CLOSED |
| T-73-06 | Elevation | unknown `update_mode` value | high | mitigate | Any value other than absent or `auto` reads as ask me (`server/update_settings.py:29-36`), applied on load (`server/device_config.py:315`) and in the offer settings (`update_settings.py:63-77`); `server/test_update_settings.py:62`, `test_update_policy_offer.py:270` | CLOSED |
| T-73-07 | Tampering | malformed accepted version (postponement half void, see T-73-41) | medium | mitigate | `save_device_config` validates before writing and raises `ValueError` (`device_config.py:330-340`, `557`); the loader returns None for a malformed tag (`update_settings.py:39-52`); `test_update_settings.py:72,234` | CLOSED |
| T-73-08 | Denial of service | concurrent saves losing an owner's choice | low | mitigate | Keys written under `_SAVE_LOCK`, the file lock and the atomic write (`device_config.py:140`, `560-575`); `test_update_settings.py:314` | CLOSED |
| T-73-09 | Elevation | critical flag forcing an install in quiet hours or on low battery | high | mitigate | Critical lifts only the mode gate (`offer_policy.py:365-374`); quiet hours and battery are applied after eligibility (`offer_policy.py:439-454`); invariant sweeps `test_offer_policy.py:824,830,853`; `test_update_policy_offer.py:233` | CLOSED |
| T-73-10 | Elevation | a paused release still reaching an acknowledged frame | high | mitigate | `_is_paused` is checked before the version, attempts and mode gates on both sources (`offer_policy.py:242`, `308`, `389`); invariant `test_offer_policy.py:839` | CLOSED |
| T-73-11 | Tampering | one frame's data changing another frame's decision | medium | mitigate | Decision reads only the requesting device's rows (`offer_policy.py:271-294`); invariant `test_offer_policy.py:860`, table `655`; `server/firmware/test_frame_update.py:290` | CLOSED |
| T-73-12 | Tampering | hostile or oversized policy object | medium | mitigate | Bounded normaliser: 64 versions, 512 rows, 64-character ids, typed fields (`registry.py:300-455`); `test_registry_policy.py`, `test_reconcile_policy.py:383` | CLOSED |
| T-73-13 | Elevation | a pause lost on rollback re-enabling a bad release | high | mitigate | An empty policy is never written and the previous release drops the whole policy, pointer included, so nothing is offered automatically (`registry.py:675-690`); runbook (`deploy/README.md:1009-1025`); `test_policy_compat.py:125,146` | CLOSED |
| T-73-14 | Denial of service | a corrupt registry silently reset by a setter | medium | mitigate | Every setter loads through `_load_registry_for_write`, which moves a corrupt file aside and raises (`registry.py:624-657`; setters `1031-1160`); `test_registry_policy.py:470` | CLOSED |
| T-73-15 | Repudiation | an administrator brake with no trace | low | transfer | Setters store who and when (`registry.py:1114-1117`); the transferee, the companion handlers, writes the audit row for every action (`companion/release_policy.py:199-221`); see T-73-30 | CLOSED |
| T-73-16 | Denial of service | one hostile or broken frame pausing a release for everyone | medium | mitigate | Breaker needs early failures from two distinct owners (`server/firmware/offer.py`, the owner read from fleet.db by `server/firmware/registry.py`, never from device data), each frame identified by its own token (`stub-server/byos_server.py:683-686`, `byos_identity.py:54`); one frame, or one owner, only exhausts its own attempts; `test_reconcile_policy.py:469`, `stub-server/test_update_policy_fleet.py:98` | CLOSED |
| T-73-17 | Elevation | a bad release keeps reaching frames after early failures | high | mitigate | `_trip_breakers` writes a pause that both sources honour (`offer.py:291-309`, `offer_policy.py:308,389`); `test_update_policy_fleet.py:98` | CLOSED |
| T-73-18 | Information disclosure | address in the breaker log line | medium | mitigate | The line names version, type and reason only (`registry.py:1214-1219`); `test_reconcile_policy.py:631` | CLOSED |
| T-73-19 | Tampering | unbounded growth of per-device rows | low | mitigate | Only versions published in the document are accounted (`offer.py:226-233`); load caps (`registry.py:300-349`); attempts bounded (`offer.py:164-170`); `test_reconcile_policy.py:305,383` | CLOSED |
| T-73-20 | Elevation | an ask-me frame installing without its owner's accept | high | mitigate | Mode gate in `decide_offer` (`offer_policy.py:365-405`); settings read each poll and passed in (`byos_server.py:694-696`, `733-742`); `test_update_policy_offer.py:202,270` | CLOSED |
| T-73-21 | Elevation | critical install in quiet hours or on low battery | high | mitigate | Same ordering as T-73-09, exercised over HTTP (`test_update_policy_offer.py:233`) | CLOSED |
| T-73-22 | Tampering | a paused release still reaching an acknowledged frame | high | mitigate | Registry loaded and decided inside `registry_lock` on every poll (`byos_server.py:711-740`); `test_update_policy_offer.py:251` | CLOSED |
| T-73-23 | Denial of service | a settings read slowing every poll | low | accept | One small JSON read per poll, outside the locks (`byos_server.py:694-696`); see Accepted Risks Log AR-73-01 | CLOSED |
| T-73-24 | Information disclosure | frame address reaching an owner page | high | mitigate | The address is read and used only inside `frame_mac` and the per-frame helpers (`companion/firmware_frames.py:30-46`); returned dicts carry plain values only (`153-181`, `184-196`); `companion/test_firmware_frames.py`, `companion/test_update_settings_leakage.py:62` | CLOSED |
| T-73-25 | Information disclosure | another frame's data on a frame's view | medium | mitigate | `frame_update_for(ctx, device)` reads the named frame only (`firmware_frames.py:153`); two-frame tests (`test_firmware_frames.py`, `test_frame_update.py:290`) | CLOSED |
| T-73-26 | Tampering | page state disagreeing with the device server | medium | mitigate | Owner state derived from `offer_policy.eligibility` (`server/firmware/frame_update.py:6,222`); `test_frame_update.py:318` | CLOSED |
| T-73-27 | Elevation | a non-administrator promoting or un-pausing a release | high | mitigate | All seven routes `ADMIN_ONLY`, six POSTs with `csrf=True` (`companion/release_policy.py:405-426`); un-scoped routes use their own access (`companion/app.py:342-352`); default-deny decision then token check (`app.py:799-847`, `companion/access.py:77-96`); `test-support/matrix_rows_release_policy.py`; `companion/test_release_policy_routes.py:71` | CLOSED |
| T-73-28 | Elevation | an unchosen install through an accidental promotion | high | mitigate | Promote and resume (and critical on) need a confirmation page naming release and frame counts; clearing and pausing are one click (`release_policy.py:261-297`, `325-358`); `test_release_policy_routes.py:104,162` | CLOSED |
| T-73-29 | Tampering | script or oversized text in version or summaries | medium | mitigate | Version pattern and length checked before use or render (`release_policy.py:155-169`); type must be an available type (`companion/pages/update_page.py:231-240`); note built server-side, control characters removed, 300 characters (`companion/pages/release_policy_card.py:42-43`, `173-178`); `test_release_policy_routes.py:138,145,185` | CLOSED |
| T-73-30 | Repudiation | an administrator brake with no record | medium | mitigate | Every handler ends in `_finish`, which writes one audit row with action, actor, outcome and version (`release_policy.py:41-46`, `199-221`; actor from the session at `companion/audit.py:13-23`; outcome constrained at `server/fleet_db.py:1264-1265`); `companion/test_console_audit_page.py`, `test_release_policy_routes.py:125` | CLOSED |
| T-73-31 | Information disclosure | address on the confirmation page | medium | mitigate | Counts and names come from `type_rows_for` (`firmware_frames.py:199-226`; `release_policy.py:253-258`); `test_versions_per_frame.py:206` | CLOSED |
| T-73-32 | Elevation | a non-administrator resetting attempts | high | mitigate | Retry route `ADMIN_ONLY` with `csrf=True` (`release_policy.py:424-426`); matrix row in `test-support/matrix_rows_release_policy.py` | CLOSED |
| T-73-33 | Tampering | retry aimed at another type or a forged id | medium | mitigate | Frame found through `find_device`, type equality checked, address looked up server-side (`release_policy.py:361-374`; `firmware_frames.py:229-247`); `test_release_policy_routes.py:510` | CLOSED |
| T-73-34 | Information disclosure | address in the per-frame table or Retry form | medium | mitigate | Rows keyed by companion id and name (`firmware_frames.py:184-196`); form carries the companion id only (`release_policy_card.py:36`); `test_versions_per_frame.py:206` | CLOSED |
| T-73-35 | Repudiation | a retry with no record | low | mitigate | `release.retry` row with version and companion frame id (`release_policy.py:46`, `361-374`); `test_release_policy_routes.py:499` | CLOSED |
| T-73-36 | Elevation | changing the mode of a frame one cannot reach | high | mitigate | Owner routes are `OWNER_DEVICE`, device-scoped, with `csrf=True` on the POSTs (`companion/software_actions.py:112-121`; `companion/routes.py:372-376`, `380`, `388-412`); the frame comes only from the matched path after the ownership or co-manager decision (`access.py:51-96`, `companion/device_dispatch.py:52-82`); matrix `companion/test_access_matrix.py:145-147`; `test_update_settings_routes.py:111,117` | CLOSED |
| T-73-37 | Tampering | an arbitrary mode value stored | medium | mitigate | Closed set checked before the save, which validates again (`software_actions.py:53-70`; `device_config.py:330-340`); `test_update_settings_routes.py:86` | CLOSED |
| T-73-38 | Information disclosure | address, token or another frame's data on the owner page | high | mitigate | Page built only from `frame_update_for` (`software_actions.py:20-22`, `43-45`; `firmware_frames.py:153-181`); leakage tests over owner and co-manager sessions in both languages (`companion/test_update_settings_leakage.py`) | CLOSED |
| T-73-39 | Information disclosure | administrator-only facts shown to owners | low | mitigate | The owner pages render no attempts, breaker or pause facts (no reference in `companion/pages/update_settings_page.py` or `frame_settings_page.py`); `test_update_settings_leakage.py:69` | CLOSED |
| T-73-40 | Elevation | an owner accepting a release that is not recommended | high | mitigate | Accept stores a version only when it equals the target the frame's own facts offer now (`software_actions.py:73-93`); the offer rule also requires it and is upgrade-only (`offer_policy.py:343-362`); `test_update_settings_routes.py:162,170` | CLOSED |
| T-73-41 | Tampering | postponement beyond 30 days | medium | mitigate | Void by design: the postponement surface was removed (decision D-07, `73-CONTEXT.md:29`); no postpone state or field exists in code (`server/firmware/frame_update.py:11`, `companion/pages/update_settings_page.py:9,299`) and the runbook test forbids it (`deploy/tests/test_docs.py:341`) | CLOSED |
| T-73-42 | Tampering | script in the administrator summary or release notes | medium | mitigate | Escaped on every render (`update_settings_page.py:216-243`, `release_policy_card.py:225-230,540-568`, `companion/pages/update_page.py` notes list); capped at 300 on write (`registry.py:263-271`); `test_update_settings_page.py:361` | CLOSED |
| T-73-43 | Information disclosure | address or other frame's data in the card or Home note | high | mitigate | Built from `frame_update_for` (`firmware_frames.py:153-181`); leakage test over every card state and the note (`test_update_settings_leakage.py`) | CLOSED |
| T-73-44 | Information disclosure | host names or addresses in the runbook or rollout checklist | medium | mitigate | Placeholders only (`73-ROLLOUT.md:4-5`); docs test (`deploy/tests/test_docs.py:347-352`); the auditor's pattern scan of every file the phase added or changed finds no address, host name, token or key | CLOSED |
| T-73-45 | Elevation | an operator rolling back and trusting a lost pause | high | mitigate | Runbook step to re-check the Versions page after any rollback (`deploy/README.md:1009-1025`; `test_docs.py:326-338`), backed by `test_policy_compat.py` | CLOSED |
| T-73-46 | Repudiation | phase complete without proof, or a deploy without a record | medium | mitigate | `73-VERIFICATION.md` status passed with a no-deploy evidence section; tracking updated after it (`STATE.md`) | CLOSED |
| T-73-SC | Tampering | package installs | low | accept | No dependency added by the phase (the only manifest change is type-checker coverage in `pyproject.toml`); AR-73-02 | CLOSED |

*Status: open · closed · open — below high threshold (non-blocking)*
*Severity: critical > high > medium > low — only open threats at or above `high` count toward `threats_open`*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

Totals: 47 threat ids (T-73-01 to T-73-46 plus T-73-SC, which repeats in every plan and is
counted once). 44 mitigate, 2 accept (T-73-23, T-73-SC), 1 transfer (T-73-15). 47 closed,
0 open.

---

## Independent Verification Summary

Checked by the auditor, beyond the register, with no gap found:

- **Administrator-only.** `/console/versions` and the six POST routes (`/update/recommend`,
  `/update/recommend/clear`, `/update/pause`, `/update/resume`, `/update/critical`,
  `/update/retry`) refuse an owner, a co-manager, a user of an unknown role and a session
  without a user id with the same not-found answer as an unknown path; an anonymous caller is
  sent to sign in. They are not reachable under a `/devices/<id>/` prefix.
- **Anti-forgery.** Every POST route of the phase carries the token requirement; the check
  runs after the access decision, uses a constant-time compare and refuses empty values
  (`companion/auth.py:50-57`), behind the cross-site origin gate (`auth.py:177-`).
- **Owner routes.** An owner and a co-manager reach only their own frames; another owner's
  frame answers not-found, identical to an unknown frame; a malformed, upper-case,
  traversal-style or newline-bearing frame id never matches a route. Co-manager add and
  remove are owner-only (and administrator); they act on the dispatcher-authorised frame, never a
  frame named in the form.
- **Reflected input.** `?type=` is looked up in the list of types the page shows (an unknown
  value falls back to the default and is never reused); `?flash=` and the flash cookie resolve
  through fixed tables and an unknown key renders nothing; versions are pattern- and
  length-checked before use or render; every rendered value goes through the escape helper.
- **Registry writes.** Type keys are pattern-checked and then checked against the available
  types before a path is built (`registry.py:98`, `131-151`); version keys are pattern and
  length checked; image paths are built only from a 64-hex digest (`registry.py:190-197`);
  every read-modify-write runs under the cross-process lock and the same-directory atomic
  write (`registry.py:180-187`, `694-699`; `server/atomic_io.py:158`).
- **Offer rules with hostile device values.** A device cannot lift a pause, the breaker, the
  attempts bound or the mode gate with any header: a version claim counts only when it orders
  strictly below the target and at or above the floor (an absent, malformed, newline-bearing,
  equal, newer or far-future claim is refused);
  the battery reading is digits only and bounded; the hardware claim can only withdraw an
  offer. Critical passes neither quiet hours nor the battery level.
- **Audit rows.** Actor and source IP come from the session and the connection, never from request fields;
  outcome is `ok`, `failed` or `denied`; detail holds the version, the critical flag and the
  companion frame id only.
- **Release notes and summaries.** Rendered as text on every page that shows them.
- **Repository documents.** No address, host name, token or key in any file the phase added
  or changed; test fixtures use reserved or locally administered address ranges only.

Probes were run with third-party modules stubbed because the test dependencies are not
installed in the audit environment; the project test suites were not re-run by the auditor.

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-73-01 | T-73-23 | One small JSON read of the frame's settings per poll, already done for quiet hours and outside the locks; it cannot slow a poll in a way an owner could use against others | plan 73-06 (declared accept) | 2026-12-06 |
| AR-73-02 | T-73-SC | No package installed by this phase | plans 73-01 to 73-13 (declared accept) | 2026-12-06 |
| AR-73-03 | T-73-16 (residual) | The breaker's evidence threshold is a deliberate trade-off between how fast a bad release is stopped and how many different owners' frames it takes to stop one; it fails safe (a pause withholds, never installs) and an administrator can resume. With a single owner the breaker cannot trip; each frame is still bounded by its own attempts (3 per release). Tracked as a design parameter, not a defect | design decision D-09 | 2026-12-06 |

*Accepted risks do not resurface in future audit runs.*

---

## Non-Blocking Notes

Informational, below the `high` threshold, none changes a verdict:

- Requests refused before any value is parsed (a malformed version or unknown type) change
  nothing and write no audit row.
- The explicit schedule path passes an unknown battery reading by design (a frame that reports
  none must not be stranded); a known low reading and the latch still hold it.
- The frame-settings read is fail-open by declared design (plan 73-02 trust boundary): a missing
  or unreadable settings file reads as the frame's defaults, which is automatic updates, like every
  other setting. Writes are atomic, so a torn file is not expected, and every other gate (pause,
  version, attempts, quiet hours, battery) still applies. A stored value the server does not
  understand reads as ask me.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-06 | 47 | 47 | 0 | gsd-security-auditor (agent) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-06
