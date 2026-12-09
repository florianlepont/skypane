# 79-12 Frame options: the "Cadre" section, and the end of "Retire"

Owner-validated mockups. Console only (`.dashboard-shell--console`, 960 px and
up); the personal space and the phone stay byte-for-byte as they are.

## Split

| PR | Content | Depends on |
|----|---------|-----------|
| 1 | The Cadre section: Reset settings, Delete history, Factory reset (USB). Replaces the Console "Retire this frame" row, dialog and route. Removes the "Reset a frame" link above the Fleet list. | main |
| 2 | The Label row (POST `/fleet/frames/<id>/label`). | the Phase 74 label PR merged (or stacked on its branch) |
| 3 | Removal of the retired-frame concept (server, schema, strings, screen, tests, docs) and the data migration. | owner decisions Q1 and Q2 below, and the live-frame unification merged |

PR 1 keeps the "Retirés" group and the Réactiver action: rows already retired
in production must stay manageable until PR 3 migrates them.

## The four rows (PR 1 and 2)

Key, short description, 30 px secondary button, zebra rows, buttons right
aligned, 76 px minimum width, text centred.

1. Reset settings. The wake interval, the image refresh period and the LED
   return to their defaults (`wake_interval_s` and `redraw_interval_s` unset,
   `led_enabled` true). Theme, runway, quiet hours, time zone, layout,
   detection and update choices are not touched. Owner, Wi-Fi, history and
   the collection are kept. An audit row `device.reset_settings`.
2. Delete history. Empties `runway_events` (flights seen, and with them the
   airline collection, which is computed from them), `device_health` and
   `device_health_hourly` (battery) in the frame's `history.db`. No archive
   copy is made (unlike `archive_history_or_refuse`). Settings, owner, Wi-Fi,
   gallery files, diagnostics tables (`poll_cycles`, `route_lookups`,
   `wake_epochs`, `meta`) are kept. Busy guard like the other wipes. Audit row
   `device.delete_history` with the row counts only.
3. Label (PR 2).
4. Factory reset. A warning dialog; its red button opens `/fleet/reset` with
   the frame's hardware type and address in the URL fragment (never sent to
   the server), so the frame is preselected and the "type the address read
   from the chip" step stays. The USB flow is unchanged.

## Retired-frame removal (PR 3), investigation

(a) Existing retired rows. `fleet_db.park_retired` turns a frame into a
`pending_devices` row with status `retired` that keeps the device's data
directory. Possible outcomes for each such row: delete the row and the kept
data; or return the row to pairing (what Reactivate does today, which wipes
the data). Which one is right depends on the frame in the owner's hand: ask
the owner (Q1). The migration would be idempotent, atomic, run through the
existing deploy migration path after the nightly backup, and reversible from
that backup. Not written before Q1 is answered.

(b) The personal space. `companion/co_managers.py handle_remove_frame` calls
`fleet_ops.retire_frame(owner_user_id=...)`: an owner's "Remove frame" is a
retire today (frame leaves the account, history kept, an administrator can
assign it again from the Retired group). Removing the concept needs a
replacement for that owner action (Q2). Personal space stays unchanged
until then.

(c) The Phase 74 reset flow refuses retired frames and the live frame
(`prepare_verdict`); with PR 3 the retired verdict disappears, the live
frame refusal stays.

## Owner questions

- Q1. What becomes of a frame that is retired today: deleted with its data, or
  returned to pairing with a new code (its data wiped)?
- Q2. What does an owner's "Remove frame" (personal space) do once Retire is
  gone: delete the frame record, or detach it to pairing?
- Q3. "Reset settings": only the three settings named in the description, or
  every setting (theme, runway, quiet hours, time zone, layout, detection)?
  PR 1 resets the three.
- Q4. "Delete history": the gallery images of the flights are kept (the
  Factory reset dialog names the gallery separately). Confirm.

## Proof

Tests first for each operation (server unit tests, route tests with CSRF and
admin-only, a browser test of the dialogs). Computed-style comparison of the
personal space and phone against origin/main; `console_phone_snapshot.py`,
render baseline, `test_sign_in_surfaces.py` digest unchanged.
