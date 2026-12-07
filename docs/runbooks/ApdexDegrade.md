# ApdexDegrade

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/experience.rules.yml`](../../observability/prometheus/experience.rules.yml) · **Où regarder** : Grafana « Expérience utilisateur »

## Ce que signifie l'alerte

L'Apdex du parcours (T = 0,5 s par étape) est sous 0,70 sur 30 minutes : les étapes sont lentes (plus de 2 s = frustrant) ou échouent.

## Impact

Expérience médiocre, même si le webmail fonctionne.

## Diagnostic

1. « Apdex par étape » et « Durée par étape » : quelle étape ralentit ?
2. Latence p95 Traefik et ressources au même moment.

## Remédiation

- Voir `LatenceP95Elevee` pour la cause technique.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
