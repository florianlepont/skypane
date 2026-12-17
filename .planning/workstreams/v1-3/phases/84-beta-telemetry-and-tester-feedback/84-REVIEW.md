---
phase: 84-beta-telemetry-and-tester-feedback
reviewed: 2026-12-17T18:30:00Z
depth: standard
files_reviewed: 22
files_reviewed_list:
  - server/feedback.py
  - server/fleet_db.py
  - server/fleet_db_migrations.py
  - server/history_diag.py
  - server/history_maintenance.py
  - stub-server/byos_server.py
  - companion/tester_feedback.py
  - companion/feedback_snapshot.py
  - companion/frame_health.py
  - companion/frame_attention.py
  - companion/health_csv.py
  - companion/console/csv_export.py
  - companion/console/retours.py
  - companion/console/routes.py
  - companion/console/fleet_view.py
  - companion/app.py
  - companion/pages/retours_page.py
  - companion/pages/home_feedback.py
  - companion/pages/fleet_frames_list.py
  - companion/pages/diag_card.py
  - companion/pages/frame_data_page.py
  - companion/ui/nav.py
findings:
  critical: 0
  warning: 2
  info: 3
  total: 5
status: issues_found
---

# Phase 84: Code Review Report

**Reviewed:** 2026-12-17T18:30:00Z
**Depth:** standard
**Files Reviewed:** 22
**Status:** issues_found

Scope: `git show 8cc6e4e -- . ':!.planning'` (84-01..84-07, on main) plus
`git diff origin/main...HEAD -- . ':!.planning'` (84-08: frame-data disclosure,
Console samples, design-system references).

Severity mapping used below: **medium** = WARNING (should be fixed), **low** = INFO.
No critical or high findings.

## Summary

The security-sensitive parts hold up:

- **Access control.** `POST /devices/<id>/feedback` and `/feedback/dismiss` are
  `OWNER_DEVICE` with `csrf=True`. The handler then checks owner or co-manager
  again (`tester_feedback._sender`), so an administrator on someone else's frame
  gets a 404, as the spec says. All `/console/feedback*` routes and both CSV
  downloads are `ADMIN_ONLY`. The three state changes are CSRF POSTs. The CSV
  routes refuse any query string, write the audit row before sending a byte, and
  send `no-store`.
- **Escaping.** The message, names, e-mail and frame name are escaped on the
  detail page, in list rows (through `ui_groups.row`, which escapes `label`) and
  in the textarea echo. The detail page never shows the message as markup or a
  link.
- **CSV formula injection.** Every text cell goes through `csv_text`, which
  prefixes any of `= + - @ \t \r` with an apostrophe. The message is stripped
  before storage, so a leading space or newline cannot hide a formula character.
- **Snapshot allow-list.** `feedback_snapshot.KEYS` is a closed list of six typed
  values, with no SSID, BSSID, IP, MAC or location. The firmware version is kept
  only when it parses as a release version. `retours_page.parse_state` reads the
  stored JSON through the same closed key list.
- **SQL.** Every value is a bound parameter. `_transition`'s `assignments` and
  `events_in`'s placeholder list are fixed text.
- **Schema 8 migration.** It only adds things: two tables and two indexes. The
  maintenance job checks `schema_version >= 8` before it prunes, so it never
  migrates fleet.db.
- **Account deletion.** `delete_user_guarded`, the only path that deletes users,
  removes `feedback` and `feedback_prompts` before the user row.
- **365-day retention.** Readers filter `created_at >= cutoff` and the prune
  deletes `created_at < cutoff`, so the two agree.
- **Rate limits.** The per-person (5/24 h) and global (200/24 h) counts and the
  insert run in one `BEGIN IMMEDIATE` transaction.
- **Counting.** In `frame_health.py`, the slot counting is consistent: expected
  slots and hit slots both use the slot's start against quiet hours, and received
  is clamped to expected. Raw history retention (90 days) matches the 90-day
  period cap.

The defects are in how the attention reason is presented.

## Warnings

### WR-01 (medium): "Missed check-ins" count has no upper bound, so a long-silent frame shows "40118 missed check-ins"

**File:** `companion/frame_attention.py:80-94` (`missed_in_a_row`), `companion/pages/fleet_frames_list.py:60` (`_REASON_MISSED`), `companion/i18n_fr/admin_fleet.py:34`

**Issue:** `missed_in_a_row` returns `1 + late_s // interval_s` with no limit.
For a frame silent for about 139 days at a 300 s cadence, it returns 40118. That
number is arithmetically right but useless: nobody reasons in five-minute slots
over months. The same frame already carries the "No contact" status word. The
module docstring says "two check-ins missed in a row", but the wording drops "in
a row", so the figure also reads like a total.

**Verdict:** the line should be reworded past a limit, not just capped. A cap such
as "99+ missed check-ins" still tells the administrator nothing about *how long*
the frame has been silent, which is what they act on.

**Fix:** keep the count while it is small. Past about one day of silence, switch
to a duration taken from the last check-in:
```python
# frame_attention.py
NO_CONTACT_DAYS = "no_contact_days"   # add to PRIORITY right after MISSED (warn severity)
_MISSED_AS_DAYS_AFTER_S = 86400

missed = missed_in_a_row(next_iso, interval_s, now)
if missed >= MISSED_THRESHOLD:
    last = history_db.instant_or_none(last_checkin_ts) if last_checkin_ts else None
    silent_s = (now - _utc(last)).total_seconds() if last else 0
    if silent_s >= _MISSED_AS_DAYS_AFTER_S:
        found[NO_CONTACT_DAYS] = int(silent_s // 86400)
    else:
        found[MISSED] = missed
```
```python
# fleet_frames_list.py
_REASON_SILENT_DAY = i18n.msg("admin_fleet.reason_silent_one", "No contact for 1 day")
_REASON_SILENT_DAYS = i18n.msg("admin_fleet.reason_silent_many", "No contact for %d days")
_REASON_MISSED = i18n.msg("admin_fleet.reason_missed", "%d missed check-ins in a row")
```
Also add the French strings ("Aucun contact depuis %d jours" / "… depuis 1 jour",
"%d contacts manqués d'affilée") and a test at 139 days asserting the days
wording. If a smaller change is preferred, the minimum fix is
`min(missed, 99)` rendered as "99+ missed check-ins", but the days wording is
recommended.

### WR-02 (medium): An offline frame flagged only for missed check-ins gets an amber dot labelled "No contact", while everywhere else that status is red

**File:** `companion/pages/fleet_frames_list.py:93-107` (`_attention_dot_html`)

**Issue:** The dot colour comes from `row.attention[0].severity`, and `MISSED`
is a warning (amber). The dot's accessible label and title come from
`frame_status.frame_status(row)`, which is `No contact` (`STATUS_ERROR`, red) for
an offline frame. `fleet_view._with_list_verdict` says explicitly that a frame the
list calls "No contact" must be an error, never the milder warning. So the same
frame is amber in the attention group and red on its own page and tile. This is
the long-silent case from WR-01.

**Fix:** take the more severe of the two:
```python
status = frame_status.frame_status(row)
error = (row.attention[0].severity == frame_attention.SEVERITY_ERROR
         or status.state == frame_status.STATUS_ERROR)
state = frame_status.STATUS_ERROR if error else frame_status.STATUS_WARN
```
Alternatively, give the WR-01 `NO_CONTACT_DAYS` reason error severity.

## Info

### IN-01 (low): Invisible bidi and format characters are accepted in feedback text

**File:** `server/feedback.py:83-92` (`normalise_message`)

**Issue:** Only category `Cc` is refused. Format characters (`Cf`) such as
U+202E RIGHT-TO-LEFT OVERRIDE and U+2066–U+2069 pass through. They are escaped,
so this is not XSS. But they can visually reorder text on the Console page and
in the CSV, for example making a pasted URL or name read differently from what it
is.

**Fix:** refuse, or strip, the bidi controls:
```python
_BIDI = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u200e\u200f")
if char in _BIDI: return None   # inside the loop
```
Do not refuse all of `Cf`: ZWJ (U+200D) is needed for emoji.

### IN-02 (low): Opening a message with a GET marks it Read

**File:** `companion/console/retours.py:127-134`

**Issue:** `handle_detail` changes state on a GET. With a `SameSite=Lax` session
cookie, a cross-site top-level link opened by an administrator can mark a message
Read. The impact is cosmetic: it is reversible with "Mark unread", and the
behaviour is documented and intended. Recorded only so the trade-off is visible.

**Fix:** none required. If wanted, mark Read only when the
`Sec-Fetch-Site` header is `same-origin` or absent.

### IN-03 (low): The "missed" reason wording drops "in a row"

**File:** `companion/pages/fleet_frames_list.py:60`

**Issue:** The metric is consecutive misses since the announced next wake. The
Diagnostics section shows a separate received/expected figure over a period. The
two are easy to confuse, because the attention line reads like a period total.

**Fix:** this is folded into WR-01: "%d missed check-ins in a row" /
"%d contacts manqués d'affilée".

---

_Reviewed by gsd-code-reviewer (standard depth). Read-only review: no source file was changed._
