# Conformité au cahier des charges

Chaque exigence du cahier des charges, avec le fichier qui la réalise ou la prouve et la capture correspondante (`docs/captures/NN-*.png`, légendées dans `docs/rapport.md`).

**Légende**

| Marque | Signification |
|---|---|
| ✅ | couvert et démontré |
| 🟡 | couvert en partie (le manque est précisé) |
| ❌ | non couvert |

Les pages GitHub réservées aux utilisateurs connectés (14, 19, 20, 21, 22, 28, 30) sont de vraies captures, prises connecté (`scripts/captures_github.py --connecte`). La 67 est une reconstitution à partir de l'API.

Mise à jour : phase 12 (7 décembre 2026).

---

## 1. Objectif général : les 7 capacités attendues

| # | Exigence | Preuve (fichiers) | Captures | État |
|---|---|---|---|---|
| 0 | Plateforme intégrée de sécurisation et de supervision, s'appuyant sur une chaîne CI/CD | `.github/workflows/security.yml` → `deploy-dast.yml` → `publication.yml` (enchaînés par `workflow_run`), `deploiement/agent.py` (déploiement continu) ; réseau commun `webmail-net` ; `docs/architecture.md` | 13, 27, 56, 58, 59 | ✅ |
| 1 | Automatiser les contrôles de sécurité durant le cycle de développement | `security.yml` (à chaque push, PR et chaque lundi) : Gitleaks, Semgrep, Trivy fs/image, job **Tests**, security gate ; `deploy-dast.yml` (ZAP) | 13, 14, 27, 66 | ✅ |
| 2 | Détecter les vulnérabilités dans le code source, les dépendances et l'application déployée | Code : Semgrep (`security/semgrep/regles/`, code amont Roundcube en informatif). Dépendances : Trivy fs + image. Application déployée : ZAP (`security/zap/automation.yaml`) | 13, 18, 23, 29, 32 | ✅ |
| 3 | Surveiller en continu le fonctionnement après déploiement | Sondes blackbox (`observability/blackbox/blackbox.yml`) ; parcours synthétique toutes les minutes (`load-tests/k6/synthetique.js`) ; contrôle de santé de l'agent après chaque déploiement | 06, 59, 60 | ✅ |
| 4 | Collecter et analyser les métriques techniques et applicatives | `observability/prometheus/prometheus.yml` : Traefik, cAdvisor, node_exporter, blackbox, JVM GreenMail, Tempo, k6, sécurité ; règles d'enregistrement | 01, 05, 06 | ✅ |
| 5 | Mesurer l'expérience utilisateur et les performances | Parcours synthétique, Apdex, SLO 99 % et budget d'erreur (`observability/prometheus/experience.rules.yml`) ; tests de charge k6 (`load-tests/k6/scenario.js`, `scripts/test_charge.py`) | 60, 39–42, 46, 47 | ✅ |
| 6 | Détecter les anomalies et générer des alertes en cas d'incident | Seuils fixes (`alert.rules.yml`) ; référence dynamique et `predict_linear` (`anomalies.rules.yml`) ; Alertmanager → e-mail + issue GitHub (`observability/incidents-github/`) ; runbooks (`docs/runbooks/`) | 08, 09, 11, 61, 62, 63, 64, 65 | ✅ |
| 7 | Politiques de blocage et de gestion des risques selon la criticité | `security/policy.yml` (Critical → blocage, High > 3 → blocage, Medium → avertissement ; profil DAST plus strict) ; `security/exceptions.yml` (risques acceptés, datés, avec expiration) ; `scripts/security_gate.py` ; protection de `main` (checks obligatoires « Security gate », « Security gate DAST (ZAP) » et « Tests ») | 16, 17, 19, 21, 22, 67 | ✅ |

## 2. Application cible

| Exigence | Preuve | Captures | État |
|---|---|---|---|
| Webmail existant (Roundcube) | `app/Dockerfile` (image officielle épinglée, durcie), `app/config/custom.inc.php`, `docker-compose.app.yml` (Traefik, Roundcube, PostgreSQL, GreenMail SMTP/IMAP) | 06, 11 | ✅ |

## 3. Architecture fonctionnelle : les 3 blocs

| # | Bloc | Preuve | Captures | État |
|---|---|---|---|---|
| 1 | Développement et gestion du code source : SAST, DAST, SCA, secrets, **tests automatisés**, **containerisation**, **déploiement** | SAST/SCA/secrets : `security.yml`. DAST : `deploy-dast.yml`. Tests : job « Tests » (`tests/`, promtool, amtool, règles Semgrep, test fonctionnel). Containerisation : `app/Dockerfile`, image construite une fois, analysée par Trivy, signée (cosign) et publiée sur ghcr.io (`publication.yml`). Déploiement : agent en mode pull (`deploiement/agent.py`, `docker-compose.deploiement.yml`) avec retour arrière automatique | 13, 27, 56, 57, 58, 66 | ✅ |
| 2 | Application en production de test : métriques, logs, traces | Métriques (Prometheus), logs (Alloy → Loki, journaux d'accès JSON de Traefik), traces (Traefik → OTel Collector → Tempo) | 01, 02, 03, 04 | ✅ |
| 3 | Analyse, visualisation et alerting : dashboard, détection d'anomalies, rapports | 5 tableaux Grafana générés (`scripts/generer_dashboards.py`) ; `anomalies.rules.yml` ; rapports de chaque outil (artefacts SARIF/JSON/HTML, DefectDojo, Job Summary, `load-tests/k6/results/*-analyse.md`) | 05–07, 31–33, 60–62 | ✅ |
| — | Chaîne déclenchée automatiquement lors des commits, des pull requests et des mises à jour de `main` | `on: push` (toute branche), `pull_request` (vers `main`), `workflow_run` (DAST, puis publication après un succès sur `main`), `schedule` (lundi) | 13, 16, 17, 27, 56 | ✅ |
| — | Les deux parties intégrées dans une architecture commune | Un réseau, un Grafana, un Prometheus, un Alertmanager pour la sécurité **et** l'observabilité : les vulnérabilités (DefectDojo → `security-exporter`) et l'état des pipelines sont des métriques ; la même chaîne d'alertes notifie « vulnérabilité critique » et « webmail indisponible » ; le déploiement n'a lieu qu'après la gate et la DAST, et il est vérifié par les sondes | 10, 33, 34, 58, 59 | ✅ |

## 4. Besoins fonctionnels : les 12 besoins

| # | Besoin | Preuve | Captures | État |
|---|---|---|---|---|
| 1 | Intégration avec le dépôt de code source | GitHub + GitHub Actions ; SARIF dans l'onglet Security (code scanning) ; protection de `main` (checks obligatoires) ; issues d'incident ; paquet ghcr.io lié au dépôt | 13, 18, 20, 22, 57, 65 | ✅ |
| 2 | SAST | Semgrep (`p/php`, `p/owasp-top-ten`, `p/secrets` + règles maison `security/semgrep/regles/roundcube-php.yml`, testées) | 13, 14 | ✅ |
| 3 | SCA | Trivy fs (dépendances, Dockerfile) et Trivy image (paquets de l'image) | 14, 32 | ✅ |
| 4 | Détection des secrets | Gitleaks (`security/gitleaks.toml`, règle dédiée à la clé DES de Roundcube) ; démonstration PR #3 | 16–19 | ✅ |
| 5 | DAST | OWASP ZAP baseline + scan authentifié (`security/zap/automation.yaml`, `scripts/zap_session.py`), gate DAST | 23–30 | ✅ |
| 6 | Gestion des vulnérabilités et des risques | DefectDojo (`docker-compose.security.yml`), synchronisation automatique toutes les 5 min (`scripts/sync_defectdojo.py --boucle`, conteneur `defectdojo-sync`), exceptions datées (`security/exceptions.yml`), alerte d'expiration | 31–36 | ✅ |
| 7 | Règles de décision automatiques | `security/policy.yml` + `scripts/security_gate.py` (CI) ; agent de déploiement : signature cosign obligatoire, sondes 5/6, retour arrière, liste noire des versions refusées | 16, 19, 59 | ✅ |
| 8 | Supervision de l'infrastructure | node_exporter, cAdvisor, JVM GreenMail ; tableau Infrastructure ; prévisions `predict_linear` | 05, 41, 44, 62 | ✅ |
| 9 | Monitoring applicatif | Traefik (RED : débit, erreurs, durée), sondes de contenu, connexions Roundcube (succès/échec), traces ; parcours synthétique, Apdex, SLO | 06, 40, 48, 60 | ✅ |
| 10 | Centralisation et analyse des logs | Alloy → Loki (tous les conteneurs, via docker-socket-proxy en lecture seule) ; règle Loki de force brute ; journaux dans les tableaux | 02, 24 | ✅ |
| 11 | Tableaux de bord de supervision | Infrastructure, Application, Sécurité, Tests de charge, **Expérience utilisateur** (générés, jamais modifiés à la main ; un test vérifie que les JSON correspondent au générateur) | 05–07, 39, 60 | ✅ |
| 12 | Alerting et gestion des incidents | 30 alertes (seuils fixes, référence dynamique, prévisions, SLO) ; Alertmanager (regroupement, inhibitions) ; e-mails avec lien vers le runbook ; issue GitHub ouverte et fermée automatiquement pour chaque alerte critical ; 30 runbooks | 08, 09, 11, 12, 52, 63–65 | ✅ |
| — | Les deux modules dans un environnement cohérent et automatisé | Voir le bloc « architecture commune » | | ✅ |

## 5. Scénario de validation : les 10 étapes

| # | Étape | Preuve | Captures | État |
|---|---|---|---|---|
| 1 | Introduire volontairement une vulnérabilité dans le code source du webmail | **Phase 11** : plugin Roundcube `annuaire_demo` avec injection SQL et clé d'API en dur (`demo/phase11/`, `scripts/demo_plugin.py`, PR #21), exploitation vérifiée. Avant : secret factice (PR #3), dépendance `pyyaml==5.3.1` (phase 9), image cassée (phase 10 bis). Tous marqués `DEMO VULNERABLE` | 18, 32, 68, 69 | ✅ |
| 2 | Effectuer un commit | Branches `demo-vulnerabilite`, `demo-correction` (phase 11) ; avant : `test-blocage`, `demo/phase9` | 16, 68 | ✅ |
| 3 | Déclencher automatiquement la pipeline | `on: push` / `pull_request` | 16, 17 | ✅ |
| 4 | Exécuter l'analyse SAST | Job Semgrep de chaque exécution ; phase 11 : règle maison `roundcube-sqli-entree-utilisateur` sur le plugin | 13, 16, 69 | ✅ |
| 5 | Détecter et classifier la vulnérabilité | Sévérités normalisées (`security_gate.py`) : secret → Critical, CVE → Critical, Semgrep → selon CVSS ; mêmes sévérités dans DefectDojo depuis la phase 11 ; SARIF dans code scanning | 18, 19, 32, 72 | ✅ |
| 6 | Générer un rapport et appliquer la politique de blocage | Job Summary, artefacts, PR bloquée (check obligatoire rouge, fusion `BLOCKED`) | 16, 17, 19, 21, 68 | ✅ |
| 7 | Déployer l'application dans un environnement de test | Dans le runner (`deploy-dast.yml`, `scripts/env_ephemere.sh`) ; sur le PC par l'agent (`deploiement/agent.py`) ; phase 11 : correction déployée par l'agent (sondes 6/6) | 27, 58, 71 | ✅ |
| 8 | Scan DAST avec OWASP ZAP | `deploy-dast.yml` | 23, 27–29 | ✅ |
| 9 | Déployer le webmail et générer une charge (k6) | `scripts/test_charge.py` (smoke, charge, stress, pic, stresscourt) ; smoke k6 en CI ; k6 « charge » pendant la démonstration | 37, 38, 50, 75 | ✅ |
| 10 | Observer CPU, RAM et temps de réponse dans Grafana | Tableaux Tests de charge, Application, Infrastructure pendant les tests | 39–42, 46, 47, 53, 54, 75–77 | ✅ |

**Parcours de bout en bout (phase 11).** Les 10 étapes ont été jouées en une seule séquence
le 7 décembre 2026 avec `scripts/demo_soutenance.py`, en 15 min 01 s :

- détection par Semgrep (injection SQL) et par Gitleaks (clé) ;
- blocage de la PR #21 ;
- correction (PR #22), chaîne de `main`, ZAP, déploiement par l'agent ;
- k6, Grafana, alerte e-mail, DefectDojo.

Voir `docs/rapport.md`, phase 11, et `docs/scenarios-demo.md`.

## 6. Livrables : les 8 livrables

| # | Livrable | Preuve | État |
|---|---|---|---|
| 1 | Architecture technique (+ justification) | `docs/architecture.md` (schéma Mermaid, justification des choix), `docs/rapport.md` § 3 (schéma complet, justification de chaque outil et alternatives écartées) | ✅ |
| 2 | Fichiers de configuration des pipelines et intégration des outils | `.github/workflows/*.yml`, `scripts/security_gate.py`, `scripts/sync_defectdojo.py`, `scripts/zap_sarif.py` | ✅ |
| 3 | Configuration SAST, DAST, SCA, Secret Scanning | `security/` (semgrep, zap, gitleaks.toml, policy.yml, exceptions.yml), `.semgrepignore` | ✅ |
| 4 | Configuration des collecteurs, métriques, logs et traces | `observability/` (prometheus, alloy, loki, tempo, otel-collector, blackbox), `traefik/` | ✅ |
| 5 | Tableaux de bord de sécurité, disponibilité et performances | `observability/grafana/dashboards/*.json` (générés), captures 05–07, 39, 60 | ✅ |
| 6 | Règles de déclenchement et démonstration des notifications | `observability/prometheus/*.rules.yml` (+ tests), `observability/alertmanager/`, `docs/runbooks/` ; e-mails (11, 12, 34, 36, 45, 49, 55, 63) ; issues GitHub (64, 65) | ✅ |
| 7 | Documentation de l'architecture, des choix, des configurations et des résultats | `docs/architecture.md`, `docs/configurations.md`, `docs/resultats.md`, `docs/rapport.md` (+ `rapport.docx`, `rapport.pdf`), `docs/guide-soutenance.md`, `docs/scenarios-demo.md`, `README.md` | ✅ |
| 8 | Présentation pratique des scénarios de validation | `docs/scenarios-demo.md` (déroulé de soutenance en 15 min, checklists, plan B), `scripts/demo_soutenance.py`, `scripts/remise_a_zero_demo.py` ; répétition chronométrée | 🟡 |

- **Livrable 7 (✅, phase 12).** Rapport consolidé et restructuré (titre, sommaire, problématique, architecture, phases, résultats chiffrés, conformité, limites, conclusion), versions Word et PDF générées et contrôlées par `scripts/generer_rapport.py`, guide de soutenance, README vérifié.
- **Livrable 8 (🟡).** La démonstration en direct est prête, guidée et répétée (15 min). Reste le support de présentation (diapositives), hors dépôt.

---

## 7. Ce qui reste non couvert ou fragile

| Sujet | Constat | Suite proposée |
|---|---|---|
| Présentation (livrable 8) | Support de diapositives hors dépôt | À préparer à partir de `docs/rapport.md` et de `docs/guide-soutenance.md` |
| Mémoire de l'hôte | Pendant la répétition, l'hôte Windows était à 86 % de RAM avec les 4 piles et un k6 (la VM Docker n'en utilisait que 24 %) | Fermer les autres applications avant la soutenance (checklist de `scenarios-demo.md`) |
| Dépendance au réseau | Coupure DNS de ~10 min vers ghcr.io pendant la répétition : le déploiement a attendu | L'agent réessaie seul ; plan B avec les captures de la répétition |
| SLO 99 % sur 30 jours | Le parcours synthétique ne tourne que depuis la phase 10 bis : le SLI « 30 jours » couvre quelques heures, dont les pannes provoquées pour les démonstrations (budget négatif, capture 60) | Valeur significative après plusieurs jours de fonctionnement ; remise à zéro possible en supprimant les séries `k6_synthetique_*` |
| Référence « même heure » | `offset 1d` et `offset 1w` : la comparaison n'a de sens qu'après 1 jour (puis 1 semaine) d'historique | Rien à faire : la règle se complète d'elle-même |
| Canal d'alerte | Les e-mails passent par le serveur mail surveillé (GreenMail) ; l'issue GitHub est désormais le second canal, mais elle ne couvre que les alertes critical | Webhook Discord/Slack en option |
| Agent de déploiement | Il pilote Docker via un proxy qui autorise les POST (création et démarrage de conteneurs) : un agent compromis pourrait lancer des conteneurs. Risque accepté et documenté (`docker-compose.deploiement.yml`) : réseau interne, `exec` et `build` interdits, signature cosign obligatoire | En production : runner dédié ou orchestrateur (Kubernetes + Argo CD) |
| Jeton GitHub local | `GITHUB_TOKEN` dans `.env` (jamais commité) : synchronisation DefectDojo et issues d'incident | Remplacer par un jeton à granularité fine limité à ce dépôt (Actions : lecture, Issues : lecture/écriture) |
| Sortie k6 `experimental-prometheus-rw` | Signalée « dépréciée, retirée dans k6 v3 » par k6 2.4 | Suivre la sortie OpenTelemetry de k6 à la prochaine montée de version |
