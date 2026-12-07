# LatenceAnormale

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/anomalies.rules.yml`](../../observability/prometheus/anomalies.rules.yml) · **Où regarder** : Grafana « Application » (Détection d'anomalies)

## Ce que signifie l'alerte

La latence p95 dépasse le double de sa normale et 3 écarts-types, au-delà de 0,3 s, pendant 5 minutes : dérive avant le seuil fixe de 1 s.

## Impact

Webmail plus lent que d'habitude, sans être encore en alerte « dure ».

## Diagnostic

1. Mêmes étapes que `LatenceP95Elevee` : trafic, traces Tempo, ressources.

## Remédiation

- Identifier la ressource qui ralentit (base, IMAP) avant la saturation.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
