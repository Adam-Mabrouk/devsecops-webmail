# TauxErreurs5xxEleve

> **Sévérité** : critical · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Application »

## Ce que signifie l'alerte

Plus de 5 % des requêtes du point d'entrée « web » de Traefik finissent en 5xx, y compris les 503 générés par Traefik quand Roundcube n'est plus sain.

## Impact

Une partie des actions des utilisateurs échoue.

## Diagnostic

1. Tableau Application, « Requêtes / s par classe de statut » et « Roundcube retiré par Traefik ».
2. Journaux d'accès : `{service="traefik", log_type="access"} | json | DownstreamStatus >= 500`.
3. Journaux Roundcube au même moment.

## Remédiation

- 503 de Traefik : voir `TraefikAucunServeurSain`.
- 500 de Roundcube : base ou IMAP en cause (runbooks correspondants).

## Après l'incident

Attention à l'effet de traîne : la proportion sur 5 min reste élevée quelques minutes après le retour.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
