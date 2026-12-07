# DeploiementAnnule

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Application » (annotations)

## Ce que signifie l'alerte

L'agent de déploiement a installé une nouvelle image, les sondes ont échoué, et il est revenu à la version précédente.

## Impact

Aucun pour les utilisateurs, si le retour arrière a réussi (vérifier) ; la version publiée sur `main` ne fonctionne pas en production.

## Diagnostic

1. Journaux : `docker compose -f docker-compose.deploiement.yml logs agent-deploiement` (sondes x/6, version refusée).
2. Annotation « retour-arriere » dans Grafana : début, fin, version.
3. Comparer la configuration de production (`.env`) et celle de la CI (`scripts/env_ephemere.sh`).

## Remédiation

- Corriger sur une branche, PR, fusion : la chaîne republie une nouvelle version, que l'agent déploie.
- La version refusée reste sur liste noire (volume `deploiement-etat`).

## Après l'incident

Ajouter à la CI le test qui aurait détecté le problème (job Tests ou k6 smoke).
