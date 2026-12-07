# SourceSecuriteInjoignable

> **Sévérité** : warning · **Domaine** : securite · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Sécurité »

## Ce que signifie l'alerte

`security-exporter` n'arrive plus à lire une de ses sources (DefectDojo, exceptions, API GitHub) depuis 15 minutes.

## Impact

Le tableau Sécurité affiche des valeurs figées.

## Diagnostic

1. `docker compose -f docker-compose.security.yml logs --tail 50 security-exporter` : source en échec.
2. Limite de débit de l'API GitHub publique (60 requêtes/h sans jeton) ?

## Remédiation

- `docker compose -f docker-compose.security.yml up -d --wait`.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
