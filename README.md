# SkyPane

**An e-ink wall frame that shows the aircraft taking off from, or landing
on, Paris-Orly's runway 3 — right now.**

<p align="center">
  <img src="docs/panel-preview.png" width="400"
       alt="A SkyPane panel: an Air France A320 illustration above the line 'AF1006 to New York', labelled DEPARTING, ORY · RWY 3">
  <br>
  <sub>A server-rendered panel (sample data; on-screen colours are nominal,
  not a colour-accurate view of the physical six-colour glass).</sub>
</p>

SkyPane is a personal hobby project. A small cloud server watches free,
public ADS-B data for the aircraft using a runway near each frame (Orly's
runway 3 first), works out who it is and where it's going, and renders an
image for the frame's E Ink Spectra 6 panel: 1200×1600 on the 13.3" frame,
800×480 on the 7.3" frame. A battery-powered ESP32-S3 behind the glass
wakes up, downloads the new image if it changed, redraws, and goes back to
deep sleep.

## Status

Working and running on real hardware: the owner's frames and a small
fleet of frames lent or given to invited testers, all served by one server.
Each frame has an owner, a place in France and its own detection settings;
an administrator Console prepares new frames over USB, publishes firmware
releases and reads the testers' feedback, and a getting-started wizard
takes a tester from the box to their own picture. It's not a commercial
product and not packaged for anyone else to deploy — but the code, the
hardware notes and the design decisions are all here if you want to build
something similar.

The frame has one view, the aircraft. The RER (Orly-Ville) next-departures
view and the physical button that would have switched views were dropped
from the project on 2026-10-28 (`.planning/PROJECT.md`, "Out of Scope").

## How it works

```
 ADS-B aggregators ──┐
 (adsb.fi, adsb.lol) │    ┌──────────────── VPS ─────────────────┐
                     ├──▶ │ poll loop (every 30 s)               │
 route lookup ───────┘    │   detect → enrich → render panel     │
 (adsbdb.com)             │ device server  (HTTPS, via Caddy)    │ ◀── frame wakes,
                          │ companion web app (Auth0 sign-in)    │     polls, sleeps
                          └──────────────────────────────────────┘
```

- **Detect** — find the aircraft on or near runway 3 and whether it's
  departing or arriving; two independent aggregators corroborate each
  other.
- **Enrich** — callsign → airline, aircraft type and route.
- **Render** — draw directly onto the panel's six-colour palette with
  Pillow; airline-specific aircraft illustrations are dithered in.
- **Device** — ESP-IDF firmware on a wake → poll → display → deep-sleep
  cycle. The image is SHA-256 hashed, so the panel only redraws when
  something actually changed.

`ARCHITECTURE.md` has the full picture.

## Repository layout

| Directory | What it is |
|---|---|
| `server/` | The render pipeline: ADS-B detection, route enrichment, panel rendering and the poll loop. See `server/README.md`. |
| `firmware/` | ESP32-S3 firmware (ESP-IDF, C). Derived from [FlightPortrait](https://github.com/flightportrait/frame) — see `firmware/VENDOR.md`. |
| `companion/` | The web app (stdlib only, Auth0 sign-in for invited people, English or French UI): owners and co-managers see what each frame is showing, change its look and place, check its health and send feedback; the getting-started wizard claims a new frame; the administrator Console prepares frames, manages people and firmware releases, and reads feedback. People can delete their own account. |
| `deploy/` | Provisioning scripts, systemd units and the runbook for the always-on VPS. See `deploy/README.md`. |
| `stub-server/` | The device-protocol server (`byos_server.py`): `deploy/skypane-byos.service` runs it in production, and it also runs locally for firmware bring-up. |
| `scripts/` | Project tooling and the CI gates: the comment-history, SPDX-header and function-size checks, the test-shard planner, the attribution check, the exposure scan, firmware release helpers and the multi-site replay tools. |
| `test-support/` | Shared test fixtures and contracts, put on the import path by `pyproject.toml` and imported as `skypane_test_support`, plus the tests of the CI gates. |
| `docs/` | Reference documents: the image container format (`docs/IMAGE-FORMAT.md`) and the plane-screen layouts (`docs/plane-screen-layouts.md`). |
| `design-exploration/` | The plane-screen layout mock-ups (`design-exploration/plane-screen/`) behind `docs/plane-screen-layouts.md`. |
| `hardware/` | Bill of materials, bring-up log, battery-life measurements. |
| `adsb-test/` | The early spike that proved public ADS-B feeds can see low-altitude traffic near runway 3. |
| `.planning/` | Planning history: requirements, roadmap, per-phase plans and summaries. Kept as a record of how the project was built. |

The root `conftest.py` is collected before any test file and wires `test-support/` into every pytest run: the non-loopback network guard and the injectable flight-data providers.

## Hardware

Two hardware types are supported, both Seeed kits built on the XIAO
ESP32-S3 Plus with an E Ink Spectra 6 panel (six colours) and a 3.7 V LiPo
pack:

- the **XIAO ePaper DIY Kit EE02** with the 13.3" panel (1200×1600), the
  owner's wall frame, about €210 including VAT and shipping;
- the **XIAO ePaper DIY Kit EE04** with the 7.3" panel (800×480), the
  testers' frame, in a printed tray behind an IKEA frame, about €73 per
  frame.

`hardware/BOM.md` has the full lists, including a warning about battery
connector polarity (reversed polarity destroys the board).

One bring-up gotcha worth knowing before you flash anything: after each
wake cycle the board disappears from the USB device list within seconds.
That looks exactly like a boot loop, but it's deep sleep powering the USB
peripheral off. `hardware/BRINGUP-LOG.md` explains how to tell the two
apart.

## Running it locally

Production and CI run Python 3.14. The code also runs the tests on an
older local 3.x (for example 3.13).

```bash
python3 -m venv server/.venv
server/.venv/bin/pip install --require-hashes -r server/requirements.txt
```

To run the tests too, install the dev superset instead (adds pytest and
friends on top of the runtime pins above):

```bash
server/.venv/bin/pip install --require-hashes -r server/requirements-dev.txt
```

Render a panel by hand (writes the 960,000-byte panel file plus a PNG
preview):

```bash
server/.venv/bin/python3 -m server.plane.render --state departing --callsign AF1380 --out /tmp/panel.bin --preview /tmp/panel.png
```

Run one real poll cycle against the live ADS-B feeds:

```bash
server/.venv/bin/python3 server/poll_loop.py --once --state-dir /tmp/skypane-state
```

## Tests

```bash
./scripts/run-all-tests.sh
```

This is exactly what CI runs: a thin wrapper over `pytest -n auto --cov`.
pytest and pytest-xdist own discovery and parallelism (`JOBS=1` for
serial), pytest-cov enforces the coverage gate, and extra arguments are
passed straight through to pytest (e.g. `./scripts/run-all-tests.sh -k
dither`). Firmware logic that doesn't need hardware has host tests:
`firmware/tests/run_host_tests.sh`.

On macOS the plain run fails for platform reasons (BSD `mv`, no `/proc`, a
case-insensitive volume, no libraqm). `./scripts/run-tests-in-ci-image.sh`
runs the core group in CI's Linux environment (python:3.14 with libraqm,
GNU coreutils, `/proc`, a case-sensitive file system) so a failure there is
a real one; it needs a running container runtime (Docker Desktop, Colima or
Podman), and the first run pulls the image and installs the hash-locked dev
requirements, which takes several minutes.

The companion's browser tests use pytest-playwright and need the
Chromium headless shell:
`server/.venv/bin/python3 -m playwright install --only-shell chromium`.
Locally, a missing browser shows up as a pytest skip with a reason; in CI,
or with `SKYPANE_REQUIRE_BROWSER=1`, it fails the run. Run only the
browser tests with `./scripts/run-all-tests.sh -m browser`.

## Firmware

The firmware builds in a pinned ESP-IDF container, so no toolchain
install is needed, and the compiled image carries no credential of its
own — every build is identical for every device:

```bash
firmware/build.sh
```

A new frame is normally prepared from the administrator Console, in the
browser, over USB (`deploy/README.md`, "Preparing a frame from the
console"): it writes the firmware, an enrolment secret and the server's
address, and no network. The frame's owner then sets the Wi-Fi network on
the frame's own setup page: at first power-on, or later on request from the
companion, the frame opens its own access point, and the network name and
password typed there are kept in the frame's main NVS namespace.

For bench work, flashing is a separate, host-native step
(`firmware/flash.sh`) because Docker's USB passthrough is unreliable on
macOS, and `firmware/provision.sh` writes a Wi-Fi network and the server's
API base into the frame's `secret` NVS partition over USB, never compiled
in:

```bash
firmware/provision.sh <serial-port> --wifi-ssid <ssid> --api-base <url>
```

### The 7.3" frame (EE04)

The EE04 frame (XIAO ESP32-S3 Plus with a 7.3" E Ink Spectra 6 panel,
800x480) is the testers' frame. It uses a different panel driver and
layout but the same server, protocol, signing key and companion. Build it
with the board selector, which writes to its own directory:

```bash
SKYPANE_BOARD=second firmware/build.sh
```

`SKYPANE_BOARD` defaults to `ee02`. CI builds the EE04 image in a separate
job and checks the result against the board. The server offers the type
only while `SKYPANE_ENABLE_SECOND_HARDWARE=1` is set in the production env
file, which only the owner sets (`deploy/README.md`, "Lifting the
second-hardware switch"). Its battery capacity is the owner-stated nominal
value of the pack, not a measurement (`hardware/BOM.md`, "Battery pack per
hardware type"). The bench build, provisioning, flashing and enrolment
procedure is in `hardware/SECOND-HARDWARE-SUPPORT.md`.

## Deployment

In production, the poll loop, the device server and the companion app run
as separate systemd services on a small VPS, behind Caddy for TLS. A push
to `main` runs CI but deploys nothing: the owner starts each deploy by hand
(the `workflow_dispatch` workflow `.github/workflows/deploy.yml`), and it
deploys only the tip of `main` after a green CI run. The runbook is in
`deploy/README.md`.

## Data sources

This project uses real-time ADS-B aircraft position data from
[adsb.fi](https://adsb.fi), queried first of two default aggregator
sources by every automated poll as of 2026-08-27. It is joined by
[adsb.lol](https://adsb.lol) as the second default source — two
independent feeds can corroborate or contradict a single reading, which
one feed alone cannot; adsb.lol's data is CC0-licensed and credited here
by choice, not because its licence requires it. Callsign/airline/route
enrichment is provided by [VRS Standing Data](https://github.com/vradarserver/standing-data)
(CC0, read through the [adsb.lol](https://adsb.lol) mirror, credited by choice)
and by [adsbdb.com](https://www.adsbdb.com), a free, unauthenticated,
crowdsourced lookup service.

No raw aggregator data is republished: the device downloads a rendered
image of one selected flight, not a feed or a dataset. `COMPLIANCE.md`
has the terms analysis for every source, including
[airplanes.live](https://airplanes.live), which is still available as an
opt-in `--provider` but no longer called by default.

Credits are generated from `companion/credits.json` and shown at the
public `/credits` page.

Thanks to the volunteers who feed and run these services.

## Licence

This repository belongs to the owner's personal account and is currently
public. The licences below describe the terms under which the code is
released to whoever receives it.

SkyPane's own code and documentation are released under the
[GNU Affero General Public License v3.0](./LICENSE) (AGPL-3.0-only).
Some parts have other licences:

| Path | Licence |
|---|---|
| `firmware/`, `stub-server/byos_server.py` | Apache-2.0 — derived from FlightPortrait © 2026 YODE PTE LTD ([`firmware/LICENSE`](./firmware/LICENSE), [`firmware/NOTICE`](./firmware/NOTICE)) |
| `server/assets/fonts/` | SIL Open Font License 1.1 (Inter, Zilla Slab, PT Serif) |
| `server/assets/icons/plane-*` | ISC (derived from Lucide) |
| `server/assets/icons/illustrations/` | AI-generated images, not AGPL-licensed — see below |

[`NOTICE`](./NOTICE) has the full map. Each vendored directory has a
`VENDOR.md` with per-file provenance.

In short, the AGPL means you're free to use, study, modify and share
SkyPane, including running it as a service, as long as you publish your
changes under the same licence, including the code of a modified server
that other people use over a network.

### Commercial licence

If you'd like to use SkyPane in a product or service without the AGPL's
obligations, for example without publishing your own changes, a
commercial licence is available. Get in touch with the owner through
[github.com/florianlepont](https://github.com/florianlepont).

Everything published before 2026-09-23 was released under the MIT
License (the last MIT version on `main` is commit `efafc89`), and copies
obtained under those versions stay MIT, including copies already taken
while the repository was public.

### Trademarks

Airline names, logos and liveries, and the insignia of state and military
aircraft, shown in the illustrations belong to their respective owners.
They are used only to identify the aircraft on the runway, in a
non-commercial project. SkyPane is not affiliated with or endorsed by any
airline, airport operator, aircraft manufacturer or government body. If
you hold rights in one of these marks and want it removed, please contact the
owner (see the commercial licence paragraph above) and it will be
replaced with a generic aircraft.

## Contributing

There is no public issue tracker or pull request flow. Questions, proposals
and patches are sent to the owner directly — see
[`CONTRIBUTING.md`](./CONTRIBUTING.md), which explains the licence terms that
apply to contributions.

## Security

Please report vulnerabilities privately — see [`SECURITY.md`](./SECURITY.md).

## How this was built

SkyPane is developed with heavy use of AI coding assistants (mostly
Claude Code), which is why many commits carry a `Co-Authored-By` trailer
and why `.planning/` and `.claude/` exist. Every change is reviewed and
verified before it lands on `main`.
