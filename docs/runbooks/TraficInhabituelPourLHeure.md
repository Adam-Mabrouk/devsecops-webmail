# TraficInhabituelPourLHeure

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/anomalies.rules.yml`](../../observability/prometheus/anomalies.rules.yml) · **Où regarder** : Grafana « Application » (Détection d'anomalies)

## Ce que signifie l'alerte

Le trafic est 3 fois supérieur, ou 3 fois inférieur, à celui de la même heure hier (et la semaine passée quand l'historique existe), pendant 15 minutes.

## Impact

Activité anormale pour l'heure (nuit, week-end) ou baisse d'usage inexpliquée.

## Diagnostic

1. Courbe « Même heure » du tableau Application.
2. Journaux d'accès : origine du trafic.

## Remédiation

- Selon la cause : voir `TraficAnormal`.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
