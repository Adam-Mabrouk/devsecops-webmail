# WebmailIndisponible

> **Sévérité** : critical · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Application »

## Ce que signifie l'alerte

La sonde HTTP blackbox `http://traefik:80/` (le chemin d'un utilisateur) réussit moins de 80 % du temps sur 5 minutes.

## Impact

Les utilisateurs ne peuvent plus ouvrir le webmail. Le SLO de 99 % consomme son budget d'erreur.

## Diagnostic

1. État des conteneurs : `docker compose -f docker-compose.app.yml ps` (traefik et roundcube doivent être *healthy*).
2. Sonde en direct : `curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/`.
3. Sonde « Roundcube (direct) » dans le tableau Application : verte = Traefik en cause ; rouge = Roundcube.
4. Journaux (Grafana, Explore, Loki) : `{service="traefik"}` puis `{service="roundcube"}`.
5. Déploiement récent ? Annotation violette sur les courbes, journaux de `agent-deploiement`.

## Remédiation

- Conteneur arrêté : `docker compose -f docker-compose.app.yml up -d --wait`.
- Roundcube *unhealthy* après un déploiement : l'agent revient en arrière seul ; sinon fixer `ROUNDCUBE_IMAGE` dans `.env` sur la version précédente (historique : volume `deploiement-etat`) puis `up -d roundcube`.
- Traefik en erreur de configuration : vérifier `traefik/dynamic.yml`, puis `docker compose -f docker-compose.app.yml restart traefik`.

## Après l'incident

Vérifier que l'issue GitHub ouverte automatiquement contient la cause, et que la disponibilité (tableau Expérience utilisateur) est revenue à 100 %.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
