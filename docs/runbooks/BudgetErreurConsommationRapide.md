# BudgetErreurConsommationRapide

> **Sévérité** : critical · **Domaine** : application · **Règle** : [`observability/prometheus/experience.rules.yml`](../../observability/prometheus/experience.rules.yml) · **Où regarder** : Grafana « Expérience utilisateur »

## Ce que signifie l'alerte

Le parcours synthétique (connexion, boîte, ouverture, envoi) échoue plus de 14,4 fois plus vite que ne le permet le SLO de 99 % sur 30 jours, sur 1 h ET sur 5 min : 2 % du budget mensuel part en une heure.

## Impact

Les utilisateurs ne peuvent plus utiliser le webmail ; le budget mensuel sera épuisé en environ 2 jours.

## Diagnostic

1. Tableau Expérience utilisateur, « Réussite de chaque étape » : quelle étape échoue en premier ?
2. Alertes techniques simultanées (webmail, serveur mail, base).
3. Journaux du parcours : `docker compose -f docker-compose.observability.yml logs --tail 50 parcours-synthetique`.

## Remédiation

- Traiter la cause technique (runbook de l'alerte technique associée).
- Si seul le compte synthétique est en cause (mot de passe changé), corriger `SYNTHETIQUE_PASSWORD`.

## Après l'incident

Noter dans l'issue la part de budget consommée (tuile « Budget d'erreur restant ») ; si le budget est épuisé, geler les déploiements non correctifs.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
