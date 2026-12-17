---
phase: 84
slug: beta-telemetry-and-tester-feedback
status: approved
shadcn_initialized: false
preset: none
created: 2026-12-17
---

# Phase 84 — UI Design Contract

> Visual and interaction contract. The companion and Console design system (`.claude/skills/sketch-findings-skypane`) is locked: this phase adds **no token, no colour, no radius and no type size**. Everything below reuses an existing class, helper or token. "(discretion)" marks a choice the owner did not make in 84-CONTEXT.md. Owner approval of mockups (D-17) comes before UI code.

Owner rules applied everywhere: French first (every string exists in EN and FR), minimal text, no emoji, one step per sheet, state = colour dot plus a word (never a pill in the Console), settings and filters = "name / value ›" row opening a NATIVE select on a phone, rare actions in the ⋮ menu with an icon on every item, empty blocks hidden.

---

## Design System

| Property | Value |
|----------|-------|
| Tool | none (hand-written CSS, stdlib Python renderers; no shadcn, no build step) |
| Preset | not applicable |
| Component library | none; helpers `ui/groups.py` (`row`, `group`, `section_label`), `ui/modal.py` (`dialog_html` variant `sheet` = `modal--roomy`, `result_dialog_html`), `ui/segmented.py` (`segmented_links_html`), `ui/components.py` (`toast_html`), `ui/filter.py`, `ui/console_only.py` (`row_icon_html`) |
| Icon library | SkyPane sprite (`ui/base.py`), 20px in pills, 16px in sidebar, 14px decorative row icon in the Console. Reuse: `icon-check` (done), `icon-undo` (reopen / mark unread), `icon-eye` (read), `icon-warning`, `icon-info`, `icon-more-vertical` (⋮), `icon-chevron-right`, `icon-chevron-left`, `icon-nav-history`, `icon-refresh`, `icon-radio`, `icon-device`. **Two sprite additions** (discretion, no existing symbol fits): `icon-message` (a plain speech bubble, Feedback pill, sidebar entry, menu) and `icon-download` (down arrow on a tray, the two CSV menu items). Both follow the sprite's 24px stroke style, `aria-hidden` when decorative. |
| Font | system sans (shared); mono only for identifiers, never in this phase |

Personal pages keep their glass look (radii 14/22/28, pill 32, blur). Console pages (Fleet list, frame page, Retours) use the flat Console look: radius ≤ 6px, no shadow, no blur, `--console-page`, zebra rows.

---

## Spacing Scale

Existing tokens only (`--space-xs..3xl`, plus the existing fine steps `--space-6` = 6px, `--space-10` = 10px, `--space-12` = 12px, `--space-14` = 14px, Console `--console-*`). This phase introduces no new spacing value. The new components use only the multiples of 4 below; the fine steps are inherited from the existing rows and menus and are not used by anything new.

| Token | Value | Usage in this phase |
|-------|-------|---------------------|
| xs | 4px | gap between a state dot and its word |
| sm | 8px | label to textarea, counter gap |
| md | 16px | pill internal padding, row padding |
| lg | 24px | phone sheet side padding (`modal--roomy`), sibling card gap |
| xl | 32px | phone sheet foot (`+ safe-bottom`) |
| 2xl / 3xl | 48 / 64px | not used |

Exceptions (all inherited, none new):
- Feedback sheet: `modal--roomy` exactly as built. Phone: 24px sides, 40px top, 20px gaps. Desktop: 28px padding, 20px gaps, 28px foot.
- Inherited from the existing design system (locked, not introduced by this phase): 18px under a Console heading (`--console-heading-gap`, defined in `style-console.css`, not a multiple of 4, kept as is) and the 6/10/12/14px fine steps.
- Console: row heights 36px desktop / 44px phone (52px for a frame-page row), sections 56px apart (`--console-section-gap`), the heading gap above, control 30px drawn with a 44px hit area under a coarse pointer, key column `--console-key-w` 11.5rem (8rem phone), list column `--console-list-w` 360px from 1200px.
- Feedback message text block: 12px vertical / 16px horizontal padding (`--space-12`, `--space-md`), the same padding as the existing Console info blocks (inherited).

---

## Typography

Personal pages (pill, invitation, sheet) use the shared scale; Console pages use the Console scale. **This phase introduces no new size and no new weight.**

Inherited from the existing design system (locked, not introduced by this phase): the Console page title 19px / 700, the Console sub-heading 13px / 700 uppercase, the 14px / 600 Console heading and unread emphasis, the 13px captions and the 16px / 400 body. Sizes in use: 13, 14, 15 (the existing phone settings-row name), 16, 19 (the sheet title no longer adds 17). Weights in use: 400, 600, 700, all existing.

| Role | Size | Weight | Line Height | Where |
|------|------|--------|-------------|-------|
| Personal body / field text | 16px | 400 | 1.5 | textarea, thank-you sentence, invitation title |
| Personal caption | 13px | 400, secondary ink (70%) | 1.4 | sheet helper line, character counter |
| Personal sheet title | 16px (same as the existing `modal--confirm` title) | 600 | 1.3 | "Donner mon avis" |
| Pill text | as existing `.home-pill__text` | existing | existing | pill label |
| Console page title | 19px | 700, -0.01em | 1.3 | "Retours", frame name on a feedback |
| Console heading / body / label | 14px | 600 / 400 | 1.4 | rows, section headings, menu items |
| Console caption | 13px | 400, secondary ink | 1.4 | meta line (state word, sender, time), reason line, counts detail |
| Console sub-heading | 13px | 700 uppercase 0.05em | 1.3 | section labels ("Message", "État du cadre à l’envoi", "Période") |
| Unread emphasis | 14px | 600 on the frame name of an unread row | — | list row only; read rows are 400 |

Numerals in counts use `font-variant-numeric: tabular-nums` (existing rule on figures) so a column of counts aligns.

---

## Color

No new colour. Roles are the shared and `--console-*` tokens; Light and Dark come from them, nothing to restyle per theme.

| Role | Value | Usage |
|------|-------|-------|
| Dominant (60%) | Personal: sky canvas `#F1F3F6` / `#161A24`; Console: `--console-page` `#FFFFFF` / `#161A24` | backgrounds |
| Secondary (30%) | glass groups (personal), `--console-tint` / `--console-zebra` (Console) | sheet fields, zebra rows, message block (`--console-zebra`), selected list row (`--console-tint`) |
| Accent (10%) | graphite `#1F2430` / ivory `#F2EFE9` | see list below |
| Destructive | not used in this phase (no deletion UI; feedback is removed by the nightly job or account deletion) | — |

Accent reserved for: the sheet's primary **Envoyer le message** button (black primary, `btn--primary`), the **Unread dot** (filled, `--color-accent`; one token, used identically in the Retours list rows, the detail header and the phone More-cell), the **phone More-cell unread dot** (same `--color-accent` dot, shown while unread > 0), and the invitation’s **Donner mon avis** action link. Nothing else.

State dots (always followed by a word; `--color-status-ok/warn/error`, `--color-switch-off`):

| Meaning | Dot | Word EN / FR |
|---------|-----|--------------|
| Feedback unread | filled `--color-accent` (the Unread dot) | Unread / Non lu |
| Feedback read | `.dot--hollow` (outlined) | Read / Lu |
| Feedback done | `--color-status-ok` green | Done / Traité |
| Frame in "À surveiller" | the frame's own status dot (`frame_status.status_dot_html`): amber for battery or missed contacts, red for crash, failed wake, failed update (discretion: red = the frame itself misbehaved, amber = it may just be empty or offline) | the reason line replaces the status word |

Secondary ink 70% and the 4.5:1 floor hold for every line (phone sweep test covers Console pages at 390px, both themes).

---

## Screens

### 1. Home: pill "Donner mon avis" and the 7-day invitation

**Focal point**: the flight card stays the dominant element; the Feedback pill is one capsule among the pills (secondary, same weight as the others) and the invitation toast is secondary, quiet info tone, no accent fill. Neither competes with the flight card.

**Pill** (`pages/home_pills.py`, new `feedback_pill_html`): a compact capsule (owner asked "plus petite" on the mockup), `home-pill home-pill--link home-pill--feedback`, 44px hit area, `icon-message` 20px left (a rounded speech bubble with three dots, 20px viewBox, stroke 1.6 like the sprite; owner chose it among three) and the short text "Avis" / "Feedback", **no chevron**; `aria-label` "Donner mon avis" / "Give feedback". It is a `ui_modal.trigger_html` that opens the feedback sheet (no navigation). Order in `home-pills__row`: Settings, Screen, Quiet hours, Place, **Feedback**, Battery (discretion: after Place, before Battery, so Battery keeps its end position). Accessible name = the aria-label. Shown to the owner and to co-managers (D-04); a frame with no check-in yet still shows it. On a phone the row wraps as it already does; the pill never shrinks below its text (no ellipsis).

**Invitation** (`pages/home_notice.py` style, new builder): a docked, dismissible information toast, `toast_html` (info tone, `role=""`, a script-free POST dismiss control in place of `dismiss_href`): info tone; its glyph is the feedback bubble (`icon-message`, 20px, ink) in a 40px round sky-tinted chip instead of the pale info "i" (owner's ask), one line title, one text action, one dismiss control.
- Title: "Un avis sur votre cadre ?" / "How is your frame doing?" (no detail line, no tip line).
- Action: link-style `toast_link_action_html`-like button "Donner mon avis" / "Give feedback": opens the same sheet (trigger, not navigation).
- Dismiss: a 44px cross button, accessible name "Ignorer" / "Dismiss". It POSTs (CSRF) to remember the dismissal for this person and frame (a GET link must not change state); works with scripts blocked. Sending feedback also ends it (D-03). It never returns once dismissed or sent.
- Appears when the frame's setup is 7 or more days old, the person has neither dismissed nor sent, and **no trouble notice** (`home_notice`) or diagnostic note (`home_diag_note`) is shown. Priority: trouble notice > diagnostic note > invitation. One toast at most on Home.
- Layout (owner flagged the first mockup's margins): one flex row, all centred vertically: the 40px chip, a text column (title 16px regular, the action link right under it, left edges aligned, 4px gap), the 44px close cross at the far right; padding 14px 8px 14px 16px; on desktop the card is as wide as the flight card, not the full content column. Spacing: the card sits right under the state block with the same 24px visible gap above it and below it, measured to the flight card's visible edge (the flight block's own 24px top padding must not add to it; owner flagged the extra gap).
- Position: where the notice sits, under the flight card and above the pills, `reveal` entrance as the notice, reduced-motion safe (no new motion).

### 2. Feedback sheet and thank-you (personal app, phone and desktop)

Built with `ui_modal.dialog_html(variant="sheet")` (= `modal modal--compact modal--top modal--roomy`), one step, one field:

- Head: a small hero illustration above a centred title (`modal__head--hero`): the sky patch of the password page (`.password-hero`) carrying the same rounded speech bubble with three dots, filled (inline SVG, ink on sky, no emoji). Title "Donner mon avis" / "Give feedback", centred; no close cross in the compact variants.
- Body, in order: one label "Votre message" / "Your message" (13px, `modal__field` gap 8px) over a `<textarea name="message" rows="5" maxlength="1000" required>` (discretion: 1000 characters, 5 visible rows on desktop, 4 on a 390px phone so the keyboard leaves the buttons visible; field is the personal-page text field: 14px radius, 16px text so iOS does not zoom). Placeholder: "Ce qui marche, ce qui ne marche pas, ce que vous aimeriez" / "What works, what doesn’t, what you would like". Focus goes to the textarea on open (a text field is wanted here, the keyboard is the point).
- Caption line (13px muted, one line): "L’état de votre cadre est joint." / "Your frame's state is attached." followed by a text link "Voir ce qui est joint" / "See what is attached" to `/frame-data`. Never lists SSID or location.
- Character counter: hidden until 900 characters, then "87 restants" / "87 left" at the right of the label row (13px muted); at 0 the text stays and the counter is `--color-status-error` text with the word, not colour alone. No script: the counter is absent and `maxlength` plus the server limit apply.
- Actions (`modal__actions`): primary **Envoyer le message** / **Send message** (black), then the dismiss link as secondary button **Fermer sans envoyer** / **Close without sending** (`secondary_dismiss=True`; `variant` actions row: stacked on a phone with the primary first, side by side on desktop with the dismiss button first, like the other sheets). With scripts the primary is `aria-disabled` while the text is empty; the server also refuses empty text. `scrim_close` is **off** (a typed message must not be lost by a stray tap); Escape and "Close without sending" close, and if text was typed they close without confirmation (cost is low, one-field sheet).
- No rating, no photo, no title field, no category, no e-mail field (D-01, D-02).

States:

| State | Contract |
|-------|----------|
| Empty submit | sheet re-renders open with the inline field error under the textarea (`field_error_html`, `aria-describedby`, `aria-invalid`): "Écrivez un message avant d’envoyer." |
| Too long | "Message trop long (1000 caractères au plus)." |
| Rate limited (discretion: 5 per person per day) | sheet stays open, text kept, one error line: "Trop de messages envoyés. Réessayez plus tard." Not a toast. |
| Server error | text kept, "Message non envoyé. Réessayez." |
| Sending | primary shows its busy state (existing `confirm-submit` double-submit guard), text read-only |
| **Thank-you** | the sheet is replaced by `result_dialog_html`: title "Merci" / "Thank you", one sentence "Votre message est envoyé." / "Your message is sent.", a single primary **Fermer la fenêtre** / **Close window**. Hero: the same sky-patch illustration as the sheet, the bubble now carrying a check mark with a small spark, centred head; no confetti, no emoji. `once=True` so a reload does not reopen it. The invitation and the pill stay (the pill may be used again, the invitation is gone). No list of past feedback, no status (D-05). |

Phone (390px): sheet from the bottom as the other `sheet` dialogs, 24px sides, 40px top, 20px gaps, foot `32px + safe-bottom`. Desktop: centred, 28px padding, max width of the existing sheet (no wider), 20px gaps. Focus ring 2px; the textarea, buttons and text link meet 44px hit area.

### 3. Console frame page: enriched Diagnostic section

Same section, same place (last support section, after Access/Tools/Identity), still administrator-only and left out when the frame reports nothing and has no check-in. It becomes two blocks inside the section, in this order: **period + counts**, then the existing "last report" rows (`diag_card.py`, unchanged: Last report, Last restart, Lowest free memory, Wi-Fi connection, Recent failed wakes, Screen). The battery is **not** repeated (stays on Battery page, D-08).

**Period choice** (approved mockup: no segmented strip): a quiet NATIVE `<select>` on the DIAGNOSTIC section heading line, at its right end, on phone AND desktop: the current value as text "7 derniers jours ⌄" / "Last 7 days ⌄" (13px, muted, no border, no fill), options "24 dernières heures", "7 derniers jours", "Depuis la livraison" (EN "Last 24 hours", "Last 7 days", "Since delivery"), `aria-label` "Période" / "Period". It is a GET `?period=` form on the frame page that submits on change (linkable, survives reload; default 7 days; the URL keeps the section anchor), with a visually-hidden "OK" button for no-script. Hit area 44px.
- A muted caption under the choice (13px, one line): "Depuis le 3 janv." / "Since 3 Jan" for since delivery; "Depuis la livraison · 90 derniers jours" when capped by retention (D-09). Nothing for 24 h and 7 days.

**Counts** (one flat run of Console key-value rows, `ui_groups.row` with `console_only.row_icon_html`, zebra every second row, no rule; name 14px full ink, value 14px right-aligned or after the key column, detail 13px muted). Six rows, always these, in this order:

| Row (FR / EN) | Value | Detail line | Icon |
|---------------|-------|-------------|------|
| Contacts reçus / Check-ins received | "412 sur 480" / "412 of 480" | "86 %" and, when quiet hours or display-off windows were excluded from the expectation, "hors heures calmes" / "outside quiet hours" | `icon-nav-history` |
| Plantages / Crashes | count (0 shown as "0") | "dernier : étape wifi" / "last: step wifi" only when ≥ 1 | `icon-warning` |
| Réveils échoués / Failed wakes | count | none | `icon-warning` |
| Échecs Wi-Fi / Wi-Fi failures | count | most frequent reason name when ≥ 1 ("beacon timeout"), a closed-vocabulary name from `diag_codes` | `icon-radio` |
| Mises à jour / Updates | "2 réussies · 1 échouée" / "2 succeeded · 1 failed"; "Aucune" / "None" at zero | version of the last failure when failed | `icon-nav-update` |
| Redessins / Redraws | count | none | `icon-device` |

Rules:
- Status is carried by the **row icon**: a non-zero Crashes, Failed wakes, Wi-Fi failures or failed-update count colours the row icon AND its value amber (`--color-status-warn`; red `--color-status-error` for Crashes and failed updates). No dot before the value. A zero count keeps the muted icon. Colour is never the only signal because the number is shown.
- Check-ins received below 80 % of expected: amber icon and value (discretion; the attention thresholds of D-11 are about consecutive misses, this is a display hint only and not a threshold the Fleet list uses).
- A value the frame never reported for the whole period reads "Non communiqué" / "Not reported" (muted), never 0.
- Before the first check-in (since delivery with no data): the counts block is replaced by one row "Pas encore de contact" / "No contact yet" (muted). With 24 h and 7 days and no data the same row.
- Numbers use the language's thousands separator (narrow no-break space in French). Counts update with the period without a flash: the page reloads, the select shows the chosen period.
- Phone: rows 52px, name over one muted line, value at the right; no table, no chart.

### 4. Fleet list: "À surveiller" group

In `fleet_frames_list.list_panel_html`, one new group **first**, before Live: `_group(_GROUP_ATTENTION, …, "attention")` → label "À surveiller · 2" / "Needs attention · 2" (same `label · count` pattern, sub-heading voice, `data-filter-day-group`). Hidden when empty. A frame in it is **not** repeated under "En service" (D-10); pending and retired frames are never in it. Zebra runs on across groups (the group's `first` offset shifts Live by the attention count).

Row: the same `fleet-frame-row` (status dot, name, value = last seen, chevron; whole row a link; 36px desktop). The caption slot (`.fleet-frame-state`) carries **one reason line** instead of the status word, in 13px muted. Desktop: name and reason on one line. Phone (< 960px): the reason sits on **its own line under the name** (row grows to 2 lines, never a wrap in the middle of the reason):

| Reason (priority order, first shown) | FR | EN |
|-----|----|----|
| Failed update | "Mise à jour échouée" | "Update failed" |
| Crash in 24 h | "1 plantage en 24 h" / "%d plantages en 24 h" | "1 crash in 24 h" / "%d crashes in 24 h" |
| Failed wake in 24 h | "1 réveil échoué en 24 h" / "%d réveils échoués en 24 h" | "1 failed wake in 24 h" / … |
| Missed check-ins | "3 contacts manqués" | "3 missed check-ins" |
| Battery below 20 % | "Batterie à 18 %" | "Battery at 18%" |
| Battery drop | "Batterie : −6 points par jour" | "Battery: −6 points a day" |

When a frame has several reasons the line shows the first by priority followed by " · +N" ("Mise à jour échouée · +1"); the frame page lists them all. Owner e-mail is not appended (the line is the reason, nothing else). `data-filter-text` includes the reason so search finds "batterie". The row opens the frame page; the Diagnostic section is not auto-scrolled to (the State section already says why). No count or dot on the Fleet sidebar entry beyond the existing severity dot. Thresholds are fixed in code, no UI to change them (D-11).

### 5. Console "Retours": sidebar entry, list, detail

**Sidebar entry** (`ui/nav.py`, new Console entry, discretion on position: after Users): `icon-message`, label "Retours" / "Feedback" (one simple name per page; fits 196px), route `/console/feedback`. With unread items it ends in the count: a plain numeral at the right edge of the item, 13px, `--color-text` at 70%, tabular, **no pill, no badge fill**; `aria-label` of the link gets ", 3 non lus" / ", 3 unread" (visually hidden text). Hidden at zero. Current item = tint + semibold as other items. Phone: the five bar cells are unchanged; "Retours" is a row of the **More** sheet (icon, name, count at the right, chevron) and the More cell shows the existing severity-dot position as the Unread dot (filled `--color-accent`, `aria-hidden`; the More cell’s accessible name gains ", 3 non lus" / ", 3 unread") while unread > 0 (discretion). Compact title bar on a phone: "Retours" has no back label; a feedback detail’s back label is "Retours".

**List page** (`/console/feedback`, title "Retours"): **focal point** = the first unread row: unread rows carry the Unread dot and a semibold sender name, read rows are regular, so the eye lands on what needs reading; the filter and ⋮ menu are secondary.
- Header: h1 "Retours", then the filter row, then a ⋮ row menu at the right (see 6).
- Filter by frame (D-12 only asks for this): ≥ 960px a `filter-chip` "Tous les cadres" / "All frames" that opens the shared Console filter menu listing frames (chip takes the frame's name once chosen, 30px, strong edge); < 960px one "Cadre / Tous ›" row on the zebra tint with the NATIVE select laid over it (`.filter-pick`, same as the Editor). Choice is a GET `?frame=<id>`; no-script works through a hidden submit. Shown only when feedback exists for 2 or more frames (empty or single-frame blocks hidden).
- Rows: `ui_groups.row` flat list under **day headings** (13px uppercase on a strong rule, as Activity), newest first, 2 lines, **no message preview** (approved mockup), 56px at least, every second row on `--console-zebra`, whole row a link, chevron at the right.
  - Line 1 (the row title, owner's ask): sender first and last name (e-mail when the account has no name), 14px, semibold if Unread else regular.
  - Line 2 (caption 13px muted): state dot + word, " · " frame name, " · " relative time ("il y a 2 h").
- States as colour dots + words: Unread = the Unread dot (filled `--color-accent`), "Non lu"; Read = hollow dot, "Lu"; Done = green dot, "Traité". Order is chronological, state does not reorder.
- Pager: the shared Console pager at 50 rows.
- Empty (no feedback at all): one muted caption line "Aucun retour pour l’instant." / "No feedback yet." No illustration, no button. Empty after a frame filter: "Aucun retour pour ce cadre." with a "Tous les cadres" text link.

**Detail** (`/console/feedback/<id>`): from 1200px the list stays as a 360px column and the detail fills the rest (as Fleet); from 960 to 1199px and on a phone the detail is a screen of its own with the `.console-back` link "Retours" / "Feedback". Opening it sets Unread to Read automatically on the server (D-13); no button for that. Sections, one hairline above each heading, 56px apart:

1. Header: h1 = sender first and last name (19px; e-mail when no name) with its state dot before it on a phone's compact bar; one caption line under it "dot Non lu · Kitchen · 17 déc. 2026, 14:32" (state, frame name, date); in the detail rows "Envoyé par" shows the name with the e-mail as a muted line under it. The sender line links nothing (no profile page).
2. **Message** (sub-heading): the full text, 14px, `white-space: pre-wrap`, `overflow-wrap: anywhere`, on a flat `--console-zebra` block, radius 6px, no border. Rendered escaped, never as markup; links are not made clickable (discretion, avoids phishing from a tester's text).
3. **État du cadre à l’envoi** / **Frame state when sent** (sub-heading): key-value rows with the standard key column, zebra: Cadre (frame name, a link with chevron to the frame's Console page), Envoyé par, Batterie ("42 %"), Dernier contact ("il y a 12 min", with the absolute time in the title), Version du logiciel, Problèmes récents ("Aucun" / "1 plantage, 2 réveils échoués sur 24 h"). Rows for a value that was not known at sending are hidden (empty blocks hidden), never "—". No SSID, BSSID, IP or place row exists in any language (DIAG-02).
4. **Action**: the one primary job is **Marquer comme traité** / **Mark as done**: a 30px secondary button with `icon-check` in the page header at the right (≥ 960px); on a phone a chevron-style row with a check icon at the end of the page (44px, name in full ink; the row's button laid over the row). POST + CSRF, redirects to the same detail with the state dot now green and word "Traité", plus a Console toast "Marqué comme traité" / "Marked as done" (flat, 6px radius). No confirmation dialog (reversible).
5. ⋮ row menu in the header (30px trigger, accessible name "Plus d’actions" / "More actions" on every ⋮ trigger of this phase (Retours list, detail, Fleet list header), flat panel, 30px items, **icon on every item**): "Marquer comme non lu" (`icon-undo`) while Read or Done; "Rouvrir le retour" / "Reopen feedback" (`icon-undo`) while Done, which returns it to Read; "Voir le cadre" / "Open the frame" (`icon-device`). There is no delete (retention and account deletion remove feedback).

Wrong or missing id → the standard Console 404; a feedback whose author account was deleted is simply gone.

### 6. CSV download controls

Two downloads, both admin-session GET links with `Content-Disposition: attachment`, modelled on `console/export.py` (allow-listed params, audit row written before the first byte; refusal 503 "Téléchargement indisponible" as plain text, like the battery download). No dialog, no format choice, no period choice (discretion: health = every retained day, ≤ 90 days; feedback = everything still kept ≤ 12 months, ignoring the list's frame filter).

| Download | Where | Control | File name (discretion) |
|----------|-------|---------|------------------------|
| Health per frame per day | Fleet list header | item in a new ⋮ row menu at the right of the header, next to "Prepare a frame": "Télécharger la santé (CSV)" / "Download health (CSV)", `icon-download` | `skypane-sante-AAAA-MM-JJ.csv` / `skypane-health-YYYY-MM-DD.csv` (one name per language is overkill: use the English names in both languages) |
| Feedback | Retours header | ⋮ menu item "Télécharger les retours (CSV)" / "Download feedback (CSV)", `icon-download` | `skypane-feedback-YYYY-MM-DD.csv` |

Phone: the same ⋮ menu (trigger 44px hit area). A phone has no extra row for them (rare actions stay in the menu; the Battery page's chevron-row download is a different, frame-level case). The menu item is a link, so a long download simply shows the browser's own progress; no spinner.

CSV content contract (discretion): UTF-8 with BOM-less header row, comma separator, `\r\n`, ISO dates, numbers unformatted (no thousands separator), column names in English in both languages, every text field neutralised against spreadsheet formulas (a leading `=`, `+`, `-`, `@` is prefixed with `'`).
- Health columns: `date, frame_id, frame_name, hardware_type, checkins_received, checkins_expected, battery_min_percent, battery_max_percent, battery_drop_points, crashes, failed_wakes, wifi_failures, updates_ok, updates_failed, redraws, quiet_minutes, display_off_minutes`; plus a trailing `unreported_fields` note column listing telemetry fields left out by choice (TEL-02).
- Feedback columns: `id, sent_at, frame_id, frame_name, sender_email, state, message, battery_percent, last_checkin_at, firmware_version, recent_problems`.

---

## Copywriting Contract

All strings are `i18n.msg` with a French entry in `companion/i18n_fr/`; none contains an emoji; French uses the typographic apostrophe (’) and a no-break space before `:`, `;`, `?`, `%`.

| Element | English | French |
|---------|---------|--------|
| Home pill | Feedback (aria-label Give feedback) | Avis (aria-label Donner mon avis) |
| Invitation title | How is your frame doing? | Un avis sur votre cadre ? |
| Invitation action | Give feedback | Donner mon avis |
| Invitation dismiss (aria) | Dismiss | Ignorer |
| Sheet title | Give feedback | Donner mon avis |
| Field label | Your message | Votre message |
| Placeholder | What works, what doesn’t, what you would like | Ce qui marche, ce qui ne marche pas, ce que vous aimeriez |
| Attached caption | Your frame's state is attached. | L’état de votre cadre est joint. |
| Attached link | See what is attached | Voir ce qui est joint |
| `/frame-data` heading | What is sent with your message | Ce qui est envoyé avec votre message |
| `/frame-data` paragraph | Your message goes to the SkyPane team with a short snapshot of your frame: battery level, last contact, software version and recent problems. Your Wi-Fi name, network details and location are never attached. Messages are kept for 12 months. Only SkyPane administrators can read them. | Votre message est transmis à l’équipe SkyPane avec un court état de votre cadre : niveau de batterie, dernier contact, version du logiciel et problèmes récents. Le nom de votre Wi-Fi, les détails du réseau et votre position ne sont jamais joints. Les messages sont conservés 12 mois. Seuls les administrateurs SkyPane peuvent les lire. |
| Counter | 87 left | 87 restants |
| Primary CTA (sheet) | Send message | Envoyer le message |
| Sheet dismiss | Close without sending | Fermer sans envoyer |
| Thank-you title / body / button | Thank you / Your message is sent. / Close window | Merci / Votre message est envoyé. / Fermer la fenêtre |
| Error: empty | Write a message before sending. | Écrivez un message avant d’envoyer. |
| Error: too long | Message too long (1000 characters at most). | Message trop long (1000 caractères au plus). |
| Error: rate limit | Too many messages sent. Try again later. | Trop de messages envoyés. Réessayez plus tard. |
| Error: server | Message not sent. Try again. | Message non envoyé. Réessayez. |
| Period label / choices | Period: 24 h, 7 days, Since delivery | Période : 24 h, 7 jours, Depuis la livraison |
| Period caption | Since 3 Jan / Since delivery · last 90 days | Depuis le 3 janv. / Depuis la livraison · 90 derniers jours |
| Count rows | Check-ins received, Crashes, Failed wakes, Wi-Fi failures, Updates, Redraws | Contacts reçus, Plantages, Réveils échoués, Échecs Wi-Fi, Mises à jour, Redessins |
| Check-ins value | 412 of 480 | 412 sur 480 |
| Updates value | 2 succeeded · 1 failed / None | 2 réussies · 1 échouée / Aucune |
| Excluded caption | outside quiet hours | hors heures calmes |
| Not reported | Not reported | Non communiqué |
| Counts empty state (heading = body, one line) | No contact yet | Pas encore de contact |
| Fleet group | Needs attention · 2 | À surveiller · 2 |
| Attention reasons | see Screen 4 table | see Screen 4 table |
| Sidebar entry | Feedback | Retours |
| Unread count (hidden text) | 3 unread | 3 non lus |
| States | Unread / Read / Done | Non lu / Lu / Traité |
| Frame filter | Frame / All frames | Cadre / Tous les cadres |
| List empty state heading | No feedback yet. | Aucun retour pour l’instant. |
| List empty state body | none (nothing to do: a tester sends it) | none |
| Empty after filter | No feedback for this frame. All frames | Aucun retour pour ce cadre. Tous les cadres |
| Detail sections | Message / Frame state when sent | Message / État du cadre à l’envoi |
| Detail rows | Frame, Sent by, Battery, Last contact, Software version, Recent problems | Cadre, Envoyé par, Batterie, Dernier contact, Version du logiciel, Problèmes récents |
| Recent problems none | None | Aucun |
| Primary CTA (Console) | Mark as done | Marquer comme traité |
| Done toast | Marked as done | Marqué comme traité |
| ⋮ trigger (aria-label) | More actions | Plus d’actions |
| Menu items | Mark as unread, Reopen feedback, Open the frame | Marquer comme non lu, Rouvrir le retour, Voir le cadre |
| Download items | Download health (CSV), Download feedback (CSV) | Télécharger la santé (CSV), Télécharger les retours (CSV) |
| Download error | Download unavailable | Téléchargement indisponible |
| Error state (generic list/detail read failure) | Feedback unavailable right now. Reload the page. | Retours indisponibles pour le moment. Rechargez la page. |
| Destructive confirmation | none in this phase: no action deletes feedback, and "Mark as done", "Mark as unread" and "Reopen" are reversible and need no dialog | none |

Voice: second person plural ("votre") for testers (matches Home), administrator pages impersonal. No exclamation marks. No explanation under a control; the one explanatory line is the sheet's "state attached" caption, because it is the consent signal.

---

## Interaction, accessibility and responsive checklist

- Every new page works with scripts blocked: pill and invitation open the sheet through the `dialog` anchor mechanism (`#id` target, no-script fallback as the quiet-hours dialog), period and frame filters are GET, dismissal and state changes are POST forms with CSRF.
- Sheet: `dialog` with `aria-labelledby`, focus in the textarea, focus returns to the pill or invitation action on close, Escape closes, no scrim close, 44px targets, visible 2px focus ring. Error text is tied to the field and announced.
- Console: all rows, selects, chips, the ⋮ trigger and menu items keep a 44px hit area at 390px; text 4.5:1 in Light and Dark; state is dot plus word everywhere; the Unread dot has an `aria-hidden` glyph and the word is in text.
- Reduced motion: no new animation; pill, invitation, sheet and toasts use existing motion tokens.
- Breakpoints: personal pages unchanged (699.98px sheet rule); Console 960px (flat sidebar), 1200px (list column beside detail). The retours sidebar label fits 196px in French ("Retours").
- Browser tests per the project rule assert the served HTML/CSS and behaviour at 390px and desktop, Light/Dark, EN/FR, never source text: pill present on Home and opening the sheet; invitation absent before day 7, shown after, gone after dismiss or send; thank-you state; period choice changes the counts; attention group order, reason line and no duplicate under "En service"; Retours count in sidebar, mark read on open, mark done; CSV links are admin-only.

---

## Claude's discretion (summary)

Pill position after Place; invitation priority below trouble notices; 1000-character and 5-per-day limits and counter threshold; period control as a quiet native select on the Diagnostic heading line (phone and desktop); red/amber split for attention dots and the "· +N" suffix; sidebar position after Users, phone access through More with a dot; two new sprite icons (`icon-message`, `icon-download`); detail master/detail from 1200px; no state filter on the list; menu-based downloads, file names and CSV columns; messages shown as plain text with no clickable links.

---

## Registry Safety

| Registry | Blocks Used | Safety Gate |
|----------|-------------|-------------|
| shadcn official | none (no shadcn, no third-party registry, no npm UI dependency) | not applicable |
| Third-party | none | not applicable |

---

## Checker Sign-Off

- [ ] Dimension 1 Copywriting: PASS
- [ ] Dimension 2 Visuals: PASS
- [ ] Dimension 3 Color: PASS
- [ ] Dimension 4 Typography: PASS
- [ ] Dimension 5 Spacing: PASS
- [ ] Dimension 6 Registry Safety: PASS

**Approval:** approved 2026-12-17 (owner approved the image mockups, D-17; final renders in the project files folder phase-84-maquettes, latest v2 to v5)
