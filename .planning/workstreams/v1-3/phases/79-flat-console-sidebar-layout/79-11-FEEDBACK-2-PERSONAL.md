# Phase 79 follow-up: Console feedback round 2, personal space and phone

Second review round of the owner, the part that touches the personal space, the phone layout and
markup shared with the Console (the Console-only restyle is a sibling PR). Unlike the Console-only
PRs this one changes personal space and phone ON PURPOSE; every intended change is listed here and
the render baseline is regenerated. Tests first for each item, one commit per item.

## 9. A Console link replaces the My frames / Console switch

- Before: an administrator saw a two-segment switch "My frames | Console" above the personal
  sidebar (and a Console row in the phone More sheet).
- After: one plain "Console" link (shield glyph, 44px row, never current) above the personal
  sidebar's navigation, in its own `nav.console-link` landmark named "Console navigation". It goes to
  the Console home (`/fleet`). The way back is the Console sidebar's existing "My frames" entry. The
  phone More sheet keeps its plain row to the other space (it was never a switch).
- A hairline sets the link off from the list; one extra pixel of margin keeps the first navigation
  row exactly where the old control left it (computed-style diff: no sidebar row moved).
- Deleted: `space_switch_html`, `_space_segment_html`, `_SPACE_SEGMENTS`, `nav.space`
  (EN/FR), the `.space-switch*` rules, their glass override and the colour-budget comment, the
  segment-centring and nav-alignment probes of the segments, `test_space_switch.py` and its browser
  twin (replaced by `test_console_link.py` and `test_browser_console_link.py`).
- OPEN DECISION (default taken, owner to confirm): placement (where the switch was) and return path
  (Console sidebar's "Mes cadres").

## 18. Image refresh as a "-" / "+" stepper

- Before: a native list (Off, 15 min ... 12 h) in the Image refresh tile.
- After: a stepper drawn like the Wake interval stepper: "-" button, read-only field, "+" button,
  over the same list. The server still accepts exactly `REDRAW_INTERVAL_CHOICES_S` plus Off.
- Progressive enhancement: the native list stays the posting control (name `redraw_interval_s`,
  its own error attributes). Without script it is shown and the stepper is hidden (`js-gate`);
  with script the stepper is shown and the list is hidden (`.js .fleet-choice-select`). The dirty
  bar, Cancel and the save behave exactly as for the list (the script changes the list and sends
  the same bubbling `change` event; Cancel's native reset is followed by the existing repaint).
- Script: a block in `value-controls.js` (same file, same CSP): buttons stop at Off and 12 h,
  ArrowUp/Right/PageUp and ArrowDown/Left/PageDown step, Home/End jump, a status region repeats
  the choice, focus moves to the field when a button disables itself.
- Roles: `role="spinbutton"` on the read-only field, `aria-valuemin/max/now` the position,
  `aria-valuetext` the visible choice (EN/FR), named by the tile's label; the buttons are named
  "Shorter period" / "Longer period" ("Période plus courte / plus longue").
- Look: same `fleet-stepper`, `fleet-step`, `fleet-minutes` classes as the wake stepper plus a wider
  field (`.fleet-choice`, 7rem; 6.5rem in the Console); computed-style equal at 360 and 1280, light
  and dark. Compact drawing in the Console with the existing 44px hit-area recipe; the field keeps
  its 16px font under a coarse pointer.
- Where it appears: the Image refresh tile exists in the Console frame settings only (desktop and
  phone); it is not offered in the personal space (it is an administrator setting, like the wake
  interval).

## 21. Confirm before removing a co-manager

- Before: "Retirer" on a co-manager row posted at once.
- After: the row's Remove is a link to that person's dialog (works without script); the dialog is
  the new `confirm` variant: a 16px title "Retirer <address> ?", one bordered box (0.5px border,
  8px radius) with one warning line "Cette personne n'aura plus accès à ce cadre.", and the buttons
  "Annuler" and a danger "Retirer", right-aligned, at least 76px wide with centred text (30px in
  the Console, 44px elsewhere). Cancel takes the initial focus. The form posts the same fields to
  the unchanged handler; the success toast stays. Console and personal Frame settings both get it
  (shared `co_managers_card`). The "leave this frame" confirmation is unchanged.

## Proof

- Computed-style and box comparison against origin/main at 360 and 1280, light and dark, over the
  Console settings and access views, Users, the admin's personal Home/Flights/Display/Account, the
  owner's Home/Display/Frame settings: only the intended regions differ (the Console link, the
  Image refresh stepper, the Remove link and its dialogs); nothing else moved. Screenshots live
  outside the repository.
- Render baseline regenerated; `test_sign_in_surfaces.py` digests unchanged.
