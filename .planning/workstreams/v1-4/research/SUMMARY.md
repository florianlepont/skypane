# Project Research Summary

**Project:** SkyPane
**Domain:** Photo display mode for a battery e-ink frame fleet (milestone v1.4 "Photo", phases from 87)
**Researched:** 2026-12-18
**Confidence:** MEDIUM overall (HIGH for code integration points and Pillow capabilities; MEDIUM for iOS HEIC behaviour, on-glass rendering quality, RTC drift, and the legal reading of the artist agreement)

## Executive Summary

v1.4 adds a photo mode beside the existing plane mode. A frame is set by the admin to Photo, Plane or Both; a photo frame shows the owner's own photos (50 per frame, reduced, metadata stripped, original dropped) or one artist collection, rotated on wall-clock boundaries (1 h, 6 h, 12 h or daily), fitted to the frame's calibrated visible window, with adjustable crop and a server-rendered 6-colour preview. Photos are visible only to the owner and co-managers, never to the admin.

The research agrees that no new runtime dependency is needed. Pillow 13.0.0 (already pinned), the stdlib and the vendored QR encoder cover decode, reduction, dithering, rotation and QR. Firmware is unchanged: it blits any packed buffer of the right size and sleeps up to 86,400 s, so rotation is a server-driven `sleep_s`. The recommended architecture is a new `server/photo/` package that sits beside `server/plane/` (never edits it or its golden fixtures), a new `photo` branch inside `run_once()` (not a second process), a `frame_profile:<mac>` meta row in `fleet.db` (no schema bump), and a new member-only access class in the companion with no admin bypass.

The main risks are privacy leaks through existing plumbing (`publish_canvas()` writes to `gallery/`, which the admin can open and the nightly backup includes), upload hardening copied from the admin-only illustration path (no pixel cap, EXIF kept), skin tones on the 6-colour glass, wake cadence (the server's 3600 s cap, the 86,400 s firmware ceiling, and health views that assume hourly wakes), and an artist agreement that must cover cropping and dithering before any image is loaded. Three decisions must be made by the owner before planning (see Open Decisions).

## Key Findings

### Recommended Stack

No new library. Use Pillow 13.0.0 for decode (`Image.open(formats=[JPEG, MPO, PNG, WEBP])`, with MPO included so phone JPEGs with gain maps open), `ImageOps.exif_transpose`, `draft()` for large JPEGs, Floyd-Steinberg `quantize` against the existing 6-colour palette (about 0.03 s per frame), `transpose` for orientation, and WebP or JPEG re-encode without `exif=`. Reuse `server/label_qr.py` and `server/vendor/qrcodegen.py` for the invitation QR. Companion upload-side resize uses vanilla JS (`createImageBitmap` plus canvas). Do not add `pillow-heif`, `numpy`/`opencv`, `segno`/`qrcode`, Cropper.js, or heic2any.

**Core technologies:**
- Pillow 13.0.0 (pinned): decode, reduce, dither, rotate, encode — already in the stack; HEIF is not in core, only AVIF.
- Python stdlib (`sqlite3`, `secrets`, `hashlib`, `random`): photo ids, metadata in `fleet.db`, shuffle-bag rotation — no new module.
- Vendored `qrcodegen.py` 1.8.0: invitation-screen QR — already used by `setup_screen.py`.
- Vanilla JS in the companion: client-side reduce and crop UI — no bundler, no third-party JS.

### Expected Features

**Must have (table stakes):**
- Frame profile Photo / Plane / Both set by the admin; a Both frame switches mode in its settings.
- Upload from the companion at phone width, several files, "n / 50" quota refused clearly at 51.
- Server-side reduction and metadata strip; JPEG, PNG, WebP accepted; clear bilingual refusal for HEIC, video, GIF.
- Delete a photo with the file really removed; photo list and thumbnails for owner and co-managers only.
- Fill the calibrated visible window by default; adjustable crop stored as fractions of the master.
- 6-colour preview rendered by the server with the same function as the frame.
- Rotation cadence 1 h / 6 h / 12 h / daily (default daily); order random-without-repeats or upload order.
- Orientation per frame (portrait, landscape, upside down), photo mode only.
- Invitation screen with QR when empty or after all photos are deleted.
- Wizard "Planes or photos?" for Both frames; photo path skips place step.
- Account deletion removes all photos; `/frame-data` and `COMPLIANCE.md` describe storage; backup scope written down.

**Should have (differentiators):**
- Artist collection (Atelier Jacqueline Suzanne): server-only files, tracking file with written agreement, credit on companion and `/credits`, withdrawable.
- Fit to the frame's own calibrated window, said plainly in the UI.
- One-line explanation of e-paper colour under the preview.
- Battery benefit and next-change line shown to the owner.
- Shuffle bag that never repeats until all are shown.

**Defer (v1.4.x / v2+):**
- Per-photo "bands" fallback, "show this photo now", credit line on the panel (v1.4.x, on trigger).
- Public-domain / CC-BY collections, messages with photos (MSG-01), power-saving mode (SEED-016).
- Anti-features confirmed out: admin view of photos, kept originals, Google Photos/iCloud sync, mixing sources, ML smart crop, sub-hour rotation, captions on the panel.

### Architecture Approach

Photo rendering is a parallel package, `server/photo/`, called only from `photo/cycle.py` and the preview route; it imports shared primitives (`panel_format`, `dither`, `visible_window`, `continue_screen`) but `server/plane/` never imports it. The poll branch is `run_once()` → `photo_cycle.run_photo_cycle(ctx)` placed after battery-empty and calibration and before the plane path; photo frames join no ADS-B zone, so they spend no request budget. The cycle writes with `write_panel_atomic()` (never `publish_canvas()`), keeps `photo_state.json` (`showing`, slot, deck), and logs counts only. The device server computes `photo_sleep_s()` from `schedule.next_boundary()` in Europe/Paris and feeds it into the existing composition chain. Storage is `devices/<id>/photos/` (index.json, `<id>.jpg`, mode 0600, `photos.lock`). Access adds `MEMBER_DEVICE` (owner or co-manager; admin passes only on frames it owns or co-manages).

**Major components:**
1. `server/frame_profile.py` (new) — profile in `fleet.db` meta, effective mode; stdlib only so the device server can import it.
2. `server/photo/ingest.py` and `store.py` (new) — strict decode, reduce, strip, quota, atomic add/delete, purge.
3. `server/photo/render.py` and `invite_screen.py` (new) — window-aware fit, enhance, dither, orientation transpose, pack; QR invitation.
4. `server/photo/schedule.py` and `cycle.py` (new) — boundary slots, shuffle deck, the poll-side photo cycle.
5. `companion/access.py` plus `companion/photos/` and `settings/photo_mode.py` (new or modified) — member-only routes, upload, crop, preview, settings.
6. `stub-server/byos_sleep.py` and `byos_server.py` (modified) — `photo_sleep_s()` and the composition chain, bounded to 86,400.

### Critical Pitfalls

1. **Photos leak to the admin and to backups via existing plumbing** — `publish_canvas()` archives to `gallery/`, `OWNER_DEVICE` lets the admin reach it, and the backup includes `gallery`. Avoid: new member-only route class, `write_panel_atomic()` only, `photos` and `collections` in `KNOWN_EXCLUDED`, admin-404 rows in `test_access_matrix.py`, no photo bytes on Caddy access logs (`/img/` digest filter).
2. **Upload hardening copied from the illustration path** — no `MAX_IMAGE_PIXELS` there, EXIF kept, polyglot risk. Avoid: `formats=` allow-list, pixel cap (about 60 MP for photos, per STACK), `exif_transpose`, rebuild from pixels, save without metadata, server-side quota under a lock, bomb and GPS+thumbnail+orientation-6 fixtures, bounded decode.
3. **HEIC and native codec CVEs** — Pillow has no HEIC; `pillow-heif` is GPLv2 with native CVE surface. Avoid: client-side JPEG conversion (`accept` without HEIC, canvas reduce), server refusal with a bilingual "send JPEG / Most Compatible" message; verify on a real iPhone.
4. **Plane rendering and golden fixtures changed** — tempting to tune `dither.py` or `PALETTE_RGB`. Avoid: photo-local palette and curves in `server/photo/`, CI guard that `server/fixtures/golden/` is unchanged in photo PRs, photo-specific golden hashes.
5. **Wake cadence above 86,400 s, drift, and broken health views** — `WAKE_INTERVAL_MAX_S = 3600`, firmware rejects `sleep_s > 86400` as a failed wake (back-off wakes more often). Avoid: separate photo cadence constant, clamp last after every composition step, host test at 86400/86401, property test, health read from announced next wake. Sequence after v1.3 battery measurements close.
6. **Skin tones and colour management** — P3 ICC ignored by `convert("RGB")`; nominal palette dithers faces badly. Avoid: `ImageCms` to sRGB first, tone curve, gentler saturation in skin hues, on-glass owner review of a fixed skin-tone set before the preview UI is built.
7. **Orientation and window in the wrong frame of reference; deletion not real** — rotate after the window is cut, store crops as fractions, make `result_band` orientation-aware or explicit; delete every derived file and walk the state root in tests (retire, reassign, account delete).

## Implications for Roadmap

Build order from ARCHITECTURE.md (phases 87–94). Critical path: 87 → 89 → 90 → 91 → 93 → 94.

### Phase 87: Photo pipeline (server only)
**Rationale:** the render is the quality risk (skin tones, colour) and every other phase depends on it; it can be pinned with tests before any UI exists.
**Delivers:** `server/photo/ingest.py`, `render.py`; both panel sizes (1200×1600 EE02, 800×480 EE04); window fit; four orientations; crop and bands; pre-processing; synthetic and public-domain skin-tone fixtures; image-file CI guard; import-boundary assertions; mypy module list.
**Addresses:** reduction and metadata strip; window fill; contrast/saturation and dithering; orientation maths.
**Avoids:** Pitfalls 2, 4, 6, 7, 9.
**Uses:** Pillow only.

### Phase 88: Frame profile and mode model (parallel with 87)
**Rationale:** the profile gates every other behaviour; the default for existing frames must be Plane so nothing on the wall changes.
**Delivers:** `server/frame_profile.py`; `frame_profile:<mac>` meta; new `device_config` keys (absent at default); admin profile choice in Console Prepare and a changeable profile on the frame page with audit row; server-side refusal of mode changes on Photo/Plane; plane tabs hidden for photo frames; `redraw_policy` keys.
**Addresses:** frame profile; Both-frame switch.
**Avoids:** Pitfall 11 (wrong defaults, byte-identical plane renders for existing config fixtures).

### Phase 89: Storage, privacy and access
**Rationale:** storage layout and purge rules must be settled before the upload UI and before `/frame-data` text is written.
**Delivers:** `server/photo/store.py` (quota, lock, atomic write, delete, purge); `MEMBER_DEVICE` in `companion/access.py` and `route_types.py`; purge hooks in retire, reassign, detach, account deletion, fleet CLI; backup `KNOWN_EXCLUDED` entries (per the owner decision below); Caddy `/img/` digest filter; `/frame-data` and `COMPLIANCE.md` text (EN/FR), bound to constants; server-wide free-disk ceiling.
**Avoids:** Pitfalls 1, 8, 12.

### Phase 90: Photo cycle, rotation and sleep
**Rationale:** needs render, profile and storage; the sleep-policy part should wait for v1.3's battery measurements to close (concept risk 6).
**Delivers:** `server/photo/schedule.py`, `cycle.py`, `invite_screen.py`; photo branch in `poll_cycle.py`; fleet bucket in `fleet_cycle.py` (no ADS-B); `photo_sleep_s()` in `byos_sleep.py`; mode-aware `wake.py`; orientation-aware `result_band.py`; per-frame time offset if needed.
**Avoids:** Pitfalls 5, 7, 11.

### Phase 91: Companion Photos UI
**Rationale:** the preview calls the render and the settings call the cycle, so both must exist first.
**Delivers:** `companion/photos/` (list, client-downscaled upload, delete, focus/zoom/fit, server preview `no-store`, reorder); `settings/photo_mode.py` (mode, source, rotation, order, orientation); photo-mode nav in `layout.py` and Home; all strings EN/FR; browser tests with synthetic images only.
**Avoids:** Pitfalls 3 (client-side conversion), 1 (admin sees counts only).

### Phase 92: Artist collection (can run parallel with 91)
**Rationale:** the agreement is an owner action and an entry gate; the code can be built with synthetic images while it is pending.
**Delivers:** `server/photo/collection.py` and `collection_cli.py` (import, list, withdraw, restore) under `<state-root>/collections/<slug>/`; withdrawal that removes files and derived renders; credits on `/credits`; source choice never mixed with "my photos".
**Avoids:** Pitfalls 9, 10. Gate: written agreement covering cropping and dithering on file before deploy; artist on-glass approval as exit criterion.

### Phase 93: Wizard step
**Rationale:** chains every earlier step, so it comes last.
**Delivers:** `Step.applies(state)`; "Planes or photos?" only for an unfinished Both wizard; photo path skips place, style and colour; photo step; step bar and `FIRST_CLAIMED_STEP` updated.
**Avoids:** Pitfall 11 (finished wizards never re-opened).

### Phase 94: Repository switch to private (SEED-023)
**Rationale:** last, after everything above; re-run the image inventory and secret scan first.
**Delivers:** pre-flip gate re-run; no photo artefacts in `.planning/`, CI artifacts or history.
**Avoids:** Pitfall 9.

### Phase Ordering Rationale
- 87 ∥ 88 first: render and profile are independent, and the render retires the quality risk before UI work.
- 89 before 90: the photo cycle writes into the storage and purge model.
- 90 before 91 and 92: the UI and collection use the cycle and its schedule.
- 93 last: it depends on profile, upload and collection.

### Research Flags

Phases likely needing deeper research or an on-device check during planning:
- **Phase 87:** the skin-tone trial on real glass. Choose Floyd-Steinberg versus a lower-noise kernel only after the owner reviews the set. Decide whether to use the existing on-glass-adjusted `PALETTE_RGB` or a measured palette (see Gaps).
- **Phase 90:** RTC drift over 24 h deep sleep and the sleep-policy composition; needs the v1.3 battery work closed and a property test.
- **Phase 91:** iOS Safari HEIC-to-JPEG behaviour with `accept`; needs a real iPhone and an Android phone.
- **Phase 92:** the agreement's legal scope (French moral rights, licence scope) — owner and counsel, not engineering research.

Phases with standard patterns (skip research-phase):
- **Phase 88:** follows the existing `meta` key pattern (`frame_window:`, `frame_prep:`) and the `device_config` normaliser pattern.
- **Phase 89:** follows `move_aside` / `discard_aside` and the access-matrix test pattern.
- **Phase 93:** follows the existing wizard step registry.

## Open Decisions for the Owner

These need an answer before planning; the research does not settle them.

1. **Backup scope — KNOWN DISAGREEMENT.** FEATURES.md recommends including photos in the nightly backup (with the existing 14-day ageing and a `/frame-data` disclosure), because losing a family's set is worse. PITFALLS.md and ARCHITECTURE.md recommend excluding them: the backup is pulled to the owner's Mac, which is the admin's own machine, so "the admin never sees photos" would break; exclusion also means a VPS loss empties every "my photos" frame to the invitation screen. STACK.md's exclusion option is consistent with the privacy rule. Note that exclusion is the only option that keeps "deleted means gone" true for 14 days. Decision needed: include with disclosure, or exclude and accept data loss on restore.
2. **HEIC handling.** Options: (a) client-side conversion to JPEG plus a bilingual server refusal (recommended by STACK, PITFALLS, FEATURES); (b) server-side `pillow-heif` 1.9.0 (GPLv2 binary wheel, about 26 MB native code, libde265 CVE surface, breaks the stdlib-plus-Pillow rule). Recommendation is (a), pending real iPhone testing.
3. **Rotation sleep in the sleep precedence.** Where `photo_sleep_s` sits relative to calibration cap, display-off (flat 900 s), fast check-in window (Phase 83), battery-empty (flat 3600 s) and quiet hours. Options: flat 900 s or `max(900, base)` for display-off; keep the flat 3600 s battery-empty step; the fast window must still win after a visit. ARCHITECTURE puts the clamp in the chain before composition; PITFALLS says clamp last after every step. Recommendation: compose, then clamp to [60, 86400] last, and test the bound. This touches shared device policy, so schedule after v1.3's battery measurements.
4. **Daily boundary hour and per-frame offset.** Recommend 04:00 Europe/Paris and a per-frame offset from day one (stagger the 25 s fleet deadline).
5. **Invitation-screen cadence** — recommend 900 s while empty.
6. **Result band on rotated frames** — recommend making `result_band` orientation-aware in v1.4 (not accepted as sideways).
7. **Collection credit on the glass** — the agreement does not require it; decide whether to draw it.
8. **Max stored master size** — FEATURES says 1600 px long side; ARCHITECTURE says 1600 px (JPEG q≈85); STACK says about 2000 px (WebP q≈85); PITFALLS says panel long edge × 1.25 (about 2000 px). Pick one; 1600 px is enough for the 13.3" window with no upscaling, 2000 px gives slack for crops.
9. **Dithering palette** — STACK says dither against the existing on-glass-adjusted `PALETTE_RGB`; PITFALLS says a measured palette is needed for faces. Decide after the skin-tone trial.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH (versions, licences, Pillow capabilities); MEDIUM (browser HEIC, render quality) | Checked on PyPI and by running wheels; no on-glass trial yet. |
| Features | MEDIUM | Competitor behaviour from vendor help pages and reviews; in/out scope from the owner's 2026-12-18 scoping. |
| Architecture | HIGH for integration points; MEDIUM for timing | Each integration point checked in code; RTC drift and render time unmeasured. |
| Pitfalls | HIGH for integration pitfalls; MEDIUM for library, platform and legal points | Code checked; Pillow, iOS and ESP32 behaviour from training knowledge; legal points not a lawyer's reading. |

**Overall confidence:** MEDIUM — the engineering plan is well grounded in the code; the product-quality (skin tones on glass), iOS upload, RTC drift and legal agreement remain to be proven.

### Gaps to Address

- **Skin tones on glass:** no on-glass trial yet. Handle in phase 87 with a fixed owner-reviewed test set; do not freeze render parameters before it.
- **Palette choice:** existing adjusted palette versus measured palette (decision 9). Resolve in phase 87.
- **iOS Safari upload behaviour:** unverified on a real device. Handle in phase 91 UAT; keep the bilingual refusal as fallback.
- **RTC drift over 24 h:** MEDIUM confidence. Measure on a real frame; the boundary-plus-grace design tolerates either direction.
- **Render time on VPS-1:** about 1 s per changed photo is estimated; time it in phase 87 and pre-render if the 25 s fleet deadline is at risk.
- **Artist agreement scope:** must cover cropping, resizing, dithering, frames, territory, duration, credit and withdrawal. Owner action, entry gate for phase 92.
- **Admin-visible surfaces:** the list in ARCHITECTURE.md (gallery, frame previews, feedback snapshot, Diagnostics, journald) must be checked again in each UI phase.

## Sources

### Primary (HIGH confidence)
- Repository code read for this research (all paths under `/home/user/skypane`): `server/poll_cycle.py`, `server/polling/fleet_cycle.py`, `server/panel_format.py`, `server/plane/dither.py`, `server/hardware.py`, `server/frame_window.py`, `server/device_policy.py` (`WAKE_INTERVAL_MAX_S = 3600`), `server/label_qr.py`, `server/plane/render/giant/setup_screen.py`, `server/result_band.py`, `server/account_deletion.py`, `server/fleet_ops.py`, `stub-server/byos_server.py`, `stub-server/byos_sleep.py`, `companion/access.py`, `companion/routes.py`, `companion/upload_form.py` (4 MiB cap), `companion/illustration_normalize.py` (no `MAX_IMAGE_PIXELS`), `deploy/backup/skypane_backup.py` (`DEVICE_INCLUDE_DIRS = ("gallery",)`, `KNOWN_EXCLUDED`), `deploy/Caddyfile`, `firmware/main/validate.h` (`FP_SLEEP_S_MAX 86400`), `firmware/main/api_client.c` (no bearer on image GET).
- PyPI JSON API for `pillow` and `pillow-heif` (latest versions, licences, cp314 wheels); local install and run of Pillow 13.0.0 and pillow-heif 1.9.0.
- Pillow 13.0.0 release notes (https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html).
- `.planning/PROJECT.md` section "Next Milestone: v1.4 Photo" (owner-approved scope, 2026-12-18).

### Secondary (MEDIUM confidence)
- Aura help centre (shuffle, position, background) — https://help.auraframes.com/hc/articles/360010070214, https://help.auraframes.com/hc/articles/360051589374
- Nixplay plan limits and resize rules — https://www.nixplay.com/blogs/faq/plan-limits-usage-management-and-restricted-content
- Meural art library and Artists Rights Society — https://www.netgear.com/uk/home/digital-art-canvas/art-library
- esp32-photoframe behaviour (random once-each, deep sleep) — https://github.com/aitjcize/esp32-photoframe
- iOS picker transcoding behaviour — https://developer.apple.com/forums/thread/743037, https://bugs.webkit.org/show_bug.cgi?id=267277, https://bugs.webkit.org/show_bug.cgi?id=303803
- libde265 memory-safety CVEs — https://ubuntu.com/security/notices/USN-8573-1, https://osv.dev/vulnerability/CVE-2026-45383
- `.planning/notes/photo-mode-concept.md`, `.planning/seeds/SEED-013-photo-display-mode.md`, `.planning/seeds/SEED-023-private-repository-switch.md`

### Tertiary (LOW confidence)
- Exact crop behaviour of Spectra 6 vendor apps (undocumented).
- iOS Safari JPEG conversion of library photos on `<input type="file">` (training knowledge; verify on device).
- French moral-rights and licence-scope reading (Code de la propriété intellectuelle L121-1, L131-3) and GDPR household-exemption reading — not a lawyer's reading; owner to record in `COMPLIANCE.md`.

---
*Research completed: 2026-12-18*
*Ready for roadmap: yes, once owner decisions 1–3 are answered (backup scope, HEIC handling, sleep precedence)*
