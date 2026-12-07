# BudgetErreurConsommationLente

> **Sévérité** : warning · **Domaine** : application · **Règle** : [`observability/prometheus/experience.rules.yml`](../../observability/prometheus/experience.rules.yml) · **Où regarder** : Grafana « Expérience utilisateur »

## Ce que signifie l'alerte

Le parcours synthétique échoue plus de 6 fois plus vite que le SLO ne le permet, sur 6 h ET sur 30 min : dégradation durable mais partielle.

## Impact

Une fraction des utilisateurs échoue régulièrement ; 5 % du budget part en 6 h.

## Diagnostic

1. Même diagnostic que `BudgetErreurConsommationRapide`, en cherchant une cause intermittente (saturation périodique, mémoire).

## Remédiation

- Corriger dans la journée.

## Après l'incident

Consigner la cause et l'action dans l'issue (alertes critical) ou dans le journal d'exploitation.
