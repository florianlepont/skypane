---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 05
status: complete
requirements: [WIFI-01, WIFI-08]
---

# 76-05 Summary: the server side, Change Wi-Fi, no secret on the server

- Capability (`server/firmware/versions.py`): `CAPABILITIES = {"wifi_setup": "fw-v1.3.0"}` and `has_capability(fw_version, name)`. The floor is a placeholder; 76-07 sets it to the release's tag (tests read it by name).
- Change Wi-Fi request (WIFI-08, D-11): stored as `devices/<id>/wifi_setup_request.json` (`server/wifi_setup_request.py`: when and by whom, nothing about a network) rather than a fleet.db column, so no schema step; the device server's display 200 answer adds `"wifi_setup": true` once to a capable firmware and removes the file (`take`), and never sends it to an older firmware, which keeps the request waiting.
- Companion (`companion/wifi_change.py`, `pages/wifi_change_card.py`, validated mockups of 11 Dec): a "Wi-Fi" group on Frame settings after the Frame group (one "Change Wi-Fi" row; once asked, "Change requested" with the next check-in time, a "Pending" pill and "Cancel the request"); the first row of the Console's Frame section (a button, or Cancel with who asked and when). Two POST routes, device-scoped for owner, co-managers and administrators, anti-forgery token; an administrator who posted from the Console goes back there. Refused for a firmware without the capability (the row says the frame needs an update first). Audited: `device.wifi_change_request` (ok, denied, failed) and `device.wifi_change_cancel`; labels in the Activity page. No flash toast: the page itself shows the new state.
- `stub-server/test_no_wifi_secret_in_logs.py`: the real device server on loopback, the setup sequence with the firmware's header shapes, marker strings for a network name and password put in an extra header, extra log-entry keys and a refused diagnostics field; every file under the state root, every database row and the server output are searched. Checked that it fails when a marker is put in a log message (which the server prints).
- Docs: ARCHITECTURE.md (join order, the overlay store in `nvs`, the secret-partition rule, the setup wake, the display field, the request file in the persistent-state map). There is no `firmware/PROTOCOL.md`; the display answer is described in ARCHITECTURE.md's device firmware section. Design skill: page-patterns and the "as of" line.
- Console preparation hint (Task 1, mockup validated 12 Dec): the Prepare and Reset commit answers carry `phone_setup` (`console/prepare.py phone_setup`, the capability of the release just written); the "Frame ready" panel shows "At its first wake, the frame shows a QR code: its Wi-Fi is set from a phone." under "First contact · Not yet" only when it is true, and hides it once the frame has made contact. Placed on the finished panel rather than a "Not yet" row of a list: the page has no list of prepared frames any more.

Checks: new tests (companion 12, stub-server 3, server 9), the companion suite (all pass after updating the route, CSRF, access-matrix and render-baseline tables for the two new routes), ruff, mypy, function-size and comment-history gates.
