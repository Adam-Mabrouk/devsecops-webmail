# MemoireConteneurSaturationPrevue

> **Sévérité** : warning · **Domaine** : infrastructure · **Règle** : [`observability/prometheus/anomalies.rules.yml`](../../observability/prometheus/anomalies.rules.yml) · **Où regarder** : Grafana « Infrastructure » (Prévision)

## Ce que signifie l'alerte

La mémoire d'un conteneur, déjà au-delà de 60 % de sa limite, atteindra la limite dans moins de 2 h au rythme de la dernière heure.

## Impact

OOM à venir : arrêt brutal du service.

## Diagnostic

1. Courbe de projection (tableau Infrastructure).
2. Usage légitime (montée en charge) ou fuite ?

## Remédiation

- Redémarrer le conteneur à un moment choisi plutôt que subir l'OOM.
- Relever `mem_limit` si justifié.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
