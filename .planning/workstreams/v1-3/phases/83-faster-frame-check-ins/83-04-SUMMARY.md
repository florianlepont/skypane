---
phase: 83-faster-frame-check-ins
plan: 04
status: complete
requirements: [CHK-03]
completed: 2026-12-16
---

# 83-04 Summary: Home's three info panels

## What was built

- `companion/pages/home_info_panels.py`: three `<dialog class="modal modal--info">`
  panels drawn from the approved mockup (owner, 16 Dec 11:17 Paris), each an
  inline-SVG illustration, a title, one or two sentences and one button:
  - Screen off: the picture fades out beside the dark cadence block
    ("every" / "15 min", from `device_config.DISPLAY_OFF_SLEEP_S`). Button
    "Got it" / "Compris".
  - Quiet hours on: night sky, sleeping frame with z's, the moon, the back of
    the casing with its three small keys and a ring moving from key to key,
    "AU DOS"; text with the stored window and "press any button on the back
    of the frame". Button "Got it" / "Compris".
  - Battery: the gauge filling to the level (green, orange or red, blinking
    when low or very low), the percentage and level word, the "Estimated
    battery life" row (from `battery.battery_life_estimate()` over
    `wake_interval.wake_battery_rows()`: "about N days", "less than a day",
    or "Not enough readings yet"), and when low the cadence block with the
    frame's interval or when very low "1 h", with one sentence. Button
    "Close" / "Fermer".
- Triggers (D-12, D-13): `quick-switch.js` opens the screen-off panel after
  every confirmed switch-off from Home's Screen pill (`data-quick-panel-off`),
  instead of the toast; without script the `display_off` flash renders it
  open. The `quiet_on` and `quiet_window_saved` flashes render the
  quiet-hours panel open. The battery pill is now a link that always opens
  the battery panel. A panel opened by a flash replaces that flash's toast
  (`app._page_shell_for` via `home_info_panels.replaces_toast`); closing it
  drops `?flash=` from the address.
- Personal app only (D-15): panels render only in the signed-in personal
  view (Home is not a Console page). Nothing shows the reactive mode (D-14).
- `style-home.css`: panel, illustration, gauge and cadence-block styles;
  every animation sits in one `@media (prefers-reduced-motion:
  no-preference)` block and spends `--motion-slow` multiples; night colours
  are custom properties on the panel.
- French strings in `companion/i18n_fr/home.py`; design-system skill
  (`references/page-patterns.md`, as-of line) updated.

## Deviations

- The battery pill lost its planned chevron: with it the French charging
  pill overflowed a 360px screen (the mockup had no chevron either).
- "Low" in the panel follows the Home pill's level (20 % or less), not the
  device server's battery-low latch (3.5 V) that actually turns the reactive
  mode off; the two agree in practice and the panel's sentence stays true at
  the base cadence.
- On Home the screen-off and quiet-hours-on toasts (with their Undo) are
  replaced by the panels; the Undo stays on the Display page's toasts.

## Tests

- New `companion/test_home_info_panels.py` (13): panels present and closed on
  a signed-in Home, none on a bare render, flash opens the right panel,
  French quiet-hours text, the cadence block only when low or very low,
  unknown readings, served Home shows the panel instead of the toast.
- New `companion/browser/test_browser_home_info_panels.py` (8): switching the
  screen off opens the panel every time (phone 390 and desktop 1280, EN and
  FR, no overflow, animations running), the battery pill opens its panel
  in light and dark and hands the focus back, reduced motion leaves no
  running animation, saving quiet hours from Home opens the quiet panel.
- Updated for the new behaviour: `test_home_state_card.py`,
  `test_quiet_hours_modal.py`, `test_toasts.py` (pending toast now read on
  Display), `browser/test_browser_home_state_card.py`,
  `browser/test_browser_quiet_hours_modal.py`, `browser/test_browser_toasts.py`;
  `test_companion_app_04.py` counts the new no-preference block (3).
- Render baseline regenerated. Non-browser companion suite: 10 799 passed.
  Home, toast, quiet-hours, modal and motion browser files: all pass locally.

## Captures

Project files `phase-83/captures/`: `ecran-`, `calme-`, `batterie-ok-`,
`batterie-faible-`, `batterie-vide-` × `telephone`/`bureau` × `clair`/`sombre`
(French, deviceScaleFactor 2).
