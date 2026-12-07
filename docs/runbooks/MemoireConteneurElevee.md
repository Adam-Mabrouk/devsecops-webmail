# MemoireConteneurElevee

> **Sévérité** : warning · **Domaine** : infrastructure · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Infrastructure »

## Ce que signifie l'alerte

La mémoire d'un conteneur dépasse 85 % de sa limite (`mem_limit`) pendant 2 minutes.

## Impact

À 100 %, le noyau tue le processus (OOM) : arrêt brutal du service.

## Diagnostic

1. Courbe mémoire par conteneur : montée régulière (fuite) ou palier ?
2. Alerte de prévision `MemoireConteneurSaturationPrevue` associée ?

## Remédiation

- Redémarrer le conteneur pour gagner du temps.
- Relever `mem_limit` si l'usage est légitime (justifier dans le compose).

## Après l'incident

Documenter la nouvelle limite et la mesure qui la justifie.
