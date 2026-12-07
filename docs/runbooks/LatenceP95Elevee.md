# LatenceP95Elevee

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Application »

## Ce que signifie l'alerte

95 % des requêtes vers Roundcube (vues par Traefik) répondent en plus de 1 s depuis 2 minutes.

## Impact

Webmail lent ; l'Apdex se dégrade.

## Diagnostic

1. Tableau Application : latence p50/p95/p99, trafic, processus Apache.
2. Ouvrir une trace lente dans Tempo (lien depuis les journaux d'accès).
3. Base et serveur mail : tableau Infrastructure (CPU, mémoire, tas Java).

## Remédiation

- Charge : réduire ou étaler ; ressource saturée : redémarrer le service en cause.
- Requête lente identifiée dans la trace : corriger ou créer un index.

## Après l'incident

Comparer avec la référence des tests de charge (phase 10).
