---
phase: 80-one-kind-of-frame
status: passed
verified: 2026-12-11
---

# Phase 80 verification

| Requirement | Evidence |
|-------------|----------|
| UNI-01 | The data move ran in production on 2026-12-09 (record `status: done`). On 2026-12-11 the owner read the server: `fleet.db` lists both frames with `devices/<id>` state paths and each `devices/<id>/` holds its own `history.db`, `device_config.json` and `poll_state.json`. |
| UNI-02 | #877; reassign tests for an ordinary and a migrated frame. |
| UNI-03 | The 80-03 pull requests; the uniform-behaviour tests that replaced the live-frame ones; a search of the code, documents and skill finds no live-frame special case beyond the two items kept on purpose in 80-03-SUMMARY.md. |

Checks run on every PR: ruff, mypy, function-size and comment-history guards, the 96% coverage floor. Known local-only failures (macOS reference renders, GNU tools) are the same on `main`.

Production: deploy of `dbc6d7e` on 2026-12-11 by the owner, who confirmed it.
Not re-checked here: the site and both frames' images after that deploy (the owner confirmed the deploy, not each page).
