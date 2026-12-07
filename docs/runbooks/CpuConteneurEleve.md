# CpuConteneurEleve

> **Sévérité** : warning · **Domaine** : infrastructure · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Infrastructure »

## Ce que signifie l'alerte

Un conteneur utilise plus de 80 % d'un cœur pendant plus de 2 minutes.

## Impact

Ralentissement possible du service et de ses voisins.

## Diagnostic

1. Courbe CPU par conteneur (tableau Infrastructure) : pic isolé ou plateau ?
2. Trafic HTTP au même moment (tableau Application) : charge réelle, test k6, attaque ?
3. Journaux du conteneur dans Loki.

## Remédiation

- Charge légitime : rien à faire si la latence reste bonne.
- Boucle ou attaque : redémarrer le conteneur, bloquer l'adresse source sur Traefik.

## Après l'incident

Si cela se répète en charge normale, revoir le dimensionnement (phase 10).
