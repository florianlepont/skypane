---
phase: 83-faster-frame-check-ins
plan: 02
status: complete
requirements: [CHK-01]
completed: 2026-12-16
---

# 83-02 Summary: visits and actions arm the window

## What was built

- `companion/fast_arming.py`: the list of arming requests. GET: Home,
  Display and its subpages, Detection, settings, frame settings, update
  settings. POST: settings, detection, display on/off, quiet hours (switch
  and window), LED, colour rules (add, delete), calendar connect and
  disconnect, update mode/accept/cancel, Wi-Fi change/cancel/ack. Nothing
  else (Flights, Airlines, account, co-managers, frame name and removal,
  Console Users/System/Editor) arms it.
- `companion/device_dispatch.py`: after the access gate has resolved the
  frame, an arming request calls `fast_checkins.arm()` on that frame's
  directory; a failed write never fails the page. A request with
  `X-Requested-With: freshness` never arms.
- Admin Console frame pages go through the same `/devices/<id>/...` routes,
  so an administrator arms like the owner and co-managers (D-11).

## Tests

- New `companion/test_fast_arming.py`: each arming page for owner,
  co-manager and administrator; Flights and Airlines never arm; the
  automatic refresh never arms; a prefetch arms; a stranger's refused
  requests never arm; a display toggle arms; adding a co-manager does not.
- `companion/test_device_helpers.py` snapshots ignore `fast_checkins.json`
  (the "a page read changes no data file" and "a refused post writes
  nothing" tests stay meaningful: the arming holds no setting or data).

## Deviations

- A path list in `companion/fast_arming.py` instead of a new `Route` field:
  same effect, no change to the route table's 200+ entries.
- A prefetch (prefetch.js, hover or touch start) arms the window, because
  the tap that follows is answered from the browser's 10 s cache and never
  reaches the server.
- A POST refused by validation still arms (it is someone acting on the
  frame); only the access gate's refusals never arm.
- The Console's global Versions page is not frame-scoped, so it does not
  arm; per-frame version actions are the update-settings routes, which do.
