# Stack Research

**Domain:** Photo display mode for a 6-colour e-ink frame fleet (SkyPane v1.4 "Photo")
**Researched:** 2026-12-18
**Confidence:** HIGH for versions, wheels, licences and Pillow capabilities (checked on PyPI and by installing and running the wheels); MEDIUM for the browser HEIC behaviour (WebKit bug reports, no Apple documentation); MEDIUM for rendering quality (only a timing benchmark was run; there was no on-glass trial)

## Bottom line

**No new runtime dependency is needed for v1.4.** Everything except HEIC
decoding on the server is covered by Pillow 13.0.0 (already pinned), the
stdlib and the QR encoder already vendored in the repository. HEIC from
iPhones is handled without a server decoder:

1. iOS Safari already transcodes photo-library picks to JPEG when the file
   input's `accept` list does not name HEIC.
2. A small vanilla-JS step in the companion decodes the picked file in the
   browser (`createImageBitmap`, which honours EXIF orientation), reduces it
   to about 2400 px on the long side and uploads a JPEG. Safari decodes HEIC
   natively, so a HEIC picked from the iPhone *Files* app also arrives as JPEG.
3. The server accepts only JPEG/MPO, PNG and WebP. A HEIC that still arrives
   (desktop Chrome/Firefox uploading a `.heic` file) gets a clear bilingual
   refusal: "export as JPEG".

`pillow-heif` 1.9.0 is the documented fallback if the owner wants server-side
HEIC. Its cost (26 MB of bundled native libraries, a **GPLv2** binary wheel,
and a large HEVC decoder exposed to untrusted uploads) is not worth it for the
small share of uploads it would save.

## Recommended Stack

### Core Technologies (all already present)

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Pillow | 13.0.0 (pinned, hash-locked; latest on PyPI, released 2026-10-16, cp314 manylinux wheels) | Decode JPEG/MPO/PNG/WebP, EXIF orientation, reduce, crop/fit, rotate, enhance, quantise, re-encode the stored copy | Already the one imaging dependency. Verified on the 13.0.0 wheel: WebP ✓, AVIF ✓, libjpeg-turbo 3 (`jpg` 6.2) ✓. **HEIF is not in Pillow core**: only AVIF is registered. Floyd-Steinberg quantise of 1200×1600 against the 6-ink palette takes **0.028 s**, and autocontrast plus saturation takes 0.038 s |
| Python stdlib | 3.14 (Ubuntu 26.04 `python3`) | `secrets`/`uuid` for photo ids, `hashlib` for content addressing, `os`/`atomic_io` for storage and deletion, `sqlite3` for photo metadata in `fleet.db`, `random` for no-repeat rotation | No new module is needed. Storage and privacy are a file-layout and access-control problem, not a library problem |
| `server/vendor/qrcodegen.py` (Project Nayuki) | 1.8.0, vendored byte for byte, MIT | QR code on the "Ajoutez vos photos" invitation screen | **The repo already generates QR codes.** `server/label_qr.py` exposes `encode()` (ECC MEDIUM), `qr_matrix()` and `qr_svg()`, and `server/plane/render/giant/setup_screen.py` already draws a QR (`QrBox`) on a panel screen in the frame-screens style for both panel sizes. Reuse them; do not add `qrcode` or `segno` |
| Vanilla JS in the companion (served through `companion/js_minify.py`) | n/a | Client-side decode, orientation, reduce before upload; the crop UI with pointer events; showing the server-rendered 6-colour preview | The companion has no JS libraries or bundler. A crop rectangle plus a drag handler is about 150 lines. `createImageBitmap(file, {imageOrientation: "from-image"})` plus `<canvas>.toBlob("image/jpeg", 0.9)` covers orientation and reduction |

### Supporting Pillow APIs to use (no new library)

| API | Purpose | When to Use |
|-----|---------|-------------|
| `Image.open(fp, formats=["JPEG", "MPO", "PNG", "WEBP"])` | Restricts which decoders untrusted bytes can reach | Every photo upload. **Include `"MPO"`**: modern phone JPEGs that carry a second image (Ultra HDR gain map, depth or portrait data) open in Pillow as format MPO. Leaving it out would refuse ordinary phone photos (MEDIUM confidence; test with a real Pixel/iPhone JPEG) |
| Header-first size check, then `Image.MAX_IMAGE_PIXELS` | Decompression-bomb guard | Same pattern as `illustrations.validate_illustration_file()`. Photos need their **own** cap: the illustration cap of 40 MP refuses a 48 MP iPhone "HEIF Max" or a 50 MP Android JPEG (8064×6048 = 48.8 MP). Suggest about 60 MP for photos, while keeping Pillow's own bomb error on |
| `img.draft("RGB", (w, h))` / `Image.thumbnail()` | Decode a large JPEG at 1/2, 1/4 or 1/8 scale in libjpeg (DCT scaling) | Before resizing any JPEG. It cuts decode memory and time several-fold on a 1-vCPU VPS. Does not apply to PNG or WebP |
| `ImageOps.exif_transpose(img)` | Apply EXIF orientation 2–8 | Always, right after decode and before any crop. The client step already rotates, but the server must not trust the client |
| `ImageOps.fit()` / `Image.crop()` + `resize(LANCZOS)` | Fill the calibrated visible window with a stored crop centre or rectangle | At render time, per (photo, panel profile, orientation) |
| `Image.transpose(ROTATE_90 / ROTATE_180 / ROTATE_270)` | Frame orientation (portrait, landscape, upside down) | Photo render path only: compose in the logical orientation, then rotate the finished panel canvas before packing |
| `ImageOps.autocontrast(cutoff=…)`, `ImageEnhance.Color/Contrast/Brightness`, `ImageFilter.UnsharpMask` | Pre-processing before dithering | The concept trials showed that autocontrast plus saturation is the main quality lever. Keep the saturation boost moderate (about 1.2–1.4), because skin tones break up into red and yellow speckles above that. Freeze the values only after the skin-tone trial |
| `Image.quantize(palette=…, dither=Image.FLOYDSTEINBERG)` | 6-colour error diffusion | Reuse `server/plane/dither.panel_palette_image()` (exactly 6 entries, no padding), but in a **new** `server/photo/` render module, so the plane rendering and `server/fixtures/golden` stay byte-identical |
| `save(format="WEBP", quality≈85, method=4)` with no `exif=` | The stored reduced copy | WebP at about 2000 px on the long side is roughly 200–500 KB, well under the 1 MB per-photo target. Re-encoding without passing `exif` **strips GPS and camera metadata**, a privacy requirement. JPEG q85 is the fallback where WebP is missing (the same pattern as `_cached_thumbnail()`) |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| Existing pytest + Playwright | Upload, crop and preview tests | Fixture photos must be generated in tests or be public-domain/CC0 samples with recorded provenance (including skin-tone samples). No user photos and no artist images in the repo |
| `scripts/check_function_size.py` | 80-line function gate | The photo pipeline splits naturally into validate, decode, normalise, store, render and pack. Keep each step small |

## Installation

```bash
# Nothing to install for the recommended path.
# server/requirements.in stays: Pillow==13.0.0, requests==2.34.2
```

Only if the owner later chooses server-side HEIC (see below):

```bash
# add to server/requirements.in, then scripts/lock-deps.sh
pillow-heif==1.9.0   # requires pillow>=13.0.0; register_heif_opener() at import
```

## Error diffusion: what Pillow gives and what it costs to go further

- Pillow's palette quantiser offers only **Floyd-Steinberg or none**, with
  Euclidean RGB matching and raster (not serpentine) scanning. It is fast
  (0.03 s per 1200×1600 frame).
- A pure-Python alternative (Atkinson, Stucki, serpentine, perceptual colour
  distance with an RGB→index cache) is possible with zero dependencies, but it
  was measured at **about 7.3 s per 1200×1600 frame** in this container. That
  is fine for a one-off render per (photo, profile, crop), cached as
  `panel.bin`, but too slow for a live preview on every crop drag.
- Recommendation: ship **Floyd-Steinberg plus tuned pre-processing**, and
  dither against the darkened `PALETTE_RGB` (the on-glass-adjusted values in
  `server/panel_format.py`), which already matches the real ink better than
  nominal sRGB. Add an Atkinson or serpentine variant only if the skin-tone
  trial shows Floyd-Steinberg failing. Even then, render it once per saved
  crop, never per request.
- Render once and cache: the companion preview is the same server-rendered,
  dithered PNG as the frame image, recomputed when the crop is saved. That
  answers the concept's open point "preview rendered by server or browser":
  the server renders it, so the preview cannot drift from the panel.

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| Client-side reduce plus iOS transcoding, server refuses HEIC | `pillow-heif` 1.9.0 (released 2026-11-24, BSD-3 source, **GPLv2 binary wheel**, cp314 manylinux_2_28 x86_64/aarch64 wheels, 5.7 MB download, about 26 MB installed: libheif 1.23.7, libde265 1.1.3, x265 4.3) | Owners regularly upload `.heic` files from a desktop browser, or the client step proves unreliable. Cost: a new hash-locked dependency outside the "stdlib + Pillow + requests" rule; the GPLv2 x265 encoder shipped even though only decoding is needed (licence-compatible with the AGPL-3.0 project, since x265 is GPLv2-or-later, but it needs a COMPLIANCE.md and VENDOR-style note); and libde265 as attack surface for untrusted uploads, with several heap-overflow CVEs in 2025–2026, so pin and track upgrades. Verified working: decode of a 4032×3024 HEIC in 0.15 s, with orientation applied on decode |
| Floyd-Steinberg via `Image.quantize` | Pure-Python Atkinson or serpentine diffusion | The skin-tone trial fails with Floyd-Steinberg. About 7 s per frame, so cache the result |
| Manual crop (default centred fill of the visible window) | Automatic subject or face detection (OpenCV, mediapipe) | Never in this stack: hundreds of MB of native wheels for a convenience feature. Manual crop is already in scope |
| Vendored `qrcodegen.py` | `segno` / `qrcode` from PyPI | None. The vendored encoder is already hash-verified and used on panel screens |
| Server-rendered dithered preview | Dithering in the browser (canvas) | None: two implementations would drift from the panel output |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| `pillow-heif` by default | GPLv2 wheel, 26 MB of native code, HEVC decoder CVE surface, breaks the stdlib+Pillow+requests rule, all for a case iOS already transcodes | Browser transcoding plus a clear refusal, as above |
| `pyheif`, `imagemagick`/`wand`, `libvips`/`pyvips` | System packages or heavier native stacks; ImageMagick on untrusted input has a long CVE record | Pillow |
| `numpy` / `opencv-python` / `scikit-image` for dithering | Large native deps for a 7 s worst case that caching already absorbs | Pillow `quantize`, or a pure-Python loop if needed |
| Third-party JS (Cropper.js, heic2any, browser-image-compression) | The companion has no JS dependency pipeline; heic2any embeds a large libheif WASM blob | Vanilla `createImageBitmap` + `<canvas>` + pointer events |
| Keeping EXIF in the stored copy | GPS position and device data of private photos | Re-encode without `exif=` |
| Encrypting photos at rest with a key on the same VPS | Adds code and key handling, but does not stop someone with root on the box (the operator), so it gives no real protection against admin access | File mode 0600 under `devices/<id>/photos/`, no admin route that serves photo bytes, real `unlink` on delete, and an explicit backup decision (exclude via `skypane_backup._is_known_excluded`, or accept a retention window and state it in `/frame-data` and `COMPLIANCE.md`) |
| Raising the global `upload_form.MAX_UPLOAD_BYTES` (4 MB) | It guards the illustration upload too | A photo-specific cap. About 4 MB is enough after the client-side reduction; allow up to about 20 MB only if the no-JS path is supported. Caddy sets no body limit on the companion routes today (only `/api/ops/*`), so the app cap is the guard |
| `Image.getdata()` | Deprecated, to be removed in Pillow 14 (2027-10-15); it warns in 13.0 | `get_flattened_data()`, or `tobytes()` |

## Stack Patterns by Variant

**Panel 1200×1600 Spectra 6 (portrait) and 800×480 7.3" (landscape):**
- Store one reduced copy per photo (about 2000 px on the long side), never per panel.
- Crop is stored as a normalised rectangle (fractions of the image), so the same crop intent applies to both panels and to every orientation.
- Render per (photo id, panel profile, visible window, orientation, crop) and cache the packed image. The existing SHA-256 content addressing then makes an unchanged photo free on the device.

**Artist collection:**
- Same render path, with images under the state root (outside the repo) and a provenance and agreement record per image. No extra library.

**Server-driven rotation pace:**
- No stack change. `sleep_s` in the `/device/v1/display` response already drives the wake interval, so no firmware dependency is expected.

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|-----------------|-------|
| Pillow 13.0.0 | Python 3.14 (`cp314` manylinux_2_27/2_28 x86_64 wheel on PyPI) | Already deployed. Bundles libwebp, libavif and libjpeg-turbo |
| pillow-heif 1.9.0 (only if adopted) | `pillow>=13.0.0`, Python ≥3.11, `cp314` manylinux_2_28 x86_64/aarch64 wheels | Its own version floor matches the current Pillow pin, so both must move together on future upgrades |
| `qrcodegen.py` 1.8.0 (vendored) | Any Python 3 | Hash-checked by `server/test_label_qr.py` |

## Sources

- PyPI JSON API, `pillow` and `pillow-heif`: latest versions, release dates, `requires_python`, `requires_dist` and cp314 wheel files (HIGH)
- `pillow_heif-1.9.0` wheel, `LICENSES_bundled.txt`: "binary wheels: GPLv2"; bundled libheif 1.23.7 (LGPLv3), libde265 1.1.3 (LGPLv3), x265 4.3 (GPLv2) (HIGH)
- Local install and run of Pillow 13.0.0 and pillow-heif 1.9.0: feature checks, HEIC round trip, timings (HIGH)
- https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html: 13.0 security fixes (decompression-bomb bypasses, quantize crash); no HEIF or dithering changes (HIGH)
- https://developer.apple.com/forums/thread/743037, https://bugs.webkit.org/show_bug.cgi?id=267277, https://bugs.webkit.org/show_bug.cgi?id=303803: iOS picker transcodes to the first non-wildcard accepted type and converts HEIC by default (MEDIUM, behaviour varies by iOS version; verify on a real iPhone)
- https://ubuntu.com/security/notices/USN-8573-1, https://osv.dev/vulnerability/CVE-2026-45383, https://feedly.com/cve/CVE-2026-54241: libde265 memory-safety CVEs 2025–2026 (MEDIUM)
- Repo: `server/vendor/VENDOR.md`, `server/label_qr.py`, `server/plane/render/giant/setup_screen.py` (QR already present); `server/plane/dither.py`, `server/panel_format.py`; `companion/post_actions.py`, `companion/upload_form.py`, `server/plane/illustrations.py` (4 MB and 40 MP caps); `deploy/Caddyfile` (HIGH)

---
*Stack research for: SkyPane v1.4 Photo*
*Researched: 2026-12-18*
