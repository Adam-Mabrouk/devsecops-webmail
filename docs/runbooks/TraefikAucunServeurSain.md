# TraefikAucunServeurSain

> **Sévérité** : critical · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Application »

## Ce que signifie l'alerte

Roundcube passe le contrôle de santé de Traefik (GET /, délai 5 s, toutes les 15 s) moins de 80 % du temps sur 3 minutes : Traefik répond 503 à sa place.

## Impact

Webmail indisponible ou intermittent.

## Diagnostic

1. `docker inspect --format '{{.State.Health.Status}}' webmail-app-roundcube-1`.
2. Processus Apache (tableau Application) : tous occupés ?
3. IMAP et base : sondes du tableau Infrastructure.

## Remédiation

- Cause en aval corrigée (IMAP, base) : Traefik remet Roundcube automatiquement.
- Sinon : `docker compose -f docker-compose.app.yml restart roundcube`.

## Après l'incident

Si la saturation vient de la charge, voir la section « Optimisation » de la phase 10.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
