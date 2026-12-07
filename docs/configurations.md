# Configurations

> Détail des fichiers de configuration, complété au fil des phases.

## Phase 1 — Initialisation

- `.gitignore` : exclut `.env`, les rapports de scan, les résultats k6 et les données locales.
- `.env.example` : modèle des variables d'environnement (aucune valeur réelle).

## Phase 2 — Application

### `.gitattributes`
Force les fins de ligne LF pour tous les fichiers texte (CRLF seulement pour les scripts `.ps1/.bat/.cmd`). Sans cela, Git sous Windows convertirait les configurations et scripts en CRLF, ce qui casse leur lecture dans les conteneurs Linux.

### `docker-compose.app.yml` (projet `webmail-app`)

| Service | Image | Ports publiés | Rôle |
|---|---|---|---|
| `db` | `postgres:17.12-alpine` | aucun | Base de données de Roundcube (volume `db-data`) |
| `mailserver` | `greenmail/standalone:2.1.16` | `127.0.0.1:3025` (SMTP), `127.0.0.1:3143` (IMAP) | Serveur mail de test |
| `roundcube` | `webmail-roundcube:local` (construite depuis `app/`) | aucun depuis la phase 3 (accès via Traefik) | Webmail |

- **Réseau** `webmail-net` (nom fixe) : les piles d'observabilité et de sécurité s'y rattacheront.
- **Ordre de démarrage** : Roundcube attend que `db` et `mailserver` soient `healthy` (`depends_on: condition: service_healthy`).
- **Healthchecks** : `pg_isready` pour PostgreSQL ; ouverture du port IMAP pour GreenMail (l'image n'a ni `curl` ni `wget`, on utilise `/dev/tcp` de bash) ; `curl http://localhost/` pour Roundcube.
- **Variables obligatoires** : la syntaxe `${VAR:?message}` fait échouer `docker compose` si une variable manque dans `.env`, au lieu de démarrer avec une valeur vide.
- **Exposition minimale** : la base n'a aucun port publié ; SMTP et IMAP ne sont publiés que sur `127.0.0.1`.

### GreenMail
Les options par défaut de l'image contiennent `-Dgreenmail.auth.disabled` (n'importe quel mot de passe est accepté). Elles sont remplacées par `GREENMAIL_OPTS` :

- `greenmail.setup.test.smtp` / `greenmail.setup.test.imap` : SMTP sur 3025, IMAP sur 3143, sans TLS ;
- `greenmail.users=<login>:<mot de passe>@<domaine>` : crée l'utilisateur de test au démarrage ;
- `greenmail.users.login=email` : la connexion se fait avec l'adresse complète.

GreenMail stocke les mails **en mémoire** : ils sont perdus au redémarrage du conteneur (comportement voulu pour un serveur de test).

### `app/Dockerfile` et `app/config/custom.inc.php`
L'image du projet part de `roundcube/roundcubemail:1.7.7-apache` et ajoute `custom.inc.php`, inclus automatiquement par l'image officielle. Avoir notre propre image permettra de la scanner avec Trivy (phase 6) et d'y ajouter le plugin de démonstration (phase 11).

Paramètres de `custom.inc.php` :

| Paramètre | Valeur | Raison |
|---|---|---|
| `language` | `fr_FR` | Interface en français |
| `smtp_user` / `smtp_pass` | `%u` / `%p` | Envoi authentifié avec les identifiants de l'utilisateur connecté |
| `login_autocomplete` | `0` | Le navigateur ne mémorise pas le mot de passe |
| `session_lifetime` | `30` | Expiration de session après 30 min d'inactivité |
| `ip_check` | `true` | Session liée à l'adresse IP (limite le vol de session) |
| `x_frame_options` | `sameorigin` | Protection contre le clickjacking |
| `log_driver` / `log_logins` | `stdout` / `true` | Journaux de connexion sur la sortie standard, collectés par Alloy (phase 3) |

### Variables `.env` ajoutées
`ROUNDCUBEMAIL_DES_KEY` (24 caractères, chiffrement des mots de passe en session), `MAIL_DOMAIN`, `TEST_USER_LOGIN`, `TEST_USER_PASSWORD`.

## Phase 3 — Observabilité

### Démarrage

```powershell
docker compose -f docker-compose.app.yml up -d --build --wait     # crée le réseau webmail-net
docker compose -f docker-compose.observability.yml up -d --wait
```

### Traefik (`traefik/`, service `traefik` de `docker-compose.app.yml`)

| Fichier | Contenu |
|---|---|
| `traefik.yml` (statique) | Points d'entrée `web` (:80, publié sur 8080), `metrics` (:8082, interne), `traefik` (:8090, tableau de bord et ping, publié sur 127.0.0.1). Métriques Prometheus avec labels de point d'entrée, de routeur et de service ; seuils d'histogramme de 50 ms à 10 s. Traces OTLP gRPC vers `otel-collector:4317`, 100 % des requêtes échantillonnées. Logs applicatifs et logs d'accès en JSON ; en-têtes supprimés des logs sauf `User-Agent` et `Referer` (les cookies de session ne sont jamais journalisés). |
| `dynamic.yml` | Routeur `PathPrefix(/)` vers `http://roundcube:80`, avec healthcheck du backend et middleware `security-headers`. |

Le conteneur Traefik tourne avec `read_only: true` et `no-new-privileges`, et n'a pas accès au socket Docker. Roundcube n'a plus de port publié.

### `docker-compose.observability.yml` (projet `webmail-observability`)

| Service | Image | Accès depuis l'hôte | Rôle |
|---|---|---|---|
| `prometheus` | `prom/prometheus:v3.16.0` | 127.0.0.1:9090 | Collecte des métriques, rétention 15 jours, réception en remote write (Tempo, et k6 en phase 10), stockage des exemplars |
| `alertmanager` | `prom/alertmanager:v0.35.1` | 127.0.0.1:9093 | Routage des alertes (destinataires en phase 5) |
| `node-exporter` | `prom/node-exporter:v1.13.1` | — | CPU, RAM, disque et réseau de la VM WSL2 qui exécute les conteneurs |
| `cadvisor` | `ghcr.io/google/cadvisor:v0.61.1` | — | Ressources par conteneur (labels `com.docker.compose.service` et `project` conservés) |
| `blackbox-exporter` | `prom/blackbox-exporter:v0.29.1` | — | Sondes HTTP et TCP |
| `loki` | `grafana/loki:3.7.11` | 127.0.0.1:3100 | Stockage des logs (TSDB, schéma v13, rétention 7 jours) |
| `alloy` | `grafana/alloy:v1.22.0` | 127.0.0.1:12345 | Collecte des logs Docker vers Loki |
| `docker-socket-proxy` | `tecnativa/docker-socket-proxy:v0.4.2` | — | Accès en lecture seule à l'API Docker pour Alloy |
| `otel-collector` | `otel/opentelemetry-collector-contrib:0.166.0` | 127.0.0.1:4317/4318 | Réception OTLP, puis export vers Tempo |
| `tempo` | `grafana/tempo:2.10.10` | 127.0.0.1:3200 | Stockage des traces (rétention 72 h) et génération de métriques de service |
| `grafana` | `grafana/grafana:13.3.2` | 127.0.0.1:3000 | Visualisation |

Une ancre YAML commune (`x-durcissement`) applique `restart: unless-stopped`, `no-new-privileges` et le réseau `webmail-net` ; certains services sont en plus en `read_only`. Le réseau `webmail-net` est déclaré `external` : il appartient à la pile applicative.

### Prometheus (`observability/prometheus/prometheus.yml`)

18 cibles, collectées toutes les 15 s :

- **application** : `traefik:8082` ;
- **infrastructure** : `node-exporter`, `cadvisor` ;
- **sondes blackbox** : en HTTP, `http://traefik/`, `http://roundcube/`, `http://loki:3100/ready` et `http://tempo:3200/ready` ; en TCP, `mailserver:3025` (SMTP), `mailserver:3143` (IMAP) et `db:5432` (PostgreSQL) ;
- **la pile elle-même** : Prometheus, Alertmanager, blackbox, Loki, Tempo, OTel Collector, Alloy, Grafana.

`alert.rules.yml` est vide pour l'instant (`groups: []`) : il sera rempli en phase 5.

### Alloy (`observability/alloy/config.alloy`)

1. `discovery.docker` découvre tous les conteneurs via `tcp://docker-socket-proxy:2375`.
2. `discovery.relabel` crée les labels `container`, `service` (service compose), `project` et `stream`.
3. `loki.process` traite les logs d'accès Traefik (repérés à la présence de `DownstreamStatus`) :
   - labels `log_type="access"`, `method` et `status` (faible cardinalité) ;
   - `trace_id` en **métadonnée structurée** : ce n'est pas un label, car il est unique par requête et ferait exploser l'index de Loki.
4. `loki.write` envoie les logs vers `http://loki:3100/loki/api/v1/push`.

### OTel Collector (`observability/otel-collector/config.yml`)

Récepteur OTLP (gRPC 4317 et HTTP 4318). Processeurs : `memory_limiter` (256 Mio), `transform/peer_service`, `resource` (ajoute `deployment.environment=local`), `batch`. Exportateur `otlp/tempo`. Les métriques internes du collecteur sont exposées sur :8888 pour Prometheus.

`transform/peer_service` recopie `server.address` dans `peer.service`, uniquement sur les spans **clients** qui n'en ont pas. Traefik ne renseigne pas `peer.service` quand il appelle Roundcube ; grâce à cette règle, Tempo crée le nœud virtuel `roundcube` dans le graphe de services. La configuration de Tempo est volontairement laissée par défaut : ajouter `server.address` à ses `peer_attributes` renommerait aussi le client des spans racines (`localhost:8080` ou `traefik:80` au lieu de `user`).

### Tempo (`observability/tempo/tempo.yml`)

Mode monolithique, stockage local, récepteur OTLP gRPC. Le `metrics_generator` (processeurs `service-graphs`, `span-metrics`, `local-blocks`) écrit dans Prometheus via `/api/v1/write`, exemplars compris.

### Grafana (`observability/grafana/`)

- `provisioning/datasources/datasources.yml` : Prometheus (par défaut), Loki, Tempo et Alertmanager, avec des **UID fixes** (`prometheus`, `loki`, `tempo`, `alertmanager`) et non modifiables depuis l'interface. Liens configurés :
  - Loki → Tempo : champ dérivé sur la métadonnée `trace_id`, bouton « Voir la trace » ;
  - Tempo → Loki : `tracesToLogsV2`, `service.name` correspond au label `service` ;
  - Tempo → Prometheus : `serviceMap`, `tracesToMetrics` ;
  - Prometheus → Tempo : exemplars `trace_id`.
- `provisioning/dashboards/dashboards.yml` : charge les JSON de `observability/grafana/dashboards/` (phase 4) dans le dossier « DevSecOps Webmail ».
- Variables : identifiants administrateur lus dans `.env`, inscription et accès anonyme désactivés, télémétrie de Grafana désactivée, interface en français.

### Remarques d'exploitation

- **Loki** n'a pas de healthcheck Docker : son image est « distroless », sans shell ni `wget`. Sa disponibilité est suivie par Prometheus (job `loki` et sonde `/ready`).
- **Pause de la VM** : si le PC se met en veille ou si Docker Desktop suspend sa VM (mode « Resource Saver »), Loki peut se retirer de son propre « ring » au réveil, et `/ready` renvoie alors 503. Correctif : `docker compose -f docker-compose.observability.yml restart loki`.

## Captures d'écran automatiques (`scripts/captures.py`)

Script Playwright (Python) qui génère du trafic sur le webmail, puis enregistre quatre captures dans `docs/captures/`. Fenêtre de 1600×900, capture pleine page.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r scripts/requirements-captures.txt
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\python scripts/captures.py               # options : --sans-trafic, --tours N, --visible
```

| Étape | Ce que fait le script |
|---|---|
| Trafic | `--tours` parcours Roundcube complets (5 par défaut) : connexion, boîte de réception, rédaction, paramètres, carnet d'adresses, page 404, déconnexion avec jeton CSRF. Chaque parcours a son propre contexte de navigateur, pour ne pas toucher à la session Grafana. |
| 1. Prometheus | Page `/targets`, après affichage des badges « UP ». |
| 2. Loki | Une **visite fraîche** de Roundcube est faite d'abord : sinon, les sondes blackbox (toutes les 15 s) occupent le haut de la liste. Puis : requête `{service="traefik", log_type="access"}`, une rangée par log, volume replié, et dépliage d'une ligne de navigation Roundcube en **200** (ni sonde, ni requête AJAX interrompue en 499) pour montrer le lien « Voir la trace ». |
| 3. Tempo | Le `trace_id` est lu dans l'URL ouverte par « Voir la trace », puis la trace est affichée seule : c'est bien la trace de la ligne dépliée. |
| 4. Service Graph | Fenêtre de 5 minutes ; défilement jusqu'au graphe de nœuds une fois le nœud `roundcube` affiché. |

En cas d'échec, l'état de la page est enregistré dans `docs/captures/erreur.png` (fichier non versionné).

## Phase 4 — Tableaux de bord

### Dashboards as code (`scripts/generer_dashboards.py`)

Les trois tableaux de bord sont **générés** par un script Python, dans `observability/grafana/dashboards/*.json`. Grafana les charge automatiquement dans le dossier « DevSecOps Webmail » (fournisseur `dashboards.yml`, relecture toutes les 30 s). Ils ne sont pas modifiables depuis l'interface (`editable: false`, `allowUiUpdates: false`) : la source de vérité est le dépôt Git.

```powershell
python scripts/generer_dashboards.py     # régénère les 3 JSON ; Grafana les recharge en moins de 30 s
```

| Tableau de bord | UID | Contenu |
|---|---|---|
| Infrastructure | `dsw-infrastructure` | État UP/DOWN des 13 jobs Prometheus et des 7 sondes ; hôte (VM WSL2) : CPU, mémoire, disque Docker `/var/lib`, réseau `eth0`, E/S disque ; par conteneur (cAdvisor, variable `$service`) : CPU, mémoire, réseau, E/S disque. |
| Application | `dsw-application` | Requêtes/s, latence p50/p95/p99, taux 4xx/5xx (Traefik) ; disponibilité sur la période et état des sondes ; connexions Roundcube réussies/échouées ; logs d'accès lisibles avec lien vers les traces Tempo. |
| Sécurité | `dsw-securite` | Vulnérabilités par sévérité et par outil, statut et date de la dernière pipeline (« Pas encore de données » jusqu'aux phases 6 à 9) ; connexions échouées (total, IP distinctes, par IP, par compte, dans le temps, détail) ; réponses 4xx par IP et 401/403/404. |

Les trois tableaux sont reliés par des liens en haut de page (tag `devsecops-webmail`). Période par défaut : 1 heure, actualisation toutes les 30 s.

### Contrat des métriques de sécurité (phases 6 à 9)

Les panneaux de vulnérabilités sont prêts et attendent ces métriques, qui seront produites à partir de DefectDojo et de la pipeline :

| Métrique | Type | Labels | Sens |
|---|---|---|---|
| `security_findings` | jauge | `severity` (`critical`, `high`, `medium`, `low`), `tool` (`semgrep`, `trivy`, `gitleaks`, `zap`) | Vulnérabilités actives |
| `security_pipeline_status` | jauge | `workflow` | 1 = succès, 0 = échec (bloquée par la politique) |
| `security_pipeline_last_run_timestamp_seconds` | jauge | `workflow` | Horodatage Unix de la dernière exécution |

Sans données, ces panneaux restent **neutres** (fond transparent) : un vert laisserait croire qu'il n'y a aucune vulnérabilité, un rouge qu'il y a un échec.

### Connexions Roundcube (Alloy)

Un nouvel étage `stage.match` dans `observability/alloy/config.alloy` traite les lignes `Successful login for …` et `Failed login for …` de Roundcube :

- labels `event="login"` et `result="success|failure"` (faible cardinalité) ;
- métadonnées structurées `client_ip` et `user` (forte cardinalité) ;
- `client_ip` est l'IP réelle du client, lue dans `X-Forwarded-For`. Cet en-tête est fiable : Traefik écrase celui envoyé par le client. Roundcube, lui, voit l'IP de Traefik ;
- compteur Prometheus `loki_process_custom_roundcube_logins_total{result}` exposé par Alloy (`max_idle_duration = 24h`). Il sera aussi utilisé par les alertes de la phase 5.

### Autres modifications

- **Prometheus** : chaque sonde blackbox porte un label `cible` lisible (« Webmail (via Traefik) », « SMTP (GreenMail) », « PostgreSQL »…), utilisé par les tableaux de bord et, en phase 5, par les alertes.
- **cAdvisor** : les métriques `diskIO` sont réactivées (`container_fs_reads_bytes_total`, `container_fs_writes_bytes_total`) pour le panneau « disque par conteneur ». `disk` (taille des systèmes de fichiers) reste désactivé : coûteux et peu fiable sous Docker Desktop.
- **`scripts/captures.py`** : chaque parcours de trafic commence par une connexion échouée (comptes `admin`, `root`, `postmaster`, `test` à tour de rôle). La déconnexion se fait par un clic sur le lien, qui porte le jeton CSRF (un GET sans jeton était refusé en 403). Trois captures de tableaux de bord sont ajoutées, en mode kiosque, sur 1600 px de large et toute la hauteur du contenu.

## Phase 5 — Alerting

### Règles d'alerte

| Alerte | Sévérité | Condition | Source |
|---|---|---|---|
| `WebmailIndisponible` | critical | Sonde HTTP « Webmail (via Traefik) » en échec depuis plus d'1 min | blackbox_exporter |
| `ConteneurArrete` | critical | Conteneur (label compose) vu par cAdvisor plus de 60 s avant le conteneur vu le plus récemment | cAdvisor |
| `CpuConteneurEleve` | warning | CPU > 80 % d'un cœur (fenêtre de 2 min) pendant 2 min | cAdvisor |
| `MemoireConteneurElevee` | warning | Mémoire > 85 % de la limite `mem_limit` pendant 2 min | cAdvisor |
| `LatenceP95Elevee` | warning | p95 Traefik > 1 s pendant 2 min (fenêtre de 5 min) | Traefik |
| `TauxErreurs5xxEleve` | critical | Plus de 5 % de réponses 5xx pendant 1 min (fenêtre de 5 min) | Traefik |
| `ForceBruteConnexion` | critical | Plus de 10 connexions échouées en 5 min depuis la même IP | Loki → Prometheus |
| `VulnerabiliteCritique` | critical | `security_findings{severity="critical"} > 0` (alimentée en phase 6) | chaîne CI/CD |

Fichiers :

- `observability/prometheus/alert.rules.yml` : les 8 règles. Labels `severity`, `domaine`, `service` ; annotations `titre`, `resume`, `description`, `dashboard` (lues par le modèle d'e-mail).
- `observability/prometheus/tests/alert.rules.test.yml` : tests unitaires `promtool` (sonde, force brute, CPU, conteneur arrêté, mise en veille de l'hôte, vulnérabilité).
- `observability/loki/rules/fake/regles.yml` : règle d'enregistrement `roundcube:connexions_echouees_5m:par_ip`, évaluée toutes les 30 s par le ruler de Loki et écrite dans Prometheus en remote write (`fake` est le locataire par défaut quand l'authentification est désactivée).

```powershell
# Valider les règles et lancer les tests unitaires
docker run --rm --entrypoint promtool -v "${PWD}/observability/prometheus:/etc/prometheus" prom/prometheus:v3.16.0 check config /etc/prometheus/prometheus.yml
docker run --rm --entrypoint promtool -v "${PWD}/observability/prometheus:/etc/prometheus" prom/prometheus:v3.16.0 test rules /etc/prometheus/tests/alert.rules.test.yml
# Valider Alertmanager
docker run --rm --entrypoint amtool -v "${PWD}/observability/alertmanager:/etc/alertmanager" prom/alertmanager:v0.35.1 check-config /etc/alertmanager/alertmanager.yml
```

Choix notables :

- **Conteneur arrêté** : cAdvisor cesse simplement d'exporter un conteneur arrêté, il n'y a donc pas de série « à zéro » à surveiller. La règle compare le `container_last_seen` de chaque conteneur (sur la dernière heure) au plus récent de tous, et non à l'horloge. Une première version comparait à `time()`. Au réveil d'une mise en veille de l'hôte, la VM Docker suspendue avait laissé toutes les valeurs en retard, et l'alerte s'est déclenchée pour les 15 conteneurs à la fois. La règle reste neutralisée si cAdvisor est DOWN.
- **CPU** : 100 % = un cœur, comme sur le tableau de bord. La fenêtre `rate` est de 2 min (8 échantillons) : avec 1 min, un échantillon cAdvisor manquant suffisait à remettre le délai `for` à zéro.
- **Mémoire** : rapportée à la limite du conteneur. Des `mem_limit` sont ajoutés : 512 Mo pour Roundcube et PostgreSQL, 768 Mo pour GreenMail (Java), 256 Mo pour Traefik et cAdvisor, 1 Go par défaut pour la pile d'observabilité.

### Alertmanager (`observability/alertmanager/`)

- **Envoi** : par SMTP vers `mailserver:3025` (GreenMail), sans TLS (serveur de test). Expéditeur `alertmanager@webmail.local`, destinataire `alertes@webmail.local`.
- **Boîte `alertes@`** : créée dans GreenMail (variable `ALERT_MAILBOX_PASSWORD` du `.env`). On s'y connecte dans Roundcube comme n'importe quel utilisateur.
- **Regroupement** : par `alertname`, service et IP. `group_wait` vaut 30 s (10 s pour les critiques) et `group_interval` 1 min, ce qui fixe aussi le délai d'envoi de la résolution. `repeat_interval` vaut 4 h.
- **Résolution** : `send_resolved: true`. Un e-mail « [RÉSOLU] » est envoyé, avec l'heure de fin et la durée.
- **Inhibition** : `WebmailIndisponible` retient `TauxErreurs5xxEleve` et `LatenceP95Elevee`.
- **Liens** : `--web.external-url` est défini sur Prometheus (`http://127.0.0.1:9090`) et sur Alertmanager (`http://127.0.0.1:9093`), pour que les liens des e-mails soient cliquables depuis l'hôte.

Modèle d'e-mail (`templates/mail.tmpl`, HTML et texte) :

- objet `[ALERTE CRITICAL] Webmail indisponible — webmail` ou `[RÉSOLU] …` ;
- bandeau coloré : rouge (critical), orange (warning), vert (résolu) ;
- une carte par alerte : résumé avec les valeurs, sévérité, service, domaine, heures de début et de fin, description et piste d'action ;
- bouton « Ouvrir le tableau de bord Grafana » et lien vers la règle dans Prometheus.

### Tableaux de bord

- Panneau **« Alertes actives »** en tête des trois tableaux de bord : requête `ALERTS`, alertes en cours (rouge) ou en attente du délai `for` (jaune), avec la sévérité colorée.
- Tableau de bord Sécurité : courbe des connexions échouées sur 5 min par IP, avec la ligne de seuil à 10.

### Démonstration (`scripts/demo_alertes.py`)

```powershell
python scripts/demo_alertes.py tout              # force brute + CPU en parallèle, puis arrêt de Roundcube
python scripts/demo_alertes.py arret|bruteforce|cpu
.venv\Scripts\python scripts/demo_alertes.py tout --captures   # avec les captures 08 à 12
```

Pour chaque alerte, le script vérifie l'état `firing` dans Prometheus, puis lit en IMAP la boîte `alertes@` jusqu'à recevoir l'e-mail d'alerte et l'e-mail de résolution. `--vider-boite` repart d'une boîte vide.

Sous Windows, le script empêche la mise en veille pendant son exécution (`SetThreadExecutionState`). Une veille suspend la VM de Docker Desktop : les minuteries d'Alertmanager restent figées, et un e-mail de résolution peut partir des heures plus tard.

## Phase 6 — Pipeline de sécurité

### `.github/workflows/security.yml`

Déclencheurs : `push` sur toute branche (dont `main`), `pull_request` vers `main`, `workflow_dispatch`. Permissions minimales : `contents: read` par défaut ; `security-events: write` seulement pour les jobs qui envoient un SARIF.

| Job | Outil (épinglé) | Commande | Rapports (artefact) |
|---|---|---|---|
| `gitleaks` | Gitleaks 8.30.1, binaire vérifié par SHA-256 | `gitleaks git . --config security/gitleaks.toml --redact`, historique complet (`fetch-depth: 0`) | `rapport-gitleaks` : `gitleaks.json`, `gitleaks.sarif` |
| `semgrep` | `semgrep/semgrep:1.188.0@sha256:…` | 1. `semgrep --test` des règles du projet ; 2. scan du dépôt avec `p/php`, `p/owasp-top-ten`, `p/secrets` et `security/semgrep/regles` ; 3. scan informatif du code de Roundcube extrait de l'image de base (ligne `FROM` de `app/Dockerfile`, sans `vendor/`) | `rapport-semgrep` : `semgrep.{json,sarif}`, `semgrep-roundcube.{json,sarif}` |
| `trivy-fs` | `aquasec/trivy:0.77.0@sha256:…` | `trivy fs --scanners vuln,misconfig .` puis `trivy convert --format sarif` | `rapport-trivy-fs` |
| `trivy-image` | même image | `docker build app/`, `docker save`, `trivy image --input image.tar` (sans socket Docker) | `rapport-trivy-image` |
| `security-gate` | Python 3.12 + PyYAML 6.0.3 | `needs` les 4 jobs, `if: always()` ; télécharge `rapport-*` et lance `scripts/security_gate.py` | `security-gate` : `resume.md`, `resultat.json`, `security_metrics.prom` |

- Les analyses utilisent `--exit-code 0` : elles n'échouent que si l'outil plante. Seule la gate décide.
- Envoi SARIF (`github/codeql-action/upload-sarif`, une catégorie par outil) en `continue-on-error: true` : refusé sur ce dépôt privé sans GitHub Advanced Security.
- Trivy ne sait pas analyser les fichiers `docker-compose` (mauvaises configurations) : seuls les Dockerfile sont couverts. Les fichiers compose sont revus manuellement (ports sur `127.0.0.1`, pas de socket Docker en écriture).
- `concurrency` annule une exécution devenue obsolète sur la même branche.

### Politique (`security/policy.yml`) et gate (`scripts/security_gate.py`)

| Sévérité | Action | Seuil |
|---|---|---|
| critical | bloquer | > 0 |
| high | bloquer | > 3 |
| medium | avertir (annotation `::warning`) | — |
| low, unknown | compter | — |

- Les seuils portent sur la **somme des outils bloquants** (`gitleaks`, `semgrep`, `trivy-fs`, `trivy-image`). `semgrep-roundcube` (code tiers) est informatif.
- `trivy-image` : `bloquer_sans_correctif: false`. Les CVE sans version corrigée sont affichées sur une ligne à part, non bloquante.
- Échelle commune : Trivy → sévérité du rapport ; Semgrep → `security-severity` (≥ 9 critical, ≥ 7 high, ≥ 4 medium, sinon low), à défaut `ERROR`/`WARNING`/`INFO` → high/medium/low ; Gitleaks → `critical`.
- Rapport manquant pour un outil bloquant → blocage.
- Code de sortie : 1 si bloqué. Le job échoue alors, et la PR aussi (protection de branche en phase 7).

```powershell
# Rejouer la décision en local sur les rapports d'une exécution
gh run download <id> -D reports/run
pip install -r scripts/requirements-gate.txt
python scripts/security_gate.py --rapports reports/run --sortie reports/gate
```

### Règles Semgrep (`security/semgrep/`)

- `regles/roundcube-php.yml` : `roundcube-sqli-entree-utilisateur`, `roundcube-xss-sortie-non-echappee`, `roundcube-deserialisation-entree-utilisateur` (mode *taint* : sources `rcube_utils::get_input_*` et superglobales, assainisseurs `rcube::Q`, `$db->quote`, `intval`…) et `roundcube-des-key-codee-en-dur`.
- `tests/roundcube-php.php` : cas `ruleid` (doivent être détectés) et `ok` (ne doivent pas l'être). Exclu du scan par `.semgrepignore`, et des secrets par `gitleaks.toml`.

```powershell
docker run --rm -v "${PWD}:/src" -w /src semgrep/semgrep:1.188.0 semgrep scan --test --metrics off --config security/semgrep/regles security/semgrep/tests
```

### Gitleaks (`security/gitleaks.toml`)

Règles par défaut + `roundcube-des-key` : 24 caractères après `ROUNDCUBEMAIL_DES_KEY=` ou `['des_key'] =`, entropie ≥ 3, à l'exclusion des références `${…}` et du mot `changeme`. Exceptions globales : `.env.example`, `security/semgrep/tests/`.

### Image durcie (`app/Dockerfile`)

`apt-get upgrade` puis `apt-get purge --auto-remove` de `autoconf dpkg-dev file g++ gcc make pkg-config re2c libc6-dev linux-libc-dev libglib2.0-dev`. La liste `php -m` est comparée avant et après : le build échoue si un module PHP disparaît. Validation : pile reconstruite, conteneurs `healthy`, connexion Roundcube réussie.

### Captures GitHub (`scripts/captures_github.py`)

Le dépôt étant privé, Playwright ne peut pas ouvrir les pages d'Actions. Le script lit l'exécution par l'API (`gh api` : run, jobs, annotations, artefacts), rend le `resume.md` de la gate avec l'API Markdown de GitHub, et capture trois vues (13 à 15), marquées « reconstitution locale » en pied de page.

```powershell
.venv\Scripts\python scripts/captures_github.py            # dernière exécution de security.yml
.venv\Scripts\python scripts/captures_github.py --run <id>
```

## Phase 7 — Politique de blocage

### Dépôt et protection de `main`

```powershell
gh repo edit --visibility public --accept-visibility-change-consequences
gh api -X PUT repos/Adam-Mabrouk/devsecops-webmail/branches/main/protection --input protection.json
gh api repos/Adam-Mabrouk/devsecops-webmail/branches/main/protection   # vérifier
```

`protection.json` :

```json
{
  "required_status_checks": { "strict": true,
    "checks": [ { "context": "Security gate (politique de blocage)", "app_id": 15368 } ] },
  "enforce_admins": true,
  "required_pull_request_reviews": { "required_approving_review_count": 0, "dismiss_stale_reviews": true },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_conversation_resolution": true
}
```

Le nom du check est le `name:` du job `security-gate` : le renommer imposerait de mettre à jour la protection, sinon toutes les PR resteraient en attente d'un check qui n'arrive jamais. `app_id` 15368 = GitHub Actions.

### `security/exceptions.yml`

```yaml
exceptions:
  - reference: libxml2-critique          # nom court affiché dans le Job Summary
    ids: [CVE-2026-6653]                 # CVE ou identifiants de règle (obligatoire)
    outils: [trivy-image]                # facultatif
    composants: [libxml2]                # facultatif (paquet, fichier)
    justification: …                     # obligatoire
    mesures: …                           # facultatif
    accepte_par: Adam Mabrouk (…)        # obligatoire
    date: 2026-12-04                     # obligatoire
    expiration: 2027-01-03               # obligatoire, ≤ date + durée max de la sévérité
```

Paramètres dans `security/policy.yml`, section `exceptions` : `fichier`, `duree_max_jours` (30 / 90 / 180 / 365), `alerte_avant_expiration_jours` (14), `outils_sans_exception` (`[gitleaks]`).

```powershell
# Squelette d'exceptions pour les Critical/High bloquants non couverts (à compléter à la main)
python scripts/security_gate.py --rapports reports/run --proposer-exceptions
# Simuler une date future (échéance des exceptions)
$env:GATE_DATE = "2027-01-10"; python scripts/security_gate.py --rapports reports/run --sortie reports/gate
```

Sorties ajoutées : section « Risques acceptés » du Job Summary (responsable, échéance, nombre de résultats couverts, état), `exceptions` dans `resultat.json`, métrique `security_findings_accepted{severity}`.

### Workflow `security.yml`

- Envoi SARIF : `continue-on-error` retiré, remplacé par `if: github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository`.
- `schedule: cron "0 6 * * 1"` : exécution chaque lundi sur `main`.

### Image et compose (exécution sans root)

| Fichier | Modification |
|---|---|
| `app/Dockerfile` | `Listen 8080`, `<VirtualHost *:8080>`, `/tmp/roundcube-temp` attribué à `www-data`, `USER 33:33`, `EXPOSE 8080`, healthcheck sur `localhost:8080` |
| `docker-compose.app.yml` | `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]` pour `roundcube` |
| `traefik/dynamic.yml` | Service `roundcube` → `http://roundcube:8080` |
| `observability/prometheus/prometheus.yml` | Sonde « Roundcube (direct) » → `http://roundcube:8080/` |

Après une modification de `traefik/dynamic.yml`, lancer `docker compose -f docker-compose.app.yml restart traefik` : la surveillance de fichier de Traefik ne voit pas les modifications faites depuis Windows.

### Captures GitHub (`scripts/captures_github.py`, réécrit)

Vraies captures Playwright des pages publiques (exécutions, artefacts, PR, checks). Les pages réservées aux utilisateurs connectés sont prises avec `--connecte` (voir la phase 10 bis) ; les reconstitutions du Job Summary ont été retirées.

```powershell
.venv\Scripts\python scripts/captures_github.py --run-main <id> --run-bloque <id> --pr <numéro>
```

## Phase 8 — DAST

### `security/zap/automation.yaml`

| Élément | Valeur |
|---|---|
| Image | `zaproxy/zap-stable:2.17.1@sha256:d0fa70b1…9437c` (workflow) |
| Contextes | `webmail-public` (baseline) ; `webmail-connecte` (exclut `_task=logout`, `_action=logout`, `_task=login`, `_action=delete|purge|expunge|move|…`) |
| Jobs | `replacer` (User-Agent) → spider public 2 min → passif → rapports baseline → `replacer` (cookie de session) → spider connecté 3 min, `postForm: false` → scan actif 10 min max (1 min par règle, 4 threads) → rapports |
| Variables | `${ZAP_CIBLE}` remplacée par `sed` avant lancement ; `${ZAP_COOKIE}` substituée par ZAP |
| Rapports | `zap-baseline.html/.json`, `zap-report.html` (modèle *modern*), `zap-report.json` (*traditional-json*, lu par la gate), `zap-report.sarif.json` |
| Lancement | `docker run --network host --shm-size=2g … zap.sh -cmd -port 8099 -autorun <plan>` |

### `scripts/zap_session.py`

```bash
ZAP_UTILISATEUR=… ZAP_MOT_DE_PASSE=… python scripts/zap_session.py --cible http://localhost:8080   # → en-tête Cookie
python scripts/zap_session.py --cible http://localhost:8080 --verifier "$ZAP_COOKIE"               # exit 0 si la session est ouverte
```

### `.github/workflows/deploy-dast.yml`

| Job | Étapes |
|---|---|
| `zap` (« Déploiement + OWASP ZAP », 45 min max) | `.env` aléatoire masqué → `docker compose up --build --wait` → session → ZAP → `--verifier` → artefacts `rapport-zap`, `journaux-dast` → `zap_sarif.py` → SARIF (catégorie `zap`, sauf PR de fork) → `docker compose down -v` |
| `security-gate-dast` | Téléchargement de `rapport-zap` → `security_gate.py --profil dast` → Job Summary → artefact `security-gate-dast` |

Permissions : `contents: read` ; `security-events: write` et `actions: read` pour le seul job ZAP.

### `scripts/zap_sarif.py`

Adapte le SARIF de ZAP à Code Scanning, qui n'accepte que des emplacements de fichiers du dépôt : `http://localhost:8080/?_task=login` devient `dast/localhost_8080/_task=login`, et la méthode et l'URL sont recopiées en tête du message.

### Politique (`security/policy.yml`) et gate

- `profil_par_defaut: securite` (outils de `security.yml`) ; profil `dast` : outil `zap`, seuils `high: {max: 0, action: bloquer}`, `medium: avertir`.
- Lecteur `zap` : `riskcode` 3/2/1/0 → high/medium/low/unknown ; `confidence` 0 (faux positif) ignorée ; identifiant = `alertRef` ; un résultat par type d'alerte, avec le nombre d'instances.
- Exceptions : seules celles dont les `outils` recoupent le profil sont évaluées.
- Nouvelle exception `csp-roundcube` (`10055-5`, `10055-6`, `10055-10`, outil `zap`, expiration 2027-06-02).

### Corrections

| Fichier | Réglage |
|---|---|
| `traefik/dynamic.yml` | `contentSecurityPolicy` : `default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; frame-src 'self' blob:; media-src 'self' blob:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'` |
| `app/config/custom.inc.php` | `trusted_host_patterns`, `session_samesite = 'Strict'` |
| `app/Dockerfile` | `ServerTokens Prod`, `ServerSignature Off` (`zz-masquage.conf`) |

### Captures

```powershell
.venv\Scripts\python scripts/captures.py --sans-trafic --seulement zap-rapport,loki-zap,dashboards-zap --depuis now-45m
.venv\Scripts\python scripts/captures_github.py --dast <id d'exécution de deploy-dast.yml>
```

## Phase 9 — DefectDojo et métriques de sécurité

### `docker-compose.security.yml`

DefectDojo 3.5.400 (nginx, uWSGI, Celery beat et worker, `initializer`, PostgreSQL 18.6, Valkey 9.1.2) et `security-exporter`. Images épinglées par empreinte, secrets dans `.env` (`DD_ADMIN_USER`, `DD_ADMIN_PASSWORD`, `DD_DATABASE_PASSWORD`, `DD_SECRET_KEY`, `DD_CREDENTIAL_AES_256_KEY`, `DD_EXPORTER_TOKEN`), interface sur `127.0.0.1:8081`, réseau interne `defectdojo-net`. L'`initializer` porte le label `webmail.tache-ponctuelle=true` (ignoré par l'alerte ConteneurArrete).

```powershell
docker compose -f docker-compose.security.yml up -d --wait
python scripts/sync_defectdojo.py --init-lecteur      # une fois : compte et jeton de l'exporter
docker compose -f docker-compose.security.yml up -d security-exporter   # relit DD_EXPORTER_TOKEN
python scripts/sync_defectdojo.py                     # import des dernières exécutions de main
```

### `scripts/sync_defectdojo.py`

| Option | Effet |
|---|---|
| (aucune) | dernières exécutions terminées de `security.yml` et `deploy-dast.yml` sur `main` |
| `--run-securite <id>`, `--run-dast <id>` | une exécution précise (ex. celle d'une branche de démonstration) |
| `--sans-telechargement` | réimporte `reports/defectdojo/` sans retélécharger |
| `--init-lecteur` | crée ou réinitialise le compte `exporter-metriques` et écrit son jeton dans `.env` |

Authentification : `DEFECTDOJO_API_KEY` si renseigné, sinon le compte administrateur du `.env`.

### `observability/security-exporter/`

`exporter.py` (port 9120), `Dockerfile` (Python 3.13.18-slim, utilisateur 65534, contrôle de santé), `requirements.txt` (PyYAML par empreinte). Variables : `DD_URL`, `DD_TOKEN`, `DD_PRODUIT`, `GITHUB_DEPOT`, `GITHUB_BRANCHE`, `WORKFLOWS`, `EXCEPTIONS`, `INTERVALLE_DD` (60 s), `INTERVALLE_GH` (300 s). Prometheus le collecte toutes les 60 s (job `security-exporter`).

### Alertes (`observability/prometheus/alert.rules.yml`)

`VulnerabiliteCritique` (titre « Nouvelle vulnérabilité critique »), `ExceptionSecuriteExpireBientot` (< 7 jours), `SourceSecuriteInjoignable` (15 min) ; tests dans `tests/alert.rules.test.yml`.

### Tableau de bord Sécurité

Sections « Vulnérabilités actives (DefectDojo) », « Exceptions de sécurité » et « Pipelines GitHub Actions » générées par `scripts/generer_dashboards.py`.

### Captures (`scripts/captures.py`)

`--seulement defectdojo` (31 à 34, pendant que la vulnérabilité de démonstration est active), `--seulement correction` (35, 36).

## Phase 10 — Tests de charge (k6)

### `load-tests/k6/scenario.js`

| Variable | Rôle |
|---|---|
| `PROFIL` | `smoke`, `charge`, `stress` ou `pic` (défaut : `smoke`) |
| `CIBLE` | URL du webmail (défaut : `http://traefik`, sur `webmail-net`) |
| `K6_UTILISATEUR`, `K6_MOT_DE_PASSE` | compte de test (construit à partir de `TEST_USER_LOGIN`, `MAIL_DOMAIN`, `TEST_USER_PASSWORD`) |
| `REFLEXION` | temps de réflexion entre deux actions, en secondes (défaut : 1) |

Seuils : `http_req_duration p(95)<800`, `http_req_failed rate<0.01`, `checks rate>0.99`. Étiquettes système conservées : `status`, `method`, `name`, `scenario`, `expected_response`, `check`, `error_code` (pas d'`url`). Métriques ajoutées : `webmail_echecs_fonctionnels{etape}` (compteur), `webmail_emails_envoyes`, `webmail_parcours_duree`.

### Service `k6` (`docker-compose.observability.yml`, profil compose `charge`)

`grafana/k6:2.4.0` épinglé par empreinte ; `read_only`, `no-new-privileges`, 1 Gio, label `webmail.tache-ponctuelle=true`. Sortie `experimental-prometheus-rw` vers `http://prometheus:9090/api/v1/write`, `K6_FEATURES=native-histograms`, marqueurs de fin de série (`K6_PROMETHEUS_RW_STALE_MARKERS`), envoi toutes les 5 s, sans télémétrie (`K6_NO_USAGE_REPORT`). Résumé JSON : `load-tests/k6/results/<testid>.json` (dossier ignoré par Git).

```powershell
docker compose -f docker-compose.observability.yml run --rm -e PROFIL=charge k6   # lancement direct
python scripts/test_charge.py charge                                               # recommandé
```

### `scripts/test_charge.py`

| Option | Effet |
|---|---|
| `smoke charge stress pic` | lance les profils l'un après l'autre (pause de 180 s entre deux, `--pause`) |
| `--analyser <testid>…` | recalcule les résultats d'exécutions déjà faites |

Avant chaque profil : veille de Windows bloquée, boîte de test vidée par lots (IMAP), un e-mail déposé (SMTP). Après : `<testid>.txt` (sortie du terminal), `<testid>-analyse.json` et `.md`. Le découpage en paliers (`PALIERS`) reprend celui du scénario.

### Tableaux de bord (`scripts/generer_dashboards.py`)

- `tests-de-charge.json` (uid `dsw-k6`) : variable `testid` ; vue d'ensemble, charge et réponse, détail par étape, effet sur la plateforme.
- Application : rangée « Tests de charge (k6) » ; Infrastructure : rangée « Parcours web pendant les tests de charge (k6) ».

### Sondes et alerte du serveur mail

- `observability/blackbox/blackbox.yml` : modules `imap_capability` et `smtp_ehlo` (dialogue `query_response`, commandes terminées par `\r` : blackbox ajoute `\n`, d'où CRLF).
- `prometheus.yml` : jobs `blackbox-imap` et `blackbox-smtp` (mêmes labels `cible` qu'avant) ; `blackbox-tcp` ne sonde plus que PostgreSQL.
- `alert.rules.yml` : `ServeurMailIndisponible` (`probe_success{job=~"blackbox-imap|blackbox-smtp"} == 0` pendant 1 min, critical) ; test unitaire dans `tests/alert.rules.test.yml`.

### Sonde de contenu de la page de connexion (phase 10, optimisation)

- `observability/blackbox/blackbox.yml` : module `http_webmail_contenu` (HTTP 200 exigé, `fail_if_body_not_matches_regexp` : `id="rcmloginuser"` ; `fail_if_body_matches_regexp` : « Oops... something went wrong », `<title>Internal Error</title>`, textes d'erreur de base de données en anglais et en français).
- `prometheus.yml` : job `blackbox-webmail-contenu`, cible `http://traefik:80/?_task=login`, label `cible="Webmail (page de connexion fonctionnelle)"`.
- `alert.rules.yml` : `WebmailPageErreur` (`probe_success{job="blackbox-webmail-contenu"} == 0` pendant 1 min, critical) ; test unitaire (sonde HTTP verte, sonde de contenu rouge : seule `WebmailPageErreur` part).
- Tableau Application : la tuile « Disponibilité du webmail » utilise désormais cette sonde.

### `.github/workflows/deploy-dast.yml`

| Job | Étapes |
|---|---|
| `k6-smoke` (nouveau) | `.env` éphémère (`scripts/env_ephemere.sh`) → `docker compose -f docker-compose.app.yml up --wait` → `docker run grafana/k6` (profil `smoke`, `--summary-export`) → Job Summary (jq) → artefact `k6-smoke` → arrêt de la pile |
| `zap` | création du `.env` déplacée dans `scripts/env_ephemere.sh` (même contenu) |

### Captures (`scripts/captures.py`)

`--seulement k6` (37 à 42), `--seulement alerte-mail` (43, 44, pendant l'alerte `ServeurMailIndisponible`), `--seulement mail-latence` (45, après un pic). `--seulement optimisation` (46, 47, 50 : stress avant | après côte à côte, `--k6-avant TESTID`), `--seulement page-erreur --depuis <ms> --jusqua <ms>` (48, 49).

### Corrections de performance (phase 10, optimisation)

- `app/Dockerfile` : `MaxRequestWorkers 80` (prefork), vérifié par `grep` à la construction.
- `docker-compose.app.yml` : `db` lancé avec `-c max_connections=100` (à modifier avec `MaxRequestWorkers`) ; `mailserver` : `JAVA_OPTS` = `-Djava.net.preferIPv4Stack=true -Xms640m -Xmx640m -XX:+UseG1GC`, `mem_limit: 1g`.
- `scripts/test_charge.py` : option `--vider-paliers` (INBOX réduite aux 100 plus récents et Sent vidé au début de chaque palier), comptage des « too many clients » et des `OutOfMemoryError` dans `docker logs`.

### Alerting corrigé (phase 10, section 9 du rapport)

- `alert.rules.yml` : `TauxErreurs5xxEleve` sur `traefik_entrypoint_requests_total{entrypoint="web"}` ; `TraefikAucunServeurSain` (critical) ; `WebmailIndisponible`, `WebmailPageErreur`, `ServeurMailIndisponible` : `avg_over_time(probe_success[5m]) < 0.8`, `for: 30s` ; `ImapEnEchecRecent` (info, `min_over_time(probe_success{job="blackbox-imap"}[7m]) == 0`), source d'inhibition.
- `alertmanager.yml` : récepteur vide `aucun` (route de `ImapEnEchecRecent`) ; route `ForceBruteConnexion` avec `group_wait: 45s` ; inhibition `ImapEnEchecRecent` → `ForceBruteConnexion`.
- `mailserver/Dockerfile` + `mailserver/jmx-exporter.yml` : agent JMX exporter 1.7.0 (`ADD --checksum`), `-javaagent:/opt/jmx/jmx_prometheus_javaagent.jar=9404:/opt/jmx/config.yml` dans `JAVA_OPTS` ; job Prometheus `greenmail-jvm` (`mailserver:9404`, port non publié).
- `load-tests/k6/scenario.js` : profil `stresscourt`. `scripts/test_charge.py` : tas Java et ramasse-miettes de GreenMail par palier.
- `scripts/verifier_inhibition.py` : test de l'inhibition par l'API d'Alertmanager (alertes synthétiques `verification="inhibition"`, expirées à la fin).
- Vérifications : `promtool test rules` ; `amtool check-config` et `amtool config routes test --config.file=/etc/alertmanager/alertmanager.yml alertname=ImapEnEchecRecent` (→ `aucun`).
- `scripts/captures.py` : `--seulement alerting-direct` (51, 52, pendant l'effondrement), `--seulement alerting-apres` (53 à 55).

## Phase 10 bis — Conformité au cahier des charges

### Démarrage

```powershell
docker compose -f docker-compose.app.yml up -d --wait
docker compose -f docker-compose.observability.yml up -d --build --wait     # + parcours-synthetique, incidents-github
docker compose -f docker-compose.security.yml up -d --build --wait          # + defectdojo-sync
docker compose -f docker-compose.deploiement.yml up -d --build --wait       # agent de déploiement
```

Variables `.env` ajoutées (modèle dans `.env.example`) :

| Variable | Rôle |
|---|---|
| `ROUNDCUBE_IMAGE` | Image Roundcube en service, écrite par l'agent après chaque déploiement réussi (vide = image locale `webmail-roundcube:local`) |
| `GHCR_UTILISATEUR`, `GHCR_JETON` | Facultatifs : lecture du registre si le paquet devient privé |
| `GITHUB_TOKEN` | Jeton GitHub **local uniquement** : `defectdojo-sync` (Actions en lecture) et `incidents-github` (Issues en lecture/écriture). Recommandé : jeton à granularité fine, limité à ce dépôt |
| `SYNTHETIQUE_PASSWORD` | Mot de passe du compte `synthetique@` (parcours synthétique) |

### 1. Livraison continue

- `.github/workflows/security.yml` : sur `main` uniquement, l'image analysée par Trivy est conservée 3 jours (artefact `image-webmail`, `docker save`) ; labels OCI `source`, `revision`, `title`, `description`.
- `.github/workflows/deploy-dast.yml` : la gate DAST écrit `commit-teste.env` (`COMMIT`, `RUN_SECURITE`), artefact `commit-teste`.
- `.github/workflows/publication.yml` (« Publication de l'image ») :
  - Déclencheurs : `workflow_run` sur « Déploiement et DAST » réussi sur `main`, ou `workflow_dispatch` (variante `normale` ou `demo-cassee`).
  - Vérifications : la DAST a été lancée par un `workflow_run`, et l'exécution Sécurité est sur `main`, réussie, pour le même commit.
  - Étapes : `docker load` de l'image, puis `docker push` en `:<SHA>` et `:main`, puis `cosign sign` sur l'empreinte et `cosign verify` (identité `publication.yml@refs/heads/main`, émetteur `token.actions.githubusercontent.com`).
  - Permissions : `packages: write`, `id-token: write`.
- `deploiement/agent.py`, image `deploiement/Dockerfile` (docker CLI, compose et cosign copiés depuis des images épinglées ; utilisateur 65534), `docker-compose.deploiement.yml` :
  - L'agent lit toutes les 60 s l'empreinte de `ghcr.io/adam-mabrouk/devsecops-webmail/webmail-roundcube:main`, puis vérifie sa signature avec cosign.
  - Il déploie avec `docker compose -p webmail-app up -d --no-deps --no-build --pull never --wait roundcube`, en passant `ROUNDCUBE_IMAGE=<dépôt>@<empreinte>`.
  - Il attend 20 s, puis lance 6 sondes blackbox (`http_webmail_contenu` et `http_2xx`) espacées de 10 s. Seuil : 5 sondes sur 6 **et** la dernière réussie, sinon retour arrière vers l'image précédente.
  - Il crée une annotation Grafana (étiquettes `deploiement` + `succes` ou `retour-arriere`), conserve son état dans le volume `deploiement-etat` (versions refusées) et expose ses métriques sur `:9130`.
  - Accès Docker via `tecnativa/docker-socket-proxy` sur le réseau `deploiement-interne` (`internal: true`), `POST=1`, `EXEC=0`, `BUILD=0`.
- `docker-compose.app.yml` : `roundcube.image: ${ROUNDCUBE_IMAGE:-webmail-roundcube:local}`.
- `deploiement/demo-cassee/` (`DEMO VULNERABLE`) : image dérivée dont la base de données est injoignable, pour démontrer le retour arrière (`gh workflow run publication.yml -f variante=demo-cassee`).
- Alertes : `DeploiementAnnule`, `SignatureImageRefusee` (critical), `AgentDeploiementInjoignable`. Tableau Application : rangée « Livraison continue » ; annotations violettes sur tous les tableaux.

### 2. Synchronisation DefectDojo automatique

- `scripts/sync_defectdojo.py --boucle 300 --port-metriques 9121` :
  - Il interroge l'API REST GitHub (jeton `GITHUB_TOKEN`, sinon `gh auth token`) et importe chaque nouvelle exécution terminée sur `main` de `security.yml` et `deploy-dast.yml`.
  - Il ne télécharge que les artefacts de rapports. La redirection de téléchargement est suivie sans l'en-tête d'authentification, et chaque archive est vérifiée contre les chemins sortant du dossier.
  - Métriques : `defectdojo_sync_total{resultat}`, `defectdojo_sync_*_timestamp_seconds`.
- `security/defectdojo-sync/` (Dockerfile, dépendances épinglées), service `defectdojo-sync` de `docker-compose.security.yml` (volume `defectdojo_sync`). Alerte `SynchronisationDefectDojoEnRetard` (aucune vérification depuis 30 min).

### 3. Expérience utilisateur

- `load-tests/k6/synthetique.js`, service `parcours-synthetique` de `docker-compose.observability.yml` :
  - Exécution : un parcours par minute (`constant-arrival-rate`). Le processus dure 24 h, puis Docker le relance. Compte `synthetique@` (ajouté aux utilisateurs GreenMail).
  - Étapes : connexion, boîte, ouverture du plus récent, envoi à soi-même ; puis suppression du message lu et déconnexion.
  - Métriques : `k6_synthetique_etape_duree_seconds` (histogramme natif), `k6_synthetique_etape_total{etape,resultat}`, `k6_synthetique_parcours_total{resultat}`, `k6_synthetique_apdex_total{etape,categorie}` ; toutes les séries reçoivent +0 à chaque parcours (sinon elles deviennent « stale »).
- `observability/prometheus/experience.rules.yml` (un seul groupe : enregistrements puis alertes) :
  - Enregistrements : SLI sur 5 min à 30 j, taux de consommation du budget, budget restant, Apdex (T = 0,5 s) global et par étape.
  - Alertes : `BudgetErreurConsommationRapide` (14,4× sur 1 h et 5 min, critical), `BudgetErreurConsommationLente` (6× sur 6 h et 30 min), `ApdexDegrade` (< 0,70), `ParcoursSynthetiqueAbsent`.
- Tableau « Expérience utilisateur » (`dsw-experience`, généré).

### 4. Détection d'anomalies

`observability/prometheus/anomalies.rules.yml` (étiquette `detection: dynamique` ou `prevision`) :
- Trafic et latence p95 : moyenne et écart-type sur `[1h] offset 15m`, score z (planchers d'écart-type 0,1 req/s et 0,02 s). Alertes `TraficAnormal` et `LatenceAnormale`.
- Même heure : `offset 1d`, moyenné avec `offset 1w` quand il existe. Alerte `TraficInhabituelPourLHeure` (× 3 ou ÷ 3).
- Connexions échouées toutes adresses confondues : `ConnexionsEchoueesAnormales` (force brute distribuée).
- `predict_linear` :
  - `DisqueBientotPlein` (tendance 6 h, à 24 h) ;
  - `MemoireConteneurSaturationPrevue` (tendance 1 h, à 2 h, usage > 60 %) ;
  - `MemoireHoteSaturationPrevue` ;
  - `TasJavaGreenMailSaturationPrevu` (tendance 30 min, à 1 h).
- Tableaux : rangée « Détection d'anomalies » (Application), rangée « Prévision de saturation » (Infrastructure ; axe borné à 200 %, projection mémoire limitée aux conteneurs démarrés depuis plus d'une heure).

### 5. Gestion des incidents

- `docs/runbooks/` : une procédure par alerte (30) et un index. Le test `tests/test_supervision.py` vérifie que chaque alerte a son runbook, et inversement.
- `observability/alertmanager/templates/mail.tmpl` : modèle `mail.runbook` (lien `…/blob/main/docs/runbooks/<alerte>.md`), ligne « Procédure » (texte) et bouton « Procédure (runbook) » (HTML).
- `observability/incidents-github/webhook.py`, service `incidents-github` (aucun port publié, lecture seule, 64 Mio) :
  - `POST /alertmanager` : pour chaque alerte critical, ouvre une issue (étiquettes `incident`, `critical` et domaine), avec le résumé, la description, le runbook et l'empreinte de l'alerte en commentaire HTML.
  - À la résolution, il commente (heure, durée) puis ferme l'issue (`completed`).
  - Pas de doublon : il cherche les issues ouvertes qui portent la même empreinte.
  - `GET /metrics` : `incidents_github_total{action}`.
- `alertmanager.yml` : première route `severity="critical"` → récepteur `incidents-github` (`continue: true`, `group_wait: 45s`, `send_resolved: true`).

### 6. Tests automatisés (job « Tests », check obligatoire)

| Étape | Contenu |
|---|---|
| pytest (`tests/`, `tests/requirements.txt`) | `security_gate.py` (sévérités, seuils, secret, rapport manquant), `agent.py` (décision de santé, `.env`, cycle complet simulé : succès, retour arrière + liste noire, signature refusée), `webhook.py` (ouverture, doublon, fermeture, warning ignorée), `sync_defectdojo.py` (artefacts autorisés, archive piégée), `test_charge.py`, cohérence alertes ↔ runbooks ↔ modèle d'e-mail, tableaux JSON identiques au générateur, images épinglées |
| promtool | `check rules` + `test rules` pour `alert`, `experience` et `anomalies` |
| amtool | `check-config` + 3 cas de routage (critical → issues + e-mail, warning → e-mail, info → aucun) |
| Semgrep | `semgrep scan --test` des règles maison (déplacé depuis le job SAST) |
| Test fonctionnel (`tests/fonctionnel/test_webmail.py`) | Pile applicative démarrée dans le runner (`env_ephemere.sh`) ; page de connexion et en-têtes de sécurité, mot de passe refusé, connexion, envoi, réception vérifiée par IMAP, lecture dans Roundcube, déconnexion |

Résumé JUnit dans le Job Summary (`tests/resume_junit.py`), artefact `resultats-tests`. En local : `python -m pytest tests` (le test fonctionnel s'exécute si `WEBMAIL_URL`, `WEBMAIL_UTILISATEUR` et `WEBMAIL_MOT_DE_PASSE` sont définis).

Protection de `main` : checks obligatoires « Security gate (politique de blocage) » **et** « Tests » (`gh api -X PUT repos/{owner}/{repo}/branches/main/protection`).

### Captures

- `scripts/captures.py --seulement livraison,experience,anomalies,mail-runbook --depuis <ms> --jusqua <ms>` : captures 58 à 63.
- `scripts/captures_github.py --phase10bis <exécution de publication.yml> --issue <n> [--run-tests <exécution>]` : captures 56, 57, 64, 65, 66.
- `scripts/captures_github.py --connecte --run-main <id> --run-bloque <id> --dast <id> --effacer-session` : pages réservées aux utilisateurs connectés.
  - Captures : 14, 19 et 28 (vrais Job Summary), 22 (règle de protection de `main`, page d'édition), 30 (code scanning filtré sur ZAP).
  - Chromium s'ouvre en mode visible sur la page de connexion, et l'utilisateur se connecte lui-même. Le script ne demande ni ne lit aucun mot de passe, et ne clique sur rien.
  - La session est enregistrée hors du dépôt (`%USERPROFILE%\.github-session-captures.json`, refusée si elle est dans le dépôt), puis supprimée avec `--effacer-session`.

## Phase 11 — Scénario de démonstration

| Élément | Configuration |
|---|---|
| Protection de `main` | Checks obligatoires : « Security gate (politique de blocage) », « Tests », **« Security gate DAST (ZAP) »** (ajouté par `POST repos/{owner}/{repo}/branches/main/protection/required_status_checks/contexts`) |
| `demo/phase11/*.modele` | Plugin `annuaire_demo` : version vulnérable (`DEMO VULNERABLE`, `{{CLE_FACTICE}}` remplacé à la création) et corrigée ; activation `$config['plugins'][] = 'annuaire_demo'` (fichier inclus après `ROUNDCUBEMAIL_PLUGINS`) |
| `scripts/demo_plugin.py` | Crée `demo-vulnerabilite` / `demo-correction` depuis `origin/main` dans un `git worktree` temporaire ; ajoute au Dockerfile `COPY plugins/annuaire_demo/ /usr/src/roundcubemail/plugins/annuaire_demo/` (arbre source recopié par le script de démarrage) ; vérifie la détection de la clé avec Gitleaks 8.30.1 en local |
| `scripts/demo_soutenance.py` | 15 étapes, modes `rapide` (`--preparer` 1 h avant) et `complet` ; `--etape`, `--liste`, `--sans-navigateur`, `--simuler` ; état `reports/demo/etat.json`, chronométrage `reports/demo/chrono-*.md` ; checks attendus : les trois checks obligatoires |
| `scripts/remise_a_zero_demo.py` | Ferme les PR et supprime les branches de démo, retire le plugin de `main` (PR `demo-remise-a-zero`, fusionnée quand les checks sont verts), réimporte `main` dans DefectDojo, vide `alertes@`, vérifie tout, relevé RAM/CPU (seuils 85 % / 80 %) |
| `scripts/sync_defectdojo.py` (image `defectdojo-sync:1.1.0`) | Sévérités alignées sur `policy.yml` : Semgrep selon `security-severity` (≥ 9 Critical, ≥ 7 High, ≥ 4 Medium), y compris pour les résultats déjà connus ; Gitleaks → Critical |
| `scripts/captures_github.py` | `--connecte --pr-bloquee <n>` (capture 21) ; `--phase11 <PR vulnérable> <PR corrigée>` (68 à 71) ; pages chargées en `load` + attente |
| `scripts/captures.py` | Groupes `demo-vuln` (72 à 74) et `demo-k6` (75 à 77) |

## Phase 12 — Documentation finale

| Élément | Configuration |
|---|---|
| `scripts/generer_rapport.py` | Source unique `docs/rapport.md`. Met à jour le sommaire et l'index des captures (marqueurs `<!-- sommaire -->`, `<!-- index-captures -->`) ; contrôles : images présentes, toutes les captures citées, numérotation continue, légende « Capture N — » au bon numéro, sections numérotées sans trou, ancres valides (ancres GitHub, aussi depuis les autres `.md`) ; `--verifier` : contrôles seuls ; `--captures` : captures 78 et 79 |
| Rendu des schémas | `minlag/mermaid-cli:12.0.1@sha256:18938e53…` en conteneur, PNG à l'échelle 2, cache `reports/rapport/mermaid/` (empreinte du source) |
| Word | pandoc 3.14, lecture `gfm` (ancres identiques à GitHub), filtre Lua (sauts de page `<!-- saut-de-page -->`, image et légende séparées), modèle dérivé du modèle pandoc : 10,5 pt, `fr-FR`, code 9 pt, tableaux bordés, figures centrées |
| PDF | pandoc → HTML autonome (`--embed-resources`, CSS A4) → Chromium (Playwright) `page.pdf`, pied de page numéroté ; pas de LaTeX |
| Vérifications | Nombre d'images intégrées (`word/media/` du `.docx`, images distinctes du PDF via PyMuPDF 2.2) égal à captures + schémas |
| `scripts/requirements-captures.txt` | + `pymupdf==2.2` |
