---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 08
status: complete
requirements: [WIFI-02, WIFI-04, WIFI-05, WIFI-06]
---

# 76-08 Summary: firmware fixes from the bench (fw-v1.2.7, fw-v1.2.8)

- Faster setup gesture: the refresh-spacing hold is skipped for the setup screen, the hold is 3 s instead of 5, the LED blinks when the press is recognised (PR 1070).
- Sockets: httpd capped at 8 open connections, lwIP raised to 16 sockets; DHCP option 114 is not in IDF 5.3.1 (PR 1070).
- Wrong password: the known-good network is retried in the same wake, with a 15 s wake stage (PR 1070); X-Diag reports `wf=<reason>` and `wn=1`, never a network name.
- Setup screens in one language (the companion's), the refused screen D, all drawn inside the calibrated window stored in NVS (`panel_lang`, `panel_win`); masks per part and language from `gen_fault_screen.py --setup-all` (PR 1070).
- iPhone captive sheet: the vendored DNS server answered AAAA and HTTPS queries with malformed records and put EDNS before the answers; fixed in `dns_reply.c` (PR 1089, fw-v1.2.8).
- Refused setup screen kept until the owner acknowledges it (`panel.refused`, PR 1092); hint screen with the back of the casing and the keys ringed (PR 1095).

Checks: firmware host tests (`firmware/tests/run_host_tests.sh`), both board builds in CI, bench runs 2 and 3 (76-06).
