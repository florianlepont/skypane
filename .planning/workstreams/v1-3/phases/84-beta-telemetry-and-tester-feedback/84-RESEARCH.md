# Phase 84: Beta Telemetry and Tester Feedback - Research

**Researched:** 2026-12-17
**Domain:** stdlib Python companion (Console read models, one form, CSV download) over fleet.db / per-frame history.db
**Confidence:** HIGH on the code map and the data available; MEDIUM on the "expected check-ins" definition (history of display-off and quiet hours is only partly stored); LOW on update counts per period (see Open Questions)
**Claim tags:** `[VERIFIED: codebase]` = read in this repo this session; `[ASSUMED]` = my judgement, needs the planner's or owner's confirmation. No external library is involved, so there is no web or registry research.

## Summary

Everything the phase needs already exists as stored data, except two gaps. The work is mostly read models and markup over `history.db` (per frame) and one new pair of tables in `fleet.db` (feedback, invitation dismissals).

1. **Telemetry counts come from data that is already stored.** Check-ins = `device_health` rows; the cadence in force = `wake_epochs` (the log of the effective wake interval, which already includes display-off and battery-critical); crashes and failed wakes = `device_events`; redraws and failed-wake outcomes = `device_health.prev_redraw` / `prev_outcome`; Wi-Fi failures = `diag_wifi_reason`; battery per day = `history_db.daily_battery_averages` + `battery.percent`. Quiet hours are **not** stored historically: only the current `device_config` window, applied to the whole period (documented approximation).
2. **Gap 1 - update results per period.** The server keeps only the latest result per frame (`policy.last_result`) and the last 50 result/offer events per frame in `firmware/device_report.json`. A count "2 succeeded, 1 failed" over 24 h / 7 days is derivable only from those 50 events. Recommended: read those events, deduplicated by `(token, version)`; flagged LOW confidence.
3. **Gap 2 - nothing about missed check-ins in a row is stored.** It is computed at read time from the last check-in and `wake.next_wake_status()`, which `pairing.frame_signals()` already calls for every live Fleet row.
4. **Feedback lives in `fleet.db`** (new schema step 8, expand-only), so `account_deletion` / `delete_user_guarded` can remove it with the author. The nightly 12-month prune goes into `server/history_maintenance.py::run()` as one extra step (that unit already writes under `/opt/skypane/state`, where `fleet.db` lives).
5. **The Console list and detail, the sidebar unread count, the Fleet "À surveiller" group and the period choice are new markup on proven helpers** (`ui/groups.row`, `ui/entity_list.row_menu_html`, `audit_page` pager and day-heading pattern, `FleetRow` NamedTuple with defaults, `modal.dialog_html` variant `sheet`, `result_dialog_html`).

**Primary recommendation:** build three markup-free read modules (period summary, attention reasons, feedback store) first, with tests on seeded `history.db` / `fleet.db`; then wire them into the existing pages. Keep every counting rule in one function so the Diagnostic section, the Fleet list and the health CSV cannot disagree.

## User Constraints (from CONTEXT.md)

Copied verbatim from `84-CONTEXT.md` (locked; they override the roadmap text where they differ).

### Locked Decisions

#### Feedback form (tester side)
- **D-01:** No photo for the beta. The feedback is a free text only.
- **D-02:** No rating either (no faces, no stars): the owner chose free text alone.
- **D-03:** Entry points: a "Donner mon avis" / "Give feedback" pill on the frame's
  Home page (next to Réglages, Écran, Heures calmes, Lieu), plus a one-time,
  dismissible invitation on Home 7 days after the frame's setup. Once dismissed or
  once feedback was sent, the invitation does not come back.
- **D-04:** Owner AND co-managers of a frame may send feedback on it. The Console
  shows who sent it.
- **D-05:** After sending, the tester sees a thank-you state only. There is no list
  of one's past feedback and no status shown to the tester.
- **D-06:** The frame's state at the moment of sending is attached by the server,
  never typed by the tester: at least the frame, the sender, battery level, last
  check-in, firmware version and the recent Diagnostic problems. Never an SSID,
  BSSID, IP or location (DIAG-02).
- **D-07:** English and French, like every companion string (`companion/i18n_fr/`).

#### Frame health and fleet ranking (Console)
- **D-08:** No new "Health" view. The existing **Diagnostic** section of a frame's
  Console page (`companion/pages/diag_card.py`) is enriched: a period choice
  (24 h / 7 days / since delivery) and counts over that period: check-ins received
  vs expected, crashes, failed wakes, Wi-Fi failures, update results, redraws. The
  battery stays on its own Battery page.
- **D-09:** "Since delivery" starts at the frame's first check-in after setup and
  is capped by the 90-day detailed retention.
- **D-10:** The Fleet list gets an "À surveiller" / "Needs attention" group at the
  top; each frame in it shows its reason in one line (e.g. "3 contacts manqués").
  Those frames do not also appear under "En service".
- **D-11:** Thresholds (fixed in code, not settable in the Console):
  2 missed check-ins in a row; battery below 20 % or dropping more than
  5 points per day; at least one crash or failed wake in the last 24 h; a failed
  update. Thresholds will be tuned later from field data.

#### Feedback in the Console
- **D-12:** A new sidebar entry "Retours" / "Feedback" with the number of unread
  items. The list is the only place feedback appears (nothing on the frame page);
  it can be filtered by frame.
- **D-13:** Three states: Unread, Read (set automatically when the owner opens an
  item), Done (set by the owner). The owner is notified in the Console only, no
  e-mail.

#### Export and privacy
- **D-14:** CSV download from the Console, two files: health per frame per day, and
  the feedback list (with its attached state). Admin session only, audited like the
  existing battery-history download.
- **D-15:** Feedback is kept 12 months, removed by the nightly job, and deleted at
  once with its author's account (Phase 86 deletion path).
- **D-16:** `/frame-data` and `COMPLIANCE.md` describe the feedback, what is
  attached, retention and who sees it, in English and French. The CNIL/GDPR
  reading of telemetry and feedback about other households stays the owner's: the
  phase records its outcome, it does not replace it.

#### Process
- **D-17:** Mockups as images (phone and desktop, light and dark where colours
  change) for every new page, pill, invitation and Console view, approved by the
  owner before any UI code (`/gsd-ui-phase 84`).

### Claude's Discretion
- Exact wording of the pill, invitation and thank-you state (short, no emoji).
- Text length limit and anti-abuse limits on feedback (rate limit per user).
- Which already-sent telemetry fields stay unread, as long as TEL-02's list of
  "left out by choice" is written down.
- Storage location of feedback (fleet.db table is the expected fit, since it must
  follow account deletion).
- CSV column set and file names.

### Deferred Ideas (OUT OF SCOPE)
- **App usage measurement** (pages opened, buttons used). Asked by the owner on 2026-12-17, deferred to v1.5. A minimal version would be cookie-less, server-side daily counters with no per-person tracking; per-tester click tracking would need consent and a new privacy reading.
- Short bounded frame log (LOG-01) stays in v2.
- Photo in feedback: refused for the beta, could be reconsidered after.

The approved `84-UI-SPEC.md` is also binding for the UI; its own discretion choices (1000 characters, 5 messages per person per day, counter from 900, file names, CSV columns, sidebar position after Users, `icon-message` and `icon-download`) are taken as decided. Approval of the image mockups (D-17) is still pending in the spec's sign-off: **no UI task may start before it**.

## Project Constraints (from CLAUDE.md)

- Code, identifiers, comments, docs, commit messages in English; companion UI bilingual, every user-facing string an `i18n.msg(...)` with a French entry in `companion/i18n_fr/<area>.py` (one module per page; ids are merged by `pkgutil`, a duplicate id raises at import). [VERIFIED: codebase]
- **No plan, ticket, decision, review or phase IDs in comments or docstrings** (`D-11`, `TEL-02`, `Phase 84`, `84-xx` are all forbidden; `scripts/check_comment_history.py check` runs in CI). Comments say what is not obvious and why.
- Tests assert served HTML/CSS/JS or a browser, **never source text or `.planning/`** (`companion/test_suite_guards.py`).
- Function size gate: at most 80 lines (`scripts/check_function_size.py`, over `server`, `stub-server`, `companion`, `deploy`, `scripts`, `adsb-test`, `hardware`, `test-support`, `firmware`).
- ruff (E4/E7/E9/F), mypy on the module list in `pyproject.toml` `[tool.mypy] files` (it already lists `server/fleet_db.py`, `server/fleet_db_migrations.py`, `server/account_deletion.py`, `server/wake.py`, `companion/firmware_frames.py`: new code in those files must be fully annotated); coverage floor `fail_under = 96` (whole suite); pytest-socket guard (loopback only); Playwright tests need a browser (a missing browser fails CI).
- Stdlib + Pillow + requests only: **no new dependency** (`csv`, `sqlite3`, `json`, `unicodedata` are stdlib).
- Stack: Python 3.14, systemd oneshot units, SQLite; companion is `ThreadingHTTPServer`; default-deny route table; CSRF on every POST.
- Design system (`.claude/skills/sketch-findings-skypane`): no new token/colour/radius/type size; reuse helpers; every interactive control 44px hit area; 4.5:1 text; a PR that changes `companion/pages/`, `companion/ui/` or CSS updates `references/*.md` and the "as of" line of the skill in the same PR; Console `/components/console` page is the living catalogue for Console components. The 84-UI-SPEC adds two sprite icons (`icon-message`, `icon-download`).
- GSD workflow: edits go through a GSD command (this research writes only `84-RESEARCH.md`).
- Privacy: never an SSID, BSSID, IP or location in anything stored by this phase (DIAG-02); `COMPLIANCE.md` "Frame telemetry and privacy" and `/frame-data` must stay in step with the code.

## Phase Requirements

| ID | Description | Research support |
|----|-------------|------------------|
| TEL-01 | Health per frame over a chosen period + fleet ranked by what needs attention | `companion/frame_health.py` read model (period counts) feeds `diag_card`; `companion/frame_attention.py` feeds `FleetRow.attention` and the new Fleet group. See Architecture Patterns 1, 2, 3. |
| TEL-02 | Every telemetry field is read in a view/export or left out by a recorded choice | Field inventory below (Telemetry field inventory). Mechanism: one code table `FIELD_USE` + a test that compares it with `DEVICE_HEALTH_COLUMNS + DIAG_COLUMNS` (same pattern as `frame_data_page.REPORTED_ITEMS`). |
| TEL-03 | Export of the health summary and the feedback as CSV from the Console, no SSH | Two admin-only GET routes modelled on `console/export.py`; stdlib `csv`; audit row before the first byte. Pattern 6. |
| FBK-01 | Tester sends feedback from the personal app, EN/FR, state attached automatically | Home pill + invitation + `dialog_html(variant="sheet")`, device-scoped POST (`OWNER_DEVICE`, `csrf=True`), snapshot built server-side with an allow-list. Patterns 4, 5. (Roadmap/REQ text says rating/photo: D-01/D-02 supersede.) |
| FBK-02 | Administrator sees feedback per frame and as a list, marks read or done | `/console/feedback` list + `/console/feedback/<id>` detail, POST state changes, sidebar unread count. Pattern 7. |
| FBK-03 | Feedback and new views described on `/frame-data` and in `COMPLIANCE.md`; owner's legal reading recorded | New group on `frame_data_page` tied to a retention constant; COMPLIANCE.md retention row, "Who sees what", checklist. The legal reading itself stays the owner's. |

## Architectural Responsibility Map

| Capability | Primary tier | Notes |
|------------|--------------|-------|
| Count check-ins, crashes, failed wakes, redraws, Wi-Fi failures | `history.db` readers (server layer `server/history_*`) | per-frame file; read-only, never raises into a page |
| Period summary, attention reasons, expected check-ins | companion read models (markup-free) | mirror `health_signals.py` / `diag_view.py`: plain data in, plain data out |
| Update results over a period | `server/firmware/frame_update.py` helper over `device_report.json` events | gap, see Open Questions |
| Feedback storage, rate limit, prune, deletion with the author | `server/` (fleet.db) | `fleet_db` is mypy-typed: annotate |
| Feedback form, thank-you, invitation, pill | companion personal pages | no firmware change |
| Retours list/detail, sidebar count, Fleet group, CSV links | companion Console, admin only | default-deny route table + access matrix rows |
| 12-month prune | `server/history_maintenance.py::run()` (nightly oneshot) | one extra step on `fleet.db`, not per frame |
| Disclosure | `companion/pages/frame_data_page.py`, `COMPLIANCE.md` | tied to constants by tests |

## Standard Stack

No new library. Use what the repo already uses:

| Need | Use | Where it exists today |
|------|-----|-----------------------|
| CSV writing | stdlib `csv.writer(io.StringIO(), lineterminator="\r\n")` | none yet in companion/server (only scripts); no helper to reuse |
| Storage | `sqlite3` via `fleet_db.connect(state_dir)` + `fleet_db.transaction(conn)` | `server/fleet_db.py` |
| Schema change | a new step in `server/fleet_db_migrations.py` (`_migrate_v8`, `_STEP_DETAILS` entry, appended to `MIGRATIONS`) | steps v1..v7 [VERIFIED: codebase] |
| Row list / menu | `ui/groups.row`, `ui/groups.group`, `ui/entity_list.row_menu_html(aria_label, items)` | [VERIFIED: codebase] |
| Dialog / thank-you | `ui/modal.dialog_html(variant="sheet")`, `ui/modal.result_dialog_html(..., once=True)`, flash key like `display_off` for the redirect | `home_info_panels.py`, `frame_rename.py` |
| Pager / day headings | `audit_page._pager_html`, `PAGE_SIZE` pattern in `console/lifecycle.py::build_audit_view` | [VERIFIED: codebase] |
| Audit | `audit.record_in(h, conn, action, target_type, target_id, outcome, detail)` and an `ACTION_LABELS` entry in `pages/audit_page.py` | [VERIFIED: codebase] |
| Toast on Console | `console_flash.register_flash(key, "success", title_msg)` + `queue_flash` cookie | `frame_rename.py` |

## Existing Code Map (verified paths)

Corrections to the brief: the Fleet list module is `companion/pages/fleet_frames_list.py` (there is no `companion/console/fleet_frames_list.py`). The Console routes and nav entries are declared in `companion/console/routes.py` (`CONSOLE_NAV_ENTRIES`, `CONSOLE_TITLES`, `ROUTES` = concatenation of per-area `ROUTES` tuples).

| Topic | File (verified) | What it gives |
|-------|-----------------|---------------|
| Diagnostic section | `companion/console/fleet_view.py::frame_html` builds the block with `_block(_DIAG_HEADING, diag_card.frame_items_html(device.state_dir, ctx.now), " fleet-block--diag", "diagnostics")`; heading msg `diag_admin.heading` ("Diagnostic" in French) | the extension point; section anchor slug `diagnostics` |
| Diag read model | `companion/diag_view.py` (`read_admin_diag`, `AdminDiag`, never raises, `unavailable` state) | pattern for a never-raising read; reads only 90 d |
| Diag rows | `companion/pages/diag_card.py` (`_row`, `ui_groups.row(... lead_html=console_only.row_icon_html(icon))`, `i18n.msg("diag_admin.*")`, FR in `i18n_fr/diag_admin.py`) | pattern for the 6 count rows |
| events | `server/history_diag.py` (`device_events(ts, day, kind, code, value, extra)`; unique index `(day, kind, code, value, extra)`; `recent_events` LIMIT 20; `EVENT_CRASH`, `EVENT_FAILED_WAKE`; `DIAG_RETENTION_DAYS = 90`) | needs a new counting reader (`recent_events` is capped at 20 and unsuitable) |
| history tables | `server/history_db.py`: `device_health` (battery_mv, fw_version, boot_reason, rssi + 13 wake columns + 11 `diag_*` columns), `device_health_hourly` (battery + wake aggregates only), `wake_epochs(ts, wake_interval_s)`, `poll_cycles` (14 d), `meta` | all counting sources |
| battery per day | `history_db.daily_battery_averages(conn, since, tz)` (newest first, `{"ts","battery_mv","reading_count"}`, raw + hourly), `companion/battery.py::percent(mv, curve)`, `battery.battery_life_estimate` (`mv_per_day`), `battery.LOW_BATTERY_DISPLAY_PERCENT = 20`, `page_context.device_curve(device)` | there is **no** "points per day" function today; `battery_life_estimate` yields mV/day and a days estimate only |
| attention basis | `companion/frame_status.py::frame_status(row)` (retired, waiting, no contact, not seen, low battery `<= 20`, resting, online) and `health_signals.py` (severity) | reasons are additive to, not replacements of, the status dot |
| Fleet rows | `companion/pages/fleet_page.py` `FleetRow` (NamedTuple with defaults; add `attention: tuple = ()`), `FleetView`, `sort_rows`; built in `companion/console/pairing.py::_device_rows`, which already calls `frame_signals(device, now_iso)` (state, screen_off, battery_critical via `wake.next_wake_status`) | one place to add attention facts per live frame |
| Fleet list | `pages/fleet_frames_list.py::list_panel_html` (groups via `_group(label, rows, view, selected_id, slug, first)`, `data-filter-day-group`, `_row_detail_html` with `.fleet-frame-state`), `ui/filter.py` | add the first group, shift `first` offsets |
| Console routes | `companion/console/routes.py`, access kinds in `companion/route_types.py` (`ADMIN_ONLY`, `OWNER_DEVICE` = owner, co-manager or admin via `/devices/<id>` prefix; `csrf=True` on POST) | new routes |
| Console page render | `h._console_page(route, title_msg, body_html, ..., action_html=...)`; `console/lifecycle.py::handle_audit_get` is the model of a list page with `?page=`/`?category=` | list page pattern |
| Sidebar nav | `companion/ui/nav.py`: `_console_entries`, `_CONSOLE_ICON_IDS`, `_sidebar_link_html`, `_console_bar` (cells + More sheet entries), `_sheet_page_link`; `health_alert` is threaded `app._nav_health_alert(ctx)` -> `layout.page_shell(health_alert=...)` -> `sidebar_nav` / `_tab_bar_html` | unread count needs the same threading (Pattern 7) |
| Home | `companion/pages/home_page.py::render` (`home-facts` region = notice or diag note; `home_pills.pills_html(cfg, place, place_href, battery_html, screen_panel_id, settings_href)`; dialogs and info panels are siblings after the swapped regions), `pages/home_pills.py`, `pages/home_notice.py`, `pages/home_info_panels.py` | pill after Place, invitation in `home-facts` with priority notice > diag note > invitation |
| Modal | `companion/ui/modal.py`: `dialog_html(..., variant="sheet", scrim_close=False, secondary_dismiss=True, hero_html=...)`, `field_error_html`, `result_dialog_html(once=True)`, `trigger_html` | form and thank-you |
| Reopen-on-error pattern | `companion/frame_rename.py` + `pages/frame_name_page.py` (typed value and error travel in the query; redirect with fragment-less reopen) | copy for the sheet's error states (but see Pitfall 8 on message length in a query) |
| Account deletion | `server/account_deletion.py::delete_account` -> `_finish_in_transaction` -> `fleet_db.delete_user_guarded` (deletes sessions, co-manager rows, nulls locations, deletes user row) | the one choke point to also delete feedback and dismissals |
| Nightly job | `server/history_maintenance.py::run(root, now, dry_run, ...)`, unit `deploy/skypane-history-maintenance.service` (`ReadWritePaths=/opt/skypane/state`, no network) | 12-month prune |
| Backup | `deploy/backup/skypane_backup.py` backs up both databases (COMPLIANCE.md "Copies and logs") | feedback in `fleet.db` is covered with no change; mention in COMPLIANCE |
| `/frame-data` | `companion/pages/frame_data_page.py` (`WAKE_ITEMS`, `HEALTH_ITEMS`, `NEVER_SENT`, groups, `_DELETE`, tests in `companion/test_frame_data_page.py` tie items to columns and retention constants) | add a "What is sent with your message" group |
| Throttle helpers | `companion/throttle.py::LockoutThrottle` (in-memory, per process, failure-count lockout; used for pairing codes and welcome) | not a fit for "5 messages a day" (resets on restart, counts failures). Use a count in the table. |
| CSV precedent | none in companion/server. `console/export.py` streams **NDJSON** (`history_export.stream_lines`) with `Connection: close`; `export_api.py` is the bearer-token twin | write the CSV helpers new (small) |
| Test seams | `test-support/diag_seed.py` (`seed_report(state_dir, ts_iso, header, battery_mv, wake_stats)`, headers `HEALTHY_HEADER`, `CRASH_HEADER`, `REFUSED_HEADER`), `test-support/fleet_console_support.py` (`seed_fleet`, `make_live_online`, `check_in_now`, `admin_cookie`, `user_cookie`, `get`, `post`, `audit_rows`, `dump_database_text`), `companion/conftest.py` (`app_server`, `make_app_server(seed=...)`), `test-support/matrix_rows_*.py` + `companion/test_access_matrix.py` (every route needs a matrix row or the default-deny completeness test fails) | |

## Telemetry field inventory (TEL-02)

Source of truth for what a frame sends: `X-Battery-Mv`, `X-Fw-Version`, `X-Boot-Reason`, `X-Rssi`, `X-Wake-Stats` (`server/wake_stats.py`), `X-Diag` (`server/diag_report.py`), `X-Ota-Result` (COMPLIANCE.md table; `stub-server/byos_server.py::_record_device_health`). "Read today" = used by a **view** outside tests (grep of `companion/`, `server/`, `stub-server/`; exports and the disclosure page do not count). [VERIFIED: codebase]

| Field (stored as) | Read in a view today | Phase 84 proposal |
|-------------------|----------------------|-------------------|
| `battery_mv` | yes (Home, Battery page, Fleet) | read: battery min/max/drop in the health CSV; drop and level in attention |
| `fw_version` | yes (Fleet, Versions) | read: feedback snapshot, CSV (last version of the day) |
| `boot_reason` | **no** (export only) | left out by choice: `diag_reset_reason` / crash events carry the useful information; kept for the raw export |
| `rssi` | **no** (export only) | read: **median RSSI per day in the health CSV** (cheap, helps the owner tell "bad Wi-Fi" from "bad frame"); not shown in the section |
| `wake_seq`, `prev_seq` | no | left out: sequence counters, used by `hardware/` tools only; could detect lost wakes but check-in slots already cover it |
| `boot_ms`, `wifi_ms`, `wifi_attempts`, `prev_awake_ms`, `prev_request_ms`, `prev_download_ms`, `prev_draw_ms`, `prev_spi_ms`, `prev_tls_ms` | no (analysis scripts in `hardware/` only) | left out of the views by choice: they serve the v1.5 battery work (SEED-019) through the existing battery-history export, which already carries them. `wifi_attempts` may feed "Wi-Fi failures" (see below) |
| `prev_redraw` (0 none, 1 drawn, 2 deferred) | no | read: **Redraws** count (rows with value 1) |
| `prev_outcome` (`ok` or the failing step token) | no | read: **Failed wakes** cross-check; see counting rules |
| `diag_crash_stage`, `diag_reset_reason`, `diag_reset_count` | yes (diag card) | read: **Crashes** count (+ last stage) |
| `diag_heap_min`, `diag_psram_min`, `diag_panel_busy`, `diag_panel_driver`, `diag_wifi_channel` | yes (diag card "last report" rows) | unchanged (stay in the "last report" rows) |
| `diag_wifi_reason` | yes (last report row) | read: **Wi-Fi failures** count + most frequent reason name |
| `diag_wifi_refused`, `diag_wifi_new` | yes (Wi-Fi setup result band, `server/wifi_setup_result.py`) | unchanged; left out of the counts by choice (they belong to the setup flow) |
| failed-wake ring (`device_events` kind `failed_wake`) | yes (diag card list) | read: **Failed wakes** count |
| `X-Ota-Result` (`device_report.json` events, `policy.last_result`) | yes (Versions page, update band) | read: **Updates** row, see Gap 1 |
| `X-Hw-Type`, `X-Img-Fmt` | not stored | out of scope |

**Mechanism (recommended):** a code table `FIELD_USE` (field name -> `view:<where>` / `export` / `left_out:<reason>`) next to the period read model, and a test that fails when a name in `history_db.DEVICE_HEALTH_COLUMNS + diag_report.DIAG_COLUMNS` has no entry (and when an entry names a column that does not exist), exactly the shape of `frame_data_page.REPORTED_ITEMS` and its tests. The "left out by choice" list is then documented once in code and copied to COMPLIANCE.md. Test asserts behaviour of the table against the stored columns, not source text.

## Architecture Patterns

### Pattern 1: Period summary (`companion/frame_health.py`, markup-free)

One entry point `summarize(state_dir, now, start, end) -> PeriodSummary` (NamedTuple of ints/None, never a string from a device), used by (a) the Diagnostic section with the chosen period, (b) the health CSV once per day, (c) feedback snapshot (24 h). It never raises: any `sqlite3.Error`/`OSError` degrades to an "unavailable" summary like `diag_view.read_admin_diag`.

Counting rules (each is one SQL over `device_health` / `device_events`, bound parameters, ts compared in the **same spelling** - see Pitfall 3):

| Count | Rule | Notes |
|-------|------|-------|
| Check-ins received | distinct cadence slots (below) that contain at least one `device_health` row | not the raw row count: the 15 s reactive window would otherwise make received > expected |
| Check-ins expected | see "Expected check-ins" | |
| Crashes | `COUNT(*)` of `device_events` kind `crash` in range | `extra` = reset count, so two crashes the same day are two rows: exact [VERIFIED: codebase `history_diag._events_of`] |
| Failed wakes | `COUNT(*)` of `device_events` kind `failed_wake` in range | unique key is `(day, kind, code, value, extra)`; value = backoff count, so a repeat of the same `(step, backoff)` on one day is collapsed: slight undercount, acceptable for "at least one in 24 h" and documented. Alternative if the owner wants exactness: `COUNT(*)` of `device_health` rows with `prev_outcome` not in (`ok`, `setup`, `welcome`, `unknown`). [ASSUMED token meaning from `app_main.c` lines 311/340/384/483/549] |
| Wi-Fi failures | rows with `diag_wifi_reason > 0`; detail = most frequent `diag_codes.wifi_reason_name(...)` | the firmware clears the reason once a report is delivered with a 200 (`diag_state.h`), so a row ~ one disconnect episode [VERIFIED: codebase header comment] |
| Redraws | rows with `prev_redraw = 1` | |
| Updates | Gap 1 | |
| "Not reported" | a field the frame never sent for the whole range (all NULL) -> `None`, rendered "Non communiqué", never 0 | diag columns exist only for frames with newer firmware |

Retention: raw rows and diag columns are 90 days; the hourly roll-up has none of the diag columns or wake counters. So the longest period is 90 days (D-09) and no count may read `device_health_hourly`. "Since delivery" = `MIN(ts)` of raw `device_health` rows, capped at now-90 d; "capped" is true when `device_health_hourly` holds any row (older readings were rolled) - used for the caption "Depuis la livraison · 90 derniers jours".

### Expected check-ins (the one design call that needs care)

Facts [VERIFIED: codebase]:
- Every `/device/v1/display` request writes one `device_health` row (`byos_server._record_device_health`).
- `wake_epochs` is written by the poll loop (`cycle_history`, `poll_cycle.ctx.effective_wake_interval_s`) with `wake.effective_wake_interval_s(device_cfg, battery_critical)`: **display off (900 s), battery critical (3600 s), the configured interval, and the env fallback are inside it; quiet hours and the Phase 83 reactive window (15 s for 10 min) are not.** A row is added only when the value changes.
- Quiet hours are a single daily window in `device_config` (`device_config.quiet_hours_status(cfg, epoch)` answers for any epoch, timezone included). No history of the window is kept.
- The reactive window is not logged anywhere durable (`fast_checkins` stores two timestamps).

Recommended definition: build segments from `wake_epochs` clipped to `[start, end)` (a NULL interval = "undetermined", excluded). In a segment of interval `I`, the expected check-ins are the number of `I`-long slots whose start is not inside the quiet-hours window of the **current** config; received is the number of those slots containing at least one check-in, capped at expected. Report "hors heures calmes" in the detail only when quiet hours is enabled and removed at least one slot. A frame with no `wake_epochs` row falls back to the configured interval, then `SKYPANE_SLEEP_S`, then 300 s. A period that starts before the frame's first check-in starts at that check-in.

Approximations to state in the code docstring and COMPLIANCE-free docs: (1) quiet hours of the whole period use today's window; (2) battery-critical hold (3600 s) is already in `wake_epochs` only if the poll loop ran while it was active (it runs every 30 s, so yes); (3) the 15 min firmware backoff after failures makes an offline frame check in less often than `I`, which is exactly a miss.

Complexity: a 7-day period at 300 s is 2016 slots; since-delivery at 60 s (the minimum interval) is at most about 130,000: compute the quiet overlap per day arithmetically per segment and slot-hit with a set of `floor((ts - seg_start) / I)`; do not call `quiet_hours_status` per slot. Keep it under the 80-line function limit by splitting `segments`, `quiet_overlap`, `slots_hit`.

### Pattern 2: Missed check-ins in a row (D-11) and attention reasons (`companion/frame_attention.py`)

- **Missed in a row, right now:** `next_wake_iso, interval_s, hold = wake.next_wake_status(last_checkin_ts, cfg, battery_critical)`; `missed = 0 if now < next_wake else 1 + int((now - next_wake) // interval_s)`. Quiet-hours hold is already inside `next_wake_status`. `pairing.frame_signals()` already computes this triple per live row; extend it (or compute beside it) rather than recompute. Threshold: `missed >= 2`. This is stricter than the existing "No contact" (offline after 2 intervals, `device_scope.device_status`), so expect the two to fire together; the reason line adds the count.
- **Battery:** `row.battery_percent < 20` using `battery.LOW_BATTERY_DISPLAY_PERCENT`. Note `frame_status` uses `<=`; D-11 says "below": use `<` for the reason and keep the status as is, or align both; planner to pick one and test the boundary. A critical battery sets `battery_percent = 0` in `_device_rows`.
- **Battery drop > 5 points a day:** new pure function `battery_drop_points_per_day(daily_rows, curve)`: take `history_db.daily_battery_averages(conn, since=now-4 d)` (Paris days), convert each to percent with `battery.percent(mv, curve)` (curve from `page_context.device_curve(device)`), require at least two day buckets spanning at least one day, slope = (oldest percent - newest percent) / span days; a rising series (charging) gives no reason. Use the 3 newest complete days plus today's partial bucket only if it has `reading_count` of at least a few readings. Hysteresis is not needed (thresholds are "tuned later from field data").
- **Crash / failed wake in 24 h:** `COUNT` of `device_events` since now-24 h (same reader as Pattern 1).
- **Failed update:** latest result `kind == "failed"` or `"rollback"` from `firmware_frames.frame_update_for(ctx, device)["last_result"]`, shown while `at` is within 24 h (assumed; D-11 says "a failed update" without a window: ask in Open Questions) and while the running version is not newer than the failed target.
- Output: `tuple[Reason(code, n), ...]` in the UI-SPEC priority order (failed update, crash, failed wake, missed, battery low, battery drop). The Fleet line shows the first reason + " · +N". `fleet_frames_list` owns the wording (i18n), the module is markup-free.
- Cost: one `history.db` open per live frame per Fleet list request (about 3 small queries). `health_signals.safe_health_signals` already does a comparable read for every frame on every Console page for the nav dot (`fleet_severity`), so this is within precedent for a beta fleet; cache nothing now, measure later. Wrap every read in `try/except (sqlite3.Error, OSError)` -> no reasons (a broken file never breaks the list; that frame simply isn't flagged).
- Only `KIND_LIVE` rows with a first check-in are candidates; pending and retired never. A frame "never seen" is not in the group (the list already shows "Not seen yet").

### Pattern 3: Fleet group "À surveiller"

Add `attention` to `FleetRow` (default `()`), fill it in `pairing._device_rows`, and in `fleet_frames_list.list_panel_html` split live rows into attention vs rest: `_group(_GROUP_ATTENTION, attention_rows, ..., "attention")` first, `Live` second with `first=len(attention)`, pending/retired offsets shift by `live + attention`. The reason replaces the status word in the `.fleet-frame-state` span; `data-filter-text` includes the reason. `sort_rows` already puts error then warn live frames first: keep it, and sort inside the attention group by the same key. The frame switch (`switch_html`) and the unchanged `live_rows` stay as they are.

### Pattern 4: Feedback storage (`fleet.db` step 8, `server/feedback.py`)

Expand-only step, like v6/v4 (new tables, no existing row touched), registered in `_STEP_DETAILS` with a words-only impact string (`"creates-tables:feedback,feedback_prompts,index:1"`).

```sql
CREATE TABLE feedback (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  device_id TEXT NOT NULL,            -- no FK: frame may be retired later
  frame_name TEXT NOT NULL,           -- name at sending time
  message TEXT NOT NULL,
  state_json TEXT NOT NULL,           -- closed-schema snapshot, see below
  status TEXT NOT NULL DEFAULT 'unread' CHECK (status IN ('unread','read','done')),
  created_at INTEGER NOT NULL,        -- epoch seconds, like sessions/audit
  read_at INTEGER, done_at INTEGER);
CREATE INDEX feedback_created ON feedback (created_at DESC, id DESC);
CREATE INDEX feedback_user ON feedback (user_id, created_at);
CREATE TABLE feedback_prompts (       -- invitation dismissed (or answered)
  user_id INTEGER NOT NULL REFERENCES users(id),
  device_id TEXT NOT NULL,
  at INTEGER NOT NULL,
  PRIMARY KEY (user_id, device_id));
```

- **Rate limit** (5 per person per 24 h, UI-SPEC): `SELECT COUNT(*) FROM feedback WHERE user_id = ? AND created_at >= ?` and the insert in one `fleet_db.transaction` (`BEGIN IMMEDIATE`) so two tabs cannot both pass. A table count survives restarts, unlike `LockoutThrottle`. Add a light global cap (for example 200 rows per day) to bound a compromised-account flood [ASSUMED]; the request body is already capped by `MAX_FORM_BYTES`.
- **Snapshot (D-06):** build it server-side from an allow-list dataclass, serialised with `json.dumps(..., sort_keys=True)`: `battery_percent` (int|None), `last_checkin_at` (epoch|None), `firmware_version` (validated against the same regex as `X-Fw-Version`), `crashes_24h`, `failed_wakes_24h` (ints), `update_failed` (bool), plus `frame_name` and sender through columns. Never copy a dict from `history.db` wholesale. A test seeds a frame whose history, config and place contain an SSID-like string, coordinates, an IP and a MAC and asserts `dump_database_text` of the feedback row contains none (model: `companion/test_diag_no_leak.py`).
- **Message validation:** trim, `unicodedata.normalize("NFC")`, normalise `\r\n` to `\n`, reject control characters other than `\n` and `\t`, 1 to 1000 characters (count characters, not bytes), empty -> error. Stored raw; escaped only when rendered; never made clickable.
- **Display name:** join `users` at read time for first/last name (`fleet_db.get_user_names`) and e-mail; the account is gone with its feedback, so there is no orphan.
- **Deletion with the author (D-15):** in `fleet_db.delete_user_guarded`, before `DELETE FROM users`, add `DELETE FROM feedback WHERE user_id = ?` and `DELETE FROM feedback_prompts WHERE user_id = ?` (foreign keys are `ON`, so omitting them makes the deletion fail loudly, which is a useful safety net). `account_deletion._finish_in_transaction` and the Console delete both go through it. Also extend `account_deletion.Preview` / the confirmation text only if the owner wants "your N messages will be erased" (optional, not in the UI-SPEC).
- **12-month prune:** `server/feedback.py::prune(conn, now)` deletes `created_at < now - FEEDBACK_RETENTION_DAYS * 86400` (constant 365, exported so `frame_data_page` and its test tie to it), called once from `history_maintenance.run()` after the per-file loop (print `feedback pruned=N`; honour `--dry-run`; failure counts toward the exit code like other failures). Also make the **readers** ignore rows older than the retention (as `diag_view` does) so a missed night changes nothing visible.
- **Frame retired/removed:** feedback stays (the sender still exists); the detail's "Voir le cadre" link is shown only when the frame still resolves in `devices`.
- **Backups:** `fleet.db` is in the nightly backup, so feedback persists in backups (14 server copies, monthly pulls for 12 months): record that in COMPLIANCE.md next to the existing "An account after Delete" row.

### Pattern 5: Tester-side UI (Home)

- Pill: `home_pills.feedback_pill_html()` as an `ui_modal.trigger_html(dialog_id, ...)` after `place_pill_html`, before the battery html; extend `pills_html(...)` with a `feedback_html=""` parameter (callers: `home_page.render` only).
- Dialog: `ui_modal.dialog_html("dlg-feedback", ..., form_action=device_scope.scoped(FEEDBACK_ROUTE, "POST"), variant="sheet", scrim_close=False, secondary_dismiss=True, hero_html=...)` rendered as a sibling after the swapped regions in `home_page.render`, like `quiet_hours_dialog_html`. Textarea `name="message"`, `maxlength="1000"`, `required`.
- Route: `POST /feedback`, `device_scoped=True`, access `OWNER_DEVICE` (owner, co-manager, admin) with `csrf=True`, handler in a new `companion/feedback.py` (route constant also in `routes.py` literals if `routes.py` cannot import it). On success redirect to Home with flash key `feedback_sent` (a result dialog `once=True`, like the screen-off panel); on refusal redirect back with the sheet reopened and the error key (not the typed text in the query when long: see Pitfall 8).
- Pill shown only when the viewer is owner or co-manager of the frame (D-04), not an administrator browsing someone else's frame in the personal view [ASSUMED; confirm with `access.authorized_device_id`]. An admin who owns a frame sees it.
- Invitation: `frame setup age = now - devices.created_at` (claim time; `fleet_db` row, read with `fleet_db.connect_readonly` as `home_notice.contact_for_state_dir` does) `>= 7 days`, no row in `feedback_prompts`, no feedback by this person for this frame, and no trouble notice / diag note. A dismissal is `POST /feedback/dismiss` (CSRF, `OWNER_DEVICE`) that inserts into `feedback_prompts` (idempotent `INSERT OR IGNORE`); sending feedback also inserts it. The invitation lives in the Home `home-facts` region, which the 30 s refresh swaps in place: a form inside it is fine (it posts), but the open sheet must stay outside the swapped regions (the quiet-hours dialog is the model).

### Pattern 6: CSV downloads

- Routes: `GET /console/feedback/export.csv` and `GET /fleet/export/health.csv`, `ADMIN_ONLY`, in the console routes tuple (new module `companion/console/csv_export.py`, parallel to `console/export.py`). `HEAD` honoured like the battery route.
- Order of operations copied from `console/export.py`: build everything in memory first (health: frames x 90 days of small rows; feedback: at most a year of messages: small, so a `Content-Length` response is fine and simpler than the NDJSON stream), write the audit row (`feedback.export` / `fleet.health_export`, scope only, never a value) in a transaction, **503 plain text "Téléchargement indisponible" if the audit row cannot be written, before any byte**, then send headers (`Content-Disposition: attachment; filename="skypane-health-YYYY-MM-DD.csv"`, `Cache-Control: no-store`, `h._send_hardening_headers()`) and the body. Params: none (the UI-SPEC has no query); still reject any query string the way the battery route allow-lists names, so the route has no hidden parameters.
- Add the two actions to `pages/audit_page.ACTION_LABELS` (a missing label falls back to "Other action"; add EN and FR) and keep `fleet_db.AUDIT_CATEGORIES` in mind: prefix `device.` lands in "frames", `user.` in "users"; a `feedback.` / `fleet.` prefix would match no category chip except "All": choose `device.health_export` (frames) for the health file and a new `feedback.` prefix with a new chip only if wanted; simplest is `device.feedback_export`... [ASSUMED]; check `AUDIT_CATEGORIES` tests.
- Content: stdlib `csv.writer(buf, lineterminator="\r\n")`; every text cell passes through `csv_safe(value)`: if it starts with `=`, `+`, `-`, `@`, tab or CR, prefix `'` (UI-SPEC). Do this for the **message and names**, not for numeric cells (a negative number must stay numeric: only apply to `str`). UTF-8; UI-SPEC says BOM-less, which makes Excel on Windows mis-read accents unless imported as UTF-8: keep the owner's choice, mention once. Column sets are in the UI-SPEC (health: 17 columns plus `unreported_fields`; feedback: 11).
- Health per day: loop `days` of the Paris zone (`ui_time.display_zone()`), call `frame_health.summarize` per day (expected/received by the same function), battery min/max from raw rows converted by `battery.percent`, `battery_drop_points` = first-of-day minus last-of-day percent (floored at 0), `quiet_minutes`/`display_off_minutes` from the segment arithmetic. One frame at a time, retired frames excluded.

### Pattern 7: Console "Retours"

- Files: `companion/console/feedback.py` (handlers, `ROUTES`), `companion/pages/feedback_page.py` (markup, `i18n.msg`), `companion/i18n_fr/feedback.py` (French), `test-support/matrix_rows_feedback.py` (+ register in `test_access_matrix.py` lists at the three places the other `matrix_rows_*` appear).
- Routes: `GET /console/feedback` (list, `?frame=<device id>` allow-listed with `device_dirs.DEVICE_ID_RE`, `?page=`), `GET /console/feedback/<id>` (digits-only id; opening sets `unread -> read` in the same request; a HEAD or prefetch should not mark read: only on GET), `POST /console/feedback/<id>/done`, `/unread`, `/reopen` (CSRF, `ADMIN_ONLY`, redirect to the same detail with a Console flash "Marqué comme traité"). Done -> Read on reopen; "mark unread" from Read or Done sets `unread`.
- Register in `CONSOLE_NAV_ENTRIES` (`("feedback", FEEDBACK_ROUTE, FEEDBACK_LABEL)` after users), `_CONSOLE_ICON_IDS["feedback"] = "icon-message"`, `CONSOLE_TITLES`. Detail pages need the `nav_slug` fold so "Retours" stays current (see `_FLEET_FOLDED_SLUGS` / `_CONSOLE_SLUGS` in `nav.py`).
- **Unread count in the nav:** thread it like `health_alert` but without touching every `page_shell` caller: set a request-scoped value once in the dispatcher for an admin principal (the `prefs` module already holds per-request state: `prefs.current_principal`, `set_request_prefs`; `device_scope.set_request_scope`), and let `nav._sidebar_link_html`, `_console_bar` (More sheet row and the dot on the More cell) read it. One `SELECT COUNT(*) FROM feedback WHERE status='unread'` per Console page view; open question whether to read it on every admin request or only when `current_space == CONSOLE_SPACE` (the second is cheaper and enough). Hidden at zero. The label text for assistive tech is added as visually-hidden text (", 3 non lus"); the numeral itself has no pill.
- List rows use `ui_groups.row(title, detail_html=..., href=..., extra_class=...)` with day headings and the audit pager; 2-line rows, no message preview.
- Detail renders the message with `escape_html` inside a block with `white-space: pre-wrap; overflow-wrap: anywhere` (one new rule in the Console sheet, `style-console*.css`; the served CSS is comment-stripped and a design-drift test pins tokens: no new token).

### Pattern 8: Diagnostic section period control

`?period=24h|7d|all` on the Fleet frame page (allow-list; default `7d`; unknown -> default), GET form with a native `<select>` + visually-hidden submit, anchor `#fleet-section-diagnostics` (slug `diagnostics`). `fleet_view.page_html` already receives `query`; `frame_html(ctx, device, view, header_html, focus)` needs the period (add a parameter or read `prefs.current_request_query()`, which `frame_name_page._reopened` already does). The section is re-rendered at 30 s by `freshness.js` only for the marked regions in `nav.REFRESH_...` (the diagnostics block is not in that list; verify before assuming the counts refresh).

## Don't Hand-Roll

| Problem | Don't build | Use instead |
|---------|-------------|-------------|
| Percent of a battery voltage | a new curve | `battery.percent(mv, curve)` with `page_context.device_curve(device)` |
| Next expected wake incl. quiet hours / display off / critical | new window arithmetic | `wake.next_wake_status` and `device_config.quiet_hours_status` |
| Day buckets in Paris time | `date()` on UTC | `history_db.paris_day_or_none(ts, ui_time.display_zone())` (DST-correct) |
| Crash/failed-wake storage | a new table | `device_events` (`history_diag`), add a counting reader beside `recent_events` |
| Frame status colour | a second status taxonomy | `frame_status.status_dot_html(row)`; attention only adds a reason line |
| Row menu | a new menu | `ui/entity_list.row_menu_html` |
| Dialog open/close, focus return, no-script fallback | custom JS | `ui/modal.py` (`dialog_html`, `trigger_html`, `result_dialog_html`) |
| Rate limiting a form | in-memory throttle | a transactional count on the feedback table |
| Audit entry | ad-hoc logging | `audit.record_in` + `ACTION_LABELS` |
| CSRF / form parsing | custom | `Route(..., csrf=True)`, `h.read_form()` (capped by `MAX_FORM_BYTES`) |
| Retention constant tie to the disclosure page | repeating a number | `FEEDBACK_RETENTION_DAYS` imported by `frame_data_page` and checked in `test_frame_data_page.py` |
| Relative time words | formatting | `ui_time.relative_time_html`, `ui_time.relative_age_text` |

## Common Pitfalls

1. **Reactive window inflates received.** At 15 s cadence a frame produces up to 40 rows in 10 minutes; count slots, not rows, and cap received at expected, or the ratio exceeds 100 %.
2. **Day-deduplicated events.** `device_events` collapses `(day, kind, code, value, extra)`; do not use it for anything that needs exact repeat counts (failed wakes: slight undercount). Crashes are exact because `extra` is the reset counter.
3. **Timestamp spellings.** `device_health.ts` is `datetime.now(utc).isoformat(timespec="seconds")` (`+00:00`), `history_db.utc_text` is a different spelling (used by the diag readers' `since`), `wake_epochs.ts` comes from the poll loop's `now_iso`. Compare parsed instants (`history_db.instant_or_none`) or use one spelling per query; never compare across spellings as strings.
4. **Hourly roll-up has no diag columns.** Anything older than 90 days only has battery and a few wake aggregates; counts must stop at 90 days and say so (D-09 caption).
5. **Frames without the new firmware.** Older firmware sends no `X-Wake-Stats` / `X-Diag`: every such count is `None` ("Non communiqué"), never 0 (UI-SPEC). A frame reporting a healthy header has crash count 0 (known), not unknown: derive "reported" from presence of non-NULL diag columns in the range.
6. **Schema 8 and rollback.** fleet.db policy is `newer="refuse"`: after `fleet_migrate` stamps 8, the previous release refuses to open the file (`"schema 8 is newer than supported 7"`). `deploy/activate.sh` takes a pre-migration backup and rolls the swap back on a failed probe; the planner must read `deploy/README.md` rollback text and add the step to the deploy notes. Tests with hard-coded counts (`test_fleet_schema*`, `deploy/tests/test_backup.py`) use `fleet_db.SCHEMA_VERSION` generically but check the `_STEP_DETAILS` report string format.
7. **mypy-listed modules.** `fleet_db.py`, `fleet_db_migrations.py` and `account_deletion.py` are in the mypy file list: every new function there needs full annotations (a cross-check from `server/feedback.py` is cheapest if that module is added to the list too).
8. **Typed message in a redirect query.** `frame_rename` carries a 40-character value in the query; a 1000-character message is too long for a URL and leaks into logs/history. On a refused feedback redirect with only an error key and re-render the sheet from a POST-response (status 400/429, like the invite page) or accept losing the text; the UI-SPEC wants the text kept, so prefer **re-rendering Home in the POST response** (the Console already does this for refused forms: `_console_page(..., status=400/429)`), never the query string. Check the Home render accepts a "submitted" argument like `quiet_submitted`.
9. **No-script and refresh.** Home's 30 s region swap must not remove an open sheet or a half-typed message: keep the dialog outside swapped regions; the pill and invitation inside `home-facts` are fine.
10. **Fleet list zebra and offsets.** `_group(..., first=...)` offsets must include the new group, or the zebra stripe order breaks across groups; a frame must not appear in two groups (UI-SPEC D-10).
11. **Existing word "feedback".** `console/flash.py` and `test_browser_console_feedback.py` already use "feedback" for toasts. Name new modules `frame_feedback` / `console/retours`-style or `tester_feedback` to avoid confusion in `grep`, and keep the Console route `/console/feedback` as decided.
12. **Sender e-mail in CSV and list.** It is personal data that leaves the app on download: admin-only, audited, and described in COMPLIANCE.md.
13. **Comment-history guard.** Docstrings must not mention `D-11`, `TEL-01`, `Phase 84`: write the reason in plain words.
14. **`Home` for an admin in personal view of a foreign frame.** Decide explicitly (see Pattern 5) and test it; otherwise an administrator's own test messages fill the Retours list.

## Code Examples (shapes only; not tested)

```python
# Expected vs received check-ins over [start, end): slots from the cadence log.
class Segment(NamedTuple):
    start: float
    end: float
    interval_s: int          # None-interval segments are dropped before this

def slots_hit(checkins: list[float], seg: Segment) -> set[int]:
    """Cadence slots of `seg` that hold at least one check-in."""
    return {int((t - seg.start) // seg.interval_s)
            for t in checkins if seg.start <= t < seg.end}
```

```python
# Missed check-ins in a row, now.
def missed_in_a_row(next_wake_iso: str | None, interval_s: int | None, now: float) -> int:
    if not next_wake_iso or not interval_s:
        return 0
    due = datetime.fromisoformat(next_wake_iso).timestamp()
    return 0 if now < due else 1 + int((now - due) // interval_s)
```

```python
# CSV cell: neutralise spreadsheet formulas in text only.
_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r")
def csv_text(value: object) -> object:
    if isinstance(value, str) and value.startswith(_FORMULA_LEAD):
        return "'" + value
    return value
```

```python
# Feedback insert with the daily limit decided in one write transaction.
def add(conn, user_id, device_id, frame_name, message, state_json, now, per_day=5):
    with fleet_db.transaction(conn):          # BEGIN IMMEDIATE
        used = conn.execute(
            "SELECT COUNT(*) FROM feedback WHERE user_id = ? AND created_at >= ?",
            (user_id, now - 86400)).fetchone()[0]
        if used >= per_day:
            raise RateLimited
        conn.execute("INSERT INTO feedback (...) VALUES (...)", (...))
```

## Runtime State Inventory (this phase adds state; nothing is renamed)

| Category | Items | Action |
|----------|-------|--------|
| Stored data | new `feedback`, `feedback_prompts` in `fleet.db`; nothing added to `history.db` (unless the owner chooses event-based update counting, Gap 1) | schema step 8; no data migration |
| Live service config | none | - |
| OS-registered state | `skypane-history-maintenance` timer/service runs the prune: unit file unchanged (it already writes `/opt/skypane/state`) | verify `ReadWritePaths` covers `fleet.db-wal/-shm` (same directory) |
| Secrets / env | none | - |
| Build artifacts | companion CSS/JS is comment-stripped at serve time; two sprite symbols added in `ui/base.py` (list of icon ids at line ~602-750 plus the `<symbol>` block) | add to both places; sprite tests check ids |
| Docs | `ARCHITECTURE.md` persistent-state map and nightly-job list, `deploy/README.md` (nine units unchanged), `COMPLIANCE.md` (retention table, who sees what, checklist), skill references (`components.md`, `page-patterns.md`, `console.md`, `navigation.md`, "as of" line) | update in the same PR as the UI |

## Environment Availability

No new external dependency. Tests need the repository's own venv (`server/.venv/bin/python3`) and, for the browser files, Chromium via Playwright (`SKYPANE_REQUIRE_BROWSER=1`). Nothing was run in this research session. [VERIFIED: scripts/run-all-tests.sh, pyproject.toml]

## Security Domain

| ASVS area | Applies | Control for this phase |
|-----------|---------|------------------------|
| Access control | yes | feedback POST `OWNER_DEVICE` (ownership gate reads the frame id from the prefix); every Retours and CSV route `ADMIN_ONLY`; access-matrix rows; a plain user opening `/console/feedback` gets the unknown-path 404 |
| Input validation | yes | message length/charset rules; `frame` filter validated by `DEVICE_ID_RE`; feedback id digits-only; `period` allow-list; no raw SQL concatenation (bound parameters; identifiers from fixed tuples) |
| Output encoding / XSS | yes | `escape_html` on message, sender, frame name; no linkification; `pre-wrap` block |
| CSRF | yes | `csrf=True` on every POST (send, dismiss, done, unread, reopen); state changes never on GET (marking read happens on the detail GET by design: administrator only, harmless, idempotent) |
| Abuse / DoS | yes | 5 per person per 24 h in a write transaction, 1000-character cap, `MAX_FORM_BYTES`, bounded global daily cap |
| Injection into spreadsheets | yes | `'` prefix on leading `= + - @ tab CR` in text cells |
| Privacy | yes | allow-listed snapshot, no SSID/BSSID/IP/location, deletion with the account, 12-month prune, disclosure page + COMPLIANCE.md, sender e-mail only to administrators |
| Audit | yes | audit row before the first CSV byte, 503 when it cannot be written; the exports record scope only |
| Enumeration | low | feedback ids are sequential but admin-only |

## Validation Architecture

`workflow.nyquist_validation` is true in `.planning/config.json`. [VERIFIED: codebase]

### Test framework
| Property | Value |
|----------|-------|
| Framework | pytest 9 + pytest-xdist + pytest-cov (`pyproject.toml`), pytest-socket (loopback only), pytest-playwright for `companion/browser/` |
| Whole suite | `scripts/run-all-tests.sh` (CI form; enforces the coverage floor 96) |
| One file | `scripts/run-all-tests.sh -- companion/test_frame_health.py` (extra args disable the floor) |
| Browser files | `SKYPANE_REQUIRE_BROWSER=1 scripts/run-all-tests.sh -- companion/browser/test_browser_feedback_*.py` |
| Gates | `ruff check .`, `mypy` (module list in `pyproject.toml`), `python3 scripts/check_function_size.py`, `python3 scripts/check_comment_history.py check` [file names verified; flags as in CLAUDE.md] |

### Requirement to test map (new test files; none exist yet)

| Req | Behaviour | Type | Where / command |
|-----|-----------|------|-----------------|
| TEL-01 | period counts from a seeded `history.db`: check-in slots with a 15 s burst do not exceed expected; display-off segment halves expectation; quiet hours exclusion shown; crash/failed-wake counts; "Non communiqué" for a frame without diag; since-delivery cap caption | unit | `companion/test_frame_health.py` (seed with `diag_seed.seed_report`, `history_db.record_wake_epoch`) |
| TEL-01 | attention reasons and thresholds at each boundary (2 missed, 19/20 %, 5.0/5.1 points per day, crash 24 h edge, failed update) and priority order with "· +N" | unit | `companion/test_frame_attention.py` |
| TEL-01 | Fleet page: group first, reason line, frame not repeated under En service, zebra offsets, search by reason, EN/FR | served HTML | `companion/test_console_fleet_attention.py` (via `fleet_console_support`) |
| TEL-01 | Diagnostic section: period select values, default 7 days, `?period=` allow-list, counts change with period, no-contact row | served HTML + browser | `companion/test_diag_card_period.py`, `companion/browser/test_browser_console_diag_period.py` |
| TEL-02 | every stored telemetry column has a `FIELD_USE` entry; a new column without one fails | unit | `companion/test_frame_health_fields.py` |
| TEL-03 | health CSV: header, one row per frame-day, formula-neutralised text, `\r\n`, attachment headers, admin-only, audit row exists before body, 503 when audit unwritable | HTTP | `companion/test_console_csv_export.py` (`audit_rows`, `post`/`get` helpers) |
| FBK-01 | send: stored once, snapshot allow-list, no SSID/IP/coords (seed hostile strings), too long / empty / 6th in a day refused, co-manager allowed, stranger gets 404, CSRF missing -> refused, EN/FR | HTTP | `companion/test_feedback_send.py` |
| FBK-01 | Home: pill present for owner/co-manager and absent otherwise; invitation absent before day 7, shown after, gone after dismiss or send; priority under a trouble notice; sheet opens, keeps text on error, thank-you shown once | browser (390px and desktop, light/dark, EN/FR) | `companion/browser/test_browser_feedback_home.py` |
| FBK-02 | Retours list: order, states, unread count in nav (EN/FR hidden text), detail marks read on GET only, done/unread/reopen POSTs, filter by frame, empty states, pager, escaping of a hostile message, phone More row dot | HTTP + browser | `companion/test_console_retours.py`, `companion/browser/test_browser_console_retours.py` |
| FBK-02 | access matrix rows for every new route | matrix | `companion/test_access_matrix.py` + `test-support/matrix_rows_feedback.py` |
| FBK-03 | `/frame-data` shows the new group in EN/FR with the retention from `FEEDBACK_RETENTION_DAYS`; COMPLIANCE.md retention row and checklist item present (existing tests read COMPLIANCE.md for the telemetry section: extend them, they are the one allowed place that reads that file) | HTTP | `companion/test_frame_data_page.py` |
| D-15 | deleting the author removes feedback and prompts (self and Console paths), feedback of others stays; prune removes rows older than 365 days and keeps newer; dry run changes nothing | unit | `server/test_feedback_store.py`, `server/test_account_deletion.py` additions, `server/test_history_maintenance.py` addition |
| Schema | step 8 applies on a v7 file, is idempotent, a v9 file is refused, report line lists the new tables | unit | `server/test_fleet_schema8.py` (copy `test_fleet_schema5.py`) |
| Design | no new token, 44px targets, 4.5:1 on new Console pages at 390px | browser sweeps | extend the existing Console phone sweep list in `test-support/console_sweep_support.py` |

### Sampling rate
- Per task commit: the one new test file plus its neighbours, `scripts/run-all-tests.sh -- <files>`.
- Per wave merge: `ruff`, `mypy`, function-size, comment-history, then `scripts/run-all-tests.sh -- companion server` .
- Phase gate: whole suite green with the coverage floor, browser group included.

### Wave 0 gaps
- [ ] `server/feedback.py` + `server/test_feedback_store.py` (store, rate limit, prune, snapshot guard)
- [ ] `companion/frame_health.py` + `companion/test_frame_health.py` (counting rules) and a shared seeding helper in `test-support/` (`health_seed.py`: wake epochs + check-ins at a cadence + a burst)
- [ ] `companion/frame_attention.py` + tests
- [ ] CSV helper + test fixtures for the audit-before-body behaviour
- [ ] `test-support/matrix_rows_feedback.py` registered in `test_access_matrix.py`
- [ ] `server/test_fleet_schema8.py`

## Open Questions (for the planner / owner)

1. **Update counts per period (Gap 1).** Only `device_report.json` events (last 50 per frame, results re-sent until a 200) and `policy.last_result` exist. Recommendation: read events, count distinct `(kind, version)` results whose `at` is in range, with a unit test on resent duplicates; mark the row LOW confidence in a code comment. Alternative: write `update_ok` / `update_failed` events into `device_events` from `byos_server._note_results` (one line, 90-day retention for free, but day-deduplicated and a stub-server change). Pick before planning; the simple read keeps the phase server-and-companion-read-only.
2. **"A failed update" window for the attention group (D-11 has none).** Recommendation: failed or rollback result, newer than 24 h... or until the frame runs a newer version. Owner may prefer "until cleared".
3. **Administrator as a sender.** Pill for an administrator viewing a foreign frame in the personal view: recommended off.
4. **Failed-wake exactness:** `device_events` (undercount, simplest, consistent with the card) vs `prev_outcome` (exact, one more column read). Recommended: events.
5. **Audit action names and categories** for the two downloads (see Pattern 6); check `AUDIT_CATEGORIES` tests before naming.
6. **Mockups approved?** `84-UI-SPEC.md` sign-off still says pending; the owner's image approval (D-17) gates every UI task. Plan server and read-model waves first so they do not wait.
7. **Firmware.** No gap found that needs a firmware change: all counts come from stored data. The only firmware-adjacent fact: crashes and failed-wake rings are re-sent until a 200, so none is lost to a dropped request. [VERIFIED: codebase `diag_state.h`]

## Assumptions Log

| # | Claim | Risk if wrong |
|---|-------|---------------|
| A1 | `prev_outcome` tokens other than `ok` and the step names (`setup`, `welcome`, `unknown`) exist as listed | the optional exact failed-wake count misclassifies; only matters if the planner chooses that rule |
| A2 | `OWNER_DEVICE` lets owner, co-manager and admin through (route_types comment says so) | feedback from a co-manager refused; covered by the access-matrix and send tests |
| A3 | The Diagnostic block is not part of the 30 s refresh regions | counts would update live or be stale; check `nav.REFRESH_*` lists |
| A4 | 365 days = "12 months" | disclosure wording ("12 mois") would be off by days; use one constant for both |
| A5 | A global daily cap of about 200 feedback rows is reasonable | none for a beta |
| A6 | `devices.created_at` is the "setup" moment for the 7-day invitation | a re-assigned frame may restart the clock; acceptable |
| A7 | Quiet-hours window of the whole period = current config | historical counts shift if the owner changed quiet hours mid-period; documented |
| A8 | Audit action prefixes and categories (Pattern 6) | wrong filter chip in Activity; test and adjust |

## Sources

- Repository files read this session (primary, all `[VERIFIED: codebase]`): `companion/pages/diag_card.py`, `companion/diag_view.py`, `companion/console/fleet_view.py`, `companion/pages/fleet_frames_list.py`, `companion/pages/fleet_page.py`, `companion/console/pairing.py`, `companion/frame_status.py`, `companion/health_signals.py`, `companion/battery.py`, `companion/wake.py`/`server/wake.py`, `companion/device_scope.py`, `companion/console/export.py`, `companion/console/routes.py`, `companion/console/lifecycle.py`, `companion/routes.py`, `companion/route_types.py`, `companion/ui/nav.py`, `companion/ui/modal.py`, `companion/pages/home_page.py`, `home_pills.py`, `home_notice.py`, `home_diag_note.py`, `home_info_panels.py`, `companion/frame_rename.py`, `companion/pages/frame_name_page.py`, `companion/pages/frame_data_page.py`, `companion/throttle.py`, `companion/audit.py`, `server/history_db.py`, `server/history_diag.py`, `server/diag_report.py`, `server/wake_stats.py`, `server/fleet_db.py`, `server/fleet_db_migrations.py`, `server/sqlite_migrations.py`, `server/account_deletion.py`, `server/history_maintenance.py`, `server/update_result.py`, `server/firmware/frame_update.py`, `server/firmware/versions.py`, `stub-server/byos_server.py`, `firmware/main/diag_state.h`, `firmware/main/wake_telemetry.h`, `deploy/skypane-history-maintenance.service`, `deploy/activate.sh`, `COMPLIANCE.md` "Frame telemetry and privacy", `pyproject.toml`, `scripts/run-all-tests.sh`, `test-support/diag_seed.py`, `test-support/fleet_console_support.py`, `companion/conftest.py`.
- Planning inputs: `84-CONTEXT.md`, `84-UI-SPEC.md`, `REQUIREMENTS.md`, `ROADMAP.md` Phase 84, `83-CONTEXT.md` (cadence table), `.claude/CLAUDE.md`, `.claude/skills/sketch-findings-skypane/SKILL.md`.
- No web sources were needed.

## Metadata

**Confidence breakdown:** code map HIGH; counting rules HIGH except update results (LOW) and expected check-ins (MEDIUM, approximation documented); UI wiring MEDIUM (nav unread threading is the least-proven piece); security HIGH.
**Valid until:** the next change to `history_db` schema steps, `fleet_db` step list or `nav.py` threading.
