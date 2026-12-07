# ImapEnEchecRecent

> **Sévérité** : info · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Alertmanager

## Ce que signifie l'alerte

Alerte technique, jamais notifiée : au moins une sonde IMAP a échoué dans les 7 dernières minutes. Elle sert de source d'inhibition à `ForceBruteConnexion`.

## Impact

Aucun en soi. Tant qu'elle est active, une vraie force brute ne serait pas notifiée (le compteur reste visible dans Grafana).

## Diagnostic

1. Voir `ServeurMailIndisponible` (même cause).
2. Alertmanager (http://127.0.0.1:9093) : `ForceBruteConnexion` apparaît « suppressed » si elle est active en même temps.

## Remédiation

- Traiter la panne IMAP (runbook `ServeurMailIndisponible`).

## Après l'incident

Si une attaque réelle a coïncidé avec la panne, la retrouver après coup dans le tableau Sécurité (connexions échouées par IP).
