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
# 2. Observabilité
docker compose -f docker-compose.observability.yml up -d --wait
```

| Interface | URL | Identifiants |
|---|---|---|
| Webmail Roundcube (via Traefik) | http://localhost:8080 | `<TEST_USER_LOGIN>@<MAIL_DOMAIN>` / `<TEST_USER_PASSWORD>` (`.env`) |
| Grafana (dossier « DevSecOps Webmail ») | http://127.0.0.1:3000 | `<GRAFANA_ADMIN_USER>` / `<GRAFANA_ADMIN_PASSWORD>` (`.env`) |
| Prometheus | http://127.0.0.1:9090 | — |
| Alertmanager | http://127.0.0.1:9093 | — |
| Boîte des alertes (dans Roundcube) | http://localhost:8080 | `alertes@<MAIL_DOMAIN>` / `<ALERT_MAILBOX_PASSWORD>` (`.env`) |
| Tableau de bord Traefik | http://127.0.0.1:8090/dashboard/ | — |
| Interface Alloy | http://127.0.0.1:12345 | — |
| SMTP / IMAP de test | `127.0.0.1:3025` / `127.0.0.1:3143` | utilisateur de test |

Les interfaces d'administration ne sont publiées que sur `127.0.0.1`.

Arrêt : `docker compose -f docker-compose.observability.yml down`, puis `docker compose -f docker-compose.app.yml down` (ajouter `-v` pour effacer les données).

Les autres fichiers `docker-compose.*.yml` sont ajoutés au fil des phases (voir ci-dessous).

## Arborescence

| Dossier / fichier | Rôle |
|---|---|
| `app/` | Roundcube : Dockerfile, configuration, plugin vulnérable de démonstration |
| `traefik/` | Reverse proxy devant Roundcube : métriques HTTP, traces, logs d'accès JSON |
| `.github/workflows/` | Pipelines CI/CD (`security.yml`, `deploy-dast.yml`) |
| `security/` | Règles Semgrep, configuration Gitleaks, ZAP et seuils de la politique de blocage |
| `scripts/` | `generer_dashboards.py` (tableaux de bord Grafana), `captures.py` (captures d'écran), `demo_alertes.py` (démonstration des alertes), puis `security_gate.py` et `upload_defectdojo.py` |
| `observability/` | Prometheus, Alertmanager, blackbox, Loki, Alloy, Tempo, OTel Collector, Grafana |
| `load-tests/k6/` | Scénarios de test de charge |
| `docs/` | Architecture, configurations, scénario de démonstration, résultats |

## Avancement

| # | Phase | État |
|---|---|---|
| 1 | Initialisation (dépôt, arborescence, README, `.gitignore`) | ✅ |
| 2 | Application (Roundcube + PostgreSQL + mail de test) | ✅ |
| 3 | Pile d'observabilité (+ reverse proxy Traefik) | ✅ |
| 4 | Tableaux de bord (Infrastructure, Application, Sécurité) | ✅ |
| 5 | Alertes (8 règles, e-mails d'alerte et de résolution) | ✅ |
| 6 | Pipeline de sécurité | ⏳ |
| 7 | Politique de blocage | ⏳ |
| 8 | DAST (ZAP) | ⏳ |
| 9 | DefectDojo | ⏳ |
| 10 | Tests de charge (k6) | ⏳ |
| 11 | Scénario de démonstration | ⏳ |
| 12 | Documentation finale | ⏳ |

## Sécurité du dépôt

- Aucun vrai secret n'est versionné : les valeurs vont dans `.env` (ignoré par Git) ; `.env.example` sert de modèle.
- Le code volontairement vulnérable du scénario de démonstration est isolé et marqué `DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION`.
