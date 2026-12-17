# Phase 84: Beta Telemetry and Tester Feedback - Context

**Gathered:** 2026-12-17
**Status:** Ready for planning

<domain>
## Phase Boundary

The first frames reach beta testers around 2026-12-25. This phase lets the owner
learn from them without visiting their homes:

- the frame's existing **Diagnostic** section in the Console becomes readable over a
  period, with counts, and the Fleet list puts the frames that need attention first
  (TEL-01, TEL-02);
- a tester sends **feedback** (free text) from the personal app, with the frame's
  state attached automatically, and the owner reads and triages it in a new Console
  entry (FBK-01, FBK-02);
- the owner **downloads** the health summary and the feedback as CSV from the
  Console, without SSH (TEL-03);
- `/frame-data` and `COMPLIANCE.md` describe the feedback and the new views (FBK-03).

Server and companion only. No firmware change unless planning finds a gap that
matters. Usage analytics of the app is out of this phase (see Deferred).

</domain>

<decisions>
## Implementation Decisions

### Feedback form (tester side)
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

### Frame health and fleet ranking (Console)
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

### Feedback in the Console
- **D-12:** A new sidebar entry "Retours" / "Feedback" with the number of unread
  items. The list is the only place feedback appears (nothing on the frame page);
  it can be filtered by frame.
- **D-13:** Three states: Unread, Read (set automatically when the owner opens an
  item), Done (set by the owner). The owner is notified in the Console only, no
  e-mail.

### Export and privacy
- **D-14:** CSV download from the Console, two files: health per frame per day, and
  the feedback list (with its attached state). Admin session only, audited like the
  existing battery-history download.
- **D-15:** Feedback is kept 12 months, removed by the nightly job, and deleted at
  once with its author's account (Phase 86 deletion path).
- **D-16:** `/frame-data` and `COMPLIANCE.md` describe the feedback, what is
  attached, retention and who sees it, in English and French. The CNIL/GDPR
  reading of telemetry and feedback about other households stays the owner's: the
  phase records its outcome, it does not replace it.

### Process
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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Scope and requirements
- `.planning/workstreams/v1-3/ROADMAP.md` §Phase 84 — goal, success criteria, open legal item
- `.planning/workstreams/v1-3/REQUIREMENTS.md` — TEL-01..03, FBK-01..03
- `ARCHITECTURE.md` — module boundaries, persistent-state map

### Privacy
- `COMPLIANCE.md` §"Frame telemetry and privacy" — what a frame sends, retention table, owner's answers, "Before the first frame leaves home" checklist
- `companion/pages/frame_data_page.py` and `companion/test_frame_data_page.py` — public `/frame-data` page, tied to the retention constants

### Prior phases
- `.planning/workstreams/v1-3/phases/86-account-and-data-deletion/86-CONTEXT.md` — account deletion path feedback must follow
- `.planning/workstreams/v1-3/phases/83-faster-frame-check-ins/83-CONTEXT.md` — cadence rules that define "expected check-ins"
- `.claude/skills/sketch-findings-skypane/SKILL.md` — companion and Console design system

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `companion/diag_view.py` + `companion/pages/diag_card.py`: Diagnostic read model and rows; extend with a period and counts.
- `server/history_diag.py` (`device_events`), `server/history_db.py` (`device_health`, `device_health_hourly`, `wake_epochs`, `poll_cycles`): the stored telemetry to count from.
- `companion/health_signals.py`: battery daily rows, staleness, severity helpers; basis for the attention thresholds.
- `companion/console/fleet_view.py`, `companion/pages/fleet_frames_list.py`: Fleet list groups (En service, En attente, Retirés) to add "À surveiller".
- `companion/console/export.py`: admin battery-history download (allow-listed params, audit row before body) — model for the CSV downloads.
- `companion/pages/home_pills.py`, `companion/pages/home_notice.py`, `companion/ui/modal.py` (`modal--roomy` sheet): pill, Home notice and sheet for the feedback form.
- `companion/account_delete.py`: deletion path feedback rows must join.
- `server/history_maintenance.py` / nightly job: where the 12-month prune goes.

### Established Patterns
- Default-deny route table (`companion/routes.py`), CSRF on every POST, admin-only Console routes.
- Every user-facing string bilingual; tests assert served HTML/CSS/JS or a browser, never source text.
- Function-size gate 80 lines; no plan/phase IDs in comments.

### Integration Points
- Console sidebar navigation (`companion/ui/nav.py`) for the "Retours" entry and its unread count.
- Personal-app frame Home page for the pill and the 7-day invitation.

</code_context>

<specifics>
## Specific Ideas

- The owner noticed the existing Diagnostic section and preferred enriching it over adding a view.
- Feedback is deliberately minimal (free text only) to get testers to write at all.

</specifics>

<deferred>
## Deferred Ideas

- **App usage measurement** (pages opened, buttons used). Asked by the owner on 2026-12-17, deferred to v1.5. A minimal version would be cookie-less, server-side daily counters with no per-person tracking; per-tester click tracking would need consent and a new privacy reading.
- Short bounded frame log (LOG-01) stays in v2.
- Photo in feedback: refused for the beta, could be reconsidered after.

</deferred>

---

*Phase: 84-beta-telemetry-and-tester-feedback*
*Context gathered: 2026-12-17*
