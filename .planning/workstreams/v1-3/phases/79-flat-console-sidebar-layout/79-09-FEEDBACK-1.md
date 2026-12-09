# Phase 79 follow-up: Console feedback round 1

Quick task on top of Phase 79 (plans 1 to 8). The owner reviewed the real Console (French UI, dark
theme, desktop) and sent eight points (point 5 moved to its own PR, see below). Scope stays the Console only: every rule is under
`.dashboard-shell--console` inside `@media screen and (min-width: 960px)`; the personal space and the
phone layout compute exactly what they did. Tests come first for each point, then the CSS, one atomic
commit per point.

## 1. Too many hairlines

Rows inside a section no longer carry a separator each. The base rule `.group > .row + .row` and the
Console rules that re-draw tile, system and table rules are switched off in the Console; a row is
told apart by its height and by the hover tint. A section keeps ONE separator: a hairline above its
heading (the group's own top and bottom rules and the list column's double rule go). The Fleet list
has no rule between the head and "In service" and none between rows; groups are separated by the one
hairline above their label.

Test: the rows of a Fleet list group, a frame page section, the System list and a table draw no
border between them; no two rules sit within 12px of each other.

## 2. Everything a bit too small

The Console scale grows by about 1.06. Three new tokens carry the type scale
(`--console-title-size` 19px, `--console-text-size` 14px, `--console-caption-size` 13px) and the
`--font-*` tokens of the scope read them. Lengths: control 28 to 30px, sidebar item 28 to 30px, row 34
to 36px, table row 32 to 34px, sidebar 176 to 188px, key column 11 to 11.5rem, Fleet list column 320 to
360px (more than the plain scale, so a row's name, owner and last-seen word stay on one line, point 4).
The Fleet page now links both Console sheets: the System list's rules moved from the base Console sheet
to the lists sheet to keep each sheet under the 1500-line cap.
Icons keep their size. The manifest `console` section is updated with the code.

Test: computed sizes of title, body, caption, control, row and sidebar; nothing overflows at 960 and
1280 in English and French; the existing numbers in the Console tests are re-pointed.

## 3. "Online" is redundant in a Fleet row

The status dot already says it. The Fleet list wraps a live row's status word and its separator in a
`.fleet-frame-state` span (the Fleet list is an administrator page; a phone computes what it did
because the span has no rule outside the Console). For an Online frame the Console clips the span
visually (the visually-hidden recipe), so assistive technology still reads it, together with the dot's
own accessible name. Every other status keeps its visible text.

Test: an Online row shows no "Online" text, the span is clipped but present in the accessibility
tree; an Overdue row still shows its word.

## 4. One line

Fleet list rows: name, secondary text and last-seen word on one line, no ellipsis while the column is
wide enough (the status word is gone for Online rows and the column is wider). Frame settings: the
stepper and the 5, 15, 30, 60 strip sit on one line from the width where they fit and wrap below it.

Test: a row's name, detail and value share one line and the detail is not clipped; the stepper and
the preset strip share a line at 1280 and wrap without overflow at 960.

## 5. Two settings, two rows (moved out of this PR)

The owner decided the split of "Wake interval" and "Image refresh" applies to everyone, the personal
space and the phone included, because it is a structure fix and not a Console look. It therefore
changes shared markup and shared CSS and has its own draft PR (branch `phase-79-feedback-split-settings`).
This PR leaves that block alone, so the personal and phone computed-style proof of this PR stays
as it is.

## 6. Smaller switches

Console switches are drawn 32 by 18px with a 14px thumb (Users, frame LED, Versions auto-install and
every other `.switch`). Touch keeps the invisible 44px hit area through the existing stack recipe.

Test: the drawn track and thumb sizes, the 44px hit area under a coarse pointer, contrast of the track
against the page in both themes (the checked track is the accent colour, the unchecked one the shared
switch-off token, both unchanged).

## 7. Sub-sections are hard to tell apart

The section heading becomes the strong voice of the page: 13px bold uppercase with 0.05em tracking
(`--console-subheading-size` 11px to 13px), 32px of space above, a single hairline above it and 8px
below. Row labels stay regular, so heading and row differ by weight, case, size and space.

Test: a heading is bold, uppercase, larger than the caption size, and has more space above than below.

## 8. The add chip is too big

The plus chip of "Add a co-manager" (`.row__chip`) is drawn one control height square (30px, from
`--console-control-h`) in the Console (it is 32 by 32 in the shared sheet), with a 16px icon, and keeps the 44px hit area on touch (the row is the control).
Other `.row__chip` uses on Console pages get the same.

Test: every `.row__chip` of the swept Console routes is 30px, and its hit area is 44px under touch.

## Docs

Skill `references/*`, the "as of" line and the manifest `console` section move together with the code.
`references/console.md` and `companion/test_console_reference.py` come with the open reference PR:
once it is on main, its token and size tables are updated in the same PR (see the PR description).

## Tests outside the Console files

Tests that read the Console scale from other files were re-pointed to the manifest constants and not
skipped or deleted: airline editor, family rows, missing label, LED switch, French fit, motion (the
switch hit area now uses the Console floor), nav spaces, overhaul sweep, round 11 (Users switch 32 by
18px with a 14px thumb), save bar (the bar is shorter by 44 minus the control height), table card (a
Console row carries no rule), Users rows. The Users table's last row keeps no extra bottom padding now
that rows carry no rule, and the Editor sub-row thumbnail link keeps a one-control-height hit area.
The render baseline moves only for the Fleet page markup (the status word span).
