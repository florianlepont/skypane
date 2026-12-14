---
phase: 79-flat-console-sidebar-layout
status: passed
verified: 2026-12-14
---

# Phase 79 verification

| Requirement | Evidence |
|-------------|----------|
| CON-01 | 79-01 (Console scope, tokens, type scale) and the guards in `test_console_stylesheet.py` and `test_browser_console_tokens.py`. |
| CON-02 | 79-02 (176px sidebar, 28px items, My frames, Account and Sign out) and the sidebar tests in `test_browser_console_*`. |
| CON-03 | 79-03 to 79-07 (frame page, lists, tables, System, release surfaces) and the polish pull requests that followed the owner's screenshot reviews, the last ones being the frame page Settings and Tools rows, the Versions page, the Change Wi-Fi row in Settings and the release policy promote card. |
| CON-04 | The 44px hit-area and contrast guards run on every pull request, in light and dark. |

The Console design system reference (`references/console.md`), the drift manifest's console section and the Console components page describe what is served. Phase 82 carries the phone layout; the personal pages and the phone layout were not changed by this phase.

Checks run on every PR: ruff, function-size and comment-history guards, the coverage floor, the render baseline. Known local-only failures (macOS reference renders, GNU tools) are the same on `main`.

Deferred on purpose: the flashing progress on the pending screen (needs Phase 74 flash progress).
