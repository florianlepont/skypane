---
phase: 77-getting-started-wizard-and-gift-frames
plan: 02
tags: [welcome-link, companion]
key-files:
  - companion/welcome.py
  - companion/pages/welcome_page.py
  - deploy/Caddyfile
status: complete
pull_request: 1085
commits: 7717476
completed: 2026-12-15
---

# 77-02 Summary: the welcome link

Landed in PR #1085 (7717476), 15 Dec 2026.

- `GET /welcome?t=<token>`: the token is a query parameter, not a path segment, because Caddy's log filter deletes `t`. A valid unclaimed token goes into the short-lived HttpOnly `sp_welcome` cookie and redirects to the email page.
- Unknown, malformed and already claimed tokens get one neutral page, "Ce lien ne marche plus" (approved 15 Dec 14:55), with the same timing; lookups are throttled like the pairing code.
- Route public in the route table, access matrix rows added.
