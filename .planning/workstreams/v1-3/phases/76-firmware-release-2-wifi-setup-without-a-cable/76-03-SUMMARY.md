---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 03
status: complete
requirements: [WIFI-02, WIFI-07]
---

# 76-03 Summary: networks entered from a phone, kept only after they worked

- `firmware/main/wifi_overlay.c` (new): the only writer of the setup-page networks in the default `nvs` partition, namespace `skypane`: `wifi_try` (candidate) and `wifi_ok` (known-good). `stage`, `commit` (known-good written, candidate erased, one commit), `drop`, `load`; buffers zeroed after use; logs never carry an SSID or password.
- `firmware/main/net_blob.c` (new, pure): one network is one blob (version, SSID, password), validated with the `creds.h` rules on both sides. Deviation: the plan named four keys (SSID and password apart); one blob per network means a power cut can never pair a new SSID with an old password. `tests/test_net_blob.c`.
- `firmware/main/wifi.c`: `fp_wifi_connect()` joins in the `fp_net_plan()` order within the same 15 s budget. A candidate is tried alone, with the whole budget, on the wake that tests it; if it does not associate it is erased and the next wake uses the known-good or secret network. Known-good then secret share the budget. A frame with only its secret network makes the same single join as on fw-v1.2.3, static-IP set included (DHCP is restarted only after a try that applied the set). No network at all returns `FP_ERR_NEEDS_SETUP`. The channel hint is used only when the first try is the network it was learned on. `fp_wifi_attempts()` counts over every network tried (server cap is 16). New: `fp_wifi_joined_candidate()`, `fp_wifi_assoc_failed()`, `fp_wifi_network_changed()`.
- `firmware/main/state_machine.c`: `FP_ERR_NEEDS_SETUP` gives the step token `setup` (listed in the Log Line Contract; not a NO CONNECTION screen; not an `X-Diag` step, so the X-Diag grammar is unchanged). A 200 from the display request commits a tested candidate; a failed enrolment or display request drops it (D-04).
- `firmware/main/api_client.c`: the API base is read alone (`fp_api_base_load`), so a frame whose network came from the setup page needs no Wi-Fi keys in `secret`.
- `firmware/tests/check_secret_read_only.sh` (new, in `firmware.yml`): fails on any `nvs_flash_erase_partition`, any named-partition open outside `nvs_util.c` or for writing, and any other use of the secret partition than init, deinit and read.
- Deferred to 76-04, with the access point: persisting the setup-gate counters (association failures, reset after a 200). Feeding them now would spend the automatic-window budget with no window to open. `fp_wifi_assoc_failed()` is the input they need.
- Dropped: the bench-only fault-injection option that staged a fixed candidate. It would have put a network name and password into a build configuration, and the bench (76-06) comes after the setup page of 76-04, which stages candidates for real.
- `check_nvs_golden.sh` not touched (it checks the `secret` image, same as 76-01).

Checks: host tests (31 suites), log contract, secret read-only guard, production config (static), comment-history and function-size gates pass locally. The ESP-IDF builds of both boards run in CI (no Docker daemon in this session).
