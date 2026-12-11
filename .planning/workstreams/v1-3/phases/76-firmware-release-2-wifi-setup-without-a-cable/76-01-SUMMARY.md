---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 01
status: complete
requirements: [WIFI-02, WIFI-03, WIFI-07]
---

# 76-01 Summary: pure decisions of the Wi-Fi setup release

- `firmware/main/creds.c`: `fp_net_plan()` orders the networks a wake tries (candidate, known-good, secret), skips an entry that fails the validators, tries a duplicate once and moves the static-IP set to the earlier duplicate of the secret network. It returns `FP_NET_NEEDS_SETUP` only when nothing is tried and the secret partition has no `wifi_ssid`, `FP_NET_CONFIG_ERROR` when its keys are present but invalid. Six new cases in `tests/test_creds.c`.
- `firmware/main/enrol_secret.c`: `fp_secret_net_load()` (absent, valid or invalid, read only) and `fp_api_base_load()` added beside `fp_device_creds_load()`, which is unchanged and still the only caller path: the switch happens in 76-03.
- `firmware/main/setup_gate.c`: `fp_setup_gate_decide()` implements D-02 (window 600 s, 3 association failures in a row, 24 h spacing, 3 automatic windows between check-ins; a key opens a user session and changes nothing; a 200 resets). The spacing holds after a lost clock through the timer sleep counted since the last window. One versioned, CRC-checked NVS blob `setup_auto` (20 bytes); a bad blob reads as a spent budget. `tests/test_setup_gate.c` covers a five-day router outage (3 windows), a server outage (none), an unprovisioned frame, a clock lost mid-outage, the key, the reset and the blob.
- `firmware/main/nvs_schema.h`: new key `setup_auto`; no existing key changed. `firmware/VENDOR.md` lists the new files.
- Deviation: the plan named `firmware/tests/check_nvs_golden.sh`; it checks the `secret` image the console builds, not the default namespace, so it was not touched (same finding as 75-02).
- Not wired into any wake: a build of this plan behaves like fw-v1.2.3.

Checks: host tests (30 suites) pass, log contract, comment-history and function-size gates pass locally. The ESP-IDF builds of both boards run in CI (no Docker daemon in this session).
