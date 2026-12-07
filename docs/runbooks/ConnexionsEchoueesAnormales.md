# ConnexionsEchoueesAnormales

> **Sévérité** : warning · **Domaine** : securite · **Règle** : [`observability/prometheus/anomalies.rules.yml`](../../observability/prometheus/anomalies.rules.yml) · **Où regarder** : Grafana « Sécurité »

## Ce que signifie l'alerte

Les connexions échouées, toutes adresses confondues, s'écartent de plus de 3 écarts-types de leur normale (et dépassent 0,05/s) : force brute distribuée ou bourrage d'identifiants, invisible au seuil par adresse de `ForceBruteConnexion`.

## Impact

Comptes ciblés depuis de nombreuses adresses.

## Diagnostic

1. Tableau Sécurité : comptes visés, nombre d'adresses.
2. Loki : `sum by (user) (count_over_time({service="roundcube", event="login", result="failure"}[15m]))`.

## Remédiation

- Limiter le débit de `/?_task=login` (middleware `rateLimit` de Traefik).
- Forcer le changement de mot de passe des comptes visés si une connexion a réussi.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
