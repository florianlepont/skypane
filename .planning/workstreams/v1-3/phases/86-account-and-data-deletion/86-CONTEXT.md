# Phase 86: Account and Data Deletion - Context

**Gathered:** 2026-12-16
**Status:** decisions settled by the owner in the project thread on 2026-12-16 between 19:07 and 19:15 Paris (mockups approved, then "treat it as a real GSD phase")

<domain>
## Phase Boundary

Before the beta, a person can delete their SkyPane account and the personal
data attached to it, from the personal app, without writing to anyone; and
the administrator can do the same for any account from the Console, even when
the person owns a frame. Found by the data-compliance check of 2026-12-16:
until now the only path was a contact address at the bottom of `/frame-data`,
and the Console refused to delete a person who owns a frame.

Not in this phase: journald and Caddy log retention (log lines keep IP
addresses and battery figures; a separate retention fix), the hourly battery
summaries with no end date, a data export ("download my data"), a lawyer's
reading of the whole record (the owner's own action, `COMPLIANCE.md`).
</domain>

<decisions>
## Implementation Decisions (owner, 2026-12-16)

### Personal app (mockups approved 19:07: "la maquette me convient parfaitement")

- **D-01 Entry.** A row "Supprimer mon compte" / "Delete my account" in red
  with a chevron, the last card of the Account page (below Sign out on a
  phone, below About on a desktop, where Sign out lives in the sidebar).
- **D-02 Confirmation.** A sheet on a phone, a dialog on a desktop, in the
  personal-app style: a red trash icon in a tinted circle, the title
  "Supprimer votre compte ?", three short bulleted lines (the account, name
  and e-mail; each owned frame by name "redevient un cadre libre : ses vols
  et réglages sont effacés"; saved places), the muted line "C'est
  définitif.", then Annuler and a red Supprimer. No typing to confirm.
- **D-03 Done page.** After the deletion the person is signed out and lands
  on a login-style card: logo, title "Compte supprimé", "Vos données sont
  effacées. Merci d'avoir essayé SkyPane.", and the muted line "Les
  sauvegardes du serveur s'effacent d'elles-mêmes sous 14 jours." No button.
- **D-04 Who sees the row.** Everyone with an account except the last active
  administrator (the server refuses that deletion anyway). A co-manager's
  confirmation lists the frames they leave instead of frames that are wiped.

### What happens to the data

- **D-05 Owned frames go to Retired, emptied** (decision card, 19:08: "Retiré,
  données effacées"). Each frame the person owns is retired exactly as
  "Dissocier" does (it shows the retired screen, keeps its MAC, secret and
  token, and the administrator reactivates it later), but its directory is
  wiped at once (configuration, history and diagnostics, wizard state,
  images) instead of being kept until reactivation, and no history archive is
  written. The frame's earlier history archives go too.
- **D-06 Everything personal goes:** the user row (e-mail, first and last
  name, sign-in identity), sessions, co-manager rows, places the person
  created, and the Auth0 user (best effort; a failure is audited and does not
  block the local deletion).
- **D-07 The audit log keeps a trace without the address**: one
  `user.delete` row, and every earlier row that names the person by e-mail
  (as actor label or inside its detail) has the address replaced by a fixed
  "deleted user #<id>" label. The log stays append-only for everything else.
- **D-08 Backups** age out on their own (14 nights); the done page and
  `/frame-data` say so. No backup is rewritten.

### Console (mockups v2 approved 19:15: "je valide les maquettes, c'est parfait")

- **D-09** The Users ⋮ menu keeps "Supprimer l'utilisateur". Its
  confirmation takes the Console's table form, like "Dissocier": title
  "Supprimer cet utilisateur ?", the address as subtitle, the close cross,
  the bordered effects box with ⚠ rows (account, name and e-mail erased and
  no more sign-in; each owned frame by name "passe dans les retirés : ses
  réglages et son historique sont effacés"; saved places erased) and one ✓
  row ("Le journal d'audit garde la trace de la suppression, sans son
  adresse."), then Supprimer l'utilisateur (danger, outlined) and Annuler.
- **D-10** The refusal "still owns the frame" disappears: the Console runs
  the same deletion as the personal app. The success toast says the frame
  is in Retired, emptied. The frame appears under "Retirés" in the Fleet.

### Privacy text

- **D-11** The contact line at the bottom of `/frame-data` (public since PR
  1122) is replaced by how to delete: "Compte › Supprimer mon compte", with
  what is erased and the 14-day backup delay; `COMPLIANCE.md` "Retention" and
  "Who sees what" say the same.

### Password and e-mail change (owner, 2026-12-16 evening)

- **D-12** The phase also covers changing one's password and e-mail address
  ("Account and Data"); the owner chose to keep them in Phase 86.
- **D-13** Account › Identity gets two rows: "E-mail ›" (the address as
  value) and "Mot de passe · Changer ›". Each opens a compact sheet (approved
  text): "Changer le mot de passe" / "On vous redemande votre mot de passe
  actuel, puis vous choisissez le nouveau." / Annuler, Continuer; "Changer
  d’adresse mail" / field "Nouvelle adresse" / "Vous confirmerez votre mot de
  passe, puis vous vous connecterez avec cette adresse." / Annuler,
  Continuer.
- **D-14** Both continue through a fresh Auth0 sign-in (`prompt=login`, the
  current address prefilled) bound to the same person; only then is the
  change made. Password: Auth0's own change-password page (Management API
  password-change ticket, already granted `create:user_tickets`), then back
  to Account with "Mot de passe modifié". Address: Auth0 user e-mail updated
  with a verification mail to the new address (`update:users`), the local
  address updated in the same step, back to Account with "Adresse modifiée ·
  Confirmez-la avec le lien envoyé à <adresse>."
- **D-15** The old address cannot be warned: SkyPane sends no mail of its own
  and Auth0 has no "address changed" template (told to the owner).
- **D-16** Auth0 tenant settings to check with the owner before the beta: the
  name shown on the sign-in page (today "Etats Sauvages") and an external
  e-mail provider (the built-in one is for tests: 10 mails a minute).

### Claude's discretion

Module boundaries, the schema step for the audit redaction, test layout,
exact English strings (the French ones above are the approved text).
</decisions>

<canonical_refs>
## Mockups (project files, approved)

- Personal app: `suppression-compte/maquettes-v1/` (planche-telephone-*,
  planche-ordinateur-*, 1-compte, 2-confirmer, 3-supprime, light and dark).
- Console: `suppression-compte/maquettes-console-v2/` (c1-menu, c2-confirmer
  table form, c3-apres toast, c4-flotte).
- Password and address: `compte-auth0/maquettes-v1/` (1-compte,
  2-mot-de-passe, 3-mot-de-passe-change, 4-adresse, 5-adresse-changee, phone
  and desktop, light and dark; approved 2026-12-16 21:16 Paris).
</canonical_refs>
