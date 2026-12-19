# Phase 88: Frame Profile and Mode - Research

**Researched:** 2026-12-19
**Domain:** Fleet data model (fleet.db `meta`), poll-cycle gating, companion access/navigation, Console admin actions (stdlib Python + vanilla JS)
**Confidence:** HIGH (every claim checked in the code of this branch; no new library)

## Summary

Phase 88 adds one admin-owned property per physical frame, its **frame profile** (`photo`, `plane`, `both`), stored as the `fleet.db` meta row `frame_profile:<mac>` exactly like `frame_window:<mac>` (`server/frame_calibration.py`). A missing row reads as `plane` in every reader, so nothing changes for existing frames. A new stdlib-only module `server/frame_profile.py` owns the key, the normaliser, a one-query fleet read, the audited admin change and `effective_mode()`. Prepare writes the profile inside `fleet_ops.prepare_commit`'s existing `BEGIN IMMEDIATE` transaction and records it in the existing `frame.prepare` audit row; the Console frame page gets a new admin-only, CSRF, audited `POST /fleet/frames/<id>/profile`.

The poll side is smaller than it looks, but has one trap: a Photo frame must **not** be dropped from the poll entirely, because every held frame still writes a heartbeat (`META_LAST_PIPELINE_RUN`) and the Console's pipeline check turns warn after 180 s and error after 900 s without it (`companion/health_signals.py:33-34`, comment at `server/poll_cycle.py:769`). The right shape is: `fleet_cycle.plan_zones` puts photo-mode frames in the held list (no zone, no ADS-B request), `run_device` passes `photo=True`, and `run_once` takes a new early "photo keep" branch that writes no panel, only the heartbeat and battery-low latch (a copy of `run_calibration_cycle` without the panel write). `panel.bin` is untouched, so the device server serves the same hash and the frame does not redraw (D-05). The device server needs **no change** in this phase.

The companion side needs one per-request fact, the current frame's profile, carried on `device_scope.Device` (new field, default `plane`, filled from the same `_fleet_rows` connection that already reads margins). With it: `ui/nav.py._personal_routes` drops Flights, Airlines, Style and Location for a Photo frame; a single profile gate in `device_dispatch._dispatch_for_device` sends a GET of a plane-only page to the frame's Home (303) and refuses a plane-only write; Home renders the empty flight card (UI-SPEC amendment B2).

**Primary recommendation:** Build `server/frame_profile.py` first (key, normaliser, `fleet_profiles`, `set_profile` with audit, `effective_mode`), then wire it into four readers (prepare commit, fleet cycle + run_once, companion `device_scope`, Console frame page). Do **not** add `display_mode` to `redraw_policy.RENDER_INPUT_KEYS` in this phase (it would release every frame's redraw hold on the first cycle after deploy, see Pitfall 1).

## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Where the profile is set
- **D-01:** The administrator chooses the profile in the Console **Prepare**
  flow, then can change it later from the frame's Console page (its
  settings). Every change writes an audit row. The profile is admin-only; the
  owner and co-managers never change it.
- **D-02:** In Prepare the profile has **no default**: Photo, Plane or Both
  must be clicked before the step can continue. No pre-selection.
- **D-03:** The Both choice is labelled in the Console as reserved for early
  testers (PROF-04).
- **D-04:** A frame with no profile row (every frame prepared before v1.4, and
  any frame paired without going through the new Prepare step) is a Plane
  frame, in every reader (poll, device server, companion, fleet CLI).

#### What a Photo frame shows before the photo cycle exists (Phase 90)
- **D-05:** A frame switched to Photo **keeps its last panel image** until
  Phase 90 ships. It is not polled for ADS-B, no new screen is drawn, the
  served image hash does not change, so the frame does not redraw and spends
  no extra battery. No placeholder or "coming soon" screen on the panel.

#### What the owner of a Photo frame sees in the companion (before Phase 91)
- **D-06:** Plane-only navigation and settings are hidden for a Photo frame:
  Flights, Airlines, Location (place) and Style/Looks (style, colours).
- **D-07:** Home shows a short bilingual note instead of the plane content,
  along the lines of "This frame will show your photos. Uploading photos is
  coming soon." / « Ce cadre affichera vos photos. L'envoi de photos arrive
  bientôt. » Phase 91 replaces it with the Photos pages. Battery and last
  update stay visible.
- **D-08:** Owners and co-managers of a Photo or Plane frame see no mode
  switch anywhere, and the server refuses a mode change for those frames even
  when the request is forged (PROF-02, success criterion 3). A Both frame
  stays in plane mode in this phase (its switch is Phase 91).

#### Changing the profile of an installed frame
- **D-09:** Changing the profile **keeps every setting**: place, style,
  colours (and, from Phase 89, photos) stay stored and are only hidden.
  Switching back restores the frame exactly as before; nothing has to be
  redone. No admin action silently deletes the owner's data.

### Claude's Discretion
- Storage: research recommends the `fleet.db` meta row
  `frame_profile:<mac>` (no schema bump, survives claim/Reset/retire like
  `frame_window:<mac>`) and, for a Both frame's chosen mode, a
  `device_config.json` key `display_mode` left out at its default. Follow it
  unless planning finds a blocker.
- Naming: the code already uses "profile" for `hardware.HardwareProfile`;
  pick module and variable names that cannot be confused (e.g.
  `frame_profile` / `usage profile`).
- Whether the Console frame page offers a confirmation before a profile
  change, and the exact wording of labels, follow the existing Console
  lifecycle patterns.
- Whether a Photo frame is served like a held frame in `fleet_cycle`
  (no ADS-B zone) or excluded earlier.

### Deferred Ideas (OUT OF SCOPE)
- Both-frame mode switch in the frame settings — Phase 91 (PROF-03).
- Invitation screen for a Photo frame with no photo — Phase 90.
- Profile choice in the getting-started wizard ("Planes or photos?") — Phase 93.

### UI contract (88-UI-SPEC.md, approved; its "Owner review amendments" section supersedes the sections below it)
- **A.** Console frame page Profile row = a `radiogroup` of three icon tiles (Photo `icon-picture`, Plane `icon-plane`, Both both icons + "early testers" hint), segmented-control tokens, confirmation dialog before the change, `<noscript>` "Change" submit; **not** a select.
- **B.** Home of a Photo frame = the usual `.home-flight.home-flight--portrait` card shown empty (B2): empty mat with `icon-picture` and "This frame will show your photos", a "Photos" pill and "Uploading photos is coming soon."; no ring, place pill, stats or recent strip; pills Settings, Screen, Quiet hours, Feedback, Battery stay.
- **C.** Owner's `/frame-settings` unchanged; no profile or mode control there.
- Prepare keeps a native `<select id="prepare-profile">` with "Choose…" placeholder after Release, Continue disabled until chosen; "Prepare the next frame" resets it and reopens step 1; Factory reset page has **no** Profile field and keeps the stored profile.

## Project Constraints (from CLAUDE.md)

- Code, identifiers, comments, docstrings, commit messages in English; every user-facing string bilingual via `i18n.msg` + an entry in `companion/i18n_fr/<module>.py` (the i18n completeness test covers them).
- **No plan, ticket, decision, review or phase IDs in comments** (`D-05`, `PROF-02`, `Phase 90`, `88-01` are all forbidden in code); `scripts/check_comment_history.py check` enforces it in CI.
- Function-size gate: max 80 lines per Python function (`scripts/check_function_size.py`, `.py` only; `app.js` is not gated but keep functions small).
- Tests assert served HTML/CSS/JS or a browser, never source text or `.planning/` (`companion/test_suite_guards.py`).
- mypy module list in `pyproject.toml` `[tool.mypy] files`: add `server/frame_profile.py` (typed at birth).
- `fleet.db` is written by companion, device server, fleet CLI and the deploy migration: no schema step (stay at `user_version` 8) so the previous release still opens it.
- GSD workflow: edits go through `/gsd-execute-phase`. Do not commit from research.
- Skill upkeep in the same PR as the UI change: `.claude/skills/sketch-findings-skypane/references/page-patterns.md`, `navigation.md`, `console.md` and the SKILL.md "as of" line (UI-SPEC "Verification hooks").
- Hardware/budget/battery constraints: a Photo frame must spend no extra battery (no redraw, no shortened sleep).

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PROF-01 | Admin sets the profile at preparation and changes it later from the frame's Console page; audited | `server/frame_profile.py` (`set_profile`, `ACTION_PROFILE`); `fleet_ops.prepare_commit(profile=...)` writes meta + `profile` in the `frame.prepare` audit detail; `companion/console/profile.py` route `POST /fleet/frames/<id>/profile` (ADMIN_ONLY, csrf); `audit_page.ACTION_LABELS["frame.profile"]` |
| PROF-02 | Photo frame always photos, Plane always planes; owner/co-managers see no mode switch; forged mode change refused | No mode control anywhere (none exists today; none is added). `device_config` gains `display_mode` read-only (no companion writer); a forged `display_mode` on `/settings`, `/frame-settings`, `/detection` leaves `device_config.json` byte-identical; plane-only routes gated for Photo frames |
| PROF-04 | Existing frames Plane, no visible change; Both labelled early testers | Missing meta row ⇒ `plane` (`normalise_profile`); fleet cycle passes no new kwarg for plane frames; golden render tests + a "no new runner kwarg / no device_config byte change" test; "Both – early testers only" option text and tile hint |

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Store / read / change the profile | `server/frame_profile.py` (fleet.db meta) | — | stdlib + `fleet_db` only, so poll, companion and (Phase 90) the device server can import it |
| Set at preparation | `server/fleet_ops.py` `_commit_in_transaction` | `companion/console/prepare.py`, `static/frame-prep/app.js`, `pages/prepare_page.py` | Same transaction and audit row as the commit |
| Change later | `companion/console/profile.py` (new route module) | `console/fleet_view.py`, a row builder beside `pages/fleet_options.py`, new `static/…` JS for the dialog | Admin-only Console action, like calibration |
| Stop ADS-B for Photo frames | `server/polling/fleet_cycle.py` (`_fleet_rows`, `FleetDevice`, `plan_zones`, `run_device`) | `server/poll_cycle.py` `run_once` photo-keep branch | Fleet loop is the only caller of `run_once` and already passes `calibration=` the same way |
| Keep the panel image | `server/poll_cycle.py` (no panel write) | `stub-server/byos_server.py` (unchanged) | byos hashes `panel.bin`; same bytes ⇒ same hash ⇒ no redraw |
| Hide plane pages / refuse plane writes | `companion/device_dispatch.py` (one gate after device resolution) | `companion/routes.py` (a `PLANE_ONLY_*` key set), `companion/ui/nav.py` | One choke point; nav and gate read the same table |
| Home of a Photo frame | `companion/pages/home_page.py` + new `pages/home_photo_card.py` | `style-home.css`, `i18n_fr/home.py` | UI-SPEC B2 |
| Effective mode (Both) | `frame_profile.effective_mode(profile, device_cfg)` | `server/device_config.py` (`display_mode`, absent at default) | Read-only in this phase; Phase 91 adds the writer |

## Standard Stack

No new dependency. Everything is the project's own stack (Python stdlib + `sqlite3`, Pillow untouched, vanilla JS, hand-written CSS). [VERIFIED: codebase — `server/requirements.txt` unchanged by this phase]

| Piece | Where | Purpose |
|-------|-------|---------|
| `fleet_db.meta_get / meta_set / transaction / audit_append` | `server/fleet_db.py:250-280, 1324` | storage, atomicity, audit |
| `frame_calibration` pattern | `server/frame_calibration.py` | template for `_atomic`, `_frame_for`, `fleet_windows` one-query read |
| `route_types.Route(..., ADMIN_ONLY, csrf=True)` | `companion/route_types.py` | new Console route |
| `console_flash.register_flash` | `companion/console/flash.py` | toast after the change |
| `ui.modal` compact dialog, `ui/segmented.py` `segmented_radios_html` | `companion/ui/` | confirmation and tile radios |
| `ui_components.empty_state`, `home_flight_card` markup | `companion/pages/` | Home B2 |

**Installation:** none. Dev environment for running tests: `pip install -r server/requirements-dev.txt` (hash-locked; brings pytest-xdist, pytest-cov, pytest-socket, pytest-playwright) then `python3 -m playwright install chromium`. [VERIFIED: in this container `pytest` 9.1.1 is present but `pytest-socket`, `xdist` and `playwright` are not, so `pytest` refuses the `addopts` from `pyproject.toml` until the dev requirements are installed]

## Package Legitimacy Audit

Not applicable: this phase installs no external package.

## Architecture Patterns

### System Architecture Diagram

```
 Console Prepare (step 1: type, release, PROFILE*)          Console frame page (Profile tiles*)
        │ POST /fleet/prepare/commit {.., profile}                 │ POST /fleet/frames/<id>/profile (admin, csrf)
        ▼                                                          ▼
 fleet_ops.prepare_commit ──(one BEGIN IMMEDIATE)──►   frame_profile.set_profile ──(one txn)──►
   meta frame_prep:<mac>, frame_label:..,                 meta frame_profile:<mac> + audit "frame.profile"
   meta frame_profile:<mac>*, audit "frame.prepare"{profile}*      (no-op when unchanged: no write, no row)
                                   │
                         fleet.db  meta  frame_profile:<mac>   (absent ⇒ "plane")
          ┌────────────────────────┼──────────────────────────────────────┐
          ▼                        ▼                                      ▼
 poll (systemd 30 s)        companion request                       device server (byos)
 fleet_cycle._fleet_rows    device_scope._fleet_rows                 UNCHANGED: reads panel.bin,
  + frame_profile.fleet_     + fleet_profiles(conn) → Device.         hashes it, serves /img/<hash>
    profiles(conn)             frame_profile                          (same bytes ⇒ same hash ⇒
 effective_mode(profile,     ├─ ui/nav._personal_routes: Photo ⇒      frame skips the redraw)
   device_cfg)               │   Home only (+Account/More)
 plan_zones: photo ⇒ held    ├─ device_dispatch gate: plane-only
 run_device(photo=True)      │   GET ⇒ 303 Home; POST ⇒ refuse
 run_once: photo-keep        └─ home_page: Photo ⇒ empty card B2
   branch → heartbeat only,
   NO panel.bin write
```
(* = new in this phase)

### Recommended file layout

```
server/frame_profile.py                    # NEW: key, normaliser, fleet read, set_profile (audited), effective_mode
server/test_frame_profile.py               # NEW
server/fleet_ops.py                        # prepare_commit(profile=...), _commit_in_transaction, _reset_detail
server/device_config.py                    # display_mode: normalise, load, carry forward, written only when "photo"
server/polling/fleet_cycle.py              # FleetDevice.photo, _fleet_rows reads profiles, plan_zones, run_device
server/poll_cycle.py                       # run_once(photo=False) + run_photo_keep_cycle(ctx)
companion/device_scope.py                  # Device.frame_profile (default "plane"), _fleet_rows reads profiles
companion/routes.py                        # PLANE_ONLY_PAGE_KEYS / PLANE_ONLY_ACTION_KEYS (one table)
companion/device_dispatch.py               # the profile gate after device resolution
companion/ui/nav.py                        # _personal_routes filters by current frame's profile
companion/console/profile.py               # NEW: POST /fleet/frames/<id>/profile (ADMIN_ONLY, csrf)
companion/console/routes.py                # + console_profile.ROUTES
companion/console/fleet_view.py            # Profile row first in Settings; pending frame State row
companion/pages/frame_profile_row.py       # NEW: tiles row + confirmation dialog markup (beside fleet_options.py)
companion/pages/home_photo_card.py         # NEW: the empty flight card (B2), one function, removed in Phase 91
companion/pages/home_page.py               # Photo branch
companion/pages/prepare_page.py            # Profile select in type step (prepare only, not reset)
companion/console/prepare.py               # COMMIT_* field sets gain "profile" for prepare only
companion/static/frame-prep/app.js         # gating, summary line, commit payload, next-frame reset
companion/static/<console-profile>.js      # NEW (or extend value-controls.js): open dialog on tile change, revert on cancel
companion/pages/audit_page.py              # ACTION_LABELS["frame.profile"], profile detail line
companion/i18n_fr/{admin_prepare,frame_options,admin_lifecycle,home}.py
test-support/matrix_rows_lifecycle.py      # + ("POST", "/fleet/frames/{}/profile"): "admin-only"
pyproject.toml                             # mypy files += server/frame_profile.py
ARCHITECTURE.md, deploy/README.md          # state map row for frame_profile:<mac>
.claude/skills/sketch-findings-skypane/…   # page-patterns, navigation, console, "as of"
```

### Pattern 1: `server/frame_profile.py` (model on `frame_calibration.py`)

```python
# SPDX-License-Identifier: AGPL-3.0-only
"""What a frame shows, chosen by an administrator: photos, planes or both.

Stored in the fleet.db meta table as `frame_profile:<mac>`, named by the MAC
so claim, Reset and retirement leave it in place and the schema does not
change. A frame with no row, or a row that is not one of PROFILES, is a
plane frame in every reader."""
PROFILE_META_PREFIX = "frame_profile:"
PROFILE_PHOTO, PROFILE_PLANE, PROFILE_BOTH = "photo", "plane", "both"
PROFILES = (PROFILE_PHOTO, PROFILE_PLANE, PROFILE_BOTH)   # Prepare / tile order
DEFAULT_PROFILE = PROFILE_PLANE
MODE_PLANE, MODE_PHOTO = "plane", "photo"
ACTION_PROFILE = "frame.profile"          # "frame." ⇒ the Activity "frames" chip already covers it

def normalise_profile(value: object) -> str: ...           # anything else ⇒ "plane"
def profile_of(conn, mac) -> str: ...                       # meta_get + normalise
def fleet_profiles(conn) -> dict[str, str]: ...             # one SELECT ... substr(key,1,?)=?; valid MACs and values only
def write_profile(conn, mac, profile) -> None: ...          # caller's transaction, no audit (Prepare's own row carries it)
def set_profile(conn, actor, mac, profile) -> Change | None # _atomic; None for no frame; no-op (no write, no row) when unchanged
def effective_mode(profile: str, device_cfg: Mapping[str, object]) -> str:
    if profile == PROFILE_PHOTO: return MODE_PHOTO
    if profile == PROFILE_BOTH and device_cfg.get("display_mode") == MODE_PHOTO: return MODE_PHOTO
    return MODE_PLANE
def may_choose_mode(profile: str) -> bool: return profile == PROFILE_BOTH   # the one server-side rule Phase 91's writer calls
```
- `set_profile` raises `ValueError` (nothing written) for a value outside `PROFILES`; it finds the frame like `frame_calibration._frame_for` (registered row, else pending), audit `target_type` `"device"`/`"pending"`, detail `{"old": <stored or null>, "new": <value>}` — never a MAC in user-facing text, MAC is already the key. [VERIFIED: codebase pattern `frame_calibration.save_margins`]
- Store the plain word (`"photo"`), not JSON: nothing else to carry, and `normalise_profile` makes a hand-edited or future value fail safe to plane.
- `Change` NamedTuple(old, new) like `frame_calibration.Change`.

### Pattern 2: Prepare commit (fleet_ops)

- `prepare_commit(..., *, replace=False, claim_sha256=None, profile=None)`. Validate before the transaction: when `replace` is False, `profile` must be in `PROFILES` (else `ValueError` → 400); when `replace` is True, `profile` must be None (Reset never changes it: UI-SPEC "Factory reset page has no Profile field").
- `_commit_in_transaction` already has 10 positional parameters; pass `profile` through and call `frame_profile.write_profile(conn, mac, profile)` right after `meta_set(PREPARE_META_PREFIX...)`, then add `"profile": profile` to the audit detail via `_reset_detail` (only when not None). Watch the 80-line gate on `_commit_in_transaction` (currently ~35 lines, fine).
- Idempotent retry path (`_prior_result` returns early, "writes nothing"): a retry of the same secret/type/release returns before the profile write. That is correct for a network retry of the same commit (same profile). Document it; do not widen `_prior_result`.
- `register_frame` ("Add a frame"), fleet CLI `devices add` / `register-pending`, claims, reassign, retire, reactivate: no change, they never touch `frame_profile:` and those frames read as Plane (D-04). [VERIFIED: grep shows only `frame_calibration`/`fleet_ops` write per-MAC meta]

### Pattern 3: Console prepare request (companion/console/prepare.py)

`reset.py` reuses `console_prepare.COMMIT_REQUIRED` / `COMMIT_FIELDS` (`companion/console/reset.py:43-44`). Do **not** add `profile` to those shared sets. Add prepare-only sets, e.g. `PREPARE_COMMIT_REQUIRED = COMMIT_REQUIRED | {"profile"}` and `PREPARE_COMMIT_FIELDS = COMMIT_FIELDS | {"profile"}`, used by `_commit_answer` only. A missing or unknown profile answers a distinct refusal body (e.g. `400 {"error": "profile"}`) so `app.js` can show "Choose the frame's profile, then try again." under the existing "Not prepared" alert; the refused attempt is counted by the throttle like any 400.

### Pattern 4: Poll — Photo frames held, heartbeat kept, panel untouched

```python
# fleet_cycle.FleetDevice
photo: bool = False   # effective mode is photo: no zone, no ADS-B request, panel kept

# fleet_cycle._fleet_rows: one more read on the same read-only connection
profiles = frame_profile.fleet_profiles(conn)   # in its own try, like windows: failure ⇒ {} ⇒ every frame plane

# _device_from_row: photo = effective_mode(profiles.get(mac, plane), cfg) == MODE_PHOTO
#   (a "both" frame needs device_config; read it only when profile == "both", so plane frames cost nothing extra)

# plan_zones: first test in the loop
if device.photo: plan.held.append(device); continue      # before peek/calibrating/resolver

# _FleetRun.run_device: only for photo frames, so plane frames' runner kwargs are unchanged
if device.photo: extra["photo"] = True
```

```python
# poll_cycle.run_once(..., calibration=False, photo=False)
ctx.hold_kind = decide_hold(...)
if photo:                                    # before holds: no hold screen replaces the kept image
    return run_photo_keep_cycle(ctx)
if ctx.hold_kind is not None: return run_hold_cycle(ctx)
...

def run_photo_keep_cycle(ctx):
    """No ADS-B request and no panel write: the frame keeps the image it shows.
    Records the heartbeat and the battery-low latch like the calibration cycle."""
    update_battery_low(ctx)
    ctx.source_fault = _last_source_fault(ctx.state_dir)
    ctx.now_iso = history_db.utc_now_iso()
    _record_history(ctx.state_dir, None, None, None, None, ctx.tracked_runway_id,
                    ctx.source_fault, False, ctx.now_iso, wake_interval_s=ctx.effective_wake_interval_s)
    state_store.persist_poll_state_if_changed(ctx.state_dir, ctx.poll_state, ctx.poll_state_baseline)
    return {"flight": None, "state": "photo", "panel_changed": False, ...same keys as cycle_result...}
```
Why this shape [VERIFIED: codebase]:
- `run_once` is only called by the fleet loop (`grep run_once(` finds no other caller), which already passes `calibration=True` the same way.
- `run_hold_cycle` comment: the heartbeat is "Not optional: advances META_LAST_PIPELINE_RUN, or a long hold would make the companion Health page raise a false staleness anomaly" (`server/poll_cycle.py:769`). Excluding Photo frames before `run_once` would turn them "Needs attention" in the Console after 15 min.
- `battery_low_active` in `poll_state.json` gates firmware offers in byos (`read_battery_low_active`, `byos_server.py:464`); `update_battery_low` keeps it honest.
- byos `_handle_display` reads `panel.bin`, hashes it and publishes `/img/<id>/<hash>.bin` (`byos_server.py:1320-1345`): unchanged bytes ⇒ unchanged `image_hash` ⇒ firmware hash-skip ⇒ no redraw, no battery cost.
- Placing the branch before `decide_hold`'s use honours D-05 literally (no display-off, quiet-hours or battery-empty screen replaces the kept image). It also bypasses the calibration branch — see Open Question 2.

### Pattern 5: Companion — one profile fact per request, one gate

- `device_scope.Device` gains a trailing field `frame_profile` with default `"plane"` (namedtuple `defaults=`; keep existing positional construction working). `_fleet_rows` returns `(rows, margins, profiles)`; `_device_from_row` sets it. Every path (`load_devices`, `load_devices_for`, `personal_frames_for`, `find_device`) already goes through `_fleet_rows` [VERIFIED: `companion/device_scope.py:79-215`]. A failed profile read ⇒ `{}` ⇒ plane (fail-safe, matches D-04).
- Name it `frame_profile` everywhere in the companion; `device_scope.profile_for(device)` already means the **hardware** profile (`device_scope.py:256`). Do not rename that.
- `companion/routes.py`: one table of plane-only keys, e.g.
  - pages: `GET` of `FLIGHTS_ROUTE`, `AIRLINES_ROUTE`, `DETECTION_ROUTE`, `DISPLAY_ROUTE` and every `config_page.PERSONALISATION_ROUTES` view (special looks, calendar, arrivals, …), `SETTINGS_ROUTE` (it redirects to Display);
  - writes: `POST DETECTION_ROUTE`, `POST RULES_ADD_ROUTE`, `POST RULES_DELETE_*`, `POST CALENDAR_CONNECT_ROUTE`, `POST CALENDAR_DISCONNECT_ROUTE`, and `POST SETTINGS_ROUTE` **only when the sanitised scope is the display scope** (the Console frame page also posts `/settings` with `scope=device` for wake interval / image refresh / LED; those must keep working for a Photo frame — `user_view.sanitise_settings_form`, `companion/app.py:934`);
  - wizard place/style/colour routes: see Open Question 1.
- Gate in `DeviceDispatchMixin._dispatch_for_device` after `set_request_scope` and before the handler: if the device's `frame_profile` is photo (use `effective_mode`, so a Both frame in plane mode is untouched) and the route key is plane-only ⇒ GET: `303` to `device_scope.scoped(HOME_ROUTE)`; POST: `303` to Home with nothing written. Applies to every principal in the personal space (owner, co-manager, admin viewing that frame), never to Console routes (they are not in the key set).
- `ui/nav._personal_routes(pages)`: when `device_scope.current_device()` is photo, keep only `HOME_ROUTE`. Because `space_destinations`, the sidebar and the phone bar all go through `_personal_routes(_PERSONAL_PAGES)` [VERIFIED: `nav.py:152, 307, 416, 691`], they cannot disagree.
- Home (`home_page.render`): one `if photo:` that swaps `home_flight_card.card_html(...)` for `home_photo_card.card_html(ctx)` and drops `place_pill_html`, `_stats_html` and `recent_strip_html`, and skips `_read_history`'s flight/stat reads (battery still read). Home already has 333 lines; keep `render()` under 80 lines by extracting the plane middle into a helper. The quiet-hours dialog body takes the Location link as `detection_href`; pass `None` for a Photo frame and let `quiet_hours_dialog_body_html` print "Time zone: {zone}." without the link (UI-SPEC Surface 3).
- `home_pills.pills_html` takes `place` / `place_href`; add a way to omit the place pill (e.g. `place_href=None`).

### Pattern 6: Console Profile row and action

- Route: `route_types.Route("POST", PrefixSuffix("/fleet/frames/", "/profile"), handle_profile, ADMIN_ONLY, csrf=True)` in a new `companion/console/profile.py` (lifecycle.py is 530 lines). Handler shape = `lifecycle._frame_option`: shape-check `d_[0-9a-f]{8}` before lookup; `fleet_db.get_device`; read exactly one `profile` field (refuse repeated names, `h.form_has_repeated_names()`); `frame_profile.set_profile`; on unchanged value redirect with no toast; on success `/fleet?frame=<id>` + `tab=settings` focus + flash "Profile changed"; `ValueError`/`sqlite3.Error` ⇒ `lifecycle._failed(...)` with action `frame.profile` (audits outcome `failed`). No busy guard needed: it is a meta write and the poll reads it on the next cycle.
- Access matrix: add `("POST", "/fleet/frames/{}/profile"): "admin-only"` and its `SAMPLES` entry to `test-support/matrix_rows_lifecycle.py`; the completeness test names any missing row [VERIFIED: `companion/test_access_matrix.py:295`].
- Markup: three native `<input type="radio" name="profile">` inside a `<form method="post" action="/fleet/frames/<id>/profile">` with `<label>` tiles (`segmented_radios_html` already renders visually-hidden radios with label segments [VERIFIED: `companion/ui/segmented.py:27`]). Native radios give arrow-key movement, a real radiogroup and the no-script post for free; the UI-SPEC mock used `button role="radio"`, which is the same accessible contract. Script: on `change`, open the compact confirmation (`ui.modal`), Cancel/Escape restores the stored radio, "Change profile" submits the form. Stored value goes in `data-stored`.
- `fleet_view.frame_html`: the row is the first item of the Settings tiles block, own form, before `config_page.render(..., SCOPE_DEVICE, embedded=True)`. Pending frame page: a read-only State row "Profile · Photo". Retired: nothing.
- Audit page: `ACTION_LABELS["frame.profile"]`, and a detail line "old → new" with translated profile names; Prepare row shows "Profile: Photo" when the detail has `profile`.

### Anti-Patterns to Avoid
- **A `devices` column or a schema step:** the previous release would refuse `fleet.db` (`FleetDbTooNew`) and a pending frame has no `devices` row. Use the meta key. [CITED: research/ARCHITECTURE.md Anti-Pattern 4]
- **Skipping Photo frames before `run_once`:** loses the heartbeat ⇒ false "Needs attention" (Pattern 4).
- **Adding `display_mode` to `RENDER_INPUT_KEYS` now:** changes every frame's redraw signature (Pitfall 1).
- **Hiding without refusing:** a hidden nav entry with an open route violates success criterion 3/4; the gate must be server-side.
- **Deleting plane settings on a switch to Photo:** D-09; `set_profile` touches only its meta row.
- **Putting `profile` in the shared reset field sets:** the Reset page would start requiring a field it has no control for.
- **Calling the new thing `profile` bare** in companion code next to `profile_for()` / `HardwareProfile`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Per-MAC persistent property | new table/column/JSON file | `fleet_db.meta_get/meta_set` + `frame_calibration` shape | survives claim/Reset/retire; no schema step |
| Atomic write + audit | ad-hoc commit | `fleet_db.transaction` / `_atomic` + `fleet_db.audit_append` | same transaction, same audit format |
| Admin-only CSRF route | custom auth checks | `route_types.ADMIN_ONLY`, `csrf=True`, access matrix row | default-deny dispatcher already enforces it |
| Confirmation dialog | new modal | `companion/ui/modal.py` compact pattern (Tools section, Reassign) | Escape/focus/labelled dialog already handled |
| Tiles radiogroup | custom ARIA widget | native radios via `ui/segmented.py` + `--seg-*` tokens | keyboard and no-script behaviour native |
| Toast after redirect | inline banner | `console_flash.register_flash` / `queue_flash` | the Console's one flash path |
| Hiding nav entries | per-template ifs | `_personal_routes` filter | one table feeds sidebar and bar |
| Empty Home card | new card | `home_flight_card` markup + `.preview-frame` | UI-SPEC B2 reuses it |

## Runtime State Inventory

Not a rename phase, but it adds state that other processes read:

| Category | Items Found | Action Required |
|----------|-------------|-----------------|
| Stored data | New `fleet.db` meta rows `frame_profile:<mac>`; existing frames have none (read as plane). New optional `device_config.json` key `display_mode` (written only when `"photo"`; nothing writes it in this phase) | Code only; no data migration. Document both in `ARCHITECTURE.md` persistent-state table (row at line ~1426) and `deploy/README.md` next to `frame_window:` |
| Live service config | none | none |
| OS-registered state | none (systemd units unchanged) | none |
| Secrets/env vars | none | none |
| Build artifacts | none | none |

Backup: `fleet.db` is already in the nightly backup; the new meta rows ride along. [VERIFIED: ARCHITECTURE.md state map marks fleet.db backed up]

## Common Pitfalls

### Pitfall 1: A new render-input key releases every frame's redraw hold at deploy
**What goes wrong:** `redraw_policy.settings_signature` hashes `{key: device_cfg.get(key) for key in RENDER_INPUT_KEYS}`. Adding `display_mode` (which `load_device_config` would return as `"plane"`) changes the JSON, so `settings_changed()` is true for every frame on the first cycle after the deploy and `_redraw_blocked` lets a queued flight replace the picture before its redraw period (`server/poll_cycle.py:547-563`). A burst of `blit ok` across the fleet: Pitfall 11's warning sign.
**How to avoid:** leave `RENDER_INPUT_KEYS` unchanged in Phase 88 (no writer exists, a Both frame stays plane). Phase 91 adds it, and then only as a key that is omitted from the inputs while at its default. Add a test: the settings signature of every existing config fixture is unchanged.

### Pitfall 2: `load_device_config` drops unknown keys on the next save
**What goes wrong:** the loader returns only registry keys and `save_device_config` rewrites the file from that dict [VERIFIED: docstring `device_config.py:289-310`]. A `display_mode` stored by hand or by a later release disappears at the owner's next style save.
**How to avoid:** if `display_mode` is added, add it to `load_device_config` (normalised, default `"plane"`), carry it forward in `_merged_config`, write it only when `"photo"`. Do **not** add a `display_mode` parameter to `save_device_config` callers in the companion. Update the "seventeen keys" docstring/tests.

### Pitfall 3: Reset shares the prepare field sets
**What goes wrong:** `reset.py` imports `COMMIT_REQUIRED`/`COMMIT_FIELDS` from `prepare.py`. Making `profile` required there breaks every factory reset (400 after the flash).
**How to avoid:** prepare-only sets (Pattern 3); a Reset test asserting a commit without `profile` still succeeds and leaves the stored profile unchanged.

### Pitfall 4: A page cached from the previous release commits without `profile`
**What goes wrong:** during the deploy an admin mid-preparation posts the old field set; the new server refuses it after the chip was flashed.
**How to avoid:** accept the refusal (D-02 makes the choice mandatory) but make it recoverable: the existing "Not prepared … Try again" path re-runs the commit only after the page reloads. Mention in the deploy note; one admin, low risk. Do not default to plane on the server — that would silently defeat D-02.

### Pitfall 5: Gating `POST /settings` breaks the Console for Photo frames
**What goes wrong:** `/settings` serves both the owner's style form (display scope) and the Console's device form (wake interval, image refresh, LED). A blanket refusal blocks the admin.
**How to avoid:** refuse only a display-scope save for a Photo frame (Pattern 5). Test: admin `scope=device` wake-interval save on a Photo frame succeeds; owner style save on the same frame is refused and the file is byte-identical.

### Pitfall 6: The calibration screen on a Photo frame
**What goes wrong:** with the photo-keep branch first, a calibration request on a Photo frame is never drawn, while byos caps the frame's sleep at 60 s for up to `REQUEST_LIMIT_S` (wake max + 30 min) (`byos_calibration.capped_sleep_s`) — wasted battery. If calibration runs first instead, the calibration screen stays on the panel after the record ends (the photo-keep branch never repaints).
**How to avoid:** pick one (Open Question 2). Recommended: refuse calibration start on a frame whose effective mode is photo in this phase (Console row disabled with its reason, `calibration.py` refusal like `_HOLD_REFUSALS`), and let Phase 90 re-enable it with the photo render that repaints.

### Pitfall 7: Naming collision with the hardware "profile"
`hardware.HardwareProfile`, `run_once(profile=...)`, `FleetDevice` `_cycle_profile_kwargs`, `device_scope.profile_for`, `frame_calibration._Frame.profile` all mean hardware. Use `frame_profile` (module, field, meta prefix) and `photo` (bool) / `mode` in signatures.

### Pitfall 8: Byte-identical promise for existing frames
Anything that changes the plane path for a frame with no meta row breaks PROF-04. The fleet loop must pass **no new kwarg** to `run_once` for plane frames (only `photo=True` when photo), `load_device_config` must not change any stored file, and nav/Home for a Plane or Both frame must be the same HTML as before.

### Pitfall 9: Overlap with Phase 87 (draft PR 1178)
PR 1178 touches `pyproject.toml` (mypy `files` list), `.github/workflows/ci.yml`, `CONTRIBUTING.md`, `scripts/check_image_files.py`, `scripts/data/image_files.json`, `server/photo/*`, `test-support/photo_synthetic.py` and the v1-4 `ROADMAP.md`/`STATE.md` [VERIFIED: `gh api repos/.../pulls/1178/files`]. Phase 88's only shared file is `pyproject.toml` (one added line in `files`): expect a trivial merge conflict; add the line in alphabetical/locality order next to `server/frame_calibration.py` to keep it apart from the photo lines. Phase 88 must not import `server.photo`.

## Code Examples

Fleet read, the `fleet_windows` shape (`server/frame_calibration.py:222`):
```python
def fleet_profiles(conn: sqlite3.Connection) -> dict[str, str]:
    """Every stored profile by MAC, from one query. Rows with a malformed MAC
    or an unknown value are left out, so those frames read as plane."""
    rows = conn.execute(
        "SELECT key, value FROM meta WHERE substr(key, 1, ?) = ?",
        (len(PROFILE_META_PREFIX), PROFILE_META_PREFIX)).fetchall()
    found: dict[str, str] = {}
    for row in rows:
        mac = str(row["key"])[len(PROFILE_META_PREFIX):]
        if fleet_db.is_mac(mac) and row["value"] in PROFILES:
            found[mac] = str(row["value"])
    return found
```

Audited change, the `save_margins` shape (`server/frame_calibration.py:118`):
```python
def set_profile(conn, actor, mac, profile):
    if profile not in PROFILES:
        raise ValueError("unknown frame profile")
    with _atomic(conn):
        frame = _frame_for(conn, mac)          # registered, else pending, else None
        if frame is None:
            return None
        stored = fleet_db.meta_get(conn, PROFILE_META_PREFIX + mac)
        old = stored if stored in PROFILES else None
        if normalise_profile(old) == profile and old is not None:
            return Change(old, profile)        # no write, no audit row
        fleet_db.meta_set(conn, PROFILE_META_PREFIX + mac, profile)
        fleet_db.audit_append(conn, actor, ACTION_PROFILE, frame.target_type,
                              frame.target_id, "ok", {"old": old, "new": profile})
    return Change(old, profile)
```
Note: a frame with no row that is "changed" to `plane` should be a no-op too (it already reads as plane): compare `normalise_profile(old) == profile` and skip; whether to still store the explicit row is a planner choice — recommended: skip (no audit noise, no visible change).

## State of the Art

| Old | Current | Impact |
|-----|---------|--------|
| Every frame plane-only | profile per MAC, effective mode | All new photo work (89-93) keys off `frame_profile.effective_mode` |
| Held frames = battery/display/quiet/no-location/calibration | + photo-mode frames (no zone) | `ZonePlan.held` already costs no request |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Admins will not hand a Photo-profile frame to a real owner before Phase 90/93, so the white seeded panel of a brand-new Photo frame and the plane wizard steps are acceptable for now | Open Questions 1, 3 | A tester sees a blank frame and a place step; owner confirms |
| A2 | No busy guard is needed for a profile change (meta write only) | Pattern 6 | If the owner wants "Frame is busy" parity with lifecycle actions, add `busy_guard` (cheap) |
| A3 | Refusing calibration on Photo frames until Phase 90 is acceptable | Pitfall 6 | Owner wanted to calibrate a Photo frame now; alternative is calibration-first with the screen staying until Phase 90 |

## Open Questions (RESOLVED)

1. **Wizard for a newly claimed Photo frame.** `companion/wizard/steps.py` has place, style and colour steps; `wizard_flow.unless_open` wraps Home. A Photo frame claimed in this phase would walk through plane steps (Pitfall 11: "A Photo-profile frame can still reach the place step"). Recommendation: treat place/style/colour as done for a frame whose effective mode is photo (State gains a `photo` flag) so the wizard goes name → frame name → ready; Phase 93 adds the photo path. Alternative: leave the wizard alone and rely on A1. Planner should pick one explicitly; the first is ~20 lines.
   **RESOLVED:** the wizard counts the place, style and colour steps as done for a Photo frame (plan 06 Task 3): name → frame name → ready.
2. **Order of the photo-keep branch vs calibration and holds.** Recommended: photo-keep before holds and calibration, plus refusing calibration start on Photo frames (Pitfall 6). Confirm with owner if calibrating a Photo frame now matters.
   **RESOLVED:** photo-keep runs before holds and calibration; the calibration screen is refused for Photo frames until Phase 90 (plan 03 Task 2), and switching a frame to Photo is refused while a calibration record is active (plan 03 Task 1).
3. **"Les deux" user choice.** The coordinator's thread shows the owner asking whether a Both user could choose ("je pensais qu'on s'était dit qu'un utilisateur « les deux » pouvait choisir"). In the locked decisions that switch is PROF-03, Phase 91 (D-08). Phase 88 should keep the model ready (`display_mode`, `may_choose_mode`) but ship no switch; the coordinator should confirm this with the owner before planning finalises.
   **RESOLVED:** the Both user's switch is Phase 91 (PROF-03); the owner confirmed it (D-12). Phase 88 ships the model only, no switch.
4. **Brand-new Photo frame panel.** `device_dirs.provision_device_dir` seeds a white `panel.bin`; with no poll render, a new Photo frame shows white (or the wizard's "continue on your phone" screen while the wizard is open) until Phase 90. Matches D-05's "no placeholder"; flagged so nobody is surprised.
   **RESOLVED:** accepted per D-05: a new Photo frame shows a white panel until Phase 90.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| python3 | everything | ✓ | 3.13.18 (CI/prod 3.14) | — |
| pytest | tests | ✓ | 9.1.1 | — |
| pytest-socket, pytest-xdist, pytest-cov | `pyproject.toml` addopts / runner | ✗ in this container | — | `pip install -r server/requirements-dev.txt` |
| pytest-playwright + Chromium | companion browser tests (Prepare gating, tiles dialog, nav at 390px) | ✗ in this container | — | install dev reqs + `python3 -m playwright install chromium`; CI fails on a missing browser |
| Pillow | golden renders | ✓ | 13.0.0 | — |

**Missing dependencies with no fallback:** none (all installable from the locked dev requirements).

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9 + pytest-xdist + pytest-cov + pytest-socket (loopback only) + pytest-playwright |
| Config file | `pyproject.toml` (`[tool.pytest.ini_options]`, `addopts`, coverage `fail_under`) |
| Quick run command | `python3 -m pytest -q server/test_frame_profile.py server/polling/test_fleet_cycle.py server/test_fleet_ops_prepare.py companion/test_console_profile.py companion/test_photo_frame_companion.py` |
| Full suite command | `./scripts/run-all-tests.sh` (plus `ruff check .`, `mypy`, `python3 scripts/check_function_size.py …`, `python3 scripts/check_comment_history.py check`) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PROF-01 | `normalise_profile`, `fleet_profiles`, `set_profile` (write + one audit row; no-op writes nothing; unknown value refused; pending frame target) | unit | `pytest server/test_frame_profile.py -x` | ❌ Wave 0 |
| PROF-01 | `prepare_commit(profile=...)` stores meta in the commit transaction, audit detail has `profile`; refused commit writes no meta; Reset keeps the stored profile and refuses a `profile` arg | unit | `pytest server/test_fleet_ops_prepare.py -x` | ✅ extend |
| PROF-01 | Prepare commit route: missing/unknown `profile` ⇒ 400 profile refusal, nothing written; reset commit without `profile` still 200 | integration (HTTP) | `pytest companion/test_prepare_routes.py companion/test_reset_page.py -x` | ✅ extend |
| PROF-01 | Served step 1 has `#prepare-profile` with "Choose…" selected and no other `selected`; Reset page has no Profile field | served HTML | `pytest companion/test_prepare_page.py -x` | ✅ extend |
| PROF-01 | Browser: Continue disabled until a profile is chosen; collapsed line names the profile; "Prepare the next frame" resets to Choose…; commit payload carries `profile` | browser (fake ESP32) | `pytest companion/test_console_prepare.py -x` (uses `test-support/frame_prep_browser_support.py`, `fake_esp32s3.js`) | ✅ extend |
| PROF-01 | `POST /fleet/frames/<id>/profile`: admin changes, one audit row, toast; same value no row; owner / co-manager / user ⇒ 404 (matrix); bad id ⇒ Frame not found; missing csrf ⇒ 403 | integration + matrix | `pytest companion/test_console_profile.py companion/test_access_matrix.py -x` | ❌ Wave 0 / ✅ matrix row |
| PROF-01 | Frame page: Profile row first in Settings, Plane checked for a frame with no row, Both tile carries the testers hint; Activity shows "Profile changed" with old → new in EN and FR | served HTML | `pytest companion/test_console_profile.py -x` | ❌ Wave 0 |
| PROF-01 | Browser: tile change opens the dialog; Cancel/Escape restores the stored tile and posts nothing; confirm posts; 390px row with no horizontal scroll, Light/Dark contrast 4.5:1 | browser | `pytest companion/test_console_profile_browser.py -x` | ❌ Wave 0 |
| PROF-02 | No mode control in any served page for Plane/Photo/Both frames (owner, co-manager) | served HTML | `pytest companion/test_photo_frame_companion.py -x` | ❌ Wave 0 |
| PROF-02 | Forged `display_mode=photo` on `/settings`, `/frame-settings`, `/detection` from owner/co-manager of a Plane, Photo and Both frame ⇒ `device_config.json` byte-identical, effective mode unchanged | integration | same file | ❌ Wave 0 |
| PROF-02 / SC4 | Photo frame: nav lists Home (+ Account/More) only, EN and FR; GET Flights/Airlines/Display(+views)/Detection ⇒ 303 to the frame's Home; POST detection/style/rules/calendar ⇒ refused, file unchanged; admin `scope=device` settings save still works | integration | same file | ❌ Wave 0 |
| PROF-02 / SC4 | Photo frame Home: empty card B2 (mat, "Photos" pill, coming-soon line), no place pill, no stats, no recent strip; quiet-hours sentence without Location link | served HTML | same file | ❌ Wave 0 |
| SC4 | Fleet cycle: photo frame lands in `plan.held`, no fetch, runner called with `photo=True`; plane/no-row frame runner kwargs unchanged; profile read failure ⇒ plane | unit | `pytest server/polling/test_fleet_cycle.py -x` | ✅ extend |
| SC4 / D-05 | `run_once(photo=True)`: `panel.bin` bytes and mtime unchanged, no ADS-B call, `META_LAST_PIPELINE_RUN` advanced, `battery_low_active` updated, works under display-off/quiet/battery-empty | unit | `pytest server/test_poll_cycle_photo_keep.py -x` | ❌ Wave 0 |
| D-05 | byos serves the same `image_hash` before and after a switch to Photo across two display calls | integration | `pytest stub-server/test_byos_photo_frame.py -x` | ❌ Wave 0 |
| PROF-04 | Golden plane renders unchanged; `stub-server/test_measured_fields_freeze.py` unchanged; redraw settings signature of existing config fixtures unchanged; `device_config.json` of existing fixtures not rewritten | regression | `pytest server/test_golden_render.py server/test_golden_giant_render.py stub-server/test_measured_fields_freeze.py -x` + new signature test | ✅ / ❌ one new |
| PROF-04 | Plane frame (no row) and Both frame: Home and nav HTML identical to the pre-change render (snapshot via `test-support/companion_render_snapshot.py`) | served HTML | `pytest companion/test_photo_frame_companion.py -k plane_unchanged` | ❌ Wave 0 |
| D-09 | Switch Plane→Photo→Plane keeps `device_config.json` byte-identical and `history.db` untouched | integration | `pytest companion/test_console_profile.py -k keeps_settings` | ❌ Wave 0 |
| gates | import boundary: `server.frame_profile` imports stdlib + `fleet_db` only (extend `server/test_import_boundaries.py`); mypy on `server/frame_profile.py`; i18n completeness; comment-history; function size | static | `./scripts/run-all-tests.sh`, `mypy`, `python3 scripts/check_comment_history.py check` | ✅ extend |

### Sampling Rate
- **Per task commit:** the quick run command above (plus the file under change).
- **Per wave merge:** `./scripts/run-all-tests.sh` (browser group included: `SKYPANE_REQUIRE_BROWSER=1`).
- **Phase gate:** full suite green, ruff, mypy, function-size and comment-history clean before `/gsd-verify-work`.

### Wave 0 Gaps
- [ ] `server/test_frame_profile.py` — module contract (PROF-01)
- [ ] `server/test_poll_cycle_photo_keep.py` — D-05 keep cycle
- [ ] `stub-server/test_byos_photo_frame.py` — same hash served
- [ ] `companion/test_console_profile.py` (+ `_browser.py`) — frame page row, route, audit, dialog
- [ ] `companion/test_photo_frame_companion.py` — nav, gate, Home B2, forged mode, plane-unchanged snapshots
- [ ] test-support fixture: a helper that sets `frame_profile:<mac>` for a seeded frame (beside `test-support/frame_prep_calibration_support.py`, which already seeds `frame_window:`)
- [ ] matrix row in `test-support/matrix_rows_lifecycle.py`
- [ ] dev requirements installed in the executor's environment (see Environment Availability)

## Security Domain

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (existing Auth0 session) | — |
| V3 Session Management | yes (CSRF on the new POST) | `csrf=True` on the Route; dispatcher `auth.csrf_ok` |
| V4 Access Control | yes | `ADMIN_ONLY` route + access-matrix row; profile gate refuses plane-only writes server-side; owner/co-manager have no profile/mode write path |
| V5 Input Validation | yes | allow-list of field names (`read_fields` style), `profile in PROFILES`, device id regex before lookup, repeated-name refusal |
| V6 Cryptography | no | — |

| Threat | STRIDE | Mitigation |
|--------|--------|------------|
| Owner forges a profile or mode change | Elevation of privilege | Route is ADMIN_ONLY (404 for users); no companion writer of `display_mode`; forged fields ignored; tests assert byte-identical config |
| Owner reaches hidden plane pages by URL | Tampering | 303 gate in `_dispatch_for_device`; POSTs refused with no write |
| Admin CSRF | Spoofing | `csrf=True`; Origin gate already on every POST |
| Audit gaps | Repudiation | one `frame.profile` row per effective change (and `failed` rows), profile in the `frame.prepare` detail |
| MAC leakage | Information disclosure | MAC stays a meta key; never rendered in the companion (`Device` never carries a MAC; keep it so) |

## Sources

### Primary (HIGH confidence — code read in this session)
- `server/frame_calibration.py`, `server/fleet_ops.py` (730-1350), `server/fleet_db.py` (meta, audit, categories), `server/device_config.py`, `server/redraw_policy.py`, `server/poll_cycle.py` (`run_once`, `run_calibration_cycle`, `run_hold_cycle`, `_redraw_blocked`, `peek_hold`), `server/polling/fleet_cycle.py`, `server/device_dirs.py`
- `stub-server/byos_server.py` (`_handle_display`, `_wizard_screen`), `stub-server/byos_identity.py`, `stub-server/byos_calibration.py`
- `companion/app.py` (`_dispatch`, `_effective_access`, `_handle_settings_post`), `companion/device_dispatch.py`, `companion/device_scope.py`, `companion/routes.py`, `companion/route_types.py`, `companion/access.py`, `companion/ui/nav.py`, `companion/ui/segmented.py`, `companion/user_view.py`, `companion/health_signals.py`, `companion/pages/home_page.py`, `home_flight_card.py`, `home_pills.py`, `companion/settings/quiet_hours.py`, `companion/console/{lifecycle,calibration,prepare,reset,routes,fleet_view}.py`, `companion/static/frame-prep/app.js`, `companion/wizard/steps.py`, `companion/pages/audit_page.py`
- `companion/test_access_matrix.py`, `test-support/matrix_rows_lifecycle.py`, `server/test_import_boundaries.py`, `server/test_golden_render.py`, `scripts/check_function_size.py`, `scripts/check_comment_history.py`, `pyproject.toml`
- PR 1178 file list via `gh api repos/florianlepont/skypane/pulls/1178/files`

### Secondary
- `.planning/workstreams/v1-4/research/{ARCHITECTURE,PITFALLS,SUMMARY}.md` (Pattern 1, Anti-Pattern 4, Pitfall 11), `88-CONTEXT.md`, `88-UI-SPEC.md`, `ROADMAP.md`, `REQUIREMENTS.md`, root `ARCHITECTURE.md`

## Metadata

**Confidence breakdown:**
- Storage and audit model: HIGH — direct copy of a shipped pattern.
- Poll gating and heartbeat: HIGH — traced through `run_once`, `health_signals` thresholds and byos hashing.
- Companion gate and nav: HIGH for the mechanism; MEDIUM for the exact plane-only route list (planner should enumerate `config_page.PERSONALISATION_ROUTES` and the wizard routes when writing the table).
- Wizard and calibration behaviour for Photo frames: MEDIUM — owner decisions pending (Open Questions 1-2).

**Research date:** 2026-12-19
**Valid until:** until Phase 87 (PR 1178) or a v1.3 audit fix lands on `poll_cycle.py`, `fleet_cycle.py`, `device_scope.py` or `nav.py`; re-check line references then.
