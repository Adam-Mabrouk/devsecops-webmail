# TasJavaGreenMailSaturationPrevu

> **Sévérité** : warning · **Domaine** : infrastructure · **Règle** : [`observability/prometheus/anomalies.rules.yml`](../../observability/prometheus/anomalies.rules.yml) · **Où regarder** : Grafana « Infrastructure » (Prévision)

## Ce que signifie l'alerte

Le tas Java de GreenMail, déjà à plus de 50 %, atteindra son maximum (`-Xmx`) dans moins d'une heure au rythme des 30 dernières minutes. GreenMail garde tous les e-mails en mémoire.

## Impact

`OutOfMemoryError` à venir, puis plus d'IMAP (`ServeurMailIndisponible`).

## Diagnostic

1. Taille des boîtes (test, synthetique, alertes).
2. Test de charge en cours (envoi d'un e-mail par itération) ?

## Remédiation

- Alléger les boîtes (`scripts/test_charge.py`, `alleger_boite`).
- En dernier recours : `docker compose -f docker-compose.app.yml restart mailserver` (e-mails perdus).

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
