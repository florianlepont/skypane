# 79-13 — Console page "Associer le cadre" (plan note)

Status: built in this change. Not merged by the author; the owner merges.

## Goal

An administrator pairs a pending frame from a Console page of its own instead
of the old "Add a frame" code flow. The owner is any active user, defaulting to
the administrator ("Moi (<email>)"). No pairing code is asked. The action is
audited.

## Owner decisions applied

- Any active user may be chosen as the frame owner; default is the signed-in
  administrator.
- No pairing code on this page.
- The action is audited (verified, see below).

## Behaviour

- `GET /fleet/pair/<pending-id>` (admin-only) renders the page; the existing
  `POST /fleet/pair/<pending-id>` (field `owner_user_id`, CSRF) handles the
  submit. Both rows are in the access matrix and route table.
- Content: page title "Pair the frame" / "Associer le cadre"; a read-only row
  "Hardware type" / "Type de matériel"; an Owner select (active users, the
  signed-in administrator first as "Me (<email>)" / "Moi (<email>)");
  helper "The frame will belong to this person. The action is recorded in the
  log."; buttons Cancel / Annuler (to `/fleet`) and Pair / Associer.
- A malformed id, an unknown id, a retired frame and a live frame's id get the
  shared 404 page; a plain user is refused by the admin-only gate.
- The pending frame's card on the frames list links here (only the link target
  of `other_page_html` changes).
- Audit: `fleet_ops.claim_pending` writes the `pairing.claim` row in the same
  transaction as the claim, with `via: console`; the existing POST test and the
  new submit test assert the row.

## Scope and styling

- Console only (`.dashboard-shell--console`, from 960px, `--console-*` tokens).
  Shared `.btn` buttons (30px, 12px inline padding) and the shared group/row
  markup; three small rules for the form width, the select width and the
  actions row, all inside the Console media query. Personal and phone layouts
  are untouched.
- Touch devices keep the 44px hit areas of the shared controls.
- Not touched: the 4-step bar of the pending card and the Console button,
  dialog and sidebar sizing (owned by the Console feedback round 2 change).

## Old Add a frame page

Owner decision: an administrator opening `/pair-frame` should be sent to
`/fleet`. Not in this change: about forty browser tests drive the old page as
an administrator (owner picker, 44px checks, the pairing flows), so the
redirect and their migration are a follow-up of their own. Until then the page
is unchanged for everyone.

## Tests first

`companion/test_console_pair_page.py`: content and form, owner default and
active-only list, French, not-found cases, access gate, card link, submit with
audit row. Updated: the pending card link assertion; access matrix GET row;
render baseline (unauthenticated GET row).

## Open points for the owner

- English title is "Pair the frame"; button "Pair". Change if another wording
  is preferred.
- The old "Add a frame" page (`/pair-frame`) stays as it is for personal use.
