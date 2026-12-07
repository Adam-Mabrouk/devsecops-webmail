# ConteneurArrete

> **Sévérité** : critical · **Domaine** : infrastructure · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Infrastructure »

## Ce que signifie l'alerte

cAdvisor ne voit plus un conteneur depuis plus de 60 s, alors qu'il voit les autres : le conteneur s'est arrêté ou a planté.

## Impact

Selon le service : webmail, observabilité ou sécurité partiellement aveugles.

## Diagnostic

1. Service et projet : labels de l'alerte.
2. `docker ps -a --filter label=com.docker.compose.service=<service>` : code de sortie, *OOMKilled* (`docker inspect`).
3. Derniers journaux : `docker logs --tail 100 <conteneur>` ou Loki `{service="<service>"}`.

## Remédiation

- Relancer avec le bon fichier compose : `docker compose -f <fichier> up -d --wait <service>`.
- OOMKilled : relever `mem_limit` ou corriger la fuite (alerte `MemoireConteneurElevee` en amont).
- Tâche ponctuelle légitime : ajouter le label `webmail.tache-ponctuelle: "true"` au service.

## Après l'incident

Noter la cause dans l'issue ; si c'est un OOM, ajuster la limite dans le compose concerné.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
