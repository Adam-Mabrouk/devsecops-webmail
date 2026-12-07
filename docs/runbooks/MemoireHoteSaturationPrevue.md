# MemoireHoteSaturationPrevue

> **Sévérité** : warning · **Domaine** : infrastructure · **Règle** : [`observability/prometheus/anomalies.rules.yml`](../../observability/prometheus/anomalies.rules.yml) · **Où regarder** : Grafana « Infrastructure » (Prévision)

## Ce que signifie l'alerte

La mémoire disponible de la machine Docker (VM WSL2), déjà sous 30 %, sera épuisée dans moins de 2 h au rythme de la dernière heure.

## Impact

Tous les conteneurs risquent l'OOM.

## Diagnostic

1. Mémoire par conteneur : lequel grossit ?
2. Paramètres de la VM WSL2 (`.wslconfig`, mémoire allouée).

## Remédiation

- Arrêter les piles non indispensables (sécurité, tests de charge).
- Augmenter la mémoire de la VM.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
