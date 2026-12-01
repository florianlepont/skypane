# Milestones

## v1.2 Fleet (Shipped: 2026-12-01)

**Phases completed:** 26 phases (48 to 70, with 67.1 and 68.1 inserted; 70.1 moved to v1.4), 375 plans.

**Delivered:** the one-frame system became a small invite-only fleet: several users, several devices, two hardware types, any location in France.

**Key accomplishments:**

- A fleet database with roles, devices and hardware profiles, migrated under the live frame without a visible change (schema 5 at close).
- Per-hardware OTA registry with signed images, version floors and per-type offers, and a common versioned image container.
- A fleet poll cycle: one ADS-B request per zone under a persisted request budget, with airport/runway and position/radius detection modes.
- Auth0 sign-in with local roles, a default-deny route table with a route x role x owner matrix, frame pairing, an admin console, a reduced user view and device co-management.
- A second hardware type (7.3 inch frame) validated on the bench and put into production, with a printed rear enclosure.
- A redesigned plane screen (giant lettering), a reworked companion UX and a documented design system, in English and French.
- Platform hardening: a security audit, two project-wide cleanup audits, a fast CI (about 9 minutes against 27) and the comment-history debt cleared.

**Known deferred items at close:**

- Battery curves stay provisional for both batteries (SEED-019, v1.3).
- Contact with the ADS-B data sources about multi-zone use is drafted and deferred until the fleet has more than 10 registered users (HWR-02 accepted as is).
- Private repository switch moved to v1.4 (SEED-023).
- v1.1 (Phase 47.1 at 7 of 9 plans, 47.2 unplanned) is still open; v1.2 was tagged before v1.1 by owner decision.

Audit: `milestones/v1.2-MILESTONE-AUDIT.md` (status tech_debt, no blocker).

---
