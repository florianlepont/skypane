---
phase: 86-account-and-data-deletion
plan: 04
status: complete
requirements: [DEL-01, DEL-04]
---

# 86-04 Summary: Delete my account in the personal app

- Account page: a red "Delete my account" row with a chevron as the last card (after Sign out), opening `dlg-account-delete`: a sheet on a phone and a compact dialog on a desktop with a red trash icon (new `danger_icon` option of `ui_modal.dialog_html`), one line per thing that goes (the account; each owned frame by name, "becomes a free frame: its flights and settings are erased"; each co-managed frame "You no longer manage ..."; the places when there are any), "This cannot be undone.", Cancel and a red Delete. Text as approved in the mockups (`companion/pages/account_delete_page.py`, French in `companion/i18n_fr/account_delete.py`).
- The only active administrator is not offered the row (and the server refuses them anyway with the `account_delete_failed` toast).
- `companion/account_delete.py`: POST `/account/delete` (signed in, CSRF) runs `account_deletion.delete_account(..., VIA_SELF)` for the session's user, then `auth0_management.delete_user`; an Auth0 failure is audited as `user.identity_delete` failed under the redacted label, with the reason only. Then the session cookie is cleared and the browser goes (303) to the public GET `/account/deleted`: the sign-in card with "Account deleted", one line and the 14-day backup line.
- Tests: `companion/test_account_delete.py` (11), `companion/browser/test_browser_account_delete.py` (phone, 360 px, desktop; Cancel), route table, access matrix, CSRF list, render baseline and parity fixture updated.
- Captures of the real pages (phone and desktop, light and dark): project files `suppression-compte/captures-86-04/`.
