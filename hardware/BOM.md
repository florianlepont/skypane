# SkyPane — Initial Bench Bill of Materials

This BOM covers only what the initial bench setup needs: no enclosure, no solar, no RTL-SDR.

## Required Now

| Item | SKU / Model | Vendor | URL | Unit price (excl. VAT) | Qty | Subtotal |
|---|---|---|---|---|---|---|
| XIAO ePaper DIY Kit EE02 — **bundle** (driver board + panel, both ordered together) | Bundle SKU `E26010501` (board `E-6639`, panel `E-6569`) | Seeed Studio (official, EU store) | https://www.seeedstudio.com/XIAO-ePaper-DIY-Kit-EE02-for-13-3-Spectratm-6-E-Ink.html | €142.98 (board €12.99 + panel €129.99, EUR store, price-lookup date 2026-08-04) | 1 | €142.98 |
| — alternative pricing reference (USD store, same page, same date) | same | same | same | $163.90 (board $14.90 + panel $149.00) | — | for cross-check only |
| LiPo battery pack, 3.7V, JST-PH 2.0mm 2-pin, protected | "Batterie 3000mAh Li-Po" | Kubii (French EU distributor) | https://www.kubii.com/fr/alimentations-protections/4913-batterie-3000mah-li-po-3272496324541.html | €7.13 HT (€8.55 TTC incl. 20% French VAT), looked up 2026-08-04 | 1 | €7.13 (excl. VAT) |
| USB-C data cable (USB 3, carries data — not power-only) | "Cable USB 3 Type-C vers USB-A" | Kubii (French EU distributor) | https://www.kubii.com/fr/hub-cables-adaptateurs/4093-cable-usb-3-type-c-vers-usb-a-3272496315709.html | €5.79 HT (€6.95 TTC incl. 20% French VAT), looked up 2026-08-04 | 1 | €5.79 (excl. VAT) |

**Which path is being ordered:** the EE02 **bundle** (board + panel bought together as one bundle SKU on the same product page), not the two sub-items bought separately — there is no separate/cheaper path on Seeed's site; the "bundle" *is* the sum of the two selectable components (board `E-6639` @ €12.99 + panel `E-6569` @ €129.99), confirmed directly in the page's bundle pricing config at execution time. This exact kit is locked; no substitution.

**Live-lookup notes (2026-08-04, direct fetch of the Seeed product page, not recalled from CLAUDE.md):**
- CLAUDE.md's indicative USD figures ($14.90 board / $149 panel / $163.90 total) are confirmed still current as of this lookup — no drift found.
- **Stock/lead-time flag:** at lookup time the driver board shows 82 units in the China warehouse (in stock now). The 13.3" panel shows **0 units in stock** in the China, US, and Germany warehouses, with an incoming batch of 287 units arriving 2026-08-10 and a further 50 arriving 2026-09-01. This means the panel side of the order is expected to ship on backorder against that incoming batch — directly relevant to the pre-order lead-time assumption (lead time reported anywhere from 5–10 business days to 4–6 weeks). **Confirm the live ship date at checkout** — do not assume same-day dispatch.

## Battery Connector Verification

**(a) Connector pitch on the XIAO ESP32-S3 Plus / EE02 driver board:** 2-pin **JST 2.0mm** connector.
Source: Seeed's own EE02 getting-started wiki — "JST Connector: 2 pins JST 2.0mm connector to connect battery." — https://wiki.seeedstudio.com/getting_started_with_ee02/ (fetched 2026-08-04)

**(b) Pin order / polarity on the board's connector:** the **negative** terminal is the pin closest to the USB-C port; the **positive** terminal is the pin farthest from the USB-C port.
Source: Seeed's XIAO ESP32-S3 series getting-started wiki, "Battery Usage" section (covers XIAO ESP32-S3 / Sense / **Plus** together) — "When soldering the battery, please be careful to distinguish between the positive and negative terminals. The negative terminal of the power supply should be the side closest to the USB port, and the positive terminal of the power supply is the side away from the USB port." — https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/ (fetched 2026-08-04)

**(c) Polarity of the pack being ordered:** the Kubii "Batterie 3000mAh Li-Po" listing explicitly states its connector is **JST-PH 2.0mm, 2-pin, female**, with the standard **red wire = positive / black wire = negative** convention.
Source: https://www.kubii.com/fr/alimentations-protections/4913-batterie-3000mah-li-po-3272496324541.html (fetched 2026-08-04)

**Pitch match confirmed:** board = JST 2.0mm, pack = JST-PH 2.0mm — same 2.0mm pitch family, not a mismatched "1.25mm vs 2.0mm both sold as JST" trap. (For contrast: gotronic.fr's LiPo battery range, checked during this same lookup, uses **JST-SYP 2.54mm** — a different, incompatible pitch — and was rejected for that reason. This is exactly the kind of mismatch this section exists to catch.)

**A reversed-polarity pack destroys the board on first connection and is not recoverable.** The board's own polarity (negative-near-USB) and the pack's own polarity (red=+/black=-) are stated by two independent, official sources above, but the *physical* JST housing orientation still needs a visual check against the board's silkscreen at unboxing time before the first connection — red-wire-to-positive-pad is the pack manufacturer's convention, not a guarantee it's keyed identically to Seeed's housing. **If there is any doubt at unboxing, verify polarity with a multimeter before connecting the pack for the first time**, per this plan's own fallback instruction.

## Budget Ceiling Check

PROJECT.md's constraint: **Hardware ≤ €300 total (display + compute)**. By design, the battery pack and USB-C cable — while technically accessories, not "display + compute" — are counted **inside** the €300 ceiling below, to keep the number conservative.

| Line | Amount |
|---|---|
| EE02 kit (board + panel), excl. VAT | €142.98 |
| Battery pack, excl. VAT | €7.13 |
| USB-C cable, excl. VAT | €5.79 |
| **Subtotal, excl. VAT** | **€155.90** |
| Estimated EU VAT (France, 20%) — applied to the Seeed kit subtotal only; Kubii's battery and cable prices above are already VAT-inclusive (TTC) per the French storefront, so VAT is not added a second time on those two lines | €142.98 × 20% = €28.60 |
| Battery + cable, incl. VAT (as listed, TTC) | €8.55 + €6.95 = €15.50 |
| Estimated shipping and customs — Seeed kit (economy/DHL from HK/China warehouse, small parcel, ~1kg) | €15.00 (estimate — confirm live figure at checkout in Task 2) |
| Estimated shipping — Kubii (French domestic small-parcel) | €5.00 (estimate — confirm live figure at checkout in Task 2) |
| **Total** | **€142.98 + €28.60 + €15.50 + €15.00 + €5.00 = €207.08** |
| **Headroom vs EUR 300 ceiling** | **€300.00 − €207.08 = €92.92 headroom (positive — within budget)** |

The total clears the €300 display+compute ceiling with meaningful headroom (~€93), even counting the battery and cable inside the ceiling and using a conservative (excl.-VAT-then-add-20%) treatment of the Seeed kit price. Shipping/customs figures are estimates pending the live checkout total — if the actual checkout total differs materially from this estimate, note it in the `## Unblock Date` section rather than silently revising this table.

## Separate Budget Line — Conditional, Not Ordered Now

This hardware is ordered **only if** the aggregator-API validation comes back insufficient for near-ground reception at runway 3. Its cost is tracked on this separate line and **does not count against the €300 display+compute ceiling** above. **Nothing in this section is being purchased at this time.**

| Item | Indicative price | Notes |
|---|---|---|
| RTL-SDR Blog V4 dongle | ~€35 | Indicative only — not looked up live, since this hardware is conditional/deferred. Confirm live price if/when the fallback is actually triggered. |
| 1090 MHz ADS-B antenna | ~€20 | Indicative only, same caveat. |
| Raspberry Pi (if a permanent local receiver is later wanted, beyond just proving reception) | ~€70 | Only needed if the fallback becomes a permanent pipeline (readsb/dump1090 forwarding to the VPS), not for the initial reception test. |
| microSD card (for the Pi, if used) | ~€10 | Same conditional scope as the Pi line. |
| **Indicative subtotal (dongle + antenna only, reception test)** | **~€55** | This is the minimum spend if the fallback triggers but a permanent receiver is not yet warranted. |
| **Indicative subtotal (full permanent pipeline)** | **~€135** | Matches the pre-order estimate range (~€75-100) in order of magnitude; the higher figure here includes the Pi, which that estimate also implicitly assumes. |

## Deliberately Not In The Initial Bench Setup

- **Enclosure** — no confirmed public EE02 enclosure design exists yet (per the pre-build research); the panel sits bare on the bench for the initial validation.
- **Solar** — out of scope for v1 per PROJECT.md's constraints.
- **Wall power** — battery-only by constraint; wall power is never used, even on the bench, once battery testing starts.
- **USB inline power meter** — rejected in favor of the simpler time-to-depletion measurement method (no extra hardware/technical setup required).
- **reTerminal E1004** (all-in-one alternative, $279.90 / ~€258 per CLAUDE.md) — considered and rejected; listed here only as the priced-but-rejected comparison point, not as something to order.

## Enclosure for the 7.3 inch frame

Added with the 7.3 inch frame work. Prices come from the order history and the store pages the
owner showed on 2026-11-26 (screenshots, read by the assistant); an entry marked
"not reported" has no price here and none is estimated. Order numbers are not
recorded. Prices are the ones displayed, VAT included.

| Item | Detail | Qty | Price | Source |
|---|---|---|---|---|
| IKEA RÖDALM frame, 13 x 18 cm, black | with glass and mat; the mat is not cut | 1 | 4.99 EUR as listed on the IKEA France page on 2026-11-26; the amount paid is not shown; out of stock at the shop shown | owner's screenshot of the IKEA page |
| Printed parts: tray and shim in one part, lid, stand | Bambu Lab PLA, printed on the owner's workplace Bambu Lab X1 Carbon; brown for these prints, probably black later (owner, 2026-11-26); grams used not reported | 1 of each, from a 1 kg spool | 11 EUR per 1 kg spool (owner, 2026-11-26); the cost of the three parts is not computed | owner |
| LiPo battery pack 3000 mAh | Kubii "Batterie 3000mAh Li-Po", 8 x 50 x 60 mm | 1 | 10.88 EUR paid per pack, shipping and VAT included (Kubii invoice of 2026-11-24, see "Paid cost of one 7.3 inch frame" below); the price looked up on 2026-08-04 was 7.13 EUR excl. VAT (8.55 incl. VAT), before the November price of 8.25 EUR excl. VAT | owner's Kubii invoice |
| M2 self-tapping screws | VooGenzek, box of 800 (M2 x 4, 5, 6, 8, 10, 12, 16 and 20 mm, 100 of each), cross head, black; used for the board on the four standoffs | 8 screws from 1 box | 8.98 EUR for the box on the Amazon page the owner showed (was 9.98 EUR), displayed as 0.01 EUR per screw; the owner's order of 2026-11-19 (delivered 2026-11-20) totals 16.97 EUR together with the magnets, the price paid for the screws alone is not shown; 8 screws used: 4 of M2 x 4 mm and 4 of M2 x 6 mm (owner, 2026-11-26), about 0.08 EUR at the displayed unit price (arithmetic); what each length holds is not stated (the board is screwed on its four standoffs, reported on 2026-11-23) | owner's screenshots |
| Neodymium magnets 6 x 2 mm | box of 100; bought on 2026-11-19 in the same order as the screws; not used in the current design (kept as a fallback for the stand) | 1 box | included in the 16.97 EUR above | owner's screenshot |
| JST-PH 2.0 mm extension cables, 19.8 cm | 20 cables, 2 pins, male to female; ordered 2026-11-19 (delivered 2026-11-23); used in the frame (owner, 2026-11-26); what for is not stated | 1 lot | 15.99 EUR (order total) | owner's screenshot |
| Anti-slip pads | foot of the stand; the owner has some, format and price not reported, and did not use them (2026-11-26) | not used | not reported | owner |

No printer purchase is recorded.

## Paid cost of one 7.3 inch frame

Two orders of 2026-11-24 bought four of each part, one per frame. The amounts are the ones on the Seeed order page and the Kubii invoice that the owner showed on 2026-12-06; the other lines come from the table above. Order and invoice numbers and the delivery address are not recorded.

| Order | Lines | Total paid | Per frame (total / 4) |
|---|---|---|---|
| Seeed Studio, 4 x XIAO ePaper DIY Kit EE04 (board + 7.3 inch Spectra 6 panel), paid through PayPal | kits 4 x 47.44 = 189.76 EUR, shipping 24.15 EUR, PayPal fee 5.35 EUR | 219.26 EUR | 54.82 EUR (kit 47.44, shipping 6.04, fee 1.34) |
| Kubii, 4 x "Batterie 3000mAh Li-Po", Mondial Relay delivery | batteries 4 x 8.25 = 33.00 EUR excl. VAT, shipping 3.25 EUR excl. VAT, VAT 7.25 EUR | 43.50 EUR | 10.88 EUR |

The Seeed order page does not say whether its prices include VAT, and customs or import charges at delivery, if any were asked, are not recorded.

| Cost of one frame | EUR |
|---|---|
| Kit EE04, shipping and PayPal fee included | 54.82 |
| Battery pack, shipping and VAT included | 10.88 |
| IKEA RÖDALM frame (listed price; amount paid and shipping not recorded) | 4.99 |
| JST-PH extension cable (15.99 EUR for 20, divided by 20; shipping not recorded) | 0.80 |
| M2 screws (8 at the displayed unit price; shipping not recorded) | 0.08 |
| Printed parts, material only (slicer estimates: tray 0.79, lid 0.72, stand and shim 0.16) | 1.67 |
| **Total, about** | **73.24** |

Material-only printing: no electricity or machine wear is counted, and the printer is the owner's workplace machine. Without the printed parts the total is 71.57 EUR. Shipping of the IKEA, extension-cable and screw orders is not included, so the total is a floor. Three kits and three battery packs of these orders remain for further frames.

## Battery pack per hardware type

The nominal pack each real hardware type ships with. The values were stated by the owner on 2026-12-02; they are not measurements. A frame prepared from the admin console records its type's value at preparation, so a later edit of this table does not rewrite a frame already prepared. Measuring the real capacity belongs to battery validation.

| Hardware type key | Label | Nominal pack capacity | Status |
|---|---|---|---|
| `xiao-ee02-13in3-spectra6` | XIAO ePaper EE02 13.3in Spectra 6 | 10,000 mAh | owner-stated on 2026-12-02, not measured |
| `seeed-ee04-7in3-spectra6` | Seeed EE04 7.3in Spectra 6 (800x480) | 3,000 mAh | owner-stated on 2026-12-02, not measured |

## Order Tracking

| Item | Vendor | Order number | Ordered on | Estimated delivery | Arrived on |
|---|---|---|---|---|---|
| XIAO ePaper DIY Kit EE02 (board + panel bundle) | Seeed Studio | <seeed-order-ref> | 2026-08-05 | 2026-08-14 to 2026-08-26 (window, see note below) | Week of 2026-08-17 to 2026-08-23 (exact day not tracked) |
| LiPo battery pack (Kubii "Batterie 3000mAh Li-Po") | Kubii | <kubii-order-ref> | 2026-08-05 | 2026-08-08 | Week of 2026-08-17 to 2026-08-23 (exact day not tracked) |
| USB-C data cable (Kubii "Cable USB 3 Type-C vers USB-A") | Kubii | <kubii-order-ref> (same order as the battery pack — see note below) | 2026-08-05 | 2026-08-08 | Week of 2026-08-17 to 2026-08-23 (exact day not tracked) |

**Notes:**
- The Kubii order (<kubii-order-ref>) covers **both** the battery pack and the USB-C cable in a single checkout — total <order-payment-details-redacted>. The two rows above share the same order number and date because they are one order, not two.
- The Seeed order's checkout-stated shipping method was "Direct Group Shipping — Duty Included — (7-15 working days), Shipping From China Warehouse." Converting that working-day range from the 2026-08-05 order date gives an estimated calendar delivery window of **2026-08-14 to 2026-08-26** (recorded as a range, since the vendor quoted working days rather than a fixed date). The BOM's own live-lookup note above flagged the panel as 0-in-stock at lookup time with an incoming restock batch expected 2026-08-10 — this working-day estimate may already price in that restock, but that is not independently confirmed, so treat 2026-08-26 as the conservative end of the window for planning purposes.
- **Actual lead time vs. estimate:** both orders arrived within their estimated windows. The Seeed EE02 kit (estimated 2026-08-14 to 2026-08-26) arrived by the week of 2026-08-17 to 2026-08-23 — ahead of the conservative end of that window, so the 0-in-stock/restock flag noted at order time did not materialize into a delivery slip. The Kubii battery+cable order (estimated 2026-08-08) also arrived within the same week-of-2026-08-17 window as the developer recalls it — later than its own point estimate, though the developer did not track the two orders' arrival separately, so this is not confirmed as a genuine slip versus simply imprecise recollection. Full traceability, per `hardware/BRINGUP-LOG.md`.

This table has been filled in now that the orders are placed. `hardware/BRINGUP-LOG.md` records the full unboxing/assembly detail; this table carries only the arrival dates and lead-time comparison.

## Unblock Date

**Unblock date: 2026-08-26** — the later of the two estimated delivery dates (the EE02 kit's 2026-08-14 to 2026-08-26 window; the Kubii battery + cable order's 2026-08-08 is earlier and not the constraint). Physical hardware in hand is not guaranteed before the end of that window, so 2026-08-26 is the conservative planning date.

**Work gated by this date:**
- **First light** (hardware bring-up) — needs the physical EE02 board and panel to flash firmware and drive the display; cannot start before the kit arrives.
- **Backoff validation** (on real hardware) — needs the physical device running to validate the wake/poll/backoff loop against a live battery and network conditions; cannot start before both the kit and the battery pack arrive.

**Correction to the original assumption:** the original plan named three hardware-gated work items: device firmware, first light and backoff validation. That is no longer accurate for the device firmware (wake loop, log line contract, vendored network stack, EE02 board profile): it has already been completed and committed (see `.planning/phases/01-foundation-hardware-bring-up-ads-b-validation/01-05-SUMMARY.md`). The firmware only required a containerized ESP-IDF build (`espressif/idf:v5.3.1`) and host-side tests — it never depended on physical hardware arriving, so it is not gated by this Unblock Date. Only first light and backoff validation remain blocked on physical hardware.

If the actual Seeed checkout total or shipping estimate differs materially from what `## Budget Ceiling Check` assumed, that would be noted here — no material difference was reported by the developer for this order.
