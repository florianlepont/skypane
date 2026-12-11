---
phase: 75-firmware-release-1-frame-observability
plan: 06
status: complete
requirements: [DIAG-02, DIAG-05]
---

# 75-06 Summary: release, promotion and energy decision

- **Release.** `fw-v1.2.3` (tag commit `0f205bd5`) was cut and published by the owner on 2026-12-11 (GitHub Release 12:56 UTC, imported 13:02 UTC) through the normal workflow and `fw_publish_signed.py`. It carries the observability work of this phase and, in the same release, the energy lever bundle (#933).
- **Order.** EE04 (`d_6dbcba6f`) installed it by an administrator schedule at 13:15 UTC (`trial` then `installed`), the live frame (`d_64edfdd2`) at 13:44 UTC. The EE04 then served as the bench unit for 75-05 and was put back on production at 20:39 UTC: cable flash of the signed release image with the release boot files, provisioning to the production device URL, `devices replace-secret` on the VPS (name, owner and history kept). It enrolled and fetched its image at once, on `fw-v1.2.3`.
- **Health.** Live frame on `fw-v1.2.3`: 55 check-ins in the first 4.5 hours, cadence kept, `X-Wake-Stats` fields present, `cs=none`, `rc=0`, heap minima reported, `wr=0`, `ch=11`, no panel fault. EE04: first production check-in clean.
- **Soak.** The owner shortened the one-day observation to about seven hours (2026-12-11 evening): both frames had run the release for hours without a fault.
- **Pause drill and promotion** (2026-12-11 ~20:45 UTC, at the owner's request, run by the assistant on the VPS with the same registry functions the Release policy page calls, for each hardware type): pause `fw-v1.2.3` (`paused`, by admin), promotion attempted while paused (refused: `paused`), resume (`resumed`), promote with the release's owner note (`recommended`). End state for both types: recommended `fw-v1.2.3`, nothing paused. No audit row was written for these actions, since they did not go through the console.
- **Energy verdict (DIAG-05).** Not measured. Because `fw-v1.2.3` also carries the energy bundle, a before/after comparison cannot isolate the cost of `X-Diag`. The owner decided on 2026-12-11 to close the point without measurement. The supporting argument is that the header adds about 40 to 75 bytes to a request the frame already sends. `wakeclaim.py bound` stays available for a later release.
