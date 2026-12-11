---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 04
status: complete
requirements: [WIFI-01, WIFI-03, WIFI-04, WIFI-05, WIFI-08]
---

# 76-04 Summary: the setup session on the frame

- `setup_portal.c` / `setup_page.h` (new, pure, `tests/test_setup_portal.c`): routing (every unknown path, phone probes included, 302 to the page), query and form decoding, the `creds.h` checks, and the pages of the validated mockups (D-12): network list, password page, a network typed by name, done page, French unless the browser's first language is English. Names escaped in text, percent-encoded in links; the password never appears in a page.
- `dns_server.c/.h`: vendored from the IDF 5.3.1 captive-portal example (VENDOR.md), name parsing bounded by the packet end, 1 to 4 questions.
- `wifi_setup.c` (new): with the radio off, a passphrase from the hardware RNG (`bootloader_random_enable()`, rejection sampling in `setup_screen.c fp_setup_pass_make`) and the setup screen drawn; then, panel off, the WPA2 access point `SkyPane-XXXX` on the channel of the strongest network found by one scan (else 6), two stations at most, wildcard DNS and the HTTP server for the window. A saved network is staged (76-03); the done page gets 5 s, then everything stops and the passphrase is zeroed.
- Entry (`app_main.c`): any of the three keys (A, B, C on the enclosure) held 5 s from boot opens a user session; the setup gate (76-01) now runs on every failed poll (no network, association failure, other) and is persisted by `setup_flow.c` (RTC between wakes, NVS `setup_auto` only when a counter or the last window changes, so a healthy wake writes nothing); a 200 resets it; a 200 carrying `"wifi_setup": true` (parsed permissively, `validate.c fp_wifi_setup_resolve`) opens a user session after the healthy wake (D-11). A session that saved a network sleeps 2 s so the next, normal wake tests it.
- Owner additions of 11 Dec: any of the three keys opens setup (the enclosure's letters are not mapped to the board's keys, and none has another role); when a window closes with nothing saved, the QR code (no longer valid, each window has its own passphrase) is replaced by the hint screen "Maintenez A, B ou C pendant 5 secondes" (`setup_hint.c`, mask generated from `setup_screen.py build_setup_hint`, `server/test_setup_hint_mask.py`, `tests/test_setup_hint.c`). The NO CONNECTION screen leaves the hint in place.
- Wake class: `fp_wake_guard_rearm()` restarts the budget when a session opens, `FP_WAKE_SETUP_BUDGET_S` = guard wait + screen blit + AP up 15 s + window + AP down 10 s + hint blit + 30 s margin (`tests/test_wake_deadline.c`, both panels).
- Deviations: the candidate is tested on the next wake (a normal one under the normal budget) rather than in the setup wake, so the setup budget stacks no join stages; the key choice moved from one Kconfig GPIO to the three `FP_PIN_KEY0..2` (`SKYPANE_SETUP_KEY_HOLD_MS` kept); no association test on `/status` in APSTA (left to the 76-06 bench spike if needed).
- Image size (CI): EE02 0x1A0000 (30% of the slot free, main was 0x150000), EE04 0x130000 (49% free). Note for 76-06/76-07: `FP_WAKE_STAGE_OTA_S` (90 s) assumes ~1.05 MB at 12 KB/s; the EE02 image is now 1.63 MB, so the OTA stage relies on real throughput well above that floor. Measure the OTA download time on the bench.
- To measure on the bench (76-06): sleep current with the RTC pull-ups held for the three keys (RTC peripherals stay powered), the key hold on the EE04 (key GPIOs never measured there), phones on the captive page.

Checks: firmware host tests (36 suites), log contract, secret read-only, production config (static), comment-history and function-size gates; both board builds and the full CI green on PR 966.
