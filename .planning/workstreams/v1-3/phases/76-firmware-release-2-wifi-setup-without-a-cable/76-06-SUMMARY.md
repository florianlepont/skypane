---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 06
status: complete
requirements: [WIFI-01, WIFI-02, WIFI-03, WIFI-04, WIFI-05, WIFI-06, WIFI-08]
---

# 76-06 Summary: the bench on the EE04, three runs

- Bench unit: the EE04 (7.3-inch), production firmware against the production server, serial captured on the owner's Mac. Three runs, guided one step at a time in French.
- Run 1, 14 Dec, fw-v1.2.6: the key gesture works from deep sleep (keys A, B, C; on USB the frame stays awake, so Change Wi-Fi then RESET is used instead); iPhone joins by QR and saves the network with Safari opened by hand; a wrong password keeps the known-good network with no crash; Change Wi-Fi opens setup at the next check-in. Found: setup screen cropped by the mat, about 1 min before the screen, the page's web server out of sockets (`accept errno 23`), fallback to the known-good network only at the next wake, no feedback for a refused password. Fixes went to 76-08 and 76-09 (fw-v1.2.7).
- Run 2, 15 Dec, fw-v1.2.7: LED blink at 3 s, screen in about 30 s and whole inside the calibrated window, green "Wi-Fi connecté" band, wrong password falls back in the same wake with the red band and the companion "Refusé" row. iPhone still had no automatic captive sheet: the vendored DNS answered AAAA and HTTPS queries with malformed records; fixed in `dns_reply.c` (PR 1089, fw-v1.2.8), with the refused setup screen kept until acknowledged (PR 1092) and the hint screen with the casing back (PR 1095).
- Run 3, 16 Dec, fw-v1.2.8, live (owner refused an image board): wrong password, red band and red REFUSÉ setup screen via Réessayer, cleared by "J'ai compris"; right password, green band then normal image; empty 10 min window, hint screen then back on the working network; quiet hours, display off and retired screens; app and Console Wi-Fi rows at each step. All seen by the owner on glass and on his phone.
- iPhone captive sheet: it opens by itself on fw-v1.2.8 (seen 16 Dec, EE04 on USB). After a QR join from the Camera app iOS does not present the page until the Camera is left (Apple DTS, no workaround for a web page). The owner chose on 16 Dec to keep the Wi-Fi QR as it is.
- Found on run 3: the HORS LIGNE fault screen ignores the calibrated window and is cropped by the mat. Fixed in PR 1117 (fault screen drawn inside the stored window, plus a 1 KB HTTP tx buffer for the "Buffer length is small" header warning), ships in fw-v1.2.9.
- Not run, deferred by the owner when he closed the phase: the two Android phones of the matrix, router off for hours (B5), server unreachable (B6), the current measurements (B10). The window budget of B5 and B6 is covered by `firmware/tests/test_setup_gate.c`.
- The setup screen on the 13.3-inch wall frame was checked by the owner himself (B8 second line, said on 16 Dec).
- Boxes in `76-BENCH-CHECKLIST.md` stay for the owner to tick; the results are recorded there and in `76-PHONE-MATRIX.md`.

Checks: serial logs on the owner's Mac (`~/skypane-bench/serial-wifi-setup-2026-12-14.log`, `serial-iphone-2026-12-16.log`); `stub-server/test_no_wifi_secret_in_logs.py`; check-ins and X-Diag read through the ops endpoint.
