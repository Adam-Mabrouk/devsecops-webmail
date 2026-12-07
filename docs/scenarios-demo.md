# Scénario de démonstration

Ce document a deux parties :

1. **La démonstration de soutenance** (phase 11) : un scénario de bout en bout en 15 minutes,
   guidé par `scripts/demo_soutenance.py`, avec les checklists, le déroulé minute par minute,
   le plan B et la remise à zéro.
2. **Les démonstrations par phase** (phases 5 à 10 bis), rejouables séparément.

Soutenance : **mercredi 9 décembre 2026**. Aucune exception de `security/exceptions.yml`
n'expire avant cette date. La première échéance est le 2027-01-03 (`libxml2-critique`), puis
2027-03-04 (High) et 2027-06-02 (`csp-roundcube`). La gate de `main` sera donc verte le jour J,
y compris après l'exécution planifiée du lundi 7 décembre.

---

# Partie 1 — Démonstration de soutenance (15 minutes)

## Le scénario

Un développeur ajoute à Roundcube un plugin, `annuaire_demo` (recherche dans le carnet
d'adresses), avec deux failles volontaires, marquées `DEMO VULNERABLE` :

| Faille | Ligne | Outil qui la détecte | Sévérité (gate) |
|---|---|---|---|
| Injection SQL (CWE-89) : la saisie `_q` est concaténée dans la requête | `name LIKE '%" . $terme . "%'` | Semgrep, règle maison `roundcube-sqli-entree-utilisateur` | Critical (CVSS 9.0) |
| Clé d'API codée en dur (CWE-798) | `const ANNUAIRE_API_KEY = '…'` | Gitleaks, règle `generic-api-key` | Critical (un secret l'est toujours) |

Les modèles sont dans `demo/phase11/` (extension `.modele` : ni analysés ni déployés depuis
`main`). `scripts/demo_plugin.py` crée les branches à partir de `origin/main`. La clé factice
est tirée au hasard à chaque démonstration et vérifiée localement avec Gitleaks : aucune valeur
n'est écrite dans `main`.

**Pourquoi la correction passe par une nouvelle branche.** Gitleaks analyse l'historique de
**toutes** les branches (`fetch-depth: 0`). Un commit correctif sur `demo-vulnerabilite`
laisserait la clé dans l'historique : la pipeline resterait rouge, et toutes les autres PR le
seraient aussi tant que la branche existe. C'est d'ailleurs le bon réflexe : une clé publiée est
compromise. On la **révoque**, on ferme la PR, on supprime la branche et on repart d'une branche
propre, `demo-correction`.

## Les deux modes de `scripts/demo_soutenance.py`

| Mode | Commande | Durée | Principe |
|---|---|---|---|
| rapide (soutenance) | `python scripts/demo_soutenance.py --preparer` (1 h avant), puis `python scripts/demo_soutenance.py` | 15 min | La PR vulnérable et sa pipeline rouge sont prêtes. La correction est poussée en direct. Pendant les ~5 min de sa pipeline, on montre DefectDojo, l'alerte e-mail et la charge k6. |
| complet | `python scripts/demo_soutenance.py --mode complet` | ~40 min | Ordre du scénario, chaque pipeline attendue en direct (dont la chaîne de `main` jusqu'au déploiement). |

Chaque étape exécute son action, affiche **À MONTRER** (et ouvre les URL dans le navigateur)
puis **À DIRE** (la phrase pour le jury), et attend Entrée. Autres options :

- `--etape N` reprend à l'étape N, l'état étant conservé dans `reports/demo/etat.json` ;
- `--liste` affiche le plan sans rien exécuter ;
- `--sans-navigateur` n'ouvre pas les URL ;
- `--simuler` lance une répétition chronométrée.

La durée de chaque étape est enregistrée dans `reports/demo/chrono-*.md`.

## Checklist de la veille (mardi 8 décembre)

- [ ] `git switch main` puis `git pull` : la remise à zéro a été fusionnée (`main` ne contient pas `app/plugins/annuaire_demo`).
- [ ] Les quatre piles démarrées, dans l'ordre : `docker compose -f docker-compose.app.yml up -d`, puis `observability`, `security`, `deploiement`.
- [ ] `python scripts/remise_a_zero_demo.py --sans-main` : rien d'ouvert sur GitHub, DefectDojo à l'état de `main`, boîte `alertes@` vide, tout UP, relevé RAM/CPU vert.
- [ ] `gh auth status` : connecté. `.env` complet (`GITHUB_TOKEN`, `DD_ADMIN_PASSWORD`, `ALERT_MAILBOX_PASSWORD`, `TEST_USER_*`).
- [ ] Une répétition complète : `--preparer`, puis la démonstration avec Entrée, puis `remise_a_zero_demo.py` (≈ 15 min pour la PR de retrait). Compter 1 h en tout.
- [ ] Navigateur : onglets connectés et ouverts à l'avance sur GitHub (compte du dépôt), Grafana (admin), DefectDojo (admin) et Roundcube (`alertes@webmail.local`). Zoom 125 % pour le vidéoprojecteur.
- [ ] Plan B prêt : `docs/captures/` copié sur une clé USB, avec `docs/rapport.pdf` et `docs/guide-soutenance.md`.
- [ ] Veille Windows désactivée sur secteur : une veille fige Docker.

## Checklist 1 heure avant

- [ ] Brancher le secteur et fermer les applications gourmandes. Pendant la répétition, l'hôte était à **86 % de RAM** (27,4 Gio sur 31,8) avec k6 en cours ; la VM Docker, elle, n'en utilisait que 24 %.
- [ ] `python scripts/demo_soutenance.py --liste` : le plan s'affiche.
- [ ] `python scripts/demo_soutenance.py --preparer` (≈ 5 min) : PR vulnérable ouverte, pipeline rouge, import DefectDojo, fusion `BLOCKED`. L'e-mail « Nouvelle vulnérabilité critique » arrive dans la minute.
- [ ] Vérifier dans Roundcube (`alertes@`) que l'e-mail est là, et dans Grafana → Sécurité : 2 Critical (gitleaks, semgrep).
- [ ] Ne plus rien pousser sur GitHub jusqu'à la démonstration (la branche vulnérable rend rouge toute autre PR).
- [ ] Terminal en plein écran, police agrandie ; lancer `python scripts/demo_soutenance.py` seulement devant le jury.

## Déroulé minute par minute (mode rapide)

Durées mesurées lors de la répétition du 7 décembre 2026 (`docs/chrono-repetition-20261207.md`,
`--simuler`, temps de parole compris) : **15 min 01 s**.

| Min | Étape | À montrer (URL) | Ce qui se passe en coulisse |
|---|---|---|---|
| 0:00 | 1. Tout est UP | Terminal (4 piles, 7 interfaces, 24 cibles Prometheus) ; Grafana http://127.0.0.1:3000 | — |
| 1:00 | 2. Plugin vulnérable poussé | https://github.com/Adam-Mabrouk/devsecops-webmail/blob/demo-vulnerabilite/app/plugins/annuaire_demo/annuaire_demo.php | — |
| 2:15 | 3. Pull request | PR « DEMO VULNERABLE » (numéro affiché) | — |
| 2:45 | 4. Pipeline rouge | Exécution « Sécurité » (Job Summary : 2 Critical) ; onglet *Files changed* (annotations) | — |
| 4:15 | 5. Fusion bloquée | Bas de la PR : « Merging is blocked » | — |
| 5:00 | 6. Correction | Terminal (diff) ; nouvelle PR de correction | PR vulnérable fermée, branche supprimée ; **la pipeline de la correction démarre (~5 min)** |
| 6:15 | 7. DefectDojo et Grafana | http://127.0.0.1:8081/finding/open ; http://127.0.0.1:3000/d/dsw-securite | pipeline de la correction |
| 7:30 | 8. Alerte e-mail | Roundcube http://localhost:8080 (boîte `alertes@`) ; Alertmanager http://127.0.0.1:9093 | pipeline de la correction |
| 8:30 | 9. k6 lancé | Terminal ; http://127.0.0.1:3000/d/dsw-k6 | **k6 « charge » (20 VU, 5 min)** |
| 9:00 | 10. CPU, RAM, temps de réponse | http://127.0.0.1:3000/d/dsw-k6, `/d/dsw-infrastructure`, `/d/dsw-application` | k6 ; pipeline terminée vers 10:30 |
| 11:00 | 11. Pipeline verte | PR de correction : tous les checks verts | — |
| 11:45 | 12. Fusion | https://github.com/Adam-Mabrouk/devsecops-webmail/actions | **chaîne de `main` : Sécurité 2 min 18 s → DAST 4 min 45 s → Publication 1 min 15 s** |
| 12:15 | 13. DAST ZAP | Exécution « Déploiement et DAST » **de la PR de correction** (même code), Job Summary de la gate DAST | chaîne de `main` |
| 13:15 | 14. Agent de déploiement | Actions (chaîne en cours) ; journal de l'agent (déploiement précédent : signature, sondes 6/6) ; annotation violette dans Grafana → Application | chaîne de `main` |
| 14:30 | 15. Conclusion | http://127.0.0.1:3000/d/dsw-securite | — |
| ~18:00 | (questions du jury) | `python scripts/demo_soutenance.py --etape 14` : déploiement de **ce** commit | l'agent déploie ~8 min après la fusion ; sondes 6/6. DefectDojo clôture les 2 Critical, e-mail `[RÉSOLU]` |

Dans le mode rapide, le déploiement montré à l'étape 14 est le **précédent**. Celui de la
correction arrive environ 10 minutes après la fusion, pendant les questions. On le montre en
relançant l'étape 14 : `--etape 14` relit l'état et affiche le journal de l'agent.

## Plan B

| Problème | Signe | Plan B |
|---|---|---|
| Internet lent ou GitHub indisponible | `gh` échoue ou les pages GitHub ne chargent pas ; le script affiche « Plan B : montrer la capture prête » | Montrer les vraies captures de la répétition : 68 (checks rouges), 69 (code scanning), **21 (fusion bloquée)**, 70 (correction verte), 71 (chaîne `main`), 27 et 28 (DAST). Les étapes locales (DefectDojo, alerte, k6, Grafana) ne dépendent pas d'Internet. |
| La pipeline de la correction est en retard à l'étape 11 | `… checks obligatoires de la PR` tourne encore | Continuer à commenter Grafana (le k6 tourne encore). Si c'est trop long, passer à `--etape 13` (DAST de la répétition, capture 27), puis revenir à `--etape 11` à la fin. |
| Le registre ghcr.io est injoignable depuis l'agent | Journal : `registre illisible : … Name or service not known` (vécu pendant la répétition : ~10 min de coupure DNS) | Rien à faire : l'agent réessaie chaque minute et déploie dès que le DNS répond. Montrer le déploiement précédent et la capture 58. |
| Un service est DOWN à l'étape 1 | ✘ dans le tableau | `docker compose -f <pile> up -d` ; GreenMail en défaut : `docker compose -f docker-compose.app.yml restart mailserver` |
| L'e-mail d'alerte n'est pas arrivé | Boîte `alertes@` vide | Capture 74 ; ou Alertmanager http://127.0.0.1:9093 (l'alerte y est) |
| k6 ne démarre pas | `reports/demo/k6-charge.log` | Captures 75 à 77 (k6 de la répétition) |
| Le script s'interrompt | Exception affichée | `python scripts/demo_soutenance.py --etape N` reprend à l'étape N |

## Remise à zéro (pour rejouer)

```
python scripts/remise_a_zero_demo.py
```

1. Ferme les PR ouvertes des branches `demo-vulnerabilite` et `demo-correction`, et supprime ces branches (distantes et locales).
2. Si le plugin a été fusionné dans `main`, ouvre la PR « Remise à zéro de la démonstration »
   (branche `demo-remise-a-zero`), attend les trois checks obligatoires puis la fusionne
   (≈ 7 min). La chaîne de `main` redéploie ensuite l'image sans le plugin (≈ 10 min).
3. Réimporte dans DefectDojo les dernières exécutions de `main` : vulnérabilités de la démo clôturées.
4. Vide la boîte `alertes@`.
5. Archive `reports/demo/etat.json`.
6. Vérifie que tout est UP, puis relève la RAM et le CPU de tous les conteneurs. Le verdict est
   rendu par rapport aux seuils des alertes (RAM < 85 % de la VM Docker, CPU < 80 %), avec la
   mémoire de l'hôte Windows.

Options :

- `--sans-main` : ne touche pas à `main` (par exemple, la veille si rien n'a été fusionné) ;
- `--sans-attendre` : ouvre la PR de retrait sans la fusionner ;
- `--ressources-seulement --duree 300` : relevé seul, par exemple pendant un k6.

Ressources mesurées (7 décembre 2026, 28 conteneurs, 8 cœurs, VM Docker 15,5 Gio) :

| Situation | RAM conteneurs | CPU max | Hôte Windows |
|---|---|---|---|
| Au repos | 3,4 Gio (22 %) | 27 % de 800 % (3 %) | 25,4 / 31,8 Gio (80 %) |
| Pendant le k6 « charge » de la démo | 3,6 Gio (24 %) | 487 % de 800 % (61 %) | 27,4 / 31,8 Gio (86 %) |

La machine tient. Le point à surveiller est la mémoire de l'**hôte** : il faut fermer les autres
applications avant la soutenance.

---

# Partie 2 — Démonstrations par phase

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
