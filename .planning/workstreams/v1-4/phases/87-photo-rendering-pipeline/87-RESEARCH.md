# Phase 87: Photo Rendering Pipeline - Research

**Researched:** 2026-12-19
**Domain:** Server-side image ingest (Pillow), 6-colour error diffusion against a measured palette, panel geometry (window × orientation), on-glass trial logistics, CI guards
**Confidence:** HIGH for code integration, Pillow behaviour and timings (run in this container); MEDIUM for the trial delivery path (traced in code, not exercised); LOW–MEDIUM for colour quality (nothing seen on glass yet; that is the point of the trial)

## Summary

Everything this phase needs is in Pillow 13.0.0 and the stdlib. The tests in this container overturned three assumptions from the milestone research. Each changes the plan:

1. **`"MPO"` must not go in `Image.open(formats=...)`.** In Pillow 13.0.0, `formats=["JPEG","MPO","PNG","WEBP"]` raises `KeyError: 'MPO'` on any input that is not a JPEG, because MPO has no `Image.OPEN` entry of its own. MPO files (phone JPEGs that carry a gain map or depth data) already open through `"JPEG"`, with `im.format == "MPO"` and `n_frames == 2`. Use `formats=("JPEG", "PNG", "WEBP")` and accept `im.format in {"JPEG", "MPO", "PNG", "WEBP"}`. [VERIFIED: run in this container]
2. **Pillow carries the JPEG comment (COM marker) through `save()`.** It does so even after `exif_transpose`, `convert` and `resize`, because it reads `im.info["comment"]`. EXIF, ICC and XMP are *not* carried. Rebuilding the image from its pixels (`Image.frombytes(mode, size, im.tobytes())`) before encoding is required, not optional. After the rebuild, the stored JPEG holds only SOI, APP0 (JFIF), DQT, SOF0, DHT and SOS. [VERIFIED]
3. **Floyd-Steinberg against a *measured* palette costs no more than against the nominal one.** `rgb.quantize(palette=<1×1 P image holding any 6 RGB triples>, dither=FLOYDSTEINBERG)` returns indices in palette order, so indices 0..5 map straight to `IDX_BLACK..IDX_GREEN` and `pack_panel()`. That takes 0.03 s at 1200×1600. A complete photo render (fit, pre-process, dither, rotate, place, pack) measured **0.06–0.11 s on EE02 and 0.02–0.03 s on EE04**, and the result is deterministic. Pure-Python Atkinson diffusion took **20.8 s** at 1200×1600 here, which rules it out for any live path. Ordered (Bayer) dithering done with C-level Pillow ops took 0.05 s. [VERIFIED]

Geometry is simpler than CONTEXT feared. The poll already hands each frame's cycle a **resolved** `HardwareProfile` (`frame_window.resolve_profile(profile, margins)`, in `fleet_cycle._cycle_profile_kwargs` and in the device server's `byos_calibration.drawn_profile`). Its `visible_window` is the frame's calibrated window, or `None` for "draw on the whole panel". The 13.3" portrait type **cannot hold per-frame margins today**: `frame_window.validate()` refuses with `REASON_NOT_LANDSCAPE`, and `frame_calibration` refuses to save them. So on EE02, "fill the calibrated visible window" means "fill all 1200×1600 pixels". The photo geometry function should take the resolved profile, so a future portrait window would flow through unchanged.

The on-glass trial needs **no new code on production**. On a held frame, the display-off hold draws its screen once and then leaves `panel.bin` alone. The device server serves whatever `devices/<id>/panel.bin` holds. The reactive fast window (15 s check-ins for 10 min, armed by visiting the frame's page) also applies while the display is off. A short press on the setup key polls at once. A packed EE02 trial image compresses with gzip to about 510 KB, about 680 KB in base64. That fits one `scripts/vps_exec.py --stdin-file` call under the 1 MiB ops body cap.

**Primary recommendation:** Build `server/photo/` (`ingest.py`, `geometry.py`, `palette.py`, `tone.py`, `render.py`) on Pillow C ops only. Its imports are limited to `server.panel_format`, `server.hardware`, `server.frame_window` and `server.visible_window`, with its own palette image. Ship Floyd-Steinberg via `Image.quantize` against the measured palette, with range compression to the measured black and white, a gentle tone curve and saturation that is weaker in skin hues. Run the trial as contact sheets on display-off frames. Pin the result with per-profile × orientation golden hashes of synthetic inputs.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Ingest (decode, orient, ICC→sRGB, reduce, strip, re-encode) | API / Backend (`server/photo/ingest.py`, pure bytes→bytes) | — | It must run server-side whatever the client did (PITFALLS 2). Phase 89's upload route calls it later |
| Geometry (profile, orientation → canvas, window, rotation) | Backend (`server/photo/geometry.py`, pure) | — | Phases 90 and 91 reuse one function (CONTEXT discretion item) |
| Pre-processing and dithering | Backend (`server/photo/tone.py`, `palette.py`, `render.py`) | — | The server renders the preview too (phase 91), so preview and glass cannot drift |
| Packing to the wire format | Shared module `server/panel_format.pack_panel()` | — | Called, never edited |
| Trial delivery to glass | Ops (owner command endpoint + device server serving `panel.bin`) | Device (fast window, key press) | Temporary and manual; nothing is committed that changes production behaviour |
| Storage, quota, access | — (phase 89) | — | Out of scope; ingest returns bytes and touches no disk |

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

### Stored copy (pre-decided at v1.4 scoping, not re-asked)
- **D-01:** The stored copy is a JPEG reduced to panel size (1600 px on the long side), about 300 KB, recompressed with no EXIF/GPS/ICC/comment field. The original is never kept. This settles the roadmap's open "1600 vs 2000 px" question: 1600 px.

### On-glass trial
- **D-02:** The skin-tone trial runs on BOTH real frames: the owner's 13.3" EE02 wall frame (it may show trial images instead of planes for a few hours) and the 7.3" EE04 (the testers' frame type). Parameters must look right on both sizes before they are frozen.
- **D-03:** Trial images are Florian's OWN photos (6 to 8, covering faces/skin tones, a backlit portrait, a sunset gradient, a green landscape, a dark indoor shot). They are never committed to git, never put in `.planning/`, never uploaded as CI artifacts; they live only on the VPS / Florian's Mac for the trial. Committed tests use synthetic images generated in the test only.
- **D-04:** Claude asks Florian for the photos at trial time and guides him one step at a time (French), the way bench sessions are run (see memory ee04-bench).

### Palette
- **D-05:** MEASURE the six real inks. The frame shows six solid colour patches; Florian photographs them in daylight; the measured RGB values become a photo-only palette in `server/photo/`. Error diffusion runs against the measured palette and maps back to the same six indices for `pack_panel()`. The trial compares the measured palette with the current `server/panel_format.PALETTE_RGB`. `PALETTE_RGB` and `server/plane/dither.py` are never edited.

### Look
- **D-06:** Target look is NATURAL: soft, faithful colours, fine dither, faces right, even if the image looks a little pale from a distance. No "poster" punch. Concretely: gentle tone curve rather than aggressive autocontrast, moderate saturation (weaker in skin hues), lower-noise dithering preferred if it keeps faces clean.

### Claude's Discretion
- Dithering kernel(s) compared in the trial (Floyd-Steinberg via `Image.quantize`, Atkinson or serpentine, blue-noise ordered), within the "natural" target.
- How trial images reach each frame (temporary served image on the wall frame, bench server for the EE04) and how long the wall frame is off planes, kept short.
- Whether rendering is done on demand or pre-rendered and cached: time it on VPS-1-class CPU and pre-render if it threatens the 25 s fleet deadline.
- Exact pixel cap, ICC conversion details, JPEG quality.
- Mapping (hardware profile, orientation, margins) -> canvas size + window + rotation, as one function reused later by 90/91.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PHOTO-03 | Each upload is oriented from its EXIF data, reduced to the panel's size and recompressed; the original file and every metadata field (GPS included) are never stored | §Ingest pattern (verified allow-list quirk, comment carry-over, `frombytes` rebuild, marker-scan test); in-memory bytes→bytes API |
| FIT-01 | A photo fills the frame's calibrated visible window by default, on both panel sizes | §Geometry (resolved profile → window; EE02 = whole panel; transpose after dither; `visible_window.place`); "no white band" behaviour test |
| FIT-03 | Pre-processing (contrast and saturation) before 6-colour dithering, chosen after a trial that includes skin tones on a real panel | §Palette measurement, §Tone pipeline, §Trial protocol (contact sheets, parameter grid, both frames) |
| FIT-04 | Photo rendering is a separate path: plane rendering and its golden fixtures stay byte-identical | §Isolation (import-boundary subprocess test, own palette image, no edits to `dither.py`/`PALETTE_RGB`/goldens, image-file CI guard) |
</phase_requirements>

## Project Constraints (from CLAUDE.md)

- Runtime dependencies are stdlib, Pillow and requests only (`server/requirements.in`: Pillow==13.0.0, requests==2.34.2). **No numpy.** Nothing new is installed in this phase.
- Code, comments and docs are in English. **No plan, phase, decision or requirement IDs in comments** (`scripts/check_comment_history.py check` runs in CI). Do not write "D-05" or "Phase 87" in `server/photo/`. Point to a doc instead, for example a new `hardware/PHOTO-PALETTE.md` that records how the palette was measured, as `hardware/ENCLOSURE-VISIBLE-WINDOW.md` does for the window.
- Functions are at most 80 lines (`scripts/check_function_size.py check --max 80 server …`).
- mypy checks only the files listed in `pyproject.toml` `[tool.mypy] files`. Add every new `server/photo/*.py`, and keep the annotations valid on Python 3.13 and 3.14 (no PEP 695 syntax).
- Tests assert behaviour, never source text (`companion/test_suite_guards.py`). Import-boundary checks inspect `sys.modules` in a child interpreter, following the `server/test_import_boundaries.py` pattern.
- Every new file needs an SPDX header (`scripts/check_spdx_headers.py check`). Server code is `AGPL-3.0-only`.
- Coverage gate at the measured floor: new modules need their tests in the same plan.
- GSD workflow: edits go through `/gsd-execute-phase`.
- Production actions (display off on the wall frame, writing a trial `panel.bin`) need Florian's go-ahead for each action. VPS commands run through `scripts/vps_exec.py` (memory: vps-access).

## Standard Stack

### Core (all already present)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Pillow | 13.0.0 (pinned; same in this container) [VERIFIED: `PIL.__version__`] | Decode, `exif_transpose`, `ImageCms`, `draft`, `thumbnail`/`fit`, `ImageEnhance`, `point` LUTs, `quantize`, `transpose`, JPEG encode | Already the one imaging dependency. The wheel bundles libjpeg-turbo (`jpg` 6.2), libwebp 1.6.0 and littlecms 2.19 [VERIFIED: `PIL.features`] |
| `PIL.ImageCms` | bundled (littlecms2 2.19) | Embedded ICC (for example Display P3) → sRGB | `convert("RGB")` ignores ICC (PITFALLS 6) |
| stdlib `io`, `hashlib`, `dataclasses` | 3.14 in production (3.13 here) | In-memory bytes, golden hashes | — |

### Shared repository modules the photo package may import
| Module | Imports it pulls in | Use |
|--------|--------------------|-----|
| `server/panel_format.py` | nothing from the server | `pack_panel`, `IDX_*`, `padded_palette`, `PALETTE_RGB` (read only, as the trial's "current palette" baseline) |
| `server/hardware.py` | `server.device_policy`, `server.panel_format` | `HardwareProfile`, `VisibleWindow`, `REGISTRY`, keys |
| `server/frame_window.py` | `server.hardware` | `resolve_profile`, `Margins` (tests and trial) |
| `server/visible_window.py` | nothing from the server | `place(inner, size, window)`: pastes into the panel and extends the edge pixels under the mat |

[VERIFIED: a fresh interpreter importing these four loads only `server`, `server.device_policy`, `server.frame_window`, `server.hardware`, `server.panel_format`, `server.visible_window`: no `server.plane.*`]

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| FS via `Image.quantize` (0.03 s) | Pure-Python Atkinson or serpentine FS | 20.8 s per 1200×1600 frame here (about 7 s in STACK.md with a tighter loop). It could not run in the poll and would need a render cache at crop-save time. Use it only if the trial clearly prefers it on faces |
| FS | Ordered Bayer 8×8 via `ImageChops.add` and `quantize(dither=NONE)` (0.05 s) | Fast and stable, but its regular pattern shows on faces. A trial reference only. True blue noise needs a threshold texture (a generated or committed data file); not worth it unless Bayer nearly wins |
| `ImageEnhance.Color` globally | Skin-weighted saturation (HSV hue mask + `Image.composite`) | 0.14 s for the whole pre-processing chain at 1200×1600 [VERIFIED]. Matches the "weaker in skin hues" constraint in D-06 |
| `server/plane/dither.panel_palette_image()` | A 3-line local equivalent in `server/photo/palette.py` | **Use the local one.** `dither.py` lives in the plane package, so importing it breaks roadmap criterion 4 ("imports nothing from the plane renderer") |

**Installation:** none.

## Package Legitimacy Audit

No external package is installed or recommended in this phase. Pillow 13.0.0 is already pinned and hash-locked. slopcheck was not run because there is nothing to check.

## Architecture Patterns

### System Architecture Diagram

```
 upload bytes (phase 89 route; trial: a local file)
        │
        ▼
 ingest.normalise(data) ── Image.open(BytesIO, formats=JPEG/PNG/WEBP) ──► refuse: unknown format,
        │                    header-only size check (≤ PHOTO_MAX_PIXELS)        too many pixels,
        │                    draft() for JPEG/MPO → load frame 0                 undecodable
        │                    exif_transpose → ICC→sRGB (fallback convert)
        │                    alpha → composite on white; 16-bit → 8-bit
        │                    thumbnail(1600 long side, LANCZOS)
        │                    frombytes() rebuild (drops info: comment, exif, icc, xmp)
        ▼
 stored JPEG bytes (q≈85, JFIF only)          ← phase 89 writes it; the original is never on disk
        │
        ▼
 render.render_panel(stored_rgb, resolved_profile, orientation, crop=None, params)
        │   geometry.layout(profile, orientation) → window W (physical), target (viewer-space size), transpose
        │   fit/crop to target  (ImageOps.fit, centred by default)
        │   tone.apply(params): ICC already done → tone LUT → skin-weighted saturation → range map to measured black/white
        │   palette.dither(rgb): quantize(palette=measured 6, FLOYDSTEINBERG) → indices 0..5 == IDX_*
        │   P image + panel_format.padded_palette() → transpose (viewer → physical)
        │   visible_window.place(inner, (profile.width, profile.height), W)
        ▼
 panel_format.pack_panel(canvas) → bytes (960,000 EE02 / 192,000 EE04)
        │
        ├─► tests: golden SHA-256 per (profile × orientation × synthetic source)
        └─► trial: write devices/<id>/panel.bin of a display-off frame (by hand, owner-approved)
```

### Recommended Project Structure
```
server/photo/
├── __init__.py        # SPDX + docstring only; must not import server.plane
├── ingest.py          # bytes -> (stored JPEG bytes, size); refusals as a small exception class with reason codes
├── geometry.py        # PhotoLayout(window, target_size, transpose) from (resolved profile, orientation)
├── palette.py         # MEASURED_RGB (6 triples, filled after the trial), NOMINAL = panel_format.PALETTE_RGB, palette_image(), dither()
├── tone.py            # RenderParams dataclass (frozen) + tone LUT, skin-weighted saturation, range map
├── render.py          # render_panel(...) -> bytes and render_preview(...) -> P image; composes the above
├── trial.py           # owner-run CLI: patch chart, contact sheets, single renders -> .bin files in a directory OUTSIDE the repo
├── test_ingest.py
├── test_geometry.py
├── test_render_golden.py   # synthetic sources generated in-test; manifest of hashes only
├── test_isolation.py       # import boundaries in a child interpreter
└── fixtures/photo_render_baseline.json   # hashes only, no image files
hardware/PHOTO-PALETTE.md   # how the six inks were measured, the values, the date and who confirmed them (no photos)
scripts/check_image_files.py (+ test)   # CI guard for image files
```
`server/pairing/` already keeps its tests inside the package (`server/pairing/test_pairing_code.py`), so tests inside `server/photo/` follow an existing pattern.

### Pattern 1: Ingest (verified in this container)
```python
# Source: run in this container on Pillow 13.0.0 (see /tmp probes described below)
import io
from PIL import Image, ImageCms, ImageOps

OPEN_FORMATS = ("JPEG", "PNG", "WEBP")          # never "MPO": KeyError on non-JPEG input
ACCEPTED = frozenset({"JPEG", "MPO", "PNG", "WEBP"})
PHOTO_MAX_PIXELS = 60_000_000                     # 50 MP Android 8064x6048 = 48.8 MP fits
STORED_LONG_SIDE = 1600
STORED_QUALITY = 85

def normalise(data: bytes) -> bytes:
    try:
        im = Image.open(io.BytesIO(data), formats=OPEN_FORMATS)   # header only
    except (Image.UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise PhotoRefused("format") from exc
    if im.format not in ACCEPTED:
        raise PhotoRefused("format")
    if im.width * im.height > PHOTO_MAX_PIXELS:                    # before any pixel is decoded
        raise PhotoRefused("too_many_pixels")
    if im.format in ("JPEG", "MPO"):
        scale = STORED_LONG_SIDE / max(im.size)
        im.draft("RGB", (max(1, round(im.width * scale)), max(1, round(im.height * scale))))
    icc = im.info.get("icc_profile")
    im = ImageOps.exif_transpose(im)            # loads frame 0 only (MPO / animated WebP)
    im = _to_srgb(im, icc)                      # ImageCms; on PyCMSError fall back to convert("RGB")
    im.thumbnail((STORED_LONG_SIDE, STORED_LONG_SIDE), Image.Resampling.LANCZOS)
    clean = Image.frombytes("RGB", im.size, im.tobytes())   # info dict gone: no comment carry-over
    out = io.BytesIO()
    clean.save(out, "JPEG", quality=STORED_QUALITY, optimize=True)
    return out.getvalue()
```
Measured: a 4032×3024 synthetic JPEG carrying EXIF orientation 6, GPS, Make, ICC, XMP and a comment became a 1200×1600 upright JPEG in 0.45 s. The markers left were `E0 DB DB C0 C4 C4 C4 C4 DA`, with no `Exif`, `GPS`, `ICC_PROFILE`, `MPF`, XMP or comment bytes. A two-frame MPO came out as a single-frame JPEG. [VERIFIED]

`_to_srgb` details:
- RGBA, LA and P with transparency: composite onto white first (`convert("RGB")` turns transparent pixels black [VERIFIED]).
- `I;16` and `I` (16-bit PNG): scale to 8-bit before RGB. Pillow's `I;16 → RGB` clips [VERIFIED: a 16-bit PNG came out all white].
- CMYK JPEG: if it has an ICC, `profileToProfile` with input mode CMYK; otherwise `convert("RGB")`.
- An L image with an RGB ICC raises `PyCMSError: cannot build transform` [VERIFIED]. Catch it and fall back to `convert("RGB")`.
- Use the perceptual intent with `outputMode="RGB"`.

Do **not** change `Image.MAX_IMAGE_PIXELS` globally: the companion process also opens illustrations. Do not manipulate `warnings` either (not thread-safe under `ThreadingHTTPServer`). Pillow's own check raises `DecompressionBombError` above about 179 MP at `open()`. Between 89 and 179 MP it only warns, then the module's 60 MP check refuses before decode. [VERIFIED: 81 MP opened lazily, 144 MP warned, 400 MP raised]

### Pattern 2: Geometry, one function for phases 87, 90 and 91
```python
# server/photo/geometry.py (sketch)
ORIENTATIONS = (0, 90, 180, 270)   # clockwise degrees the picture is turned on the physical panel
_TO_PHYSICAL = {0: None, 90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                270: Image.Transpose.ROTATE_90}   # Pillow ROTATE_90 is counter-clockwise

@dataclass(frozen=True)
class PhotoLayout:
    panel_size: tuple[int, int]        # (profile.width, profile.height)
    window: hardware.VisibleWindow     # physical, from the RESOLVED profile; whole panel when None
    target_size: tuple[int, int]       # viewer-space size the photo is fitted to
    transpose: Image.Transpose | None  # viewer -> physical, applied to the dithered P image

def layout(profile: hardware.HardwareProfile, orientation: int) -> PhotoLayout: ...
```
- The input is the profile the cycle already has (`frame_window.resolve_profile(type_profile, margins)`). For EE04 that is the frame's margins or the type default (48, 30, 702×448). For EE02 it is `visible_window=None`, which gives the whole 1200×1600.
- Viewer-space target = `(W.width, W.height)` at 0°/180° and `(W.height, W.width)` at 90°/270°. Fit, pre-process and dither in viewer space, then transpose; the result is `(W.width, W.height)` again. Verified for all 8 (profile × orientation) cells and for a custom EE04 window (40, 20, 720×450). [VERIFIED]
- Dither **before** transposing: the dither pattern then follows the photo, and transposing a P image is lossless and exact.
- `visible_window.place` extends the edge pixels into the strips the mat hides, so no white strip can show at the mat's edge even if the margins are a pixel off.
- Orientation semantics must be written in the docstring and pinned by a behaviour test. Decode the packed panel, then check that a red marker drawn at the *top-left of the viewer-space source* lands at the expected physical corner for each orientation.

### Pattern 3: Measured palette and diffusion back to the six indices
```python
# server/photo/palette.py (sketch)
from server import panel_format as pf

NOMINAL_RGB: tuple[int, ...] = tuple(pf.PALETTE_RGB)     # read, never edited
MEASURED_RGB: tuple[int, ...] = (...)                    # 18 ints, in IDX_BLACK..IDX_GREEN order; source: hardware/PHOTO-PALETTE.md

def palette_image(rgb: Sequence[int]) -> Image.Image:
    img = Image.new("P", (1, 1))
    img.putpalette(list(rgb))          # exactly 6 entries; never pad to 256 (a zero filler can win near black)
    return img

def dither(source_rgb: Image.Image, rgb: Sequence[int]) -> Image.Image:
    q = source_rgb.quantize(palette=palette_image(rgb), dither=Image.Dither.FLOYDSTEINBERG)
    inner = Image.frombytes("P", q.size, q.tobytes())    # indices 0..5 == IDX_*; reattach the wire palette
    inner.putpalette(pf.padded_palette())
    return inner
```
The output indices follow palette order whatever RGB values the palette holds [VERIFIED: indices seen {1..5} on a synthetic skin gradient with a dark placeholder palette].

**Range mapping is part of the measured palette.** A real Spectra 6 "white" photographs well below 255. The esp32-photoframe project's measured ACeP white is (179, 182, 171) [CITED: github.com/aitjcize/esp32-photoframe docs/MEASURED_PALETTE.md]. If the palette is normalised so white is 255 (see Measurement below), the measured black and colours sit lower. Map the source's [0, 255] onto [measured black, measured white] per channel with a `point()` LUT before diffusion. Otherwise near-white and near-black areas build up error that cannot be spent, which shows as dark specks in highlights and blotches in shadows. Esp32-photoframe does the same with an S-curve that compresses highlights (strength 0.9, highlight compress 1.7) and saturation 1.2 [CITED: same doc]. Those values are a "vivid" reference; D-06 wants gentler.

### Pattern 4: "Natural" pre-processing (Pillow C ops only, 0.14 s at 1200×1600 [VERIFIED])
Order: (ICC already sRGB) → tone LUT (gamma + soft S) → skin-weighted saturation → range map to the measured palette → dither.
- **Tone LUT:** `y = x**gamma`, then `y += s * (x - 0.5) * (1 - |2x - 1|)` (a soft S that leaves 0 and 1 fixed). One 768-entry `point()`.
- **Skin-weighted saturation:** `h = im.convert("HSV").split()[0]`. A hue LUT builds a mask that is 255 for about 5–50° (bytes about 4–36), with soft edges. Then `Image.composite(low_sat, high_sat, mask)`, with `low = ImageEnhance.Color(k_skin)` and `high = ImageEnhance.Color(k_global)`.
- **No `ImageOps.autocontrast`** (D-06). Optionally a very light `UnsharpMask(radius≈1, percent≈40–60, threshold≈2)` before dithering, as a trial axis only.

Trial grid. Kept small; each round is one contact sheet per frame:

| Axis | Values | Notes |
|------|--------|-------|
| Palette | nominal `PALETTE_RGB`, measured | The comparison D-05 asks for |
| Range map | off (nominal only), on (measured) | On is implied by the measured palette |
| Gamma | 1.00, 0.90 | 0.90 lifts mid-tones, useful for dark indoor shots |
| S-curve strength `s` | 0.0, 0.15, 0.30 | "Gentle", per D-06 |
| Global saturation | 1.00, 1.15, 1.30 | STACK warns skin speckles above about 1.3–1.4 |
| Skin saturation | 1.00, 1.05 | Weaker in skin hues |
| Kernel | FS (`quantize`), Atkinson (pure Python), Bayer 8×8 | Atkinson only in round 2, on faces |

Suggested starting point to beat: measured palette, gamma 0.95, s 0.15, global saturation 1.15, skin 1.0, FS, no sharpening. [ASSUMED: a starting heuristic, to be judged on glass]

### Pattern 5: Isolation (FIT-04)
- `server/photo/*` imports only `server.panel_format`, `server.hardware`, `server.frame_window` and `server.visible_window` (plus PIL and the stdlib).
- Test 1, in a child interpreter: import every `server.photo` module, then assert `not any(m == "server.plane" or m.startswith("server.plane.") for m in sys.modules)`.
- Test 2, in a child interpreter: `pkgutil.walk_packages` over `server.plane`, import every non-test module, then assert no `server.photo*` in `sys.modules`. Do **not** assert this for `server.poll_cycle`: phase 90 will add the photo branch there.
- The existing `server/test_golden_render.py`, `server/test_golden_giant_render.py` and `stub-server/test_measured_fields_freeze.py` must pass unchanged. Phase verification also checks that `git diff <phase-base>..HEAD -- server/fixtures/golden server/panel_format.py server/plane/dither.py stub-server/measured_fields_freeze.json stub-server/test_measured_fields_freeze.py` is empty.

### Pattern 6: Golden hashes for photo renders
- The sources are **generated in the test**: a test card with an asymmetric arrow and coloured edge markers, a skin-tone gradient (a radial gradient blended across about (225, 180, 150)–(120, 75, 55)), a sky gradient and a saturated green field. Sizes 1600×1200, 1200×1600, 1600×533 (panorama) and 1200×1200.
- Render them as RGB **directly**, without a JPEG round trip, for the render goldens. JPEG encoder output is pinned by the hash-locked wheel but is a needless coupling.
- Manifest `server/photo/fixtures/photo_render_baseline.json`, keyed `"<profile key>/<orientation>/<source>"` → SHA-256 of the packed bytes plus the byte count. It is recorded once, after the owner approves the parameters. Follow the same "never rewrite existing entries" rule as `test_golden_render.py`.
- Determinism: two separate runs gave identical hashes for all 8 cells [VERIFIED].
- Behaviour tests beside the hashes, which survive a re-pin:
  - **"No white band"**: decode the panel; for each of the window's edge rows and columns, assert they are not all `IDX_WHITE` when the source has no white. Cover all 4 source shapes × 4 orientations × 2 profiles.
  - **Marker position**: see Pattern 2.
  - **Window**: a custom EE04 window via `frame_window.resolve_profile`.

### Anti-Patterns to Avoid
- **Importing `server.plane.dither`** (breaks criterion 4) or editing it, `PALETTE_RGB` or `server/fixtures/golden/**`.
- **`formats=[..., "MPO"]`**: refuses PNG and WebP with a `KeyError` (an unhandled 500 in phase 89).
- **Saving the decoded image without a `frombytes` rebuild**: the JPEG comment leaks.
- **Rotating before cutting the window**: a mat that is wider on one side ends up on the wrong side.
- **`publish_canvas()` for photos or trial images**: it archives to `gallery/`, which the nightly backup includes. Trial images go straight to `panel.bin`, which the backup excludes (`KNOWN_EXCLUDED` holds `panel.bin` and `img`).
- **Committing anything derived from Florian's photos** (renders, contact sheets, the palette photo) to git, `.planning/`, project files or CI artifacts.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| EXIF orientation | Reading tag 274 and rotating by hand | `ImageOps.exif_transpose` | Covers all 8 orientations including mirrored ones |
| Colour management | A matrix for P3 → sRGB | `ImageCms.profileToProfile` | Any embedded profile, including CMYK |
| Large-JPEG decode | Decode at full size, then resize | `im.draft()` (libjpeg DCT scaling) | A fraction of the memory and time on a 2-vCPU VPS |
| FS diffusion | A Python loop | `Image.quantize(palette=…, dither=FLOYDSTEINBERG)` | 0.03 s against 7–20 s |
| Mat strips | Painting margins | `server/visible_window.place` | Already extends the edge pixels and is shared by the pairing screens |
| Nibble packing | Anything | `panel_format.pack_panel` | The wire-format source of truth |

## Palette Measurement Workflow (D-05)

**Chart:** `trial.py chart --profile <key>` builds a P canvas with `panel_format.new_canvas`. It holds a 3×2 grid of solid patches (`IDX_BLACK…IDX_GREEN`, in index order) inside the frame's window, with white gutters of at least 40 px and a small index number in a corner of each patch. Two extra small patches are a 50 % black/white checkerboard and a 50 % blue/white checkerboard. They check that ink mixing behaves linearly, which error diffusion assumes. The chart is packed to a `.bin` of the profile's size. `stub-server/make_test_panel.py --pattern palette` also exists, but only at 1200×1600 and without separation; prefer the new chart.

**Photo (Florian, in French, one step at a time):**
- Indirect daylight with no direct sun and no flash, phone square to the frame.
- Tilt the phone slightly so the glass reflects nothing bright.
- Tap the white patch to lock exposure and focus.
- Take 3 shots and send the originals.

The 13.3" wall frame has glass; the reflection is the biggest error source. If possible, also take one shot with the glass out on the EE04.

**Extraction (in the container, never committed):**
1. Decode with the ingest path's ICC → sRGB step.
2. Claude reads the photo visually and gives the six patch boxes; the script averages the central 50 % of each box (median across the 3 shots). Reject a box whose per-channel standard deviation exceeds about 8, which means glare or a gradient.
3. Linearise (sRGB EOTF). Compute per-channel gains so the white patch becomes neutral 1.0, apply them to every patch, then re-encode to sRGB 0–255.
4. Result: white = (255, 255, 255) by construction, black and the colours relative to it. The range map (Pattern 3) then compresses the photo to [black, white]. Measured lightness falls on the colours, not on the paper.
5. Sanity check: the measured 50 % checkerboard should be close to the linear-light mean of black and white. A large gap means the camera's tone curve is distorting the values. In that case use the median of the 3 shots and, if needed, a second set taken at a different exposure.
6. Show the six values and a swatch strip to Florian, then record method, values, date and confirmation in `hardware/PHOTO-PALETTE.md`, and copy the values into `MEASURED_RGB`.

[ASSUMED: the procedure is engineering judgement plus the esp32-photoframe practice; phone auto-tone makes these values MEDIUM-confidence at best. The on-glass comparison against the nominal palette is the real test.]

## On-Glass Trial Delivery (D-02..D-04)

**Mechanism traced in code. Nothing new is deployed and the plane screen of other frames is not touched:**
1. **Hold the frame:**
   - Florian turns the display off for that frame in the companion; Claude can do it through ops only with his go-ahead.
   - `run_hold_cycle` draws the display-off screen once ("render once at entry, then hold") and then never writes `panel.bin` while the hold lasts (`server/poll_cycle.py` `run_hold_cycle`).
   - Only a crossing into or out of battery-empty repaints.
2. **Write the trial image:**
   - The device server serves the bytes of `<state>/devices/<id>/panel.bin` and publishes `img/<sha>.bin` per display call (`stub-server/byos_server.py` docstring and `IMG_KEEP = 8`).
   - Write the file atomically (`os.replace` from a temp file in the same directory) through `scripts/vps_exec.py --stdin-file <gz+base64>`.
   - Size: EE02 about 680 KB of base64 (gzip -9 of a dithered photo panel is 511 KB [VERIFIED]); EE04 about 140 KB. Both are under the 1 MiB ops body cap (`MAX_BODY_BYTES`).
3. **Get it on the glass quickly:** display-off sleep is 900 s, but the reactive window applies with the display off. When Florian opens the frame's page in the companion, it arms 15 s check-ins for 10 minutes, starting at the next check-in (`_composed_sleep_s` order in `byos_server.py`; memory: check-cadence). A short press of the setup key is an immediate poll (memory: check-cadence).
4. **Contact sheets** keep the number of refreshes low:
   - One packed image shows 2×2 (EE02) or 2×1 (EE04) variants of the **same** crop, labelled A–D with small index-colour letters.
   - Round 1: palette (nominal vs measured).
   - Round 2: kernel (FS vs Atkinson, faces only).
   - Round 3: tone and saturation (4 combinations).
   - Round 4: full-frame renders of the 6–8 photos with the chosen parameters.
   - On EE02 that is about 4 + 8 ≈ 12 refreshes; at about 45–60 s each (check-in plus refresh) the wall frame is off planes for well under an hour of active trial.
5. **End:**
   - Turn the display back on. The first cycle after the hold forces a repaint of the live board (`run_once` docstring).
   - Delete the trial `img/<sha>.bin` files on the VPS (`img/` keeps the newest 8, so trial renders would otherwise remain), the uploaded photos and the `.bin` files under `/tmp` on the VPS.
   - Clear the container copies. Florian's originals stay only on his Mac.

**Which EE04:**
- Memory lists a production EE04 (`d_3f63502b`, prod firmware 1.2.8) and a bench EE04 (`d_5a1a2b5f` on the Mac bench at port 8642, last left on a bench-key dev build).
- The production EE04 uses exactly the same path as the wall frame, so it is recommended.
- The bench only needs the file copied into `~/skypane-bench/server-state/devices/d_5a1a2b5f/panel.bin` through a Remote Control session, but it needs the Mac session, the bench server running and that board still on bench firmware. [ASSUMED: device ids and firmware state from memory, not checked live]

**Where photos travel:**
- Florian attaches the photos in the thread. They are rendered in the cloud container (Pillow 13.0.0, the same as production), and only packed `.bin` files go to the VPS (`/tmp/skypane-photo-trial/`, outside the state root and the backup).
- This keeps the photos off git, `.planning/` and CI, as D-03 requires. The container is transient.
- Do not attach renders to the project Library or project files. If Florian wants on-screen previews, show them in the thread only.

## Runtime State Inventory

The phase is mostly greenfield code. The trial alone touches runtime state:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | Trial `panel.bin` and `img/<sha>.bin` in the trial frames' `devices/<id>/` | Delete the trial `img/*.bin` after the trial; `panel.bin` is replaced by the first live repaint |
| Live service config | `display_enabled` in each trial frame's `device_config.json` | Set off for the trial and on afterwards (owner action or owner-approved ops) |
| OS-registered state | None: no unit, timer or Caddy change | — |
| Secrets/env vars | None: the ops token is already in the cloud environment (memory: vps-access) | — |
| Build artifacts | None | — |

## Common Pitfalls

### Pitfall A: `formats=` with `"MPO"`
**What goes wrong:** `KeyError: 'MPO'` for any PNG, WebP or unknown upload. **Avoid:** open with `("JPEG", "PNG", "WEBP")`, then check `im.format` against the four accepted names. **Test:** PNG, WebP, GIF, BMP and MPO inputs each give the expected outcome.

### Pitfall B: JPEG comment carried into the stored copy
**What goes wrong:** a camera or editor comment survives. **Avoid:** `frombytes` rebuild. **Test:** scan the stored bytes' markers; allow only `D8 E0 DB C0/C2 C4 DA D9` (plus `DD` if restart intervals are used). No `E1` (Exif/XMP), `E2` (ICC/MPF), `ED` (IPTC) or `FE` (comment).

### Pitfall C: Error build-up with a dark measured white
**What goes wrong:** speckled highlights, blotchy shadows. **Avoid:** range map to [measured black, measured white] before `quantize`.

### Pitfall D: The tester frame forgotten
**What goes wrong:** parameters chosen on the 13.3" alone look coarse on the 7.3" (fewer pixels per face). **Avoid:** every trial round runs on both frames (D-02); goldens cover both profiles.

### Pitfall E: A wrong orientation convention discovered late
**What goes wrong:** phase 91's "upside down" maps to the wrong transpose. **Avoid:** define it as clockwise degrees in viewer space and test it through the marker test.

### Pitfall F: Atkinson chosen, then the poll deadline missed
**What goes wrong:** 10–20 s per EE02 render inside the 25 s fleet deadline. **Avoid:** if Atkinson wins, the render must happen at crop-save time and be cached as a packed file (phase 89/90 design). Record that as a constraint for phase 90 in the SUMMARY.

### Pitfall G: Trial images leaking
**What goes wrong:** a contact sheet ends up in `.planning/`, project files or an issue. **Avoid:** the trial CLI refuses an output directory inside the repository (resolve the path and refuse it if it is under the repo root); the image-file CI guard backs this up.

### Pitfall H: Global Pillow settings in a shared process
**What goes wrong:** setting `Image.MAX_IMAGE_PIXELS` or warning filters affects the illustration upload and other threads. **Avoid:** a module-level cap checked on `im.size`.

## Code Examples

### Marker scan for the stored copy (test helper)
```python
def jpeg_markers(data: bytes) -> list[int]:
    out, i = [], 2
    assert data[:2] == b"\xff\xd8"
    while i < len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        out.append(marker)
        if marker == 0xDA:          # start of scan: entropy-coded data follows
            break
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return out
# assert set(jpeg_markers(stored)) <= {0xE0, 0xDB, 0xC0, 0xC2, 0xC4, 0xDD, 0xDA}
```

### Unpacking a panel for behaviour tests
```python
NIBBLE_TO_INDEX = {v: k for k, v in panel_format.INDEX_TO_NIBBLE.items()}
def unpack(packed: bytes, width: int, height: int) -> list[list[int]]:
    rows = []
    for y in range(height):
        row = packed[y * width // 2:(y + 1) * width // 2]
        rows.append([NIBBLE_TO_INDEX[n] for b in row for n in (b >> 4, b & 0x0F)])
    return rows
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Dither against the nominal palette | Dither against a measured palette and range-map to it (esp32-photoframe, measured-palette docs) | Community practice for ACeP and Spectra panels | Larger shift in faces and shadows than any kernel change [CITED, MEDIUM] |
| `Image.getdata()` | `get_flattened_data()` / `tobytes()` | Deprecated in Pillow 13, removed in 14 | Use `tobytes()` in tests |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Starting parameters (gamma 0.95, s 0.15, saturation 1.15, FS) are a sensible baseline | Pattern 4 | Only the number of trial rounds |
| A2 | Phone photos of the patches give usable relative ink values after white normalisation | Measurement | Palette off; caught by the checkerboard check and by the on-glass comparison against the nominal palette |
| A3 | Production EE04 `d_3f63502b` and wall EE02 `d_64edfdd2` are Florian's own frames and usable for the trial; the bench EE04 is on dev firmware | Trial delivery | Wrong frame held; confirm ids with Florian or the Console before touching anything |
| A4 | VPS-1 (2 vCPU / 4 GB, `deploy/README.md`) renders about 1.5–2× slower than this 4-core Xeon: about 0.2 s per EE02 render and about 1 s per 48 MP ingest | Render time | Even 10× slower is under 2.5 s per render; pre-rendering is still unnecessary for FS. Time it with `trial.py bench` on the VPS when the trial starts |
| A5 | A 1600 px stored JPEG at q 85 is about 250–450 KB for a real photo (D-01 says about 300 KB) | Ingest | Storage budget in phase 89; measure on Florian's photos during the trial |
| A6 | The 13.3" wall frame hides no panel edge (no mat window), so the whole panel is the visible area | Geometry | If a mat hides edges, portrait margins need a `frame_window` change (plane-affecting, out of scope). Ask Florian to check the edges on the trial chart |

## Open Questions (RESOLVED)

1. **Does the 13.3" wall frame's mount hide any edge pixels?**
   - What we know: EE02 has no window in the registry and the code refuses portrait margins.
   - Recommendation: the trial chart includes a 1 px coloured border plus rulers at 5 px steps along each edge, so Florian reports what he sees. If pixels are hidden, record it and open a follow-up; do not widen `takes_window()` in this phase.
   - RESOLVED: chart border and rulers in 87-05, owner reports edges in 87-07.
2. **Which EE04 for the trial: production or bench?** Recommendation: production (same mechanism, no Mac session). Confirm with Florian.
   - RESOLVED: decision card in 87-07 Task 1.
3. **Should Atkinson stay a candidate given its cost?** Recommendation: include it in round 2 on faces only. If it wins, write down the cache requirement for phases 89/90 rather than optimising now.
   - RESOLVED: Atkinson kept as a round-1 candidate in 87-08; cache note in 87-10 if it wins.
4. **Orientation vocabulary for phase 91** (portrait, landscape, upside down → degrees). Recommendation: store degrees here and let phase 91 map labels.
   - RESOLVED: degrees (0/90/180/270) in 87-02 geometry.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Pillow (+ littlecms2, libjpeg-turbo, libwebp) | everything | ✓ | 13.0.0 / 2.19 / 6.2 / 1.6.0 | — |
| Python | everything | ✓ 3.13.18 here; production 3.14 | — | CI runs 3.14 |
| pytest | tests | ✓ 9.1.1, but pytest-socket and the other dev plugins are **missing** in this container (`--disable-socket` unrecognised) | — | Install `server/requirements-dev.txt` (hash-locked) or use `scripts/run-tests-in-ci-image.sh` |
| Ops endpoint (`scripts/vps_exec.py`) | trial delivery | Not checked in this session (a token is needed) | — | Remote Control on the Mac, then ssh (only if Florian asks explicitly) |
| Real frames (EE02 wall, EE04) | trial | Owner's hardware | — | None: the trial is a human checkpoint |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.x + pytest-xdist + pytest-socket + pytest-cov (`pyproject.toml` `[tool.pytest.ini_options]`, `--import-mode=importlib`) |
| Config file | `pyproject.toml` |
| Quick run command | `python3 -m pytest server/photo -q -x` |
| Full suite command | `./scripts/run-all-tests.sh` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PHOTO-03 | EXIF orientations 1–8 come out upright (marker pixel position) | unit | `pytest server/photo/test_ingest.py -x` | ❌ Wave 0 |
| PHOTO-03 | Stored JPEG has only allowed markers; no GPS, ICC, XMP, comment or MPF bytes; single frame; long side ≤ 1600 | unit | same | ❌ |
| PHOTO-03 | PNG (RGBA, 16-bit, P), WebP (still and animated), CMYK JPEG and P3-tagged JPEG accepted; GIF, BMP, HEIC-like and truncated input refused with a reason code; more than 60 MP refused before decode | unit | same | ❌ |
| PHOTO-03 | No file is created anywhere during ingest (run with `tmp_path` as cwd and TMPDIR; directory listing unchanged) | unit | same | ❌ |
| FIT-01 | Every (EE02, EE04, custom EE04 window) × (0, 90, 180, 270) × (portrait, landscape, panorama, square) render is the exact byte size, has no all-white window edge row or column, and puts the marker in the right corner | unit | `pytest server/photo/test_geometry.py server/photo/test_render.py -x` | ❌ |
| FIT-03 | Golden hashes per profile × orientation × synthetic source, with the frozen parameters and measured palette | golden | `pytest server/photo/test_render_golden.py -x` | ❌ (recorded after owner approval) |
| FIT-03 | Owner approves the parameters on both frames | manual checkpoint | — (trial CLI + human-verify) | n/a |
| FIT-04 | `server.photo` loads no `server.plane*`; `server.plane` modules load no `server.photo*` | unit (child interpreter) | `pytest server/photo/test_isolation.py -x` | ❌ |
| FIT-04 | Plane goldens and the freeze test unchanged | existing | `pytest server/test_golden_render.py server/test_golden_giant_render.py stub-server/test_measured_fields_freeze.py` | ✅ |
| FIT-04 | The CI guard refuses a new image file outside the allow-list or synthetic fixtures | unit + CI step | `pytest scripts/test_check_image_files.py -x`; CI `python scripts/check_image_files.py check` | ❌ |

### Image-file CI guard (design)
- Today there are 237 tracked image files: 70 vendored illustrations, about 150 under `.planning/` spikes and notes, and companion static assets.
- `scripts/check_image_files.py check` lists `git ls-files` matching `\.(jpe?g|png|webp|gif|heic|heif|avif|tiff?|bmp|mpo)$` (case-insensitive) and compares them with a committed baseline, for example `scripts/data/image_files.json`, which maps path → SHA-256 and holds one `provenance` string per entry or per directory.
- It fails on any file that is not in the baseline, or whose hash changed.
- It also fails on any tracked image whose EXIF has `Make`, `Model` or `GPSInfo` (a camera photograph), even if it is listed. Read the EXIF with Pillow; the server venv in CI has it.
- Photo tests generate their images, so they need no entry.
- Add the step next to `check_comment_history.py` in `.github/workflows/ci.yml` (line about 152).
- The tests build a temporary git repository with `git init` in `tmp_path`, following existing patterns such as `scripts/test_exposure_scan.py`.
- This phase adds no browser test, so no CI artifact upload changes. Note for phase 91: photo Playwright tests must not upload screenshots or traces (`ci.yml` has `upload-artifact` steps at about lines 271, 283 and 419).

### Sampling Rate
- **Per task commit:** `python3 -m pytest server/photo -q -x` (seconds)
- **Per wave merge:** the plane goldens, `stub-server/test_measured_fields_freeze.py`, `server/test_import_boundaries.py`, and the guards (`check_comment_history`, `check_function_size`, `check_spdx_headers`, `check_image_files`, mypy)
- **Phase gate:** full suite green, plus the owner's on-glass approval, before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `server/photo/__init__.py` and the test modules listed above
- [ ] A synthetic-image helper (test card, skin gradient, EXIF/ICC/XMP/comment builders) in `test-support/` or `server/photo/conftest.py`
- [ ] Dev dependencies in the local environment (`server/requirements-dev.txt`)
- [ ] `pyproject.toml` mypy `files` += `server/photo/*.py`

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no (no route in this phase) | — |
| V3 Session Management | no | — |
| V4 Access Control | no (phase 89) | — |
| V5 Input Validation | yes | Format allow-list via `formats=`, then `im.format` check; pixel cap before decode; Pillow's bomb error kept; refusal reason codes |
| V6 Cryptography | no | SHA-256 for goldens only |
| V8 Data Protection | yes | Metadata removed by pixel rebuild; ingest is in memory only; trial files outside the state root and backup, deleted afterwards |
| V12 Files and Resources | yes | Re-encode defeats polyglots; no client filename used; size bound on the stored output |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Decompression bomb (small file, huge dimensions) | DoS | 60 MP cap on header size before `load()`; `draft()` for JPEG; Pillow's 179 MP hard error |
| Polyglot or crafted container | Tampering | Only re-encoded pixels are stored |
| GPS, serial number or thumbnail leak | Information disclosure | `frombytes` rebuild, then save with no metadata; marker-scan test |
| Native codec bug (libwebp, libjpeg) | Elevation | Pinned Pillow 13.0.0 wheel (libwebp 1.6.0); phase 89 adds a decode concurrency limit |
| Owner's photos in a public repository or artifacts | Information disclosure | CI image guard, trial output refused inside the repo, no Library attachments |

## Sources

### Primary (HIGH confidence)
- Run in this container (Pillow 13.0.0, Python 3.13.18, 4-core Xeon 2.1 GHz), with throwaway scripts in `/tmp/p87`:
  - ingest of a synthetic EXIF/GPS/ICC/XMP/comment JPEG and an MPO;
  - metadata carry-over through `save`;
  - the `formats=` MPO `KeyError`;
  - 16-bit, RGBA and CMYK mode behaviour; L image with RGB ICC;
  - bomb thresholds;
  - quantize, Bayer and Atkinson timings;
  - full render timings and determinism for both profiles × 4 orientations;
  - gzip size of a packed panel.
- Repository code: `server/panel_format.py`, `server/plane/dither.py`, `server/hardware.py`, `server/frame_window.py`, `server/visible_window.py`, `server/frame_calibration.py`, `server/polling/fleet_cycle.py` (`_cycle_profile_kwargs`, `_calibrating_of`), `server/poll_cycle.py` (`write_panel_atomic`, `publish_canvas`, `run_hold_cycle`, `run_once`), `stub-server/byos_server.py` (`_composed_sleep_s`, `IMG_KEEP`), `stub-server/byos_sleep.py`, `stub-server/byos_calibration.py`, `deploy/ops/skypane_ops.py` (`MAX_BODY_BYTES`), `scripts/vps_exec.py` (`--stdin-file`), `deploy/backup/skypane_backup.py` (`KNOWN_EXCLUDED`), `hardware/ENCLOSURE-VISIBLE-WINDOW.md`, `deploy/README.md` (VPS-1 2 vCPU / 4 GB), `.github/workflows/ci.yml`, `pyproject.toml`.

### Secondary (MEDIUM confidence)
- https://github.com/aitjcize/esp32-photoframe and its `docs/MEASURED_PALETTE.md`: measured-palette FS, patch-photo calibration, S-curve and saturation defaults (ACeP 7-colour values, not Spectra 6).
- Milestone research `.planning/workstreams/v1-4/research/{STACK,PITFALLS,ARCHITECTURE,SUMMARY}.md`.

### Tertiary (LOW confidence)
- Project memory (ee04-bench, check-cadence, vps-access): device ids, fast-window values, the setup-key early poll. Check them live before the trial.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH. Pillow features and quirks were run, not recalled.
- Architecture and geometry: HIGH. The code paths were traced and all 8 cells were prototyped.
- Trial delivery: MEDIUM. Every step was traced in code, but the sequence has not been run end to end.
- Colour quality and parameters: LOW until the on-glass trial; that is the human checkpoint this phase exists for.

**Research date:** 2026-12-19
**Valid until:** 2027-01-19 (stable stack; re-check if Pillow is bumped)
