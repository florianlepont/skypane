# Third-Party Data Source Compliance

This document states, per third-party data source this project actually
reaches (or was researched and deliberately did **not** end up reaching),
what its published terms require and what this repository does about it.
It uses the same per-source shape `server/assets/fonts/VENDOR.md` and
`server/assets/icons/VENDOR.md` already establish for vendored assets:
source, upstream link, the date the terms were checked, what the terms
require, and a verdict.

Fourteen sources are covered, not the three originally scoped —
`server/plane/enrich.py` reaches a fourth aggregator in production
(adsbdb.com) that predates this document, `server/plane/detect.py` gained
a fifth (adsb.lol, 2026-08-27) as a second default ADS-B source, the
OurAirports catalogue joined as build-time data (never fetched at run
time), the location page's map reaches three more from the browser (the
Leaflet library and the OpenStreetMap tile and search services), the Airlines
editor optionally reaches the Anthropic API from the server, the
administrator console serves the esptool-js flasher library to the browser, and
leaving any of them out would make this document incomplete.

The document also holds one section about the data the project itself collects from
frames ("Frame telemetry and privacy"), a draft the owner has read and answered; no lawyer has reviewed it.

Every behavioural claim below (request cadence, caching, what is and is
not republished) is grounded in the file that implements it, named
explicitly, so a reader can check the code rather than trust this
document.

---

## adsb.fi

- **Used in shipped code:** Yes — the first-queried of two default ADS-B
  aggregators an automated poll queries, via `server/plane/detect.py`
  (provider key `adsbfi`, endpoint
  `https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{dist}`).
- **Upstream:** https://adsb.fi
- **Terms checked:** 2026-08-26 (fetched directly during this phase's
  research).
- **What the terms require:** adsb.fi's own README states that a user of
  their data "must cite adsb.fi and include a link to our home page."
- **Verdict — citation, in full, satisfying the requirement:**

  > This project uses real-time ADS-B aircraft position data from
  > [adsb.fi](https://adsb.fi), queried first of two default aggregator
  > sources by every automated poll as of 2026-08-27.

  The same citation sentence also appears in `README.md`'s Data Sources
  section, where a visitor actually reads it — this document alone would
  satisfy the letter of the requirement but not its intent, since almost
  nobody reads a repository's compliance document before its README. Both
  places must agree; if one is ever edited, update the other in the same
  change.
- **Personal, non-commercial clause:** adsb.fi open data is for personal,
  non-commercial use only, and its operators ask to be contacted for
  commercial or higher-rate needs (source: the README of
  github.com/adsbfi/opendata, checked 2026-10-30). A multi-zone contact
  draft is recorded in the credits work as the document
  `56-PROVIDER-CONTACT.md`; its status is "deferred": the owner will send it once the fleet has more
  than 10 registered users.
- **Credits:** the credits are generated from `companion/credits.json` and
  shown at the public `/credits` page.
- **Status:** requirement met, citation present in two places.

## adsb.lol

- **Used in shipped code:** Yes — the second default ADS-B aggregator an
  automated poll queries, right after adsb.fi, via `server/plane/detect.py`
  (provider key `adsblol`, endpoint
  `https://api.adsb.lol/v2/point/{lat}/{lon}/{dist}`).
- **Upstream:** https://adsb.lol
- **Terms checked:** 2026-08-27 (both the endpoint and the licence/privacy
  page verified live the same day, during this task's research).
- **What the terms require:** adsb.lol's own licence/privacy page
  publishes its data under **CC0** — no attribution is contractually
  required.
- **Credit-by-choice, not a requirement:** this project credits adsb.lol
  in `README.md`'s Data Sources section anyway, alongside adsb.fi's
  contractually-required citation, so a reader is not left to guess which
  credit is a term and which is a courtesy. Say it plainly here: crediting
  adsb.lol is a house-style consistency choice, not something its CC0
  licence obligates.
- **Sustainability caveat — read this as a real, disclosed risk, not a
  formality:** no API key is required to query adsb.lol today, **but
  adsb.lol's own upstream documentation pre-announces that a
  feeder-contributed API key may become required in future.** That is the
  same volunteer-funding pressure that closed airplanes.live's free tier
  the same day this second source was added — see the airplanes.live
  entry immediately below for the worked example of what happens when
  that pressure resolves against a project like this one.
- **Verdict:** adsb.lol is recorded here as a **known-temporary** second
  source, not a settled permanent guarantee. The code already degrades
  gracefully if it ever starts refusing requests:
  `poll_current_aircraft()` treats an unreachable adsb.lol as a
  single-source, uncorroborated poll rather than suppressing the display —
  proven by `server/test_plane_detection.py` check 27 ("poll_current_
  aircraft (default order): adsb.lol unreachable degrades to
  single-source, not suppressed").
- **Status:** requirement (CC0 credit-by-choice) met; known-temporary,
  watched for a future key requirement, no open action today.

## airplanes.live

- **Used in shipped code:** present in the code, but unreached by the
  default poll path. `server/plane/detect.py` retains the `airplaneslive`
  provider entry (endpoint
  `https://api.airplanes.live/v2/point/{lat}/{lon}/{dist}`) for explicit
  `--provider` use only — by a feeder operator, sponsor, or licensee — and
  it is never queried by an automated poll cycle.
- **Upstream:** https://airplanes.live (attribution/redistribution terms
  documented at `https://airplanes.live/api-guide/`).
- **Terms checked:** attempted 2026-08-26 — the `/api-guide/` page
  returned **HTTP 403** on two independent automated fetch attempts this
  phase's research session made, and again on a third attempt made during
  an earlier plan's execution.
- **The 2026-08-27 reply:** a reply to the clarification email the
  developer had sent airplanes.live about commercial-use terms arrived
  this day. In substance: airplanes.live discontinued its free API tier
  for cost-sustainability reasons, and access is now gated behind one of
  three routes — running an ADS-B feeder, paying for a sponsorship, or
  holding a commercial licence for any revenue-generating use.
- **Live verification, same day:** a GET against the exact endpoint
  template `server/plane/detect.py` uses in production
  (`https://api.airplanes.live/v2/point/{lat}/{lon}/{dist}`) returned
  **HTTP 403**, while the adsb.fi endpoint in the same file returned
  **HTTP 200**.
- **What the terms require:** still not directly read — the `/api-guide/`
  page remains unreachable by automated fetch — but the 2026-08-27 reply
  makes the free-tier access requirement moot for this project's purposes:
  a feeder, a paid sponsorship, and a commercial licence were all
  considered and declined (`.planning/PROJECT.md` Key Decisions).
- **Verdict — resolved:** adsb.fi is promoted to default provider (later
  the same day joined by adsb.lol as a second default source — see the
  adsb.lol entry above); the `airplaneslive` provider entry stays in
  `detect.py` for explicit `--provider` use by a feeder operator, sponsor,
  or licensee, and is not queried by any automated poll. Because shipped
  behaviour no longer reaches the service, its terms are no longer a
  blocker on anything this repository does — and the item that was waiting
  on a clarification-email reply has now received one.
- **Status: resolved (2026-08-27).** No longer an open item — see the
  demotion above.

## adsbdb.com

- **Used in shipped code:** Yes — callsign/airline/route enrichment,
  queried by `server/plane/enrich.py`'s `lookup_route()` /
  `default_transport()` against `https://api.adsbdb.com/v0/callsign/{callsign}`.
- **Upstream:** https://www.adsbdb.com
- **Terms checked:** 2026-08-26 — adsbdb is documented (in
  `server/plane/enrich.py`'s own module docstring, informed by
  the original research) as a free, unauthenticated, crowdsourced service with no
  documented rate limit.
- **What the terms require:** no explicit attribution or redistribution
  clause was found published for this API; it is treated as an
  unauthenticated public lookup service, used only to enrich data this
  project already holds (a callsign it detected itself), not to
  republish adsbdb's own dataset.
- **Request pattern:** one lookup per newly-seen callsign, or per callsign
  whose cache entry has expired. Only two outcomes are cached at all
  (`enrich.py`'s `_lookup()`): a 404, or a 2xx response whose body yields
  no parseable route, is stored as a miss; a resolved route is stored as
  a hit. Every other outcome — a timeout, a connection error, a 429, a
  5xx, or any other non-404 4xx — is treated as transient and is never
  cached, so the same callsign is retried on the very next call rather
  than poisoned by a passing upstream hiccup. A cached miss is trusted
  for `CACHE_MISS_TTL_S` (one day); a cached hit for `CACHE_HIT_TTL_S`
  (thirty days) — past its TTL, an entry is evicted and the callsign is
  looked up again (`enrich.py`'s `_fresh_entry()`). The cache is also
  bounded by entry count (`CACHE_MAX_ENTRIES = 300`) and evicts
  least-recently-used first (`trim_cache()`). This keeps request volume
  low without letting a stale answer — for example a callsign whose
  operator changed — survive forever (the original research: tens to low
  hundreds of enrichment calls/day for this airport's traffic,
  live-verified at a 52.6% real-world hit rate).
- **Cache TTL review:** the thirty-day positive cache TTL is unchanged by
  the fleet work (the shared cache reuses `enrich.py`'s TTLs) and is
  flagged for review in the credits work.
- **Verdict:** used within the bounds of what a free, unauthenticated,
  crowdsourced lookup service reasonably expects — low request volume,
  no redistribution of its dataset, self-identifying `User-Agent` string
  (`enrich.py`'s `USER_AGENT` constant) naming this project and pointing
  back at `server/README.md`.
- **Status:** requirement (none explicit) met; no open item.

## OurAirports

- **Used in shipped code:** Yes, as build-time data only.
  `scripts/build_airports.py` turns a committed raw subset
  (`scripts/data/ourairports-fr-airports.csv` and
  `scripts/data/ourairports-fr-runways.csv`) into
  `server/data/airports_fr.json`, which `server/airports.py` reads. The
  catalogue provides runway thresholds, designators, airport names and
  airport codes.
- **Upstream:** https://ourairports.com/data/ (data dictionary:
  https://ourairports.com/help/data-dictionary.html).
- **Terms checked:** 2026-10-31. The data page states: "All data is
  released to the Public Domain, and comes with no guarantee of accuracy
  or fitness for use."
- **What the terms require:** no attribution is required; this project
  credits OurAirports on the credits page as a courtesy. There is no
  guarantee of accuracy, which is why the build validates every runway
  and reports each exclusion in `scripts/data/ourairports-exclusions.json`.
- **Snapshot:** dump dated 2026-10-31, pinned in
  `scripts/data/ourairports-source.json`. Committed subset hashes:
  airports `46e1af5bc60e2ea60362cbdee8779541ba9c6a46ec2a99d098804b0b808591a0`,
  runways `b334d3d901f51a171b6ffcef1bbae08cd93556176523940966238390a5a5f5bc`.
  A refresh is a visible three-file diff (two CSV subsets and the built
  catalogue).
- **Verdict:** build-time only. Nothing downloads or calls OurAirports at
  run time; credited as a courtesy.
- **Status:** requirement (none) met; no open item.

## PRIM / Île-de-France Mobilités

- **Used in shipped code:** **No.** This project's v1 ships a single
  plane-only view; the RER (Orly-Ville) view PRIM was researched for is
  explicitly deferred to v2 (`.planning/REQUIREMENTS.md`, the transit-information requirements,
  "Deferred 2026-08-11 — user-requested scope reduction so v1 ships
  single-view (plane-only)").
- **Verification:** a case-insensitive, word-bounded grep for `prim`,
  `iledefrance`, and `aerodatabox` across every git-tracked `.py` file
  under `server/` and `stub-server/` returns zero matches (re-verified
  2026-09-28, after later work added many more source and test files
  that use "prim" only as a substring of unrelated words like "primary"
  or "priming" — a plain substring grep now finds those false positives,
  so the check must be word-bounded and restricted to tracked files, not
  a local `server/.venv/` that may contain third-party libraries using
  the same substrings):
  `` git grep -niE '\bprim\b|iledefrance|aerodatabox' -- 'server/**/*.py' 'stub-server/**/*.py' ``
  — no output, confirming none of the three platform names appear
  anywhere in shipped code, PRIM included.
- **Verdict:** PRIM/IDFM's terms (including its CGU republication clause,
  which could not be independently fetched during research — two
  candidate URLs also returned 403) are genuinely immaterial to this v1
  repository, because nothing in shipped code calls the platform.
- **Status:** not used, terms not applicable to v1. **Must be revisited
  when v2 planning starts** — do not assume this "not applicable"
  determination still holds once the deferred transit-information work is picked back up; PRIM's
  SIRI Lite quota figures are themselves only community-sourced as of
  this writing (see `.planning/STATE.md` Blockers/Concerns) and should be
  re-verified against the live PRIM account dashboard at that time.

## AeroDataBox

- **Used in shipped code:** **No.** Early planning considered AeroDataBox
  (Airport FIDS, schedule-based) as the flight-data source; this was
  reversed during scoping in favour of the local geofenced ADS-B
  aggregation approach `server/plane/detect.py` actually implements (see
  `.planning/PROJECT.md`'s Alternatives Considered / What NOT to Use —
  local ADS-B receiver/aggregators chosen over public
  flight-data/schedule APIs).
- **Verification:** same grep as the PRIM entry above
  (`` git grep -niE '\bprim\b|iledefrance|aerodatabox' -- 'server/**/*.py' 'stub-server/**/*.py' ``)
  returns zero matches for `aerodatabox`.
- **Verdict:** no AeroDataBox API key was ever provisioned, and no request
  to any AeroDataBox endpoint is ever made by shipped code. Its terms are
  not applicable.
- **Status:** not used, no open item.

## OpenSky Network

- **Used in shipped code:** **No.** Researched on 2026-11-17 as a source of the
  real leg (origin of an arrival, destination of a departure) for flights that
  adsbdb has no route for, and **deliberately not used**.
- **Upstream:** https://opensky-network.org (REST API at
  https://openskynetwork.github.io/opensky-api/rest.html).
- **Terms checked:** 2026-11-17. The terms page refuses automated fetches
  (HTTP 403 and 503), so the owner read it in a browser and pasted the
  Acceptable Use Policy and Data License Agreement to this project's
  session.
- **What the terms say** (section 1 and section 3 (vi) of the agreement): the
  data is licensed "solely for the purpose of non-profit research and
  non-profit education"; any use by a for-profit or commercial entity needs a
  written licence; and "operational use of the REST API in any live product,
  service, or automated system also requires a written license, regardless of
  the entity's non-profit status." Redistribution to anyone outside the
  licensee's institute is also forbidden (section 3 (iii)).
- **Verdict:** this project polls its sources from a server, shows the result
  on a product and is meant to grow into a fleet. That is operational use of a
  live product, so OpenSky's REST API may not be used without a written
  licence from OpenSky Network (contact@opensky-network.org). No account was
  created, no key was provisioned and no request is made by shipped code. The
  research tests of 2026-11-17 were a handful of anonymous requests, outside
  the project's code.
- **Technical note, recorded so it need not be redone:** an anonymous test
  showed an arrival's origin appears 10 to 35 minutes after landing, and the
  destination of a departure was empty in 40 to 100 % of the rows (Roissy
  48 %, Orly 40 %, Nantes 100 %). It could only have completed the recent-flights
  list afterwards, never the screen.
- **Status:** not used. Reopen only with a written licence from OpenSky
  Network.

## VRS Standing Data

- **Used in shipped code:** Yes. `server/plane/enrich.py` asks it **before**
  adsbdb for the route of a callsign (`resolve_route()` with a leg context,
  called from `server/poll_cycle.py`), through the adsb.lol mirror
  `https://vrs-standing-data.adsb.lol/routes/{prefix}/{callsign}.json`.
- **Upstream:** https://github.com/vradarserver/standing-data (the data),
  https://www.adsb.lol/docs/acknowledgements/open-source/ (the mirror).
- **Terms checked:** 2026-11-18 (the repository README, read by the research
  of that day).
- **What the terms say:** the standing data is published under **CC0**: no
  attribution is required. The files are static: one file per callsign, with no
  date and no aircraft. The mirror's older API route is marked deprecated; the
  static files are what this project reads.
- **What this repository does about it:** one `GET` per callsign never seen in
  the last month (a miss is kept for a day, a transient failure is not kept),
  identified by the project's `User-Agent`, through the same bounded fetch as
  adsbdb (`server/polling/http_fetch.py`). Its answer is cached in the same
  `enrichment_cache` as adsbdb's. A VRS route is used only when its leg at the
  watched airports exists for the observed direction; otherwise adsbdb answers
  as before. The VRS key removes the leading zero of the flight number
  (`IBE05RR` is `IBE5RR`).
- **Why:** measured on 2026-11-17 against Flightradar24 on 155 flights at four
  airports (`.planning/workstreams/v1-2/phases/65-runway-3-tracking-and-battery-curve-validation/65-ROUTE-SOURCES-MEASURE.md`):
  adsbdb alone gave the right route for 80 % of the flights, VRS first then
  adsbdb for 94 %.
- **Credit by choice:** the standing data is credited in `README.md`'s Data
  Sources section, as adsb.lol is.
- **Sustainability caveat:** it is a community file set with no service level.
  The code degrades to adsbdb alone if the mirror stops answering.
- **Status:** requirement (CC0) met; known community dependency, no open action.

## OpenStreetMap tile server

- **Used in shipped code:** the headers are in place; the map code that
  requests tiles is completed by the map page plan. Tiles are requested
  **by the visitor's browser**, from the Location and detection page only.
  `companion/page_policy.py` names `https://tile.openstreetmap.org` in the
  `img-src` of that page's Content-Security-Policy and in no other response
  (`companion/test_page_policy_headers.py` checks every route). The server
  never fetches a tile and keeps none.
- **Upstream:** https://operations.osmfoundation.org/policies/tiles/ (tile
  usage policy), https://www.openstreetmap.org/copyright (attribution).
- **Terms checked:** 2026-11-03 (fetched the live policy page).
- **What the terms require:** the exact URL
  `https://tile.openstreetmap.org/{z}/{x}/{y}.png`; visible attribution
  "© OpenStreetMap contributors" on or next to the map; a
  valid HTTP Referer from web pages and no restrictive Referrer-Policy that
  prevents it; browser caching honoured, no `no-cache` request headers; no
  bulk download, prefetching or offline use; no more than the tiles the
  visitor is viewing. Availability is best effort, with no SLA, and access may
  be withdrawn without notice. No key or account exists.
- **What this repository does:** the page's CSP allows only the one tile host
  as an image source and `script-src` stays `'self'`. The map code in
  `companion/static/place-map.js` (map plan) must use the exact URL, set the
  tile layer's referrer policy to send the origin as Referer, create no
  prefetch or offline feature, and show the attribution. No other page,
  script or stylesheet requests this host. The tile URL is meant to live in
  one constant so another provider can replace it.
- **How the attribution is shown (owner decision):** the map has
  no strip of text over it. A discreet round "i" button sits on the map (always
  on screen, 44 px target, `aria-expanded`) and opens a popover whose first line
  is the link "© OpenStreetMap contributors" to
  https://www.openstreetmap.org/copyright, followed by the ODbL data credit, the
  tile-server and Nominatim credits, the privacy line and the copyright and
  "report a map problem" links. The popover closes on Escape or a tap outside.
  This is a one-tap control rather than always-visible text: the OpenStreetMap
  attribution guidance accepts an "i" control for small maps, but the tile
  policy's wording ("visible attribution") should be re-read at the next
  terms check, and the always-visible strip restored if it is judged too hidden.
- **Difference from the plan's spec:** the live policy forbids a Referrer-Policy
  that stops the Referer being sent. The companion's global `Referrer-Policy`
  stays `same-origin` (unchanged) and the map code must override it for the
  tile requests only, via the tile layer option.
- **Privacy:** viewing the map asks OpenStreetMap's servers for pictures of the
  area; the saved position stays on SkyPane.
- **Verdict:** compatible when used as designed (interactive viewing, one page,
  no prefetch). Open item: the map plan implements the behaviour above.
- **Status:** headers met; behaviour pending the map plan.

## Nominatim

- **Used in shipped code:** the headers are in place; the search code is
  completed by the map page plan. Searches are sent **by the visitor's
  browser**, from the Location and detection page only.
  `companion/page_policy.py` names `https://nominatim.openstreetmap.org` in
  the `connect-src` of that page's policy and in no other response. The
  server never calls Nominatim.
- **Upstream:** https://operations.osmfoundation.org/policies/nominatim/
- **Terms checked:** 2026-11-03 (fetched the live policy page).
- **What the terms require:** at most 1 request per second; a valid HTTP
  Referer or an identifying User-Agent (a browser sends its own User-Agent, so
  the Referer is the identification); visible attribution; use only when
  directly triggered by the end user; no auto-complete search, no systematic
  or periodic queries, no scraping of details pages; results cached on the
  client where practical; the service must be switchable without a software
  update; no personal data submitted.
- **What this repository does:** the search code in
  `companion/static/place-map.js` (map plan) must search only on an explicit
  submit, never while typing, keep at least one second between requests, and
  send the origin as Referer on that request, because the global
  `Referrer-Policy: same-origin` would otherwise send none to another origin.
  Results are used once to place a pin and are not stored by SkyPane.
  While typing, the field only lists airports from the page's own catalogue
  (no request at all); the address lookup still runs on submit only, and its
  results (up to five) are listed in the same suggestion list.
- **Difference from the plan's spec:** the policy asks that the service can be
  switched without a software update; the search host is a constant in the
  page code and in the CSP, so switching it is a SkyPane release, which is
  acceptable at this scale and noted here.
- **Privacy:** only the typed search text and the visitor's browser details
  go to OpenStreetMap; the saved position stays on SkyPane.
- **Verdict:** compatible when used as designed (user-triggered, rate-limited,
  no auto-complete). Open item: the map plan implements the behaviour above.
- **Status:** headers met; behaviour pending the map plan.

## Leaflet

- **Used in shipped code:** yes, as a vendored, unmodified library served by
  SkyPane itself from `companion/static/vendor/leaflet/` (`leaflet.js`,
  `leaflet.css`, `LICENSE`), linked by the Location and detection page only.
  There is no CDN, no key and no package manager at runtime.
- **Upstream:** https://leafletjs.com, https://github.com/Leaflet/Leaflet
  (npm tarball `leaflet@1.9.4`).
- **Terms checked:** 2026-11-03 against the `LICENSE` file in the tarball:
  BSD-2-Clause.
- **What the terms require:** keep the copyright notice and licence text with
  redistributed source and binary forms. No attribution on screen is needed
  for the library (the map shows OpenStreetMap attribution instead).
- **What this repository does:** `companion/static/vendor/leaflet/LICENSE`
  ships the licence text byte for byte; `VENDOR.md` there records the source,
  sizes, SHA-256 values, a scan for dynamic-code and network primitives, and
  the upgrade procedure. `companion/test_vendored_leaflet.py` checks the served
  hashes and the scan. The library is credited on the credits page.
- **Verdict:** compatible; vendored and hash-pinned.
- **Status:** requirement met; no open item.

## esptool-js

- **Used in shipped code:** yes, as a vendored, unmodified library served by
  SkyPane itself from `companion/static/vendor/esptool-js/` (`bundle.js`,
  `LICENSE`, `VENDOR.md`), loaded by the frame-preparation flasher module only.
  There is no CDN, no key and no package manager at runtime. The library makes
  no request of its own: it talks to the frame through the serial port the
  administrator's browser hands it.
- **Upstream:** https://github.com/espressif/esptool-js (npm tarball,
  version 0.7.1, maintained by Espressif).
- **Terms checked:** 2026-12-02 against the `LICENSE` file in the tarball:
  Apache-2.0.
- **What the terms require:** keep the copyright notice and licence text with
  redistributed source and binary forms, and state changes made to the files.
  No change was made.
- **Bundled libraries:** the single `bundle.js` carries pako (MIT and Zlib) and
  atob-lite (MIT) inside it, each with its own licence header in the file; no
  separate copy is vendored.
- **What this repository does:** `companion/static/vendor/esptool-js/LICENSE`
  ships the licence text byte for byte; `VENDOR.md` there records the source,
  the registry integrity check, sizes, SHA-256 values, a scan for dynamic-code,
  network, worker and storage primitives, and the upgrade procedure.
  `companion/test_vendored_esptool_js.py` checks the served hashes and the scan.
  The library is credited on the credits page.
- **Verdict:** compatible; vendored and hash-pinned.
- **Status:** requirement met; no open item.

---

## qrcodegen

- **Used in shipped code:** yes, as one vendored library file,
  `server/vendor/qrcodegen.py`, imported by the label renderer on the server.
  It draws the QR code of a frame's identity label as an inline image. There is
  no network access, no key and no package manager at runtime: the library
  imports only `collections`, `itertools`, `re` and `typing`.
- **Upstream:** https://www.nayuki.io/page/qr-code-generator-library (Project
  Nayuki, version 1.8.0, MIT).
- **Terms checked:** 2026-12-02 against the permission notice at the top of the
  file: MIT.
- **What the terms require:** keep the copyright and permission notice with
  copies of the software. The notice stays at the top of the vendored file.
- **What this repository does:** `server/vendor/VENDOR.md` records the source,
  both SHA-256 values and the only local change (one SPDX comment line).
  The file in the PyPI wheel and the file in the upstream repository were
  compared byte for byte before it was vendored.
  `server/test_label_qr.py` pins the hash and checks the file imports nothing
  else. The library is credited on the credits page.
- **Verdict:** compatible; vendored and hash-pinned.
- **Status:** requirement met; no open item.

---

## Runtime behaviour vs. the aggregators' constraints

- **Poll cadence:** `server/poll_loop.py` runs on a 30-second cadence
  (`server/README.md`'s "Poll cadence" section). A production cycle issues
  **two** aggregator requests per 30-second cycle — one to adsb.fi and one
  to adsb.lol, per `DEFAULT_PROVIDER_ORDER` — sent **in parallel**
  (`server/plane/detect.py`'s `poll_current_aircraft()` runs both through a
  `ThreadPoolExecutor`, not one after the other). Each provider still
  receives at most one request per 30-second cycle either way, and the
  code separately enforces at least `MIN_SECONDS_BETWEEN_CALLS` (1.1
  seconds) between two requests to the **same** provider — including
  across back-to-back cycles, such as a timer-driven cycle immediately
  followed by a manual "poll now". The documented limits differ per
  provider: adsb.fi documents a 1 request/second limit on its public
  endpoints and counts 4xx responses against it [CITED:
  github.com/adsbfi/opendata], while adsb.lol documents **dynamic** rate
  limits rather than a fixed request-per-second number [CITED:
  adsb.lol/docs/open-data/api] — one request every 30 seconds, spaced at
  least 1.1 seconds from the previous request to that same provider, sits
  comfortably inside either policy. An explicit `--provider all`
  invocation additionally reaches a third provider, airplanes.live, as one
  more parallel request in the same cycle, under the same per-provider
  spacing.
- **No raw aggregator data is republished.** What this project serves to
  the device is a rendered panel image (`server/plane/render/`)
  derived from a single selected flight
  (`server/plane/detect.py`'s `select_aircraft_for_runway()`) — not the
  aggregators' JSON responses, and not a bulk feed or dataset built from
  their data.
- **Enrichment load is minimized by caching.** `server/plane/enrich.py`'s
  persistent hit-and-miss cache (`lookup_route()`, `trim_cache()`) means
  a given callsign is queried against adsbdb at most once per poll cycle
  it appears in, and at most once per TTL window otherwise (one day for
  a miss, thirty days for a hit) — never once per poll cycle regardless
  of how many cycles that aircraft is tracked across.
- **The OurAirports catalogue is not a runtime dependency.** No request to
  OurAirports is ever made by the server, the companion or the device; the
  catalogue is a file committed to the repository.

## Fleet-wide ADS-B request budget

The fleet poll cycle serves every device from one shared, persisted budget.
This section supersedes the parallel two-request description under "Poll
cadence" above for the production cycle; nothing in the provider sections
is relaxed.

- **Global spacing:** at most one ADS-B request is started in any
  1.1-second window across the whole fleet, whichever provider, zone or
  process spends it. The spacing is enforced through a lock-guarded ledger
  file (`request_ledger.json`) in the state root, so overlapping processes
  share it. adsb.fi is used under its documented personal, non-commercial
  terms with the citation above, and at most 1 request/second [CITED:
  github.com/adsbfi/opendata].
- **Sequential per zone:** devices polling the same zone (same centre and
  radius) share one upstream request set: adsb.fi first, then adsb.lol, one
  after the other, not in parallel. A hundred devices in six zones cost
  twelve requests per cycle, not two hundred.
- **Failure pause:** a provider that fails, times out or answers with a
  4xx (including 429) is paused for 60 seconds for every device and
  process; a paused provider is not queried at all.
- **Capacity:** no new zone starts more than 25 seconds into a cycle, so
  roughly a dozen zones fit in a 30-second cycle; zones left over are
  served first on the next cycle (oldest-served first).
- **Position-mode zones are rounded:** zones for position-mode devices are
  queried with the device position rounded to two decimals (about 1 km),
  so neighbouring devices share one zone and the providers never receive
  a home coordinate more precise than that. Runway-mode zones use public
  airport reference points.
- **airplanes.live is never used for the fleet.** It stays an explicit,
  single-device `--provider` opt-in.
- **adsbdb lookups are deduplicated across devices** through a shared
  cache in the state root, with the TTLs unchanged (one day for a miss,
  thirty days for a hit), so a callsign seen by several devices costs one
  lookup.

---

## Anthropic API

- **Used in shipped code:** Yes, optionally — only while
  `SKYPANE_ANTHROPIC_API_KEY` is set on the server. One call per unidentified
  callsign prefix, made by `server/plane/airline_suggest.py` from the
  companion's administrator route (`POST /airlines/suggest`), to
  `https://api.anthropic.com/v1/messages` with model `claude-haiku-5-5`. It is
  never called from the poll cycle or while a page renders.
- **Upstream:** https://www.anthropic.com/legal/commercial-terms and
  https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
- **Terms checked:** 2026-11-21 (the Messages API, versioning, errors and
  data-retention pages fetched directly; the key is the owner's own account).
- **What is sent:** only the three-letter callsign prefix and up to four sample
  callsigns of that prefix (public ADS-B identifiers). Never a frame, owner,
  user, location or device datum, and never a history, photo or timestamp.
  `build_request()` is the only place the request is built and a test asserts
  its whole body.
- **What comes back:** a proposed airline name, validated (at most 100
  characters, no control characters or markup, no path separators) and stored
  in `airline_suggestions.json` as a suggestion only. A person must press the
  check or type a name before it reaches `manual_resolutions.json`; no
  background job applies it.
- **Retention at the provider:** the API documentation states that
  conversation content is not retained by default (with a documented exception
  for some model classes) and that retained data is never used for training
  without express permission; the account and its terms belong to the owner.
- **Cost bound:** one request per prefix ever (the answer, "no idea", a removal
  and a named prefix are all kept), at most 10 calls an hour and 60 a day, one
  attempt with a short timeout, failures cached for 15 minutes (6 hours for an
  authentication or billing error).
- **Verdict — compliant:** public identifiers only, optional, off without the
  key, bounded, never applied without a human.

---

## Frame telemetry and privacy (what a frame reports, who sees it)

> **Draft written by Claude, not legal advice.** This section describes what the code does. It
> has been read and answered by the owner (see "Owner's answers") and has not been reviewed by a
> lawyer. The parts added on 2026-12-17 (tester feedback, the Console's period counts, "Needs
> attention" group and CSV downloads, the update events) have not yet been read by the owner. A
> lawyer's review, if the owner wants one, happens before the first frame leaves home.
> That review is a hand-over gate, not a code gate:
> nothing in the build waits for it. Every statement below names the file that implements it so a
> reader can check the code; the questions at the end are left open on purpose.

- **What this is:** data the project collects itself from its own frames, not a third-party source.
  Frames will sit in other households, so the people who receive one must be able to read what it
  sends. The public page `/frame-data` (English and French, open without an account, linked from Account,
  the setup flow and the frame's label) says it in
  plain words; this section is the record behind that page. A test ties the page to the stored
  columns and to the retention constants (`companion/test_frame_data_page.py`), so a field added
  later without a disclosure fails the build.
- **Where it is stored:** in each frame's own `history.db` (`devices/<id>/`), written by `server/history_db.py` and `server/history_diag.py`; the update
  result in the firmware registry's device report and, since 2026-12-17, as an `update_ok` or
  `update_failed` event in the frame's `history.db`. Tester feedback is in `fleet.db` (see "Tester
  feedback"). Everything is on one rented virtual server (see
  "Where it is hosted").

### What a frame sends

Each wake, the frame's request to `/device/v1/display` carries these headers. The device server
(`stub-server/byos_server.py`, `_record_device_health`) parses each one strictly and stores
nothing it cannot parse.

| Header | What it carries | Stored as | Kept | Who sees it |
|---|---|---|---|---|
| `X-Battery-Mv` | battery voltage | `device_health.battery_mv` | 90 days in full, then an hourly summary with no end date | the person who runs the service; the household sees a percentage |
| `X-Fw-Version` | software version | `device_health.fw_version` | 90 days in full, then the version of each hour | the person who runs the service |
| `X-Boot-Reason` | why the frame last started | `device_health.boot_reason` | 90 days, then deleted | the person who runs the service |
| `X-Rssi` | Wi-Fi signal strength | `device_health.rssi` | 90 days, then deleted | the person who runs the service |
| `X-Wake-Stats` | wake number, step durations, previous wake outcome (13 fields, `server/wake_stats.py`, at most 192 bytes) | `device_health` wake columns | durations: 90 days in full, then hourly totals and highest values with no end date; wake numbers and outcome: 90 days, then deleted | the person who runs the service |
| `X-Diag` | health report (nine counters and codes, a ring of at most four failed wakes; `server/diag_report.py`, at most 256 bytes) | nine `diag_*` columns of `device_health` and the `device_events` table | 90 days, then deleted by the nightly job | the person who runs the service in detail; the household a short sentence |
| `X-Ota-Result` | result of the last software update | the device report of the firmware registry (the most recent entries per frame), and one `update_ok` or `update_failed` row of `device_events` per version per UTC day (`server/history_diag.py` `store_update_event`) | the registry: only the most recent entries; the events: 90 days, then deleted by the nightly job | the person who runs the service |
| `X-Hw-Type`, `X-Img-Fmt` | kind of frame, image format | not stored (they choose the picture) | not kept | nobody |

Two more things are kept without being telemetry: a running count of refused `X-Diag` headers
(`diag_dropped` in the frame's `meta` table, no content, no end date) and the time of each report.

### What is never sent, and why

No network name, router identifier, Wi-Fi password, address on the home network, location or free
text is sent by the frame itself. (A person can type a feedback message on Home; it is described
under "Tester feedback" and never comes from the frame.) This holds by construction, not by promise: `X-Wake-Stats` and `X-Diag` are closed
grammars of numbers and short fixed words with a bound on every number (`server/wake_stats.py`,
`server/diag_report.py`), a 256-byte cap on `X-Diag`, and the whole header is dropped (and counted)
on any violation. A compiled test builds the firmware's formatter and feeds its output to the
parser (`server/test_diag_firmware_agreement.py`). The frame keeps its own Wi-Fi password in its own
flash; it is never uploaded.

### Identifiers that are present

- The frame's identifier, which names its history directory and appears in the exports.
- The frame's authentication token. It is a credential, not telemetry; Caddy redacts the
  `Authorization` header from its log.
- The connecting internet address of each request, held by the web server's log. It is the
  household's public address.
- A hardware identifier, written once to the server's own log in the rare case where a frame's
  claimed kind does not match its registered kind (`stub-server/byos_identity.py`).

### Retention

| Data | Retention | Where set |
|---|---|---|
| Diagnostic columns and events (crashes, failed wakes, `update_ok`, `update_failed`) | 90 days, then deleted; readers hide older data even before the nightly job runs | `server/history_diag.py` `DIAG_RETENTION_DAYS`, `server/history_maintenance.py` |
| Tester feedback (message, frame snapshot, sender link) in `fleet.db` | 365 days, then deleted by the nightly prune; readers hide older rows even before it runs; deleted at once with its author's account; backups hold it until they roll off (the newest 14 on the server, the owner's copies as below) | `server/feedback.py` `FEEDBACK_RETENTION_DAYS`, `server/history_maintenance.py`, `server/fleet_db.py` `delete_user_guarded` |
| Feedback invitation dismissals in `fleet.db` | until the account is deleted | `server/feedback.py`, `server/fleet_db.py` `delete_user_guarded` |
| Raw battery readings and wake columns | 90 days, then rolled into hourly rows and deleted | `server/history_db.py` `RAW_RETENTION_DAYS` |
| Hourly summary | no end date (battery, version, step totals); signal strength, restart reason, wake number and outcome are not part of it | `server/history_maintenance.py` |
| Nightly backups on the server | the newest 14 | `deploy/backup/skypane_backup.py` `DEFAULT_KEEP` |
| Backups pulled to the owner's computer | the 30 newest plus one per calendar month for twelve months | `deploy/backup/mac/skypane-backup-pull.sh` |
| History archives of removed or re-activated frames | no end date; disclosed as they are (they may hold diagnostic values) | `server/history_archive.py` |
| Web server access log | rolled over at 10 MiB, the newest 5 files kept | `deploy/Caddyfile` |
| Device server log | not set by this project; the host's log service decides | `stub-server/byos_server.py` prints to the service's output |
| An account after "Delete my account" (or a Console deletion) | erased at once: the account row, names, sessions, co-manager rows, the places the person created, the Auth0 sign-in identity, and the directory and history archives of every frame they own (the frame waits under Retired, empty); the audit log keeps a `user.delete` row with the address redacted everywhere; backups hold the old values until they roll off (the newest 14) | `server/account_deletion.py`, `companion/identity_delete.py` |

### Who sees what

- **The person who runs the service** sees every stored value in detail on the Fleet console
  (the Diagnostics block, administrators only) and can read the logs and backups. The Console
  views added on 2026-12-17 are administrators only too: the Diagnostic section's counts over a
  chosen period (check-ins received against expected, crashes, failed wakes, Wi-Fi failures,
  update results, redraws; `companion/frame_health.py`), the Fleet list's "Needs attention"
  group with one reason per frame (failed update, crash, failed wake, missed check-ins, low
  battery, fast battery drop; `companion/frame_attention.py`), the Feedback list and message
  pages, and two CSV downloads (see "Tester feedback").
- **Owners and co-managers** see the battery level, and one calm sentence on Home when a frame
  restarted unexpectedly, lost power, had trouble joining Wi-Fi or reported a screen fault in the
  last three days. No value, code, figure or step name reaches them, and a test fetching every
  signed-in page proves it (`companion/test_diag_no_leak.py`).
- **The person themselves** can change their e-mail address and password from Account (after
  typing their password again at Auth0) and delete their account and its data there in two taps;
  an administrator can do the same deletion from the Console, even for a person who owns frames.
- **Nobody else.** Nothing is passed on to another company or service. The Anthropic API receives
  only airline callsign prefixes (see its section above), never a frame, person or telemetry value.
- **The bearer-token exports** (`/api/export/battery-history` and the other exports) are off unless
  a token is set on the server and are read with that token only. The battery export carries the
  stored `device_health` readings with the frame identifier, the hardware type and a flag. It never
  carries a diagnostic value, a name, an owner, a token or a secret (`server/history_export.py`,
  `server/test_history_diag_compat.py`).

### Tester feedback

- **What is typed:** an owner or co-manager of a frame can send a free-text message from Home
  (at most 1000 characters, 5 per person per day, 200 for everyone per day), through
  `POST /devices/<id>/feedback`; `POST /devices/<id>/feedback/dismiss` records that the invitation
  was dismissed (`companion/tester_feedback.py`). Both need the session's anti-forgery token.
- **What the server attaches:** a snapshot of the frame built by the server from a fixed key list
  (`companion/feedback_snapshot.py` `KEYS`): battery percentage, time of the last check-in,
  software version (only when it parses as a release), crashes and failed wakes of the last 24
  hours, and whether the last update failed. It never attaches a Wi-Fi name, router identifier,
  internet or network address, location, place or any setting; a test seeds those values into the
  frame's files and checks none reaches the stored row.
- **Where it is stored:** the `feedback` table of `fleet.db` (schema 8), with the sender's user
  id, the frame id and name, the time and the status (unread, read, done); `feedback_prompts`
  holds the invitation dismissals (`server/feedback.py`).
- **Who reads it:** administrators only, in the Console (`/console/feedback` and one page per
  message; `companion/console/retours.py`). The sender's household sees only the thank-you. The
  message is escaped wherever it is shown and never put in a link, an address or a log line.
- **How long:** 365 days (shown to people as 12 months), then deleted by the nightly job; readers
  ignore older rows before that. Deleting an account deletes its feedback and dismissals at once
  (`server/fleet_db.py` `delete_user_guarded`). Backups keep the rows until they roll off.
- **CSV downloads:** `GET /console/export/feedback.csv` carries every kept message with the
  sender's first name, last name and e-mail address, the frame and its snapshot; `GET
  /fleet/export/health.csv` carries one row per frame per Paris day (counts, battery range, median
  signal strength), with no person. Both are administrators only, refuse any query string, are sent
  with `Cache-Control: no-store`, and write an audit row (`device.feedback_export`,
  `device.health_export`) before the first byte (`companion/console/csv_export.py`). A downloaded
  file leaves the server and is then the administrator's to keep safe.
- **On `/frame-data`:** the group "What is sent with your message" / "Ce qui est envoyé avec votre
  message" says what is attached, what is never attached, the 12 months and who reads it; a test
  ties its items to the snapshot keys and its months to `FEEDBACK_RETENTION_DAYS`.

### Telemetry fields left out by choice

Every stored telemetry column is read by a view, an export or the feedback snapshot, or is left
out on purpose. The table is `FIELD_USE` in `companion/frame_health.py`, and a test fails when a
stored column has no entry. The columns left out of the Console views and the health CSV, and why:

- `boot_reason`: the crash events and the reset reason already carry what it says.
- `wake_seq`, `prev_seq`: sequence counters; the check-in slots already show lost wakes.
- `diag_wifi_refused`, `diag_wifi_new`: they belong to the Wi-Fi setup result, not to the counts.

They are still stored and kept as described above, and the health CSV names them in its
`unreported_fields` column.

### Copies and logs

- **Backups** (`deploy/backup/skypane_backup.py`) carry both databases and the history archives, so
  the values live as long as the oldest backup that holds them.
- **Web server log.** `deploy/Caddyfile` filters `X-Diag` and `X-Wake-Stats` out of the device
  site's log. The filter has been in effect since the deploy of 2026-12-02; lines written before it
  (in the current file and the rolled files) still hold those two headers until those files roll
  off. Every other header the frame sends
  (battery voltage, version, restart reason, signal strength) and the connecting address are
  logged.
- **Device server log.** It prints one line per wake with the battery voltage, software version,
  restart reason, signal strength and update result (the ones the frame sent), and never the two
  health headers (tests assert it: `stub-server/test_diag_header.py`,
  `stub-server/test_wake_stats_header.py`).

### Where it is hosted

On one rented virtual server (OVH VPS-1, Ubuntu; `deploy/README.md` names the Gravelines and
Strasbourg datacenters as the choice, to be confirmed against the account). Sign-in is handled by
Auth0 (an EU tenant), which receives people's sign-in e-mail addresses and the first and last
name they enter in Account (copied so the Auth0 profile name stays current), and no telemetry. The code
sits in a private GitHub repository and holds no telemetry.

### Questions for the reviewer

These are questions, not answers.

- Is the frame's identifier, the connecting internet address, or the pattern of wake times personal
  data of the household that receives a frame, even though no name is attached?
- What is the owner's role toward relatives' households (a controller, a joint controller, or
  something the household exemption covers)?
- What is the legal basis (legitimate interest, consent, or another), and does the page
  `/frame-data` satisfy the duty to inform, or must the information also go on the label or in the
  setup flow?
- Are the retention periods proportionate, in particular the hourly summary that has no end date?
- Is removing a frame, which archives its history indefinitely, compatible with an erasure request?
- Is the web server's log (connecting address, other headers, 10 MiB and five files) acceptable as
  it is, and how long may the device server's log be kept?
- Is the hosting provider a processor needing a written agreement, and does anything leave the EU
  (the backup copy on the owner's computer, the sign-in tenant)?
- Is a record of processing activities or an impact assessment needed for this telemetry?
- How is a household's request (access, erasure, objection) received and answered, and by whom?
  (Erasure of an account is now self-service; access and objection still go by e-mail.)
- Is the English and French wording of the page and its "not legal advice" footer acceptable to
  publish as it is?
- Is it proportionate to attach a frame snapshot to a tester's message and keep both for 12 months,
  and to let administrators download the messages with the sender's e-mail address as a CSV file?

### Owner's answers (not legal advice)

These are the owner's own choices, recorded so a reviewer can challenge them. None has been
reviewed by a lawyer.

- The frame identifier, the connecting internet address and the wake times are treated as personal
  data of the household.
- The owner acts as the controller toward the households that receive a frame, and does not rely on
  the household exemption.
- The duty to inform is met by `/frame-data`, with a link from the setup flow and the frame's label.
- The legal basis is legitimate interest.
- The retention periods above are kept as they are, including the hourly summary with no end date.
- History archives of removed frames are kept as they are and disclosed as such. An erasure request
  is handled by deleting that frame's archive by hand.
- The two server logs are accepted as they are.
- The hosting provider and the sign-in provider are named as processors.
- A simple record of processing, without an impact assessment: this section is that record.
- A household sends its requests (access, erasure, objection) by e-mail to the owner, who answers.
  The address is shown at the foot of `/frame-data`, in English and French. A person can also delete
  their own account and its data from Account; `/frame-data` says how, and that backups follow
  within 14 days.
- A deleted person's frames go to Retired with their data wiped (decided 2026-12-16); an
  administrator decides what happens to the frame itself.
- The page wording, English and French, and its "not legal advice" footer are kept as they are.

### Before the first frame leaves home

- [x] The owner has read `/frame-data` in English and French and this section.
- [x] The reviewer's questions above are answered by the owner (see "Owner's answers"). A lawyer's
      review is still open.
- [x] Decided: the device server log and the web server log (with the connecting address) are
      acceptable as they are.
- [x] Decided: history archives of removed frames are kept as they are.
- [x] Decided: the hourly summary has no end date.
- [x] The page wording is confirmed and the footer sentence is kept.
- [x] The contact address for household requests is shown on `/frame-data`.
- [x] A person deletes their account and its data from Account, and an administrator from the
      Console (checked live on test accounts, 2026-12-17).
- [x] The setup flow and the frame's label link to `/frame-data`, which opens without an account.
- [x] The Caddy filter has been deployed (2026-12-02). `X-Wake-Stats` no longer appears in the
      lines written since; the `X-Diag` filter is the same rule and is proven once a frame sends
      that header.
- [x] The owner's CNIL/GDPR reading of the telemetry views and of tester feedback about other
      households (the period counts, the "Needs attention" group, the update events, the feedback
      snapshot, its 12-month retention and the CSV downloads with the sender's e-mail) is recorded
      here, with its outcome and date. It is the owner's decision; this document does not make it.
      **Recorded 2026-12-17 (owner):** the beta is a handful of frames placed with people the
      owner knows. Before handing a frame over, the owner gets each tester's written agreement
      (a message pointing to `/frame-data`), which is the basis for the telemetry and feedback.
      No lawyer's review. The owner chose not to act now on two points raised with this reading:
      server log retention (journald, rotated by size only, holds IP addresses) and the region of
      the Auth0 tenant.

The page this section backs is `/frame-data`, open to anyone, signed in or not.

---

## Status table

| Source | Used in shipped code | Terms status | Open action |
|---|---|---|---|
| adsb.fi | Yes — first of two default providers | Confirmed (direct fetch) | None — citation present in this document and `README.md` |
| adsb.lol | Yes — second of two default providers | Confirmed (direct fetch, CC0) | None — known-temporary (future feeder-contributed API key disclosed upstream), watched, not an open action |
| airplanes.live | Present in code, not queried by default | Resolved (2026-08-27 reply + same-day live 403) | None — demoted to explicit `--provider` opt-in only |
| adsbdb.com | Yes | Confirmed (no explicit terms published; used within reasonable bounds) | None |
| OurAirports | Yes, build-time only | Confirmed (public domain) | None |
| PRIM / Île-de-France Mobilités | No | Not applicable (unused in v1) | Revisit at v2 planning, when the deferred transit-information work is picked back up |
| AeroDataBox | No | Not applicable (unused) | None |
| VRS Standing Data | Yes, asked before adsbdb for routes | Confirmed (CC0, README read 2026-11-18) | None |
| OpenSky Network | No | Read 2026-11-17: operational REST API use needs a written licence | None — not used; reopen only with a written licence |
| OpenStreetMap tile server | Browser-side, Location and detection page only | Confirmed (usage policy fetched 2026-11-03) | Map plan implements Referer, attribution and no-prefetch behaviour |
| Nominatim | Browser-side, Location and detection page only | Confirmed (usage policy fetched 2026-11-03) | Map plan implements user-triggered, rate-limited search with Referer |
| Leaflet | Yes, vendored | Confirmed (BSD-2-Clause) | None |
| esptool-js | Yes, vendored | Confirmed (Apache-2.0) | None |
| qrcodegen | Yes, vendored | Confirmed (MIT) | None |
| Anthropic API | Yes, optional (key set on the server), administrator route only | Confirmed (docs fetched 2026-11-21; owner-held account) | None — only a prefix and up to 4 sample callsigns are sent |
| Frame telemetry (own data, not a third-party source) | Yes | Draft, read by the owner; no lawyer's review | Owner's reading recorded 2026-12-17 (testers' written agreement before hand-over); journald retention and Auth0 region left as they are |

The two OpenStreetMap rows name behaviour that the map page plan completes in
`companion/static/place-map.js`; nothing else is open. PRIM's "revisit at v2 planning" note is a
forward-looking reminder, not an outstanding item.

## Repository hosting and CI

- The repository is private, on the GitHub Free plan, owned by the
  owner's personal account.
- Continuous integration is meant to run on a self-hosted runner on the
  owner's Mac, inside an isolated Linux VM (`deploy/runner/README.md`).
  That runner is selected by the repository variable `CI_RUNS_ON`; while
  the variable is unset, and as the fallback, CI runs on GitHub-hosted
  runners.
- Charge status for self-hosted runners: GitHub lists self-hosted runner
  minutes as free today. It announced a per-minute charge, then postponed
  it with no new date (GitHub changelog, 2025-12-16; read again in
  November 2026). It is a watched risk: re-check the changelog before
  relying on the free runner.
- Firmware is signed on the owner's Mac with `scripts/fw_publish_signed.py`;
  the signing key is not held by GitHub.
- Production deploys are started by the owner by hand with the "Deploy to
  production" workflow; a merge never deploys.
