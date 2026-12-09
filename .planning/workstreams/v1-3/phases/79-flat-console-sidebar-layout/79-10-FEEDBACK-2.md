# Phase 79 follow-up: Console feedback round 2

Quick task on top of Phase 79 and round 1 (`79-09-FEEDBACK-1.md`). The owner reviewed the Console
again and sent twelve points (10 to 15, 17, 19, 24 to 26). Scope stays the Console only: every rule is
under `.dashboard-shell--console` inside `@media screen and (min-width: 960px)`; the personal space
and the phone compute what they did. Where a point needs text or a control that a phone must not
show, it is Console-only markup (`companion/ui/console_only.py`: hidden by the `hidden` attribute,
shown by the Console sheet, skipped by the phone instrument). Tests come first for each point, then
the CSS, one commit per group of points.

## 10. No hairline between sections

A section no longer has a rule above its heading: 56px (`--console-section-gap`) above a heading
after the first, 18px (`--console-heading-gap`) below it. A table header keeps its one rule.

## 11. Last contact on one line

The Last contact row reads "time · next wake" on one line (a dot between the two facts).

## 12. State rows

No sparkline. The status words lead the value column, the value (for example "44 % · 3790 mV") sits
right before "Details".

## 13, 26. Rename and invite dialogs, 19. Reassign dialog

One compact style: 16px title, 13px muted label, 30px field and buttons, a muted 13px helper line
under the rename and invite fields (Console-only markup), buttons at natural width (76px at least,
text centred) at the right edge. Reassign has no sentence, no disclosure and no choose-an-owner
hint: its two effects are a bordered box in view (a Console-only copy of the disclosure's list).
`reassign_dialog_html` only gained a class on the sentence and that copy. The invite address field
is a text field with `inputmode="email"`, `autocapitalize="off"` and `autocorrect="off"`.
**To confirm in the owner's browser:** that it no longer offers its address suggestions on focus.

## 14, 17. Lighter Settings

One line per setting: key, a short description (Console-only text) in the middle, the control at the
right. The wake interval's 5/15/30/60 preset strip is hidden in the Console (the stepper still reaches
every value). **Owner decision:** keep it hidden, or give the strip back in another place.

## 15. Zebra

Every second row of the Fleet list, a frame's sections, Users, the Editor, Activity, System and the
Versions list has the light `--console-zebra` tint and no rule. Under 960px nothing changes. The
stacked-card layout of Users and Editor between 960px and their table width tints every second card.
**Owner decision:** zebra on cards.

## 24. Battery page

One title, one summary line (level, voltage, status tag, reading time at the right), no frame and no
ring, a 180px chart with a dashed low-battery line and no tinted band, a 30px unit switch and the
history download as a secondary button at the end of the page header. The chart's own label keeps
its shared wording ("Low battery — 20 %"); the personal chart text is shared markup.

## 25. Versions page

A "State" section of one row ("Software", what the frame runs or the update on offer, when it was
installed), the Updates row with a one-sentence off description, the list as zebra lines with 20px
pills and a 30px secondary button. The "This frame" and "For all frames" sections are not drawn.

## Proof

Computed-style comparison of the personal space and the phone against origin/main, the phone
instrument, the render baseline (regenerated: hidden Console-only markup is new), the sign-in digest,
ruff, mypy, the function-size and comment-history gates, SPDX headers and the coverage floor.
