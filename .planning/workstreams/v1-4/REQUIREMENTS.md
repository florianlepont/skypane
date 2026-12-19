# Requirements: SkyPane

**Defined:** 2026-12-18
**Milestone:** v1.4 Photo
**Core Value:** Glancing at the frame tells you, in real time, which plane is taking off or landing right now — while also being a satisfying ambient piece on the wall.

Runs in a workstream (`v1-4`) beside the last phases of v1.3 (84, 85). Phase numbering continues after Phase 86, starting at Phase 87. Research: `.planning/workstreams/v1-4/research/SUMMARY.md`. Scope approved by the owner on 2026-12-18 (see `.planning/PROJECT.md`, "Next Milestone: v1.4 Photo"). Sources: SEED-013 (items 1, 2, 3, 5), SEED-023, `.planning/notes/photo-mode-concept.md`.

## v1.4 Requirements

### Frame profile and mode

- [ ] **PROF-01**: An administrator sets a frame's profile (Photo, Plane, or Both) in the Console when preparing a frame, and can change it later from the frame's Console page; the change is audited.
- [ ] **PROF-02**: A Photo frame always shows photos and a Plane frame always shows planes; their owner and co-managers see no mode switch.
- [ ] **PROF-03**: The owner or a co-manager of a Both frame switches it between planes and photos in the frame's settings, and the frame shows the new mode at its next check-in.
- [ ] **PROF-04**: Existing frames become Plane frames with no visible change, and the Both profile is labelled in the Console as reserved for early testers.

### Own photos

- [ ] **PHOTO-01**: The owner or a co-manager uploads photos to a frame from the companion on a phone or a computer (JPEG, PNG, WebP; iPhone photos arrive as JPEG or are refused with a clear message in English and French).
- [ ] **PHOTO-02**: A frame holds at most 50 photos; the 51st upload is refused with a clear message.
- [x] **PHOTO-03**: Each upload is oriented from its EXIF data, reduced to the panel's size and recompressed; the original file and every metadata field (GPS included) are never stored.
- [ ] **PHOTO-04**: The owner or a co-manager sees the frame's photos as a list and deletes any of them.
- [ ] **PHOTO-05**: Uploads are hardened: size and pixel caps, strict image validation, no trusted file name, rate limit.

### Rendering and fit

- [x] **FIT-01**: A photo fills the frame's calibrated visible window by default, on both panel sizes.
- [ ] **FIT-02**: The owner or a co-manager moves and adjusts the crop of each photo, and sees a 6-colour preview made by the same render the frame receives before saving.
- [x] **FIT-03**: Photos get a pre-processing step (contrast and saturation) before 6-colour dithering, chosen after a trial that includes skin tones on a real panel.
- [x] **FIT-04**: Photo rendering is a separate path: plane rendering and its golden fixtures stay byte-identical.

### Orientation

- [ ] **ORI-01**: The owner or a co-manager sets a frame's orientation (portrait, landscape, upside down) for photo mode, and photos and the crop follow it without a firmware change.
- [ ] **ORI-02**: The plane screen and the screens the firmware draws keep their native orientation.

### Rotation

- [ ] **ROT-01**: The owner or a co-manager sets the rotation of a photo frame: every hour, 6 h, 12 h or daily (daily by default).
- [ ] **ROT-02**: The order is random without repeats until every photo was shown, or upload order.
- [ ] **ROT-03**: A photo frame wakes at the rotation pace (server-set sleep, within the firmware's 24 h limit), while quiet hours, display off, low battery and the fast check-in window after a visit or an action still apply.
- [ ] **ROT-04**: Admin health views do not report a photo frame that sleeps until its next rotation as missing.

### Empty state

- [ ] **EMPTY-01**: A frame set to "my photos" with no photo shows an invitation screen ("Ajoutez vos photos" with a QR code to the upload page) in the frame-screens style, on both panel sizes.

### Artist collection

- [ ] **ART-01**: Per frame, the owner or a co-manager chooses the photo source: "my photos" or the Atelier Jacqueline Suzanne collection, never both at once.
- [ ] **ART-02**: The collection's images are stored on the server only and never committed to the repository; each image is recorded with its credit and the written agreement.
- [ ] **ART-03**: The artist is credited where the collection is chosen in the companion.
- [ ] **ART-04**: An administrator can withdraw one image or the whole collection; frames that showed it move to the next image or to the invitation screen.

### Privacy

- [ ] **PRIV-01**: Only the frame's owner and co-managers can see its photos; an administrator gets no view, no Console page, no gallery copy and no log line that shows a photo.
- [ ] **PRIV-02**: Deleting a photo removes its stored copy and its renders from the server.
- [ ] **PRIV-03**: Deleting an account, reassigning, retiring or resetting a frame removes its photos.
- [ ] **PRIV-04**: Photos are never included in the nightly backup (owner decision of 2026-12-18); a lost server means users upload again.
- [ ] **PRIV-05**: `/frame-data` and `COMPLIANCE.md` describe photo storage, who sees photos, deletion and the absence of backup, in English and French.

### Getting-started wizard

- [ ] **WIZ-01**: For a Both frame the wizard asks "Planes or photos?"; choosing photos skips the place step and leads to uploading photos or choosing the artist collection.
- [ ] **WIZ-02**: For a Photo frame the wizard goes straight to the photo path; for a Plane frame it is unchanged.

### Private repository (SEED-023, last step)

- [ ] **PRV-01** (moved from v1.2): The repository is private, and the production deploy and the firmware signing stay under the owner's explicit control on the owner's GitHub plan, proven before the visibility changes.
- [ ] **PRV-03** (moved from v1.2): What was public is inventoried again since Phase 70 and anything sensitive is rotated, removed or recorded with the owner's decision; everything the owner and the sessions rely on keeps working after the switch.

## Future Requirements

- **MSG-01**: The companion sends a short message shown with the photos (later milestone).
- **COLL-PD**: Public-domain / CC0 collections with a licence tracking file.
- **ECO-01**: A user-chosen power-saving mode (SEED-016), with field telemetry (v1.5).
- **ORI-PLANE**: Orientation for the plane screen.
- **HEIC-01**: Server-side HEIC decoding (pillow-heif) if desktop `.heic` uploads matter.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Mixing own photos and the collection on one frame | Owner decision 2026-12-18: one source per frame |
| Admin view of user photos | Core privacy rule: the admin never sees photos |
| Backing up photos | Backup lands on the admin's Mac; owner decision 2026-12-18 |
| Cloud album sync (Google Photos, iCloud) | Out of the concept since 2026-11-10 |
| Smart (ML) crop | Manual crop only; no new dependency |
| Selling the Both profile | Reserved for early testers |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| PROF-01 | Phase 88 | Pending |
| PROF-02 | Phase 88 | Pending |
| PROF-03 | Phase 91 | Pending |
| PROF-04 | Phase 88 | Pending |
| PHOTO-01 | Phase 91 | Pending |
| PHOTO-02 | Phase 89 | Pending |
| PHOTO-03 | Phase 87 | Complete |
| PHOTO-04 | Phase 91 | Pending |
| PHOTO-05 | Phase 89 | Pending |
| FIT-01 | Phase 87 | Complete |
| FIT-02 | Phase 91 | Pending |
| FIT-03 | Phase 87 | Complete |
| FIT-04 | Phase 87 | Complete |
| ORI-01 | Phase 91 | Pending |
| ORI-02 | Phase 90 | Pending |
| ROT-01 | Phase 91 | Pending |
| ROT-02 | Phase 90 | Pending |
| ROT-03 | Phase 90 | Pending |
| ROT-04 | Phase 90 | Pending |
| EMPTY-01 | Phase 90 | Pending |
| ART-01 | Phase 92 | Pending |
| ART-02 | Phase 92 | Pending |
| ART-03 | Phase 92 | Pending |
| ART-04 | Phase 92 | Pending |
| PRIV-01 | Phase 89 | Pending |
| PRIV-02 | Phase 89 | Pending |
| PRIV-03 | Phase 89 | Pending |
| PRIV-04 | Phase 89 | Pending |
| PRIV-05 | Phase 89 | Pending |
| WIZ-01 | Phase 93 | Pending |
| WIZ-02 | Phase 93 | Pending |
| PRV-01 | Phase 94 | Pending |
| PRV-03 | Phase 94 | Pending |

**Coverage:**
- v1.4 requirements: 33 total
- Mapped to phases: 33
- Unmapped: 0

---
*Requirements defined: 2026-12-18*
*Last updated: 2026-12-18 after the roadmap (Phases 87–94)*
