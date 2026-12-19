# Phase 87: Photo Rendering Pipeline - Context

**Gathered:** 2026-12-19
**Status:** Ready for planning

<domain>
## Phase Boundary

Server-only photo pipeline, in a new `server/photo/` package beside `server/plane/`:

1. **Ingest** (PHOTO-03): any accepted JPEG/MPO, PNG or WebP is decoded with a format allow-list and a pixel cap, turned upright from its EXIF orientation, converted to sRGB (ICC-aware), reduced to the panel's size, re-encoded as JPEG with no metadata at all. The original bytes never touch disk.
2. **Render** (FIT-01, FIT-03): the stored copy becomes a 6-colour packed panel image that fills the frame's calibrated visible window (no white band inside the mat) on both hardware types (EE02 13.3" 1200x1600, EE04 7.3" 800x480), for portrait and landscape photos, in each of the four orientations.
3. **Isolation** (FIT-04): plane rendering, `server/fixtures/golden/**` and `stub-server/test_measured_fields_freeze.py` stay byte-identical; `server/plane/` never imports `server/photo/`; a CI guard refuses photo/artist image files outside synthetic test fixtures.
4. **On-glass trial**: Florian reviews his own test photos on both real frames and approves the render parameters, which are then pinned by golden tests.

Not in this phase: upload endpoint, quota, storage layout and privacy (89), frame profile/mode (88), rotation schedule, invitation screen and the poll-cycle photo branch (90), companion photo pages and crop UI (91), artist collection (92).

</domain>

<decisions>
## Implementation Decisions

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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Milestone scope
- `.planning/workstreams/v1-4/ROADMAP.md` §Phase 87 — goal, success criteria, must-not-break list
- `.planning/workstreams/v1-4/REQUIREMENTS.md` — PHOTO-03, FIT-01, FIT-03, FIT-04
- `.planning/PROJECT.md` §"Next Milestone: v1.4 Photo"

### Research
- `.planning/workstreams/v1-4/research/SUMMARY.md` — package layout, open decisions 8 and 9 (now settled by D-01 and D-05)
- `.planning/workstreams/v1-4/research/PITFALLS.md` — Pitfall 4 (plane goldens), 6 (skin tones/colour management), 7 (orientation vs window), 9 (images in a public repo)
- `.planning/workstreams/v1-4/research/STACK.md` — Pillow 13 capabilities and timings (FS quantize 0.03 s, pure-Python diffusion ~7 s per 1200x1600)
- `.planning/workstreams/v1-4/research/ARCHITECTURE.md` — orientation needs no firmware change; `server/photo/` boundaries

### Repository
- `ARCHITECTURE.md` — module boundaries, persistent state map

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `server/panel_format.py`: `pack_panel()`, `INDEX_TO_NIBBLE`, `IDX_*` six palette indices — call, never edit.
- `server/plane/dither.py`: `panel_palette_image()` (exactly six entries) — may be imported read-only; photo palette lives in `server/photo/`.
- `server/hardware.py`: `HardwareProfile`, `VisibleWindow`; EE04 default window (48, 30, 702x448); EE02 draws on the whole panel.
- `server/frame_window.py`: per-frame margins -> window (`window_of`, `default_margins`); note `takes_window()` is true only for the landscape family today, so the photo path needs its own window handling for the 13.3" portrait panel.
- `server/poll_cycle.py`: `write_panel_atomic()` (use this later, never `publish_canvas()`, which archives to `gallery/`).
- `companion/illustration_normalize.py`, `server/plane/illustrations.py`: existing upload normalisation (admin-only, not hardened: no `MAX_IMAGE_PIXELS`) — a pattern, not something to reuse as is.

### Established Patterns
- Golden render tests (`server/test_golden_render.py`, `server/test_golden_giant_render.py`, `server/fixtures/golden/`): photo gets its own golden hashes per profile x orientation.
- mypy module list in `pyproject.toml`; function-size gate 80 lines; comment-history guard; behaviour-over-source tests.

### Integration Points
- None wired into the poll cycle or the companion in this phase (that is 90/91); the trial uses a temporary path chosen by Claude.

</code_context>

<specifics>
## Specific Ideas

- Florian wants to judge faces he knows, on the real glass, before anything is frozen, and to be shown the trial results and the chosen parameters before they are pinned (standing rule: show conclusions before acting on them).
- "Natural" over "vivid": he accepts a slightly pale image to keep skin tones right.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 87-photo-rendering-pipeline*
*Context gathered: 2026-12-19*
