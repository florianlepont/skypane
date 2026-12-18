# Feature Research

**Domain:** Photo display mode for a battery e-ink frame fleet (Spectra 6, 13.3" 1200x1600 and 7.3" 800x480, server-rendered images, companion web app)
**Researched:** 2026-12-18
**Confidence:** MEDIUM (product conventions from vendor help pages and reviews; the in/out lines come from the owner's scoping of 2026-12-18 in `.planning/PROJECT.md`, which this file follows and does not reopen)

Scope reminder (owner, 2026-12-18): own photos (50 per frame, reduced and recompressed, no original kept) **or** the artist collection (Atelier Jacqueline Suzanne), never mixed; frame profile Photo / Plane / Both set by the admin; rotation hourly / 6 h / 12 h / daily, random-no-repeat or upload order; fill the calibrated window with adjustable crop and a 6-colour preview; orientation in photo mode only; invitation screen when empty; the admin never sees photos. **Out:** messages (MSG-01), public-domain collections, the power-saving mode (SEED-016), and the repository switch to private, which stays the last step and is not a feature here.

## How the category handles each topic (evidence summary)

| Topic | What products do | Lesson for SkyPane |
|-------|------------------|--------------------|
| Upload | Aura and Nixplay: phone app plus web, any number of photos, server-side resize (Nixplay caps a free-plan file at 3 MB and resizes it). Spectra 6 frames (Aluratek, Reflection, Paper 7, Waveshare PhotoPainter community firmware): phone app or a browser drag-and-drop page, then automatic processing. | Browser upload from the companion (phone width) with server-side normalisation is the norm. Users do not expect to prepare a file. |
| Quota | Nixplay sells storage tiers (500 MB free); Aura has no visible limit. E-ink frames hold a small on-device set. | A fixed count (50) is acceptable if the UI shows "n / 50" and refuses the 51st clearly. A paid tier is not relevant. |
| Rotation | LCD frames: seconds to an hour (Nixplay 5 s to 1 h). E-ink frames: hours or days, deep sleep between changes (esp32-photoframe "Auto Rotate" on a schedule; Aluratek schedules at intervals). | Hourly to daily matches e-ink expectations; second-scale slideshows are an LCD habit. |
| Order | Aura: Shuffle or Chronological, and its own help says shuffle does not show photos equally often. esp32-photoframe: random mode shows every photo once before repeating. | "Random without repeats" (shuffle-bag) is the better random. Two choices are enough. |
| Crop/fit | Aura: fill by default, per-photo "Position" (pan) in the app, black or blurred-fill background otherwise. Kodak-style "Fit or Fill". | Fill by default plus a per-photo pan/zoom is table stakes. Bands only as a per-photo fallback. |
| Orientation | LCD frames rotate automatically with a sensor. E-ink frames make it a setting, or don't have one. | A per-frame setting is expected; a 90-degree turn changes the canvas, so it is not a cosmetic flag. |
| Empty state | Aura and Nixplay show a "add photos with the app" screen with the app name or a code. | A screen with a QR code to the upload page is the category norm. |
| Collections | Meural: 30,000+ licensed works, browsed by artist, museum or mood, including rights-cleared modern work through the Artists Rights Society. | A curated collection needs a credit and a way to withdraw it. One collection does not need browsing. |
| Privacy | Aura: invitation-only members per frame. Cloud frames keep originals indefinitely. | Owner and co-managers only, reduced copy only and real deletion go further than most products and can be said plainly on `/frame-data`. |

## Feature Landscape

### Table Stakes (Users Expect These)

| Feature | Why Expected | Complexity | Notes / dependencies on existing features |
|---------|--------------|------------|-------------------------------------------|
| **Frame profile Photo / Plane / Both, set by the admin** | A sold photo frame must never show a plane screen. Both is for testers only. | LOW–MEDIUM | New column next to the per-device mode (`server/detection.py` as a model). Console prepare page (Phase 74) and frame page. Plane frames keep today's behaviour byte for byte. |
| **Mode switch for a Both frame** in its settings | A tester compares both modes. | LOW | Companion frame settings (`companion/frame_settings.py`). Owner and co-manager rules from `co_managers.py` and the access matrix. |
| **Upload from the companion at phone width** (several files at once, progress, "n / 50") | Every competitor uploads from a phone. | MEDIUM | Reuse the hardening of the illustration upload (size limit, strict Pillow decode, no trusted filename), not its normaliser (it fits a 450x132 box). CSRF and step-up patterns already exist. Bilingual strings in `companion/i18n_fr/`. |
| **Server-side reduction and recompression, original dropped** | Users expect "it just works"; privacy needs it. | MEDIUM | Keep one reduced master large enough for both panels and both orientations (long side >= 1600 px) and render per frame from it. Apply EXIF orientation **before** reduction. Strip all metadata (EXIF GPS, camera, dates) on save. Accept JPEG, PNG and WebP. iPhone photos chosen from the photo library usually arrive as JPEG; a HEIC file must get a clear refusal message, not a crash (Pillow has no HEIC without pillow-heif, which is not in the stack). |
| **Quota: 50 photos per frame, server-wide ceiling** | A visible limit avoids surprise. | LOW | Count per frame in `fleet.db` and a disk ceiling checked before the write. The 51st upload is refused in both languages. |
| **Delete a photo (file gone from disk)** | Basic control. Privacy promise. | LOW | Atomic delete (`server/atomic_io.py` patterns). If the deleted photo is on the panel, the next poll moves on. |
| **Photo list with thumbnails** (owner and co-managers only) | Users need to see what is on the frame. | LOW–MEDIUM | Thumbnails served through an owner/co-manager-checked route, never a static URL. The Console must have no such route (default-deny access matrix, `test_access_matrix.py`). |
| **Fill the calibrated visible window by default** | Bands waste a third of the screen (concept trials); every frame fills. | MEDIUM | Depends on Phase 74.2 (`server/frame_window.py`): render into the frame's own window, the type's window when uncalibrated. |
| **Adjustable crop per photo** (pan and zoom inside the window shape) | Aura "Position". Auto-centre cuts off heads. | MEDIUM–HIGH | Store the crop as fractions of the master (not pixels) so it survives a calibration change, an orientation change and both panel sizes. The UI is a draggable box at phone width with touch, in a browser test (pytest-playwright). |
| **6-colour preview before saving** | Spectra 6 dithering surprises people. The concept note asks for honest expectations. | MEDIUM | Render the preview on the server with the same function as the frame, so they never differ. The plane path's preview cache (`preview_images.py`) is a model. |
| **Photo render path with contrast and saturation lift, then dithering** | Without it the result is "dull and greyish" (trials of 2026-11-10). | MEDIUM | A new module beside `server/plane/dither.py`, reusing the palette in `server/panel_format.py`. Plane rendering and `server/fixtures/golden` are not touched. Skin-tone samples are tested before the parameters are frozen. |
| **Rotation cadence per frame: 1 h, 6 h, 12 h, daily (default daily)** | E-ink frames change slowly. | MEDIUM | A server-driven `sleep_s` that is the time left to the next rotation. It must compose with the existing sleep rules in `device_policy.py` (quiet hours, battery low and critical, display off, the fast check-in window of Phase 83). Content-hash skip in `byos_server.py` means wakes between rotations cost no redraw. No firmware change expected. |
| **Order: random without repeats, or upload order** | Aura offers Shuffle / Chronological. Its plain shuffle repeats unevenly. | LOW | A shuffle bag per frame stored in its `devices/<id>/` state. Rebuilt when photos are added or deleted. Never shows the same photo twice in a row when there are 2 or more. |
| **Orientation per frame (portrait, landscape, upside down), photo mode only** | Wall placement differs. | MEDIUM–HIGH | 180 degrees is a rotation of the final bitmap. 90 degrees swaps the canvas, so the crop and the **calibrated window must be rotated too** (Phase 74.2 margins are stored in native panel coordinates). The plane screen ignores the setting. Status and hold screens: settle whether they follow the orientation (recommendation: yes for photo frames, or the battery screen is sideways). |
| **Empty "my photos" frame: invitation screen with a QR code** | Category norm. Without it the frame looks broken. | LOW–MEDIUM | Reuse `server/label_qr.py` and the frame-screens style. Drawn in the frame's window and orientation. Also covers "all photos deleted". |
| **Getting-started wizard: "Planes or photos?" for a Both frame; the photo path skips the place step and ends on first photos** | Phase 77 built the wizard so photo steps fit without a rewrite. | MEDIUM | Phase 77 step registry; the first-image step becomes "first photo" (or the invitation screen if none). Phase 83 fast check-ins make the first photo show quickly. |
| **Privacy: owner and co-managers only, never the admin** | Owner decision. Users expect family photos to stay private. | MEDIUM | Access matrix and its guard tests. No photo in feedback snapshots (Phase 84), CSV exports, Console previews or the admin's diagnostic view. A Console preview of a photo frame shows a placeholder. |
| **Account deletion removes all photos; retired frames are emptied** | GDPR expectation. Phase 86 promise. | LOW–MEDIUM | Extend `server/account_deletion.py` and its failure-injection tests. Co-manager removal keeps the photos (they belong to the frame). |
| **`/frame-data` and `COMPLIANCE.md` describe photo storage** | Phase 72 and 84 pattern. | LOW | Bilingual. Say: reduced copy only, who sees it, deletion, backup rule. |
| **Backup scope decided and written down** | Photos are personal data inside the state root. | LOW | `deploy/backup/skypane_backup.py`. Recommendation: include photos (losing a family's set is worse) with the existing 14-day ageing, and say so on `/frame-data`. The alternative (exclude) must also be explicit. |

### Differentiators (Competitive Advantage)

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Artist collection (Atelier Jacqueline Suzanne), credited and withdrawable** | Original art nobody else has. Meural-like curation at a hobby scale. | MEDIUM | Images stored only on the server, outside the repository (the repository is still public). A tracking file per image (title, author, licence = written agreement, date). Credit on the companion (frame page and `credits_page.py` / `credits.json`). On the panel, an optional small credit line in the window margin. Withdrawing the collection switches its frames to the invitation screen or to "my photos" and says so. Per frame the source is one or the other. |
| **Fit to the frame's own calibrated window** | Competitors fill the panel. SkyPane fills what the mat actually shows, so no face is cut by the mat. | (in table stakes) | Possible only because of Phase 74.2. Say it in the UI ("fitted to your frame's visible area"). |
| **Honest 6-colour preview with a short explanation** | Sets expectations for e-ink colour that other Spectra 6 apps hide. | LOW (on top of the preview) | One line under the preview, in both languages. |
| **Battery benefit visible to the owner** | A daily photo frame wakes far less than a plane frame. | LOW | The next-wake estimate (Phase 83) already exists. Show the rotation-driven next change. No autonomy figure until it is measured (concept note). |
| **No original kept, no metadata kept** | Stronger than cloud frames. A plain, checkable promise. | (in table stakes) | Write it on `/frame-data`. |
| **Shuffle bag that never repeats until all are shown** | Fixes Aura's known complaint. | LOW | In table stakes above; mention it in the setting's help text. |

### Anti-Features (Commonly Requested, Often Problematic)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Any admin view of user photos (moderation, support, "view as owner") | Support convenience. | Breaks the owner's explicit privacy rule. | Admin sees counts and sizes only. Support asks the owner for a phone screenshot. |
| Keeping originals ("so we can re-render later") | Better quality for future panels. | Privacy and storage cost. Owner decided against it. | Keep one master at the largest panel's long side (1600 px). A bigger future panel means re-uploading. |
| Sync from Google Photos / iCloud albums / email-to-frame | Nixplay and Aura offer it. | OAuth scopes, third-party data flow, quota bypass, out of scope since 2026-11-10. | Upload from the phone's file picker. |
| Mixing my photos and the collection on one frame | "More variety". | Owner decision: never mixed. Complicates credits and withdrawal. | One source per frame, switchable. |
| Public-domain collections, CC-BY images | Free content. | Out of v1.4. CC-BY needs on-panel attribution per image. | Later milestone with the tracking file already built for the artist. |
| Messages over photos (MSG-01) | Family use. | Out of v1.4. | Later. |
| Rotation shorter than 1 hour, slideshows, transitions | LCD habit. | Each redraw is 20–25 s of flashing and battery. Power-saving work (SEED-016) is out. | 1 h minimum. A one-off "show this photo now" could come later. |
| Automatic switch plane ↔ photo (no plane around, time of day) | Seems clever. | Owner decided one mode per frame. Confusing on a wall. | A Both frame for testers, switched by hand. |
| ML smart crop / face detection | Saves the user a drag. | New dependency outside "stdlib + Pillow + requests", runs on faces (sensitive), wrong on art. | Centre crop (or simple entropy-based crop with Pillow) plus manual adjustment. |
| Video, Live Photos, GIF animation | Phones produce them. | Not displayable on e-ink. | Refuse with a clear message; take the first frame only if trivial (recommend: refuse). |
| Per-photo captions, dates or places on the panel | LCD frames do it. | Text over dithered photos reads badly. EXIF date or place would mean keeping metadata. | None in v1.4. |
| Orientation for the plane screen | Symmetry. | Owner decision: photo mode only. Plane layouts and golden fixtures would multiply. | Plane screen unchanged. |
| Sharing a frame's upload link publicly or with non-members | Families want grandchildren to add photos. | Bypasses invitation-only access. | Co-managers (existing) can upload. The QR code on the invitation screen leads to the sign-in, not to an open upload. |
| A user-chosen bands/blur background style | Aura-like option. | Bands waste a third of the screen. Blur is busy on 6 colours. | Bands only as a per-photo fallback (concept decision 5), plain background colour from the palette. |

## Feature Dependencies

```
Frame profile (Photo/Plane/Both, admin, Console prepare page — Phase 74)
    └──gates──> Display mode per frame (Both frames switch in settings)
                    └──requires──> Photo render path (new, beside plane/dither.py; panel_format palette)
                                       └──requires──> Calibrated window (Phase 74.2 frame_window.py)
                                       └──requires──> Orientation per frame (rotates canvas, window and crop)

Photo storage (reduced master, quota, owner/co-manager access, real delete)
    └──requires──> Access matrix + co-manager roles (existing)
    └──feeds──> Photo list + thumbnails ──> Crop editor ──> 6-colour preview (same render function)
    └──feeds──> Rotation (cadence + shuffle bag) ──> sleep_s composition (device_policy.py, Phase 83 fast window)
                                                    └──uses──> content-hash redraw skip (byos_server.py)

Artist collection (server-only files + tracking file + agreement)
    └──alternative-to──> My photos (per-frame source, never mixed)
    └──requires──> Credits (credits_page.py / credits.json) and a withdrawal path

Empty state (invitation screen, label_qr.py) ──requires──> Display mode + Orientation + Calibrated window

Wizard photo path ──requires──> Phase 77 step registry, Display mode, Upload, Empty state

Privacy closure: account deletion (Phase 86) + /frame-data + COMPLIANCE.md + backup decision
    └──requires──> Photo storage layout settled first

Plane rendering + server/fixtures/golden ──must-not-change──> (photo path is separate)
```

### Dependency Notes

- **Render path before UI:** the preview, the crop editor and the frame all call one server render function; building it first (server only, both panels, skin-tone samples) is what the concept note's phase 1 proposes and it lets tests pin the output before any UI.
- **Orientation before crop storage is frozen:** the crop is stored relative to the master and resolved against the oriented window at render time; if orientation lands after the crop editor, stored crops may need migration.
- **Rotation requires the sleep composition of Phase 83:** the rotation's `sleep_s` is one more input to the existing precedence (battery critical/low, quiet hours, display off, fast window). The fast window must still win after a visit, so an upload shows within seconds, then the frame falls back to the rotation pace. Concept risk 6 asked to wait for battery measurements before changing wake policy; the owner's scope says "server-driven sleep", so this is a server-only change, but its ordering in the precedence needs a decision.
- **Storage layout before privacy closure:** account deletion, backup and `/frame-data` text all depend on where photos live (recommended: `devices/<id>/photos/` under the state root, so frame retirement and deletion already sweep the directory).
- **Artist collection conflicts with repository being public:** its files must never enter git; tests use synthetic images. Deploy must carry them outside releases (state root or a separate path), and the backup decision covers them.
- **Profile Photo conflicts with plane settings:** a Photo frame hides place/runway/detection settings; a Plane frame hides photo settings; only Both shows the switch.

## MVP Definition

### Launch With (v1.4)

- [ ] Frame profile (admin) and mode switch for Both frames — gates everything.
- [ ] Photo render path (fill window, contrast/saturation lift, dithering, skin-tone check) — the product's look.
- [ ] Upload with reduction, metadata strip, quota 50, delete, thumbnails, owner/co-manager-only access — core use.
- [ ] Crop adjustment and 6-colour preview — without them faces get cut and colours surprise.
- [ ] Rotation cadence and order, server-driven sleep — core use and the battery win.
- [ ] Orientation per frame (photo mode) — wall placement.
- [ ] Invitation screen with QR code — first contact and the empty case.
- [ ] Wizard "Planes or photos?" and photo path — gift frames reach photos without help.
- [ ] Artist collection, credited and withdrawable — owner-scoped differentiator.
- [ ] Account deletion, `/frame-data`, `COMPLIANCE.md`, backup decision — must be true before a tester uploads a family photo.

### Add After Validation (v1.4.x)

- [ ] Per-photo "bands" fallback — trigger: testers report crops they cannot fix.
- [ ] "Show this photo now" — trigger: testers ask to pick one.
- [ ] Credit line on the panel itself — trigger: artist asks for it.

### Future Consideration (v2+)

- [ ] Public-domain collections and CC-BY attribution — needs on-panel credit.
- [ ] Messages with photos (MSG-01).
- [ ] Power-saving mode and measured autonomy for photo frames (SEED-016, v1.5 telemetry).

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Photo render path (window fill, lift, dither) | HIGH | MEDIUM | P1 |
| Frame profile + mode | HIGH | LOW | P1 |
| Upload / reduce / quota / delete / list | HIGH | MEDIUM | P1 |
| Privacy access rules (no admin) | HIGH | MEDIUM | P1 |
| Rotation cadence + shuffle bag + sleep_s | HIGH | MEDIUM | P1 |
| Crop editor | HIGH | MEDIUM–HIGH | P1 |
| 6-colour preview | HIGH | MEDIUM | P1 |
| Orientation (incl. 90-degree window rotation) | MEDIUM | MEDIUM–HIGH | P1 |
| Invitation screen + QR | MEDIUM | LOW | P1 |
| Wizard photo path | MEDIUM | MEDIUM | P1 |
| Account deletion / frame-data / compliance / backup | HIGH (trust) | LOW–MEDIUM | P1 |
| Artist collection + credits + withdrawal | MEDIUM | MEDIUM | P1 (owner scope) |
| Bands fallback | LOW | LOW | P2 |
| Panel credit line | LOW | LOW | P3 |

## Competitor Feature Analysis

| Feature | Aura | Nixplay | Meural | Spectra 6 frames (Aluratek, Reflection, PhotoPainter / esp32-photoframe) | SkyPane approach |
|---------|------|---------|--------|-------------------------------------------------------------------------|------------------|
| Upload | App, unlimited | App/web, plan storage (500 MB free) | App/web | App, NFC or browser | Companion web, 50 per frame |
| Storage of originals | Cloud | Cloud, resized above 3 or 12 MB | Cloud | Device or app | Reduced master only, no metadata |
| Order | Shuffle / chronological | Shuffle | Playlist | Random (once each) or sequential | Random without repeats / upload order |
| Cadence | Seconds to hours | 5 s to 1 h | Configurable | Scheduled intervals, deep sleep | 1 h, 6 h, 12 h, daily |
| Crop | Fill + per-photo pan | Fit/fill | Fit to canvas | Automatic (not documented) | Fill calibrated window + per-photo crop + dithered preview |
| Orientation | Sensor (some models) | Sensor | Sensor | Setting / none | Per-frame setting, photo mode only |
| Empty state | "Add photos" screen | Setup screen | Art library default | Varies | Invitation screen + QR |
| Curated art | — | — | 30k+ licensed works | — | One artist collection with agreement |
| Privacy | Invite-only members | Account + friends | Account | Local | Owner + co-managers, never admin |

## Sources

- Aura help center: Shuffle vs Chronological (shuffle shows photos unevenly), photo "Position" crop, background fill — https://help.auraframes.com/hc/articles/360010070214, https://help.auraframes.com/hc/articles/360051589374 (MEDIUM)
- Nixplay plan limits (500 MB free, resize to 3 MB / 12 MB) — https://www.nixplay.com/blogs/faq/plan-limits-usage-management-and-restricted-content (MEDIUM); Nixplay review (5 s–1 h interval) — https://www.trustedreviews.com/reviews/nixplay-smart-photo-frame-9-7-inch (LOW, older)
- Meural art library and Artists Rights Society licensing — https://www.netgear.com/uk/home/digital-art-canvas/art-library, https://artfixdaily.com/artwire/release/7534-meural-partners-with-artists-rights-society-to-offer-copyrighted- (MEDIUM)
- esp32-photoframe (random once-each, sequential, deep sleep between rotations, measured-palette dithering) — https://github.com/aitjcize/esp32-photoframe (MEDIUM)
- Aluratek 13.3" Spectra 6 frame (interval scheduling) — https://aluratek.com/products/13-3-epaper-wifi-digital-photo-frame; Paper 7 — https://linuxiac.com/?p=182414; Geniatech EPC1000M (29 s refresh) — https://www.geniatech.com/product/epc1000m/ (LOW–MEDIUM)
- Project: `.planning/PROJECT.md` (v1.4 scope), `.planning/notes/photo-mode-concept.md` (trials, risks), `.planning/seeds/SEED-013-photo-display-mode.md`, `.planning/workstreams/v1-3/ROADMAP.md` (Phases 74.2, 77, 83, 84, 86); code read: `server/frame_window.py`, `server/redraw_policy.py`, `server/device_policy.py`, `server/label_qr.py`, `companion/illustration_normalize.py`, `companion/credits.json`.
- Not verified: iOS Safari's JPEG conversion of library photos on upload (training knowledge, LOW); exact crop behaviour of Spectra 6 vendor apps (not documented).

---
*Feature research for: photo display mode on a battery e-ink frame fleet*
*Researched: 2026-12-18*
