# Plateforme intégrée DevSecOps + Observabilité pour un Webmail

Projet académique : une plateforme **unique** qui combine :

1. **La sécurité applicative dans la chaîne CI/CD** (GitHub Actions) : SAST (Semgrep), SCA et scan d'images (Trivy), détection de secrets (Gitleaks), DAST (OWASP ZAP), centralisation dans DefectDojo et une politique de blocage automatique.
2. **L'observabilité de l'application déployée** : métriques (Prometheus), logs (Loki), traces (Tempo + OpenTelemetry), tableaux de bord (Grafana), alertes (Alertmanager) et tests de charge (k6).

L'application cible est le webmail **Roundcube**, accompagné d'une base PostgreSQL et d'un serveur mail de test. Tout tourne en local avec `docker compose`.

## Prérequis

- Windows avec **Docker Desktop** (backend WSL2) démarré
- **Git**
- PowerShell

Vérification :

```powershell
git --version
docker --version
docker compose version
docker run --rm hello-world
```

## Démarrage rapide

```powershell
git clone <url-du-depot>
cd devsecops-webmail
Copy-Item .env.example .env   # puis adapter les valeurs
```

### Lancer la plateforme

```powershell
# 1. Application (crée le réseau webmail-net) : Traefik -> Roundcube, PostgreSQL, GreenMail
docker compose -f docker-compose.app.yml up -d --build --wait
# 2. Observabilité (+ parcours synthétique chaque minute, webhook des issues d'incident)
docker compose -f docker-compose.observability.yml up -d --build --wait
# 3. Gestion des vulnérabilités : DefectDojo + exporter de métriques de sécurité (≈ 1,5 Gio de RAM)
docker compose -f docker-compose.security.yml up -d --wait
python scripts/sync_defectdojo.py --init-lecteur   # une fois : compte de l'exporter (jeton écrit dans .env)
docker compose -f docker-compose.security.yml up -d security-exporter
python scripts/sync_defectdojo.py                  # import manuel ; le conteneur defectdojo-sync le fait toutes les 5 min
# 4. Livraison continue : agent qui déploie les images signées publiées sur ghcr.io (retour arrière automatique)
docker compose -f docker-compose.deploiement.yml up -d --build --wait
```

`GITHUB_TOKEN` (`.env` uniquement, jamais dans le dépôt) sert à `defectdojo-sync` (lecture des artefacts) et à `incidents-github` (issues). Jeton recommandé : à granularité fine, limité à ce dépôt, Actions en lecture et Issues en lecture/écriture.

### Tests de charge (k6)

```powershell
python scripts/test_charge.py smoke          # ou charge, stress, pic (plusieurs possibles à la suite)
python scripts/test_charge.py --analyser <testid>   # tableau des résultats, global et par palier
```

k6 tourne dans un conteneur (`grafana/k6`) et envoie ses métriques à Prometheus : tableau de bord Grafana « Tests de charge k6 ». Après un stress, GreenMail peut rester à court de mémoire (alerte `ServeurMailIndisponible`) : `docker compose -f docker-compose.app.yml restart mailserver`. Stress avec la boîte allégée à chaque palier : `python scripts/test_charge.py stress --vider-paliers` (comparaison avant/après : `docs/rapport.md`, phase 10, section 8). Vérification de l'alerting jusqu'à la rupture : `python scripts/test_charge.py stresscourt --vider-paliers`, et `python scripts/verifier_inhibition.py` (inhibition de la force brute pendant une panne IMAP).

| Interface | URL | Identifiants |
|---|---|---|
| Webmail Roundcube (via Traefik) | http://localhost:8080 | `<TEST_USER_LOGIN>@<MAIL_DOMAIN>` / `<TEST_USER_PASSWORD>` (`.env`) |
| Grafana (dossier « DevSecOps Webmail ») | http://127.0.0.1:3000 | `<GRAFANA_ADMIN_USER>` / `<GRAFANA_ADMIN_PASSWORD>` (`.env`) |
| Prometheus | http://127.0.0.1:9090 | — |
| Alertmanager | http://127.0.0.1:9093 | — |
| Boîte des alertes (dans Roundcube) | http://localhost:8080 | `alertes@<MAIL_DOMAIN>` / `<ALERT_MAILBOX_PASSWORD>` (`.env`) |
| Tableau de bord Traefik | http://127.0.0.1:8090/dashboard/ | — |
| Interface Alloy | http://127.0.0.1:12345 | — |
| DefectDojo | http://127.0.0.1:8081 | `<DD_ADMIN_USER>` / `<DD_ADMIN_PASSWORD>` (`.env`) |
| SMTP / IMAP de test | `127.0.0.1:3025` / `127.0.0.1:3143` | utilisateur de test |

Les interfaces d'administration ne sont publiées que sur `127.0.0.1`.

Arrêt : `docker compose -f docker-compose.deploiement.yml down`, `docker compose -f docker-compose.security.yml down`, `docker compose -f docker-compose.observability.yml down`, puis `docker compose -f docker-compose.app.yml down` (ajouter `-v` pour effacer les données).

Les autres fichiers `docker-compose.*.yml` sont ajoutés au fil des phases (voir ci-dessous).

## Arborescence

| Dossier / fichier | Rôle |
|---|---|
| `app/` | Roundcube : Dockerfile, configuration, plugin vulnérable de démonstration |
| `traefik/` | Reverse proxy devant Roundcube : métriques HTTP, traces, logs d'accès JSON |
| `.github/workflows/` | Pipelines CI/CD (`security.yml` avec le job « Tests », `deploy-dast.yml`, `publication.yml`) |
| `demo/phase11/` | Modèles du plugin de démonstration `annuaire_demo` (versions vulnérable et corrigée) |
| `deploiement/` | Agent de déploiement (mode pull, cosign, sondes, retour arrière) et image volontairement cassée de démonstration |
| `tests/` | Tests pytest des scripts et test fonctionnel du webmail (job « Tests ») |
| `security/` | Règles Semgrep, configuration Gitleaks, ZAP et seuils de la politique de blocage |
| `scripts/` | `generer_dashboards.py` (tableaux de bord Grafana), `captures.py` (captures d'écran), `captures_github.py` (captures des pages GitHub Actions et des pull requests), `demo_alertes.py` (démonstration des alertes), `demo_soutenance.py` / `demo_plugin.py` / `remise_a_zero_demo.py` (démonstration de soutenance, phase 11), `security_gate.py` (politique de blocage), puis `upload_defectdojo.py` |
| `observability/` | Prometheus (seuils fixes, expérience utilisateur, anomalies), Alertmanager, webhook `incidents-github`, blackbox, Loki, Alloy, Tempo, OTel Collector, Grafana |
| `load-tests/k6/` | Scénarios de test de charge et parcours synthétique continu |
| `docs/` | Architecture, configurations, scénario de démonstration, résultats, rapport, **conformité au cahier des charges**, runbooks |

## Avancement

| # | Phase | État |
|---|---|---|
| 1 | Initialisation (dépôt, arborescence, README, `.gitignore`) | ✅ |
| 2 | Application (Roundcube + PostgreSQL + mail de test) | ✅ |
| 3 | Pile d'observabilité (+ reverse proxy Traefik) | ✅ |
| 4 | Tableaux de bord (Infrastructure, Application, Sécurité) | ✅ |
| 5 | Alertes (8 règles, e-mails d'alerte et de résolution) | ✅ |
| 6 | Pipeline de sécurité (Gitleaks, Semgrep, Trivy, security gate) | ✅ |
| 7 | Politique de blocage (protection de `main`, risques acceptés, image non-root) | ✅ |
| 8 | DAST (ZAP baseline + scan authentifié, CSP, cookies SameSite) | ✅ |
| 9 | DefectDojo (import des rapports, exporter Prometheus, dashboard Sécurité, alertes vulnérabilité critique et exception qui expire) | ✅ |
| 10 | Tests de charge (k6 : 4 profils, remote write Prometheus, tableau de bord, smoke en CI ; sondes IMAP/SMTP applicatives) | ✅ |
| 10 bis | Conformité au cahier des charges : livraison continue (image signée, agent, retour arrière), synchronisation DefectDojo automatique, expérience utilisateur (Apdex, SLO 99 %), anomalies, runbooks et issues d'incident, job « Tests » obligatoire, `docs/conformite.md` | ✅ |
| 11 | Scénario de démonstration de bout en bout : plugin Roundcube vulnérable (injection SQL + clé en dur) → Semgrep/Gitleaks → fusion bloquée → correction → ZAP → déploiement par l'agent → k6 → Grafana → alerte → DefectDojo ; check DAST obligatoire ; guide de soutenance (15 min) et remise à zéro | ✅ |
| 12 | Documentation finale | ⏳ |

## Pipeline de sécurité

`.github/workflows/security.yml` s'exécute à chaque push, à chaque pull request vers `main` et chaque lundi : Gitleaks, Semgrep, Trivy fs et Trivy image en parallèle, puis `security-gate` applique `security/policy.yml` (Critical → blocage, High > 3 → blocage, Medium → avertissement) et écrit un tableau récapitulatif dans le Job Summary. Les risques acceptés sont dans `security/exceptions.yml` (justification, responsable, expiration). `main` est protégée : pull request obligatoire et checks « Security gate (politique de blocage) », « Security gate DAST (ZAP) » (depuis la phase 11) et « Tests » verts exigés, administrateurs compris. Après la gate et la DAST sur `main`, `publication.yml` publie l'image signée sur ghcr.io, que l'agent de déploiement installe.

```powershell
gh run list --workflow security.yml          # dernières exécutions
gh run watch                                  # suivre l'exécution en cours
gh run download <id> -D reports/run           # rapports JSON/SARIF et décision de la gate
python scripts/security_gate.py --rapports reports/run --sortie reports/gate   # rejouer la décision en local
```

## Analyse dynamique (DAST)

`.github/workflows/deploy-dast.yml` démarre la pile applicative dans le runner et l'attaque avec OWASP ZAP 2.17.1 (`security/zap/automation.yaml`) : baseline passif, puis scan authentifié (session ouverte par `scripts/zap_session.py`), puis gate DAST (`--profil dast` : High → blocage, Medium → avertissement). Il se déclenche après une exécution réussie de « Sécurité » sur `main`, sur pull request et à la demande.

```bash
# Scan local contre http://localhost:8080 (Git Bash ; identifiants lus dans .env)
export ZAP_UTILISATEUR="$(grep ^TEST_USER_LOGIN= .env | cut -d= -f2)@$(grep ^MAIL_DOMAIN= .env | cut -d= -f2)"
export ZAP_MOT_DE_PASSE="$(grep ^TEST_USER_PASSWORD= .env | cut -d= -f2)"
mkdir -p reports/zap/plan && chmod -R 777 reports/zap
sed 's#${ZAP_CIBLE}#http://localhost:8080#g' security/zap/automation.yaml > reports/zap/plan/automation.yaml
export ZAP_COOKIE=$(python scripts/zap_session.py --cible http://localhost:8080)
MSYS_NO_PATHCONV=1 docker run --rm --network host --shm-size=2g -e ZAP_COOKIE \
  -v "$(pwd -W)/reports/zap/plan:/zap/wrk/config:ro" -v "$(pwd -W)/reports/zap:/zap/wrk/rapports" \
  zaproxy/zap-stable:2.17.1 zap.sh -cmd -port 8099 -autorun /zap/wrk/config/automation.yaml
```

## Sécurité du dépôt

- Aucun vrai secret n'est versionné : les valeurs vont dans `.env` (ignoré par Git) ; `.env.example` sert de modèle.
- Le code volontairement vulnérable du scénario de démonstration est isolé et marqué `DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION`.
