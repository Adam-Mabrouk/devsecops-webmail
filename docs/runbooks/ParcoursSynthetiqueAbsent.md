# ParcoursSynthetiqueAbsent

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/experience.rules.yml`](../../observability/prometheus/experience.rules.yml) · **Où regarder** : Grafana « Expérience utilisateur »

## Ce que signifie l'alerte

Aucun parcours synthétique n'a été reçu depuis 10 minutes : l'expérience utilisateur et le SLO ne sont plus mesurés.

## Impact

Supervision aveugle sur l'expérience utilisateur.

## Diagnostic

1. `docker compose -f docker-compose.observability.yml ps parcours-synthetique` et `docker compose -f docker-compose.observability.yml logs --tail 30 parcours-synthetique`.
2. Remote write vers Prometheus refusé ? Compte synthetique@ absent (GreenMail redémarré avec une ancienne configuration) ?

## Remédiation

- `docker compose -f docker-compose.observability.yml up -d parcours-synthetique`.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
