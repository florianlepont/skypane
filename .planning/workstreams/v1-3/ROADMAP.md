# Roadmap: SkyPane

## Milestones

- [x] **v1.0 — MVP** — shipped and archived on 2026-09-30 (see the root `.planning/milestones/`).
- [ ] **v1.1 — Battery and Companion!** — Phases 44–47.2, tracked in the root `.planning/ROADMAP.md`. Phase 47.2 is still open and is not touched by this roadmap.
- [x] **v1.2 — Fleet** — Phases 48–70, workstream `v1-2`, shipped 2026-12-01.
- [x] **v1.3 — Ready to give** — Phases 71–86 (this workstream, `v1-3`; Phase 78 moved to v1.5), shipped 2026-12-18. A frame can be prepared, handed to a relative and run in another home. See `milestones/v1.3-ROADMAP.md`.
- [ ] **v1.4 — Photo** — opened 2026-12-18, Phases 87–94, workstream `v1-4`.

## Phases

<details>
<summary>v1.3 Ready to give (Phases 71-86, 17 phases) - SHIPPED 2026-12-18</summary>

- [x] **Phase 71: Battery History Retention and Fleet Read-Out** - Every frame's battery history, the live one included, is bounded, archived before a wipe and readable for the whole fleet from a recorded clean date. (completed 2026-12-08)
- [x] **Phase 72: Diagnostics Server and Privacy Disclosure** - The server accepts and shows a frame's health report, and owners can read what a frame reports and who sees it, before any frame sends it.
- [x] **Phase 73: Fleet-Aware Update Policy and Release Safety** - Frames update automatically, while an administrator keeps a recommended pointer, a pause, a critical override and a breaker, with several frames of one type handled correctly. (completed 2026-12-06)
- [x] **Phase 74: Frame Preparation from the Admin Console** - An administrator flashes, provisions, registers and labels a new frame from the console in one guided flow, with no secret leaked and the live frame refused. (completed 2026-12-11)
- [x] **Phase 74.1: Frame Preparation Self-Test and Live Flashing Detail** (INSERTED) - After a frame is written, the page shows a live progress bar with the name of each stage, then a fourth step reads a self-test the frame reports over USB. (completed 2026-12-14, verified 2026-12-16; the EE02 self-test is host-tested only)
- [x] **Phase 74.2: Per-Frame Screen Calibration** (INSERTED) - Each frame keeps its own visible window behind its mat, set from a calibration screen during preparation and adjustable from the console, so text is never cut by the mat. (completed 2026-12-14)
- [x] **Phase 75: Firmware Release 1 (Frame Observability)** - Each frame reports crash cause, memory, Wi-Fi failures, failed wakes and panel faults, at a measured energy cost, in the first release through the new policy.
- [x] **Phase 76: Firmware Release 2 (Wi-Fi Setup Without a Cable)** - Someone with only a phone puts a frame on their network, and a frame that loses its network neither drains its battery nor forgets the network that worked. (completed 2026-12-16; the HORS LIGNE screen fix ships in fw-v1.2.9)
- [x] **Phase 77: Getting-Started Wizard and Gift Frames** - A person who receives a frame goes from the box to the first plane with a phone only: a welcome QR code on the frame, email of the account the administrator invited, switch on, Wi-Fi, place, look, first image; the first invited person to sign in from that code owns the frame. (completed 2026-12-18)
- [ ] **Phase 78: Battery Reference and Validation per Hardware Type** (MOVED to v1.5 by the owner on 2026-12-16, with field battery data from the frames' telemetry; see SEED-019) - The percentage each owner sees rests on measured references per type and on a full discharge of the live frame's new pack, with no curve change without the owner's sign-off.
- [x] **Phase 79: Flat Console (Sidebar Layout)** - The administrator Console is flatter and denser on desktop (sidebar, rows and key-value sections instead of tiles, 14px text), while the personal pages and the phone layout stay exactly as they are.
- [x] **Phase 80: One Kind of Frame (Live Frame Unification)** - The historical live frame becomes a normal frame (state in `devices/<id>/`, retirable, removable, polled and rendered like every other), and reassigning any frame keeps its data; every special case that becomes dead is deleted.
- [x] **Phase 81: Server-Level Metrics Store (System View Describes the Server)** - The poll writes server-level counters (route-directory requests, identification outcomes, source comparison, unresolved prefixes) into one database at the state root, and the Console System view reads only that, so it no longer depends on one frame's database.
- [x] **Phase 82: Flat Console on Phone** - Below 960px the administrator Console takes the flat look of the desktop Console (white page, flat rows, text tabs, 6px controls) while keeping the current floating navigation pill; the personal pages and the desktop Console stay unchanged. (completed 2026-12-15)
- [x] **Phase 83: Faster Frame Check-Ins** - A frame reacts within seconds while someone is looking at it (15 s for 10 minutes after a visit or an action), says plainly when it is slow on purpose (display off, quiet hours, battery), and stops waiting hours after a network failure (backoff capped at 1 hour). (completed 2026-12-16; the backoff cap reaches frames with fw-v1.2.9)
- [x] **Phase 84: Beta Telemetry and Tester Feedback** - Once the beta frames are in their homes, the owner reads in one place how each frame is doing (check-ins, battery, crashes, Wi-Fi, updates, display) and what each tester says, sent from the personal app in a few taps, in English and French, inside the privacy record. (added 2026-12-16 at the owner's request; completed 2026-12-17)
- [x] **Phase 86: Account and Data** - A person changes their password and e-mail address and deletes their account and personal data from the personal app in two taps, and the administrator does the same from the Console even when the person owns a frame: the frames go to Retired emptied, places and the sign-in identity are erased, and the audit log keeps the trace without the address. (added 2026-12-16 at the owner's request, before the beta; password and address change added the same evening; completed 2026-12-17)
- [x] **Phase 85: Global Audit Before Delivery** - The whole product is audited one last time (UX, UI, security, code quality and tidiness, docs and tests) before or just after the frames are delivered, and every finding is fixed or recorded with the owner's decision. (added 2026-12-16 at the owner's request; the last phase of v1.3; completed 2026-12-18)

Full phase details, owner decisions and the progress table: `milestones/v1.3-ROADMAP.md`. Requirements: `milestones/v1.3-REQUIREMENTS.md`. Audit: `milestones/v1.3-MILESTONE-AUDIT.md`.

</details>
