# Phase 76: Firmware Release 2 (Wi-Fi Setup Without a Cable) - Research

**Researched:** 2026-12-11, on main at c4d8597 (fw-v1.2.3 shipped).
**Confidence:** high on the code facts below (read on this branch); medium on phone behaviour (forum reports, to be settled by the WIFI-06 matrix); low on currents (estimates until the bench).

## What the code does today

- `fp_wifi_connect()` (`firmware/main/wifi.c`) loads one network with `fp_device_creds_load()` (`enrol_secret.c`), which reads `wifi_ssid`, `wifi_pass`, `api_base` and the static-IP set from the `secret` partition and returns `FP_ERR_CONFIG` when `wifi_ssid` is missing or invalid. `state_machine.c` maps that to step `config`; `app_main.c` `fail_and_sleep()` applies the failure backoff and, from the second consecutive failure of an allow-listed step (`config` included), draws the NO CONNECTION hold screen once per outage (sentinel `FP_FAULT_SCREEN_HASH` in `image_hash`).
- A frame prepared from the console (Phase 74 D-20) has `enrol_secret` and `api_base` only: today it loops on `config` with the NO CONNECTION screen. This is exactly the "needs setup" state.
- `secret` is opened read-only by the application (`fp_nvs_get_str_from(FP_NVS_SECRET_PARTITION, ...)`); only `firmware/provision.sh` writes it. The default `nvs` partition (0x6000 = 24 KB, namespace `skypane`) holds the token, hash, backoff, boot count, OTA and diag keys.
- Hold screens (`hold_screen.c`): a committed 1-bpp ink mask stamped on an on-device dithered dark field; masks come from `firmware/tools/gen_fault_screen.py`, which renders the server's own status canvas (`server/plane/render/giant/status.py`, English text, Anton font) and is proven byte-identical by `server/test_*_screen_mask.py`. Both panel sizes have their own mask (`*_800x480.h`). A full-screen bitmap would cost 960 KB, so runtime content must be drawn, not stored.
- Wake bound: whole-wake budget `CONFIG_SKYPANE_WAKE_BUDGET_S` = 460 s, per-stage sums with static asserts in `wake_deadline.h`; 7.3-inch blit budget 190 s, 13.3-inch 70 s. A 10-minute window cannot run inside a normal wake.
- Wake causes: `app_main.c` already maps `ESP_SLEEP_WAKEUP_EXT0/EXT1` to the `button` token of the log contract, with a comment that no button is wired. `enter_deep_sleep()` arms only the timer.
- Keys: KEY0 GPIO5, KEY1 GPIO3, KEY2 GPIO2 on both boards, idle high with the internal pull-up, pressed low (`hardware/SECOND-HARDWARE-MEASUREMENTS.md` 9a-9c). All three are RTC GPIOs (0-21) on the ESP32-S3, so `esp_sleep_enable_ext1_wakeup(mask, ESP_EXT1_WAKEUP_ANY_LOW)` works. In deep sleep the digital pull-up is off: the RTC pull-up must be held (`rtc_gpio_pullup_en`, RTC_PERIPH domain kept on), which is the sleep-current cost to measure.
- Image size: fw-v1.2.3 is 1,380,352 bytes (13.3-inch) and 1,118,208 bytes (7.3-inch) against the CI gate of 2,182,348 (90 percent of 0x250000): about 800 KB of headroom. SoftAP, `esp_http_server`, the DNS responder and `qrcodegen` are estimated at 60 to 120 KB together. Not a constraint; measure with `idf.py size-components` in the first build.

## Phone behaviour (WIFI-01, WIFI-06)

- Detection probes: iOS and macOS fetch `captive.apple.com/hotspot-detect.html` and treat anything other than the "Success" page as a portal; Android fetches `connectivitycheck.gstatic.com/generate_204` (and `www.google.com/gen_204`) and treats anything other than a 204 as a portal; Windows fetches `www.msftconnecttest.com/connecttest.txt`. The IDF 5.3.1 captive-portal example answers every DNS A query with the AP address (`DNS_SERVER_CONFIG_SINGLE("*", "WIFI_AP_DEF")`) and redirects unknown paths with a 302 to `/` with a non-empty body (iOS needs content). Never answer 204 or "Success": that tells the phone it has internet and suppresses the portal.
- iOS 26: a developer reports that a local ESP32-style portal that popped up reliably on iOS 18 now fails in the automatic sheet ("network connection was lost") while Safari on any address still reaches it (Apple developer forum thread 805035, unanswered). So the printed address and a second QR to `http://192.168.4.1` are not optional.
- Android Private DNS: in "automatic" mode Android tries DNS over TLS and falls back to plain DNS on a network without internet, so the wildcard responder works; in "strict" mode (a named provider) DNS never reaches the frame, so neither the pop-up nor a hostname works, but an IP literal does. Some Android builds reported no pop-up when the probe resolves to a private address. Answer: the IP literal is always printed and encoded.
- DHCP option 114 (RFC 8910) would announce the portal directly, but `ESP_NETIF_CAPTIVEPORTAL_URI` exists only from IDF 5.4 (`esp_netif_types.h`); 5.3.1's DHCP server has no such option. Deferred to the IDF bump.
- Join QR: `WIFI:T:WPA;S:<ssid>;P:<pass>;;` is read by the iOS camera (since iOS 11) and the Android camera or Google Lens; special characters `\ ; , : "` must be escaped, which the chosen alphabet avoids.

## Design answers for the open decisions

- **Passphrase:** 8 characters from `ABCDEFGHJKMNPQRSTUVWXYZ23456789` (31 symbols, no 0/O, 1/I/L): about 39.6 bits, regenerated each session with `esp_random()` while the RF subsystem is on (true random source), kept in RAM only. WPA2 needs 8 to 63 characters, so 8 is the floor.
- **QR:** a 22-character SSID plus 8-character passphrase gives a join payload under 45 bytes: version 3 at error-correction M (up to 42 bytes in byte mode) is too tight, version 4-M (62 bytes) fits; the address QR (`http://192.168.4.1`, 18 bytes) fits version 2. Cap at version 4 on device, fixed at build time; at 8 px per module a version-4 code (33 modules plus quiet zone 4) is 328 px, which fits both panels. Render black modules on a white box, not on the dithered field (cameras need contrast).
- **Runtime text:** the SSID suffix and the passphrase need a glyph set of 4 hex digits plus the 31 passphrase symbols. Generate a 1-bpp glyph atlas from the same Anton font with `gen_fault_screen.py` (new `--atlas` output), so the CI container remains the only source of masks.
- **Screen content:** headline "WI-FI SETUP" / "CONFIGURATION WI-FI", three numbered steps (scan the code or join `SkyPane-XXXX` with the password, then the page opens or go to `192.168.4.1`, then choose your home network), the passphrase large, the two QR codes. The existing status screens are English only; this one is read by relatives, so it carries French first and English second, checked for fit on 800x480.
- **Testing the network before the phone leaves:** in APSTA the AP follows the STA channel when the STA joins, so the phone drops for a few seconds; it usually rejoins the same SSID. The portal can therefore try the association (not the server check-in) and report "joined" or "password refused" (`WIFI_REASON_AUTH_FAIL`, `4WAY_HANDSHAKE_TIMEOUT`, `HANDSHAKE_TIMEOUT`) to a page that polls `/status`. Spike on the bench; if phones do not rejoin reliably, keep the panel as the only feedback (D-04 fallback).
- **Scan list:** an AP-mode scan (`esp_wifi_scan_start`, passive, in APSTA) lists nearby SSIDs on the page so the user picks rather than types; the list stays between the frame and the phone (never logged, never sent).
- **Entry rule state (D-02):** NVS key `setup_auto` (blob: automatic windows used since the last 200, unix time of the last automatic window) and RTC counter of consecutive association failures (an association failure is `fp_wifi_connect()` returning a join timeout or a disconnect reason, not `FP_ERR_CONFIG`, not SNTP, DNS, TLS or HTTP). The 24 h spacing uses the RTC clock, which survives deep sleep; after a power loss the clock reads 1970, and the rule then uses the sum of planned sleeps since the last window (kept with the counter) so a battery swap cannot reset the spacing. The counter resets on a 200 check-in. Pure function `fp_setup_gate_decide(state, now, event)` in `setup_gate.c`, host-tested.
- **Unprovisioned frame:** no overlay network and no `wifi_ssid` in `secret` opens a window at once on first power-on (it is still an automatic window: the ceiling of 3 applies, then the key).
- **Short key press:** a key wake whose key is released before the hold time ends is a normal poll (a "refresh now"), counted as a wake like any other; it never opens setup mode.
- **Setup wake budget:** window 600 s + panel draw (190 s on 7.3-inch, 70 s on 13.3-inch) + candidate test (join 15 s, SNTP 10 s, enrol 15 s, display 20 s, download 30 s, blit) stays one deadline constant in `wake_deadline.h` with static asserts; the task watchdog is fed by the portal loop.
- **Current (estimate, to be measured):** ESP32-S3 SoftAP without power save draws roughly 90 to 110 mA with beacons, about 17 mAh per 10-minute window. Three automatic windows are about 50 mAh, a few percent of the pack, so the careful budget holds even through a week-long outage.

## Pitfalls to design against

1. A wrong password entered on a working frame must not lose the working network (stage then commit, D-04).
2. An association failure must not be confused with a server outage: the gate reads only the Wi-Fi join result, so a VPS outage never opens the access point.
3. The setup screen must not stay on the wall: the first 200 after setup forces a redraw because `image_hash` holds a setup sentinel.
4. The panel and the radio are never on together: draw the screen, power the panel off, then start the AP; after the window, stop the AP before any draw.
5. The NVS ring and the overlay share 24 KB: the overlay is two small entries (SSID up to 32 bytes, password up to 64 bytes each), well within.
6. The log contract is frozen: new lines (`setup open`, `setup close`, `wifi candidate ok/fail`) go in `firmware/VENDOR.md` and `check_log_contract.sh`; no line ever prints an SSID or a password.
7. `X-Diag` and `X-Wake-Stats` stay frozen (`stub-server/test_measured_fields_freeze.py`); a setup wake that ends with a check-in reports the same fields as any wake.

## Sources

- ESP-IDF v5.3.1: `examples/protocols/http_server/captive_portal/main/main.c`, `components/esp_netif/include/esp_netif_types.h` (no option 114), `components/lwip/apps/dhcpserver/dhcpserver.c`; master `esp_netif_types.h` (`ESP_NETIF_CAPTIVEPORTAL_URI = 114`); PR espressif/esp-idf#12971.
- RFC 8910, Captive-Portal Identification in DHCP and Router Advertisements.
- Apple developer forums thread 805035 (iOS 26 captive detection), thread 716079.
- esp32.com captive portal threads (Android DNS encryption, DHCP options), components `nordesems/esp-captive-portal`.
- Project Nayuki QR Code generator (MIT), capacity tables.
