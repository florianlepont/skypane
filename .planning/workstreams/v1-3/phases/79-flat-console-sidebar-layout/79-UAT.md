---
status: complete
phase: 79-flat-console-sidebar-layout
source: [79-VERIFICATION.md]
started: 2026-12-14T10:00:00Z
updated: 2026-12-14T12:00:00Z
---

## Current Test

[testing paused: tests 1 and 2 are waiting on a device and on the invite-field fix]

## Tests

### 1. Real touch device above 960px
expected: On a touch laptop or iPad above 960px (light and dark, English and French), sidebar items, row actions, switches, steppers and fields take a tap at a 44px hit area; a field does not zoom the page on focus (16px text under a coarse pointer).
result: skipped
reason: no touch device available on 2026-12-14; the owner decided on 2026-12-14 not to require this check (recorded as an override in 79-VERIFICATION.md)

### 2. Invite address field in the owner's browser
expected: Focusing the invite address field offers no address suggestions (feedback round 2, point 13).
result: issue
reported: Safari on the owner's Mac offers saved addresses and Hide My Email on the invite field (screenshot 2026-12-14)
severity: minor
fix: neutral field name and id in the invite-dialog PR (not yet confirmed in Safari)

### 3. Owner accepts the grown scale
expected: The owner accepts title 19px, text 14px, captions 13px, controls 30px, sidebar 196px, items 34px, rows 36px, table rows 34px, Fleet list 360px as replacing the original roadmap numbers (the roadmap, requirements and context now say so).
result: pass
note: owner accepted the scale on 2026-12-14

## Summary

total: 3
passed: 1
issues: 1
pending: 0
skipped: 1
blocked: 0

## Gaps
