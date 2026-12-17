# Phase 84: Beta Telemetry and Tester Feedback - Pattern Map

**Mapped:** 2026-12-17
**Files analyzed:** 27 new/modified
**Analogs found:** 25 / 27 (2 partial, no exact CSV or period-count analog)

Rules that apply to every excerpt below: no plan/phase IDs in comments (`scripts/check_comment_history.py`), functions at most 80 lines, every string `i18n.msg(id, en)` with a French entry in `companion/i18n_fr/<area>.py`, `# SPDX-License-Identifier: AGPL-3.0-only` header, a module docstring that lists the security invariants.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `server/fleet_db_migrations.py` (add `_migrate_v8`, `_STEP_DETAILS`, `MIGRATIONS`) | migration | batch | same file `_migrate_v6` / v4 (expand-only) | exact |
| `server/feedback.py` (store, rate limit, prune, snapshot) | service | CRUD | `server/fleet_db.py` `delete_user_guarded` / `transaction` | role-match |
| `server/fleet_db.py` (`delete_user_guarded` + 2 DELETEs) | model | CRUD | itself, lines 628-641 | exact |
| `server/history_maintenance.py::run` (+ prune step) | job | batch | itself, `run()` 681-712 | exact |
| `server/history_diag.py` (counting reader beside `recent_events`) | model | transform | `recent_events` 133-151 | exact |
| `companion/frame_health.py` (period summary, markup-free) | service | transform | `companion/diag_view.py` | role-match |
| `companion/frame_attention.py` (reasons, thresholds) | service | transform | `companion/health_signals.py` + `diag_view.py` | role-match |
| `companion/pages/diag_card.py` + `i18n_fr/diag_admin.py` (period select + count rows) | component | request-response | itself (`_row`, `ui_groups.row`) | exact |
| `companion/console/fleet_view.py::frame_html` (period param) | controller | request-response | itself (`_block(... "diagnostics")`) | exact |
| `companion/pages/fleet_page.py` (`FleetRow.attention`) | model | transform | itself (`FleetRow` NamedTuple defaults) | exact |
| `companion/console/pairing.py::_device_rows` | service | transform | itself (`frame_signals`) | exact |
| `companion/pages/fleet_frames_list.py` (first group) | component | request-response | itself `_group` / `list_panel_html` 143-200 | exact |
| `companion/pages/home_pills.py` (+ `feedback_pill_html`) | component | request-response | `settings_pill_html` / `quiet_pill_html` | exact |
| `companion/pages/home_page.py` (dialog sibling, invitation) | component | request-response | `quiet_hours_dialog_html` + `home-facts` | exact |
| `companion/pages/home_notice.py` or new `home_feedback_invite.py` | component | request-response | `home_notice.notification_html` | role-match |
| `companion/feedback_submit.py` (POST `/feedback`, `/feedback/dismiss`) | controller | request-response | `companion/frame_rename.py` | exact |
| `companion/pages/feedback_form_page.py` (sheet, thank-you) | component | request-response | `frame_name_page` + `ui/modal.dialog_html` | role-match |
| `companion/console/feedback.py` (list, detail, state POSTs) | controller | CRUD | `console/lifecycle.py::handle_audit_get` + `build_audit_view` | role-match |
| `companion/pages/feedback_page.py` | component | request-response | `pages/audit_page.py` | role-match |
| `companion/console/csv_export.py` (2 CSV routes) | controller | file-I/O | `companion/console/export.py` | role-match (CSV new) |
| `companion/console/routes.py` (ROUTES, `CONSOLE_NAV_ENTRIES`, `CONSOLE_TITLES`) | config | - | itself | exact |
| `companion/ui/nav.py` (+ unread count) | component | request-response | `_health_dot` / `health_alert` threading | partial |
| `companion/pages/audit_page.py` `ACTION_LABELS` | config | - | itself, lines 93-105 | exact |
| `companion/pages/frame_data_page.py` + test | component | request-response | itself (`REPORTED_ITEMS`, `NEVER_SENT`) | exact |
| `COMPLIANCE.md`, `ARCHITECTURE.md`, skill references | docs | - | existing "Frame telemetry and privacy" | exact |
| tests: `server/test_fleet_schema8.py` | test | - | `server/test_fleet_schema5.py` | exact |
| tests: `companion/test_frame_health.py`, `test_frame_attention.py`, `test_console_csv_export.py`, `test_feedback_send.py`, `test_console_retours.py`, `test-support/matrix_rows_feedback.py`, `test-support/health_seed.py` | test | - | `test-support/diag_seed.py`, `fleet_console_support.py`, `matrix_rows_co_managers.py` | role-match |
| `companion/pages/feedback` CSV helper `csv_text` | utility | transform | none | no analog |

## Pattern Assignments

### `server/fleet_db_migrations.py` (migration, batch) - add step 8
**Analog:** same file, `_migrate_v6` (lines ~238-246) and the registry (lines ~275-300).

```python
def _migrate_v6(conn: sqlite3.Connection) -> None:
    # Expand-only: three nullable columns, no row touched. ...
    conn.execute("ALTER TABLE pending_devices ADD COLUMN claim_sha256 TEXT")

MIGRATIONS: tuple[Migration, ...] = (
    _migrate_v1, ..., _migrate_v7)
SCHEMA_VERSION = len(MIGRATIONS)
_STEP_DETAILS = (
    ...
    ("audit-redaction-of-deleted-users", "replaces-trigger:audit_log_no_update"),
)
```
Copy: add `_migrate_v8` with the two `CREATE TABLE`/index statements from RESEARCH Pattern 4, append to `MIGRATIONS`, append `("feedback-and-prompts", "creates-tables:feedback,feedback_prompts,index:2")` (words only, no spaces). The module is mypy-listed: annotate fully. Test by copying `server/test_fleet_schema5.py` (`fleet_db.migrate_schema(raw, fleet_db.MIGRATIONS[:7])`, assert `schema_version == 7`, then migrate, idempotency, newer file refused).

### `server/fleet_db.py::delete_user_guarded` (model, CRUD)
**Analog:** itself, lines 628-641. Insert before `DELETE FROM users`, inside the existing `_atomic(conn)`:
```python
conn.execute("DELETE FROM sessions WHERE user_id = ?", (target_user_id,))
...
conn.execute("DELETE FROM device_co_managers WHERE user_id = ?", (target_user_id,))
conn.execute("UPDATE locations SET owner_user_id = NULL WHERE owner_user_id = ?", (target_user_id,))
return conn.execute("DELETE FROM users WHERE id = ?", (target_user_id,)).rowcount > 0
```
Add `DELETE FROM feedback WHERE user_id = ?` and `DELETE FROM feedback_prompts WHERE user_id = ?`. Foreign keys are on, so omission fails loudly.

### `server/feedback.py` (service, CRUD)
**Analog:** `fleet_db.transaction(conn)` usage in `companion/frame_rename.py::store_name` (lines ~112-125):
```python
conn = fleet_db.connect(h.args.state_dir)
try:
    with fleet_db.transaction(conn):
        ...
        audit.record_in(h, conn, ACTION, "device", device_id, "ok", {...})
finally:
    conn.close()
```
Copy: one function per operation taking `conn`; rate-limit count + insert inside one `transaction` (RESEARCH "Feedback insert" example). Storage errors tuple `(sqlite3.Error, fleet_db.FleetDbError, OSError)` as `frame_rename._STORE_ERRORS`. Expose `FEEDBACK_RETENTION_DAYS = 365`, `MAX_MESSAGE_CHARS = 1000`, `PER_DAY = 5`. Add the module to `[tool.mypy] files`. No existing analog for the allow-listed snapshot dataclass; model the leak test on `companion/test_diag_no_leak.py`.

### `server/history_maintenance.py::run` (job, batch)
**Analog:** `run()` lines 681-712. Pattern: counters in `_Totals`, `print(f"... label count", file=stream)`, labels and counts only, `dry_run` honoured, failure => exit 1.
```python
print(f"done files={totals.done} failed={totals.failed}", file=stream)
return 1 if totals.failed else 0
```
Copy: after the per-file loop call `feedback.prune(conn, now)` guarded by `if not dry_run`, print `feedback pruned=N`, count a failure into `totals.failed`. Test: extend `server/test_history_maintenance.py`.

### `server/history_diag.py` counting reader (model, transform)
**Analog:** `recent_events` (lines 133-151): bound parameters, `ts >= ?`, `except sqlite3.OperationalError: return []`.
```python
rows = conn.execute(
    "SELECT ts, kind, code, value, extra FROM device_events "
    "WHERE ts >= ? ORDER BY ts DESC, id DESC LIMIT ?", (since, limit)).fetchall()
```
Copy: `count_events(conn, kind, since, until) -> int` with `SELECT COUNT(*) ... WHERE kind = ? AND ts >= ? AND ts < ?`; same tolerance for a file without the table. `recent_events` is capped at 20: do not reuse it for counts.

### `companion/frame_health.py` and `companion/frame_attention.py` (service, transform)
**Analog:** `companion/diag_view.py` (header docstring lines 1-14, `AdminDiag` NamedTuple, state words, never raises).
```python
REPORTED = "reported"; NOT_REPORTED = "not_reported"; REFUSED = "refused"; UNAVAILABLE = "unavailable"
class AdminDiag(NamedTuple):
    state: str
    last_report_ts: Optional[str] = None
```
Copy: `PeriodSummary` NamedTuple with `None` for "not reported", `UNAVAILABLE` state on `sqlite3.Error`/`OSError`, no markup, no device-supplied text. Also copy the "nothing older than retention is read" rule. For attention, reuse `frame_signals`' `wake.next_wake_status` triple (see `pairing.py`) rather than recomputing; `battery.LOW_BATTERY_DISPLAY_PERCENT`, `battery.percent`, `history_db.daily_battery_averages`, `history_db.paris_day_or_none`.

### `companion/pages/diag_card.py` (component, request-response)
**Analog:** itself. Row i18n and icon pattern (lines 22-60):
```python
_ICON_WAKES = "icon-warning"
_ROW_WAKES = i18n.msg("diag_admin.wakes", "Recent failed wakes")
_NOT_REPORTED = i18n.msg("diag_admin.not_reported", "Not reported by this firmware")
```
Rows are built with `ui_groups.row(... lead_html=console_only.row_icon_html(icon))` and values pass through `escape_html`. Copy for the six count rows; French goes in `companion/i18n_fr/diag_admin.py` (ids merge by `pkgutil`, a duplicate id raises at import). The period `<select>` + `?period=` allow-list: `fleet_view.page_html` already gets `query`; see `frame_name_page._reopened` for reading the request query.

### `companion/pages/fleet_frames_list.py` (component, request-response)
**Analog:** itself, lines 143-200 (`_group` and `list_panel_html`).
```python
body = (
    _group(_GROUP_LIVE, kinds[fleet_page.KIND_LIVE], view, selected_id, "live")
    + _group(_GROUP_PENDING, kinds[...PENDING], view, selected_id, "pending", live)
    + _group(_GROUP_RETIRED, kinds[...RETIRED], view, selected_id, "retired", live + pending))
```
Copy: split live rows by `row.attention`, render `_group(_GROUP_ATTENTION, attention_rows, ..., "attention")` first with `first=0`, then Live with `first=len(attention)`, pending `first=attention+live`, retired `first=attention+live+pending` (zebra continuity; a frame never in two groups). Group label is `"%s · %d"`. Add `attention: tuple = ()` to `FleetRow` (NamedTuple with defaults, `fleet_page.py` lines 109-139) and fill it in `console/pairing.py::_device_rows`.

### `companion/pages/home_pills.py` (component, request-response)
**Analog:** `settings_pill_html` (lines 88-94) and `quiet_pill_html` (trigger variant):
```python
def settings_pill_html(href):
    return '<a class="home-pill home-pill--link home-pill--settings" href="%s">%s</a>' % (
        escape_html(href),
        _pill("icon-settings", escape_html(i18n.t(SETTINGS_TEXT)),
              layout.icon_html("icon-chevron-right", 16, "home-pill__chevron")))
```
Copy `quiet_pill_html`'s `ui_modal.trigger_html(DIALOG_ID, _pill("icon-message", ...), extra_class="home-pill home-pill--link ...", aria_label=...)` for the feedback pill; extend `pills_html(..., feedback_html="")` placing it after `place_pill_html` (RESEARCH Pattern 5). New sprite `icon-message` / `icon-download` must be added in both places in `companion/ui/base.py` (id list ~602-750 and the `<symbol>` block).

### `companion/pages/home_page.py` (component, request-response)
**Analog:** `quiet_hours_dialog_html` (lines 203-217) and `render` (lines 220-272).
```python
return ui_modal.dialog_html(
    quiet_hours.QUIET_DIALOG_ID, i18n.t(STATE_QUIET_TEXT),
    device_scope.scoped(QUICK_QUIET_HOURS_WINDOW_ACTION, "POST"), layout.csrf_field(),
    body_html, i18n.t(SAVE), i18n.t(CLOSE_LABEL),
    device_scope.scoped(layout.HOME_ROUTE), open_=bool(errors), focus_title=True)
```
Copy: a `feedback_dialog_html(ctx, error=None, submitted=None)` sibling placed after the swapped regions (`+ quiet_hours_dialog_html(...)` line ~268), with `variant="sheet"`, `scrim_close=False`, `secondary_dismiss=True`. The invitation goes in `<div class="home-facts">` with priority `notice or action-needed or diag note or invitation` (lines 247-250). For a refused send re-render Home from the POST response rather than carrying 1000 characters in the query (the `quiet_errors/quiet_submitted` arguments on `render` are the seam).

### `companion/feedback_submit.py` (controller, request-response)
**Analog:** `companion/frame_rename.py` (whole file). Excerpts:
```python
def handle_post(h, m):
    prefs.set_request_prefs(lang=h._lang_from_request())
    device = m.device
    form = h.read_form()
    raw = form.get(page.NAME_FIELD, "")
    name = page.normalise_name(raw)
    if name is None:
        return _refuse(h, device, raw, return_to, page.ERROR_INVALID)
    try:
        stored = _store(h, device, name)
    except _STORE_ERRORS:
        stored = False
...
ROUTES = (
    route_types.Route("POST", route_types.Exact(page.RENAME_ROUTE), handle_post,
                      route_types.OWNER_ONLY_DEVICE, csrf=True),
)
console_flash.register_flash(page.FLASH_FRAME_RENAMED, "success", page.FLASH_FRAME_RENAMED_TEXT)
```
Copy: same skeleton, access `route_types.OWNER_DEVICE` (owner, co-manager, admin; confirm A2), `csrf=True`, `device_scoped` prefix; `_STORE_ERRORS`; one transaction for insert + audit; redirect with a flash key (`feedback_sent`) on success. Differences: refusals return status 400/429 with Home re-rendered (not `_refuse` redirect). Hide the pill for an administrator viewing a foreign frame (Open Question 3).

### `companion/console/feedback.py` (controller, CRUD) and `companion/pages/feedback_page.py`
**Analog:** `companion/console/lifecycle.py::build_audit_view` / `handle_audit_get` (lines 471-500) and `pages/audit_page.py` (`PAGE_SIZE`, `_pager_html`, day headings).
```python
def handle_audit_get(h, m):
    category = _category(_query_value(h, audit_page.CATEGORY_QUERY))
    page = _page_number(_query_value(h, audit_page.PAGE_QUERY))
    return h._console_page(
        console_routes.AUDIT_ROUTE, None,
        lambda: audit_page.render(build_audit_view(h.args.state_dir, category, page, query)))
...
route_types.Route("POST", route_types.PrefixSuffix(FRAME_ACTION_PREFIX, RETIRE_SUFFIX),
                  handle_retire, route_types.ADMIN_ONLY, csrf=True),
```
Copy: view builder opens `fleet_db.connect` in try/finally, clamps `page` to the last page, handler returns `h._console_page(...)`. State POSTs (`/done`, `/unread`, `/reopen`) as `PrefixSuffix` + `ADMIN_ONLY` + `csrf=True`; the detail GET marks read (GET only, not HEAD). `?frame=` validated with `device_dirs.DEVICE_ID_RE` (as `export._check_scope`). Row markup via `ui_groups.row`; escape with `escape_html`; no linkification.

### `companion/console/csv_export.py` (controller, file-I/O)
**Analog:** `companion/console/export.py`. Key excerpts:
```python
_STORAGE_ERRORS = (sqlite3.Error, OSError, fleet_db.FleetDbError)
def _send_plain(h, code, body): ...   # Content-Length, Cache-Control: no-store, h._send_hardening_headers()
def _record_read(h, selection):
    conn = fleet_db.connect(h.args.state_dir, create=False)
    try:
        with fleet_db.transaction(conn):
            fleet_db.audit_append(conn, audit.actor_for(h), ACTION_HISTORY_EXPORT,
                                  target_type, target_id, "ok", detail)
    finally:
        conn.close()
...
try:
    frames = _chosen_frames(h, selection)
    if frames is not None and h.command != "HEAD":
        _record_read(h, selection)
except _STORAGE_ERRORS:
    return _send_plain(h, 503, _UNAVAILABLE_BODY)
...
route_types.Route("GET", route_types.Exact(ROUTE), handler, route_types.ADMIN_ONLY),
```
Copy: parse allow-listed query (here: reject any query string), build the whole body in memory, write the audit row first and return 503 before any byte if it fails, then `Content-Disposition: attachment`, `Cache-Control: no-store`, `h._send_hardening_headers()`; honour HEAD without auditing. Differences: `Content-Length` response instead of NDJSON streaming and no `Connection: close`. Add action labels to `audit_page.ACTION_LABELS` (lines 93-105) and check `fleet_db.AUDIT_CATEGORIES` before choosing the prefix (`device.` lands under frames). Register in `console/routes.py` `ROUTES` concatenation and add a `matrix_rows_*` row.

### `companion/console/routes.py` + `companion/ui/nav.py` (config / component)
**Analog:** `console/routes.py` lines 56-95:
```python
CONSOLE_NAV_ENTRIES = (
    ("fleet", FLEET_ROUTE, FLEET_LABEL),
    ("users", USERS_ROUTE, USERS_LABEL),
    ...
)
CONSOLE_TITLES = {FLEET_ROUTE: FLEET_LABEL, USERS_ROUTE: USERS_LABEL, AUDIT_ROUTE: AUDIT_LABEL}
```
Copy: add `("feedback", FEEDBACK_ROUTE, FEEDBACK_LABEL)` after `users`, a `CONSOLE_TITLES` entry, and `console_feedback.ROUTES`/`console_csv_export.ROUTES` to the concatenation (and to the import line; modules build `Route`s from `companion.route_types`, never `companion.routes`). In `nav.py` add `_CONSOLE_ICON_IDS["feedback"] = "icon-message"`. Unread count: the existing analog is `_health_dot(health_alert)` appended in `_console_sidebar_parts` (line ~358) and `_console_bar` (line ~643), `extra_html=_health_dot(health_alert) if key == "fleet" else ""`. Partial analog only: `health_alert` is threaded through `layout.page_shell(health_alert=...)`; RESEARCH recommends a request-scoped value (`prefs.set_request_prefs`) instead of touching every caller.

### `companion/pages/frame_data_page.py` + `companion/test_frame_data_page.py`
**Analog:** itself. Items are declared as `Item(...)`/`_health(...)` tuples with icons and `i18n.msg`, tied to constants by tests (`for item in frame_data_page.REPORTED_ITEMS`):
```python
REPORTED_ITEMS = WAKE_ITEMS + HEALTH_ITEMS
NEVER_SENT = (..., ("icon-pencil", i18n.msg("frame_data.never_text", "Any free text")),)
```
Copy: a new group "What is sent with your message" with an `Item` holding retention from `feedback.FEEDBACK_RETENTION_DAYS`, plus a test that ties it. **Conflict to resolve:** `NEVER_SENT` says the *frame* never sends "Any free text"; the feedback message is typed in the app, so reword or scope that line so the page does not contradict itself. Also extend the COMPLIANCE.md-reading tests (the only place allowed to read that file).

### Tests
- `server/test_fleet_schema8.py`: copy `server/test_fleet_schema5.py` (`_v4_file` -> `_v7_file`, `fleet_db.MIGRATIONS[:7]`, `fleet_db.schema_version(raw)`).
- Seeds: `test-support/diag_seed.py::seed_report(state_dir, ts_iso, header, battery_mv, wake_stats)` with `HEALTHY_HEADER`/`CRASH_HEADER`; new `test-support/health_seed.py` for cadence-plus-burst check-ins.
- HTTP: `test-support/fleet_console_support.py` (`seed_fleet`, `admin_cookie`, `user_cookie`, `get`, `post`, `audit_rows`, `dump_database_text`), app via `companion/conftest.py` `app_server`.
- Access matrix: `test-support/matrix_rows_co_managers.py` shape (`ROWS = {("POST", "/path"): "owner-device"}`, `SAMPLES`), registered at the three places `matrix_rows_*` appear in `companion/test_access_matrix.py`; admin-only kind name `"admin-only-device"` is used in `matrix_rows_admin_frame.py` (check the Console kind name used by `matrix_rows_users.py` for `ADMIN_ONLY` non-device routes).

## Shared Patterns

### Access and CSRF (all new routes)
**Source:** `companion/route_types.py`; `frame_rename.ROUTES`, `console/export.ROUTES`.
Tester-side POST: `OWNER_DEVICE` + `csrf=True`. Every Console route: `ADMIN_ONLY` (plain user gets the unknown-path 404); every POST `csrf=True`; every route needs an access-matrix row or the completeness test fails.

### Storage errors never break a page
**Source:** `diag_view.py` (degrade to `UNAVAILABLE`), `console/export.py::_STORAGE_ERRORS`, `home_notice` (`except (sqlite3.Error, fleet_db.FleetDbError, OSError): return None`).
Wrap every history/fleet read in these exceptions; a broken file means "not flagged" or "unavailable", not a 500.

### Audit
**Source:** `audit.record_in(h, conn, action, target_type, target_id, "ok", detail)` (`frame_rename.store_name`); `fleet_db.audit_append(...)` (`export._record_read`). One transaction with the change; detail holds scope only, never a message or a reading.

### Escaping and i18n
Every device- or person-supplied string goes through `escape_html`; every user-facing literal is `i18n.msg("area.id", "English")` with French in `companion/i18n_fr/<area>.py`; no new colour/radius/type token (design-drift test).

### Console flash / toast
**Source:** `console_flash.register_flash(key, "success", text_msg)` + `h.redirect(url, set_cookie=console_flash.queue_flash(key))` (`frame_rename.py`). Use for "Marked as done" and the tester thank-you (`result_dialog_html(once=True)`).

## No Analog Found

| File | Role | Data Flow | Reason |
|---|---|---|---|
| CSV writer + `csv_text` formula neutraliser | utility | transform | no CSV in companion/server (`export.py` is NDJSON); write new with `csv.writer(io.StringIO(), lineterminator="\r\n")` (RESEARCH shape) |
| Expected-vs-received check-in slots (`frame_health`) | service | transform | `wake_epochs` segments + quiet-hours overlap exist nowhere as a count; reuse `wake.next_wake_status`, `device_config.quiet_hours_status` but the slot arithmetic is new |
| Console sidebar unread count | component | request-response | only the `health_alert` dot exists; no numeric badge analog (partial) |

## Metadata

**Analog search scope:** `companion/`, `companion/console/`, `companion/pages/`, `companion/ui/`, `server/`, `test-support/`
**Files scanned:** about 30 read (targeted excerpts); line counts from `wc -l`
**Pattern extraction date:** 2026-12-17
