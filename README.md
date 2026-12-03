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

Les fichiers `docker-compose.*.yml` sont ajoutés au fil des phases (voir ci-dessous).

## Arborescence

| Dossier / fichier | Rôle |
|---|---|
| `app/` | Roundcube : Dockerfile, configuration, plugin vulnérable de démonstration |
| `.github/workflows/` | Pipelines CI/CD (`security.yml`, `deploy-dast.yml`) |
| `security/` | Règles Semgrep, configuration Gitleaks, ZAP et seuils de la politique de blocage |
| `scripts/` | `security_gate.py` (politique de blocage), `upload_defectdojo.py` |
| `observability/` | Prometheus, Alertmanager, Loki, Promtail, Tempo, OTel Collector, Grafana |
| `load-tests/k6/` | Scénarios de test de charge |
| `docs/` | Architecture, configurations, scénario de démonstration, résultats |

## Avancement

| # | Phase | État |
|---|---|---|
| 1 | Initialisation (dépôt, arborescence, README, `.gitignore`) | ✅ |
| 2 | Application (Roundcube + PostgreSQL + mail de test) | ⏳ |
| 3 | Pile d'observabilité | ⏳ |
| 4 | Tableaux de bord | ⏳ |
| 5 | Alertes | ⏳ |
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
