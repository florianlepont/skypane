---
id: SEED-028
status: dormant
planted: 2026-12-19
planted_during: "v1.4 Photo, Phase 87 on-glass trial, owner request in the project thread"
trigger_when: "After v1.4 ships and the first photo frames have been lived with; surface it at /gsd-new-milestone (v1.5 by default; the owner may move it)."
target_milestone: v1.5
scope: medium
---

# SEED-028: Let the admin and the frame's user adjust the photo rendering settings

## Why This Matters

Phase 87 freezes one photo rendering setting per hardware type (palette,
gamma, contrast curve, saturation, skin-tone saturation, dithering kernel),
chosen by the owner in an on-glass trial. The trial showed that taste and
panel differ: the owner picked a different palette and a different tone
setting for the 13.3-inch wall frame and for the 7.3-inch frame. A photo
that looks right on one wall or under one light may look flat or too
strong on another. The owner asked (2026-12-19) to keep in mind that the
administrator in the Console, or the frame's user in the companion, could
change these image settings themselves.

## Scope

- Per-frame override of the photo `RenderParams` (palette choice among a
  few named presets, contrast, saturation, maybe brightness), stored with
  the frame's config, falling back to the per-type defaults frozen in
  Phase 87.
- Console: the admin sets or resets a frame's photo settings.
- Companion: a simple user-facing control (a few presets such as
  "naturel / plus vif", or two sliders), photo frames only.
- Changing a setting re-renders the frame's photos (pre-render cache from
  Phases 89/90 must be invalidated) and the frame shows the result soon
  (reactive check-in window).
- Plane rendering stays untouched.

## Open Questions

- Who may change it: admin only, the frame's owner, or every user of the
  frame?
- Presets or free sliders? Free sliders risk ugly results that look like
  a bug.
- A live preview in the browser of the dithered result before applying.
