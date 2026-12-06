# Phase 73: Rollout runbook for the fleet-aware update policy

For the owner and the operator. Public repository: no host names, device
addresses or secrets appear here; hosts are written `<public-host>` and
`<companion-host>`.

## 1. Nothing is deployed by this phase

- Merging the Phase 73 pull requests changes the repository only. No workflow
  was triggered, no host was touched and no frame was offered anything.
- A production deploy waits for the Phase 47.1 gate (the baseline window,
  47.1-09) or for the owner's explicit release, whichever comes first. Until
  one of the two, production keeps running the release it runs today.
- When would a deploy be next? At the first production deploy the owner starts
  after that gate has passed (or after the owner says "release it"). That one
  deploy carries everything merged since the last deploy, this phase included.
  There is no scheduled date and nothing deploys on its own. Check the gate
  before starting it; the deploy itself is the manual workflow described in
  `deploy/README.md` ("Production deploy (started by hand)") and is never
  started by an agent.
- Merging the phase does not change what a frame does today. After a deploy, a
  frame still gets an automatic offer only once an administrator has promoted a
  release for its hardware type (section 5).

## 2. What the phase adds

- Each hardware type can have one recommended ("promoted") release. Frames set
  to Install automatically follow it; nothing is promoted by default.
- An administrator can pause a release for a type (also after frames received
  it), mark it critical, cancel a promotion, and give one frame its attempts
  back ("Retry"). A breaker pauses a release by itself when frames of two
  different owners of a type fail early on it.
- Each frame has its own page, Frame settings (`/devices/<id>/frame-settings`
  on `<companion-host>`), reached from the gear on the frame's row in
  Account, My frames. It groups the frame's name, who can manage it (inline,
  no dialog), its updates, a link to what the frame reports, and Remove this
  frame or Leave this frame. Home is unchanged.
- On the Updates group an owner (or co-manager, or administrator) can press
  Install on an offered update, switch Install automatically on or off, and
  cancel an accepted update before the frame installs it. There is no Later
  button and no postponement: with automatic updates off, the promoted release
  simply stays offered until the owner installs it or switches automatic
  updates on.

## 3. Caveats found during execution

Read these before the first deploy and before any rollback.

1. **An administrator's install in progress at deploy time restarts its
   attempts.** Attempts are now counted per frame and per release. A schedule
   written by the previous release carries its counter on the schedule, so
   after the upgrade each frame gets 3 fresh attempts on it. Before a deploy,
   open the Releases page of each hardware type: if an update shows as
   scheduled or installing, wait for it to end or accept the extra attempts.
2. **Rolling back the server loses the new policy.** The previous release
   ignores the registry's `policy` object and drops it at its next registry
   write: the recommended pointer, every pause, the breaker's evidence and each
   frame's history disappear. Two of those losses deserve attention:
   - a pause that coincides with the scheduled release is lost, so the
     schedule is offered again to every frame, paused or not;
   - the previous release counts attempts on the schedule, so a schedule can
     fail for the whole type again after several frames fail.
   An owner's "ask first" choice and accepted version are dropped on the next
   save of that frame's settings by the previous release, so that frame reads
   as automatic again. Every other loss leaves frames with no automatic offer.
   After rolling forward, re-check the Versions page (what is promoted, what is
   paused) and ask owners who chose to be asked to confirm their choice before
   promoting anything again.
3. **Device addresses live in the policy rows.** The registry's policy rows and
   the device report are keyed by each frame's hardware address, so they are
   private state. No page may show them (the leakage tests pin this for owners,
   co-managers and the admin pages) and a registry document must not be pasted
   into a public issue. The log line written when the breaker pauses a release
   carries only the version and the type.
4. **No type has a promoted release on ship day.** The first deploy changes no
   frame's behaviour. Frames get no automatic offer until an administrator
   promotes a release for their type, and that is done per type.
5. **Frames do not affect each other.** The first frame to install a release
   does not cancel the offer for the other frames of the type, and one frame's
   failures stop only that frame after its 3 attempts; they never fail the
   type. Only frames of two different owners failing early on the same release trips
   the breaker.

## 4. Migration notes

- Forward-only and expand-only. The registry document gains a `policy` object
  and each frame's `device_config.json` gains at most two keys
  (`update_mode`, stored only as `ask`, and `update_accepted_version`). The
  previous release still reads every post-migration file; it simply ignores and
  later drops the new parts (caveat 2).
- An empty policy is never written, and a frame's update keys are omitted while
  at their default, so an untouched registry or frame file keeps its bytes. The
  stub-server measured-fields freeze and the golden hashes are unchanged.
- Bounds: the policy keeps at most 64 versions per map and 512 frame rows per
  map; larger or malformed input is trimmed on load, never raised.
- An unrecognised stored `update_mode` reads as "ask me", a missing or
  unreadable config reads as automatic, and neither offers anything until a
  release is promoted.

## 5. Operator steps on ship day

Do these in order, only after the gate (section 1) allows a deploy.

1. Read section 3, caveat 1: check each hardware type's Releases page for an
   update in progress.
2. Start the production deploy by hand as described in `deploy/README.md`.
   Do nothing else on the server.
3. Confirm the day-one state. On the Versions page (`/console/versions`, from a
   frame's Versions view in Fleet, the "Fleet release policy" row) each type
   reads "No promoted release". Frames poll and receive no offer: a frame's
   Frame settings shows its installed version and no card.
4. Do not promote anything yet. Install the release explicitly (Releases page)
   on the second hardware type's frame first, then on the live frame, as
   before. An explicit install ignores quiet hours, but a frame reporting a
   battery reading below 3700 mV on that request is not offered it until a
   later poll reads at least 3700 mV (an unknown reading does not hold it).
5. When both are healthy, promote it per type on the Versions page. Automatic
   frames take it at their next allowed wake (outside quiet hours, battery
   reading of at least 3700 mV on that request). Frames set to ask first show
   an "Update available" card on Frame settings and wait.
6. Watch the rollout card ("Rollout in progress": up to date, waiting, in
   error) and the Frames in error block until every frame is up to date.

## 6. Pause, breaker and critical

- **Pause switch.** On the Versions page, Pause on a release stops all offers
  of it for that type at once, whatever a frame already received. A paused
  release cannot be promoted. Resume brings it back; "Resume and clear the
  failures" also clears the failure evidence and every frame's attempts on it.
  A frame in the middle of installing finishes (the offer was already
  delivered); frames not yet offered get nothing.
- **Breaker.** Frames of two different owners of one type reporting an early
  failure or a rollback of the same release within 72 hours of its promotion
  (or of the administrator's schedule of it) pause it automatically, with the
  reason "Paused automatically after failures for N owners". The owner is the
  one the fleet database records (co-managers are not owners); a frame it does
  not know counts as an owner of its own. Every counted failure counts, a
  failed download included. One frame, or one owner's frames, never pause it:
  with a single owner the breaker cannot trip, and each frame still stops after
  its own 3 attempts. Read the failures before you resume: resuming clears the
  evidence.
- **Critical.** Mark a release critical only for an urgent fix. It lifts one
  thing: a frame whose owner chose to be asked first no longer waits for the
  owner. It never reaches a frame in quiet hours, never a frame whose battery
  reading is below 3700 mV on that request (a missing reading counts as low),
  and never a paused release, a frame out of attempts, or a frame that already
  runs that build. Every install otherwise follows the next wake outside quiet
  hours.

## 7. Rolling back

1. Prefer pausing. Pause the release on the Versions page: it takes effect at
   the next poll with no deploy and loses nothing.
2. To put frames back on an older build, use Revert on the Releases page (an
   administrator's explicit install, which may downgrade and ignores quiet
   hours).
3. To roll the server back to the previous release, follow "Rolling back" in
   `deploy/README.md` and then read section 3 caveat 2. Immediately after,
   verify that no scheduled release was un-paused, re-check the Releases page,
   and after rolling forward re-check the Versions page before promoting.

## 8. Reading Frames in error and Retry

The last block of the Versions page, "Frames in error", lists only frames that
used their 3 attempts on a release they do not run. A row shows the frame's
name (a link to its Versions view), the version it still runs and
`3/3 attempts`. Waiting frames and frames with attempts left are not listed.
Look at the frame's Versions view for its last installation (Installed, Failed
or Rolled back, and "This frame stays on <version>"), fix the cause (battery,
Wi-Fi, a bad image), then press Retry on that row. Retry gives that one frame
its attempts back on that one release, is recorded in Activity as "Frame
retried", and leaves every other frame alone.

## 9. Verification checklist for a local or staging instance

Use a scratch state directory, never the production one. Tick each item.

- [ ] Run the automated proof first: `server/firmware`, `stub-server/test_update_policy_*.py`,
      `stub-server/test_ota_offer.py`, `stub-server/test_ota_fleet_regression.py`,
      `stub-server/test_measured_fields_freeze.py` and the companion
      `test_release_policy_*`, `test_update_settings_*`, `test_frame_settings_page.py`
      and `test_firmware_frames.py` files all pass.
- [ ] Import two releases of one type. On the Versions page the type reads "No
      promoted release", and a frame polling the device server gets no
      `firmware` in its display response.
- [ ] Promote the newer release. A frame on Install automatically is offered
      it at its next poll outside quiet hours with a reported battery of at
      least 3700 mV, and not with a lower or missing reading or inside quiet
      hours.
- [ ] Schedule a release for a frame (Releases page): a poll reporting a
      battery of 3650 mV is offered nothing and the schedule stays
      cancellable; a poll reporting at least 3700 mV, or no reading at all, is
      offered it, also inside quiet hours.
- [ ] With two frames of the type, let one install: the other is still
      offered it.
- [ ] Switch one frame to ask first on its Frame settings page: the Update
      available card shows, nothing is offered until Install is pressed, and
      Cancel on the "Update on its way" card brings the offer back.
- [ ] Pause the release: both frames, including one that already received the
      offer, get nothing on their next poll. Resume: they are offered it again.
- [ ] Make frames of two different owners fail the release inside 72 hours
      (report a failure token for each): the release is paused with "Paused
      automatically". One frame failing alone, or two frames of one owner, does
      not pause it.
- [ ] Make one frame fail 3 times: it appears under Frames in error with
      `3/3 attempts`; the other frame is unaffected; Retry clears only that row.
- [ ] Mark the release critical: an ask-first frame is offered it without
      pressing Install, but still not in quiet hours or on a low battery.
- [ ] Open every page above as an owner and as a co-manager, in English and
      French, and confirm no hardware address, token, other frame's version,
      attempt count or the words "breaker" or "paused" appears on an owner page.
- [ ] No page offers Later or any postponement, in either language.
- [ ] `server/firmware/test_policy_compat.py` passes: it rewrites the registry
      the way the previous release does and checks that frames then receive no
      automatic offer.

## 10. Decisions left to the owner

- When to start the first production deploy (section 1): after the gate or by
  explicit release.
- Whether to promote the first release per type immediately after the deploy
  or after the explicit installs on the second type and the live frame (the
  order in section 5 assumes the latter).
- Whether to keep the 72-hour breaker window and the two-owner threshold
  (both are constants and can be changed in a later change).
