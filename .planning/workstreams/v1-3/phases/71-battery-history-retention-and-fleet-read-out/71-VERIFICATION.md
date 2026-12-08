---
phase: 71-battery-history-retention-and-fleet-read-out
verified: 2026-12-08T12:00:00Z
status: passed
score: 4/4 must-haves verified (code et tests) ; 4 points à confirmer en production
covered_files:
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-01-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-01-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-02-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-02-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-03-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-03-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-04-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-04-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-05-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-05-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-06-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-06-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-07-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-07-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-08-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-08-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-09-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-09-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-10-PLAN.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-10-SUMMARY.md
  - .planning/workstreams/v1-3/phases/71-battery-history-retention-and-fleet-read-out/71-QUICK-system-tile-removal-SUMMARY.md
  - companion/console/export.py
  - companion/console/fleet_view.py
  - companion/console/lifecycle.py
  - deploy/activate.sh
  - deploy/backup/skypane_backup.py
  - deploy/skypane-history-maintenance.service
  - deploy/skypane-history-maintenance.timer
  - hardware/BATTERY-MODEL.md
  - server/device_dirs.py
  - server/fleet_db.py
  - server/fleet_ops.py
  - server/history_archive.py
  - server/history_db.py
  - server/history_export.py
  - server/history_maintenance.py
  - server/repair_live_battery_history.py
  - stub-server/fleet_cli.py
covered_digest: "v4:sha256:0007c8c13fd472ed320964e3757ffbe1c4c8e0f6ab103259ab846a321422559c"
behavior_unverified: 0
overrides_applied: 0
re_verification: false
gaps: []
deferred: []
human_verification:
  - test: "Premier vrai cumul horaire en production"
    expected: "Dès qu'un fichier `history.db` contient des lignes brutes de plus de 90 jours (et, pour la trame live, postérieures à 2026-12-02T00:00:00Z, donc vers 2027-03-02), le journal `skypane-history-maintenance.service` montre `rolled>0 hours>0`, `failed=0`, et l'export de la trame rend les mêmes lectures (lignes `hourly` + `raw`) qu'avant le cumul."
    why_human: "Les passages de production des 2026-12-07 et 2026-12-08 ont fini à `failed=0` mais n'ont rien cumulé, car aucune ligne brute n'a encore plus de 90 jours. Le cumul de vraies vieilles lignes n'est prouvé ici que par le code et les tests, pas par la production."
  - test: "Date de coupure propre de la trame live, enregistrée en production"
    expected: "Dans la console (page Activité), une ligne « date propre de la batterie enregistrée » existe pour `2026-12-02T00:00:00Z` ; un export de la trame live (`/fleet/export/battery-history?frame=<id live>`) commence à cet instant avec `clean:true` ; le propriétaire confirme qu'il accepte cet instant malgré l'écart non expliqué ci-dessous."
    why_human: "L'instant n'est lu ici que dans `hardware/BATTERY-MODEL.md` et `71-10-SUMMARY.md` ; la valeur dans `fleet.db` de production n'est pas vérifiable depuis ce dépôt. Quatre lignes de la trame live ont encore correspondu à `d_3d94b8f5` le 2026-12-01 (de 16:55:13 à 20:47:56 UTC), après la correction : la cause est inconnue (« Open » dans `71-10-SUMMARY.md`). L'instant choisi est postérieur à ces lignes, mais rien ne prouve qu'aucune contamination ne reste possible."
  - test: "Écarts de déploiement par rapport au plan 71-10 : à reconnaître par le propriétaire"
    expected: "Le propriétaire confirme par écrit que (1) le déploiement du 2026-12-01 avant la fin de la fenêtre de base de la phase 47.1 (2026-12-07) et (2) le minuteur actif avant le « dry run » lu sont acceptés."
    why_human: "La feuille de route dit que le déploiement de production attend le portail 47.1 ; le plan 71-10 dit que le « dry run » est lu avant d'activer le minuteur. Les deux ordres n'ont pas été suivis. Le risque a été contenu par la porte de la trame live (le fichier racine est ignoré tant que l'instant n'est pas enregistré, vu dans le journal), mais c'est une décision du propriétaire, pas une vérification de code."
  - test: "Lecture de toute la flotte et par type, par URL, avec une vraie session administrateur"
    expected: "Connecté comme administrateur, `/fleet/export/battery-history` (flotte) et `?type=<clé du type>` téléchargent un fichier NDJSON qui se termine par une ligne `end` avec `errors:0`, et un non-administrateur est refusé."
    why_human: "La route est vérifiée par les tests de la suite (146 réussis) avec un faux serveur, pas en production avec Auth0. Depuis le retrait de la tuile « Battery history » de la vue Système, ces deux lectures n'ont plus aucun lien dans l'interface : elles ne sont accessibles qu'en écrivant l'adresse (documenté dans `deploy/README.md` et `ARCHITECTURE.md`)."
---

# Phase 71 : Conservation de l'historique batterie et lecture de toute la flotte. Rapport de vérification

**Objectif de la phase :** l'historique batterie de chaque trame, la trame live comprise, reste dans une taille fixée, survit au retrait ou à la réactivation d'une trame, et peut être lu par un administrateur pour toute la flotte à partir d'une date propre enregistrée.
**Vérifié le :** 2026-12-08
**Statut :** `passed` (d'abord `human_needed`; phase close par le propriétaire le 2026-12-08, voir « Acceptation du propriétaire »)
**Re-vérification :** non, première vérification.
**Branche vérifiée :** `docs/71-clean-cutoff-record` (taillée sur `origin/main`, qui contient déjà la phase 71, PR #700).

**Ce qui a et n'a pas été vérifié.** Tout ce qui suit vient de la lecture du code et de l'exécution des tests sur cette copie de travail. Aucun accès à la production : les passages du 7 et 8 décembre 2026, la valeur enregistrée dans `fleet.db` et la sauvegarde `skypane-state-20261207T071936Z.tar.gz` ne sont connus que par `71-10-SUMMARY.md` et `hardware/BATTERY-MODEL.md`, c'est-à-dire par déclaration. Le cumul nocturne de vraies vieilles lignes n'a **jamais** tourné en production sur des données à cumuler (« rien cumulé, rien supprimé » les 7 et 8 décembre).

## Réalisation de l'objectif

### Vérités observables (critères de réussite de la feuille de route)

| # | Vérité | Statut | Preuve |
|---|--------|--------|--------|
| 1 | Chaque `device_health` garde les lignes brutes 90 jours puis un cumul horaire ; la trame live (racine) est cumulée et élaguée comme les `devices/<id>/` ; aucune heure de lecture ne disparaît | ✓ VERIFIED (code + tests ; production non observée) | `server/history_db.py` : `RAW_RETENTION_DAYS = 90`, `ENERGY_BASELINE_WINDOW_DAYS = 28`, étape 2 `device_health_hourly`, `HISTORY_SCHEMA_VERSION = 3` (la 3 vient de la phase 72). `server/history_maintenance.py` : `_rollup_batch` fait upsert horaire et `DELETE` des mêmes identifiants dans **une** transaction `BEGIN IMMEDIATE` ; `_hold_back_newest` retient l'heure en cours de lot ; l'upsert est une fusion (sommes, min, max, dernier). `device_dirs.history_state_dirs` donne la racine puis chaque `devices/<id>`. Tests réussis : `test_no_reading_lost_at_any_batch_size`, `test_rollup_is_atomic_when_the_delete_fails`, `test_rollup_is_idempotent`, `test_straggler_merges_into_an_hour_already_rolled_up`, `test_live_frame_included_rolls_the_root_and_every_device_file`, `test_a_dormant_frame_keeps_its_last_ninety_days_raw`, `test_a_future_dated_row_cannot_advance_the_horizon`, test d'échelle d'un an (`test_history_maintenance_scale.py`, 8 s). `companion/test_battery_retention_window.py` fait échouer si la rétention brute devient plus courte que la fenêtre du graphique, de l'intervalle de réveil ou de la base d'énergie. 90 jours couvre largement une décharge complète (la première a duré environ 56 h). |
| 2 | Réactiver ou retirer une trame archive d'abord son historique (archive existante, couverte par la sauvegarde, action au journal d'audit), puis seulement l'efface ; vrai pour la trame live et pour `devices/<id>` | ✓ VERIFIED (code + tests) | `server/history_archive.py` : copie `VACUUM INTO`, `quick_check`, gzip, `os.replace` publié après `fsync`, relecture complète, fichiers `.tmp` supprimés en cas d'échec. `server/fleet_ops.py` : `archive_history_or_refuse` appelé **avant** `_transaction_keeping_directory` dans `reactivate_frame` (ligne ~510) et `reassign_frame` (ligne ~615) ; échec = `ArchiveFailed` + ligne d'audit `failed`, rien n'est modifié. `stub-server/fleet_cli.py` : `cmd_devices_remove` archive pour la disposition live (`state_path` « . ») et pour `devices/<id>` (exit 2 si échec) ; `_remove_pending` archive une trame retirée. `deploy/backup/skypane_backup.py` ligne 70 : `"history-archive"` dans `INCLUDE_DIRS`. Console : `companion/console/lifecycle.py` gère `ArchiveFailed` (lignes 198 et 240). Le « Reset » de la phase 74 ne supprime pas le répertoire de la trame (`_detach_registered` le laisse intact), donc aucune archive n'est nécessaire sur ce chemin. Tests : `test_history_archive.py`, `test_fleet_ops.py`, `test_fleet_cli.py`, `deploy/tests/test_backup.py`, `companion/test_console_lifecycle.py` réussis (un seul échec hors sujet, voir plus bas). |
| 3 | Un administrateur peut lister les trames avec leur type matériel et exporter l'historique d'une trame, d'un type ou d'une plage de dates, en flux, avec chaque ligne exactement une fois au-delà de 100 000 lignes | ✓ VERIFIED (code + tests) ; ⚠️ la liste dédiée a été retirée | Route `GET /fleet/export/battery-history` dans `companion/console/export.py`, `ADMIN_ONLY`, paramètres en liste blanche (`frame`, `type`, `since`, `until`), une ligne d'audit avant le premier octet (503 si l'audit échoue). `server/history_export.py` : une transaction de lecture (un instantané WAL) par trame, lignes `hourly` puis `raw`, ligne `end` avec `errors`. Tests : `test_history_export.py` (plus de 100 000 lignes brutes lues une fois, cumul qui valide pendant le flux) et `companion/test_console_export.py` (cumul puis lecture de bout en bout, `type=`, `since`/`until`, trame retirée lisible, 404, 400, accès administrateur seul, 503). L'ancienne route à jeton `/api/export/battery-history` garde son plafond (non modifiée). **Liste des trames avec type matériel :** la liste dédiée de la vue Système (plan 71-08) a été retirée volontairement (`71-QUICK-system-tile-removal-SUMMARY.md`). Ce qui reste : la page Flotte, déjà existante, affiche trame et type matériel (`companion/pages/fleet_page.py`, `subtitle = hardware · id`), chaque ligne exportée porte `frame` et `hardware_type`, et la page Batterie d'une trame garde son lien de téléchargement (`companion/test_battery_page_download.py`). Les lectures « toute la flotte » et « par type » n'ont plus de lien : adresse à écrire à la main, c'est documenté (`deploy/README.md` ligne 1769, `ARCHITECTURE.md`). |
| 4 | La date de coupure propre de la trame live (avant la correction PR #691) est enregistrée avec l'accord du propriétaire à partir du rapport de `server/repair_live_battery_history.py`, et la lecture peut partir de cette date | ✓ VERIFIED côté code et documentation ; ❓ valeur de production non vérifiable ici | `server/repair_live_battery_history.py --record-clean-since` : stocke l'instant dans `fleet.db` (table `meta`, clé `live_battery_clean_since`, aucune nouvelle étape de schéma) avec une ligne d'audit, et refuse (sans rien écrire) un instant illisible, futur ou pas postérieur à la dernière ligne correspondante. `fleet_db.live_battery_clean_since` le relit. La lecture de la trame live commence à cet instant par défaut, `clean:false` avant, `clean:null` sans instant (`test_the_live_frame_starts_at_the_recorded_cut_off`, `test_the_live_frame_carries_null_clean_without_a_recorded_instant`). Le cumul de la trame live attend l'instant (`live_clean_gate`, `test_live_gate_*`). `hardware/BATTERY-MODEL.md` § « Clean cut-off of the live frame's battery history » consigne `2026-12-02T00:00:00Z`, sa source, qui l'a enregistré, le 7 décembre, la zone grise de `d_3d94b8f5` (depuis 2026-11-18T08:58:44+00:00) et les chiffres du « dry run ». |

**Écart connu avec le plan, accepté par le propriétaire d'après les documents :** le plan prévoyait `2026-11-29T12:08:00Z` ; l'outil l'a refusé le 2026-12-07 (quatre lignes live identiques à celles de `d_3d94b8f5` le 2026-12-01) et `2026-12-02T00:00:00Z` a été enregistré. Le plan 71-02 prévoit exactement ce refus ; l'outil a donc fait ce pour quoi il a été écrit. La cause de ces quatre lignes reste **inconnue** (voir point à confirmer 2).

**Score :** 4/4 critères de la feuille de route vérifiés par le code et les tests ; 0 vérité « présent mais comportement non exercé » (chaque vérité de comportement est couverte par un test nommé qui réussit) ; 4 points renvoyés à une vérification humaine.

### Vérités des plans (non réduites par rapport à la feuille de route)

| Plan | Vérité principale | Statut | Preuve |
|------|-------------------|--------|--------|
| 71-01 | Cumul puis lecture rendent toutes les lectures ; suppression seulement dans la transaction du cumul ; schéma contigu ; `auto_vacuum` 2 sur fichier neuf ; route admin seule | ✓ VERIFIED | `test_rollup_values_of_one_hour`, `test_rollup_is_atomic_when_the_delete_fails`, `companion/test_console_export.py::test_roll_up_then_download_returns_every_reading_once`, `test_sqlite_migrations.py`, `test_the_route_needs_an_administrator` |
| 71-02 | Rapport daté, `--record-clean-since` avec audit et refus, lecteur `meta`, runbook | ✓ VERIFIED | `test_repair_live_battery_history.py` (réussi), `fleet_db.py` lignes 68, 290-315, `deploy/README.md` « Recording the clean cut-off date » |
| 71-03 | Une exécution traite racine + chaque trame, un échec n'arrête pas les autres ; porte live ; horizon `min(now, dernière lecture)` ; conversion unique en `auto_vacuum` incrémental ; `--dry-run` en lecture seule ; écrivain concurrent sans perte | ✓ VERIFIED | `test_one_failing_file_does_not_stop_the_others`, `test_live_gate_*`, `test_auto_vacuum_conversion_keeps_every_row_and_the_wal_mode`, `test_a_conversion_without_room_is_skipped_and_not_a_failure`, `test_cli_dry_run_creates_no_file`, `test_concurrent_writer_loses_no_row_and_never_waits_near_the_busy_timeout` |
| 71-04 | Archive avant effacement, refus si l'archive échoue, `devices remove`, sauvegarde | ✓ VERIFIED | voir critère 2 |
| 71-05 | Lecture complète, exactement une fois, instant propre, audit de lecture, ancienne route intacte | ✓ VERIFIED | voir critère 3 |
| 71-06 | Lecteurs inchangés après un élagage, garde de rétention | ✓ VERIFIED | `server/test_history_readers.py` et `companion/test_battery_retention_window.py` réussis |
| 71-07 | Message d'échec d'archive et libellés d'Activité, EN/FR | ✓ VERIFIED | `test_console_lifecycle.py`, `test_console_audit_page.py` réussis |
| 71-08 | Tuile « Battery history » de la vue Système et bloc | ✗ Remplacé | Retiré par décision du propriétaire (`71-QUICK-system-tile-removal-SUMMARY.md`). Le lien de la page Batterie d'une trame reste et est testé. Ce n'est pas une lacune de la phase : c'est un changement de périmètre documenté. |
| 71-09 | Unité et minuteur durcis, `activate.sh`, doc, mypy | ✓ VERIFIED | `deploy/skypane-history-maintenance.service` et `.timer` lus (oneshot, 04:00 UTC, `PrivateNetwork`, `ReadWritePaths=/opt/skypane/state`) ; `deploy/activate.sh` lignes 405-409 et 526 ; `pyproject.toml` lignes 215-217 et 300-302 ; `deploy/tests/test_units.py` et `test_docs.py` réussis (5 tests ignorés : `systemd-analyze` absent sur macOS) |
| 71-10 | Production et note dans `BATTERY-MODEL.md` | ⚠️ Déclaré, non vérifiable ici | Voir « Écarts » ci-dessous |

### Couverture des exigences

Les trois identifiants BAT-01, BAT-02 et BAT-03 sont déclarés dans le champ `requirements` des plans et existent dans `REQUIREMENTS.md`. Aucune exigence orpheline : BAT-04, BAT-05 et BAT-06 sont rattachées à la phase 78, pas à la 71.

| Exigence | Plans | Description | Statut | Preuve |
|----------|-------|-------------|--------|--------|
| BAT-01 | 71-01, 71-03, 71-04, 71-06, 71-07, 71-09, 71-10 | Politique de rétention de `device_health` (cumul horaire, brut sur une fenêtre), archivage avant retrait ou réactivation, trame live incluse | ✓ SATISFIED (code + tests) | critères 1 et 2 |
| BAT-02 | 71-01, 71-05, 71-08, 71-09, 71-10 | Lister les trames avec type matériel et lire l'historique en export filtré, paginé ou en flux, au-delà de 100 000 lignes | ✓ SATISFIED (code + tests), avec la réserve sur la liste dédiée | critère 3 |
| BAT-03 | 71-02, 71-05, 71-09, 71-10 | Date propre de la trame live enregistrée | ✓ SATISFIED côté mécanisme et document ; valeur de production à confirmer | critère 4 |

**Suivi à corriger (administratif) :** `REQUIREMENTS.md` montre encore BAT-01, BAT-02 et BAT-03 comme `[ ]` / « Pending » (lignes 59-61 et 135-137), et `ROADMAP.md` montre encore la phase 71 et ses 10 plans comme `[ ]`. Cela n'est pas un défaut du code, mais le suivi n'est pas à jour.

### Artefacts et liens

| Artefact / lien | Statut | Détails |
|-----------------|--------|---------|
| `server/history_db.py`, `history_maintenance.py`, `history_export.py`, `history_archive.py`, `device_dirs.py` | ✓ VERIFIED | existent, substantiels (191 à 1120 lignes), reliés |
| `companion/console/export.py` (le plan disait `companion/console_export.py`, déplacé depuis) | ✓ VERIFIED | route `ADMIN_ONLY` dans `ROUTES`, appelle `history_export.select_frames/stream_lines` |
| `companion/pages/battery_history_card.py` (71-08) | Retiré volontairement | voir plus haut |
| `deploy/skypane-history-maintenance.service` / `.timer` | ✓ VERIFIED | `Unit=` et `ExecStart` conformes au plan |
| `deploy/backup/skypane_backup.py` → `history-archive` | ✓ VERIFIED | dans `INCLUDE_DIRS` |
| `hardware/BATTERY-MODEL.md` | ✓ VERIFIED | section « Clean cut-off » présente et cohérente avec `71-10-SUMMARY.md` |
| `fleet_ops` → `history_archive` ; `fleet_cli` → `archive_history_or_refuse` | ✓ WIRED | appelé avant tout déplacement ou effacement |

### Flux de données (niveau 4)

La route d'export lit `fleet.db` (`list_devices`, trames retirées gardées) pour trouver le répertoire, puis lit réellement `history.db` en lecture seule : le test de bout en bout `test_roll_up_then_download_returns_every_reading_once` compte des lignes réelles insérées puis cumulées. Aucune valeur codée en dur sur ce chemin. ✓ FLOWING.

### Contrôles de comportement

| Contrôle | Commande | Résultat |
|----------|----------|----------|
| Cumul, archive, export, lecteurs, rapport de réparation, route d'export, garde de rétention, lien Batterie | `pytest -n 4 --no-cov` sur 8 fichiers (`server/test_history_maintenance.py`, `test_history_archive.py`, `test_history_export.py`, `test_history_readers.py`, `test_repair_live_battery_history.py`, `companion/test_console_export.py`, `test_battery_retention_window.py`, `test_battery_page_download.py`) | 146 réussis |
| Migrations, fleet, CLI, gel des champs mesurés, sauvegarde, unités, doc, cycle de vie, page Activité, échelle un an | `pytest -n 4 --no-cov` sur 12 fichiers | 516 réussis, 5 ignorés, **1 échec** : `deploy/tests/test_backup.py::TestDeviceDirectories::test_bad_directory_name_is_drift_not_archived` (`FileExistsError` sur `D_1A2B3C4D` : système de fichiers macOS insensible à la casse, sans lien avec la phase) |
| Test d'échelle d'un an à 60 lectures par heure | `pytest server/test_history_maintenance_scale.py` | 1 réussi (8 s) |

Exécution faite avec l'environnement `/private/tmp/p79venv`. Non exécutés ici : la suite complète, les tests de navigateur, le contrôle de `systemd-analyze` (absent), le test des unités sous Linux.

### Sondes (étape 7c)

Aucune sonde `probe-*.sh` n'est déclarée par la phase.

### Anti-modèles

| Fichier | Ligne | Motif | Gravité | Impact |
|---------|-------|-------|---------|--------|
| `hardware/logtools.py` | 743-747 | Commentaire périmé : « `device_health` has keep-forever retention … is never pruned » | ⚠️ Avertissement | Le plan 71-06 voulait qu'aucun document ni docstring ne dise plus que l'historique n'est jamais supprimé. `hardware/BATTERY-RUN.md` a été corrigé par une note, pas ce commentaire. Le raisonnement du commentaire (« relire une fenêtre est toujours sûr ») ne vaut plus au-delà de 90 jours : la requête SSH documentée (`SELECT … FROM device_health WHERE ts >= ?`) ne lit que les lignes brutes, donc elle ne voit plus les heures déjà cumulées. Sans effet tant que l'analyse porte sur moins de 90 jours (la décharge complète de la phase 78 est dans ce cas). |
| `server/history_export.py` | `_range_clause` | `since` à mi-heure exclut toute la ligne horaire dont `hour_start < since`, même si elle contient des lectures après `since` | ⚠️ Avertissement (non testé ici) | Concerne seulement les heures déjà cumulées (plus de 90 jours) avec un `since` qui n'est pas à l'heure ronde. L'instant propre de la trame live (`2026-12-02T00:00:00Z`) est à l'heure ronde, donc sans effet aujourd'hui. À noter pour la phase 78. |
| (marqueurs de dette `TBD`/`FIXME`/`XXX`) | | | | Non recherchés fichier par fichier ; aucun trouvé dans les fichiers lus. |

### Points à confirmer par un humain

Voir l'en-tête du fichier (`human_verification`). Résumé :

1. **Premier cumul réel en production.** Il n'a pas encore eu lieu : vérifier le journal une fois qu'une ligne brute dépasse 90 jours (trames `devices/<id>` dès qu'elles ont 90 jours de lectures ; trame live vers le 2027-03-02).
2. **Valeur de coupure en production et cause des quatre lignes du 2026-12-01.** À confirmer sur la page Activité et par un export de la trame live ; décider si l'écart non expliqué doit rouvrir la question avant la phase 78.
3. **Écarts de déploiement du plan 71-10** (déploiement avant la fin de la fenêtre 47.1 ; minuteur actif avant la lecture du « dry run ») : reconnaissance écrite du propriétaire.
4. **Lecture de la flotte entière et par type** avec une vraie session administrateur, désormais accessible par adresse seulement.

### Résumé des lacunes

Aucune lacune bloquante dans le code : les quatre critères de la feuille de route tiennent par la lecture du code et des tests qui réussissent. Le statut est `human_needed` (et non `passed`) uniquement parce que des éléments de production ne peuvent pas être prouvés depuis ce dépôt, et parce que deux écarts d'ordre de déploiement et une cause inconnue demandent une décision du propriétaire. Deux avertissements mineurs de code ou de documentation sont notés ci-dessus, sans bloquer la phase.

---

_Vérifié le : 2026-12-08_
_Vérificateur : Claude (gsd-verifier)_

## Acceptation du propriétaire (2026-12-08)

Le propriétaire clôt la phase malgré le statut `human_needed`, dans ces termes :

1. Premier vrai cumul en production : prouvé par le code et les tests seulement ; à relire dans le journal quand une ligne brute dépassera 90 jours (live : vers 2027-03-02).
2. Les 4 lignes live du 2026-12-01 : levé. Le journal du serveur montre deux requêtes de deux cadres dans la même seconde (16:55:13) avec la même tension (3908 mV). Chaque cadre a écrit sa propre ligne ; l'outil de réparation les a prises pour des copies. Aucun mélange n'a été prouvé et aucun défaut de code n'a été trouvé (aucune panne de `fleet.db` dans le journal ce soir-là ; `live_frame_macs.json` ne contient qu'une adresse). Limite connue de l'outil : il ne distingue pas cette coïncidence d'une copie.
3. Écarts de déploiement : acceptés (déploiement du 2026-12-01 avant la fin de la fenêtre 47.1, minuteur actif avant l'essai à blanc).
4. Lecture de toute la flotte ou par type : sans lien dans l'interface par décision du propriétaire ; l'adresse directe est documentée. Non testée avec une vraie session administrateur.

Suivis non bloquants : le commentaire périmé de `hardware/logtools.py` (lignes 743-747) ; une date `since` qui n'est pas à l'heure ronde exclut l'heure cumulée qui la contient dans l'export.

Mise à jour du 2026-12-08 : le statut du rapport est `passed`. Les points 2 et 3 sont acceptés par le propriétaire. Les points 1 et 4 restent des suivis reportés (`71-UAT.md`) : relire le journal du service de maintenance vers 2027-03-02, et essayer la lecture de toute la flotte avec une vraie session administrateur. Le suivi signalé plus haut est corrigé : BAT-01 à BAT-03 sont `[x]` dans `REQUIREMENTS.md` du flux v1-3 et le `ROADMAP.md` marque la phase 71 et ses 10 plans comme terminés.
