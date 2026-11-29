---
phase: 64-second-hardware-in-production-build-release-deploy-and-parit
plan: 14
status: partial-awaiting-owner
subsystem: owner-validation
tags: [owner-validation, lift, release, ota, hw2]
requirements: [HW2-03, HW2-04]
key-files:
  created:
    - .planning/workstreams/v1-2/phases/64-second-hardware-in-production-build-release-deploy-and-parit/64-OWNER-VALIDATION.md
---

# Phase 64 Plan 14: Owner lift, first typed release, real OTA (partial) Summary

This summary is written on 2026-11-29 from the repository records only, after the fact. The owner-gated work of this plan was done on 2026-11-15 and recorded in `64-OWNER-VALIDATION.md` as it happened. The plan has no record that every task was done as written: the failing-update case was not provoked in production (owner decision), and several fields of the evidence form are still open. The frontmatter status is therefore `partial-awaiting-owner`, the only partial value the phase's summaries define (`64-12-SUMMARY.md`). It is not a complete status.

Sources: `64-14-PLAN.md`, `64-OWNER-VALIDATION.md` (sections A to E), `64-VERIFICATION.md` (criteria 2 to 5, open points 1 and 10), `64-VALIDATION.md` (rows 64-14-*, manual-only table), and the git history of the validation record (#425 bcb21d9e, #433 b66b5e5a, both 2026-11-15; #449 9dd8eeba, 2026-11-16).

## Per-task result

| Task | Kind | Result | Who and when | Evidence and its nature |
|------|------|--------|--------------|-------------------------|
| 1. Owner checklist and evidence form | auto | Done | Agent, 2026-11-15 (#425) | `64-OWNER-VALIDATION.md` exists with sections A, B, B2, C, D, E. Its header repeats the rule that a row is `validated` only with owner evidence. The plan's acceptance wording "all status open, none filled by the agent" described the empty form at creation; the sections were later filled from owner reports. |
| 2. Written confirmation to lift the switch | checkpoint:decision | Done by the owner (a decision) | Owner, 2026-11-15 | Section A: the owner's exact words, recorded verbatim, are "Je lève le verrou du second type en production" (French, as typed in the session). Owner decision. |
| 3. Owner publishes the first signed typed release and deploys | checkpoint:human-action | Done, with gaps in the record | Release and deploy observed by the agent, 2026-11-15; lift edit reported by the owner | Section B. Tag `fw-v1.2.0`, release URL, the live assets (`skypane-fw-v1.2.0.bin`, `release.json`) and the second-board assets (`skypane-seeed-ee04-7in3-spectra6-fw-v1.2.0.bin`, `release-seeed-ee04-7in3-spectra6.json`): observed by the agent on GitHub. Deploy run 43711943313 (workflow_dispatch of ci.yml) concluded success, observed by the agent. Deploy job of CI run 43715715341 (2026-11-15 12:59 UTC, success) logged `added fw-v1.2.0 seeed-ee04-7in3-spectra6` with no "skipped" line for the second type, observed by the agent in the job log. The env-file line `SKYPANE_ENABLE_SECOND_HARDWARE=1` was added by hand and the units restarted: owner report ("oui, c'est fait", 2026-11-15), consistent with the deploy log. Not recorded: who pushed the tag, who approved the firmware-signing environment, who approved the deploy (the records do not say). Section B marks `registry.seeed-ee04-7in3-spectra6.json` on the VPS as not seen directly (open) at that point; it was pasted later under C. |
| 3b. Owner prepares the frame for production | checkpoint:human-action | Done, owner-reported | Owner, 2026-11-15 | Section B2. Frame MAC 84:c7:bb:70:b2:7c. Production-signed `skypane-seeed-ee04-7in3-spectra6-fw-v1.2.0.bin` flashed with `firmware/flash-second.sh` (owner reported `SUCCESS 84:c7:bb:70:b2:7c`). Guarded `provision.sh` run with the live frame unplugged, output "Provisioned 84:c7:bb:70:b2:7c ... Secret partition verified byte-for-byte". Registered as pending with `fleet_cli devices register-pending --hardware seeed-ee04-7in3-spectra6` (pending id p_1e8a1894), then paired by the owner with the code on the panel. All owner reports; none observed by an agent. The "production server trusts that key" field is recorded as not applicable on the server side (the frame verifies against the key built into its firmware). |
| 4. Real signed OTA and failing update | checkpoint:human-verify | Success part done, owner-reported and seen in pasted logs; failing-update part NOT done in production | Owner, 2026-11-15 (success); owner decision 2026-11-15 (failing case) | Section C: the owner scheduled fw-v1.2.1 on the Update page; the frame went from fw-v1.2.0 to fw-v1.2.1 ("C'est bon il est à jour aussi"), owner-reported. The owner pasted the registry file (`last_outcome` kind installed, version fw-v1.2.1, at 2026-11-15T15:00:20.569685+00:00; `installed_at` present on fw-v1.2.1; none on fw-v1.2.0, which was cable-flashed) and the `skypane-byos` journal (download 14:53:46, trial 14:54:46, installed 15:00:17): owner-reported, seen in the pasted records. Open in section C: the https channel was not observed directly (only implied by the https `--api-base` and a production image that refuses http), and which cycle wrote the result into the registry is not visible (`reconciled_seq` 54). Section D: the failing update was NOT provoked in production, by the owner's decision of 2026-11-15; the bench evidence of 2026-11-14 is used instead (dev profile, throwaway keys, bench server: wrongly signed `fw-v1.0.7-bench2` rejected, unit stayed on `fw-v1.0.6-bench1`, `firmware/SIGNING.md` "Bench results", `hardware/SECOND-HARDWARE-VALIDATION.md` OTA bench table). That is bench evidence, not production evidence. "Registry shows the attempt and no installed_at" is open for production; the rule is covered by automated reconcile tests only. A literal "approved" reply to this checkpoint is not recorded; the evidence above is. |
| 5. Record the owner's evidence | auto | Done, with open rows | Agent, 2026-11-15 and updates of 2026-11-15/16 (#425, #433, #449) | `64-OWNER-VALIDATION.md` carries owner sentences, tag, URLs, log lines and registry values; unverified rows stay `open`, bench evidence is labelled as such. The plan's check that only the validation record changed is not re-run here. |

## What was not done or is not evidenced

- Failing update provoked on the production frame, and the production registry showing the attempt without `installed_at` (section D): not done, by owner decision; bench evidence only.
- "Checked first: no second-type row in the production fleet database that should not start being served" (section A): never filled in, open.
- https channel of the OTA and the production poll as the writer of the result (section C): not observed, open.
- Who tagged fw-v1.2.0, approved the signing environment and approved the deploy: no record.
- Existence of `registry.seeed-ee04-7in3-spectra6.json` on the VPS was first an open field (section B); the later pasted registry content (section C) is owner-reported.

## Records elsewhere

- `64-VERIFICATION.md` criteria 2 to 4 are VALIDATED from this evidence; criterion 5 is "VALIDATED BY BENCH EVIDENCE for the failing-update part; success part VALIDATED on the owner's report", open sub-points (a) https, (b) writer of the result, (c) no failing update in a production registry. Phase 64 was closed on 2026-11-29 with these open points listed (open point 1).
- Extra owner-scheduled observation: the live frame also installed fw-v1.2.0 and fw-v1.2.1 over the air from the production channel (section E of the validation record; journal in section C).
- Defects found while preparing this step (section E): the deploy README told the administrator to use a console "Register a frame" form that does not exist (the CLI was used); `fleet_cli` needs `SKYPANE_ENABLE_SECOND_HARDWARE=1` in its own environment (documented later, `64-VERIFICATION.md` criterion 8, #426); two Fleet view defects for a non-live frame were fixed in PR #430.

## Deviations from plan

None recorded by an agent. The owner decided not to provoke the failing update in production (section D); this is a decision, not a completed task.

## Self-Check: PASSED
