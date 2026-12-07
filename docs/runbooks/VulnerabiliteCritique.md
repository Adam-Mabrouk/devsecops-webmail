# VulnerabiliteCritique

> **Sévérité** : critical · **Domaine** : securite · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Sécurité »

## Ce que signifie l'alerte

DefectDojo compte au moins une vulnérabilité critique active (ni corrigée, ni couverte par une exception), importée depuis les rapports de `main`.

## Impact

La security gate bloque toute nouvelle PR ; une faille critique est peut-être en production.

## Diagnostic

1. DefectDojo : http://127.0.0.1:8081/finding/open?severity=Critical (outil, composant, version corrigée).
2. Rapport de l'exécution correspondante (artefacts GitHub Actions).

## Remédiation

- Corriger (mise à jour de la dépendance ou de l'image de base), PR, fusion : `defectdojo-sync` réimporte et la clôt.
- Impossible à corriger tout de suite : exception justifiée et datée dans `security/exceptions.yml` (jamais pour un secret).

## Après l'incident

Vérifier la clôture automatique dans DefectDojo et la résolution de l'alerte.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
