<!-- GSD:project-start source:PROJECT.md -->

## Project

**SkyPane**

An e-ink wall/desk frame that shows the real-time flight taking off or landing near it, starting with Paris-Orly (ORY) runway 3 and growing into a fleet platform (several users, several hardware types, any location in France). Built on the same "wake → poll → display → deep sleep" architecture as the flightportrait reference project, running on battery power, with a small always-on cloud server generating the display images.

**Core Value:** Glancing at the frame tells you, in real time, which plane is taking off or landing right now — while also being a satisfying ambient piece on the wall.

### Constraints

- **Budget**: Hardware ≤ €300 total (display + compute) — user-set ceiling, roughly matches flightportrait-class hardware cost
- **Power**: Battery-only for v1, no solar, no wall power — indoor solar placement is unreliable, and the user wants real battery-life data before considering solar
- **Server hosting**: Small always-on cloud VPS, not a home server — a home server/Raspberry Pi is only reachable while powered and networked; the device should always find a reachable server

<!-- GSD:project-end -->

<!-- GSD:stack-start source:shipped code (hand-maintained, quick 260923-9fe) -->

## Technology Stack

This is the stack that actually ships. The pre-build research in
`.planning/research/STACK.md` (AeroDataBox, PRIM, Hetzner, FastAPI,
APScheduler) is kept as history but no longer describes the code — the
project pivoted to ADS-B detection of runway-3 traffic before v1.

| Area | What ships |
|------|-----------|
| Device | Two hardware types (`server/hardware.py`), both XIAO ESP32-S3 Plus with an E Ink Spectra 6 panel (6-color) and a 3.7 V LiPo: Seeed XIAO ePaper DIY Kit EE02 (13.3", 1200×1600, the owner's wall frame) and Seeed XIAO ePaper DIY Kit EE04 (7.3", 800×480, the testers' frame) — `hardware/BOM.md` |
| Firmware | ESP-IDF 5.3.1 (C), built in the `espressif/idf:v5.3.1` container (`firmware/build.sh`); Apache-2.0, derived from flightportrait/frame — `firmware/VENDOR.md` |
| Flight data | adsb.fi + adsb.lol (ADS-B positions, corroborated), adsbdb.com (callsign → airline/route); airplanes.live opt-in only — `COMPLIANCE.md` |
| Server | Python 3.14 (Ubuntu 26.04 distro python3), stdlib + Pillow + requests only (`server/requirements.txt`); poll loop is a systemd timer oneshot every 30 s; device protocol served by `stub-server/byos_server.py` (`skypane-byos.service`) |
| Companion | stdlib `ThreadingHTTPServer` (`companion/app.py`), Auth0 sign-in, English/French UI |
| Hosting | OVH VPS-1, Ubuntu, Caddy for TLS, nine systemd units (byos, companion, poll + poll timer, backup + backup timer, history maintenance + its nightly timer, owner command endpoint `skypane-ops`) — `deploy/README.md` |
| Tests / CI | pytest + pytest-xdist + pytest-cov (`./scripts/run-all-tests.sh` wraps `pytest -n auto --cov`), a pytest-socket non-loopback guard, companion browser tests on pytest-playwright (a missing browser fails CI), shared companion app-server fixtures (`companion/conftest.py`, `test-support/companion_app_server.py`), a behaviour-over-source rule (tests assert served HTML/CSS/JS or a browser, never source text or `.planning/`; `companion/test_suite_guards.py` enforces it), ruff, mypy (module list in `pyproject.toml`'s `[tool.mypy]`), a function-size gate (`scripts/check_function_size.py`, max 80 lines over `server`/`stub-server`/`companion`/`deploy`/`scripts`/`adsb-test`/`hardware`/`test-support`/`firmware`), a comment-history guard (`scripts/check_comment_history.py`), coverage gate at the measured floor, Playwright headless shell, hash-locked `server/requirements*.txt`; GitHub Actions with a reviewer-gated production deploy and firmware host tests in `firmware.yml` |

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

### Language and comments

- Code, identifiers, comments, docstrings, docs and commit messages are in
  English.
- The companion UI stays bilingual: English/French strings live in
  `companion/i18n_fr/` and every user-facing string literal.
- A comment says what the code does when that is not obvious, and why:
  invariants, security invariants, units, pointers to a spec.
- No plan, ticket, decision, review or phase IDs in comments. That history
  lives in git and `.planning/`.
- `scripts/check_comment_history.py check` enforces this in CI.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

- The full architecture, the ADS-B to frame data flow, the persistent-state map and the deploy path are in `ARCHITECTURE.md` at the repository root; read it before changing a module boundary.
- Device: ESP-IDF firmware in `firmware/main/`, entry `app_main.c`, one wake, poll, display, deep-sleep cycle driven by `state_machine.c`.
- Poll process: `server/poll_loop.py` (systemd oneshot every 30 s) runs `server/polling/fleet_cycle.py` then `server/poll_cycle.py` per frame: detect, enrich, render, write `panel.bin`.
- Device server: `stub-server/byos_server.py` serves the device protocol (`/device/v1/setup`, `/device/v1/display`, `/device/v1/log`, `/img/...`) on loopback behind Caddy.
- Companion: `companion/app.py` is the invited-user configuration web app (Auth0 sign-in, default-deny access, route table in `companion/routes.py`); it writes `fleet.db` together with the device server, the fleet CLI and the deploy migration.
- Persistent state: `fleet.db` and `history.db` (SQLite) plus JSON files under one state root, each frame in its own `devices/<id>/` directory.
- Backup: `deploy/backup/skypane_backup.py`, a nightly systemd oneshot of the state root.
- Deploy: manual `workflow_dispatch` in `.github/workflows/deploy.yml`, then `deploy/deploy.sh` and `deploy/activate.sh` (atomic release swap, rollback on a failed probe).
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

- **Sketch findings for skypane** (the companion app's current design system — tokens, colour and contrast, typography, spacing, cards, control density, navigation, and page patterns — maintained continuously across phases) → `Skill("sketch-findings-skypane")`
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:

- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
