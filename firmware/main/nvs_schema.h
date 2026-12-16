/* SPDX-FileCopyrightText: 2026 YODE PTE LTD
 * SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0
 *
 * Modified from FlightPortrait (github.com/flightportrait/frame) for
 * SkyPane; the changes are listed in firmware/VENDOR.md. */
/* SkyPane NVS schema — trimmed from upstream's nvs_schema.h down to
 * everything a device remembers: the keys in the `skypane` namespace
 * on the default `nvs` partition, plus nine more in that namespace on
 * its own dedicated `secret` partition (see firmware/VENDOR.md for what
 * was removed and why). A later phase reintroducing provisioning must
 * migrate this namespace in place, never rename it — a factory reset
 * wipes the default partition's namespace wholesale, silently orphaning
 * a renamed key. */
#pragma once

#define FP_NVS_NAMESPACE "skypane"

/* Bearer token returned by POST /device/v1/setup; sent thereafter as
 * `Authorization: Bearer <token>` on every /display and /log call. */
#define FP_NVS_DEVICE_TOKEN "dev_token"

/* Last successfully blitted image hash, "sha256:<hex>" — compared
 * against the server's next `image_hash` to decide the hash-skip. May
 * also hold FP_FAULT_SCREEN_HASH after the on-device fault screen was
 * drawn — deliberately never shaped like a real server hash, so the
 * first healthy poll after recovery always redraws the real picture. */
#define FP_NVS_IMAGE_HASH "image_hash"

/* Consecutive-failure counter driving fp_backoff_seconds(n). Lives in
 * NVS, not RTC memory, because RTC memory does not survive power loss
 * or a brownout. */
#define FP_NVS_BACKOFF_N "backoff_n"

/* Boot counter — diagnostic only, emitted in the "wake reason=... boot_count=..."
 * log line. */
#define FP_NVS_BOOT_COUNT "boot_count"

/* Unsigned 8-bit, set to 1 once the first-start self-test has run and its
 * record was committed (selftest.c). Together with a boot counter of 1 and
 * the request key in the secret partition below, it decides whether the
 * self-test runs: a value present means it never runs again. Cleared by the
 * erase every flash gives the default partition, so a re-prepared frame
 * runs it once more. The name is fixed once released: shipped firmware
 * reads it. */
#define FP_NVS_SELFTEST_DONE "selftest_done"

/* u8 key in the default namespace, set to 1 once the welcome screen of a
 * frame prepared for the getting-started wizard was drawn (welcome.c):
 * absent means not drawn yet; present means the next power-on goes on to
 * the Wi-Fi setup screen. Cleared by the erase every flash gives the
 * default partition, so a re-prepared frame draws it once more. The name
 * is fixed once released: shipped firmware reads it. */
#define FP_NVS_WELCOME_SHOWN "welcome_shown"

/* Abnormal resets (panic, watchdogs, brownout, power glitch, CPU lockup)
 * counted since provisioning, sent as X-Diag rc. Written only on a boot
 * after such a reset (diag_state.c). */
#define FP_NVS_DIAG_RESET_N "diag_rst_n"

/* The last abnormal reset not yet reported, as X-Diag cs and rr: one u16,
 * the stage index (FP_DIAG_STAGES) in the high byte and the reset reason in
 * the low byte. Written with diag_rst_n on a boot after such a reset and
 * erased after a check-in the server answered with 200. */
#define FP_NVS_DIAG_CRASH "diag_crash"

/* A network entered on the setup page that the frame could not join: a u8,
 * the wifi_err_reason_t code of the refusal (never the network name).
 * Written when the candidate is dropped, sent once as X-Diag wf= and
 * erased after a check-in the server answered with 200. */
#define FP_NVS_WIFI_REFUSED "wifi_refused"

/* How the frame draws its own setup screens, as the server last said in a
 * display response (setup_prefs.h): the companion language, a u8 (0
 * French, 1 English), and the visible window, an 8-byte blob of four
 * little-endian u16 (x, y, w, h). Absent until the server sends them:
 * French and the type's default window. */
#define FP_NVS_PANEL_LANG "panel_lang"
#define FP_NVS_PANEL_WINDOW "panel_win"
/* A u8, 1 while the server says a refused network is not acknowledged
 * yet: the setup screen is then the red refused one. Absent = 0. */
#define FP_NVS_PANEL_REFUSED "panel_refused"

/* The failed-wake ring sent as X-Diag fw: a versioned, CRC-checked blob
 * (diag_ring.c), written on a failed wake and erased after a check-in the
 * server accepted. In NVS, not RTC memory, because it must outlive a power
 * loss or a brownout. */
#define FP_NVS_DIAG_RING "diag_ring"

/* The setup-mode entry state (setup_gate.h): automatic windows used since
 * the last check-in, the association-failure streak, when the last window
 * opened and the timer sleep since. A versioned, CRC-checked blob in NVS so
 * a battery swap cannot reset the budget; a bad blob reads as a spent
 * budget, so only the setup key opens the access point until the next
 * check-in. */
#define FP_NVS_SETUP_AUTO "setup_auto"

/* The networks entered on the setup page (wifi_overlay.h), one blob each
 * holding the SSID and the password together (net_blob.h): the candidate
 * not yet proven by a check-in, and the last network a check-in proved.
 * Written only by wifi_overlay.c, never logged and never sent. The
 * provisioned network in the `secret` partition below stays read-only. */
#define FP_NVS_WIFI_TRY "wifi_try"
#define FP_NVS_WIFI_OK "wifi_ok"

/* The version an in-progress or just-completed OTA trial is attempting,
 * set by ota.c before the download begins and read back after a restart
 * (fp_ota_boot_check) to classify what happened across it: trial,
 * rolled back, or interrupted. Erased once that trial has been fully
 * classified — confirmed, rolled back, or reported as interrupted. */
#define FP_NVS_OTA_TRY "ota_try"

/* "<token>;<version>" describing the OTA outcome still waiting to be
 * reported to the server, set by fp_ota_record_result. Sent as the
 * X-Ota-Result telemetry header on every /display poll while set, and
 * erased only once a poll carrying it gets back a 200 response
 * (fp_ota_result_clear) — never on a failed or unsent poll, so a result
 * is never silently dropped. */
#define FP_NVS_OTA_RESULT "ota_result"

/* The enrolment secret's own NVS partition (firmware/partitions.csv),
 * kept apart from the default `nvs` partition above so re-provisioning a
 * device (firmware/provision.sh) can never touch the token, image hash
 * or backoff keys, and so an application factory-reset of the default
 * partition can never erase the one copy of this device's credential.
 * The application only ever reads these keys — it never writes or
 * erases the `secret` partition (enrol_secret.c). */
#define FP_NVS_SECRET_PARTITION "secret"
#define FP_NVS_ENROL_SECRET "enrol_secret"

/* Device credentials, written into the same `secret` partition by
 * firmware/provision.sh alongside the enrolment secret above, so the
 * compiled image carries no credential of its own (enrol_secret.c reads
 * all seven of these keys via fp_device_creds_load). The static-IP keys
 * are optional: either all four are present, or none are — see
 * fp_static_ip_set_valid (creds.h). */
#define FP_NVS_WIFI_SSID "wifi_ssid"
#define FP_NVS_WIFI_PASS "wifi_pass"
#define FP_NVS_API_BASE "api_base"
#define FP_NVS_STATIC_IP "static_ip"
#define FP_NVS_STATIC_MASK "static_mask"
#define FP_NVS_STATIC_GW "static_gw"
#define FP_NVS_STATIC_DNS "static_dns"

/* String key in the same `secret` partition, written there by the frame
 * preparation page beside the enrolment secret: the exact value "1" asks
 * the firmware to run the first-start self-test once (selftest.c). Read
 * only, like every key of that partition. Absent on a frame prepared by an
 * older flow or by provision.sh, which is the normal case and means no
 * self-test. The name and the value are fixed once released: the page
 * writes them into every prepared frame and shipped firmware reads them. */
#define FP_NVS_SELFTEST_REQUEST "selftest_req"
#define FP_NVS_SELFTEST_REQUEST_VALUE "1"

/* String key in the same `secret` partition, written there by the frame
 * preparation page: the frame's claim token, 26 characters of the RFC 4648
 * base32 alphabet (16 random bytes). The server stores only its SHA-256; the
 * first invited account that opens the wizard with it owns the frame. Read
 * only, like every key of that partition; absent on a frame prepared by an
 * older flow. The name is fixed once released. */
#define FP_NVS_CLAIM "claim"
#define FP_NVS_CLAIM_LEN 26

/* String key in the same `secret` partition, written by the frame
 * preparation page beside the claim token and only with it: the https
 * origin of the companion site ("https://host[:port]", at most
 * FP_NVS_COMPANION_MAX characters), where the frame's setup pages send the
 * person on with the token. Read only; absent on a frame prepared by an
 * older flow or by a server without the companion's address. The name is
 * fixed once released. */
#define FP_NVS_COMPANION "companion"
#define FP_NVS_COMPANION_MAX 96

/* String key, set to "1" once after a container validation failure.
 * Absent means the frame announces the container format in its display
 * request; present means it asks for the raw image only. Cleared only by
 * an NVS erase or by a later release. */
#define FP_NVS_IMGFMT_BAD "imgfmt_bad"

/* String key, set to "1" once after a version 2 container body that was fully
 * received failed its checks or its decode. Absent means the frame may
 * announce version 2 (when the build and the day switch allow it); present
 * means it announces version 1. Version 1 handling is unchanged and keeps its
 * own FP_NVS_IMGFMT_BAD flag. Cleared only by an NVS erase or by a later
 * release. */
#define FP_NVS_IMGFMT_V2_BAD "imgfmt2_bad"
