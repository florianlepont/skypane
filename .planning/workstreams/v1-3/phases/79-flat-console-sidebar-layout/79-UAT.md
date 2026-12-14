---
status: testing
phase: 79-flat-console-sidebar-layout
source: [79-VERIFICATION.md]
started: 2026-12-14T10:00:00Z
updated: 2026-12-14T10:00:00Z
---

## Current Test

number: 1
name: Real touch device above 960px
expected: |
  Every control takes a tap at a 44px hit area without the drawn compact look changing; the focus ring is visible with a keyboard; a field does not zoom the page on focus.
awaiting: user response

## Tests

### 1. Real touch device above 960px
expected: On a touch laptop or iPad above 960px (light and dark, English and French), sidebar items, row actions, switches, steppers and fields take a tap at a 44px hit area; a field does not zoom the page on focus (16px text under a coarse pointer).
result: [pending]

### 2. Invite address field in the owner's browser
expected: Focusing the invite address field offers no address suggestions (feedback round 2, point 13).
result: [pending]

### 3. Owner accepts the grown scale
expected: The owner accepts title 19px, text 14px, captions 13px, controls 30px, sidebar 196px, items 34px, rows 36px, table rows 34px, Fleet list 360px as replacing the original roadmap numbers (the roadmap, requirements and context now say so).
result: [pending]

## Summary

total: 3
passed: 0
issues: 0
pending: 3
skipped: 0
blocked: 0

## Gaps
