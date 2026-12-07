# SynchronisationDefectDojoEnRetard

> **Sévérité** : warning · **Domaine** : securite · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Sécurité »

## Ce que signifie l'alerte

Le conteneur `defectdojo-sync` n'a pas vérifié GitHub depuis 30 minutes, ou ne répond plus.

## Impact

Les rapports des nouveaux commits n'arrivent plus dans DefectDojo ni dans Grafana.

## Diagnostic

1. `docker compose -f docker-compose.security.yml logs --tail 50 defectdojo-sync`.
2. Jeton `GITHUB_TOKEN` expiré ou révoqué (HTTP 401) ?
3. DefectDojo démarré : `docker compose -f docker-compose.security.yml ps`.

## Remédiation

- Renouveler le jeton dans `.env`, puis `docker compose -f docker-compose.security.yml up -d defectdojo-sync`.
- Import manuel en attendant : `python scripts/sync_defectdojo.py`.

## Après l'incident

Vérifier que la tuile « Dernier import » du tableau Sécurité est à jour.
