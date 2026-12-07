# WebmailPageErreur

> **Sévérité** : critical · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Application »

## Ce que signifie l'alerte

La sonde de contenu `http://traefik:80/?_task=login` ne trouve plus le formulaire de connexion, ou trouve un texte d'erreur Roundcube. Roundcube renvoie souvent ses erreurs en HTTP 200 : seule cette sonde les voit.

## Impact

Le webmail répond mais est inutilisable : aucune connexion possible.

## Diagnostic

1. Page reçue : `curl -s http://localhost:8080/?_task=login | grep -E 'rcmloginuser|Oops|DATABASE ERROR'`.
2. Base de données : `{service="db"} |= "too many clients"` dans Loki, et le nombre de connexions PostgreSQL (tableau Infrastructure).
3. Journaux Roundcube : `{service="roundcube"} |~ "DB Error|FATAL"`.
4. Charge en cours (test k6 oublié ?) : tableau « Tests de charge k6 ».

## Remédiation

- Base saturée : arrêter la charge, puis `docker compose -f docker-compose.app.yml restart roundcube` (libère les connexions).
- Base arrêtée : `docker compose -f docker-compose.app.yml up -d db --wait`.
- Rappel : `MaxRequestWorkers` (Apache, app/Dockerfile) doit rester sous `max_connections` (PostgreSQL), marge comprise (phase 10).

## Après l'incident

Si la cause est la charge, réévaluer les limites (phase 10, section 8) ; joindre les journaux à l'issue.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
