# AgentDeploiementInjoignable

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Application »

## Ce que signifie l'alerte

L'agent de déploiement ne lit plus le registre ghcr.io depuis 15 minutes, ou ne répond plus à Prometheus.

## Impact

Les nouvelles versions validées ne sont plus déployées (la production ne change pas).

## Diagnostic

1. `docker compose -f docker-compose.deploiement.yml ps` et `docker compose -f docker-compose.deploiement.yml logs --tail 50 agent-deploiement`.
2. Accès Internet depuis Docker : `docker run --rm curlimages/curl -sI https://ghcr.io/v2/`.
3. Paquet devenu privé ? Lecture anonyme refusée (403) : renseigner `GHCR_UTILISATEUR` / `GHCR_JETON` dans `.env`.

## Remédiation

- `docker compose -f docker-compose.deploiement.yml up -d --wait`.

## Après l'incident

Vérifier ensuite que la version en service (tableau Application) est la dernière publiée.
