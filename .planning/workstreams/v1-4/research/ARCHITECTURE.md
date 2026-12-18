# Architecture Research

**Domain:** Photo mode for an existing e-ink fleet platform (SkyPane v1.4 "Photo"): per-frame profile and mode, private photo storage, a separate photo render path, server-driven rotation and sleep, artist collection, wizard step, deletion and backup hooks.
**Researched:** 2026-12-18
**Confidence:** HIGH for integration points (each one checked in the code named below); MEDIUM for the timing figures (RTC drift over a 24 h deep sleep, render time) and the UX defaults, which still need a real frame.

## Answer in brief

- **Orientation needs no firmware change for any screen the server draws.** The firmware has no notion of rotation. It checks the SHA-256 and length of a packed buffer and blits it as it is (`firmware/main/api_client.c` `fp_api_download`, `firmware/main/state_machine.c`). `server/panel_format.py` `pack_panel()` packs any even-width P-mode canvas. A photo composed at the swapped size and turned with `Image.transpose()` (lossless on a P-mode canvas, so the palette is kept) before `pack_panel()` therefore reaches the glass correctly. The limit: the screens the firmware draws itself (`setup_screen.c`, `welcome_screen.c`, `updating_screen.c`, `hold_screen.c`, `fault_screen.c`) stay in the panel's native orientation, so a frame hung sideways shows them sideways. They are rare (Wi-Fi setup, OTA, faults), so accept and document this for v1.4. If it matters later, a firmware capability can read an `orientation` field in the display answer's `panel` object, the way the language and window are sent today.
- **The sleep length is server-driven and fits inside the firmware bound.** `firmware/main/validate.h` sets `FP_SLEEP_S_MAX = 86400`, and `fp_sleep_s_parse()` treats a larger value as an invalid answer, which counts as a failed wake and starts the back-off. A daily rotation (86,400 s) is exactly the ceiling, so the server must clamp to 86,400 and never add grace on top of it. The device server's `WAKE_INTERVAL_MAX_S = 3600` (`server/device_policy.py`) caps only the saved `wake_interval_s` setting. Photo mode needs its own sleep source, not a larger wake interval.
- **Photo mode is a new branch of the existing poll cycle, beside the hold, calibration and no-location branches.** It is not a second process. The poll loop, the per-frame `poll.lock`, `panel.bin`, the content-addressed `/img/` copies and the device's hash-skip are reused unchanged, so a photo that has not changed costs one cheap wake and no redraw.
- **The privacy rule needs a new companion access kind.** Today `companion/access.py` `authorized_device_id()` lets an administrator reach every frame before ownership is even checked, and every frame page uses `OWNER_DEVICE`. The photo routes need a member-only kind (owner or co-manager; the admin role grants nothing). The photo path must also stay out of every existing admin-visible store: the gallery, `frame_previews/`, the backup archive pulled to the developer's Mac, and the Caddy access log.

## Standard Architecture

### System Overview (new parts marked ★, modified parts marked ✎)

```
┌──────────────────────────── companion/app.py (Auth0, default-deny) ─────────────────────────────┐
│ ★ Photos pages (list, upload, crop, preview, delete)   ✎ Frame settings (mode, rotation,      │
│   access MEMBER_DEVICE: owner + co-managers only          orientation, source)                  │
│ ★ Wizard "Planes or photos?" step   ✎ wizard/steps.py   ✎ layout.py nav (hide plane tabs)      │
│ ✎ Console Prepare (profile choice)  ✎ Console frame page (admin changes the profile)           │
└───────────────┬───────────────────────────────┬──────────────────────────────┬─────────────────┘
                │ writes                         │ writes                        │ writes
                ▼                                ▼                               ▼
   devices/<id>/photos/ ★                devices/<id>/device_config.json ✎    fleet.db meta ★
   (index.json + <photo_id>.jpg,         (display_mode, photo_source,         frame_profile:<mac>
    mode 0600, never backed up)           rotation_s, rotation_order,          (photo|plane|both)
                                          orientation)
   <state-root>/collections/<slug>/ ★  ← owner-run CLI on the VPS (never in git)
                │                                │                               │
                └────────────── read by ─────────┴───────────────────────────────┘
                                                 ▼
┌────────────────── server/poll_loop.py → polling/fleet_cycle.py ✎ → poll_cycle.run_once ✎ ──────────┐
│  plan_zones ✎: photo-mode frames join no zone (no ADS-B request, resolver never called)           │
│  run_once ✎: battery_empty hold → calibration → ★ photo branch → (plane path unchanged)           │
│     ★ server/photo/cycle.py: schedule slot → pick photo → ★ server/photo/render.py                │
│        (fit to calibrated window, pre-process, dither, rotate, place, pack) → write_panel_atomic   │
│        (no gallery, no runway event) → photo_state.json ★                                          │
└───────────────────────────────────────────────┬───────────────────────────────────────────────────┘
                                                │ panel.bin (unchanged contract)
                                                ▼
┌────────────── stub-server/byos_server.py ✎ + byos_sleep.py ✎ ──────────────┐
│ _composed_sleep_s ✎: photo mode → seconds to next rotation boundary + grace, │
│   clamped [60, 86400]; then the existing calibration / display-off / fast /  │
│   battery-empty / quiet-hours steps                                          │
│ _result_band, _wizard_screen: unchanged (native orientation; see pitfalls)   │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       ▼  unchanged firmware: hash-skip, blit, deep sleep ≤ 86400 s
```

### Component Responsibilities

| Component | Status | Responsibility |
|-----------|--------|----------------|
| `server/frame_profile.py` | NEW | The frame profile (`photo`, `plane`, `both`), stored in `fleet.db` `meta` as `frame_profile:<mac>`. Read, write, a fleet-wide read in one query, and the effective mode (profile + `display_mode`). Stdlib + `fleet_db` only, so the device server can import it. |
| `server/photo/__init__.py` | NEW package | Kept apart from `server/plane/` so the plane renderers and `server/fixtures/golden` cannot be touched by accident. |
| `server/photo/ingest.py` | NEW | Turns an untrusted upload into the stored copy: strict decode (format allow-list JPEG/PNG/WebP, `Image.MAX_IMAGE_PIXELS` bound, `verify()` then reopen), `ImageOps.exif_transpose`, drop all metadata (EXIF/GPS/ICC/XMP), convert to sRGB RGB, reduce so the long side is at most 1600 px, re-encode as JPEG q≈85 (about 300–600 KB). The original bytes are never written to disk. |
| `server/photo/store.py` | NEW | The per-frame store `devices/<id>/photos/`: `index.json` (ordered entries: random 128-bit id, `added_at`, `added_by` user id, `fit` crop or bands, focus `[x, y]` in 0..1, `zoom`), the files `<id>.jpg`, the 50-photo quota, atomic add, delete, reorder, and `purge(state_dir)`. It holds the store lock `photos.lock` (`atomic_io.exclusive_lock`). |
| `server/photo/render.py` | NEW | Stored photo + frame profile (with its calibrated window) + orientation + fit → packed panel bytes. Steps: viewer-space target size, crop or bands, auto-contrast and saturation, `dither.dither_to_full_panel_palette`, transpose, `visible_window.place`, `pack_panel`. Pure and deterministic, so the same inputs give the same hash. |
| `server/photo/schedule.py` | NEW | Pure, stdlib only, shared by the poll and the device server (like `device_policy.py`): the rotation choices (3600, 21600, 43200, 86400), wall-clock-aligned slot boundaries in the frame's time zone, `slot_of(now)`, `next_boundary(now)`, and the order (shuffled deck without repeats, or upload order). |
| `server/photo/cycle.py` | NEW | `run_photo_cycle(ctx)`: picks the source (my photos or a collection), decides whether the slot or the render signature changed, renders the photo, the invitation screen or the "collection withdrawn" fallback, writes with `write_panel_atomic` (never `publish_canvas`, which archives to the gallery), saves `photo_state.json`, and records the history heartbeat with no runway event. |
| `server/photo/invite_screen.py` | NEW | The "Ajoutez vos photos" screen with its QR code. It reuses `server/plane/render/giant/continue_screen.py`'s building blocks and the `_framed` pattern of `server/pairing/image.py`, plus `server/vendor/qrcodegen.py`. The QR text is built from `server/companion_origin.py`, never from a request host. |
| `server/photo/collection.py` + `collection_cli.py` | NEW | The server-side collection registry `<state-root>/collections/<slug>/` (`collection.json`: title, credit line, agreement reference, `withdrawn` flag, image ids and credits; images already reduced by `ingest.py`). The CLI does `import`, `list`, `withdraw` (flag, then delete the files) and `restore`, and is run by the owner on the VPS from a directory outside the repository. |
| `server/poll_cycle.py` | MODIFIED | `run_once()` gains a `photo` branch after the battery-empty hold and calibration and before `no_location`. It takes no ADS-B call. `CycleContext` carries the effective mode. |
| `server/polling/fleet_cycle.py` | MODIFIED | `_fleet_rows()` also reads the profiles (one query, like `frame_calibration.fleet_windows`). `FleetDevice` gains `profile`/`mode`. `plan_zones()` puts photo-mode frames in a new `plan.photo` list before the resolver is called, and `run_fleet()` serves them like held frames (no fetch). |
| `server/device_config.py` | MODIFIED | New keys, each left out of the file while at its default (the `update_mode` pattern, so a previous release drops them fail-safe): `display_mode` (only read for a Both frame), `photo_source` (`mine` or `collection:<slug>`), `rotation_s`, `rotation_order`, `orientation` (0, 90, 180, 270). Validation and normalisers sit beside the existing ones. |
| `server/redraw_policy.py` | MODIFIED | Adds `display_mode` and `orientation` to `RENDER_INPUT_KEYS`, so switching a Both frame back to planes repaints at once instead of waiting out a redraw period. |
| `server/wake.py` | MODIFIED | `effective_wake_interval_s()` and `next_wake_status()` become mode-aware: a photo frame's interval is its rotation period. Without this, Health, "Needs attention" and the next-wake line call a daily frame late after three hours (`MISSED_WAKES_WARN × 3600`). |
| `stub-server/byos_sleep.py`, `byos_server.py` | MODIFIED | A `photo_sleep_s()` step stands in for `base_sleep_s()` when the effective mode is photo. The order of the other steps is unchanged (see Pattern 3). `_device_context` resolves the effective mode through `frame_profile` on the read-only `fleet.db` connection it already opens. |
| `companion/access.py`, `route_types.py`, `routes.py` | MODIFIED | New `MEMBER_DEVICE = Access(USER, DEVICE_MEMBER_ARG)`: the owner or a co-manager may pass, and the admin role is no bypass (an admin passes only on a frame they own or co-manage themselves). `test_access_matrix.py` gains its rows. |
| `companion/photos/` (`pages.py`, `upload.py`, `actions.py`, `preview.py`) | NEW | The list (thumbnails served by a `MEMBER_DEVICE` route with `Cache-Control: private, no-store`), the upload (re-uses `upload_form.py`'s strict multipart reader with its own cap), delete, crop/focus/fit, the server-rendered 6-colour preview, reorder. All strings in English and French (`companion/i18n_fr/`). |
| `companion/settings/photo_mode.py` | NEW | Form handlers for mode (Both only), source, rotation, order and orientation. Owner and co-manager, CSRF; the admin through `OWNER_DEVICE` sees mode, rotation and orientation but never photos. |
| `companion/layout.py`, `frame_menu.py`, Home (`pages/home_*.py`) | MODIFIED | A photo-mode frame hides Flights, Airlines, Location and Looks and shows Photos. Home shows no gallery strip; it shows the photo count, the next rotation and battery. |
| `companion/console/prepare.py` + `static/frame-prep/app.js`, `server/fleet_ops.py` | MODIFIED | Step 1 gains a required profile choice. `prepare_commit` writes `frame_profile:<mac>` in its existing `BEGIN IMMEDIATE` transaction with a `frame.profile` audit row. A Reset may change the profile. |
| `companion/console/` frame page (`lifecycle.py` or a new `profile.py`) | MODIFIED/NEW | Admin-only, CSRF, audited change of the profile (ADMIN_DEVICE). Changing Photo→Plane leaves the photos in place, and they stay hidden from the admin. |
| `companion/wizard/steps.py`, `choices.py`, new `pages/wizard_mode_page.py`, `stub-server/byos_wizard.py` | MODIFIED/NEW | `Step` gains an `applies(state)` predicate. "Planes or photos?" applies only to a Both frame. On the photo path `place`, `style` and `colour` do not apply, and a photo step (source, optional first upload) does. The step bar count and `FIRST_CLAIMED_STEP` follow. |
| `server/fleet_ops.py`, `server/account_deletion.py`, `stub-server/fleet_cli.py` | MODIFIED | Purge hooks (see Data Flow 4). |
| `deploy/backup/skypane_backup.py` | MODIFIED | `photos` (per frame) and `collections` (root) are added to `KNOWN_EXCLUDED` with the reason, never to an include list. |
| `deploy/Caddyfile` | MODIFIED | The access-log filter also blanks the digest of `/img/<id>/<sha>.bin` (the device fetches it with no bearer token, so the digest is a capability). |
| `companion/frame_data.py` / `pages/frame_data_page.py`, `COMPLIANCE.md`, `ARCHITECTURE.md` | MODIFIED | The photo storage, the reduction, real deletion, no backup, no admin view, and the artist collection credit and agreement. |

## Recommended Project Structure

```
server/
├── frame_profile.py          # ★ meta frame_profile:<mac> + effective mode (stdlib + fleet_db)
├── photo/                    # ★ everything photo, never imported by server/plane/
│   ├── __init__.py
│   ├── ingest.py             # upload bytes -> reduced, metadata-free JPEG (Pillow)
│   ├── store.py              # devices/<id>/photos/: index.json, files, quota, purge
│   ├── schedule.py           # pure, stdlib only: boundaries, slots, order (shared with byos)
│   ├── render.py             # photo -> packed panel (fit, enhance, dither, rotate, window)
│   ├── invite_screen.py      # "Ajoutez vos photos" + QR, frame-screens style
│   ├── cycle.py              # run_photo_cycle(ctx), photo_state.json
│   ├── collection.py         # <state-root>/collections/<slug>/ reader
│   └── collection_cli.py     # owner-run: import / list / withdraw / restore
├── fixtures/photo/           # ★ synthetic + public-domain test images only (never the artist's)
companion/
├── photos/                   # ★ pages, upload, actions, preview (MEMBER_DEVICE)
├── settings/photo_mode.py    # ★ mode / source / rotation / order / orientation
└── pages/wizard_mode_page.py # ★ "Planes or photos?"
```

### Structure Rationale

- **`server/photo/` is a sibling of `server/plane/`, not a child.** The concept brief makes "plane rendering and its golden fixtures stay untouched" a hard rule. A separate package lets `server/test_import_boundaries.py` (already used for the device server) gain one assertion: `server.photo` never imports `server.plane.render.layout` or the giant compositors, and `server.plane` never imports `server.photo`. `invite_screen.py` may import the shared low-level helpers (`continue_screen`, `visible_window`, `panel_format`, `dither`), which are already shared by the pairing screens.
- **`schedule.py` stays stdlib-only** because `stub-server/byos_sleep.py` must import it, and the device server deliberately loads little (see the import-boundary test). `frame_profile.py` follows the same rule.
- **Test images**: synthetic gradients and public-domain skin-tone samples may be committed under `server/fixtures/photo/`. The artist's images never are. Tests of the collection code generate throwaway images in `tmp_path`.

## Architectural Patterns

### Pattern 1: Profile in `fleet.db` meta, mode in `device_config.json`

**What:** The profile is a property of the physical frame, chosen by the administrator at preparation. It is stored like the calibrated window, as `meta` key `frame_profile:<mac>`. A meta row needs no schema step, so `fleet.db` stays at `user_version` 8 and the previous release still opens it (the same reasoning as `frame_prep:` and `frame_window:` in ARCHITECTURE.md, "The current schema and the previous release"). Keyed by MAC, it survives claim, Reset and retirement, as the window does. The user-chosen mode of a Both frame is an ordinary setting in `device_config.json`.

**Effective mode:** `photo` profile → photo. `plane` profile, or no row (every frame prepared before v1.4) → plane, so no existing frame changes. `both` → `device_config.display_mode`, defaulting to plane.

**Trade-offs:** Two stores for one decision. But they have different writers and lifetimes (admin vs owner, per-hardware vs per-claim), and this matches the split already used for windows vs settings.

```python
# server/frame_profile.py (sketch)
PROFILE_META_PREFIX = "frame_profile:"
PROFILES = ("photo", "plane", "both")

def effective_mode(profile: str | None, device_cfg: Mapping[str, object]) -> str:
    if profile == "photo":
        return "photo"
    if profile == "both" and device_cfg.get("display_mode") == "photo":
        return "photo"
    return "plane"
```

### Pattern 2: Photo branch inside `run_once`, not a second poll process

**What:** One more early branch in `server/poll_cycle.py` `run_once()`, under the same `poll_cycle_lock`, `history_db.connection_scope` and `load_cycle_context`:

```python
ctx.hold_kind = decide_hold(...)
if ctx.hold_kind == "battery_empty":           # a flat pack still wins
    return run_hold_cycle(ctx)
if calibration and ...:                        # admin calibration still wins
    return run_calibration_cycle(ctx, ctx.profile)
if ctx.mode == "photo":                        # ★ new
    return photo_cycle.run_photo_cycle(ctx)    #   handles display_off / quiet hours itself
if ctx.hold_kind is not None:
    return run_hold_cycle(ctx)
...plane path unchanged...
```

**Photo-specific holds (recommended):** quiet hours keeps the current photo and does not rotate (the device is asleep anyway, because `quiet_hours_sleep_s()` extends its sleep). Display off reuses the existing display-off screen. Battery empty keeps the existing screen. That way the plane "quiet hours" poster never replaces a photo at night.

**Why not a new systemd unit:** the poll timer already runs every 30 s, holds the per-frame lock, and is the only writer of `panel.bin`. A second writer would race it. Photo frames cost no ADS-B request, because they join no zone (fleet_cycle change), so they do not eat the 25 s fleet deadline either. Rendering takes about 1 s per changed photo (Pillow's C quantizer); it is done only on a slot change or a signature change, and an unchanged cycle writes nothing.

**Trade-offs:** `load_cycle_context` still builds plane-only fields (detection spec, theme) for a photo frame. That is harmless and cheap. Keep the branch early, and make the detection spec fail-soft when a photo-only frame has no place.

### Pattern 3: Rotation on wall-clock boundaries, sleep computed to the boundary

**What:** The poll does not "advance every N seconds since the last change". It computes `slot = schedule.slot_of(now, rotation_s, tz)` on fixed local boundaries (hourly at :00; every 6 h at 00/06/12/18; every 12 h at 00/12; daily at a fixed hour, say 04:00 local, before people wake). When the slot number changes, it picks the next photo. The device server, without reading any poll output, answers:

```
sleep_s = clamp(next_boundary(now) - now + GRACE_S, 60, 86400)   # GRACE_S ≈ 60 (poll every 30 s + render)
```

This value replaces `base_sleep_s()` as the input to the existing chain: calibration cap → display off (900 s) → fast check-ins → battery empty (3600 s) → quiet hours (`max`). A frame that wakes early because of RTC drift simply gets a short sleep to the boundary, and the wake corrects itself. One extra wake costs about 0.34 mAh (`hardware/BATTERY-MODEL.md`).

**Why boundaries:** they make the poll and the device server agree with no shared mutable state and no extra file read on every display request. They are also predictable for the person ("changes every morning").

**Exceptions:**
- A "my photos" frame with no photo shows the invitation screen and wakes at a short cadence (recommend 900 s, or the saved wake interval), so the first upload reaches the glass within minutes. The device server learns that the frame is empty from `photo_state.json` (`showing: "invite"`), written by the poll.
- The fast check-ins armed by a visit to a frame page (`server/fast_checkins.py`) already shorten the sleep, but only from the frame's next check-in. A frame sleeping 24 h does not see a new setting or a deleted photo until its next boundary. The UI must say so ("changes at the next photo change, around 04:00").

**Trade-offs:** The battery-empty step is a flat 3600 s, which shortens a daily sleep. Keep it, because a flat pack is rare and must be shown. Display off is also a flat 900 s; for a photo frame, consider `max(900, base)`. That is a planning decision, and it touches the device policy shared with the battery-measurement work, so schedule it after v1.3's measurements (concept brief, risk 6).

### Pattern 4: Orientation and the calibrated window, entirely in the render path

**What:** The margins in `frame_window:<mac>` are physical (left, top, right, bottom of the panel as manufactured). The photo render works in viewer space and converts only at the end:

1. Physical window `W = frame_window.window_of(profile, margins)`, or the whole panel when the type takes no window (the 13.3" portrait never takes one).
2. Viewer-space target = `(W.width, W.height)` for 0°/180°, `(W.height, W.width)` for 90°/270°.
3. Fit the stored photo to that target (crop to fill around `focus`/`zoom`, or bands), enhance, dither → P-mode image.
4. `transpose()` by the orientation (180° → `ROTATE_180`; 90°/270° → `ROTATE_270`/`ROTATE_90`, since Pillow's `ROTATE_90` is counter-clockwise). The result has size `(W.width, W.height)` again.
5. `visible_window.place(inner, (profile.width, profile.height), W)` and `pack_panel()`.

Because the window is cut before rotation, a mat that hides more on one physical side stays correct whichever way up the frame hangs. Store the orientation as degrees (0/90/180/270). The UI offers "portrait / landscape / upside down" for the frame's native shape and can map to two of the 90° values, depending on which side the buttons and cable end up.

**Confirmed server-only:** the firmware has no rotation code (searched `firmware/main/` for rotate, orient and flip: only CSS in `wizard_page.h`). Both drivers take a fixed-size packed buffer (`epd13in3e.c` 960,000 bytes, `epd7in3e.c` 192,000 bytes). The device server checks only the byte count (`len(image) != ctx.expected_bytes`).

**Not covered server-side:** the firmware-drawn screens (setup QR, welcome, updating, hold "Maintenez A, B ou C", fault), and the server overlays drawn on the native canvas: the result band (`_result_band` / `server/result_band.py`), the wizard's "continue on your phone" screen and the calibration screen. On a rotated frame the band and the wizard screen appear sideways. Recommended for v1.4: make `result_band` orientation-aware (it is a small server change). The wizard screen should rarely matter, because the orientation is chosen after the wizard. Calibration stays native, because it is for the admin and measures physical margins.

### Pattern 5: Member-only access with no admin bypass

**What:** `companion/access.py` today:

```python
if principal.role == ADMIN:
    return device_id          # before any ownership check
```

Add a device-arg kind `DEVICE_MEMBER_ARG` whose check skips that line: an admin passes only as owner or co-manager. Every route that returns photo bytes, thumbnails, previews or photo metadata (count aside) uses `MEMBER_DEVICE`. The un-prefixed (live-frame, admin-only) form must not exist for these routes: declare them `device_scoped=True` and refuse the un-prefixed match in `_effective_access`, or give them a matcher that only exists under `/devices/<id>`.

**Admin-visible stores the photo path must never write:**

| Store | Why it matters | Rule |
|-------|----------------|------|
| `devices/<id>/gallery/` | served by `/gallery/` with `OWNER_DEVICE` (the admin reaches it) and shown on Home | the photo cycle uses `write_panel_atomic`, never `publish_canvas` |
| `frame_previews/`, `theme_previews/` | cached renders the admin can open | the photo preview is rendered per request, not cached on disk, and is served `no-store` |
| nightly archive → developer's Mac | `deploy/backup/mac/skypane-backup-pull.sh` pulls archives off-box; 14 kept | `photos` and `collections` in `KNOWN_EXCLUDED` |
| `caddy-access.log` | the `/img/<id>/<sha>.bin` path holds a capability digest, and the image GET carries no bearer (`clear_request_headers` in `api_client.c`) | add the `/img/` digest to the `request>uri` filter in `deploy/Caddyfile` |
| journald / poll logs | the poll's `print` lines | log counts and slot numbers, never photo ids, file names (never trusted anyway) or user ids |
| exports (`/api/export/*`, health CSV, feedback snapshot) | admin read-outs | no photo field is added to `companion/feedback_snapshot.py` or `frame_health.FIELD_USE` |

**Be honest about the limit:** the administrator is also the VPS operator with shell access, so "never sees" is a product rule (no screen, no export, no backup), not a cryptographic one. Say this in `COMPLIANCE.md` and on `/frame-data`. Encrypting at rest with a per-account key would not help either, because the poll must read the photos unattended.

## Data Flow

### 1. Upload

```
Phone browser (Photos page, MEMBER_DEVICE)
  → client-side downscale in the page (canvas → JPEG, long side ≤ 2400 px) ★ recommended:
    phone files are often 3–12 MB and HEIC; Pillow 13 here has no HEIC decoder, and
    upload_form.MAX_UPLOAD_BYTES is 4 MiB
  → POST /devices/<id>/photos (multipart, CSRF first, companion/upload_form.py reader)
  → server/photo/ingest.py: decode-validate, exif_transpose, strip metadata, reduce to
    long side 1600, JPEG q≈85     (the original bytes live only in memory)
  → server/photo/store.py: quota check (50), photos.lock, write <id>.jpg 0600, rewrite index.json
  → companion arms fast check-ins (existing companion/fast_arming.py)
  → next poll (≤30 s): signature changed → re-render if this frame shows "invite" or this photo
```

The 1600 px long side serves the largest viewer target (1600×1200 on the 13.3" in landscape) with no upscaling, and leaves room for the crop on the 800×480.

### 2. Rotation and serving

```
poll (every 30 s) → fleet_cycle: frame in photo mode → run_once → run_photo_cycle
  slot = schedule.slot_of(now)        signature = hash(photo id, fit, focus, zoom,
                                       orientation, margins, profile key, battery_low)
  slot or signature changed? ── no ──► nothing written (panel.bin unchanged)
        │ yes
        ▼
  pick next (deck in photo_state.json; deck rebuilt when the set changes)
  → render.py → write_panel_atomic(panel.bin) → photo_state.json {slot, photo_id, deck, showing}
device wakes → GET /device/v1/display → byos: same hash? → sleep_s to next boundary
```

### 3. Preview (before saving a crop)

```
Crop page (MEMBER_DEVICE) → GET /devices/<id>/photos/<pid>/preview?fit=&fx=&fy=&zoom=
  → render.py with the frame's real profile, window and orientation → PNG (palette RGB)
  → Cache-Control: private, no-store; never written to disk
```

Render on the server rather than in the browser: it is the same code as the frame, so it shows exactly what will appear, including the dithering, with no JavaScript port of Floyd-Steinberg to keep in step. One render costs about 1 s of CPU. Throttle per session, as the theme preview is.

### 4. Deletion and the hooks that must purge photos

| Event | Today (verified) | v1.4 hook |
|-------|------------------|-----------|
| Delete one photo | n/a | `store.delete()` removes the file and the index entry. If it is on screen, the poll re-renders at once (the signature changes), but the glass keeps it until the frame's next wake (up to 24 h). Say so in the UI. |
| Account deletion (`server/account_deletion.py`) | each owned frame directory is moved aside in the transaction and deleted after COMMIT | photos are covered for free (they live under `devices/<id>/`). Add a test that pins it. |
| Owner removes frame / admin retires (`fleet_ops.retire_frame`) | "keeping its data and token": the directory stays | ★ move `photos/` aside in the transaction, delete after COMMIT (the `move_aside` / `discard_aside` pattern) |
| Reassign to another owner (`fleet_ops.reassign_frame`) | "no file is read, moved or deleted": the new owner would inherit the photos | ★ purge photos (and reset `photo_source` to `mine`). The Console confirmation text (`pages/fleet_page.py` "Settings, history and gallery are kept") must name it. |
| Reset of a registered frame (`fleet_ops._detach_registered`) | the old directory "stays where it is, untouched" | ★ purge that directory's `photos/` after COMMIT |
| Re-activate a retired frame (`reactivate_frame`) | wipes the old directory | covered |
| `fleet_cli devices remove` | removes the directory | covered (check `server/history_archive.py` copies only `history.db`) |
| Co-manager removed | membership row only | photos are the frame's; they stay. Document that a co-manager's uploads belong to the frame. |
| Profile changed by the admin (Photo→Plane) | n/a | keep the photos (no admin action destroys user data silently), hidden as before |
| Frame settings "reset settings" (`server/frame_options.py`) | resets `device_config.json` | resets the photo settings, keeps the photos |

### 5. Artist collection

```
Owner's master copies (outside the repo, with the written agreement)
  → scp to the VPS → python3 -m server.photo.collection_cli import --slug atelier-js --source <dir>
      (ingest.py per image, collection.json with credit; source dir removed by the owner afterwards)
  → <state-root>/collections/atelier-js/   (mode 0640, group skypane; not in git, not in backup)
Frame settings: photo_source = "collection:atelier-js"  (never mixed with "mine")
  → run_photo_cycle reads the collection instead of photos/; same render path
Withdraw: collection_cli withdraw → flag + delete files → frames using it show a neutral
  "collection unavailable" screen and their owners see a notice
```

Collection thumbnails can be shown to any signed-in user choosing a source (`SIGNED_IN` or `OWNER_DEVICE`): they are not personal data. Whether the credit appears on the glass (a small line in a corner) is a product decision. The agreement does not require it, but the credit must at least be on `/credits` (`companion/credits_page.py`, `companion/credits.json`).

## Scaling Considerations

| Scale | Architecture adjustments |
|-------|--------------------------|
| Today (a handful of frames, one OVH VPS-1) | Everything above. Storage: 50 × ~0.5 MB = ~25 MB per photo frame; 20 frames = 0.5 GB. Add a server-wide ceiling check (refuse uploads when the state disk is below N GB free). |
| ~100 frames | Rendering is still about 1 s per changed photo, and boundaries are aligned, so many frames change in the same minute (04:00 for daily). Stagger by a per-frame offset (a hash of the device id → 0..10 min) applied to both `slot_of` and `next_boundary`, so the 25 s fleet deadline is never at risk. |
| Beyond | Out of scope (the project's own constraint: a small invited fleet). |

### Scaling priorities

1. **First bottleneck:** the 25 s fleet start deadline when many photo frames render in the same cycle. Fix with the per-frame offset above, and/or by pre-rendering the next slot's panel ahead of time into `photos/.next.bin`.
2. **Second:** VPS disk, solved by the per-frame quota plus a global free-space floor.

## Anti-Patterns

### Anti-Pattern 1: Reusing `publish_canvas()` for photos
**What people do:** call the one publish helper because it is "the" way to write a panel.
**Why it's wrong:** it archives every changed canvas as a PNG under `devices/<id>/gallery/`, which the admin reaches through `/gallery/` (`OWNER_DEVICE`) and Home, and which the nightly backup includes (`DEVICE_INCLUDE_DIRS = ("gallery",)`).
**Do this instead:** use `write_panel_atomic()` directly, as `run_calibration_cycle` does.

### Anti-Pattern 2: Raising `WAKE_INTERVAL_MAX_S` to 86,400 to get daily sleeps
**What people do:** reuse the wake-interval setting for rotation.
**Why it's wrong:** it is one shared bound (`device_policy.py`, `byos_sleep.read_wake_interval_s`, the companion stepper, the check-interval experiment). Plane frames would then be offered a daily wake. The rotation also needs boundary alignment, not a fixed period from the last wake.
**Do this instead:** add a separate `photo_sleep_s()` from `schedule.next_boundary`, clamped to the firmware's `FP_SLEEP_S_MAX` (86,400).

### Anti-Pattern 3: Adding photos to the plane renderer's dispatcher
**What people do:** a new `layout` id "photo" in `server/plane/render/layout.py` `build_canvas()`.
**Why it's wrong:** it puts the photo code inside the golden-fixture surface, couples it to theme and runway inputs, and breaks the rule that photo rendering is a separate path.
**Do this instead:** `server/photo/render.py`, called only by `server/photo/cycle.py` and the preview route.

### Anti-Pattern 4: Storing the profile as a new `devices` column
**Why it's wrong:** it needs a `fleet.db` schema step (version 9), which makes the previous release refuse the file (`FleetDbTooNew`) and complicates rollback. It would also not exist for a pending frame, which is exactly when the admin chooses it.
**Do this instead:** use the `meta` key per MAC, as `frame_window:` and `frame_prep:` do.

### Anti-Pattern 5: Committing the artist's images or their manifest "temporarily"
**Why it's wrong:** the repository stays public until the end of v1.4 (SEED-023), and git history is permanent.
**Do this instead:** keep the collection under the state root only, with synthetic images in tests and a CI guard (`scripts/` check or a pytest) that fails when `collections/` or an image under `server/fixtures/photo/` lacks an entry in a committed public-domain provenance list.

## Integration Points

### External Services

| Service | Integration pattern | Notes |
|---------|---------------------|-------|
| None new | — | Photos never leave the VPS. No third-party photo services (out of scope). Auth0 is unchanged. The QR code is drawn locally (vendored `qrcodegen.py`). |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| companion ↔ poll | files under `devices/<id>/` (`photos/index.json`, `device_config.json`) + `fleet.db` meta | same model as today; the companion never renders into `panel.bin` |
| poll ↔ device server | `panel.bin` + `photo_state.json` (`showing`) | byos reads `photo_state.json` best-effort, fail-open to the rotation sleep |
| device server ↔ `server/photo/schedule.py`, `server/frame_profile.py` | direct import | both stdlib (+ `fleet_db`) only; extend `server/test_import_boundaries.py` so byos never loads `server.photo.render` (Pillow-heavy) |
| `server/photo/` ↔ `server/plane/` | one-way: photo may use shared primitives (`panel_format`, `dither`, `visible_window`, `continue_screen` for the invite) | `server/plane` never imports `server.photo`; golden fixtures unchanged (CI already fails on a diff) |
| Console ↔ profile | `fleet_ops.prepare_commit` + new admin action, audited | `frame.profile` audit row: old/new profile, no user data |
| Gates | `scripts/check_function_size.py` (80 lines), the comment-history guard, mypy list in `pyproject.toml` | add `server.photo.*`, `server.frame_profile` to the mypy module list |

## Suggested Build Order (phases from 87)

Dependencies decide the order: the pure render comes first so the quality risk (skin tones) is retired before any UI is built. The profile and mode model come before the cycle that reads them. Storage and privacy come before the upload UI. The wizard comes last, because it chains every other step.

| # | Phase | New | Modified | Depends on |
|---|-------|-----|----------|-----------|
| 87 | **Photo pipeline (server only)**: ingest + render, both panel sizes, the window, 4 orientations, crop/bands, pre-processing, skin-tone and gradient samples, its own fixtures | `server/photo/ingest.py`, `render.py`, `fixtures/photo/` | `test_import_boundaries.py`, `pyproject.toml` mypy list | — |
| 88 | **Frame profile and mode model**: meta profile, effective mode, new config keys, the Prepare step and the admin change in the Console, plane tabs hidden for photo frames | `server/frame_profile.py`, Console profile action | `fleet_ops.py` (prepare_commit, reset), `console/prepare.py` + `frame-prep/app.js`, `device_config.py`, `redraw_policy.py`, `layout.py` | — (parallel with 87) |
| 89 | **Storage, privacy and access**: the store, quota, member-only access, purge hooks, backup exclusion, Caddy log filter, `/frame-data` + `COMPLIANCE.md` text | `server/photo/store.py` | `companion/access.py`, `route_types.py`, `fleet_ops.py` (retire, reassign, detach), `account_deletion.py` (test only), `fleet_cli.py`, `skypane_backup.py`, `Caddyfile`, `frame_data_page.py`, `COMPLIANCE.md` | 87 (ingest) |
| 90 | **Photo cycle, rotation and sleep**: schedule, the photo branch, fleet bucket, invitation screen with QR, server-driven sleep, mode-aware staleness, orientation-aware result band | `server/photo/schedule.py`, `cycle.py`, `invite_screen.py` | `poll_cycle.py`, `polling/fleet_cycle.py`, `byos_sleep.py`, `byos_server.py`, `server/wake.py`, `server/result_band.py` | 87, 88, 89. Start the sleep-policy part only after v1.3's battery measurement work is closed. |
| 91 | **Companion Photos UI**: upload (client downscale), list, delete, focus/zoom/fit, server preview, reorder, mode/source/rotation/order/orientation settings, EN/FR | `companion/photos/*`, `companion/settings/photo_mode.py` | `routes.py`, `frame_menu.py`, Home pages, `i18n_fr/` | 89, 90 (the preview needs the render; settings need the cycle) |
| 92 | **Artist collection**: registry, CLI, source choice, withdrawal fallback, credits | `server/photo/collection.py`, `collection_cli.py` | `photo/cycle.py`, `settings/photo_mode.py`, `credits.json`/`credits_page.py`, `COMPLIANCE.md` | 90; can run parallel to 91. Gate: the written agreement on file before deploy. |
| 93 | **Wizard step**: "Planes or photos?" for Both, photo path skips place/style/colour, a photo step | `pages/wizard_mode_page.py` | `wizard/steps.py` (`applies`), `wizard/choices.py`, `byos_wizard.py` (step bar), `server/wizard_state.py` | 88, 91 (and 92 if the collection is offered in the wizard) |
| 94 | **Repository switch to private** (SEED-023, pre-flip gate re-run) | — | docs, CI settings | everything above |

**Parallelism:** 87 ∥ 88 from the start; 91 ∥ 92 after 90. **Critical path:** 87 → 89 → 90 → 91 → 93 → 94.

## Open Decisions for Planning (architecture-relevant)

1. The daily boundary hour (recommend 04:00 local) and whether a per-frame offset is used from day one.
2. Photo-frame behaviour under display-off (flat 900 s vs `max`) and battery-empty (flat 3600 s). This touches the shared device policy.
3. The invitation-screen cadence (recommend 900 s).
4. Whether the collection credit is drawn on the glass.
5. Whether the backup excludes photos (recommended) or includes them with disclosure. The exclusion means a VPS loss empties every "my photos" frame back to the invitation screen.
6. Whether the result band on rotated frames is fixed in v1.4 (recommended) or accepted as sideways.

## Sources

- Code read for this document (all paths relative to `/home/user/skypane`): `ARCHITECTURE.md` (data flow, persistent state, backup coverage, fleet platform); `server/poll_cycle.py` (`run_once`, `decide_hold`, `peek_hold`, `publish_canvas`, `run_calibration_cycle`); `server/polling/fleet_cycle.py` (`plan_zones`, `_fleet_rows`, `runnable_devices`); `server/polling/fleet_zones.py` (`device_is_active`); `server/panel_format.py` (`pack_panel`); `server/hardware.py` (profiles, `VisibleWindow`, EE02 1200×1600, EE04 800×480 window); `server/frame_window.py`, `server/frame_calibration.py` (meta pattern); `server/visible_window.py`; `server/plane/dither.py`; `server/pairing/image.py` (`_framed`, scan/continue screens); `server/device_config.py`; `server/device_policy.py` (`WAKE_INTERVAL_MAX_S = 3600`); `server/redraw_policy.py`; `server/wake.py`; `server/account_deletion.py`; `server/fleet_ops.py` (`reassign_frame`, `retire_frame`, `_detach_registered`, `frame_prep:`); `server/wizard_state.py`; `stub-server/byos_server.py` (`_handle_display`, `_composed_sleep_s`, `_serve_device_image`); `stub-server/byos_sleep.py`; `stub-server/byos_wizard.py`; `companion/access.py`, `companion/route_types.py`, `companion/routes.py`; `companion/static_serving.py` (`_serve_gallery_image`); `companion/upload_form.py` (4 MiB cap); `companion/illustration_normalize.py`; `companion/wizard/steps.py`; `deploy/backup/skypane_backup.py` (allow-lists, `KNOWN_EXCLUDED`); `deploy/Caddyfile` (access-log filter); `deploy/*.service` (all as user `skypane`, `UMask=0027`); `firmware/main/validate.h` (`FP_SLEEP_S_MAX 86400`), `validate.c`, `sleep_decision.c`, `api_client.c` (no bearer on the image GET), the firmware screen sources.
- Planning: `.planning/PROJECT.md` ("Next Milestone: v1.4 Photo"), `.planning/notes/photo-mode-concept.md`, `.planning/seeds/SEED-013-photo-display-mode.md`, `.planning/workstreams/v1-4/STATE.md`, `.planning/workstreams/v1-3/ROADMAP.md` (phases 84–86).
- MEDIUM-confidence assumptions to verify on hardware: ESP32-S3 RTC slow-clock drift over a 24 h deep sleep (the boundary-plus-grace design tolerates either direction); render time of about 1 s per 1200×1600 photo on the VPS-1; the browser-side HEIC→JPEG behaviour of iOS Safari for `<input type="file" accept="image/*">`.

---
*Architecture research for: SkyPane v1.4 Photo (photo mode on an existing e-ink fleet platform)*
*Researched: 2026-12-18*
