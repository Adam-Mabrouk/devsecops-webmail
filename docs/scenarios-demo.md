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

## Démonstration DefectDojo (phase 9)

Prérequis : les trois piles démarrées, `python scripts/sync_defectdojo.py` déjà lancé une fois.

| Étape | Action | Ce qu'on observe |
|---|---|---|
| 1 | Sur une branche de démonstration, ajouter `demo/phase9/requirements.txt` avec `pyyaml==5.3.1` (fichier marqué `DEMO VULNERABLE`), commit, push | « Sécurité » s'exécute sur la branche |
| 2 | `gh run list --branch <branche>` puis `gh run view <id>` | Trivy fs : `critical=1`, **gate bloquée** |
| 3 | `python scripts/sync_defectdojo.py --run-securite <id>` | « Trivy fs : nouveaux 1 » ; Critical 1 |
| 4 | DefectDojo (http://127.0.0.1:8081) → Webmail Roundcube → Constatations | CVE-2020-14343 en tête |
| 5 | Grafana → tableau de bord Sécurité (≈ 1 min) | Vulnérabilités critiques : 1 ; alerte `VulnerabiliteCritique` en cours |
| 6 | Boîte `alertes@` dans Roundcube | « [ALERTE CRITICAL] Nouvelle vulnérabilité critique » |
| 7 | `python scripts/sync_defectdojo.py` (retour à l'état de `main`) | « clôturés 1 », 0 Critical, e-mail « [RÉSOLU] » |
| 8 | `python scripts/captures.py --sans-trafic --seulement defectdojo` (pendant l'étape 6), puis `--seulement correction` | Captures 31 à 36 |

La branche de démonstration n'est jamais fusionnée : la protection de `main` l'en empêcherait de toute façon (gate rouge).

## Démonstration des tests de charge (phase 10)

Prérequis : piles app et observability démarrées, `.env` complet. Prévoir environ 35 min pour les quatre profils.

| Étape | Action | Ce qu'on observe |
|---|---|---|
| 1 | `python scripts/test_charge.py smoke` | 1 VU, 1 min : 8/8 checks, p95 ≈ 400 ms, seuils ✓ |
| 2 | Grafana → « Tests de charge k6 », choisir l'exécution | VU, débit, p50/p95/p99, e-mails envoyés |
| 3 | `python scripts/test_charge.py charge` | 20 VU : seuils respectés (p95 ≈ 600 ms) |
| 4 | `python scripts/test_charge.py stress` | Rupture vers 60 VU : p95 > 10 s, GreenMail à 100 % d'un cœur, puis « too many clients » (PostgreSQL), checks ≈ 53 %, alertes CPU, mémoire, latence |
| 5 | Pendant le stress : tableau Infrastructure, rangée « Parcours web pendant les tests » | CPU et mémoire de Roundcube, PostgreSQL, GreenMail, avec les VU |
| 6 | Après le stress : `python -c "import imaplib; i=imaplib.IMAP4('127.0.0.1',3143); i.capability()"` | Si GreenMail est à court de mémoire : session coupée ; alerte `ServeurMailIndisponible` |
| 7 | `docker compose -f docker-compose.app.yml restart mailserver` | Alerte résolue (les e-mails de GreenMail, en mémoire, sont perdus) |
| 8 | `python scripts/test_charge.py pic` | 150 VU en 10 s : p95 > 1 s (alerte `LatenceP95Elevee`, e-mail), retour à la normale après |
| 9 | `python scripts/test_charge.py --analyser <testid>` | Tableau des résultats (global et par palier), `load-tests/k6/results/<testid>-analyse.md` |
| 10 | `python scripts/captures.py --sans-trafic --seulement k6` (puis `alerte-mail`, `mail-latence` au bon moment) | Captures 37 à 45 |

En CI : job « Test de charge k6 (smoke) » de `deploy-dast.yml` (Job Summary et artefact `k6-smoke`).

## Démonstration de la phase 10 bis (livraison continue, expérience utilisateur, incidents)

Prérequis : les quatre piles démarrées (app, observability, security, deploiement), `GITHUB_TOKEN` et `SYNTHETIQUE_PASSWORD` dans `.env`.

| Étape | Action | Ce qu'on observe |
|---|---|---|
| 1 | Fusionner une PR (checks « Security gate » et « Tests » verts) | `gh run list` : Sécurité → Déploiement et DAST → Publication de l'image, enchaînés automatiquement |
| 2 | `docker compose -f docker-compose.deploiement.yml logs -f agent-deploiement` | Nouvelle empreinte, signature valide, déploiement, « sondes 6/6 → santé OK » ; annotation violette dans Grafana |
| 3 | `gh workflow run publication.yml --ref main -f variante=demo-cassee` | Image signée mais cassée : sondes 0/6, **RETOUR ARRIÈRE**, alerte `DeploiementAnnule` ; issue `WebmailPageErreur` ouverte puis fermée |
| 4 | Grafana → « Expérience utilisateur » | Durée de chaque étape, Apdex, budget d'erreur |
| 5 | `docker compose -f docker-compose.app.yml stop roundcube`, attendre ~3 min | E-mails critical avec le bouton « Procédure (runbook) » ; issues GitHub `incident` (`gh issue list --label incident`) |
| 6 | `docker compose -f docker-compose.app.yml start roundcube` | E-mails `[RÉSOLU]`, issues commentées puis fermées automatiquement (~5 min) |
| 7 | `python scripts/captures.py --sans-trafic --seulement livraison,experience,anomalies,mail-runbook --depuis <ms> --jusqua <ms>` puis `python scripts/captures_github.py --phase10bis <exécution> --issue <n> --run-tests <exécution>` | Captures 56 à 67 |

Après la démonstration, l'étiquette `main` du registre pointe sur l'image cassée (refusée par l'agent, sur liste noire) jusqu'à la prochaine publication normale.

Tests en local : `python -m pytest tests` ; test fonctionnel : définir `WEBMAIL_URL=http://localhost:8080`, `WEBMAIL_UTILISATEUR`, `WEBMAIL_MOT_DE_PASSE`, puis `python -m pytest tests/fonctionnel`.
