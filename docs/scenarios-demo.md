# Scénario de démonstration

> Rédigé en phase 11.

## Démonstration de l'alerting (phase 5)

Prérequis : les deux piles sont démarrées. Connectez-vous dans Roundcube (http://localhost:8080) avec la boîte `alertes@webmail.local` (mot de passe `ALERT_MAILBOX_PASSWORD` du `.env`).

| Étape | Action | Ce qu'on observe |
|---|---|---|
| 1 | `python scripts/demo_alertes.py bruteforce` : 15 connexions échouées | Tableau de bord Sécurité : la courbe par IP dépasse le seuil de 10. Moins d'une minute plus tard, e-mail « [ALERTE CRITICAL] Force brute sur le webmail — 172.30.0.1 » |
| 2 | `python scripts/demo_alertes.py cpu` : boucle infinie dans Roundcube pendant 6 min | « CPU par conteneur » à 100 % pour roundcube, alerte en attente (jaune) puis en cours. E-mail « [ALERTE WARNING] CPU élevé… » |
| 3 | `python scripts/demo_alertes.py arret` : `docker compose stop roundcube` pendant 2 min 30 | Deux e-mails critiques : « Webmail indisponible » et « Conteneur arrêté ». Le taux de 5xx monte, mais son alerte est inhibée |
| 4 | Fin des pannes (automatique) | Un e-mail « [RÉSOLU] » par alerte, avec la durée de l'incident |

`python scripts/demo_alertes.py tout --vider-boite` enchaîne les trois scénarios sur une boîte vide, en 20 minutes environ. Évitez la mise en veille de la machine pendant la démonstration : elle suspend Docker.

À montrer pendant la démonstration :

- Prometheus → Alerts (http://127.0.0.1:9090/alerts) ;
- Alertmanager (http://127.0.0.1:9093) ;
- le panneau « Alertes actives » des tableaux de bord ;
- la boîte `alertes@` dans Roundcube.

## Démonstration du DAST (phase 8)

| Étape | Action | Ce qu'on observe |
|---|---|---|
| 1 | Lancer le scan ZAP local (commandes du README, section « Analyse dynamique ») | ZAP déroule baseline, exploration connectée, scan actif (≈ 5 min) |
| 2 | Grafana → tableau de bord Sécurité pendant le scan | Connexions échouées par milliers depuis 172.30.0.1, charges d'injection dans « Comptes visés », 4xx Traefik |
| 3 | Boîte `alertes@` dans Roundcube | E-mail « Force brute sur le webmail » (alerte ForceBruteConnexion) |
| 4 | Ouvrir `reports/zap/zap-report.html` | Aucune High ; 3 Medium CSP acceptées (`csp-roundcube`) |
| 5 | `python scripts/security_gate.py --profil dast --rapports <dossier contenant rapport-zap/zap-report.json>` | Décision « autorisée », risques acceptés listés |
| 6 | GitHub → Actions → « Déploiement et DAST » | Même scan dans le runner, Job Summary de la gate DAST, SARIF dans l'onglet Security |
