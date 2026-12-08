---
status: complete
phase: 71-battery-history-retention-and-fleet-read-out
source: [71-VERIFICATION.md]
started: 2026-12-08T12:00:00Z
updated: 2026-12-08T06:08:37.835Z
---

## Tests

### 1. Premier vrai cumul horaire en production
expected: Quand un fichier contient des lignes brutes de plus de 90 jours, le journal du service montre `rolled>0`, `failed=0`, et l'export rend les mêmes lectures.
result: skipped
reason: "Deferred follow-up: impossible aujourd'hui, aucune ligne n'a plus de 90 jours. Prouvé par le code et les tests. À relire dans le journal vers 2027-03-02 (cadre live)."

### 2. Instant de coupure du cadre live et écart non expliqué
expected: L'instant est enregistré et le propriétaire l'accepte malgré les 4 lignes du 2026-12-01.
result: pass
note: Instant 2026-12-02T00:00:00Z enregistré le 2026-12-07 (sortie de l'outil collée par le propriétaire). Les 4 lignes s'expliquent par deux cadres réveillés à la même seconde avec la même tension (journal du 2026-12-01 16:55:13, 3908 mV). Le propriétaire accepte, le 2026-12-08.

### 3. Écarts de déploiement par rapport au plan 71-10
expected: Le propriétaire reconnaît le déploiement avant la fin de la fenêtre 47.1 et le minuteur actif avant l'essai à blanc.
result: pass
note: Reconnus et acceptés par le propriétaire le 2026-12-08 (le cadre live était ignoré tant que l'instant n'était pas enregistré).

### 4. Lecture de toute la flotte et par type avec une vraie session administrateur
expected: `/fleet/export/battery-history` et `?type=<clé>` téléchargent un NDJSON qui finit par `end` avec `errors:0`; un non-administrateur est refusé.
result: skipped
reason: "Deferred follow-up: non testé en production, vérifié par les tests avec un faux serveur. Le propriétaire n'en a pas besoin pour le moment."

## Summary

total: 4
passed: 2
issues: 0
pending: 0
skipped: 2
blocked: 0

## Gaps

## Deferred Follow-Ups

- test: 1
  idea: "Relire le journal du service de maintenance quand une ligne brute dépasse 90 jours (cadre live vers 2027-03-02) : rolled>0, failed=0, export identique."
  deferred_at: 2026-12-08
- test: 4
  idea: "Essayer /fleet/export/battery-history et ?type=<clé> avec une vraie session administrateur."
  deferred_at: 2026-12-08
