---
phase: 76-firmware-release-2-wifi-setup-without-a-cable
plan: 02
status: complete
requirements: [WIFI-01, WIFI-05]
---

# 76-02 Summary: the setup screen and its QR code

- `server/plane/render/giant/setup_screen.py` (new module rather than a `status.py` kind, like `build_pairing`): the fixed part of the screen in the calm composition (link glyph, "CONFIGURATION WI-FI", giant "WI-FI", scan instruction, network and password labels, the "SkyPane-" prefix, three numbered steps), French first and English second, for 1200x1600 and 800x480; `setup_layout()` (QR boxes, run-time text positions), `glyph_atlas()` (the 33 run-time characters at the value size, 1 bpp as Pillow draws them in a "P" canvas) and a preview renderer.
- `firmware/tools/gen_fault_screen.py`: `--screen setup` writes `setup_screen_mask*.h`; `--setup-layout` writes `setup_screen_layout*.h` (positions, fixed strings, glyph table). Portrait mask 900x1450 (about 163 KB in the image), landscape 345x415.
- `firmware/main/setup_screen.c`: input checks (4 hex digits, 8 characters of `ABCDEFGHJKMNPQRSTUVWXYZ23456789`), the join payload `WIFI:T:WPA;S:SkyPane-XXXX;P:XXXXXXXX;;` (version 3, 29 modules) at medium error correction, automatic mode and mask, never boosted, the same settings as `server/label_qr.py`; white box with a four-module quiet zone; run-time text from the atlas; `FP_SETUP_SCREEN_HASH` = `setup:wifi`. The payload buffer is zeroed after use.
- Vendored Project Nayuki `qrcodegen` 1.8.0 C, unmodified (MIT); `firmware/VENDOR.md` "Other Third-Party Files" with hashes, licence text in `firmware/NOTICE`.
- Tests: `firmware/tests/test_setup_screen.c` (both panel profiles: validation, payload, refusal leaves the buffer untouched, outside the QR boxes only white ink is added to the plain hold screen, determinism); `server/test_setup_screen_agreement.py` (headers equal the generator output, the compiled firmware render equals its hold screen plus the server's run-time parts byte for byte on both sizes, layout keeps boxes and text clear and on the canvas, the longest payload keeps 29 modules, vendored hashes). Module added to the mypy list.
- Deviation: the plan put the run-time positions and glyphs in `setup_glyphs*.h`; they are in `setup_screen_layout*.h`. The QR check compares the whole rendered frame with the server's drawing from the vendored Python encoder, which is stronger than reading module matrices back.
- Not wired into a wake (76-04).

Checks: host tests (32 suites), the three mask suites, ruff, mypy, function-size, comment-history and attribution checks pass locally; ESP-IDF builds of both boards in CI.

## Simplified after the owner's review (2026-12-11)

The owner found the first screen too busy and asked whether the network name and password are needed when the QR code is there. They stay as the fallback for a phone that does not read the code, printed small at the bottom (24 and 28 px on 1200x1600, 13 and 18 px on 800x480, at the owner's request) under "Si le code ne marche pas · If the code does not work". Removed: the giant "WI-FI" line and the second QR code (the portal address 192.168.4.1 moved into the same small fallback block, labelled "Page", also at the owner's request). The join QR code is larger (12 px per module on 1200x1600, 7 on 800x480).
The owner also dropped the "Une page s'ouvre : choisissez votre box" sentence and its English line as useless: the on-screen text is now only "scan this code with your phone camera", in French and English.
