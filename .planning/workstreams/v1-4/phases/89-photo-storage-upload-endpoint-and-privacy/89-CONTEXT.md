# Phase 89: Photo Storage, Upload Endpoint and Privacy - Context

**Gathered:** 2026-12-19
**Status:** Ready for planning (plan and execute wait for the Phase 88 merge: the store and the routes need the frame profile)

<domain>
## Phase Boundary

Photos live in each frame's own storage (`devices/<id>/photos/`) within a hardened
50-photo quota. An upload endpoint accepts a photo from the frame's owner or a
co-manager, runs it through the Phase 87 ingest, and stores only the reduced copy.
Only the frame's owner and co-managers can reach photo bytes; every deletion path
really removes them; they never enter a backup or an access log; `/frame-data` and
`COMPLIANCE.md` say so in English and French.

Requirements: PHOTO-02, PHOTO-05, PRIV-01, PRIV-02, PRIV-03, PRIV-04, PRIV-05.

Not in this phase: the upload, list, crop and preview pages (Phase 91), the
rotation, the invitation screen and the poll-cycle photo branch (Phase 90), the
artist collection (Phase 92), the wizard photo path (Phase 93).

</domain>

<decisions>
## Implementation Decisions

### Carried forward (already decided, not re-asked)
- **D-00a:** 50 photos per frame, server-side quota (v1.4 scoping, 18 Dec).
- **D-00b:** The original upload is never written to disk; only the Phase 87 ingest output (JPEG, long side 1600 px, no metadata) is stored. The 60 Mpx pixel cap in `server/photo/ingest.py` (`PHOTO_MAX_PIXELS`) stays.
- **D-00c:** Photos are never backed up (owner decision 18 Dec); a lost server means users upload again.
- **D-00d:** A profile change (Photo to Plane and back) keeps the photos, hidden (Phase 88, Q4).
- **D-00e:** Photo source per frame is either "my photos" or the artist collection, never mixed (v1.4 scoping).

### Upload limits
- **D-01:** Maximum size of one uploaded photo file: **20 MB** (decimal, 20 000 000 bytes is fine; the planner picks the exact constant). Larger files are refused with a clear English/French message. This is a photo-route cap, separate from the 4 MiB `MAX_UPLOAD_BYTES` of `companion/upload_form.py`, which stays as it is for the existing upload paths.
- **D-02:** Server-wide disk floor: new photo uploads are refused while the state root's filesystem has **less than 5 GB free** (checked before the ingest writes anything). Message to the person: the server cannot take more photos right now, try again later (EN/FR). Deletions keep working.
- **D-03:** Rate limit: **150 photos per hour per person** (counted per signed-in user, across all frames they manage). Beyond it, the upload is refused with a clear EN/FR message saying when they can try again.

### Quota behaviour
- **D-04:** A batch that goes over the quota is **partly accepted**: photos are taken in the order sent until the frame holds 50; the rest are refused **by file name** with the "50 photos au maximum / 50 photos maximum" message. (The client's file name may be echoed back in the response for this message only; it is never stored or used as a path.)

### Deletion paths
- **D-05:** Retiring a frame, reassigning it to another owner, removing it from an account (owner removes frame, account deletion) and a Console Reset purge its photos **immediately**, with no grace period. A reassignment never lets the new owner see the old owner's photos. Use the existing `move_aside` / `discard_aside` pattern (`server/fleet_ops.py`) so the purge follows the database commit.
- **D-06:** Deleting one photo removes its stored copy and every render made from it (including `/img/<sha>.bin` copies and `panel.bin` if it shows that photo, per PRIV-02).

### Co-managers
- **D-07:** When a co-manager is removed from a frame or deletes their account, **the photos they uploaded stay on the frame**: photos belong to the frame, and the owner can delete them. `/frame-data` states this rule (EN/FR). The stored `added_by` (if kept) must not become a dangling personal reference after account deletion (planner decides: clear it or keep an opaque id).

### Administrator visibility
- **D-08:** The administrator sees **only the photo count** of a frame in the Console (for example "12 / 50 photos"): no image, no thumbnail, no file name, no photo id. Everything else stays as the roadmap says: no photo route answers an administrator who is not the frame's owner or co-manager (404, not 403), no gallery copy, no log line. An administrator who owns or co-manages a frame sees its photos like any member.
- **D-09:** The count is the only new admin-visible field. It does not go into exports (`/api/export/*`, health CSV, feedback snapshot) unless the planner finds a support reason; default is Console only.

### Claude's Discretion
- Exact message wording (EN/FR) for each refusal, following the companion's existing tone.
- Whether a batch is sent as one multipart request or one request per photo (the 20 MB cap is per file; pick a request cap that keeps memory safe on VPS-1).
- How the rate-limit counter is stored (in-memory vs `fleet.db` meta vs a small JSON), as long as it survives the threaded server correctly.
- The Caddy `/img/` digest filter in `deploy/Caddyfile` (roadmap open decision): add it as research recommends.
- Whether the Console count needs a mockup: the project rule is mockups as images before any UI code, so if the count adds a visible element to a Console page, show Florian a mockup image first (a `/gsd-ui-phase 89` pass or a small image in the plan).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope and requirements
- `.planning/workstreams/v1-4/ROADMAP.md` — Phase 89 goal, success criteria, must-not-break list.
- `.planning/workstreams/v1-4/REQUIREMENTS.md` — PHOTO-02, PHOTO-05, PRIV-01..05.
- `.planning/workstreams/v1-4/research/SUMMARY.md`, `ARCHITECTURE.md` (Pattern 5 member-only access, admin-visible stores table, deletion-paths table), `PITFALLS.md` (Pitfalls 1 and 2) — store layout, `MEMBER_DEVICE`, purge hooks, backup exclusion, Caddy filter.

### Prior phases
- `.planning/workstreams/v1-4/phases/87-photo-rendering-pipeline/87-CONTEXT.md` and `87-VERIFICATION.md` — the ingest this phase calls.
- Phase 88 CONTEXT (branch of PR 1179, `.planning/workstreams/v1-4/phases/88-*/88-CONTEXT.md` once merged) — frame profile meta `frame_profile:<mac>`, profile change keeps settings.

### Existing behaviour to keep
- `ARCHITECTURE.md` (repo root) — persistent-state map, backup coverage, deploy path.
- `COMPLIANCE.md` — current data-protection record to extend.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `server/photo/ingest.py`: strict decode, 60 Mpx cap, upright, sRGB, 1600 px JPEG without metadata (Phase 87).
- `server/fleet_ops.py` `move_aside()` / `discard_aside()`: purge after COMMIT; already used by `server/account_deletion.py` (`_retire_and_empty`).
- `server/feedback.py` `RateLimited` and its per-person daily limit: an existing rate-limit pattern to mirror.
- `server/history_maintenance.py`: already reads `shutil.disk_usage(state_dir).free`.
- `companion/upload_form.py`: strict multipart reader (cap 4 MiB today, to be parameterised for photos).
- `atomic_io.exclusive_lock` for `photos.lock`.

### Established Patterns
- Access kinds in `companion/route_types.py` (`OWNER_DEVICE`, `ADMIN_DEVICE`); `companion/access.py` lets an admin reach any frame, so photo routes need a new member-only kind with no admin bypass, and `companion/test_access_matrix.py` rows.
- Backup allow-list in `deploy/backup/skypane_backup.py` (`DEVICE_INCLUDE_DIRS`, `KNOWN_EXCLUDED` drift check): add `photos` to `KNOWN_EXCLUDED`.
- Caddy access-log `format filter` with `request>uri regexp` in `deploy/Caddyfile`.
- Tests assert behaviour (served HTML/JSON, files on disk), never source text.

### Integration Points
- `server/fleet_ops.py`: `retire_frame`, `reassign_frame`, `_detach_registered` (Reset), `reactivate_frame`.
- `server/account_deletion.py`: owner account deletion.
- `server/fleet_db.py` `remove_co_manager`: photos stay (D-07), only membership goes.
- `companion/frame_data.py`, `companion/pages/frame_data_page.py`, `companion/i18n_fr/`: privacy text.
- Console frame page: the photo count (D-08).

</code_context>

<specifics>
## Specific Ideas

- The refusal at the 51st photo names the files that did not fit, so a phone user knows which ones to drop.
- "Never sees" is a product rule, not cryptography: the admin runs the VPS. Say it honestly in `COMPLIANCE.md` and `/frame-data`.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 89-photo-storage-upload-endpoint-and-privacy*
*Context gathered: 2026-12-19*
