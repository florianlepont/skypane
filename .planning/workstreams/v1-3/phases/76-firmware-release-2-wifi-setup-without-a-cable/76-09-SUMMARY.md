---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 09
status: complete
requirements: [WIFI-02, WIFI-08]
---

# 76-09 Summary: refusal and success feedback on the server, app and Console

- Display answer: a `panel` object (`lang`, `window`) for firmware with the `setup_panel` capability (fw-v1.2.7); the language is the pending or last Change Wi-Fi requester's, else French.
- Refusal: the X-Diag report is stored (time and reason only, `server/wifi_setup_result.py`); the picture carries the red bottom band "Mot de passe incorrect / Resté sur l'ancien Wi-Fi. Réessayez depuis l'app SkyPane." until acknowledged (`wifi_band.py`); app and Console Wi-Fi rows show "Refusé" with Réessayer and J'ai compris (POST `/wifi-change/ack`, audited).
- Success: one picture with the light green band "Wi-Fi connecté", a short sleep after it (at most 90 s, PR 1089), and a green "Connecté" pill on the app and Console rows.
- Change Wi-Fi confirmation sheet (panel thumbnail, time pill, three steps) and the livelier waiting block (PR 1100); a frame in setup is not shown as "No contact"; Console fleet dots (PR 1101).
- All from mockups the owner approved (project files `phase-76/maquettes/`). Delivered in PRs 1070, 1089, 1092, 1095, 1100, 1101; deployed (production on main f1e64f8 on 16 Dec).

Checks: companion and stub-server tests for the bands, rows and routes; `stub-server/test_no_wifi_secret_in_logs.py`; live bench run 3 (76-06).
