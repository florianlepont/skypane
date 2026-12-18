---
phase: 77-getting-started-wizard-and-gift-frames
status: passed
verified: 2026-12-18T09:30:00Z
score: 5/5 success criteria hold; bench runs by the owner on the EE04 and the wall frame, 16-17 Dec, fw-v1.2.9 to fw-v1.2.14
behavior_unverified: 0
gaps: []
deferred:
  - "Rehearsal by a person other than the owner: replaced, by owner decision of 2026-12-17, by the owner's own end-to-end runs from a prepared frame; the first beta testers are the real rehearsal"
human_verification: []
---

# Phase 77: Getting-Started Wizard and Gift Frames Verification Report

**Phase Goal:** A relative who receives a frame gets from the box to the first plane on the wall without the owner's help, and the owner can prepare a frame as a gift before shipping it.
**Verified:** 2026-12-18 (owner bench 16-17 Dec, closure asked by the owner on 18 Dec)
**Status:** passed. Bench on production main 7506efb with fw-v1.2.14 on the EE04; production b93639a (18 Dec) adds the e-mailed code on the address step.

## Plans

| Plan | Status | Delivered in |
|------|--------|--------------|
| 77-01 claim token, names on accounts | complete | PR 1082, 1084 |
| 77-02 welcome entry | complete | PR 1085 |
| 77-03 email check, sign-in, claim | complete | PR 1088 |
| 77-04 wizard shell, panel screens | complete | PR 1090, 1091 |
| 77-05 place, look, first image | complete | PR 1093, 1094 |
| 77-06 fast first contact | complete | PR 1096 |
| 77-07 firmware welcome screen and frame pages | complete | PR 1097, 1098, then the bench fixes below |
| 77-08 rehearsal and verification | complete | this report |

Changes found on the bench and shipped: PR 1128, 1130 (fw-v1.2.10: page buffer, background), PR 1143 (fw-v1.2.11), PR 1146 (sign-in hop after a form POST), PR 1147 (an administrator who owns the frame sees its wizard), PR 1149, 1151 (password chosen in the wizard, Auth0 ticket), PR 1152 (fw-v1.2.12: second QR code opened in Safari, no captive-window sharing), PR 1155, 1156, 1157 (short link fits, joined page closes by itself, black panel field, framed casing), PR 1158 (fw-v1.2.13: frame name step, nine steps), PR 1161 (fw-v1.2.14: waiting spinner on the joined page, new frames wake every 5 minutes). From the Phase 85 audit: PR 1165 (an address that has never signed in confirms a six-digit code sent by e-mail before the first-password link is offered).

## Success criteria

1. **Resumable steps, no pairing code.** Holds. Steps come from `wizard.json` and the frame's state (`companion/wizard/steps.py`, `companion/test_wizard_flow.py`). Owner bench 17 Dec on fw-v1.2.14: closing Safari at step 7 and scanning the "Page fermée ?" code on the POURSUIVEZ screen reopened the wizard at the step left.
2. **Prepared frame, welcome code, first invited sign-in owns it.** Holds. Claim token kept on the frame, only its SHA-256 on the server (`server/test_wizard_state.py`, `companion/test_welcome.py`); claimed or unknown codes show "Ce lien ne marche plus"; an address with no invitation is refused (owner bench 17 Dec). Main flow run end to end by the owner on 17 Dec: welcome screen, Wi-Fi list and password (wrong password refused then retried), scan code, e-mail, password, name, frame name, place, look, colour, first image.
3. **English and French, phone width, role.** Holds. All wizard strings in `companion/i18n_fr/`; pages tested at phone width in the browser suite; ordinary owners and co-managers meet no administrator concept, and an administrator who owns the frame gets the same wizard (PR 1147).
4. **Rehearsal.** Holds as an owner run (see deferred): a frame prepared from the Console with no network, the owner using only a phone and the wizard, got the frame onto Wi-Fi and saw its first image. Change Wi-Fi on an installed frame and the 13" screens also checked by the owner on 17 Dec.
5. **Pointer to /frame-data.** Holds. The e-mail step links to `/frame-data` (`companion/pages/welcome_email_page.py`); the page is public since PR 1122, so the link works before sign-in.

## Security

The Phase 85 audit reviewed the wizard. Its finding on the address step was fixed in PR 1165 (e-mailed code before the first-password link; Auth0 Passwordless set up by the owner). Other wizard findings are tracked in the Phase 85 register.

## Not in this phase

Photo-mode steps (v1.4). The step registry accepts them as new entries.
