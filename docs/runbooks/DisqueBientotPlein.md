# DisqueBientotPlein

> **Sévérité** : warning · **Domaine** : infrastructure · **Règle** : [`observability/prometheus/anomalies.rules.yml`](../../observability/prometheus/anomalies.rules.yml) · **Où regarder** : Grafana « Infrastructure » (Prévision)

## Ce que signifie l'alerte

La tendance des 6 dernières heures prolongée de 24 h amène l'espace libre du disque Docker à zéro.

## Impact

Disque plein : bases, Prometheus et Loki s'arrêtent d'écrire.

## Diagnostic

1. `docker system df -v` : images, volumes, cache de construction.
2. Dossier `reports/` du dépôt (archives d'images).

## Remédiation

- `docker image prune`, `docker builder prune`.
- Réduire la rétention (Prometheus : 15 jours ; Loki).

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
