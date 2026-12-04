---
phase: 74-frame-preparation-from-the-admin-console
plan: 12
subsystem: companion-console
tags: [prepare-page, step-movement, verdict-alerts, web-serial-detection, first-contact-polling, done-panel, bilingual, browser-tests]
requires: [74-08, 74-11]
provides:
  - companion/static/frame-prep/app.js with feature detection of Web Serial, one model from which the step in progress, the controls and the alert's place are derived, verdict and failure wording, a Try again control, the done panel, the first-contact polling and the prepared-frames list refresh
  - the Try again button and the finished-panel, unsupported-browser, 503, 429 and first-contact strings in English and French
  - companion/browser/test_browser_frame_prep_flow.py (23 tests) and test_browser_frame_prep_states.py (9 tests)
affects: [74-13 to 74-16 (documentation and remaining prepare work), 74-17 (Reset a frame reuses the alert placement and the Prepare button hiding)]
tech-stack:
  added: []
  patterns: [one render function of a small model, alert node moved into the step in progress, polling on the page clock with a deadline check and an in-flight guard, list refreshed from the server's own rendering]
key-files:
  created:
    - companion/browser/test_browser_frame_prep_flow.py
    - companion/browser/test_browser_frame_prep_states.py
  modified:
    - companion/static/frame-prep/app.js
    - companion/pages/prepare_page.py
    - companion/i18n_fr/admin_prepare.py
    - companion/static/style-admin.css
    - companion/testdata/render_baseline.json
    - companion/browser/test_browser_frame_prep_page.py
    - test-support/frame_prep_browser_support.py
    - .claude/skills/sketch-findings-skypane/SKILL.md
    - .claude/skills/sketch-findings-skypane/references/page-patterns.md
requirements: [TOOL-01, TOOL-03, TOOL-04]
status: complete
commits: 3
plan_head_before: 6de23a26cacae5f8ea3d991b77a4d038daafe781
plan_head_after: fdeae7233071f023064d0692b9ac971d4e4b7232
actuals:
  tokens: 15800   # chars/4 over the added lines of app.js, the page, the strings and the stylesheet, excluding tests, skill notes and the regenerated baseline
  tasks: 2
  commits: 3
---

# Phase 74 Plan 12: Steps, verdicts and first contact on the Prepare a frame page Summary

The Prepare a frame page now behaves as the owner validated it: a browser without Web Serial is told so and nothing else is tried, the three steps follow the flow, one deliberate click prepares a new frame, every frame the server refuses is explained in words with nothing written and no way in, a failure names its step and offers Try again from a fresh secret, and after the commit the page shows the label link, the recorded pack and note, and a first-contact line that starts at "Not yet" (with the reason) and is polled for about ten minutes.

## Commits (branch phase-74-12-flow, not pushed)

| Tasks | Commit | What |
|-------|--------|------|
| 1 and 2 | 2e75a739 | script, markup, strings, stylesheet rule, render baseline (hashes only), skill notes, the two new browser test files |
| (hardening) | b1103523 | the phone-width check retries until the page settles; the list test no longer asserts the order of two frames prepared in the same second; a timed-out wait reports what the page was showing |
| (hardening) | fdeae723 | `wait_state` allows 60 s for a slow runner; the two "Prepare button is gone" checks explain themselves on failure |

Both tasks share the script, the page and the strings, so they are one feature commit (as in 74-05, 74-10 and 74-11).

## What was built

- **Feature detection.** `"serial" in navigator` at load. When absent the state is `unsupported`: an alert in step 1 (naming desktop Chrome and Edge as examples and that other browsers are untested, never a user-agent string), every control disabled, no manifest request and no port request, the rest of the page (including the prepared list) intact.
- **One model, one render.** `render()` derives, from `state`, the failed step, the alert, the status, the address and `busy`: the step carrying `aria-current="step"` and `data-reached`, the enabled controls, whether the Prepare button is shown, whether Try again is shown. Step 1 while the release loads or cannot be loaded, step 2 once the files are verified and while the chip is read (and after a frame is done), step 3 once the address and the server's verdict are in (and for a failed write, read-back or registration). The single alert node is moved into the step in progress, so a release or port problem is never shown under a later step.
- **Verdicts.** A verdict other than `new` (registered, waiting for pairing, retired, live) shows the existing plain alert, hides the Prepare button, writes nothing, resets the chip and sends no commit. No link, no replacement control, the owner is never named (the "Reset this frame..." link belongs to the Reset a frame flow). The server's 503 reads "The server cannot check its registry right now. Nothing was written." and its 429 shows the wait from `Retry-After` ("Wait N s"), both with the chip reset.
- **Try again.** After a failed plan, write, read-back or registration a secondary button re-reads the chip and re-asks the server; the administrator then presses Prepare this frame, which builds a new secret. The failure texts name the step in both languages. The button is hidden by a `.btn[hidden]` rule (the author `display` of `.btn` beats `[hidden]`).
- **Finished panel.** Shows the recorded capacity (thousands separator from a string, so French reads "10 000 mAh" with a narrow no-break space), the note ("Note: ..." when one was typed), the label link built from the commit answer's label id, and the first-contact line ("Not yet" with the hint that the frame has no network yet and its owner sets it up from a phone). The note field is cleared after a registration and kept after a failure. Choosing the next frame's port hides the panel and stops its polling; only the hardware type and release carry over.
- **Polling.** `GET <statusPrefix><label id>`, `credentials: same-origin`, `cache: no-store`, first poll after five seconds then every five seconds, nothing in flight twice, a deadline check on every tick (`Date.now()` against ten minutes) that stops polling and leaves "Not yet" and its hint, an immediate poll when a hidden tab becomes visible. `enrolled`, `seen` (with the reported firmware version) and `paired` are shown in words; polling stops at `seen` and `paired`; the hint is shown only while the line reads "Not yet". Unknown states and failed requests are ignored.
- **Prepared list.** After the commit the page fetches its own address and replaces the `.prepare-recent` section with the server's rendering (dates, language, escaping all stay in one place), then appends "First contact: ..." to the new frame's row and keeps it in step with the panel. A refresh that finishes after another frame was started is dropped.
- **Strings.** English and French for the retry button, the unsupported-browser text, the 503 and 429 texts (with and without a wait), the capacity and note formats, the thousands separator and the first-contact states. The existing test that every `admin_prepare.*` string has a French value different from the English one passes (the French capacity unit uses a no-break space).
- **Secrets and addresses.** Unchanged and re-asserted by the existing tracer tests: the secret exists only in function scope; status, label and list requests carry only the random label id (a new test searches them, and their bodies and headers, for the frame's address in three spellings, the pending id and the secret's hash).

## Tests added or changed

- `test_browser_frame_prep_flow.py` (23, Chromium, fake chip): unsupported browser (EN and FR: wording, no user agent, controls off, no manifest or port request, list intact); `steps_follow_the_flow` (release cannot load, so step 1; step 2 with the port control enabled; step 3 with all three reached; back to step 2 after a frame) and a new choice returning to step 1; `prepare_button_gate` (address and the type's name shown, exactly one Prepare button, the note the only typed field, zero writes before the click; the button's disabled state recorded at every state change: enabled only at `ready`, disabled while connecting, checking, writing, verifying and registering); `already_registered_alert` for a waiting frame and an owned frame under both hardware types (plain words, no link or control in the alert, no "Replace" or "Reset this frame", the owner not named, nothing written, chip reset once, no commit, fleet.db tables unchanged); refusals for the live device row, the live-MAC file and a retired frame; 503 (the real route with the registry reader failing) and 429 (the real throttle with a limit of one refusal, the wait read from the real `Retry-After`); the pack note sent trimmed, stored, stated with the recorded capacity in both languages and cleared, and no note sent when empty; write, read-back and registration failures in both languages, each followed by Try again and a different secret whose hash is the one stored.
- `test_browser_frame_prep_states.py` (9, Chromium on a paused fake clock, real device server): `panel_walk` (waiting, enrolled with the secret read from the chip, seen with the firmware version from a real display poll; polling stops at seen; a poll only after about five seconds), a paired walk in French on scripted answers, `not_yet_hint` in both languages (never tells anyone to press Reset or power the frame), `give_up` (still polling at nine and a half minutes, no request after ten minutes whatever time passes, "Not yet" and the hint kept), `label_and_list` (the link equals the stored label id and opens, the new row with its state that follows the poll; a second frame replaces the panel and joins the list) and `no_mac_in_requests`. The poll helper waits on a counter of fully read status answers, so the clock is never advanced into a poll still in flight.
- Changed: `test_browser_frame_prep_page.py` (the phone-width check retries), `frame_prep_browser_support.py` (`wait_state` reports the page's state on a timeout and waits up to 60 s), `render_baseline.json` (stylesheet hashes only, verified by normalising `?v=`).

## Guards proven non-vacuous

Run against the 74-11 `app.js` (copied in, then restored with `git checkout`), all 32 new tests in the flow and states files fail; against the new script they pass. The existing tracer and faults files pass against both scripts. I did not mutate individual behaviours one at a time.

## Gate results (run in this checkout, macOS)

- Plan verify set plus every frame-preparation browser file (`flow`, `states`, `tracer`, `faults`, `page`, `flasher`, `golden`, `label`), `test_prepare_status.py`, `test_prepare_page.py`, `test_console_prepare.py`, `test_page_policy_headers.py`, `test_access_matrix.py`, `test_render_baseline.py`, `stub-server/test_measured_fields_freeze.py`, `stub-server/test_pairing_freeze.py`: 2488 passed, three times (twice with `-n auto`, once serially).
- The eight browser files alone (158 tests) with `-n auto` under CPU load (six and twelve busy loops beside the workers): passed twice at each level. Faults and tracer files (35 tests) with ten busy loops, base script and new script: passed three times each.
- `ruff check .`, `mypy` (85 files), `check_function_size.py check --max 80 ...` (4379 functions, none over 80; test files are not scanned), `check_comment_history.py check`, `check_spdx_headers.py check`: clean.
- `git diff --quiet 6de23a26 -- stub-server firmware server/frame_data` exits 0. (The plan's literal `git diff --quiet a369e082 -- stub-server firmware` exits 1 because main moved since that commit; the diff against this branch's base and against the 74-11 merge is empty.)

## Not run

- `./scripts/run-all-tests.sh` (the coverage floor) and the rest of the suite: about an hour here and macOS-only failures make a local floor meaningless; the CI run is the check. `app.js` is not measured by Python coverage; the Python edits are covered by the existing page and route tests.
- Real hardware, a real Web Serial prompt and the owner's browser: unchanged from the earlier plans. A frame prepared here cannot reach the server, so the walk is proven only against the real device server standing in for the network of Phase 76.
- No deploy, no push, no firmware, `stub-server/`, `server/frame_data` or Phase 71/72 file touched.

## Decisions made (owner may amend)

- **Try again re-reads the chip.** It runs the same port, chip and server check as step 2 and does not write; the administrator still presses Prepare this frame, so every attempt has its own secret and its own deliberate click.
- **A refusing verdict hides the Prepare button** instead of leaving it disabled (the plan says there is no prepare control). A board refusal (wrong chip or flash size) stays in step 2.
- **The "live state" of the new list row** is the same first-contact line as the panel, on its own line in the row.
- **Order of the list is not asserted** in the browser: two frames prepared in the same second share a date, and the server then orders by address.
- **A done panel is dropped when the next frame's port is chosen**, which also stops its polling; the label link of earlier frames remains in the list.

## Deviations from Plan

**1. [Rule 3 - blocking] A stylesheet rule and a regenerated render baseline.** The Try again button must be hidden by the `hidden` attribute, which `.btn { display: inline-flex }` overrides; a one-rule addition to `style-admin.css` fixes it, and the render baseline (which pins the stylesheet hashes) was regenerated. The change is hashes only.

**2. [Rule 3 - blocking] A new Try again button in `prepare_page.py` and strings.** The plan names the button in a must-have truth but lists no markup change; it needed one.

**3. [Rule 1 - test robustness] `test_browser_frame_prep_page.py` and `frame_prep_browser_support.py` edited.** The phone-width test read a single frame (it failed once under load), and a timed-out `wait_state` gave no hint whether the page was slow or stuck. Neither file is in the plan's list; both are test code of this phase. An attempt to wait for running animations before measuring hung (with scripts blocked the animations never report finished) and was removed before commit.

**4. [Rule 3 - blocking] Skill files.** `references/page-patterns.md` and the "as of" line of `SKILL.md` describe the alert placement, the retry button, the hidden Prepare button and the finished panel. No token changed.

## Known Stubs

None. The done panel, label link and first-contact line are filled by the script from the commit answer and the status route.

## Threat Flags

None new. T-74-47 (the address read from the chip beside the type's name; refusals before any write; no replacement on this page) and T-74-48 (status, label and list requests carry only the label id; asserted by `no_mac_in_requests`) are covered by the tests above.

## Self-Check: PASSED

Files present (`companion/browser/test_browser_frame_prep_flow.py`, `companion/browser/test_browser_frame_prep_states.py`) and commits 2e75a739, b1103523 and fdeae723 are ancestors of HEAD.
