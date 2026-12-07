# ExceptionSecuriteExpireBientot

> **Sévérité** : warning · **Domaine** : securite · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Sécurité »

## Ce que signifie l'alerte

Une exception de `security/exceptions.yml` expire dans moins de 7 jours (ou a expiré).

## Impact

À l'échéance, la security gate bloque de nouveau la pipeline.

## Diagnostic

1. Tableau Sécurité, « Exceptions » : référence, outils, date.
2. La vulnérabilité couverte a-t-elle un correctif publié ?

## Remédiation

- Corriger, puis retirer l'exception.
- Sinon prolonger avec une justification et des mesures compensatoires à jour (revue par PR).

## Après l'incident

Garder les exceptions courtes : elles doivent rester exceptionnelles.
