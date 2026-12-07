# Projet : Plateforme intégrée DevSecOps + Observabilité pour un Webmail

## Contexte
Projet académique. Concevoir une plateforme UNIQUE et intégrée qui combine :
1. **Sécurité applicative** dans une chaîne CI/CD (SAST, SCA, Secret Scanning, DAST, politique de blocage).
2. **Observabilité** de l'application déployée (métriques, logs, traces, dashboards, alerting, tests de charge).

Les deux parties doivent partager une architecture commune (ce n'est PAS deux projets séparés).
Toutes les explications, commentaires et la documentation sont rédigés **en français**.

## Environnement
- Windows + Docker Desktop (backend WSL2), Git, PowerShell.
- Hébergement du code et CI/CD : **GitHub + GitHub Actions**.
- Application cible : **Roundcube** (image Docker officielle `roundcube/roundcubemail`) + serveur mail de test **GreenMail** (SMTP + IMAP ; MailHog écarté car sans IMAP) + base PostgreSQL, derrière un reverse proxy **Traefik**.
- Tout tourne en local avec `docker compose`.

## Stack retenue
| Besoin | Outil |
|---|---|
| CI/CD | GitHub Actions (déclenché sur push, pull_request, push sur main) |
| SAST | Semgrep (règles `p/php`, `p/owasp-top-ten`, `p/secrets`) |
| SCA | Trivy (fs) + OWASP Dependency-Check en option |
| Secrets | Gitleaks |
| Scan d'images | Trivy image |
| DAST | OWASP ZAP (baseline scan, full scan en option) |
| Gestion des vulnérabilités | DefectDojo (import des rapports SARIF/JSON) |
| Politique de blocage | Script `scripts/security_gate.py` : échec si ≥1 Critical, ou > N High |
| Reverse proxy | **Traefik** devant Roundcube (http://localhost:8080) : métriques HTTP Prometheus (requêtes, latence, codes de statut), traces OpenTelemetry, logs d'accès JSON. Configuration par fichier, sans socket Docker. |
| Métriques | Prometheus + Traefik + node_exporter + cAdvisor + blackbox_exporter |
| Logs | Loki + **Grafana Alloy** (Promtail est en fin de vie depuis 2026 : plus de correctifs de sécurité). Alloy lit Docker via `docker-socket-proxy` en lecture seule. |
| Traces | Traefik → OpenTelemetry Collector → Tempo (Tempo génère aussi des métriques de service vers Prometheus) |
| Dashboards | Grafana (provisionné par fichiers) |
| Alerting | Règles Prometheus (+ règle d'enregistrement Loki pour la force brute) → Alertmanager → e-mail vers `alertes@webmail.local` (GreenMail, lisible dans Roundcube) ; webhook Discord/Slack en option |
| Tests de charge | k6 (métriques envoyées vers Prometheus via remote write) |

## Arborescence cible
```
.
├── CLAUDE.md
├── README.md
├── app/                      # Roundcube : Dockerfile, config, plugin/code vulnérable de démo
├── .github/workflows/
│   ├── security.yml          # SAST, SCA, secrets, scan image, security gate
│   └── deploy-dast.yml       # build, déploiement test, ZAP, upload DefectDojo
├── security/
│   ├── semgrep/              # règles personnalisées
│   ├── gitleaks.toml
│   ├── zap/                  # rules.tsv, contexte ZAP
│   └── policy.yml            # seuils de la politique de blocage
├── scripts/
│   ├── generer_dashboards.py # dashboards Grafana « as code » (génère observability/grafana/dashboards/*.json)
│   ├── captures.py           # captures d'écran Playwright pour docs/captures/
│   ├── security_gate.py
│   └── upload_defectdojo.py
├── traefik/                  # traefik.yml (statique), dynamic.yml (routage vers Roundcube)
├── observability/
│   ├── prometheus/ (prometheus.yml, alert.rules.yml)
│   ├── alertmanager/ blackbox/
│   ├── loki/ alloy/ tempo/ otel-collector/
│   └── grafana/
│       ├── provisioning/ (datasources, dashboards = fournisseur)
│       └── dashboards/*.json
├── load-tests/k6/scenario.js
├── docker-compose.app.yml
├── docker-compose.observability.yml
├── docker-compose.security.yml   # DefectDojo
└── docs/
    ├── architecture.md       # schéma (Mermaid) + justification des choix
    ├── configurations.md
    ├── scenarios-demo.md
    └── resultats.md
```

## Plan de travail (une phase à la fois, valider avec l'utilisateur avant de passer à la suivante)
1. **Initialisation** : dépôt Git, arborescence, README, `.gitignore`, vérification Docker.
2. **Application** : Roundcube + PostgreSQL + serveur mail de test via `docker-compose.app.yml`, accessible sur http://localhost:8080.
3. **Observabilité** : Traefik devant Roundcube, Prometheus, exporters, Loki, Alloy, Tempo, OTel Collector, Grafana, Alertmanager. Datasources et dashboards provisionnés automatiquement.
4. **Dashboards** : (a) Infrastructure (CPU, RAM, disque, réseau par conteneur), (b) Application (temps de réponse, disponibilité, taux d'erreurs HTTP, logs), (c) Sécurité (nombre de vulnérabilités par sévérité et par outil, statut de la dernière pipeline).
5. **Alerting** : règles (CPU > 80 %, RAM > 85 %, Webmail down, latence p95 > 1 s, taux 5xx > 5 %, nouvelle vulnérabilité critique) + notification démontrable.
6. **Pipeline sécurité** : `security.yml` avec Semgrep, Gitleaks, Trivy fs + image, rapports SARIF uploadés en artefacts et dans l'onglet Security de GitHub, puis `security_gate.py`.
7. **Politique de blocage** : `policy.yml` (Critical → blocage, High > 3 → blocage, Medium → avertissement). Protection de branche `main` : la PR ne peut pas être mergée si le job échoue.
8. **DAST** : `deploy-dast.yml` démarre l'app dans le runner, lance ZAP baseline, publie le rapport HTML/JSON et applique la politique.
9. **DefectDojo** : centralisation des rapports, export des compteurs vers Prometheus/Grafana.
10. **Tests de charge** : script k6 (montée en charge, login, consultation boîte mail), résultats visibles dans Grafana.
11. **Scénario de démonstration** : vulnérabilité volontaire (ex. injection SQL ou XSS dans un petit plugin Roundcube, ou secret codé en dur), commit → pipeline → détection → blocage → correction → déploiement → ZAP → k6 → Grafana.
12. **Documentation** : architecture + justification, configurations, résultats avec captures, guide de démo.

## Règles de travail
- Avancer phase par phase ; à la fin de chaque phase, résumer ce qui a été fait et indiquer la commande pour tester.
- Toujours tester ce qui est créé (`docker compose config`, `docker compose up -d`, `curl`, `docker compose ps`).
- Épingler les versions des images Docker (pas de `latest`).
- Aucun vrai secret dans le dépôt : utiliser `.env` (ignoré par Git) + `.env.example`. Seule exception : le secret factice du scénario de démo, clairement marqué.
- Le code vulnérable de démo doit rester isolé et marqué `# DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION`.
- Mettre à jour `docs/` au fil de l'eau.
- **Captures d'écran à chaque phase** : chaque phase se termine par des captures prouvant le résultat, enregistrées dans `docs/captures/` avec une numérotation continue (`NN-sujet.png`, sans réutiliser un numéro). Interfaces locales : `scripts/captures.py` (Playwright), à compléter plutôt qu'à faire à la main. GitHub (dépôt public, Playwright sans session) : vraies captures des pages publiques par `scripts/captures_github.py` ; les pages réservées aux utilisateurs connectés (Job Summary, onglet Security, paramètres, bloc de fusion) sont soit reconstituées à partir des données réelles et signalées comme telles, soit listées pour que l'utilisateur les prenne lui-même. Chaque capture est intégrée dans `docs/rapport.md` (et `docs/resultats.md`) avec une légende disant ce qu'elle prouve.
- **Rapport** : `docs/rapport.md` est le rapport de projet consolidé (objectif, réalisation, résultats, captures, difficultés, par phase). Il est mis à jour à la fin de chaque phase, dans le même commit.
- Ordre de démarrage : `docker-compose.app.yml` d'abord (il crée le réseau `webmail-net`, sous-réseau 172.30.0.0/24, Traefik en 172.30.0.10), puis `docker-compose.observability.yml`.
- Publier les interfaces d'administration sur `127.0.0.1` uniquement ; seul le webmail (8080) est exposé.
- Ne jamais modifier les JSON de dashboards à la main : modifier `scripts/generer_dashboards.py` puis le relancer.
- Métriques de sécurité attendues par le dashboard Sécurité (phases 6 à 9) : `security_findings{severity,tool}`, `security_pipeline_status{workflow}`, `security_pipeline_last_run_timestamp_seconds{workflow}`.

## GitHub
- Dépôt **public** `Adam-Mabrouk/devsecops-webmail` (depuis la phase 7), branche principale `main` **protégée** : toute modification passe par une pull request dont les checks « Security gate (politique de blocage) », « Security gate DAST (ZAP) » et « Tests » doivent être verts (administrateurs compris). Travailler sur une branche, ouvrir une PR, fusionner quand le check est vert.
- Utiliser **GitHub CLI (`gh`)** pour tout ce qui touche à GitHub :
  - pousser et créer les branches distantes (`git push` via l'authentification de `gh`) ;
  - suivre les pipelines : `gh run list`, `gh run watch` ;
  - lire les logs d'échec : `gh run view <id> --log-failed` ;
  - ouvrir et suivre les Pull Requests : `gh pr create`, `gh pr checks`, `gh pr view` ;
  - configurer la protection de branche et les paramètres du dépôt : `gh api` (ex. `repos/{owner}/{repo}/branches/main/protection`).
