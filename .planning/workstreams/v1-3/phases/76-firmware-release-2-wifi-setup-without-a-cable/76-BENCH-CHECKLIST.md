# Phase 76 bench checklist (plan 76-06)

Status: first run on 2026-12-14 evening with the owner (EE04 on fw-v1.2.6, production server, serial captured on the owner's Mac). Results below are recorded by the assistant from the session; boxes stay for the owner to tick. Fixes go to 76-08 and 76-09, released as fw-v1.2.7, then B1 to B9 run again.

No box in this file may be ticked by an automated agent. Only the owner ticks a box after observing the result, or asks the assistant to tick it from the evidence he pasted, and the Result and Date fields say which.

## Setup

- Bench unit: the EE04 (`seeed-ee04-7in3-spectra6`). Both owner frames already run fw-v1.2.6, which contains the whole Wi-Fi setup code of 76-01 to 76-04, so the bench runs on the production firmware against the production server: no cable flash, no bench key, no bench server.
- The server must offer the capability to fw-v1.2.6 for the Change Wi-Fi drill (B7): `server/firmware/versions.py` `CAPABILITIES["wifi_setup"]` set to `fw-v1.2.6` and deployed.
- Serial: the EE04 on USB to the Mac (fw-v1.2.5 and later stay awake while a computer is attached), `firmware/monitor.sh` or `~/skypane-bench/serial-capture.sh`. Lines quoted below are the firmware's own log lines.
- Server side: the frame's check-ins, `X-Diag` and image through the ops endpoint or the Console (memory note on VPS access).
- Guide the owner one step at a time, in French, with each full command again.

## Checkpoints

### B1. Key, hold time, short press

Observed: works only when the frame sleeps (on USB it stays awake and ignores the keys); about 1 min from the press to the screen (57 s refresh-spacing hold, then a 31 s refresh); the screen is cropped by the mat (the firmware ignores the calibrated margins).

- [ ] Hold A for about 5 s on a sleeping frame. Repeat with B and with C.
  - Expected: `setup key held`, then the setup screen (QR, `SkyPane-XXXX`, passphrase, `http://192.168.4.1`), then `setup ap up ch=<n> nets=<n> err=ESP_OK`.
- [ ] Press A briefly (under 1 s).
  - Expected: an ordinary early poll, no setup screen, no `setup key held`.
  - Result:
  - Date:

### B2. Phone joins and saves the same network

Observed: iPhone (iOS 26) joins by QR; no captive sheet; the address failed with `connexion perdue` while the page's web server ran out of sockets (`httpd_accept_conn ... (23)`); with cellular data off and Safari opened, the page loaded, the network was saved (23:25:01) and committed after a 200 check-in.

- [ ] Scan the QR with the iPhone, open the page (by itself or at `http://192.168.4.1`), choose the home network, type its password.
  - Expected: `setup network saved`, `setup end result=...`, `wifi candidate staged`, then on the next wake `wifi candidate committed` after a 200 check-in; the normal image replaces the setup screen.
  - Result:
  - Date:

### B3. Wrong password on a working frame

Observed: candidate dropped after three association failures, no crash; the frame went back to the known-good network only at its next wake (23:31), not in the same wake. Nothing tells the owner the password was refused.

- [ ] Open setup by key, enter the home network with a wrong password.
  - Expected: `wifi candidate dropped`, the frame stays on its known-good network and checks in normally on the same or the next wake.
  - Result:
  - Date:

### B4. Unprovisioned first boot

- [ ] Only if a frame with no network is available (otherwise recorded as not run): power it up.
  - Expected: setup opens by itself with no key press.
  - Result:
  - Date:

### B5. Router off

- [ ] Switch the bench access point off for several hours (owner's choice of when; can run overnight).
  - Expected: after 3 consecutive failed joins, one automatic window of 10 min; at most one per 24 h and 3 in total; the frame keeps its failure backoff between windows; back on the network when the router returns, no window afterwards.
  - Result:
  - Date:

### B6. Server unreachable

- [ ] With the frame's Wi-Fi up but the server unreachable (for example the phone hotspot without data as its network, or an owner-chosen equivalent).
  - Expected: no automatic window (a DNS, TLS or HTTP failure never opens setup), normal backoff.
  - Result:
  - Date:

### B7. Change Wi-Fi button

Observed: the request was handed at the next check-in (23:23:33) and setup opened in that wake. Works with the frame on USB (Change Wi-Fi then RESET).

- [ ] Press Change Wi-Fi on the EE04's page in the Console or the app.
  - Expected: setup opens after the frame's next check-in, once; the request is cleared afterwards and does not reopen setup on the following wakes.
  - Result:
  - Date:

### B8. Setup screen replaced on both panel sizes

- [ ] 800x480 on the EE04 (during B1/B2).
- [ ] 1200x1600 on the wall frame at the 76-07 install: long press on A, read the screen on glass, let the window close with no entry, the frame stays on its network and the normal image comes back.
  - Result:
  - Date:

### B9. No Wi-Fi secret reaches the server

- [ ] After B2, grep the server logs for the SSID and the password typed in B2 (through the ops endpoint), and read the `X-Diag` values of those check-ins.
  - Expected: no match; `X-Diag` carries only the existing reason and channel fields.
  - Result:
  - Date:

### B10. Measurements

- [ ] Deep-sleep current with the key wake armed, compared with `hardware/SLEEP-CURRENT.md` (only if the owner has the meter at hand; otherwise recorded as not measured).
- [ ] Access-point current over one window (Phase 47.1 method), to confirm or adjust the D-02 numbers in `setup_gate.h`.
  - Result:
  - Date:

## Results recorded in

- `76-PHONE-MATRIX.md` (phones), `hardware/BRINGUP-LOG.md` (key, hold time, drills), `hardware/SLEEP-CURRENT.md` (B10).

## Runs 2 and 3 (fw-v1.2.7 on 15 Dec, fw-v1.2.8 on 16 Dec)

Recorded by the assistant from the live sessions; the boxes above stay for the owner.

- B1: LED blinks at 3 s, setup screen in about 30 s, whole inside the calibrated window.
- B2: iPhone saves the network; the captive page opens by itself on fw-v1.2.8 (not while the Camera app is in front, an iOS behaviour).
- B3: wrong password falls back in the same wake; red band on the picture, red REFUSÉ setup screen via Réessayer, Refusé row in the app and the Console, all cleared by J'ai compris.
- B7: Change Wi-Fi from the app and the Console, with the confirmation sheet and waiting block.
- Right password: green band on one picture, then the normal image; Connecté pill in the app and the Console.
- Empty 10 min window: hint screen, then back on the working network.
- Other screens seen live: quiet hours, display off, retired. HORS LIGNE is cropped by the mat (fault screen ignored the calibrated window): fixed in PR 1117 for fw-v1.2.9.
- B8 13.3-inch: checked on the wall frame by the owner himself (said on 16 Dec).
- Not run when the owner closed the phase on 16 Dec: B4, B5, B6, B9 by hand (covered by `stub-server/test_no_wifi_secret_in_logs.py`), B10, Android phones.
