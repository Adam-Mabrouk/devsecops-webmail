# Rapport de projet — Plateforme intégrée DevSecOps + Observabilité pour un webmail

> Rapport consolidé, mis à jour à la fin de chaque phase. Le détail des fichiers est dans [configurations.md](configurations.md), la justification des choix dans [architecture.md](architecture.md), les mesures brutes dans [resultats.md](resultats.md) et le déroulé de la démonstration dans [scenarios-demo.md](scenarios-demo.md).

## 1. Objectif

Construire **une seule plateforme** qui réunit :

1. la **sécurité applicative dans la chaîne CI/CD** : analyse statique (SAST), analyse des dépendances (SCA), détection de secrets, scan d'images, analyse dynamique (DAST), politique de blocage ;
2. l'**observabilité** de l'application déployée : métriques, logs, traces, tableaux de bord, alertes, tests de charge.

Les deux moitiés partagent la même architecture : la pipeline produit des métriques de sécurité (`security_findings`, `security_pipeline_status`) qui arrivent dans le même Prometheus, le même Grafana et le même Alertmanager que les métriques de production. Le tableau de bord *Sécurité* montre côte à côte les vulnérabilités trouvées dans le code et les attaques observées en production (force brute).

L'application cible est **Roundcube**, un webmail PHP open source très déployé, donc une cible réaliste pour les outils de sécurité.

## 2. Architecture d'ensemble

```mermaid
flowchart LR
    dev[Développeur] -->|push / PR| gh[GitHub Actions]
    gh --> sec[Gitleaks · Semgrep · Trivy fs · Trivy image]
    sec --> gate{security-gate<br/>policy.yml}
    gate -->|OK| app
    subgraph app[Application — webmail-net]
        tr[Traefik :8080] --> rc[Roundcube] --> pg[(PostgreSQL)]
        rc --> gm[GreenMail SMTP/IMAP]
    end
    tr -->|métriques| prom[(Prometheus)]
    tr -->|traces OTLP| otel[OTel Collector] --> tempo[(Tempo)]
    app -->|logs| alloy[Alloy] --> loki[(Loki)]
    prom & loki & tempo --> graf[Grafana]
    prom --> am[Alertmanager] -->|e-mail| gm
```

| Couche | Outils (versions épinglées) |
|---|---|
| Application | Traefik v3.8.0, Roundcube 1.7.7 (image du projet), PostgreSQL 17.12, GreenMail 2.1.16 |
| Métriques | Prometheus v3.16.0, node_exporter v1.13.1, cAdvisor v0.61.1, blackbox_exporter v0.29.1 |
| Logs | Loki 3.7.11, Grafana Alloy v1.22.0, docker-socket-proxy v0.4.2 (lecture seule) |
| Traces | OpenTelemetry Collector 0.166.0, Tempo 2.10.10 |
| Visualisation et alertes | Grafana 13.3.2, Alertmanager v0.35.1 |
| CI/CD et sécurité | GitHub Actions, Gitleaks, Semgrep, Trivy (phase 6) ; ZAP, DefectDojo, k6 (phases suivantes) |

## 3. Déroulement par phase

### Phase 1 — Initialisation

**Objectif** : un dépôt propre et sûr dès le premier commit.

**Réalisation** :

- dépôt Git privé `Adam-Mabrouk/devsecops-webmail` sur GitHub, arborescence cible créée (`app/`, `security/`, `observability/`, `scripts/`, `docs/`…) ;
- `.gitignore` excluant `.env`, les clés, les rapports de scan et les données locales ; `.env.example` comme modèle sans aucune valeur réelle ;
- `.gitattributes` forçant les fins de ligne LF (sinon Git sous Windows convertit les scripts en CRLF et casse leur exécution dans les conteneurs Linux) ;
- vérification de Docker Desktop (backend WSL2) et de Docker Compose.

**Résultat** : base de travail versionnée, sans secret, prête pour la CI.

### Phase 2 — Application

**Objectif** : un webmail fonctionnel en local, avec un vrai serveur de base de données et un vrai serveur mail.

**Réalisation** (`docker-compose.app.yml`) :

- **Roundcube** construit depuis `app/Dockerfile` (image officielle épinglée + `custom.inc.php`) : avoir sa propre image permet de la scanner avec Trivy et d'y ajouter plus tard le plugin de démonstration ;
- **PostgreSQL** sans port publié ; **GreenMail** à la place de MailHog, car Roundcube authentifie par IMAP et MailHog n'a pas d'IMAP ;
- durcissement de Roundcube : expiration de session à 30 min, session liée à l'IP, pas d'autocomplétion du mot de passe, `X-Frame-Options`, journalisation des connexions sur stdout ;
- variables obligatoires (`${VAR:?}`) : `docker compose` refuse de démarrer si `.env` est incomplet ; healthchecks et ordre de démarrage.

**Résultats** : les trois conteneurs `healthy`, connexion Roundcube réussie (HTTP 302 vers la boîte de réception), envoi et réception d'un e-mail, mauvais mot de passe refusé par IMAP, 18 tables créées dans PostgreSQL.

### Phase 3 — Observabilité

**Objectif** : les trois signaux (métriques, logs, traces) sur l'application, sans modifier Roundcube.

**Réalisation** :

- **Traefik devant Roundcube** : Roundcube n'expose ni métriques ni traces. Traefik apporte les métriques HTTP (requêtes, latence en histogramme, codes de statut), un span OpenTelemetry par requête et des logs d'accès JSON contenant le `TraceId`. Configuration par fichier, **sans accès au socket Docker** ;
- Prometheus avec node_exporter, cAdvisor et blackbox_exporter (sondes HTTP du webmail, TCP de SMTP, IMAP et PostgreSQL) ;
- Alloy (successeur de Promtail, en fin de vie) lit les logs à travers un `docker-socket-proxy` en lecture seule ;
- Traefik → OTel Collector → Tempo, qui génère aussi le graphe de services dans Prometheus ;
- Grafana provisionné par fichiers (sources de données, tableaux de bord), avec corrélation log → trace → logs ;
- interfaces d'administration publiées sur `127.0.0.1` uniquement.

**Résultats** : 18/18 cibles Prometheus UP, 7/7 sondes OK, IP réelle du client transmise à Roundcube, un log d'accès retrouve sa trace dans Tempo, graphe `user → traefik → roundcube`.

![Cibles Prometheus](captures/01-prometheus-targets.png)
*Capture 1 — Les 18 cibles Prometheus sont UP : application, infrastructure, sondes et pile d'observabilité.*

![Logs d'accès dans Loki](captures/02-grafana-loki-logs-acces.png)
*Capture 2 — Logs d'accès Traefik dans Loki ; la ligne dépliée propose « Voir la trace ».*

![Trace Tempo](captures/03-grafana-tempo-trace.png)
*Capture 3 — La trace correspondante dans Tempo (même `trace_id`) : span serveur Traefik puis span client vers Roundcube.*

![Graphe de services](captures/04-grafana-service-graph.png)
*Capture 4 — Graphe de services généré par Tempo : `user → traefik → roundcube`.*

**Difficultés** :

| Problème | Correction |
|---|---|
| Alloy ne recevait aucun log (le proxy refusait `GET /networks`) | `NETWORKS=1` en lecture seule dans le proxy |
| cAdvisor ne voyait aucun conteneur (il interroge aussi containerd, non relayé par le proxy) | Montage de `/var/run` en lecture seule : risque accepté et documenté |
| Loki bloqué en 503 après une mise en veille | Redémarrage de Loki ; surveillance par une sonde blackbox |
| Graphe de services limité à `user → traefik` | `peer.service` ajouté par le collecteur sur les spans clients |

### Phase 4 — Tableaux de bord

**Objectif** : trois points de vue sur la même plateforme.

**Réalisation** : tableaux *Infrastructure*, *Application* et *Sécurité* **générés par code** (`scripts/generer_dashboards.py`), non modifiables dans l'interface : toute modification passe par Git. Alloy transforme les lignes de connexion Roundcube en compteur Prometheus et en flux Loki (IP et compte visé). Les panneaux de vulnérabilités sont construits **avant** leurs sources, sur un contrat de métriques (`security_findings{severity,tool}`, `security_pipeline_status{workflow}`) que les phases 6 à 9 rempliront.

**Résultats** : 50 requêtes de panneaux renvoient des données ; les 7 requêtes de vulnérabilités sont vides et affichées en fond neutre, comme prévu ; les connexions échouées sont ventilées par IP (`172.30.0.1` : 12, `172.30.0.17` : 4).

![Tableau de bord Infrastructure](captures/05-dashboard-infrastructure.png)
*Capture 5 — Infrastructure : état des services, hôte et conteneurs (CPU, mémoire, réseau, disque).*

![Tableau de bord Application](captures/06-dashboard-application.png)
*Capture 6 — Application : débit, latence p50/p95/p99, erreurs 4xx/5xx, disponibilité, connexions, logs d'accès.*

![Tableau de bord Sécurité](captures/07-dashboard-securite.png)
*Capture 7 — Sécurité : vulnérabilités (en attente de la pipeline) et attaques observées (connexions échouées par IP et par compte).*

**Difficultés** : intervalle mal placé qui vidait la courbe des connexions, tableau Loki affiché en une seule barre, panneaux vides colorés à tort en vert ou rouge, taux de 4xx gonflé par une déconnexion sans jeton CSRF dans le script de trafic. Tous corrigés dans le générateur.

### Phase 5 — Alerting

**Objectif** : être prévenu d'une panne, d'une saturation ou d'une attaque, de manière démontrable.

**Réalisation** :

- 8 règles Prometheus : webmail indisponible, conteneur arrêté, CPU > 80 %, mémoire > 85 % de la limite, latence p95 > 1 s, 5xx > 5 %, force brute (> 10 échecs en 5 min par IP, calculée par une règle d'enregistrement Loki), vulnérabilité critique (alimentée par la phase 6) ;
- tests unitaires `promtool` (dont un cas « mise en veille de l'hôte » sans fausse alerte) ;
- Alertmanager : regroupement, inhibition des symptômes quand le webmail est down, e-mails HTML d'alerte et de résolution vers `alertes@webmail.local`, **lisibles dans Roundcube lui-même** ;
- `scripts/demo_alertes.py` qui provoque les incidents et vérifie la réception des e-mails.

**Résultats** : 4 alertes déclenchées (force brute, CPU, webmail indisponible, conteneur arrêté), 8 e-mails reçus (une alerte et une résolution pour chacune) ; l'alerte 5xx, conséquence de la panne, est bien inhibée.

![Prometheus Alerts](captures/08-prometheus-alertes.png)
*Capture 8 — Prometheus : alertes force brute et CPU en cours.*

![Alertmanager](captures/09-alertmanager.png)
*Capture 9 — Alertmanager : groupes d'alertes reçus avec leurs annotations.*

![Alertes actives](captures/10-dashboard-securite-alertes.png)
*Capture 10 — Panneau « Alertes actives » du tableau de bord Sécurité.*

![E-mail d'alerte](captures/11-mail-alerte.png)
*Capture 11 — E-mail d'alerte reçu dans Roundcube (boîte `alertes@`).*

![E-mail de résolution](captures/12-mail-resolution.png)
*Capture 12 — E-mail de résolution, avec l'heure de fin et la durée de l'incident.*

**Difficultés** :

| Problème | Correction |
|---|---|
| 15 fausses alertes « conteneur arrêté » au réveil d'une mise en veille | Comparaison au conteneur vu le plus récemment plutôt qu'à l'horloge ; test unitaire dédié |
| Alerte CPU retardée par un échantillon cAdvisor manquant | Fenêtre `rate` de 2 min |
| E-mails de résolution envoyés des heures plus tard | Le script de démo empêche la mise en veille de Windows |
