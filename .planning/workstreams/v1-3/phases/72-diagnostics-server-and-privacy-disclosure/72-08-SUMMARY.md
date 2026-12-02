---
phase: 72-diagnostics-server-and-privacy-disclosure
plan: 08
requirements-completed: [DIAG-04]
commits: 1
---

# Plan 72-08 summary: Caddy access-log filter

The device site block's durable access log in `deploy/Caddyfile` now wraps json in Caddy's `filter` encoder and deletes `request>headers>X-Diag` and `request>headers>X-Wake-Stats`. The file output, size roll-over and keep count are unchanged, and the connecting address is still logged.

`deploy/tests/test_caddyfile.py` was updated: the device-block log test asserts the filter, both deletions and the unchanged file output and roll settings (the former test asserted a plain json format, which this change replaces on purpose).

Only the rendered Caddyfile text is tested. `caddy` is not installed on the test host, so the real syntax check is `caddy validate` inside `deploy/activate.sh` on the server, which rolls back on failure. The filter ships with the post-gate deploy, never before.

Done by the orchestrator directly (one small file pair), without a separate executor.
