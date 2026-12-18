# Pitfalls Research

**Domain:** Adding user photo upload, private storage, 6-colour e-paper photo rendering, rotation, orientation, a licensed artist collection and per-frame profiles (Photo / Plane / Both) to SkyPane, a live battery e-paper fleet with continuous deploy from a public repository.
**Researched:** 2026-12-18
**Confidence:** HIGH for the integration pitfalls (each one was checked against the code named below); MEDIUM for library and platform behaviour (Pillow, iOS upload behaviour, ESP32-S3 RTC drift), which comes from training knowledge and was not re-fetched this session; MEDIUM for the legal points (French author's rights, GDPR), which are not a lawyer's reading.

Phase names below follow the possible phases in `.planning/notes/photo-mode-concept.md` and the v1.4 scope in `.planning/PROJECT.md`. Numbers start at 87, but the roadmap sets the order. **P-Pipeline** = photo pipeline (server only). **P-Privacy** = storage, privacy, quota and backup. **P-Profile** = frame profile, mode, rotation and wake. **P-Orient** = orientation and fit. **P-UI** = companion upload, crop, preview, wizard and the invitation screen. **P-Artist** = the artist collection. **P-Private** = the repository switch (SEED-023, last step).

## Critical Pitfalls

### Pitfall 1: Photo renders leak to the admin and to backups through existing plumbing

**What goes wrong:**
The admin sees a user's photo, or the photo survives in backups, without anyone writing an "admin view". Several current paths do this on their own:
- `server/poll_cycle.py` `publish_canvas()` archives every changed canvas to the frame's `gallery/` directory (`_save_to_gallery`). If the photo path reuses `publish_canvas()`, each dithered photo lands in `devices/<id>/gallery/`.
- `companion/routes.py` serves `/gallery/...` behind `OWNER_DEVICE`. `companion/access.py` says "An admin reaches any existing device", so the admin can open those renders.
- `deploy/backup/skypane_backup.py` lists `gallery` in `DEVICE_INCLUDE_DIRS`. Photo renders would then go into every nightly archive, and from there to the owner's Mac (kept 30 newest + 12 monthly, per `COMPLIANCE.md`). The owner's Mac is the admin's own machine.
- The `/img/<id>/<sha>.bin` store (`IMG_KEEP = 8` in `stub-server/byos_server.py`) and `panel.bin` keep the last packed photo after the user deletes it. They are excluded from backups, but they stay on disk.
- Any admin surface that shows "the frame's current picture" (Console frame card, diagnostics, a tester-feedback snapshot, a future feedback attachment) shows the photo.

**Why it happens:**
In this codebase the admin is a superset of every owner, and "render → publish → archive" is one shared function. A new mode that plugs into the existing route table and publish path inherits admin visibility and backup by default. Nobody has to decide it.

**How to avoid:**
- Treat photo access as a new access class: owner and co-managers only. An admin who is not owner or co-manager of that frame gets 404, not 403, so the photo's existence does not show. Add it as a new route type in `companion/access.py`, not as `OWNER_DEVICE`. Extend `companion/test_access_matrix.py` with an explicit "admin → photo routes = 404" row.
- In photo mode, do not archive to `gallery/`. Give the photo path its own publish function that writes `panel.bin` (needed by the device server) and nothing else. If code reuses `publish_canvas()`, a test must show that a photo cycle adds no gallery file.
- Store photos under a directory that the backup allow-list deliberately leaves out. Add it to `KNOWN_EXCLUDED` with a comment, so the drift line does not fire. Decide in P-Privacy and record in `COMPLIANCE.md`: **photos are not backed up**. A lost server means users upload again. This is the only choice that keeps "deleted means gone" and "admin never sees" true, because the admin holds the backups.
- When a photo is deleted or the frame leaves photo mode, also clear `panel.bin` and the frame's `img/` entries that came from that photo. Then re-render, so the device server stops offering the old hash.
- Write the guarantee honestly in `COMPLIANCE.md` and `/frame-data`: the admin has root on the VPS. "Never sees" is a product rule (no view, no backup copy, no log line). It is not cryptographic. Do not claim encryption you do not have.

**Warning signs:**
`gallery/` grows on a photo frame. A backup archive's listing contains a photo-directory path or more gallery files than expected. An admin session gets 200 on any `/photos/...` or `/gallery/...` URL of a frame they do not own. The backup drift line names the new photo directory.

**Phase to address:** P-Privacy, with the route class designed in P-Pipeline. Verify again in P-UI, because each new page adds routes.

---

### Pitfall 2: Upload hardening copied from the illustration path, which was built for trusted admin art

**What goes wrong:**
A decompression bomb (a small file with a huge pixel count) uses up the VPS-1's RAM and stops the companion, the poll loop and the device server together. A polyglot file (JPEG + ZIP/HTML/PDF) is stored and later served with a guessable or sniffable type. EXIF GPS coordinates, camera serial numbers, timestamps or embedded thumbnails are kept. The embedded EXIF thumbnail can even show the *uncropped* original. An image with an EXIF orientation flag is displayed sideways.

**Why it happens:**
`companion/upload_form.py` caps the request at 4 MiB (`MAX_UPLOAD_BYTES`), but a 4 MiB JPEG or PNG can declare tens of thousands of pixels per side. The code does not set `Image.MAX_IMAGE_PIXELS` anywhere. Pillow's default only *warns* at ~89 Mpx and raises at about twice that, which is still more memory than a small VPS should give one request. `companion/illustration_normalize.py` opens images for an admin-only flow, so it was never hardened against hostile input. Pillow also detects the format from content and accepts many formats unless told otherwise.

**How to avoid:**
- Before decoding, call `Image.open()` with `formats=("JPEG", "PNG", "WEBP")` (add HEIF only if Pitfall 3 is resolved that way), check `img.size` against a hard pixel cap (for example 40 Mpx, which covers modern phone photos) and refuse above it. Then call `img.draft()` for JPEG so it decodes at reduced scale. Set `Image.MAX_IMAGE_PIXELS` deliberately in the photo module and treat `DecompressionBombWarning` as an error.
- Decode in a resource-limited worker: a subprocess with `resource.setrlimit(RLIMIT_AS)` and a timeout, or a semaphore of 1. Then concurrent uploads cannot starve the poll timer that drives every frame.
- Apply `ImageOps.exif_transpose()` first. Then convert to RGB from the embedded ICC profile (Pitfall 6). Then build a **new** image from the pixel data and save it with no `exif=`, `icc_profile=`, XMP or comment. This drops GPS, serial numbers and the thumbnail by construction. Test it: upload a fixture with GPS + thumbnail + orientation 6, then assert the stored file has no EXIF/XMP block and the right orientation.
- The stored file is always the server's own re-encode (WebP or JPEG at panel size) under a server-generated name (random id or content hash). The client's filename is never used. Serve it with a fixed `Content-Type`, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline` and a CSP that the companion already sets. The re-encode is what defeats polyglots. Validating the input bytes alone does not.
- Rate-limit uploads per user and enforce the 50-per-frame quota **on the server**, inside the same lock that writes the file. A UI-only count can be bypassed.

**Warning signs:**
The companion's RSS rises sharply during an upload test. A poll-timer run takes longer while an upload is in progress. A stored file still has `Exif` in its header. A photo shot in portrait shows up rotated in the preview.

**Phase to address:** P-Pipeline (decode, strip, re-encode, with fixtures), and P-Privacy for the quota and rate limit.

---

### Pitfall 3: HEIC from iPhones, and adding a native codec just to accept it

**What goes wrong:**
Most testers' phone photos are HEIC. Pillow 13 has no HEIC decoder, so uploads fail with a confusing error. The quick fix, adding `pillow-heif`, brings libheif/libde265 native code, with a history of memory-safety CVEs, into a hash-locked `server/requirements.txt` on a public-facing upload path.

**Why it happens:**
Developers test with JPEGs from a desktop. The iPhone case only appears with real testers, after 25 Dec.

**How to avoid:**
- Prefer making the browser send JPEG. Safari on iOS converts HEIC to JPEG when the file input's `accept` lists JPEG/PNG and not HEIC (MEDIUM confidence: long-standing iOS behaviour, test it on a real iPhone in UAT). Better still, resize in the browser: draw the image to a `<canvas>` at at most about 2× panel size and upload the canvas as JPEG/WebP. That also cuts upload size on mobile data. The server still re-validates and re-encodes (Pitfall 2), because it cannot trust the client.
- If HEIC must be accepted on the server, isolate the decoder in the limited subprocess and pin and track the native library version. Record it in `COMPLIANCE.md`'s dependency list.
- The refusal message must be bilingual and say what to do: "This format is not supported — choose 'Most Compatible' in camera settings or send a JPEG".

**Warning signs:**
UAT only used desktop JPEGs. Server log shows `UnidentifiedImageError` from mobile user agents.

**Phase to address:** P-UI (client resize and `accept`), P-Pipeline (server refusal path). Test on a real iPhone before release.

---

### Pitfall 4: Touching shared rendering code and breaking the plane screen or its golden fixtures

**What goes wrong:**
Someone "improves" `server/plane/dither.py` (auto-contrast, saturation, a measured palette) or `server/panel_format.py` `PALETTE_RGB` for photos. Every plane render changes, `server/test_golden_render.py` / `test_golden_giant_render.py` fail, and the tempting fix is to regenerate `server/fixtures/golden/*.json`. Every merge to `main` can deploy, so the changed plane screen reaches testers' walls.

**Why it happens:**
The concept trials found that plain Floyd-Steinberg against the nominal palette looks dull and that pre-processing helps. The obvious place to add pre-processing is the shared helper. Regenerating a baseline looks like routine maintenance.

**How to avoid:**
- Put photo rendering in its own package (for example `server/photo/`) that *calls* `panel_format.pack_panel()` and, if useful, `dither.panel_palette_image()`, and never edits them. Any palette or pre-processing that is photo-only (a measured-colour palette for error diffusion that maps back to the same six indices, contrast and saturation curves) lives in the photo package.
- Add a CI guard: a photo-milestone change must not modify `server/fixtures/golden/`. A test or a CODEOWNERS-style check fails if the golden baselines change in the same pull request as `server/photo/**`. The golden suites must pass unchanged.
- Give photo rendering its own golden fixtures. These are **synthetic or CC0 images only** (Pitfall 9), stored as hashes of the packed output so no image file is added where it is not needed.
- In `poll_cycle.py` / `fleet_cycle.py`, switch on the mode at the top: a photo frame goes to `run_photo_cycle()` and never into detection, enrichment, the ADS-B request budget or the plane renderer. A plane frame's path is byte-identical to today's. The test is to run the existing poll-cycle suites unchanged.

**Warning signs:**
A diff touching `dither.py`, `panel_format.py`, `server/plane/render/**` or `server/fixtures/golden/**` in a photo pull request. A golden-baseline JSON regenerated "to match".

**Phase to address:** P-Pipeline (separation and guard), checked again at every later photo phase.

---

### Pitfall 5: Wake cadence. Server policy caps at 1 h, longer sleeps have side effects, and the battery work is still running

**What goes wrong:**
- `server/device_policy.py` bounds `WAKE_INTERVAL_MAX_S = 3600`. The 6 h / 12 h / daily rotation needs longer sleeps, so the cap has to change. The firmware accepts up to `FP_SLEEP_S_MAX 86400` (`firmware/main/validate.h`). A "daily" sleep plus any added margin (quiet-hours shift, deferred-draw `+5`, jitter) goes above 86400. The frame rejects the JSON as `poll fail step=json` and drops into the backoff schedule, which wakes *more* often.
- Rotation built as "advance one photo per wake" drifts. The ESP32-S3 deep-sleep timer runs on an RC slow clock that can be off by a few per cent (MEDIUM confidence), which can mean an hour a day. The "daily 08:00 change" wanders, and a wake that fails and retries can advance twice.
- With 24 h sleeps, everything that waits for the next wake waits up to a day: OTA offers (a security fix), the green/red result band after a Wi-Fi change (`server/result_band.py`), the switch Photo → Plane on a Both frame, the first photo on an empty "Ajoutez vos photos" frame, and battery-low detection.
- Admin health views built on the wake interval misfire or go blind. `companion/frame_attention.py` "missed check-ins", the Diagnostic "check-ins received against expected", and "fast battery drop" over a window with one reading a day. The battery measurement work (DEVICE-05, `hardware/BATTERY-MODEL.md`) mixes photo and plane frames in one dataset.

**Why it happens:**
The concept says "no new firmware expected", so people assume only `sleep_s` changes. The interval is also an input to the device policy, quiet hours, battery-critical parking and admin health.

**How to avoid:**
- In photo mode, compute `sleep_s` as **time until the next rotation boundary** in wall-clock time (Europe/Paris, like quiet hours), clamped to `[WAKE_INTERVAL_MIN_S, 86400]`. Assert the upper clamp *after* every composition step in `stub-server/byos_sleep.py` (base → display-off → battery-critical → quiet hours). Choose the photo **by time slot** (for example a deterministic shuffle seeded by frame id and rotation epoch number), not by wake count. A retry or an early wake then shows the same photo, keeps the same hash and skips the redraw.
- Keep plane-mode bounds unchanged. Use a separate photo cadence constant, so `WAKE_INTERVAL_MAX_S` does not silently loosen for plane frames.
- Shorten sleep after something changes. When a user uploads the first photo, changes the source, crops, switches a Both frame's mode, or an OTA is staged, the server should shorten the *next* `sleep_s` to the next scheduled wake. That only helps frames that are awake. Tell the user plainly in the companion when the frame will next update ("Your frame will show it by about 08:00"), in English and French. An empty "my photos" frame should keep a short cadence (for example hourly) until it has a photo.
- Make admin health read the announced next wake (`next_iso`), which `missed_in_a_row()` already takes, and check that every caller passes the photo interval. Label photo frames in battery telemetry so the energy analysis can separate them.
- Sequence it: as the concept's risk 6 says, change the wake policy only after the current battery-measurement phases close, or behind a per-frame switch enabled first on the owner's frame.

**Warning signs:**
`poll fail step=json` on a photo frame. A frame "needs attention: missed check-ins" while healthy. The photo changes at a different hour each day. Two photo changes in one rotation slot after a Wi-Fi glitch.

**Phase to address:** P-Profile. Add a host test in `firmware.yml` that feeds 86400 and 86401 to `fp_sleep_s_parse`, plus a server property test that photo `sleep_s` ≤ 86400 for every combination of quiet hours, critical battery and display-off.

---

### Pitfall 6: Faces and gradients ruined by colour management and nominal-palette dithering

**What goes wrong:**
Skin turns green, orange or blotchy. Skies band. iPhone photos (Display P3 ICC) look washed out or hue-shifted. Errors only show on the real Spectra 6 glass, after a 20–25 s refresh, on a tester's wall.

**Why it happens:**
- Pillow's `convert("RGB")` ignores the embedded ICC profile. P3 values read as sRGB lose saturation and shift.
- `server/panel_format.PALETTE_RGB` holds the panel's *nominal* colours. Real Spectra 6 inks are darker and less saturated. Error diffusion against ideal values puts too few dark pixels in mid-tones and misplaces red and yellow in skin. Floyd-Steinberg on a 6-colour palette with no near-skin colour gives speckled faces whatever you do.
- The concept already flags skin tones as "not tested yet".

**How to avoid:**
- Convert from the embedded ICC to sRGB with `PIL.ImageCms` before anything else. Test with a P3 fixture.
- In the photo path only, diffuse error against a **measured** palette (photograph or colour-meter the real panel's six patches under room light), then map to the same six indices for `pack_panel()`. Use tone mapping (gamma, gentle S-curve, a saturation boost that is weaker in skin hues) instead of a global auto-contrast. Compare Floyd-Steinberg with a lower-noise kernel (Atkinson, or blue-noise ordered) on faces.
- Freeze the rendering only after an on-glass review of a fixed test set: several skin tones, a backlit portrait, a sunset gradient, a green landscape, a low-light indoor shot. Use the owner's own photos or CC0 portraits, viewed on the real frame and never committed if they show people (Pitfall 9).
- The companion preview must use the same server function and palette as the frame (render it on the server, show the measured-palette preview). Then "what you see before saving" matches the wall. A browser-side imitation drifts.

**Warning signs:**
The preview looks good on a laptop screen but the frame looks darker or colder. A tester says "faces look ill". The preview code imports a different palette than the frame path.

**Phase to address:** P-Pipeline (ICC, measured palette, tone curve), with an on-glass skin-tone checkpoint before P-UI's preview is built on it.

---

### Pitfall 7: Orientation and the visible window applied to the wrong frame of reference

**What goes wrong:**
Landscape or upside-down photos are cropped by the frame's mat. The calibrated visible window is in *panel* coordinates for the mounted orientation, so rotating the content without rotating the window cuts off a strip. Result bands, the low-battery icon and the invitation screen's QR code come out sideways or upside down, or are covered by the mat. The 800×480 EE04 profile, which is the testers' frame (CLAUDE.md), gets a crop computed for the owner's 1200×1600 EE02.

**Why it happens:**
Plane mode has one orientation per hardware profile, and every overlay assumes it. `server/result_band.py` draws "across the bottom of the frame's visible window" into the *packed* panel at serve time, after rendering, so the photo renderer's rotation does not reach it.

**How to avoid:**
- One function maps (hardware profile, frame orientation) → (canvas size, visible window in canvas coordinates, rotation to apply before packing). Use it for the photo render, the preview, the invitation screen, the low-battery icon and the result band. Rotate the *composed* canvas once, just before `pack_panel()`.
- Store the crop as a fraction of the reduced photo, per orientation, not as panel pixels. Then a change of orientation, a recalibration (`server/frame_window.py`) or the landscape panel does not invalidate it. Re-derive and clamp it if the aspect ratio changes.
- Make the serve-time band orientation-aware, or skip it for photo frames and show the Wi-Fi/OTA result in the companion. Decide explicitly. Otherwise a "MISE À JOUR FAITE" band stays upside down on a photo for a whole day (Pitfall 5).
- Do not let the low-battery indicator disappear in photo mode. It is a validated requirement (DEVICE-04) drawn by the plane renderer. The photo cycle must draw it too, within the visible window.
- Golden-hash tests for each (profile × orientation) cell, using synthetic test cards with an arrow and edge markers, so a wrong rotation or window is visible in the diff.

**Warning signs:**
Edges or the QR code cut on glass after rotating the frame. The band upside down. No battery icon on a low photo frame.

**Phase to address:** P-Orient (it depends on P-Pipeline), checked on glass with the mat on.

---

### Pitfall 8: Deletion that is not real deletion

**What goes wrong:**
"Delete photo" removes the database row but leaves the file, the rendered `panel.bin`, `img/<sha>.bin`, a per-orientation render cache, a preview cache or the browser cache. Account deletion (`server/account_deletion.py`) predates photos and misses the new directory. A co-manager who is removed keeps a cached preview URL that still works. Backups bring a deleted photo back on restore.

**Why it happens:**
Photos are spread over many derived files, and each was added by a different phase. Account deletion was written before photos existed.

**How to avoid:**
- One module owns every path a photo can produce: the stored copy, each orientation/crop render, previews, and the packed images it reached. It exposes `delete_photo()` and `delete_all_photos(frame)`. Call them from photo delete, frame source change, frame retirement or reassignment, and `server/account_deletion.py`. Add a test that walks the state root after each deletion and finds no file derived from the photo, by content hash.
- Serve photos and previews to the browser with `Cache-Control: private, no-store`, under an unguessable id, and check access on every request (no signed URLs that outlive a co-manager's removal).
- Since photos are not backed up (Pitfall 1), a restore cannot bring them back. Write that in `COMPLIANCE.md`'s retention table and in `/frame-data` (EN/FR). The `companion/test_frame_data_page.py` pattern can tie the page text to the code constants.
- Reassigning or retiring a frame (Retired after account deletion) must clear the photos and switch a "my photos" frame to the invitation screen. The next owner must never see the previous household's pictures.

**Warning signs:**
A file count under the photo directory that does not go down after deletion. A 200 on an old preview URL after a co-manager is removed. A retired frame still shows a family photo.

**Phase to address:** P-Privacy (module and account-deletion hook), P-Profile (retire/reassign path).

---

### Pitfall 9: The public repository leaks artist images, tester photos or derived renders

**What goes wrong:**
The artist's work, or a tester's family photo, ends up public. Ways it can happen: a fixture committed "temporarily", a golden PNG of a dithered artist image (a derivative), a Playwright screenshot or trace uploaded as a **public** CI artifact on failure, a sketch/UAT screenshot in `.planning/`, a debugging image pasted into an issue or pull request, or a bundled sample in the deploy tarball. The repository is public until the end of v1.4, and git history, forks, caches and archived artifacts last after a delete.

**Why it happens:**
Tests want realistic images. CI uploads artifacts automatically. `.planning/` is in the same public repository. The SEED-023 inventory was made in Phase 70, before any of this existed.

**How to avoid:**
- Commit only synthetic test images (generated in the test: gradients, colour bars, geometric "faces") or CC0 images with the source recorded in a tracking file. Never people's photos, never artist images, not even dithered or as thumbnails.
- Add a CI guard: fail on any new binary image file under `server/`, `companion/`, `test-support/`, `.planning/` that is not in an allow-list with a recorded licence. Use git attributes and a size check in `scripts/`, the same idea as the comment-history guard.
- Artist images live only in a server directory outside the release tree, uploaded by the admin through a Console action or `scp`, not by deploy. Deploy must never wipe or ship it (`deploy/activate.sh` swaps releases; keep the collection under the state root, not under the release).
- Turn off or scrub artifact upload for photo browser tests (no screenshots or traces of photo pages), or render only synthetic images in them.
- Re-run the SEED-023 inventory scan for image files and `.planning` attachments before the switch to private. Remember that going private does not undo what was already public.

**Warning signs:**
A `.jpg`/`.png`/`.webp` in a diff. A CI run with uploaded artifacts for a photo test. A file named after the artist anywhere in the tree.

**Phase to address:** P-Pipeline (guard before the first fixture exists), P-Artist (storage outside the repository), P-Private (final scan).

---

### Pitfall 10: The artist agreement does not cover what the product actually does

**What goes wrong:**
The artist objects later. Possible reasons: cropping and 6-colour dithering alter the work, the credit is missing on the frame, the work appears on frames that are later sold, or withdrawal takes days because frames sleep for 24 h and backups still hold the files. Under French law, moral rights (credit and respect for the integrity of the work) cannot be given up. A licence of economic rights must list each right granted, its scope, place and duration (Code de la propriété intellectuelle, L121-1 and L131-3; MEDIUM confidence, not a lawyer's reading).

**Why it happens:**
"She agreed to have her work shown" is an informal yes. Engineering then adds crop, recolouring, rotation, multiple frames and backups that the yes never covered.

**How to avoid:**
- The written agreement names: reproduction on the frames and in the companion preview. Adaptation explicitly covers cropping, resizing and reduction to six colours by dithering. Which frames (testers', any future sold frames or not). Territory and duration. The credit text and where it appears (companion photo details and `/frame-data` at minimum; on-frame only if agreed). Withdrawal notice and how long removal takes.
- Store the collection with a manifest (image id, title, credit, agreement reference, date added, withdrawn flag). The renderer refuses withdrawn ids, and the companion hides them.
- Withdrawal is an operation, not a manual `rm`: mark withdrawn, remove files and derived renders, move affected frames to the next image at their next wake, and keep the collection out of backups (or say in the agreement that backups hold copies for up to 14 days). Withdrawal is then complete within one rotation interval.
- Let the artist approve the dithered look on the real frame before release. "Dithered look is part of the product" must be her decision, not ours.
- Do not let users crop the artist's images freely unless the agreement allows it. Default to fit-with-bands or an artist-approved crop per image.

**Warning signs:**
No signed document in hand when P-Artist starts. The credit exists only in a code comment. Withdrawal is written as "delete the folder".

**Phase to address:** P-Artist. The agreement is a hard entry gate for the phase (owner action), and on-glass approval by the artist is its exit criterion.

---

### Pitfall 11: Profile and mode changes that break frames already on testers' walls

**What goes wrong:**
A migration sets a missing `profile`/`mode` to the wrong default, and a tester's plane frame shows the invitation screen on 26 Dec. A Both frame's wizard step re-runs for frames that already finished the wizard. A Photo-profile frame can still reach the place step, or the plane poll path tries ADS-B for a frame with no place and shows the "no location" screen. A deploy in the middle of a rotation changes the hash, and every frame redraws at once (20–25 s of panel each, battery cost).

**Why it happens:**
`device_config.json` readers are "best-effort, never raise, degrade to default" (`stub-server/byos_sleep.py`). That is right for robustness, but a new field's default *is* its migration. The wizard state (`wizard.json`) and the profile are separate stores.

**How to avoid:**
- Missing profile = **Plane**, missing mode = **plane**, in every reader (server, device server, companion, fleet CLI). One normaliser like `normalise_display_enabled()`, with a test that today's `device_config.json` fixtures render byte-identical plane panels.
- The profile is admin-only and set in the Console at preparation. The companion's settings endpoints must refuse mode changes on Photo/Plane profiles server-side, not only hide the control.
- Wizard: add the "Planes or photos?" step only for Both frames whose wizard has not finished. A finished wizard is never re-opened by a deploy.
- Photo selection is deterministic by time slot (Pitfall 5), and photo render outputs are content-addressed. A redeploy that does not change the pixels does not change the hash, so frames skip the redraw.
- Roll out to the owner's own frame first with the profile set by the admin. Testers' frames stay Plane until set deliberately.

**Warning signs:**
After a deploy, a burst of `blit ok` across the fleet in one wake window. A tester's plane frame showing photo or invitation screens. Wizard progress reset.

**Phase to address:** P-Profile (normaliser, migration test, server-side refusal), P-UI (wizard step).

---

### Pitfall 12: Storage and backup growth no one budgeted

**What goes wrong:**
Each photo is stored once, then again per orientation, per crop edit and as preview sizes. Plus `img/` keeps 8 packed panels per frame (960 000 bytes each on the 13.3" EE02, less on the 7.3" EE04). Quota checks count only the stored copies. If photos *are* backed up, 14 nightly archives × (frames × 50 photos × ~0.5–1 MB) take over the VPS-1 disk, and the Mac pull runs for hours.

**Why it happens:**
"50 photos × 1 MB = 50 MB per frame" counts only the source copies.

**How to avoid:**
- Store one reduced source per photo (at most panel long edge × 1.25, WebP/JPEG q≈85; target ≤ 400 KB). Make renders a cache that can be rebuilt, outside backups, with an LRU limit per frame.
- Enforce a **server-wide** ceiling as well as the per-frame quota of 50. When free disk falls below a threshold, refuse uploads with a calm bilingual message and alert the admin through the existing Console health. Monitor disk use in the nightly maintenance unit.
- Keep the photo directory out of backups (Pitfall 1) so archive size stays as it is. Assert it with a test on the backup script's allow-list.

**Warning signs:**
`df` on the VPS creeping up. Photo directory size per frame above 50 × the target size. The backup archive size jumping after the release.

**Phase to address:** P-Privacy.

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Reuse `publish_canvas()` for photos | One code path | Photos in `gallery/`, admin-visible, backed up | Never. Use a photo publish that writes `panel.bin` only |
| Reuse `OWNER_DEVICE` for photo routes | No new access class | Admin sees every photo | Never |
| Tune `dither.py` / `PALETTE_RGB` for photos | Better photos fast | Plane screens change in production; goldens regenerated | Never. Photo-local palette and curves |
| Advance the photo on each wake | Simple | Drift, double advance on retries, unneeded redraws | Never. Pick by wall-clock slot |
| Raise `WAKE_INTERVAL_MAX_S` to 86400 globally | One constant | Plane frames can be set to sleep a day; health views wrong | Never. Separate photo cadence |
| Browser-side 6-colour preview | No server round-trip | Preview ≠ glass | Only as a "rough" preview with the server render on save |
| Accept HEIC via `pillow-heif` in-process | iPhone uploads work | Native codec CVEs on a public upload path | Only isolated in a limited subprocess |
| Back up photos "for safety" | Restorable | Admin holds the photos; deletion not real for 14 days to 12 months | Only with per-user encryption the admin cannot decrypt (not planned) |
| Commit a real test photo "just for this test" | Realistic fixture | Public forever once pushed | Never while public; even after private, only CC0 |

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| `companion/access.py` route table | New photo routes inherit admin reach | New owner/co-manager-only class; admin → 404; access-matrix rows |
| `server/poll_cycle.py` / `fleet_cycle.py` | Photo frames pass through detection and the ADS-B budget | Branch on mode first; photo frames never spend ADS-B requests |
| `stub-server/byos_sleep.py` composition | Photo sleep composed after quiet hours, goes above 86400 | Compute the photo base, run the existing composition, clamp last, test the bound |
| `server/result_band.py` | Band drawn in panel orientation over a rotated photo | Orientation-aware band, or no band in photo mode (explicit decision) |
| `deploy/backup/skypane_backup.py` | New photo dir triggers the drift line, or gets added to the allow-list "to silence it" | Add to `KNOWN_EXCLUDED` with the privacy reason |
| `server/account_deletion.py` | Photos not covered | Call `delete_all_photos()` for owned frames; test walks the tree |
| `deploy/activate.sh` release swap | Artist collection inside the release dir is lost or shipped | Keep it under the state root, deployed separately |
| `companion/frame_attention.py`, Diagnostics counts | Expect a wake every ≤ 1 h | Use the announced next wake; tests with 6 h / 24 h photo frames |
| Hardware profiles (`server/hardware.py`: EE02 1200×1600 owner, EE04 800×480 testers) | Crop, window and skin-tone review done on the owner's 13.3" only, while testers have the 7.3" | Fractions + per-profile window mapping; tests on both profiles |
| `/frame-data` and `COMPLIANCE.md` | Written after the code | Write the photo rows in P-Privacy; `test_frame_data_page.py`-style binding to constants |
| Tester-feedback snapshot | Snapshot might later include "current picture" | Keep pixels out of feedback; add a test |
| CI artifacts (Playwright) | Screenshots/traces of photo pages public | No artifacts, or synthetic images only, for photo tests |

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Re-dithering the photo every 30 s poll | CPU spikes, poll timer overruns | Render once per (photo, crop, orientation, profile, palette version); cache by hash; the poll only picks | With ~10 photo frames on VPS-1 |
| Decoding full-size uploads in the companion process | Companion RSS spikes, other users stall | Bounded decode in a subprocess, `draft()`, a concurrency of 1 | A single 48 Mpx upload |
| Rotation boundaries aligned for every frame at 00:00 | All frames wake and download in the same seconds | Fine at tester scale; add a per-frame offset if the fleet grows | Tens of frames |
| Large preview images sent to phones | Slow companion on mobile data | Server-side preview at screen size, WebP | Every phone user |
| Redraw on every deploy | Fleet-wide 20–25 s refreshes, battery cost | Deterministic, content-addressed renders | Any deploy that changes render bytes |

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Trusting `Content-Type` / extension / filename | Polyglot or script stored and served | Content sniffing restricted to an allow-list, re-encode, server names, `nosniff` |
| No pixel cap before decode | Decompression bomb takes down every service on the VPS | Size check from the header, `MAX_IMAGE_PIXELS`, rlimit subprocess |
| Keeping EXIF/XMP/thumbnail | Home GPS location and uncropped original leak to co-managers and to any later admin view | Rebuild the image from pixels, save without metadata, test with a GPS fixture |
| Sequential or guessable photo ids | IDOR across frames | Random ids; access check on frame ownership on every request |
| Quota enforced in the UI only | Disk exhaustion by a script | Server-side count under a lock, per-user rate limit |
| Photo paths in logs | Admin learns the content through file names or captions | Log only ids and sizes; no captions or original names stored |
| CSRF on upload/delete | A third-party page deletes or swaps photos | Same CSRF token gate the companion already uses on POSTs (the multipart reader already reads the token first) |
| Admin "support" shortcut (impersonation, debug view) added later | Breaks the never-see promise | Write the rule into `COMPLIANCE.md` and the access tests so a future change fails CI |

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Upload accepted, frame unchanged for up to 24 h | "It doesn't work" | Say when the frame will next update; shorter cadence while the frame is empty |
| Preview not matching the wall | Disappointment, distrust | Server render with the measured palette; a line saying "e-paper look" |
| Upload fails on iPhone with a technical error | Testers give up | Client-side JPEG conversion; bilingual, helpful refusal |
| Crop control that ignores the mat | Faces cut off at the edge | Show the visible window outline in the crop UI |
| Quota reached with no hint which photo to remove | Frustration | Show count "37/50", sort by date, allow multi-delete |
| Mode switch on a Both frame without explaining the wait | Confusion | Same "next update at" line |
| Invitation QR pointing to a page needing a sign-in the scanner's phone lacks | Dead end | QR → sign-in that returns to the upload page of that frame; French text first for these testers |
| Artist credit not visible anywhere | Disrespect to the artist, agreement breach | Credit in the photo details and the collection page |

## "Looks Done But Isn't" Checklist

- [ ] **Upload:** Often missing the pixel cap and metadata strip. Verify with a bomb fixture (small file, huge pixel count) and a GPS + thumbnail + orientation-6 fixture.
- [ ] **Upload:** Often only tested with desktop JPEG. Verify on a real iPhone (HEIC, P3) and an Android phone.
- [ ] **Privacy:** Often missing the admin negative test. Verify that an admin session gets 404 on every photo, preview and gallery URL of a frame it does not own.
- [ ] **Privacy:** Often missing the gallery and backup check. Verify that a photo cycle adds nothing to `gallery/` and a backup archive lists no photo path.
- [ ] **Delete:** Often leaves derived files. Verify by walking the state root by content hash after photo delete, source change, frame retire and account delete.
- [ ] **Rendering:** Often changes plane output. Verify that `server/fixtures/golden/` is untouched and the golden suites pass unchanged.
- [ ] **Rendering:** Often not checked on glass for skin tones. Verify by owner review of the skin-tone set on the real frame.
- [ ] **Orientation:** Often forgets overlays. Verify the battery icon, result band and QR in each orientation on both profiles.
- [ ] **Wake:** Often goes above 86400 after composition. Verify with a property test over quiet hours × critical battery × display-off × rotation.
- [ ] **Wake:** Often breaks admin health. Verify that a daily photo frame is not flagged "missed check-ins" when healthy.
- [ ] **Profile:** Often has the wrong default for frames already deployed. Verify that existing `device_config.json` fixtures still render byte-identical plane panels.
- [ ] **Artist:** Often missing withdrawal. Verify that withdrawing one image removes it from frames within one rotation and from disk immediately.
- [ ] **Docs:** Often missing photo storage and retention in `/frame-data` (EN/FR) and `COMPLIANCE.md`. Verify page tests bound to the constants.
- [ ] **Repository:** Often missing the image-file guard. Verify that CI fails on an unlisted image file, and that the SEED-023 inventory is re-run before the switch.

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Photos in `gallery/` and backups | HIGH | Purge gallery files from photo frames; rebuild or delete the 14 server archives; ask the owner to purge Mac copies; disclose in `COMPLIANCE.md` |
| Tester or artist image pushed to the public repository | HIGH | Remove and rewrite history (`git filter-repo`), force-push, ask GitHub support to purge cached views and PR refs, check forks; tell the person affected; artifact deletion in Actions |
| Plane rendering changed in production | MEDIUM | Revert the merge, redeploy via `workflow_dispatch`; frames redraw once at their next wake |
| `sleep_s` > 86400 shipped | LOW | Server fix and redeploy; frames recover at their next backoff wake (minutes) |
| Bad default profile shipped | MEDIUM | Fix the normaliser, redeploy; frames correct within one wake interval (but a frame put on a 24 h sleep stays wrong up to a day) |
| Decompression bomb outage | LOW–MEDIUM | systemd restarts the services; add the cap; check the poll timer resumed |
| Artist withdrawal not complete | MEDIUM | Run the withdrawal operation; confirm frames moved; confirm with the artist in writing |

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1 Leak to admin and backups | P-Privacy (route class from P-Pipeline) | Admin-404 matrix rows; no gallery files; backup listing test |
| 2 Upload hardening | P-Pipeline, P-Privacy | Bomb + polyglot + EXIF fixtures; RSS limit test |
| 3 HEIC | P-UI, P-Pipeline | Real iPhone UAT; bilingual refusal test |
| 4 Plane rendering intact | P-Pipeline (and every later phase) | Golden suites unchanged; CI guard on `fixtures/golden` |
| 5 Wake cadence | P-Profile (after battery phases close) | Firmware host test at 86400/86401; server property test; health views with daily frames |
| 6 Skin tones and colour | P-Pipeline, before P-UI preview | ICC fixture; on-glass skin-tone review signed off by the owner |
| 7 Orientation and window | P-Orient | Golden hashes per profile × orientation; on-glass with the mat |
| 8 Real deletion | P-Privacy, P-Profile | State-root walk after each deletion path |
| 9 Public repository leaks | P-Pipeline (guard), P-Artist, P-Private | Image-file guard in CI; no photo-test artifacts; SEED-023 re-scan |
| 10 Artist agreement | P-Artist (entry gate: signed agreement) | Manifest with agreement ref; withdrawal test; artist on-glass approval |
| 11 Frames in the field | P-Profile, P-UI | Byte-identical plane renders for existing configs; server-side refusal tests; wizard not re-opened |
| 12 Storage growth | P-Privacy | Quota and server-wide ceiling tests; backup size unchanged after release |

## Sources

- Code read this session: `server/poll_cycle.py` (`publish_canvas`, gallery archive), `companion/access.py` and `companion/routes.py` (admin reaches any device, `/gallery/` behind `OWNER_DEVICE`), `deploy/backup/skypane_backup.py` (allow-list, `DEVICE_INCLUDE_DIRS = ("gallery",)`, `KNOWN_EXCLUDED`), `server/device_policy.py` (`WAKE_INTERVAL_MAX_S = 3600`), `firmware/main/validate.h` (`FP_SLEEP_S_MAX 86400`), `firmware/main/sleep_decision.c`, `stub-server/byos_sleep.py` (composition order), `stub-server/byos_server.py` (`IMG_KEEP = 8`), `server/result_band.py` (serve-time band), `server/plane/dither.py`, `companion/upload_form.py` (`MAX_UPLOAD_BYTES` 4 MiB), `companion/illustration_normalize.py` (no `MAX_IMAGE_PIXELS`), `server/requirements.txt` (pillow 13.0.0), `COMPLIANCE.md` (retention and backup tables, who sees what).
- Project documents: `.planning/PROJECT.md` (v1.4 scope), `.planning/notes/photo-mode-concept.md` (risks, trials), `.planning/seeds/SEED-023-private-repository-switch.md`, `.planning/workstreams/v1-4/STATE.md`, `ARCHITECTURE.md`.
- Pillow behaviour (decompression bomb limits, `formats=` in `Image.open`, `ImageOps.exif_transpose`, `ImageCms`, `draft()`, no native HEIC): Pillow documentation, from training knowledge, MEDIUM confidence. Confirm against the Pillow 13 docs during P-Pipeline.
- iOS Safari HEIC→JPEG conversion on file inputs: long-standing platform behaviour, MEDIUM confidence. Must be checked on a real device.
- ESP32-S3 RTC slow-clock drift in deep sleep: Espressif documentation on RTC clock sources, from training knowledge, MEDIUM confidence. Measure on a real frame over a day.
- French author's rights (moral rights inalienable, L121-1; scope requirements of licences, L131-3, Code de la propriété intellectuelle) and GDPR (photos of identifiable people are personal data; the household exemption covers the user, not the service): MEDIUM confidence, not a lawyer's reading. Record the owner's reading in `COMPLIANCE.md` like the earlier sections.

---
*Pitfalls research for: SkyPane v1.4 Photo (user photos, artist collection, 6-colour e-paper rendering, rotation, orientation, frame profiles)*
*Researched: 2026-12-18*
