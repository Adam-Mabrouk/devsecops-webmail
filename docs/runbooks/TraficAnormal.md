# TraficAnormal

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/anomalies.rules.yml`](../../observability/prometheus/anomalies.rules.yml) · **Où regarder** : Grafana « Application » (Détection d'anomalies)

## Ce que signifie l'alerte

Le trafic s'écarte de plus de 3 écarts-types de sa normale (heure qui précède les 15 dernières minutes), et de plus de 0,5 req/s, pendant 5 minutes.

## Impact

Hausse : robot, scan, attaque, test de charge oublié. Baisse : utilisateurs bloqués en amont.

## Diagnostic

1. Tableau Application, « Trafic et sa normale » : hausse ou baisse ?
2. Journaux d'accès : adresses et chemins dominants (`topk` par `ClientHost`).
3. Test k6 en cours ?

## Remédiation

- Attaque : bloquer la source sur Traefik.
- Baisse : vérifier Traefik, le réseau, la publication du port 8080.

## Après l'incident

Si la hausse est légitime (nouvel usage), l'alerte se résout seule : la référence s'adapte.
