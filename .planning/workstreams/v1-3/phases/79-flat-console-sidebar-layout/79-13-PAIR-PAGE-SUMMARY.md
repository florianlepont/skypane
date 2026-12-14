---
phase: 79-flat-console-sidebar-layout
plan: 13
status: complete
completed: 2026-12-14
---

# 79-13 Console page Associer le cadre: summary

Delivered in #885: an administrator pairs a pending frame from a Console page of its own (`GET /fleet/pair/<pending-id>`, existing POST with `owner_user_id`), the owner defaults to the signed-in administrator, no pairing code is asked, and the action is audited. Both routes are in the access matrix and route table.
