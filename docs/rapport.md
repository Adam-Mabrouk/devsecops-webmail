<div align="center">

# Plateforme intégrée DevSecOps et observabilité pour un webmail

### Sécuriser la chaîne CI/CD et superviser en production le webmail Roundcube

**Rapport de projet**

**Adam Mabrouk** — Polytechnicien

Décembre 2026 — soutenance du mercredi 9 décembre 2026

Dépôt : [github.com/Adam-Mabrouk/devsecops-webmail](https://github.com/Adam-Mabrouk/devsecops-webmail)

</div>

<!-- saut-de-page -->

## Sommaire

<!-- sommaire -->
- [1. Introduction et problématique](#1-introduction-et-problématique)
  - [1.1 Contexte](#11-contexte)
  - [1.2 Problématique](#12-problématique)
  - [1.3 Démarche](#13-démarche)
- [2. Objectifs](#2-objectifs)
  - [2.1 Les sept capacités attendues](#21-les-sept-capacités-attendues)
  - [2.2 Objectifs mesurables que je me suis fixés](#22-objectifs-mesurables-que-je-me-suis-fixés)
- [3. Architecture](#3-architecture)
  - [3.1 Vue d'ensemble](#31-vue-densemble)
  - [3.2 Composants et versions](#32-composants-et-versions)
  - [3.3 Justification des choix et alternatives écartées](#33-justification-des-choix-et-alternatives-écartées)
  - [3.4 Réseaux et exposition](#34-réseaux-et-exposition)
- [4. Réalisation par phase](#4-réalisation-par-phase)
  - [4.1 Phase 1 — Initialisation](#41-phase-1--initialisation)
  - [4.2 Phase 2 — Application](#42-phase-2--application)
  - [4.3 Phase 3 — Observabilité](#43-phase-3--observabilité)
  - [4.4 Phase 4 — Tableaux de bord](#44-phase-4--tableaux-de-bord)
  - [4.5 Phase 5 — Alerting](#45-phase-5--alerting)
  - [4.6 Phase 6 — Pipeline de sécurité](#46-phase-6--pipeline-de-sécurité)
  - [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques)
  - [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap)
  - [4.9 Phase 9 — DefectDojo : relier la sécurité à l'observabilité](#49-phase-9--defectdojo--relier-la-sécurité-à-lobservabilité)
  - [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6)
  - [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges)
  - [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout)
  - [4.13 Phase 12 — Documentation finale](#413-phase-12--documentation-finale)
  - [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance)
- [5. Résultats chiffrés](#5-résultats-chiffrés)
  - [5.1 Réduction des vulnérabilités](#51-réduction-des-vulnérabilités)
  - [5.2 Tests de charge : avant et après les corrections](#52-tests-de-charge--avant-et-après-les-corrections)
  - [5.3 Délais de détection et d'alerte](#53-délais-de-détection-et-dalerte)
  - [5.4 Chaîne push → production](#54-chaîne-push--production)
  - [5.5 Démonstration de bout en bout](#55-démonstration-de-bout-en-bout)
  - [5.6 Volume de la plateforme](#56-volume-de-la-plateforme)
- [6. Conformité au cahier des charges](#6-conformité-au-cahier-des-charges)
- [7. Limites et risques acceptés](#7-limites-et-risques-acceptés)
  - [7.1 Risques acceptés (décisions tracées)](#71-risques-acceptés-décisions-tracées)
  - [7.2 Limites connues](#72-limites-connues)
- [8. Conclusion et perspectives](#8-conclusion-et-perspectives)
  - [8.1 Bilan](#81-bilan)
  - [8.2 Ce que le projet m'a appris](#82-ce-que-le-projet-ma-appris)
  - [8.3 Perspectives](#83-perspectives)
- [Annexe A — Index des captures](#annexe-a--index-des-captures)
<!-- /sommaire -->

<!-- saut-de-page -->

## 1. Introduction et problématique

### 1.1 Contexte

Un webmail concentre des données sensibles : identifiants, correspondance, pièces jointes, carnets d'adresses. Il est exposé sur Internet et affiche du contenu venu de l'extérieur (le HTML des e-mails reçus). **Roundcube**, le webmail open source en PHP retenu ici, est très déployé (hébergeurs, universités, administrations). Il a déjà été attaqué en conditions réelles : la faille XSS CVE-2023-5631 a été exploitée par le groupe Winter Vivern en 2023, et la CVE-2025-49113 (exécution de code après authentification, par désérialisation) a été publiée en 2025. C'est une cible réaliste pour des outils de sécurité.

Dans la plupart des organisations, deux mondes coexistent sans se parler :

- la **sécurité applicative** vit dans la chaîne CI/CD : analyses de code, de dépendances, de secrets, d'images, puis tests d'intrusion automatisés ;
- l'**observabilité** vit en production : métriques, journaux, traces, tableaux de bord, alertes.

Chacun a ses outils, ses tableaux de bord et ses canaux d'alerte. Une vulnérabilité critique trouvée par la pipeline reste dans un rapport que personne ne lit. Une attaque par force brute observée en production n'est pas reliée au code qui l'a permise. Une version qui casse la connexion des utilisateurs est déployée parce que « la pipeline est verte ».

### 1.2 Problématique

> **Comment construire une plateforme unique qui empêche une vulnérabilité d'atteindre la production, puis qui détecte, mesure et signale ce qui se passe une fois l'application déployée, avec une même chaîne de décision et de notification pour la sécurité et pour l'exploitation ?**

Cette question en contient plusieurs :

- **Décider** : à partir de quand une vulnérabilité doit-elle bloquer une modification ? Comment accepter un risque sans l'oublier ?
- **Contraindre** : comment garantir qu'aucune modification n'atteint `main`, puis la production, sans être passée par les contrôles, y compris pour le propriétaire du dépôt ?
- **Voir** : comment savoir, du point de vue de l'utilisateur, que le webmail fonctionne vraiment, et pas seulement qu'il répond HTTP 200 ?
- **Relier** : comment faire en sorte qu'une vulnérabilité critique et une panne de production suivent le même chemin jusqu'à la personne d'astreinte ?

### 1.3 Démarche

Le projet a été mené en 12 phases successives (plus une phase 10 bis de mise en conformité, et une phase 13 qui ajoute la console de soutenance), chacune validée avant de passer à la suivante, avec ses tests, ses captures et sa mise à jour de ce rapport. Tout tourne en local avec Docker Compose sur un poste Windows, et le code est hébergé sur GitHub, dont la branche `main` est protégée.

## 2. Objectifs

### 2.1 Les sept capacités attendues

| # | Capacité attendue (cahier des charges) | Réponse apportée |
|---|---|---|
| 1 | Automatiser les contrôles de sécurité pendant le développement | `security.yml` à chaque push, chaque pull request et chaque lundi : Gitleaks, Semgrep, Trivy fs et image, job « Tests » ; `deploy-dast.yml` (OWASP ZAP) |
| 2 | Détecter les vulnérabilités du code, des dépendances et de l'application déployée | SAST (Semgrep + règles maison), SCA (Trivy), secrets (Gitleaks), DAST (ZAP, avec et sans session) |
| 3 | Surveiller en continu le fonctionnement après déploiement | Sondes blackbox (contenu de page, IMAP, SMTP), parcours synthétique chaque minute, contrôle de santé après chaque déploiement |
| 4 | Collecter et analyser métriques, logs et traces | Prometheus, Loki (via Alloy), Tempo (via OpenTelemetry Collector), corrélés dans Grafana |
| 5 | Mesurer l'expérience utilisateur et les performances | Apdex, SLO 99 % et budget d'erreur ; tests de charge k6 (smoke, charge, stress, pic) |
| 6 | Détecter les anomalies et alerter | 30 règles (seuils fixes, référence dynamique, prévisions, SLO) → Alertmanager → e-mail + issue GitHub, 30 runbooks |
| 7 | Appliquer une politique de blocage selon la criticité | `policy.yml` + `security_gate.py` : Critical → blocage, High > 3 → blocage, Medium → avertissement ; exceptions datées ; `main` protégée |

### 2.2 Objectifs mesurables que je me suis fixés

- **Aucune modification sur `main` sans contrôle** : trois checks obligatoires (security gate, gate DAST, tests), administrateurs compris.
- **Bloquer ce qui est corrigeable, suivre le reste** : 0 vulnérabilité corrigeable dans l'image, chaque risque accepté nominatif, justifié et daté.
- **Une seule chaîne d'alerte** : une vulnérabilité critique et une panne du webmail arrivent dans la même boîte, par le même Alertmanager.
- **Détecter en quelques minutes** : moins de 2 min pour une panne franche, moins de 5 min entre un push vulnérable et l'e-mail d'alerte.
- **Livrer en continu et sans risque** : du push à la production en moins de 10 min, retour arrière automatique si les sondes échouent.
- **Connaître les limites de l'application** : point de rupture mesuré, goulot identifié, amélioration vérifiée par un second test identique.

## 3. Architecture

### 3.1 Vue d'ensemble

La chaîne CI/CD (en haut) et l'application observée (en bas) se rejoignent dans Prometheus, Grafana et Alertmanager. Le lien entre les deux moitiés est DefectDojo et son exporter de métriques : une vulnérabilité devient une métrique, comme une latence.

Vue d'ensemble, en cinq blocs :

```mermaid
flowchart TB
    dev([Développeur]) -->|push, pull request| sec
    subgraph CI["1 · Chaîne CI/CD : GitHub Actions, main protégée"]
        direction LR
        sec["security.yml<br/>Gitleaks · Semgrep · Trivy<br/>Tests · security gate"] --> dast["deploy-dast.yml<br/>OWASP ZAP · gate DAST"] --> pub["publication.yml<br/>image signée (cosign)"]
    end
    pub --> ghcr[(ghcr.io)] --> agent["2 · Agent de déploiement<br/>signature · sondes · retour arrière"]
    subgraph PROD["3 · Production : réseau webmail-net"]
        direction LR
        tr[Traefik :8080] --> rc[Roundcube] --> pg[(PostgreSQL)]
        rc --> gm[GreenMail<br/>SMTP · IMAP]
    end
    agent -->|déploie| rc
    k6["k6 : tests de charge<br/>et parcours synthétique"] --> tr
    subgraph OBS["4 · Observabilité"]
        direction LR
        prom[(Prometheus)]
        loki[(Loki)]
        tempo[(Tempo)]
        graf[Grafana]
        am[Alertmanager]
    end
    subgraph VULN["5 · Gestion des vulnérabilités"]
        direction LR
        dd[(DefectDojo)] --> exp[security-exporter]
    end
    PROD -->|métriques · logs · traces| OBS
    sec & dast -.->|rapports| dd
    exp -->|vulnérabilités = métriques| prom
    am -->|e-mail alertes@| gm
    am -->|issue « incident »| CI
```

Schéma complet, avec tous les composants et tous les flux (le même que dans [architecture.md](architecture.md)) :

<!-- saut-de-page -->

```mermaid
flowchart TB
    dev[Développeur] -->|push / PR| gh

    subgraph github[GitHub — dépôt public, main protégée]
        gh[GitHub Actions]
        gh --> sec["security.yml<br/>Gitleaks · Semgrep · Trivy fs · Trivy image"]
        sec --> gate{"security_gate.py<br/>policy.yml + exceptions.yml"}
        gate -->|réussite sur main| dast["deploy-dast.yml<br/>pile dans le runner + OWASP ZAP"]
        dast --> gate2{gate DAST<br/>profil dast}
        gate & gate2 -->|SARIF| cs[Onglet Security]
        gate -.->|check obligatoire| pr[Fusion de la PR]
        tests["Job Tests<br/>pytest · promtool · amtool · Semgrep --test · test fonctionnel"] -.->|check obligatoire| pr
        gate2 -->|réussite sur main| pub["publication.yml<br/>image signée (cosign, OIDC)"]
        pub --> ghcr[(ghcr.io)]
        issues[Issues « incident »]
    end

    subgraph secu[Pile sécurité — docker-compose.security.yml]
        sync["defectdojo-sync<br/>(toutes les 5 min)"] -->|reimport-scan| dd[("DefectDojo<br/>127.0.0.1:8081")]
        dd -->|API, compte non admin| exp[security-exporter]
    end
    gh -->|artefacts| sync
    gh -->|API publique : statut, date, durée| exp

    subgraph app[Pile applicative — webmail-net]
        user[Utilisateurs] -->|:8080| tr[Traefik] --> rc[Roundcube] --> pg[(PostgreSQL)]
        rc --> gm[GreenMail<br/>SMTP + IMAP]
    end
    zap[ZAP local] -.->|attaque| tr
    k6[k6] -.->|charge| tr
    synth["Parcours synthétique k6<br/>connexion → boîte → ouverture → envoi, 1 / min"] --> tr

    subgraph deploiement[Livraison — docker-compose.deploiement.yml]
        agent["Agent de déploiement<br/>(pull, cosign verify, sondes, retour arrière)"] --> proxy[docker-socket-proxy<br/>réseau interne]
    end
    ghcr -->|nouvelle empreinte de :main| agent
    proxy -->|docker compose up roundcube| rc

    subgraph obs[Pile observabilité — 127.0.0.1]
        prom[(Prometheus)]
        loki[(Loki)]
        tempo[(Tempo)]
        graf[Grafana<br/>Infrastructure · Application · Sécurité<br/>Tests de charge · Expérience utilisateur]
        am[Alertmanager]
        inc[incidents-github]
    end
    synth -->|remote write : Apdex, SLO| prom
    agent -->|annotations| graf
    am -->|critical| inc -->|API GitHub| issues
    tr -->|métriques| prom
    tr -->|traces OTLP| otel[OTel Collector] --> tempo
    app -->|logs| alloy[Alloy] --> loki
    ne[node_exporter · cAdvisor · blackbox] --> prom
    exp -->|security_findings, security_pipeline_*| prom
    k6 -->|remote write| prom
    prom & loki & tempo --> graf
    prom --> am -->|e-mail alertes@| gm
```

Le parcours d'une modification, de bout en bout :

1. le développeur pousse une branche et ouvre une pull request ;
2. `security.yml` analyse le code, les dépendances, les secrets et l'image ; la **security gate** applique la politique ; le job « Tests » vérifie la plateforme elle-même ;
3. `deploy-dast.yml` démarre la pile dans le runner et l'attaque avec ZAP ; la **gate DAST** applique la même politique ;
4. si les trois checks obligatoires sont verts, la PR peut être fusionnée ; la même chaîne repart sur `main` ;
5. `publication.yml` publie **l'image exacte qui a été analysée**, la signe (cosign), et l'agent de déploiement la vérifie, la déploie, la juge avec les sondes de la supervision et revient en arrière si besoin ;
6. en production, les métriques, les logs et les traces arrivent dans Grafana ; les alertes partent par Alertmanager (e-mail et issue GitHub) ;
7. en parallèle, `defectdojo-sync` importe les rapports dans DefectDojo, et le `security-exporter` transforme les vulnérabilités en métriques : le tableau de bord Sécurité et l'alerte « vulnérabilité critique » utilisent la même chaîne que la production.

### 3.2 Composants et versions

Toutes les images sont épinglées par version (et par empreinte sha256 dans les workflows) ; un test du job « Tests » refuse toute image `latest`.

| Couche | Outils (versions épinglées) |
|---|---|
| Application | Traefik v3.8.0, Roundcube 1.7.7 (image du projet, durcie), PostgreSQL 17.12, GreenMail 2.1.16 (+ JMX exporter 1.7.0) |
| Métriques | Prometheus v3.16.0, node_exporter v1.13.1, cAdvisor v0.61.1, blackbox_exporter v0.29.1 |
| Logs | Loki 3.7.11, Grafana Alloy v1.22.0, docker-socket-proxy v0.4.2 (lecture seule) |
| Traces | OpenTelemetry Collector 0.166.0, Tempo 2.10.10 |
| Visualisation et alertes | Grafana 13.3.2, Alertmanager v0.35.1, webhook `incidents-github` (Python 3.13.18) |
| CI/CD et sécurité | GitHub Actions, Gitleaks 8.30.1, Semgrep 1.188.0, Trivy 0.77.0, OWASP ZAP 2.17.1 |
| Gestion des vulnérabilités | DefectDojo 3.5.400 (PostgreSQL 18.6, Valkey 9.1.2), `defectdojo-sync` 1.1.0, `security-exporter` 1.0.0 |
| Tests de charge et parcours synthétique | k6 2.4.0, en conteneur, métriques vers Prometheus par remote write |
| Livraison continue | ghcr.io, cosign v3.1.6 (signature sans clé, Sigstore), agent Python 3.13.18 + docker CLI 29.10.1 + compose v5.8.0 |

### 3.3 Justification des choix et alternatives écartées

| Besoin | Outil retenu | Pourquoi ce choix | Alternatives écartées, et pourquoi |
|---|---|---|---|
| Application cible | **Roundcube** 1.7.7 | Webmail PHP très déployé, image Docker officielle, historique de CVE réelles : cible réaliste pour SAST, SCA et DAST | SquirrelMail (abandonné) ; SnappyMail (moins répandu) ; application volontairement vulnérable type DVWA (pas réaliste) |
| Base de données | **PostgreSQL** 17 | Vrai serveur, supervisable, comportement réaliste sous charge (`max_connections`) | SQLite (fichier local, pas de serveur à observer) ; MariaDB (équivalent, sans avantage ici) |
| Serveur mail | **GreenMail** 2.1.16 | SMTP **et** IMAP en un conteneur ; Roundcube authentifie par IMAP ; comptes créés au démarrage | MailHog (SMTP seulement, pas d'IMAP) ; Postfix + Dovecot (production, configuration bien plus lourde : retenu en perspective) |
| Reverse proxy | **Traefik** v3.8 | Apporte sans toucher à Roundcube les trois signaux : métriques Prometheus avec histogrammes de latence, traces OpenTelemetry, logs d'accès JSON ; configuration par fichier, sans socket Docker | Nginx open source (ni histogrammes ni traces sans module tiers) ; instrumenter PHP (extension OpenTelemetry à maintenir dans l'image) |
| CI/CD | **GitHub Actions** | Code déjà sur GitHub ; SARIF affiché dans l'onglet Security ; checks obligatoires par la protection de branche ; gratuit pour un dépôt public | GitLab CI (autre plateforme) ; Jenkins (serveur supplémentaire à maintenir et à sécuriser) |
| SAST | **Semgrep** 1.188 | Règles lisibles en YAML ; règles maison pour l'API Roundcube, testées par `semgrep --test` ; sortie SARIF | CodeQL (ne prend pas en charge PHP) ; SonarQube (serveur à héberger, règles de sécurité limitées en édition gratuite) |
| SCA et scan d'image | **Trivy** 0.77 | Un seul outil pour les dépendances, le Dockerfile (mauvaises configurations) et les paquets de l'image ; SARIF | OWASP Dependency-Check (ne voit pas les paquets du système de l'image, base NVD lente à télécharger ; gardé en option) ; Snyk (service en ligne, compte requis) |
| Secrets | **Gitleaks** 8.30 | Analyse de tout l'historique, de toutes les branches ; règles personnalisées (clé DES de Roundcube) | TruffleHog (vérifie les secrets en appelant les services concernés : non souhaité) ; detect-secrets (n'analyse pas l'historique Git) |
| DAST | **OWASP ZAP** 2.17.1 | Référence libre ; Automation Framework (un plan versionné : baseline, scan authentifié, exclusions, rapports) ; SARIF, JSON, XML | Burp Suite Pro (payant) ; Nikto (pas de session ni d'exploration) ; Nuclei (signatures connues, pas d'exploration de l'application) |
| Politique de blocage | **`security_gate.py`** + `policy.yml` | Une décision à un seul endroit, versionnée ; sévérités normalisées entre outils ; exceptions datées ; *fail-closed* | Seuils propres à chaque outil (`--exit-code`, dispersés, sans exception datée) ; règles payantes des plateformes |
| Gestion des vulnérabilités | **DefectDojo** 3.5 | Plus de 200 analyseurs, déduplication, historique, acceptations de risque avec échéance | Dependency-Track (SBOM seulement : ni SAST ni DAST) ; un tableur (aucun cycle de vie) |
| Métriques | **Prometheus** + node_exporter, cAdvisor, blackbox, JMX exporter | Standard de fait ; PromQL ; règles d'alerte testables (`promtool`) ; récepteur remote write pour Tempo et k6 | InfluxDB (écosystème d'exporters plus pauvre) ; Zabbix (orienté hôtes, moins adapté aux conteneurs) |
| Logs | **Loki** + **Grafana Alloy** | N'indexe que les labels (léger) ; même Grafana ; règles d'enregistrement LogQL → Prometheus (force brute) | ELK (Elasticsearch : plusieurs Go de RAM) ; Promtail (en fin de vie, plus de correctifs de sécurité) |
| Traces | **OpenTelemetry Collector** + **Tempo** | Protocole standard OTLP ; le collecteur découple l'application du stockage ; Tempo produit le graphe de services | Jaeger (interface séparée, moins intégré à Grafana) ; Zipkin |
| Tableaux de bord | **Grafana**, provisionné, tableaux générés par code | Un seul outil pour métriques, logs, traces et vulnérabilités ; tableaux versionnés (`generer_dashboards.py`) | Tableaux construits à la main (non relus, non testés, non reproductibles) ; Kibana (lié à ELK) |
| Alerting | **Alertmanager** | Regroupement, inhibition, routes par sévérité ; règles dans Git, testées | Alertes Grafana (moins testables en CI) ; un script maison |
| Tests de charge | **k6** 2.4 | Scénario en JavaScript versionné ; seuils qui donnent un code de sortie (CI) ; remote write vers Prometheus | JMeter (scénarios XML, lourd) ; Locust (pas de sortie Prometheus native) |
| Livraison continue | **ghcr.io** + **cosign** + agent en mode pull | L'image analysée est celle qui est déployée ; signature sans clé liée au workflow de `main` ; aucun port entrant ; retour arrière par les sondes | Runner auto-hébergé (exécuterait le code des PR d'un dépôt public sur le poste) ; Argo CD / Flux (Kubernetes requis) |
| Gestion des incidents | Webhook **incidents-github** → issues | Second canal indépendant du serveur mail ; historique de l'incident ; ouverture et fermeture automatiques | PagerDuty, Opsgenie (services payants) ; webhook Discord ou Slack (prévu en option) |

### 3.4 Réseaux et exposition

| Réseau | Contenu | Exposition |
|---|---|---|
| `webmail-net` (172.30.0.0/24) | Traefik (172.30.0.10), Roundcube, PostgreSQL, GreenMail, pile d'observabilité, `security-exporter` | Webmail sur 8080 ; tout le reste sur `127.0.0.1` |
| `deploiement-interne` (interne, sans accès extérieur) | Agent de déploiement ↔ docker-socket-proxy (création et démarrage autorisés, `exec` et `build` interdits) | Aucune |
| `defectdojo-net` | DefectDojo (nginx, uWSGI, Celery, PostgreSQL, Valkey), `security-exporter` | Interface DefectDojo sur `127.0.0.1:8081` |

Principes appliqués partout :

- **moindre privilège** : Roundcube sans root (`USER 33:33`), sans capacités, `no-new-privileges` ; Traefik et Alloy sans accès direct au socket Docker ;
- **exposition minimale** : seul le webmail est publié sur toutes les interfaces ;
- **aucun secret dans le dépôt** : `.env` ignoré par Git, `.env.example` sans valeur ; Gitleaks sur tout l'historique ;
- **tout est code** : workflows, politique, exceptions, règles d'alerte, tableaux de bord, tous relus en PR et testés.

L'ordre de démarrage est imposé : `docker-compose.app.yml` crée le réseau `webmail-net`, puis `docker-compose.observability.yml`, `docker-compose.security.yml` et `docker-compose.deploiement.yml`. La justification détaillée, phase par phase, est dans [architecture.md](architecture.md) ; le détail des fichiers dans [configurations.md](configurations.md).

## 4. Réalisation par phase


### 4.1 Phase 1 — Initialisation

**Objectif** : un dépôt propre et sûr dès le premier commit.

**Réalisation** :

- dépôt Git `Adam-Mabrouk/devsecops-webmail` sur GitHub, privé au départ (rendu public en phase 7, § 4.7.1), arborescence cible créée (`app/`, `security/`, `observability/`, `scripts/`, `docs/`…) ;
- `.gitignore` excluant `.env`, les clés, les rapports de scan et les données locales ; `.env.example` comme modèle sans aucune valeur réelle ;
- `.gitattributes` forçant les fins de ligne LF (sinon Git sous Windows convertit les scripts en CRLF et casse leur exécution dans les conteneurs Linux) ;
- vérification de Docker Desktop (backend WSL2) et de Docker Compose.

**Résultat** : base de travail versionnée, sans secret, prête pour la CI.

### 4.2 Phase 2 — Application

**Objectif** : un webmail fonctionnel en local, avec un vrai serveur de base de données et un vrai serveur mail.

**Réalisation** (`docker-compose.app.yml`) :

- **Roundcube** construit depuis `app/Dockerfile` (image officielle épinglée + `custom.inc.php`) : avoir sa propre image permet de la scanner avec Trivy et d'y ajouter plus tard le plugin de démonstration ;
- **PostgreSQL** sans port publié ; **GreenMail** à la place de MailHog, car Roundcube authentifie par IMAP et MailHog n'a pas d'IMAP ;
- durcissement de Roundcube : expiration de session à 30 min, session liée à l'IP, pas d'autocomplétion du mot de passe, `X-Frame-Options`, journalisation des connexions sur stdout ;
- variables obligatoires (`${VAR:?}`) : `docker compose` refuse de démarrer si `.env` est incomplet ; healthchecks et ordre de démarrage.

**Résultats** : les trois conteneurs `healthy`, connexion Roundcube réussie (HTTP 302 vers la boîte de réception), envoi et réception d'un e-mail, mauvais mot de passe refusé par IMAP, 18 tables créées dans PostgreSQL.

### 4.3 Phase 3 — Observabilité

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

### 4.4 Phase 4 — Tableaux de bord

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

### 4.5 Phase 5 — Alerting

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

### 4.6 Phase 6 — Pipeline de sécurité

**Objectif** : à chaque push et à chaque pull request vers `main`, analyser le code, les dépendances, les secrets et l'image du webmail, puis décider automatiquement si la modification est acceptable.

**Réalisation** (`.github/workflows/security.yml`) :

```mermaid
flowchart LR
    ev[push / pull_request] --> g[Gitleaks<br/>tout l'historique]
    ev --> s[Semgrep<br/>p/php, p/owasp-top-ten, p/secrets<br/>+ règles Roundcube]
    ev --> f[Trivy fs<br/>dépendances, Dockerfile]
    ev --> i[docker build app/<br/>puis Trivy image]
    g & s & f & i -->|JSON + SARIF<br/>en artefacts| gate{security-gate<br/>policy.yml}
    gate -->|Job Summary| sum[Tableau par outil<br/>et par sévérité]
    gate -->|exit 1 si blocage| pr[Statut de la PR]
```

- **Quatre analyses en parallèle**, qui ne font jamais échouer la pipeline sur des vulnérabilités : chacune publie ses rapports JSON et SARIF en artefacts. La décision est prise **à un seul endroit**, le job `security-gate`.
- **Politique** (`security/policy.yml`) : au moins 1 Critical → blocage ; plus de 3 High → blocage ; Medium → avertissement. Les sévérités des outils sont ramenées à une échelle commune (score CVSS `security-severity` pour Semgrep, sévérité Trivy, tout secret Gitleaks = Critical).
- **Fail-closed** : si le rapport d'un outil bloquant manque (outil en panne), la gate bloque. Un outil qui a planté n'est pas un outil qui n'a rien trouvé.
- **Règles propres au projet** : 4 règles Semgrep pour l'API Roundcube (injection SQL via `rcube_db`, XSS, désérialisation, `des_key` en dur), avec un fichier de test annoté exécuté par la pipeline (`semgrep --test`) ; une règle Gitleaks `roundcube-des-key`.
- **Chaîne d'approvisionnement de la CI** : actions épinglées par SHA de commit, images des outils par version et empreinte sha256, binaire Gitleaks vérifié par SHA-256. Trivy est lancé depuis son image officielle plutôt que par `trivy-action`, dont les tags ont été compromis en mars 2026.
- **Image durcie** (`app/Dockerfile`), conséquence directe du premier scan : mises à jour de sécurité Debian et suppression de la chaîne de compilation laissée par l'image PHP (le build échoue si la liste des modules PHP change).
- **Métriques** : la gate écrit aussi `security_metrics.prom` (`security_findings{severity,tool}`, `security_pipeline_status`), qui alimentera le tableau de bord Sécurité en phase 9.

**Résultats** (exécution #1, push, 3 min 16 s, tous les jobs verts) :

| Outil | Critical | High | Medium | Low | Effet |
|---|---:|---:|---:|---:|---|
| Gitleaks (8 commits) | 0 | 0 | 0 | 0 | bloquant |
| Semgrep, code du projet (41 fichiers) | 0 | 0 | 0 | 0 | bloquant |
| Trivy fs | 0 | 1 | 0 | 0 | bloquant |
| Trivy image (vulnérabilités corrigeables) | 0 | 0 | 0 | 0 | bloquant |
| **Total pris en compte** | **0** | **1** | **0** | **0** | **autorisée** |
| Trivy image, sans correctif publié | 1 | 92 | 194 | 340 | non bloquant, suivi |
| Semgrep, code amont Roundcube 1.7.7 | 0 | 7 | 38 | 0 | informatif |

Effet du durcissement de l'image, mesuré avec Trivy :

| Image | Total | Critical | High | Corrigeables |
|---|---:|---:|---:|---:|
| `roundcube/roundcubemail:1.7.7-apache` + configuration | 3 010 | 4 | 285 | 39 (dont 6 High : OpenSSL) |
| Image durcie du projet | 770 | 1 | 92 | 0 |

Sans ce durcissement, la gate aurait **bloqué** la pipeline : 6 High OpenSSL corrigeables + 1 High Dockerfile = 7 > 3 (vérifié en local avec le rapport de l'image d'origine).

#### 4.6.1 Analyse des vulnérabilités trouvées sur Roundcube

**Image (Trivy)** — les dépendances PHP de Roundcube (`composer.lock`, 0 vulnérabilité) sont saines ; tout vient de la base Debian 13 :

| Constat | Verdict | Traitement |
|---|---|---|
| OpenSSL CVE-2026-107494 et CVE-2026-124709 (High, correctif Debian publié) | **Vrai positif** : TLS utilisé par PHP (IMAP, SMTP, HTTPS sortant) | Corrigé : `apt-get upgrade` dans le Dockerfile |
| 3 Critical du noyau dans `linux-libc-dev` (IPv6, ksmbd, TCP Fast Open) | **Faux positif** en conteneur : paquet d'en-têtes de compilation, le noyau exécuté est celui de l'hôte | Paquet supprimé avec la chaîne de compilation |
| ~2 200 CVE de gcc, binutils, make… | Non exploitables à distance, mais un compilateur dans une image de production aide un attaquant | Supprimés |
| libxml2 CVE-2026-6653 (Critical, aucun correctif) | **Vrai mais contextuel** : déni de service par XML malveillant. La fiche vise surtout la variante Windows (mingw), mais PHP utilise libxml2 pour analyser le HTML des e-mails, donc le code est atteignable | Non bloquant (pas de correctif), à suivre dans DefectDojo (phase 9) ; bloquera automatiquement dès qu'un correctif sortira |
| ImageMagick, expat (High, sans correctif) | **Vrais et atteignables** : Roundcube s'en sert pour les vignettes d'images et l'analyse XML de pièces jointes | Suivi ; piste : désactiver les vignettes si non nécessaires |
| ncurses, aspell, sqlite, systemd, util-linux (High, sans correctif) | **Peu pertinents** : non utilisés par le chemin web (la base est PostgreSQL, pas SQLite) | Suivi, non prioritaire |

**Dockerfile (Trivy fs)** — `DS-0002` « l'utilisateur de l'image ne devrait pas être root » : **vrai positif de principe**. Apache démarre en root pour écouter sur le port 80, puis ses processus de travail tournent en `www-data` ; le script de démarrage de l'image officielle doit aussi écrire la configuration. Le passage en non-root (port 8080, configuration pré-générée) est possible mais touche l'image officielle : risque accepté pour l'instant (1 High ≤ 3), à traiter ou à documenter comme exception en phase 7.

**Code source de Roundcube (Semgrep, informatif)** — 45 résultats, 2 249 fichiers :

| Règle | Nb | Verdict |
|---|---:|---|
| `tainted-filename` | 23 | **Faux positifs** : 22 dans `bin/installto.sh`, script en ligne de commande lancé par l'administrateur, inaccessible depuis le web |
| `request-host-used` | 10 | **Vrai point de durcissement** : Roundcube utilise l'en-tête `Host` pour construire des URL. Paramètre `trusted_host_patterns` non défini chez nous : à régler (ZAP, phase 8) |
| `roundcube-xss-sortie-non-echappee` (règle du projet) + `echoed-request` | 6 | **Faux positifs** : téléchargements (`Content-Disposition: attachment`, vCard, script Sieve en `text/plain`), réponse XML du correcteur orthographique, titre de page échappé par le moteur de gabarits, et `get.php` qui échappe déjà avec `rcube::Q()` |
| `roundcube-des-key-codee-en-dur` | 1 | **Faux positif dans notre déploiement** : valeur par défaut de `defaults.inc.php`, remplacée à l'exécution par `ROUNDCUBEMAIL_DES_KEY` (vérifié dans le conteneur) |
| `plaintext-http-link`, `tainted-url-host` | 5 | Mineurs : liens `http://` du plugin d'aide ; installateur, désactivé par défaut |

Ces résultats justifient la politique : le SAST générique sur du code tiers produit surtout du bruit. Il reste utile en revue, mais seul le code du projet est bloquant.

**Limite levée en phase 7 : onglet Security de GitHub.** Tant que le dépôt était privé (sans GitHub Advanced Security), l'envoi SARIF était refusé (« Code scanning is not enabled for this repository »). L'étape était donc en `continue-on-error`, et les SARIF restaient disponibles en artefacts. Depuis le passage du dépôt en public (phase 7), l'envoi fonctionne et `continue-on-error` est retiré.

Les captures GitHub de cette phase ont été remplacées en phase 7 par de vraies captures des pages publiques : captures 13 à 15, dans la section phase 7.

**Difficultés** :

| Problème | Correction |
|---|---|
| Faux positif de la règle Gitleaks `roundcube-des-key` sur `${ROUNDCUBEMAIL_DES_KEY:?…}` (docker-compose) | Références de variables `${…}` exclues de la règle |
| Semgrep refuse un `security-severity` numérique | Valeur entre guillemets (chaîne) |
| Trivy fs local très lent (analyse de `.venv`) | Sans effet en CI (`.venv` non versionné) ; exclusion en local |
| Gate bloquée en permanence par des CVE sans correctif | Comptées à part (non bloquantes, visibles) : la politique ne bloque que ce que l'équipe peut corriger |

### 4.7 Phase 7 — Politique de blocage et gestion des risques

**Objectif** : rendre la politique **contraignante**, c'est-à-dire qu'aucune modification ne puisse atteindre `main` sans passer la security gate, et rendre **explicite et limitée dans le temps** chaque décision d'accepter un risque.

#### 4.7.1 Passage du dépôt en public

Avant le changement de visibilité :

- Gitleaks sur tout l'historique de toutes les branches (`--log-opts=--all`), avec la configuration du projet puis avec les seules règles par défaut : 0 fuite ;
- aucune des valeurs réelles du `.env` local ne figure dans l'historique (la seule trouvée, `DEFECTDOJO_URL=http://localhost:8081`, n'est pas un secret) ;
- aucun fichier sensible (`.env`, clés, `.pem`) n'a jamais été commité.

Conséquence assumée : l'adresse e-mail de l'auteur des commits devient publique.

Effet : GitHub Code Scanning est gratuit pour les dépôts publics. L'envoi SARIF fonctionne : **771 alertes** sur `main` (770 Trivy image, 1 Trivy fs avant la correction du Dockerfile). Le `continue-on-error` est retiré. L'étape est seulement sautée pour une PR venant d'un fork, à qui GitHub retire la permission d'écriture.

#### 4.7.2 Protection de `main` (API `branches/main/protection`)

| Réglage | Valeur | Effet |
|---|---|---|
| `required_pull_request_reviews` | activé, 0 approbation | Pull request obligatoire. 0 approbation, car un développeur seul ne peut pas approuver sa propre PR ; en équipe : 1 ou plus |
| `required_status_checks.checks` | « Security gate (politique de blocage) », app GitHub Actions (id 15368) | La gate doit être verte. Le check doit venir de GitHub Actions : un autre outil ne peut pas publier un faux statut vert |
| `required_status_checks.strict` | `true` | Branche à jour avec `main` avant fusion : la gate a analysé exactement ce qui sera fusionné |
| `enforce_admins` | `true` | La règle s'applique aussi au propriétaire du dépôt |
| `allow_force_pushes` / `allow_deletions` | `false` | Historique de `main` non réécrivable, branche non supprimable |
| `required_conversation_resolution` | `true` | Les commentaires de revue (dont ceux du bot de code scanning) doivent être résolus |

Vérification : un `git push` direct sur `main` est refusé (`GH006: Protected branch update failed … Changes must be made through a pull request … Required status check "Security gate (politique de blocage)" is expected`).

#### 4.7.3 Matrice de décision

| Sévérité | Décision par défaut | Exception possible ? | Durée maximale d'une exception |
|---|---|---|---|
| 🟥 **Critical** | **Bloquer** dès 1 | Oui, si aucun correctif n'existe, avec justification et responsable | **30 jours** |
| 🟧 **High** | **Bloquer** au-delà de 3 | Oui, mêmes conditions | **90 jours** |
| 🟨 **Medium** | **Avertir** (annotation, Job Summary) | Possible pour faire taire l'avertissement | 180 jours |
| 🟦 **Low** / Unknown | **Accepter** (compté, sans action) | Inutile | 365 jours |
| 🔑 **Secret** (Gitleaks) | **Bloquer**, toujours Critical | **Jamais** : un secret exposé se révoque et se retire de l'historique | — |
| Code tiers (SAST sur Roundcube) | Informer | — | — |

Règles de validité d'une exception (`security/exceptions.yml`, appliquées par `security_gate.py`) :

- champs obligatoires : `ids` (CVE ou identifiant de règle), `justification`, `accepte_par` (la personne qui porte la décision), `date` et `expiration` ; filtres facultatifs `outils` et `composants` (paquet) ;
- une exception **expirée**, **plus longue que la durée maximale** de la sévérité couverte, **incomplète** ou portant sur **Gitleaks** est refusée : le résultat redevient bloquant et une annotation d'erreur le signale ;
- 14 jours avant l'échéance, une annotation d'avertissement apparaît ; une exception qui ne couvre plus rien est signalée « à retirer » ;
- une exception ne cache rien : les résultats restent dans les rapports, dans l'onglet Security et dans le Job Summary (ligne « Risques acceptés ») ;
- les CVE sans correctif ne sont plus exclues automatiquement, comme en phase 6. Chacune passe par une décision humaine tracée dans Git, donc relue en pull request ;
- la pipeline tourne aussi **chaque lundi** (`schedule`) : une exception arrivée à échéance ou une nouvelle CVE bloquent sans attendre un commit.

Contenu du registre (93 CVE Critical/High sans correctif, regroupées en 8 exceptions selon l'exposition réelle) :

| Exception | CVE | Expiration | Exposition dans Roundcube |
|---|---:|---|---|
| `libxml2-critique` | 1 Critical | 2027-01-03 | Atteignable (analyse du HTML des e-mails), déni de service |
| `libxml2` | 6 | 2027-03-04 | Atteignable, idem |
| `imagemagick-libtiff` | 6 | 2027-03-04 | **Atteignable** (extension `imagick` : images jointes). Plan B à l'échéance : retirer `imagick` |
| `expat` | 5 | 2027-03-04 | Peu atteignable, déni de service |
| `curl` | 2 | 2027-03-04 | Non atteignable : pas de SFTP/SCP, pas d'appel sortant configuré |
| `util-linux` | 4 | 2027-03-04 | Non exploitable : pas de capacités, aucun montage possible |
| `gnupg` | 1 | 2027-03-04 | Non atteignable : plugin enigma désactivé |
| `bibliotheques-systeme-inutilisees` | 9 | 2027-03-04 | Hors du chemin web (ncurses, perl, systemd, SQLite, aspell…) |

Le cas « image exécutée en root » (`DS-0002`) n'a pas eu besoin d'exception : il a été **corrigé** (ci-dessous). Une exception sur un défaut corrigeable aurait contredit la matrice.

Tests de la gate (rapports réels de `main`) :

| Cas | Décision |
|---|---|
| Registre en vigueur, 2026-12-04 | ✅ autorisée : 93 risques acceptés, avertissement pour 194 Medium |
| Même registre à la date du 2027-01-10 (`GATE_DATE`) | ❌ bloquée : `libxml2-critique` expirée, 1 Critical |
| Exception Critical de 179 jours | ❌ bloquée : durée > 30 j |
| Exception sur un secret Gitleaks | ❌ bloquée : outil sans exception possible |
| Exception sans justification ni responsable | ❌ bloquée : exception invalide |

#### 4.7.4 Image sans root

Le constat Trivy `DS-0002` est corrigé sans modifier Roundcube :

- Apache écoute sur **8080** (un port inférieur à 1024 exigerait root) ; image en `USER 33:33` (`www-data`) ;
- le script de démarrage de l'image officielle fonctionne sans root : tout ce qu'il écrit appartient déjà à `www-data`. Seul le dossier temporaire monté en volume est créé dans l'image avec le bon propriétaire ;
- `docker-compose.app.yml` : `cap_drop: [ALL]` et `no-new-privileges:true` ;
- Traefik (`traefik/dynamic.yml`) et la sonde blackbox visent désormais `roundcube:8080`.

Vérifié dans la pile : tous les processus en `www-data`, `CapEff: 0000000000000000`, `NoNewPrivs: 1`. Connexion, envoi d'une pièce jointe (écriture dans le dossier temporaire) et envoi d'e-mail réussis ; 7/7 sondes UP. En CI, Trivy fs ne signale plus rien.

Ce changement réduit l'impact d'une faille encore inconnue. Il rend aussi moins exploitables les CVE acceptées : une exploitation d'ImageMagick ou de libxml2 donnerait `www-data`, sans capacité et sans moyen de redevenir root.

#### 4.7.5 Démonstration du blocage (PR #3)

| Étape | Résultat |
|---|---|
| Branche `test-blocage` depuis `main` : `demo/secret-factice.env`, marqué `DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION`, contenant une clé `ROUNDCUBEMAIL_DES_KEY` factice de 24 caractères commençant par `DEMO` (jamais utilisée ; volontairement non recopiée ici, sinon Gitleaks bloquerait aussi cette documentation) | Push, PR #3 vers `main` |
| Gitleaks (règle `roundcube-des-key`) | 1 secret, Critical |
| Code scanning (SARIF Gitleaks) | Le bot `github-advanced-security` commente la ligne du secret dans la PR |
| Security gate | ❌ « 1 vulnérabilité(s) critical (règle : ≤ 0) », code de sortie 1 |
| Protection de `main` | `mergeStateStatus: BLOCKED` : bouton de fusion désactivé |
| Fin | PR fermée sans fusion, branche `test-blocage` supprimée |

Le secret factice reste visible dans l'historique de la PR fermée : c'est sans conséquence pour une valeur factice. C'est d'ailleurs ce qui rendrait obligatoire la révocation d'un vrai secret.

#### 4.7.6 Fusions

- **PR #1** (phase 6) : fusionnée dès que son check a été vert sous la nouvelle protection, et non à la fin comme prévu au départ. L'onglet Security n'affiche les alertes de la branche par défaut qu'une fois `main` analysée, et la suite devait partir de `main`.
- **PR #2** (code de la phase 7) : verte, puis fusionnée avant la démonstration, pour que celle-ci ne soit bloquée **que** par le secret.
- **PR #4** : première version de cette documentation, **bloquée par la gate**. Le rapport recopiait la valeur complète du secret factice, et Gitleaks l'a détectée dans `docs/rapport.md`. C'est une démonstration involontaire, mais réelle : la règle s'applique aussi à la documentation et à son auteur. La PR a été fermée et sa branche supprimée, car Gitleaks analyse l'historique de toutes les branches.
- **PR #5** : version corrigée (valeur non recopiée), sans ce commit dans son historique.

#### 4.7.7 Captures

Vraies captures Playwright des pages publiques, telles qu'un visiteur **non connecté** les voit (`scripts/captures_github.py`) :

![Exécution sur main](captures/13-github-actions-main.png)
*Capture 13 — Exécution de `security.yml` sur `main` après la fusion de la PR #2 : 5 jobs verts, annotation d'avertissement de la gate (194 Medium), 5 artefacts.*

![Artefacts](captures/15-github-artefacts.png)
*Capture 15 — Artefacts de l'exécution : un rapport JSON + SARIF par outil, et la décision de la gate.*

![Exécution bloquée](captures/16-github-run-bloque.png)
*Capture 16 — Exécution de la PR #3 : les analyses passent, la security gate échoue ; annotations « 1 vulnérabilité(s) critical (règle : ≤ 0) ».*

![Checks de la PR bloquée](captures/17-github-pr-bloquee-checks.png)
*Capture 17 — Onglet Checks de la PR #3 : « Security gate (politique de blocage) » en échec.*

![Secret signalé dans la PR](captures/18-github-pr-secret-detecte.png)
*Capture 18 — PR #3 : le résultat SARIF de Gitleaks est publié par code scanning, directement sur la ligne du secret factice.*

Les pages suivantes ne sont visibles que connecté. Elles ont été prises après coup (7 décembre) par `scripts/captures_github.py --connecte` : Chromium s'ouvre en mode visible, le propriétaire s'y connecte lui-même (double authentification comprise), puis le script navigue et capture sans rien cliquer ni modifier. La session est enregistrée hors du dépôt, puis supprimée.

![Job Summary sur main](captures/14-github-job-summary.png)
*Capture 14 — Job Summary réel de l'exécution sur `main` (47347022011) : pipeline autorisée avec avertissements ; Trivy image 194 Medium, 340 Low, 143 Unknown ; 93 risques acceptés avec leur responsable et leur échéance.*

![Job Summary bloqué](captures/19-github-job-summary-bloque.png)
*Capture 19 — Job Summary réel de la PR #3 (47347070161) : pipeline bloquée par 1 Critical Gitleaks (`roundcube-des-key` dans `demo/secret-factice.env`, valeur non affichée), les exceptions restant actives.*

![Code scanning](captures/20-github-security-code-scanning.png)
*Capture 20 — Onglet Security → Code scanning, alertes ouvertes de `main` (816) : en tête, la Critical libxml2 couverte par l'exception `libxml2-critique`, puis les High de l'image (capture prise par le propriétaire).*

![Protection de main](captures/22-github-protection-main.png)
*Capture 22 — Settings → Branches → règle de `main` (page d'édition, état du 7 décembre) : PR obligatoire, checks « Security gate (politique de blocage) » et « Tests » exigés, branche à jour, conversations résolues, aucun contournement (administrateurs compris), ni poussée forcée ni suppression.*

![Fusion bloquée](captures/21-github-pr-fusion-bloquee.png)
*Capture 21 — Prise en phase 11 sur la PR #21 (plugin vulnérable), connecté : « Merging is blocked », check obligatoire « Security gate (politique de blocage) » en échec (*Required*), bouton « Merge pull request » désactivé.*

**Difficultés** :

| Problème | Correction |
|---|---|
| Après le passage d'Apache sur 8080, Traefik répondait 503 | `watch: true` ne détecte pas la modification d'un fichier monté depuis Windows : `docker compose restart traefik` après un changement de `dynamic.yml` |
| Le volume `roundcube-temp` devait rester accessible en écriture sans root | Dossier créé dans l'image et attribué à `www-data` (un volume neuf hérite du propriétaire) |
| Job Summary, onglet Security et bloc de fusion invisibles sans connexion | Vraies captures pour les pages publiques ; pour les autres, `captures_github.py --connecte` (navigateur visible, connexion faite par le propriétaire, session hors du dépôt puis supprimée) |
| PR de documentation #4 bloquée : la valeur du secret factice était recopiée dans le rapport | Valeur retirée ; nouvelle branche sans le commit fautif (corriger dans un commit suivant ne suffit pas, l'historique est analysé), PR #4 fermée et branche supprimée |
| Avertissement Medium permanent (194 CVE Medium sans correctif) | Conservé volontairement : la matrice dit « avertir ». Le faire taire demanderait une exception par CVE, ce qui diluerait le registre |

### 4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP

**Objectif** : attaquer l'application **en fonctionnement**, avec et sans session, dans la pipeline et en local. Appliquer la même politique de blocage aux résultats, et vérifier que l'attaque est visible dans l'observabilité.

#### 4.8.1 En-tête Host de confiance (constat Semgrep de la phase 6)

`$config['trusted_host_patterns'] = ['localhost', '127.0.0.1', 'traefik', 'roundcube']` (`app/config/custom.inc.php`). Roundcube construit certaines URL et le domaine des Message-ID à partir de l'en-tête `Host`, que le client contrôle. Test direct de `rcube_utils::server_name()` dans le conteneur :

| En-tête Host | Résultat |
|---|---|
| `localhost:8080`, `traefik`, `roundcube:8080` | conservé (navigateur, sonde blackbox, réseau interne) |
| `attaquant.example:8080` | remplacé par `localhost`, et journalisé : `Specified host is not trusted. Using 'localhost'.` |

#### 4.8.2 Plan ZAP (`security/zap/automation.yaml`)

Image `zaproxy/zap-stable:2.17.1`, épinglée par empreinte dans le workflow. Automation Framework, en trois temps :

1. **baseline passif, sans session** : exploration (2 min) et analyse passive ; rapports `zap-baseline.html/.json` ;
2. **scan authentifié** : exploration des pages connectées (3 min, sans soumission de formulaire), puis **scan actif limité** (10 min au total, 1 min par règle). Sont exclues la déconnexion (`_task=logout`), la page de connexion du contexte connecté et les actions destructives (`delete`, `purge`, `expunge`, `move`…) ;
3. **rapports finaux** HTML, JSON et SARIF.

ZAP tourne en réseau hôte et vise `http://localhost:8080`, comme un navigateur. Son proxy interne passe sur 8099, car 8080 est le webmail. Une règle `replacer` donne à toutes ses requêtes le User-Agent `OWASP-ZAP-DAST`, pour isoler le trafic d'attaque dans Loki.

#### 4.8.3 Authentification : plan B

Le temps passé sur l'authentification native de ZAP a été limité à 30 minutes. Hypothèses vérifiées une par une :

| Piste | Constat |
|---|---|
| `trusted_host_patterns` | Hors de cause : ZAP appelle `localhost`, autorisé, et Roundcube journalise bien `Successful login` |
| Jeton CSRF `_token` | Géré par la méthode *browser-based* (un vrai Firefox lit la page) ; étapes explicites ajoutées (`#rcmloginuser`, `#rcmloginpwd`, `#rcmloginsubmit`) |
| Indicateurs | `loggedInRegex` sur `_task=logout`, `loggedOutRegex` sur `rcmloginuser`, déconnexion exclue |
| Variable de cible | **Vraie cause n° 1** : `Failed sending poll request to ${ZAP_CIBLE}/…`. ZAP ne substitue pas la variable dans l'URL de vérification. Corrigé : URL écrite par `sed` avant le lancement |
| Gestion de session | *Autodetect* choisissait une session « par en-tête » ; `cookie` forcé |

Malgré ces corrections, ZAP signalait toujours `insight.auth.failure = 100 %` : ses requêtes de vérification recevaient la page de connexion. **Plan B**, retenu :

- `scripts/zap_session.py` (bibliothèque standard) se connecte comme un navigateur : GET de la page de connexion, lecture de `_token`, POST `_task=login&_action=login&_user&_pass`, puis contrôle que la boîte de réception contient le lien de déconnexion ;
- le cookie `roundcube_sessid` + `roundcube_sessauth` est passé à ZAP par variable d'environnement, jamais écrit sur disque. Un job `replacer` l'injecte dans chaque requête **après** le baseline, qui reste anonyme ;
- après le scan, `zap_session.py --verifier` contrôle que la session est toujours ouverte. Dans la pipeline, une session perdue fait **échouer** le job : un scan « authentifié » qui aurait tourné déconnecté donnerait un faux vert.

Durée de validité : Roundcube accepte le cookie `sessauth` pendant le créneau courant plus deux créneaux de `session_lifetime / 2`, soit de 30 à 45 minutes, largement plus que le scan. La session lie aussi l'adresse IP (`ip_check`) : le script et ZAP tournent sur la même machine, et Traefik voit donc la même IP.

#### 4.8.4 Pipeline `.github/workflows/deploy-dast.yml`

| Déclencheur | Rôle |
|---|---|
| `workflow_run` de « Sécurité » **réussi** sur `main` | On n'attaque que ce qui a passé la gate statique. Le commit analysé est `workflow_run.head_sha`. L'exécution planifiée du lundi de « Sécurité » déclenche donc aussi un DAST hebdomadaire |
| `pull_request` vers `main` | Le DAST s'exécute avant la fusion |
| `workflow_dispatch` | Lancement manuel |

Job « Déploiement + OWASP ZAP » :

1. `.env` éphémère avec des secrets aléatoires masqués (`openssl rand`) ;
2. `docker compose -f docker-compose.app.yml up -d --build --wait` (Traefik, Roundcube, PostgreSQL, GreenMail) ;
3. ouverture de la session, puis ZAP ;
4. vérification de la session ;
5. artefacts `rapport-zap` (HTML, JSON, SARIF, baseline) et `journaux-dast` (Traefik et Roundcube pendant l'attaque) ;
6. envoi du SARIF dans l'onglet Security (catégorie `zap`), après conversion des URL en chemins par `scripts/zap_sarif.py`.

Job « Security gate DAST (ZAP) » : `security_gate.py --profil dast`. Un **profil** de la politique choisit les outils évalués et peut durcir les seuils :

| Sévérité ZAP | Décision (profil `dast`) |
|---|---|
| High | **Bloquer dès 1** : une faille exploitable observée sur l'application en fonctionnement |
| Medium | Avertir |
| Low, Informational | Compter |
| Confiance « False Positive » (marquée dans ZAP) | Ignorée |

Les exceptions de `security/exceptions.yml` s'appliquent. Celles qui ne visent que Trivy ne sont pas évaluées dans ce profil (sans ce filtre, elles apparaissaient à tort comme « inutilisées »). Le rapport absent bloque (*fail-closed*). Le tableau du Job Summary est le même que celui de la phase 7.

#### 4.8.5 Résultats et explication de chaque alerte

Scan local complet contre `http://localhost:8080`, avant puis après les corrections. **Aucune alerte High** : les règles actives (injection SQL, XSS réfléchi et persistant, traversée de répertoire, injection de commande, SSRF…) n'ont rien confirmé. Les charges utiles sont visibles dans les journaux (`/bin/sleep 15`, `c:/Windows/system.ini`, `">alert(1);`).

| Alerte ZAP | Risque | Verdict | Suite donnée |
|---|---|---|---|
| Content Security Policy (CSP) Header Not Set (10038) | Medium | **Vrai problème** : aucune défense en profondeur contre le XSS, pour une application qui affiche du HTML venu de l'extérieur | **Corrigé** : CSP dans le middleware Traefik `security-headers` |
| CSP : `script-src 'unsafe-inline'`, `'unsafe-eval'`, `style-src 'unsafe-inline'` (10055) | Medium | **Vrai, mais imposé par Roundcube** : scripts et styles en ligne, et `eval()` du code des réponses AJAX. Sans `'unsafe-eval'`, la liste des messages reste vide (constaté) | **Accepté** : exception `csp-roundcube`, 180 jours, avec les mesures compensatoires |
| Cookie without SameSite Attribute (10054) | Low | **Vrai** : les cookies de session partaient aussi sur des requêtes venues d'autres sites | **Corrigé** : `session_samesite = 'Strict'` |
| In Page Banner Information Leak (10009) | Low | **Vrai** : `Apache/2.4.71 (Debian) Server at localhost Port 8080` sur les pages d'erreur Apache | **Corrigé** : `ServerTokens Prod`, `ServerSignature Off` dans l'image |
| Timestamp Disclosure - Unix (10096) | Low | **Faux positif** : paramètres de cache des fichiers statiques (`?s=1795431776`, date de construction des fichiers) | Aucune |
| Information Disclosure - Suspicious Comments (10027) | Info | **Faux positif** : mots « later », « select »… dans les commentaires de licence des JavaScript de Roundcube | Aucune |
| User Controllable HTML Element Attribute (10031) | Info | **Faux positif** : `_task`/`_url` sont recopiés dans le formulaire, mais encodés en HTML (`%22%3E%3Cscript…` reste inerte) ; aucune XSS confirmée par le scan actif | Aucune |
| Authentication Request Identified, Session Management Response Identified, Modern Web Application, User Agent Fuzzer | Info | Informatif : ZAP décrit ce qu'il a reconnu (formulaire de connexion, cookies de session, application JavaScript, réponses selon le navigateur) | Aucune |

Bilan : 1 Medium + 3 Low réels avant corrections → 0 Medium pris en compte (3 acceptés et datés), 1 Low (faux positif) après. **Gate DAST : autorisée.**

Vérification fonctionnelle de la CSP : connexion, liste des messages, affichage d'un e-mail HTML avec pièce jointe, rédaction, paramètres. Les images distantes restent bloquées. Le premier essai, sans `'unsafe-eval'`, **cassait la liste des messages** sans aucune erreur visible dans la console capturée par Playwright : seul un test fonctionnel l'a révélé.

#### 4.8.6 Effet de l'attaque dans l'observabilité

Le scan est visible sans outil supplémentaire, dans la même plateforme que la production :

- **Loki** : environ 2 000 requêtes par minute avec le User-Agent `OWASP-ZAP-DAST`, réparties par code de statut (200, 401, 404) ;
- **tableau de bord Sécurité** : 2 573 connexions échouées en quelques minutes depuis une seule IP, qui déclenchent l'alerte **ForceBruteConnexion** (CRITICAL, e-mail via Alertmanager). Les charges d'injection de ZAP apparaissent comme « comptes visés » (`"><`, `#javascript:alert(5397)`, `http://\…owasp.org`), et le panneau Traefik compte 3 060 réponses 4xx ;
- **tableau de bord Application** : jusqu'à 80 req/s et 48,7 % de 4xx, p95 portée à 440 ms, aucune 5xx, disponibilité 100 %.

Les compteurs `security_findings{tool="zap"}` sont déjà écrits par la gate (`security_metrics.prom`) ; leur export vers Prometheus arrive en phase 9 (DefectDojo). Les panneaux « Vulnérabilités » affichent donc encore « Pas encore de données ».

#### 4.8.7 Captures

![Rapport ZAP avant corrections](captures/23-zap-rapport-avant-corrections.png)
*Capture 23 — Rapport HTML ZAP, avant corrections : 0 High, 1 Medium (CSP absente), 3 Low (SameSite, bannière Apache, horodatages).*

![Attaque ZAP dans Loki](captures/24-grafana-loki-attaque-zap.png)
*Capture 24 — Grafana Explore (Loki) : requêtes de ZAP vues par Traefik, par minute et par code de statut. Deux vagues : baseline et exploration, puis scan actif (401 des connexions forcées, 404 des chemins devinés).*

![Tableau de bord Sécurité pendant l'attaque](captures/25-dashboard-securite-attaque-zap.png)
*Capture 25 — Tableau de bord Sécurité après le scan : alerte ForceBruteConnexion en cours, 2 573 connexions échouées, charges d'injection dans « Comptes visés », 3 060 réponses 4xx.*

![Tableau de bord Application pendant l'attaque](captures/26-dashboard-application-attaque-zap.png)
*Capture 26 — Tableau de bord Application sur la même période : jusqu'à 80 req/s, taux de 4xx jusqu'à 48,7 %, latence p95 portée à 440 ms, mais 0 % de 5xx et disponibilité 100 % : le webmail encaisse l'attaque. En bas, les chemins devinés par ZAP (`/swagger.yaml`, `/openapi.yaml`) en 404.*

![Rapport ZAP après corrections](captures/29-zap-rapport-apres-corrections.png)
*Capture 29 — Rapport HTML ZAP, après corrections : la CSP absente, le cookie sans SameSite et la bannière ont disparu ; restent les trois faiblesses de la CSP imposées par Roundcube (acceptées) et des alertes informatives.*

Pipeline sur GitHub (PR #6) : page publique de l'exécution, et Job Summary réel (pris connecté, voir la phase 7) :

![Exécution DAST sur GitHub](captures/27-github-dast-execution.png)
*Capture 27 — Exécution « Déploiement et DAST » de la PR #6 : déploiement + ZAP (≈ 4 min), puis gate DAST, toutes deux vertes ; artefacts `rapport-zap` (HTML, JSON, SARIF), `journaux-dast`, `security-gate-dast`.*

![Job Summary de la gate DAST](captures/28-github-dast-job-summary.png)
*Capture 28 — Job Summary réel de la gate DAST (47404269251) : 0 High, 3 Medium couverts par l'exception `csp-roundcube` (responsable, échéance 2027-06-02), décision « autorisée ».*

Envoi SARIF : analyse « ZAP » acceptée par Code Scanning, **43 résultats** (catégorie `zap`), avec des emplacements lisibles (`dast/localhost_8080/_task=login`…). Pour une PR, le DAST déploie le **commit de fusion**, comme `security.yml`. Au début, il déployait la tête de la branche : les résultats étaient rattachés à `refs/pull/6/head`, et le check « ZAP » de Code Scanning, qui attend le commit de fusion, restait « en attente ». Après la fusion, l'exécution déclenchée sur `main` rattache les résultats à la branche par défaut.

![Alertes ZAP dans code scanning](captures/30-github-security-zap.png)
*Capture 30 — Onglet Security → Code scanning, filtre `tool:"ZAP Medium Issue"` (nom de l'outil écrit par le SARIF de ZAP) sur `main` : 44 alertes DAST ouvertes, dont les faiblesses de la CSP (`unsafe-eval`, acceptées par l'exception `csp-roundcube`), avec des emplacements lisibles (`dast/localhost_8080/_task=login`…).*

#### 4.8.8 Difficultés

| Problème | Correction |
|---|---|
| `Address already in use` : en réseau hôte, le proxy interne de ZAP voulait le port 8080 du webmail | `zap.sh -port 8099` |
| Authentification native de ZAP en échec (100 %) | Variable non substituée dans `pollUrl` corrigée, puis **plan B** (voir plus haut) après 30 minutes |
| Exploration AJAX (Firefox) : ZAP bloqué plusieurs minutes à la fermeture du navigateur | Job retiré. Limite de couverture : les actions découvertes seulement par JavaScript ne sont pas explorées |
| Les requêtes du scan actif n'avaient pas de User-Agent (l'option `-config` ne s'applique pas à elles) : impossible de les isoler dans Loki | Règle `replacer` sur l'en-tête User-Agent, pour toutes les requêtes |
| Rapport final vide au premier essai | Conséquence de l'échec d'authentification ; résolu par le plan B |
| Première exécution complète : génération du rapport SARIF bloquée **2 h 06** pendant une coupure Internet, session expirée entre-temps | Le modèle SARIF dépend du réseau. En CI la génération prend quelques secondes ; le contrôle `--verifier` signale ce cas au lieu de publier un faux vert |
| Le scan actif attaque aussi le formulaire de connexion (Roundcube lit `_task=login` dans le **corps** du POST, invisible pour les exclusions d'URL) | Conservé volontairement : c'est la principale surface non authentifiée. La session y survit (vérifié), et ces milliers d'échecs montrent l'alerte de force brute |
| CSP sans `'unsafe-eval'` : liste des messages vide, sans erreur affichée | Trouvé par un test fonctionnel (e-mail HTML + pièce jointe) ; `'unsafe-eval'` ajouté, risque accepté et daté |
| Envoi SARIF refusé par Code Scanning : `SARIF URI scheme "http" did not match the checkout URI scheme "file"` (ZAP place l'URL testée comme emplacement) | `scripts/zap_sarif.py` : chaque URL devient un chemin fictif `dast/localhost_8080/…`, l'URL complète restant en tête du message de l'alerte |
| Gitleaks : faux positif de la règle `roundcube-des-key` sur la commande `sed` du workflow (`…_DES_KEY=.*/…` lu comme une clé de 24 caractères) | Ligne réécrite (fonction `definir`). Le commit déjà poussé restait dans l'historique analysé : commit propre recréé sur la branche `phase-8-dast-zap`, ancienne branche supprimée (même méthode qu'en phase 7) |
| Check « ZAP » de Code Scanning bloqué « en attente » sur la PR : le DAST analysait la tête de la branche, Code Scanning attendait le commit de fusion | Le DAST déploie le commit de fusion pour une PR (`github.sha`), comme `security.yml` |
| Les exceptions Trivy apparaissaient « inutilisées » dans le profil DAST | Filtre : seules les exceptions des outils du profil sont évaluées |

**Limites** : pas d'exploration AJAX ; DAST d'environ 15 minutes, et non un *full scan* ; check DAST non encore obligatoire sur `main` (il l'est devenu en phase 11, § 4.12.1).

### 4.9 Phase 9 — DefectDojo : relier la sécurité à l'observabilité

**Objectif** : centraliser les résultats des outils de sécurité dans un gestionnaire de vulnérabilités (DefectDojo), puis les faire entrer dans la même chaîne que les métriques de production : Prometheus → Grafana → Alertmanager → e-mail. Les deux moitiés du projet partagent ainsi une architecture commune.

```mermaid
flowchart LR
    gh[GitHub Actions<br/>security.yml · deploy-dast.yml] -->|artefacts<br/>gh run download| sync[scripts/sync_defectdojo.py]
    sync -->|reimport-scan| dd[(DefectDojo 3.5.400)]
    exc[security/exceptions.yml] -->|acceptations de risque| sync
    dd -->|API, compte non admin| exp[security-exporter]
    exc -->|lecture seule| exp
    ghapi[API GitHub publique] -->|statut, date, durée| exp
    exp -->|/metrics| prom[(Prometheus)]
    prom --> graf[Grafana<br/>tableau de bord Sécurité]
    prom --> am[Alertmanager] -->|e-mail| gm[GreenMail → Roundcube]
```

#### 4.9.1 DefectDojo (`docker-compose.security.yml`)

**RAM vérifiée avant installation** : 31,8 Go de RAM sur le PC, dont 6,5 Go libres ; 15,5 Gio alloués à Docker ; 1,3 Gio utilisés par les deux piles existantes. Mesure après démarrage : DefectDojo consomme **≈ 1,4 Gio** au total (uWSGI ≈ 880 Mio, worker Celery ≈ 240 Mio, beat ≈ 180 Mio, PostgreSQL ≈ 85 Mio, nginx et Valkey < 10 Mio). La version complète tient donc sans difficulté ; la version allégée n'a pas été nécessaire.

Version 3.5.400 (dernière publiée), d'après le `docker-compose.yml` officiel, avec ces changements :

| Officiel | Projet |
|---|---|
| Images tirées de `registry.defectdojo.com`, qui journalise chaque téléchargement avec l'adresse IP | Docker Hub, images épinglées par version **et** empreinte |
| Clés Django et mot de passe de la base avec des valeurs par défaut publiques | Toutes dans `.env` (`DD_SECRET_KEY`, `DD_CREDENTIAL_AES_256_KEY`, `DD_DATABASE_PASSWORD`, `DD_ADMIN_PASSWORD`), le démarrage échoue si l'une manque (`${…:?}`) |
| Interface publiée sur toutes les adresses (8080) | `127.0.0.1:8081` uniquement |
| Pas de limites | `mem_limit` par service, `no-new-privileges`, PostgreSQL avec contrôle de santé |
| Un seul réseau | Réseau interne `defectdojo-net` ; seul l'exporter rejoint aussi `webmail-net` |

L'analyseur « ZAP Scan » de DefectDojo ne lit que le XML : le plan ZAP produit désormais aussi `zap-report.xml`.

#### 4.9.2 Import (`scripts/sync_defectdojo.py`)

Le script récupère la dernière exécution terminée de chaque workflow sur `main` (`gh run list`), télécharge ses artefacts (`gh run download`) et les importe par l'API **`reimport-scan`** :

| DefectDojo | Contenu |
|---|---|
| Produit | « Webmail Roundcube » (type « Webmail DevSecOps ») |
| Engagement (un par pipeline, type CI/CD) | « Pipeline Sécurité (security.yml) », « Pipeline DAST (deploy-dast.yml) » |
| Test (un par outil) | Gitleaks, Semgrep, Trivy fs, Trivy image, ZAP |

- **Historique** : chaque réimport ajoute une entrée à l'historique du test, avec le commit, la branche, l'identifiant de l'exécution et le lien vers le commit.
- **Déduplication** : une vulnérabilité déjà connue n'est pas recréée. Une vulnérabilité absente du nouveau rapport est **clôturée** (`close_old_findings`). Une vulnérabilité qui revient est **réactivée**. Vérifié : deux réimports du même rapport laissent 773 vulnérabilités Trivy image, sans doublon (« inchangés 773 »).
- **Exceptions** : `security/exceptions.yml` devient des **acceptations de risque** DefectDojo, avec le même responsable, la même justification et la même échéance. DefectDojo réactive lui-même les vulnérabilités à l'échéance. Pour ZAP, l'analyseur ne garde que le `pluginid` (10055, commun à toutes les variantes CSP) : le script retrouve l'`alertRef` précis (10055-5, -6, -10) dans le rapport JSON, pour ne pas accepter plus large que l'exception.
- **Résultat** : 0 Critical et 0 High actives, 194 Medium, 341 Low, 152 Info ; 96 vulnérabilités couvertes par une exception (93 Trivy image, 3 ZAP). Ce sont les mêmes chiffres que ceux de la security gate.

#### 4.9.3 Exporter Prometheus (`observability/security-exporter/`)

Un petit conteneur Python (bibliothèque standard + PyYAML, épinglé par empreinte), sans root, en système de fichiers en lecture seule, limité à 64 Mio (19 Mio utilisés). Il interroge trois sources **en tâche de fond** : une requête de Prometheus ne déclenche aucun appel externe.

| Source | Métriques |
|---|---|
| API DefectDojo (toutes les 60 s) | `security_findings{severity, tool}` (actives), `security_findings_risk_accepted{tool}`, `security_defectdojo_last_import_timestamp_seconds{tool}` |
| `security/exceptions.yml`, monté en lecture seule | `security_exceptions_active`, `security_exception_expiry_timestamp_seconds{reference, outils}`, `security_exceptions_next_expiry_timestamp_seconds` |
| API GitHub, jeton `GITHUB_TOKEN` limité au dépôt depuis la phase 13 (toutes les 5 min) | `security_pipeline_status{workflow}`, `security_pipeline_last_run_timestamp_seconds{workflow}`, `security_pipeline_duration_seconds{workflow}`, `security_pipeline_info{…}` |
| L'exporter lui-même | `security_exporter_source_up{source}` |

Sans jeton, l'API GitHub accepte 60 requêtes par heure et par IP (quota épuisé le 2026-12-07, d'où le jeton ajouté à l'étape 0 de la phase 13 : 5 000 requêtes par heure) : l'exporter envoie des requêtes conditionnelles (`ETag`), et les réponses « 304 inchangé » ne sont pas décomptées. Une source en panne garde ses dernières valeurs et passe `security_exporter_source_up` à 0.

**Compte de l'exporter** : `python scripts/sync_defectdojo.py --init-lecteur` crée `exporter-metriques`, un compte ni superuser ni staff, qui n'a accès qu'au type de produit du projet. Son jeton est écrit dans `.env`. Limite constatée : la version libre de DefectDojo 3.5 ne propose plus de rôle « lecture seule » par produit (les rôles sont passés dans l'offre payante). Ce compte peut donc **modifier** les vulnérabilités du produit, mais ni en supprimer, ni importer, ni administrer (testé : `PATCH` 200, `DELETE` 403, `reimport-scan` 403, `users` 403). L'exporter n'émet que des `GET` ; une lecture directe et vraiment en lecture seule (rôle PostgreSQL dédié) lierait l'exporter au schéma interne de DefectDojo.

#### 4.9.4 Tableau de bord Sécurité et alertes

Les panneaux définis en phase 4 (« Pas encore de données ») sont maintenant alimentés. Trois sections ont été ajoutées ou complétées : **vulnérabilités actives** (par sévérité, par outil, évolution, couvertes par une exception, dernier import), **exceptions** (nombre, prochaine échéance, temps restant pour chacune) et **pipelines GitHub** (statut, date, durée, historique, état des sources).

| Alerte | Règle | Sévérité |
|---|---|---|
| `VulnerabiliteCritique` — « Nouvelle vulnérabilité critique » | `sum by (tool) (security_findings{severity="critical"}) > 0` | critical |
| `ExceptionSecuriteExpireBientot` | `security_exception_expiry_timestamp_seconds - time() < 7 j` | warning |
| `SourceSecuriteInjoignable` (ajoutée) | source de l'exporter en échec depuis 15 min | warning |

Sans la troisième règle, une panne de DefectDojo ou de l'API GitHub figerait le tableau de bord sur ses dernières valeurs sans que personne ne le remarque. Les trois règles ont des tests unitaires `promtool`. Le test de l'expiration vérifie : rien à J-8, alerte à J-6, alerte « déjà expirée » après l'échéance.

#### 4.9.5 Démonstration : vulnérabilité → DefectDojo → Grafana → e-mail

Une dépendance vulnérable est ajoutée sur une branche de démonstration, **jamais fusionnée** : `demo/phase9/requirements.txt` contient `pyyaml==5.3.1` (CVE-2020-14343, Critical, exécution de code au chargement d'un YAML). Le fichier est marqué `DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION`.

| Heure (UTC) | Étape | Preuve |
|---|---|---|
| 22:08:48 | `git push` de la branche `demo-phase9-vulnerabilite` | — |
| 22:10:47 | Exécution « Sécurité » 47435380464 : Trivy fs trouve `critical=1`, la **gate bloque** | journal du job |
| 22:11:09 | `sync_defectdojo.py --run-securite 47435380464` : « Trivy fs : nouveaux 1 » | captures 31, 32 |
| 22:12:43 | Prometheus : `VulnerabiliteCritique` passe à *firing* (tool = trivy-fs) | capture 33 |
| 22:12:58 | E-mail « [ALERTE CRITICAL] Nouvelle vulnérabilité critique » dans `alertes@` | capture 34 |
| 22:16:31 | Retour à l'état de `main` : réimport de la dernière exécution de `main` ; DefectDojo **clôture** la CVE (« clôturés 1 ») | — |
| 22:17:43 | Alerte résolue, e-mail « [RÉSOLU] » à 22:17:58 | captures 35, 36 |

Entre le push et l'e-mail, il s'écoule un peu plus de 4 minutes, dont 2 minutes de pipeline. L'import est lancé à la main ; une fois la vulnérabilité importée, Grafana et l'e-mail suivent en moins de 2 minutes.

**Effet inattendu, utile** : sur la branche de démonstration, Semgrep a aussi relevé une High dans **mon propre script** (`python.lang.security.use-defused-xml-parse`) : `sync_defectdojo.py` lisait le rapport ZAP avec le module `xml` standard, exposé aux entités externes et aux « bombes XML ». Corrigé sur la branche de la phase 9 : le script lit désormais le rapport JSON, sans analyse XML. Cette High est visible dans la capture 32, puis clôturée par le réimport.

#### 4.9.6 Captures

![Produit DefectDojo](captures/31-defectdojo-produit.png)
*Capture 31 — Produit « Webmail Roundcube » dans DefectDojo : un engagement CI/CD par pipeline (Sécurité : 4 tests, DAST : 1 test), avec les vulnérabilités actives, acceptées (93 et 3) et totales.*

![Vulnérabilités DefectDojo](captures/32-defectdojo-findings.png)
*Capture 32 — Vulnérabilités actives triées par sévérité pendant la démonstration : CVE-2020-14343 (PyYAML 5.3.1, Critical) en tête, puis la High Semgrep trouvée dans le script d'import.*

![Tableau de bord Sécurité alimenté](captures/33-dashboard-securite-defectdojo.png)
*Capture 33 — Tableau de bord Sécurité alimenté par DefectDojo : alerte VulnerabiliteCritique en cours (trivy-fs), 1 Critical, 1 High, répartition par outil, exceptions (9 actives, prochaine échéance dans 4 semaines) et statut des pipelines de `main`.*

![E-mail d'alerte](captures/34-mail-vulnerabilite-critique.png)
*Capture 34 — E-mail « Nouvelle vulnérabilité critique » reçu dans la boîte `alertes@` (Roundcube), avec le lien vers DefectDojo et le tableau de bord.*

![Tableau de bord après correction](captures/35-dashboard-securite-apres-correction.png)
*Capture 35 — Après réimport de `main` : 0 Critical, 0 High ; la marche de la courbe « Critiques » montre l'apparition puis la clôture de la vulnérabilité.*

![E-mail de résolution](captures/36-mail-vulnerabilite-resolue.png)
*Capture 36 — E-mail de résolution : alerte active 5 minutes (22:12:43 → 22:17:43).*

#### 4.9.7 Difficultés

| Problème | Correction |
|---|---|
| Analyseur ZAP de DefectDojo limité au XML | Rapport `traditional-xml` ajouté au plan ZAP |
| Filtres d'API différents de la documentation (`product__name` refusé sur les engagements, `engagement__product` sur les tests) | Filtrage par identifiant de produit, puis par engagement |
| Les exceptions ZAP ne correspondaient à rien : DefectDojo ne garde que le `pluginid`, et recapitalise les titres (« Script-SRC Unsafe-Eval ») | Titre → `alertRef` relu dans le rapport ZAP, comparaison insensible à la casse |
| Compte de l'exporter : 0 vulnérabilité visible malgré le rôle « Reader » | En 3.5, l'accès passe par la liste `authorized_users` du type de produit (les rôles par produit ont quitté la version libre) ; ajout par la console Django. Mot de passe non modifiable par l'API : passé par l'entrée standard |
| Test de droits : le `PATCH` de l'exporter a réussi et a changé une sévérité | Sévérité d'origine rétablie (Low, d'après le rapport Trivy) ; limite documentée ci-dessus |
| Fausse alerte `ConteneurArrete` sur l'`initializer` de DefectDojo, qui s'arrête normalement | Label `webmail.tache-ponctuelle=true` transmis par cAdvisor et exclu par la règle |
| `MemoireConteneurElevee` en attente sur uWSGI (880 Mio pour 1 Gio) | Limite portée à 1,5 Gio : l'alerte avait raison, la limite était trop basse |
| Semgrep : analyse XML non sûre dans le script d'import | Lecture du rapport JSON (voir la démonstration) |

**Limites** : l'import n'est pas automatique (il l'est devenu en phase 10 bis, § 4.11.2). Il est lancé à la main ou par une tâche planifiée locale : un runner GitHub ne peut pas joindre un DefectDojo publié sur `127.0.0.1`, et ouvrir DefectDojo sur Internet pour cela serait un risque disproportionné. Autres limites : le compte de l'exporter peut modifier des vulnérabilités (voir plus haut), et l'API GitHub sans jeton plafonnait à 60 requêtes par heure (levé en phase 13 par un jeton limité au dépôt).

### 4.10 Phase 10 — Tests de charge (k6)

**Objectif** : mesurer ce que le webmail supporte avec un parcours utilisateur réaliste, trouver le point de rupture et son origine, et vérifier que la plateforme d'observabilité voit et signale la dégradation.

```mermaid
flowchart LR
    k6[k6 2.4.0<br/>conteneur, webmail-net] -->|parcours HTTP| tr[Traefik] --> rc[Roundcube] --> pg[(PostgreSQL)]
    rc -->|IMAP / SMTP| gm[GreenMail]
    k6 -->|remote write<br/>histogrammes natifs| prom[(Prometheus)]
    tr & cad[cAdvisor] --> prom
    prom --> graf[Grafana<br/>Tests de charge k6] & am[Alertmanager] -->|e-mail| gm
    ci[deploy-dast.yml] -->|profil smoke| k6
```

#### 4.10.1 Scénario (`load-tests/k6/scenario.js`)

Une itération = un utilisateur virtuel (VU) qui fait ce que fait un navigateur :

| Étape | Requête | Contrôle (check) |
|---|---|---|
| 1 | `GET /?_task=login`, lecture du jeton CSRF `_token` | page 200 avec le formulaire |
| 2 | `POST` de connexion (`_token`, `_user`, `_pass`) | boîte de réception (lien de déconnexion), lecture du `request_token` de la session |
| 3 | liste de la boîte en AJAX (`_action=list&_remote=1`, en-tête `X-Roundcube-Request`) | réponse JSON |
| 4 | ouverture d'un e-mail choisi au hasard | corps du message affiché |
| 5 | rédaction (`_action=compose` → identifiant `_id`), puis envoi d'un e-mail à soi-même | « sent_successfully » |
| 6 | déconnexion (`_task=logout&_token=…`) | retour à la page de connexion |

- Temps de réflexion d'1 s entre deux actions (2 s pour écrire l'e-mail) : environ 10 requêtes et 9 s par parcours.
- **Seuils** : `http_req_duration p(95) < 800 ms`, `http_req_failed < 1 %`, et `checks > 99 %`. Ce dernier seuil a été ajouté parce qu'une page d'erreur renvoyée en HTTP 200 n'est pas une « erreur HTTP » (voir les résultats).
- Les échecs fonctionnels sont comptés par étape (`webmail_echecs_fonctionnels{etape}`) : un compteur peut être mesuré palier par palier, alors que le taux `checks` de k6 est cumulé.
- Label `testid` (`profil-AAAAMMJJ-HHMMSS`) sur toutes les métriques ; pas de label `url` (il contient l'UID du message : une série par e-mail dans Prometheus).
- Identifiants lus dans l'environnement, jamais dans le script.

| Profil | Charge |
|---|---|
| `smoke` | 1 VU pendant 1 min |
| `charge` | montée à 20 VU en 1 min, palier de 3 min, descente en 1 min |
| `stress` | paliers de 2 min (30 s de montée + 90 s de palier) à 20, 40, 60, 80, 100, 130, 160 et 200 VU |
| `pic` | 5 VU, puis 150 VU en 10 s pendant 1 min, puis retour à 5 VU |

#### 4.10.2 Exécution et collecte

- **k6 2.4.0** (`grafana/k6`, épinglé par version et empreinte), service `k6` de `docker-compose.observability.yml` sous le profil compose `charge` : il ne démarre jamais avec `up`. Il vise `http://traefik` sur `webmail-net`, comme un utilisateur.
- **Remote write** : le récepteur de Prometheus était déjà activé pour Tempo (`--web.enable-remote-write-receiver`). k6 envoie ses latences en **histogrammes natifs** (`K6_FEATURES=native-histograms`), qui permettent de calculer p50/p95/p99 sur n'importe quelle fenêtre. Avec les simples statistiques de tendance de k6, les quantiles seraient cumulés depuis le début du test. Limite : la sortie `experimental-prometheus-rw` est dépréciée dans k6 2.x (retrait prévu en v3, au profit d'OpenTelemetry ; notre OTel Collector pourrait alors la relayer).
- **`scripts/test_charge.py`** : empêche la mise en veille de Windows, vide la boîte de test (IMAP) et y dépose un e-mail, lance k6, enregistre la sortie du terminal, puis calcule les résultats à partir du résumé k6 et de Prometheus. Les résultats sont calculés globalement et par palier : VU, débit, quantiles, erreurs, CPU, RAM et processus des conteneurs, alertes déclenchées.

#### 4.10.3 Tableaux de bord

- **« Tests de charge k6 »** (nouveau, généré) : choix de l'exécution (`testid`) ; VU max, débit, p95, erreurs HTTP, échecs fonctionnels, e-mails envoyés sur la période ; VU et débit (requêtes et parcours réussis) ; p50/p95/p99 avec la ligne d'objectif à 800 ms ; erreurs par étape ; p95 et codes de statut par étape ; latence client (k6) et serveur (Traefik) ; processus Apache ; CPU et mémoire des conteneurs du parcours, avec les VU en surimpression.
- **Application** : rangée « Tests de charge (k6) » (requêtes Traefik et VU, p95 Traefik et p95 k6).
- **Infrastructure** : rangée « Parcours web pendant les tests de charge » (CPU et mémoire en % de la limite de Roundcube, PostgreSQL, Traefik et GreenMail, avec les VU).

#### 4.10.4 Résultats

Machine : 8 cœurs, 15,5 Gio pour Docker. Limites mémoire : Roundcube 512 Mio, PostgreSQL 512 Mio, Traefik 256 Mio, GreenMail 768 Mio. Quantiles et taux d'erreur tirés du résumé k6 (toute la durée du test) ; CPU et RAM de cAdvisor (maximum sur le test, 100 % = un cœur).

| | smoke | charge | stress | pic |
|---|---:|---:|---:|---:|
| VU max | 1 | 20 | 200 | 150 |
| Requêtes (total) | 64 | 4 051 | 158 855 | 9 334 |
| Requêtes/s (moyenne) | 0,9 | 13,3 | 151,3 ⚠️ | 33,5 (107,5 au pic) |
| p50 | 212 ms | 304 ms | 124 ms ⚠️ | 333 ms |
| p95 | 380 ms | 593 ms | 395 ms ⚠️ | **1 455 ms** |
| p99 | 400 ms | 1 145 ms | **14 038 ms** | 2 835 ms |
| Erreurs HTTP | 0 % | 0 % | 0,15 % ⚠️ | 0,01 % |
| Checks réussis | 100 % | 100 % | **53,4 %** | 99,98 % |
| Parcours complets (e-mails envoyés) | 7 | 450 | 1 059 sur 137 153 itérations | 1 037 |
| CPU max Roundcube / PostgreSQL / Traefik | 2 / 2 / 1 % | 70 / 80 / 12 % | 209 / 195 / 50 % | 251 / 242 / 26 % |
| RAM max Roundcube / PostgreSQL / Traefik | 98 / 38 / 52 Mio | 167 / 49 / 61 Mio | **511** / 239 / 134 Mio | **510** / 205 / 92 Mio |
| CPU / RAM max GreenMail | 1 % / 122 Mio | 34 % / 156 Mio | **106 %** / 311 Mio | 86 % / 243 Mio |
| Objectifs (p95 < 800 ms, erreurs < 1 %) | ✅ | ✅ | ❌ | ❌ (p95) |
| Alertes déclenchées | aucune | aucune | `CpuConteneurEleve` (roundcube, db, mailserver), `MemoireConteneurElevee` (roundcube), `LatenceP95Elevee`, `ForceBruteConnexion` ; puis `ServeurMailIndisponible` (voir plus bas) | `LatenceP95Elevee` (e-mail reçu, capture 45) |

⚠️ Les chiffres globaux du stress sont **trompeurs** : au-delà de 80 VU, la plupart des parcours échouent dès la première page, en quelques millisecondes, puis recommencent. Ces échecs rapides gonflent le débit et font baisser la médiane. Seuls les checks (53 %) et les e-mails envoyés (1 059 pour 137 153 itérations) montrent l'effondrement. D'où l'analyse par palier :

| Palier (stress) | Req/s | p50 | p95 | p99 | Échecs fonctionnels | CPU Roundcube | RAM Roundcube | CPU PostgreSQL | CPU GreenMail | Processus Apache | Objectifs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| 20 VU | 18,2 | 223 ms | 377 ms | 416 ms | 0 | 30 % | 126 Mio | 36 % | 6 % | 14 | ✅ |
| 40 VU | 36,3 | 219 ms | 390 ms | 419 ms | 0 | 51 % | 160 Mio | 55 % | 15 % | 20 | ✅ |
| **60 VU** | **15,6** | 962 ms | **12 266 ms** | 20 080 ms | 0 | 52 % | 381 Mio | 57 % | **106 %** | 62 | ❌ |
| 80 VU | 95,1 | 28 ms | 249 ms | 36 919 ms | 5 258 | 30 % | 510 Mio | 47 % | 102 % | 115 | ❌ |
| 100 à 200 VU | 272 à 300 | ≈ 125 ms | ≈ 330 ms | 1 à 16 s | ≈ 15 000 par palier | 164 à 195 % | ≈ 510 Mio | ≈ 190 % | ≈ 75 % | ≈ 152 | ❌ |

**Point de rupture : entre 40 et 60 VU.** À 40 VU, le webmail tient les objectifs (36 req/s, p95 = 390 ms). À 60 VU, le débit **baisse** (15,6 req/s) alors que la charge augmente, et le p95 passe à 12 s : c'est la saturation. À partir de 80 VU vient l'effondrement : les erreurs apparaissent et la majorité des parcours échouent.

Le pic confirme que la capacité dépend de l'état du serveur mail. 150 VU pendant 1 minute passent sans erreur, mais avec un p95 de 1,3 s : la boîte ne contenait alors qu'une cinquantaine d'e-mails, contre près de 900 au palier de 60 VU du stress (voir ci-dessous). Après le pic, le p95 revient à 405 ms dès que la charge retombe.

#### 4.10.5 Goulot d'étranglement

L'enchaînement, mesuré :

1. **GreenMail sature en premier.** Au palier de 60 VU, il plafonne à environ **1 cœur** (106 %) alors que la machine en a 8, et chaque requête IMAP ralentit. Cause : la JVM de GreenMail a reçu automatiquement un tas de **192 Mio** (25 % de 768 Mio) et le ramasse-miettes **Serial**, qui ne travaille que sur un seul thread (`java -XX:+PrintFlagsFinal` : `MaxHeapSize = 201326592`, `UseSerialGC = true`). GreenMail garde tous les e-mails en mémoire. Ici, tous les VU partagent la même boîte, qui reçoit un e-mail par parcours, plus sa copie dans « Envoyés ». En passant de 409 à 893 e-mails entre le début des paliers 40 et 60 VU, le tas se remplit. Le ramasse-miettes tourne alors en continu sur un cœur, avant l'`OutOfMemoryError` (92 occurrences dans les logs). Mesure complémentaire : à charge constante (20 VU), doubler la boîte (172 → 379 e-mails) ne coûte que 10 à 30 % de latence. C'est donc la saturation du tas, et non la taille de la boîte en elle-même, qui fait décrocher GreenMail.
2. **Les requêtes s'accumulent dans Roundcube** (loi de Little : à débit égal, des requêtes plus longues font plus de requêtes simultanées). On compte 14 processus Apache à 20 VU, 62 à 60 VU, 115 à 80 VU, puis 150, le maximum (`AH00161: server reached MaxRequestWorkers`). La mémoire de Roundcube atteint **511 Mio sur 512** (alerte `MemoireConteneurElevee`).
3. **PostgreSQL refuse les connexions.** Roundcube ouvre une connexion par requête HTTP (`db_persistent = false`). Mesuré : 23 102 connexions pour environ 25 000 requêtes réellement traitées, chacune avec un fork et une authentification SCRAM. C'est ce qui explique le CPU élevé de PostgreSQL dès 20 VU (36 à 80 %). Apache autorise **150** processus, mais PostgreSQL n'accepte que **100** connexions (`max_connections`). Au-delà : `FATAL: sorry, too many clients already`, **136 342 fois**.
4. **Roundcube renvoie sa page d'erreur de base de données en HTTP 200.** Pour Traefik, k6 et l'alerte `TauxErreurs5xxEleve`, tout va bien : 0 % de 5xx et 0,15 % d'erreurs HTTP. La page de connexion n'a simplement plus de formulaire. Seuls les checks fonctionnels de k6 le voient. C'est la justification du seuil `checks > 99 %`.

Le **premier goulot est donc GreenMail**, un serveur de test qui n'est pas fait pour la charge. Le **désaccord Apache 150 / PostgreSQL 100** transforme ensuite un ralentissement en erreurs. Traefik n'est jamais en cause : au plus 50 % d'un cœur et 134 Mio.

**Pistes**, non appliquées dans un premier temps : chacune change l'objet mesuré et demande une nouvelle campagne. Les trois premières ont ensuite été appliquées et mesurées (§ 4.10.10).

| Constat | Piste |
|---|---|
| GreenMail (tas de 192 Mio, ramasse-miettes Serial, boîte partagée) | En production, un vrai serveur IMAP (Dovecot), qui stocke sur disque. Pour les tests : `-Xmx` et G1GC, plus de mémoire, une boîte par VU |
| Apache 150 > PostgreSQL 100 | `MaxRequestWorkers` ≤ `max_connections` (et adapté aux 512 Mio : environ 3,4 Mio par processus mesurés), ou un pool de connexions (PgBouncer) |
| Une connexion PostgreSQL par requête, avec SCRAM | Pool de connexions ; `db_persistent` à évaluer avec ce pool |
| Page d'erreur en HTTP 200 | Surveillance synthétique : un parcours k6 `smoke` planifié, qui se connecte vraiment (la sonde HTTP ne charge que la page de connexion) |

#### 4.10.6 Ce que le test a révélé sur la supervision : un angle mort corrigé

Après le stress, le webmail était **inutilisable** : GreenMail, à court de mémoire, envoyait toujours son message d'accueil IMAP, mais fermait la session dès la première commande. Pourtant :

- les sondes `tcp_connect` IMAP et SMTP restaient vertes : le port était ouvert ;
- la sonde HTTP « Webmail (via Traefik) » restait verte, et la disponibilité affichée était de **100 %** pendant tout le stress, alors que 46 % des parcours échouaient (capture 40). Elle ne charge que la page de connexion.

Corrections (testées sur l'incident lui-même, avant de redémarrer GreenMail) :

- modules blackbox **`imap_capability`** (accueil `* OK`, `a1 CAPABILITY`, réponse `a1 OK`) et **`smtp_ehlo`** (accueil `220`, `EHLO`, réponse `250`), à la place de `tcp_connect` ;
- alerte **`ServeurMailIndisponible`** (critical, 1 min), avec son test unitaire `promtool` ;
- résultat : la sonde IMAP est passée à 0, et l'alerte s'est déclenchée à 13:01:09 (captures 43 et 44). Après `docker compose restart mailserver`, elle s'est résolue à 13:02 ; e-mails d'alerte et de résolution reçus.

**Erreur de ma part, corrigée** : la première version des sondes envoyait ses commandes terminées par `\n`, alors que SMTP exige `\r\n` (CRLF). GreenMail SMTP ne répondait donc pas à `EHLO`, **même sain**. La ligne « SMTP (GreenMail) » des captures 43 et 44 est un **faux positif** de la sonde, corrigé ensuite (13:06). Seule la ligne IMAP correspond à une panne certaine, confirmée indépendamment par une session Python fermée dès `CAPABILITY`. Les journaux d'Alertmanager montrent toutefois que ses propres envois SMTP ont échoué pendant l'incident (13:01:27 à 13:01:41), avant de réussir après le redémarrage : le SMTP était donc probablement atteint lui aussi.

Limite qui demeure : les e-mails d'alerte passent par ce même GreenMail. S'il tombe, l'alerte reste visible dans Grafana et Alertmanager, mais l'e-mail attend (Alertmanager réessaie). Un second canal (webhook, prévu en option) lèverait cette dépendance.

#### 4.10.7 Intégration continue

Job **« Test de charge k6 (smoke) »** dans `deploy-dast.yml`, en parallèle du DAST et sur les mêmes déclencheurs. Il déploie la pile applicative dans le runner et lance le même `scenario.js`, profil `smoke`, sans Prometheus. Il **échoue si un seuil est franchi** (code 99 de k6) ; tableau des mesures dans le Job Summary, artefact `k6-smoke`. La création du `.env` éphémère est désormais partagée par les deux jobs (`scripts/env_ephemere.sh`). Le job n'est pas exigé par la protection de `main` : un runner partagé a des performances variables, et le smoke vérifie surtout que le parcours **fonctionne**.

Première exécution (PR #8, exécution 47648611691) : **verte en 2 min 22 s**, déploiement compris. 63 requêtes, p50 / p95 / p99 = 186 / 344 / 346 ms, 0 % d'erreurs, 55 checks sur 55, 7 parcours complets. La boîte du runner est vide au départ : la première itération n'a aucun e-mail à ouvrir, d'où 55 checks au lieu de 56.

#### 4.10.8 Captures (première campagne)

![k6 en terminal, profil charge](captures/37-k6-terminal-charge.png)
*Capture 37 — Sortie de k6, profil charge : seuils respectés (p95 = 593 ms, 0 % d'erreurs, 100 % des checks), 450 parcours complets. Rendu, dans une fenêtre de terminal, de la sortie réelle enregistrée par `test_charge.py`.*

![k6 en terminal, profil stress](captures/38-k6-terminal-stress.png)
*Capture 38 — Sortie de k6, profil stress : seuil `checks` franchi (53,43 %), échecs ventilés par étape (125 170 pages de connexion sans formulaire), p99 = 14 s. Les 125 664 messages d'erreur répétés sont regroupés en une ligne signalée entre crochets.*

![Tableau de bord k6, stress](captures/39-dashboard-k6-stress.png)
*Capture 39 — Tableau de bord « Tests de charge k6 » sur le stress : montée des VU par paliers, effondrement des parcours réussis et pic de latence vers 12:41 (palier de 60 VU), puis débit apparent élevé fait d'échecs rapides (« page de connexion »). En bas : Roundcube à 100 % de sa limite mémoire, 150 processus Apache.*

![Application pendant le stress](captures/40-dashboard-application-stress.png)
*Capture 40 — Tableau de bord Application sur la même période : p95 Traefik plafonnée à 10 s (dernier seuil de l'histogramme), 0 % de 5xx et disponibilité affichée à 100 %, alors que les parcours échouaient. C'est l'angle mort décrit au § 4.10.6. La sonde « Roundcube (direct) » échoue par intermittence.*

![Infrastructure pendant le stress](captures/41-dashboard-infrastructure-stress.png)
*Capture 41 — Tableau de bord Infrastructure sur le stress : hôte jusqu'à environ 85 % de CPU, Roundcube et PostgreSQL vers 200 % (2 cœurs), GreenMail plafonné à environ 100 % (1 cœur), Roundcube à 99,9 % de sa limite mémoire.*

![Tableau de bord k6, pic](captures/42-dashboard-k6-pic.png)
*Capture 42 — Profil pic : 150 VU en 10 s, p95 jusqu'à 3 s sur l'étape « liste », aucune erreur, retour à la normale après le pic ; Roundcube touche 100 % de sa limite mémoire.*

![Alerte ServeurMailIndisponible](captures/43-prometheus-alerte-serveur-mail.png)
*Capture 43 — Prometheus : alerte `ServeurMailIndisponible` en cours après le stress (GreenMail à court de mémoire). Seule la ligne IMAP est une panne avérée ; la ligne SMTP vient de l'erreur de sonde (CRLF) décrite plus haut.*

![Infrastructure pendant l'incident GreenMail](captures/44-dashboard-infrastructure-serveur-mail.png)
*Capture 44 — Tableau de bord Infrastructure pendant l'incident : sonde IMAP « DOWN » (même remarque pour SMTP), alors que les sondes HTTP du webmail sont « UP ».*

![E-mail d'alerte de latence](captures/45-mail-alerte-latence-pic.png)
*Capture 45 — E-mail « [ALERTE WARNING] Latence p95 élevée » reçu dans la boîte `alertes@` pendant le pic.*

#### 4.10.9 Difficultés (première campagne)

| Problème | Correction |
|---|---|
| Premier smoke : une requête « durait » 1 h 04 (mise en veille de Windows pendant le test) | `test_charge.py` empêche la veille, comme `demo_alertes.py` en phase 5 |
| Le label `profil` (option `tags`) n'arrive pas dans Prometheus | Le `testid` commence par le nom du profil |
| Les taux k6 (`checks`, `http_req_failed`) arrivent en jauges cumulées, inutilisables par palier | Erreurs HTTP calculées sur `k6_http_reqs_total{expected_response="false"}`, compteur `webmail_echecs_fonctionnels` |
| 127 000 lignes d'erreur dans la sortie du stress (`fail()` à chaque parcours interrompu) | Extraction en échec comptée, sans message |
| Remise à zéro de la boîte impossible après le stress (GreenMail coupe un `STORE 1:*` sur plus de 1 000 messages) | Suppression par lots de 200, avec reprise ; puis redémarrage de GreenMail |
| Le pic a dû être relancé : GreenMail était hors service après le stress | Redémarrage, puis pic sur un serveur sain |
| Sonde SMTP en échec sur un serveur sain | Commandes terminées par CRLF (`\r`, blackbox ajoute `\n`) |
| Alertes encore en cours avant un test, attribuées à tort à ce test | Ignorées si elles étaient déjà actives au début du test |
| Débit et médiane du stress trompeurs (échecs rapides) | Analyse par palier, courbe « parcours réussis / s », seuil `checks` |

**Limites** : un seul compte de test pour tous les VU (une boîte partagée, ce qui accentue la charge sur GreenMail) ; k6 tourne sur la même machine que la pile (37 % d'un cœur au maximum) ; une seule campagne, sans répétition. Les valeurs absolues sont donc indicatives, mais l'enchaînement des causes est mesuré.

#### 4.10.10 Optimisation guidée par l'observabilité

**Objectif** : boucler la démarche. La mesure (§ 4.10.4 à 4.10.6) a désigné des causes ; on corrige ces causes, on relance **exactement le même stress**, et on compare. On vérifie ainsi que l'observabilité a bien mené à de vraies améliorations, et on cherche le goulot suivant.

```mermaid
flowchart LR
    m[Mesure<br/>stress AVANT] --> d[Diagnostic<br/>logs, cAdvisor, k6] --> c[Corrections<br/>sonde + 3 réglages] --> r[Même stress<br/>APRÈS] --> n[Nouveau goulot<br/>et nouveaux angles morts]
    n -.-> c
```

##### 4.10.10.1 Correction de l'angle mort : sonde de contenu

Reproduction contrôlée : 100 connexions `pg_sleep` ouvertes dans PostgreSQL (`max_connections` = 100). La page de connexion renvoie alors **HTTP 200** avec `<title>Internal Error</title>` et « Oops... something went wrong! », sans formulaire. Roundcube journalise `DB Error: … FATAL: sorry, too many clients already`. Pour la sonde `http_2xx`, tout va bien.

- Module blackbox **`http_webmail_contenu`** : HTTP 200 exigé, `fail_if_body_not_matches_regexp` sur `id="rcmloginuser"` (le formulaire, que Roundcube n'affiche qu'après avoir ouvert une session en base) et `fail_if_body_matches_regexp` sur les textes d'erreur de Roundcube (erreur fatale, erreur de base de données, en anglais et en français). Job `blackbox-webmail-contenu` sur `http://traefik:80/?_task=login`.
- Alerte **`WebmailPageErreur`** (critical, 1 min), avec un test `promtool` : la sonde HTTP reste bonne, la sonde de contenu échoue, et seule `WebmailPageErreur` part.
- La tuile « Disponibilité du webmail » du tableau Application utilise désormais cette sonde.
- Une sonde qui se connecte vraiment n'est pas possible avec blackbox : il faudrait un jeton CSRF et un cookie, sur plusieurs requêtes. Le cas « IMAP en panne, page de connexion intacte » reste couvert par `imap_capability` et l'alerte `ServeurMailIndisponible` (§ 4.10.6).

Résultat (reproduit deux fois, à 13:37 et à 14:08) : la sonde de contenu passe à 0 dès la sonde suivante, **la sonde HTTP reste à 1**, l'alerte se déclenche après 1 min, l'e-mail arrive dans `alertes@`, puis l'alerte se résout dès que les connexions se libèrent (captures 48 et 49).

##### 4.10.10.2 Les trois corrections

| Constat (mesuré) | Correction | Fichier |
|---|---|---|
| 150 processus Apache pour 100 connexions PostgreSQL : 136 391 refus « too many clients » | `MaxRequestWorkers` **80**. `max_connections` = 100 devient explicite : 97 connexions utilisables (3 réservées au superutilisateur), soit une marge de 17 pour l'administration. Au-delà de 80 requêtes simultanées, les suivantes attendent dans la file d'Apache au lieu d'échouer. | `app/Dockerfile`, `docker-compose.app.yml` |
| GreenMail : tas Java de 192 Mio choisi automatiquement, ramasse-miettes Serial (un seul thread) bloqué sur un cœur | `-Xms640m -Xmx640m -XX:+UseG1GC`, limite du conteneur portée de 768 Mio à **1 Gio** (~380 Mio hors tas). Vérifié sur le processus : `MaxHeapSize = 671088640`, `UseG1GC = true`. | `docker-compose.app.yml` |
| Boîte partagée, jamais vidée : 409 puis 893 e-mails entre les paliers 40 et 60 VU | `test_charge.py --vider-paliers` : au début de chaque palier, INBOX réduite aux 100 e-mails les plus récents et Sent vidé. Les 100 plus récents sont gardés pour qu'un VU n'ouvre jamais un e-mail qui vient d'être supprimé (la liste affichée en contient 50). | `scripts/test_charge.py` |

`test_charge.py` compte aussi, dans les journaux des conteneurs, les refus « too many clients » et les `OutOfMemoryError`. Le stress AVANT a été réanalysé avec ce même outil, avant que les conteneurs soient recréés (et leurs journaux effacés).

##### 4.10.10.3 Avant / après

Même profil (`stress` : paliers de 2 min à 20, 40, 60, 80, 100, 130, 160 et 200 VU), même état de départ (boîte réinitialisée, 1 e-mail), même machine. Paliers : les 60 dernières secondes de chaque palier. AVANT = `stress-20261206-113459`, APRÈS = `stress-20261206-124410`. Sorties brutes dans `docs/resultats.md`.

| | AVANT | APRÈS |
|---|---:|---:|
| **Point de rupture** (premier palier hors objectifs) | **60 VU** (tient à 40) | **80 VU** (tient à 60) |
| **Capacité utile** (parcours complets/s, meilleur palier) | 4,0 /s à 40 VU | **7,4 /s à 80 VU (+85 %)** |
| 20 VU : req/s, p95 | 18,2 req/s, 377 ms | 18,3 req/s, 352 ms |
| 40 VU : req/s, p95 | 36,3 req/s, 390 ms | 36,2 req/s, 398 ms |
| 60 VU : req/s, p95 | ❌ 15,6 req/s, **12 266 ms** | ✅ **54,1 req/s, 412 ms** |
| 80 VU : req/s, p95 | ❌ 95,1 req/s ⚠️, 249 ms ⚠️ (5 258 échecs rapides) | ❌ 66,4 req/s, 832 ms (0 échec) |
| 100 VU : req/s, p95 | ❌ 271,6 req/s ⚠️, 323 ms ⚠️ (15 214 échecs rapides) | ❌ 62,7 req/s, 2 246 ms (0 échec) |
| Échecs fonctionnels de 20 à 100 VU | 20 472 | **0** |
| Erreurs HTTP de 20 à 100 VU | jusqu'à 0,78 % | **0 %** |
| Erreurs sur tout le test : HTTP, puis checks réussis | 0,15 % ; 53,4 % | 82,2 % ⚠️ ; 11,1 % (voir ci-dessous) |
| E-mails envoyés (parcours complets) | 1 059 | **3 240 (×3)** |
| CPU max Roundcube / PostgreSQL / Traefik / GreenMail | 209 / 195 / 50 / 106 % | 199 / 246 / 82 / **706 %** |
| RAM max Roundcube / PostgreSQL / Traefik / GreenMail | **511** / 239 / 134 / 311 Mio | 497 / 201 / 122 / **776** Mio |
| Limite RAM GreenMail | 768 Mio | 1 024 Mio |
| Processus Apache max | 153 (`MaxRequestWorkers` atteint) | 86 (80 processus de travail + processus annexes) |
| Refus « too many clients » (PostgreSQL) | **136 391** | **0** |
| `OutOfMemoryError` GreenMail pendant le test | 2 (puis 90 après la fin du test) | **199** (dès 13:54:45, palier de 130 VU) |
| Alertes déclenchées | `CpuConteneurEleve` (roundcube, db, mailserver), `MemoireConteneurElevee` (roundcube), `LatenceP95Elevee`, `ForceBruteConnexion`, puis `ServeurMailIndisponible` après le test | les mêmes, plus `ServeurMailIndisponible` (IMAP, SMTP) **pendant** le test ; `WebmailPageErreur` : aucune (pas de page d'erreur, la base n'est plus saturée) |

⚠️ Comme pour le premier stress, il faut lire les paliers et non les totaux. AVANT, les débits élevés et les p95 bas à 80 et 100 VU sont faits d'échecs rapides (pages d'erreur en HTTP 200). APRÈS, le taux d'erreur global de 82 % vient presque entièrement des paliers de 130 et 160 VU : **171 470 réponses 503**, renvoyées en quelques millisecondes (938 req/s à 160 VU), après la chute de GreenMail (§ 4.10.10.4). Jusqu'à 100 VU inclus, il n'y a eu **aucune erreur**, ni HTTP ni fonctionnelle. La métrique qui résume le mieux la comparaison est celle des e-mails envoyés : un parcours complet, du login à l'envoi. Elle est multipliée par 3.

**Ce que chaque correction a apporté** :
- **Apache 80 ≤ PostgreSQL** : 0 refus de connexion, contre 136 391. Le ralentissement ne se transforme plus en pages d'erreur ; il se traduit par de l'attente (p95 de 832 ms à 80 VU, puis 2,2 s à 100 VU), sans échec. Roundcube ne sature plus sa mémoire avant 100 VU (292 Mio à 80 VU, contre 510).
- **JVM et boîte allégée** : à 60 VU, GreenMail reste à 39 % de CPU (contre 106 %), et le palier tient les objectifs avec 54 req/s (3,5 fois plus). La boîte a été allégée 4 fois avec succès (110, 452, 703 et 930 e-mails supprimés, en 0,8 à 11,4 s).

##### 4.10.10.4 Nouveau goulot d'étranglement : GreenMail, à nouveau, mais deux fois plus loin

L'enchaînement mesuré après les corrections :

1. **80 VU** : Roundcube (123 %) et PostgreSQL (133 %) montent, GreenMail atteint **1 cœur** (99 %). Le p95 dépasse l'objectif (832 ms), sans aucune erreur : c'est le nouveau point de rupture.
2. **100 VU** : GreenMail passe à 204 % de CPU (les threads du ramasse-miettes G1 travaillent en parallèle). Les requêtes IMAP ralentissent, les processus Apache restent occupés plus longtemps (78 sur 80). Le p95 atteint 2,2 s. Le débit plafonne (62,7 req/s pour 66,4 à 80 VU) : la capacité maximale est atteinte.
3. **130 VU (13:54:45)** : premières `OutOfMemoryError` dans GreenMail (dans `ImapHandler` et `FetchCommand`). GreenMail monte à **706 %** de CPU, presque toute la machine, en ramasse-miettes. Il ne répond plus : l'allègement de la boîte échoue (délais dépassés, sessions coupées), et l'alerte `ServeurMailIndisponible` se déclenche.
4. **Les 80 processus Apache restent bloqués** sur des appels IMAP. Le contrôle de santé de Traefik (`GET /`, délai de 5 s) échoue, et **Traefik retire Roundcube** (`traefik_service_server_up` = 0 de 13:55:45 à 13:58:45). Il répond alors lui-même **503** à toutes les requêtes. Les connexions qui passent échouent en **401** (IMAP injoignable).
5. Après le test, GreenMail reste inutilisable, comme la première fois : `docker compose restart mailserver`.

**Conclusion** : le goulot est **toujours GreenMail**, mais il est repoussé de 60 à 80-100 VU, et la base de données n'est plus un point de défaillance. Un point nouveau : la taille de la boîte n'est pas la cause principale. Au moment de l'OOM, la boîte contenait au plus ~2 000 petits e-mails (quelques Ko chacun), bien moins que 640 Mio. Les erreurs apparaissent dans le traitement des sessions IMAP (`FETCH`) : la mémoire est consommée par la **concurrence** (une session IMAP par requête Roundcube, 80 en parallèle) plus que par le stockage. C'était déjà suggéré par la mesure complémentaire du § 4.10.5 (doubler la boîte ne coûtait que 10 à 30 % de latence). Faute de métriques JVM (aucun exportateur JMX), l'occupation du tas n'est pas mesurée : c'est une **hypothèse étayée**, pas une mesure. Prochaine étape : un serveur IMAP de production (Dovecot, stockage sur disque), ou au minimum un exportateur JVM pour mesurer le tas.

##### 4.10.10.5 Ce que la seconde campagne a révélé sur la supervision

La boucle a aussi servi de test pour la supervision corrigée :

- ✅ **Plus de panne silencieuse en HTTP 200** : les erreurs sont maintenant de vrais codes HTTP (503 et 401) et apparaissent dans k6 et dans le panneau « Erreurs HTTP » (capture 46).
- ✅ `ServeurMailIndisponible` s'est déclenchée **pendant** le test, et non plus après. Ses e-mails n'ont pu partir qu'au redémarrage de GreenMail (14:02, capture 49 : la liste montre les envois en attente arrivés d'un coup). C'est la limite déjà signalée : le canal d'alerte dépend du serveur surveillé.
- ❌ **Deux nouveaux angles morts**, corrigés ensuite (§ 4.10.11) :
  1. **`TauxErreurs5xxEleve` ne s'est pas déclenchée** alors que 99 % des requêtes échouaient. Elle est calculée sur `traefik_service_requests_total{service="roundcube@file"}`, or un 503 renvoyé par Traefik faute de serveur sain n'est attribué à aucun service. Il n'apparaît que dans `traefik_entrypoint_requests_total` (jusqu'à 2 295 réponses 503/s). Correction proposée : calculer le taux sur l'entrypoint `web`, et alerter sur `traefik_service_server_up == 0`.
  2. **`WebmailIndisponible` et `WebmailPageErreur` ne se sont pas déclenchées** : leurs sondes échouaient une fois sur deux (Traefik remettait Roundcube en service entre deux contrôles), et chaque succès remettait à zéro le délai `for: 1m`. Correction proposée : une condition sur la proportion d'échecs, par exemple `avg_over_time(probe_success[3m]) < 0.7`.
- ⚠️ `ForceBruteConnexion` sur l'adresse de k6 : les connexions refusées faute d'IMAP (401) sont comptées comme des mots de passe erronés. C'est un faux positif connu : la règle Loki ne distingue pas les deux cas. Corrigé au § 4.10.11.

##### 4.10.10.6 Captures

![Avant / après : charge et réponse](captures/46-k6-avant-apres-charge-reponse.png)
*Capture 46 — Tableau « Tests de charge k6 », AVANT (gauche) et APRÈS (droite) les corrections, même profil de stress. Après : 3 252 e-mails envoyés au lieu de 1 065, parcours réussis jusqu'à 9,4/s, pas d'échec avant la chute de GreenMail. À droite, le bloc d'erreurs HTTP (13:55 à 14:00) correspond aux 503 de Traefik.*

![Avant / après : effet sur la plateforme](captures/47-k6-avant-apres-plateforme.png)
*Capture 47 — Même comparaison, rangée « Effet sur la plateforme ». Avant : 153 processus Apache, Roundcube à 100 % de sa mémoire, GreenMail plafonné à 1 cœur. Après : 86 processus au plus, Roundcube sous sa limite jusqu'à 100 VU, puis GreenMail à 706 % de CPU (ramasse-miettes) : le nouveau goulot.*

![Sonde de contenu pendant l'incident provoqué](captures/48-dashboard-application-page-erreur.png)
*Capture 48 — Tableau Application, PostgreSQL saturé volontairement (14:08 à 14:10) : « Webmail (page de connexion fonctionnelle) » en échec, alors que « Webmail (via Traefik) » reste vert. C'est l'angle mort du § 4.10.6, désormais visible.*

![E-mail WebmailPageErreur](captures/49-mail-alerte-page-erreur.png)
*Capture 49 — E-mail « [ALERTE CRITICAL] Webmail en erreur (page de connexion inutilisable) » reçu dans `alertes@`, puis sa résolution (14:10). Plus bas, les alertes du stress, envoyées d'un coup à 14:02, après le redémarrage de GreenMail.*

![k6 en terminal, stress après corrections](captures/50-k6-terminal-stress-apres.png)
*Capture 50 — Sortie de k6, stress APRÈS : seuils franchis (attendu pour un stress), 3 240 e-mails envoyés.*

##### 4.10.10.7 Difficultés

| Problème | Correction |
|---|---|
| Les compteurs d'`OutOfMemoryError` et de « too many clients » n'existaient que dans les journaux, qu'une recréation de conteneur efface | Comptage ajouté à `test_charge.py`, et stress AVANT réanalysé **avant** de recréer `db` et `mailserver` |
| Le premier rapport annonçait 92 `OutOfMemoryError` « pendant le stress » | Le comptage horodaté n'en trouve que 2 dans la fenêtre du test : les 90 autres sont postérieures à sa fin |
| Supprimer des e-mails pendant le test pouvait faire échouer l'étape « lecture » | On garde les 100 plus récents : la liste affichée n'en contient que 50 |
| L'e-mail d'alerte du premier essai de la sonde a été effacé par le redémarrage de GreenMail | Incident reproduit une seconde fois pour la capture 49 |

**Limites** : une seule campagne de chaque côté, sur la même machine (variance non mesurée) ; les trois corrections ont été appliquées ensemble, leurs effets ne sont donc pas isolés un par un. On peut seulement les attribuer à partir des métriques : 0 « too many clients » pour Apache/PostgreSQL, CPU de GreenMail à 60 VU pour la JVM et la boîte.

#### 4.10.11 Correction des angles morts de l'alerting

**Objectif** : corriger les trois défauts de l'alerting révélés par le stress du § 4.10.10, les couvrir par des tests, puis prouver sur une vraie panne que les bonnes alertes partent, et que la fausse ne part plus.

##### 4.10.11.1 Corrections

| Angle mort (§ 4.10.10.5) | Correction | Fichiers |
|---|---|---|
| `TauxErreurs5xxEleve` muette à 99 % d'échecs : un 503 de Traefik « sans serveur sain » n'est attribué à aucun service | Taux calculé sur le **point d'entrée** `traefik_entrypoint_requests_total{entrypoint="web"}`. Nouvelle alerte critical **`TraefikAucunServeurSain`** : `max by (service) (avg_over_time(traefik_service_server_up{service="roundcube@file"}[3m])) < 0.8`. Tableau Application : 5xx et classes de statut mesurés au point d'entrée, courbe « Roundcube retiré par Traefik ». | `alert.rules.yml`, `generer_dashboards.py` |
| Sondes instables : un succès sur deux remettait à zéro le délai `for: 1m` de `WebmailIndisponible` et `WebmailPageErreur` | **Proportion de réussite sur 5 min** : `avg_over_time(probe_success[5m]) < 0.8` (au moins 5 échecs sur 20 sondes, consécutifs ou non), `for: 30s` contre une fenêtre presque vide après un redémarrage de Prometheus. Même règle pour `ServeurMailIndisponible` (IMAP et SMTP). | `alert.rules.yml` |
| Faux positif `ForceBruteConnexion` : pendant une panne IMAP, chaque connexion échoue (401), quel que soit le mot de passe | **Inhibition dans Alertmanager**. Source : `ImapEnEchecRecent`, une alerte technique (`severity: info`, routée vers le récepteur vide `aucun`), active tant qu'une sonde IMAP a échoué dans les **7** dernières minutes (`min_over_time(probe_success{job="blackbox-imap"}[7m]) == 0`). Route dédiée à `ForceBruteConnexion` avec `group_wait: 45s` : l'inhibition n'est vérifiée qu'à l'envoi, et la sonde IMAP passe toutes les 15 s. | `alert.rules.yml`, `alertmanager.yml` |
| Bonus : tas Java de GreenMail non mesuré (hypothèse du § 4.10.10.4) | Image `mailserver/Dockerfile` : GreenMail 2.1.16 + agent **JMX exporter 1.7.0** (téléchargé depuis la publication GitHub, empreinte SHA-256 vérifiée par `ADD --checksum`). Agent lancé par `-javaagent`, port interne 9404, job `greenmail-jvm`. MBeans applicatifs exclus : seules les métriques `jvm_*` sont exportées. Panneaux « tas Java » et « ramasse-miettes » (tableaux k6 et Infrastructure), colonnes dans `test_charge.py`. | `mailserver/`, `docker-compose.app.yml`, `prometheus.yml` |

**Tests** (`promtool test rules`, tous verts) :
- sondes qui oscillent (une sur deux) : les trois alertes de sonde partent ;
- un échec isolé sur 20 sondes : rien ;
- 99 % de 503 au point d'entrée alors que le service ne voit que des 200 : `TauxErreurs5xxEleve` ;
- Roundcube retiré une fois sur deux : `TraefikAucunServeurSain` ;
- `ImapEnEchecRecent` active pendant 7 min après un échec, puis résolue ;
- les tests existants ont été mis à jour (nouveaux résumés en pourcentage).

promtool ne teste pas Alertmanager. Pour l'inhibition, **`scripts/verifier_inhibition.py`** envoie deux alertes synthétiques à l'API d'Alertmanager et vérifie que `ForceBruteConnexion` est `suppressed`, inhibée par `ImapEnEchecRecent` (résultat : OK). `amtool check-config` et `amtool config routes test` valident la configuration et le routage.

##### 4.10.11.2 Preuve sur une vraie panne : profil `stresscourt`

Nouveau profil k6 : paliers de 2 min à 40, 80 et 100 VU, puis **130 VU pendant 5 min**, pour laisser aux alertes à fenêtre de 5 min le temps de partir. Boîte allégée à chaque palier. Les états d'Alertmanager ont été relevés toutes les 10 s pendant le test et jusqu'au retour au calme.

**Premier essai (`stresscourt-20261206-232847`) : inhibition incomplète.** `ForceBruteConnexion` est restée inhibée pendant toute la panne (capture 52), mais l'alerte est partie **à la fin de l'incident**, à 00:46:19. La source (fenêtre de 5 min, comme le comptage) s'est résolue **20 s trop tôt** : le comptage des connexions échouées arrive en retard par la règle Loki (évaluée toutes les 30 s), l'ingestion et l'écriture dans Prometheus, et la sonde IMAP ne passe que toutes les 15 s. Fenêtre de la source portée à **7 min**, avec un test, puis même stress relancé.

**Second essai (`stresscourt-20261206-234808`)**, chronologie d'Alertmanager :

| Heure | Alerte | État dans Alertmanager |
|---|---|---|
| 00:54:13 | (début du palier de 130 VU) | |
| 00:56:19 | `TauxErreurs5xxEleve` | **active → e-mail** (avant les sondes) |
| 00:57:19 | `TraefikAucunServeurSain` | **active → e-mail** |
| 00:57:29 | `ImapEnEchecRecent` | active, récepteur `aucun` (jamais envoyée) |
| 00:58:29 | `WebmailIndisponible`, `WebmailPageErreur` | **actives → e-mails** ; elles inhibent `TauxErreurs5xxEleve` et `LatenceP95Elevee` (règle de la phase 5) |
| 00:58:39 | `ForceBruteConnexion` | **suppressed** (inhibée par `ImapEnEchecRecent`) |
| 00:58:49 / 00:58:59 | `ServeurMailIndisponible` (SMTP / IMAP) | **actives → e-mails** |
| 01:00:38 | (redémarrage de GreenMail) | |
| 01:05:39 | `ForceBruteConnexion` | **résolue, sans avoir jamais été active** |
| 01:06:20 | `ImapEnEchecRecent` | résolue (41 s de marge) |

| | Stress du § 4.10.10 (règles d'avant) | `stresscourt` (règles corrigées) |
|---|---|---|
| `TauxErreurs5xxEleve` | ❌ muette (99 % d'échecs) | ✅ 2 min après le début du palier de 130 VU |
| `TraefikAucunServeurSain` | (n'existait pas) | ✅ |
| `WebmailIndisponible`, `WebmailPageErreur` | ❌ muettes (sondes instables) | ✅ toutes les deux |
| `ServeurMailIndisponible` | ✅ | ✅ (IMAP et SMTP) |
| `ForceBruteConnexion` notifiée | ❌ oui (faux positif) | ✅ **non** : inhibée, puis résolue (aucun e-mail) |

La panne elle-même est reproductible : GreenMail cède à 130 VU dans les deux essais, et l'objectif de latence est manqué dès 100 VU (p95 de 1 955 et 2 116 ms).

##### 4.10.11.3 Le tas Java de GreenMail enfin mesuré

| Palier (`stresscourt`, 2 essais) | 40 VU | 80 VU | 100 VU | 130 VU |
|---|---:|---:|---:|---:|
| Tas utilisé max (sur 640 Mio) | 317 / 368 Mio | 408 / 414 Mio | 529 / 587 Mio | **639 / 639 Mio** |
| Temps en ramasse-miettes (max) | 0 % | 1 % | 2 % | **98 / 96 %** |
| CPU GreenMail | 13 / 12 % | 57 / 52 % | 130 / 104 % | 704 / 680 % |
| `OutOfMemoryError` (test entier) | | | | 91 / 33 |

L'hypothèse du § 4.10.10.4 est désormais **mesurée** : le tas grossit avec la **concurrence**, alors que la boîte est allégée à chaque palier (au plus ~1 300 e-mails). Il passe de 317 à 587 Mio entre 40 et 100 VU, puis sature à 130 VU. G1 passe alors 96 à 98 % du temps en collection de la vieille génération (« G1 Old Generation », capture 54), avant l'`OutOfMemoryError`. Pendant cette tempête de ramasse-miettes, l'agent JMX lui-même ne répond plus : la courbe s'interrompt de 00:57 à 00:59 (capture 54). L'absence de données est alors un symptôme, et la sonde IMAP prend le relais.

##### 4.10.11.4 Limites qui demeurent

- **Inhibition** : une vraie force brute pendant une panne IMAP serait masquée. La série `roundcube:connexions_echouees_5m:par_ip` reste visible dans Grafana et Prometheus. La fenêtre de 7 min a été réglée sur une mesure (41 s de marge au second essai) : à réviser si le retard de Loki augmente.
- **Résolution plus lente** : une alerte fondée sur une proportion se résout quand la proportion repasse au-dessus de 80 %. `WebmailIndisponible` s'est résolue 1 min 40 après le redémarrage, `ServeurMailIndisponible` 2 min 40 après.
- **Effet de traîne** : à la résolution de `WebmailIndisponible` (01:02:19), `TauxErreurs5xxEleve` n'est plus inhibée, alors que son taux sur 5 min dépasse encore le seuil. Elle redevient active 50 s. Déjà notifiée, elle n'a pas renvoyé d'e-mail.
- **Canal d'alerte = serveur surveillé** : Alertmanager a tenté ~17 envois entre 00:53 et 00:59, dont ~5 ont échoué (SMTP de GreenMail tombé). Les e-mails acceptés avant la chute ont été effacés par le redémarrage (GreenMail garde tout en mémoire). La boîte ne montre donc que les résolutions (capture 55). Un second canal (webhook) reste la vraie correction.

##### 4.10.11.5 Captures

![Alertes pendant l'effondrement](captures/51-prometheus-alertes-effondrement.png)
*Capture 51 — Prometheus pendant l'effondrement (premier essai, 00:41) : `TauxErreurs5xxEleve` (97 %, calculée au point d'entrée), `TraefikAucunServeurSain` (67 %), sondes en proportion, `ImapEnEchecRecent`, et `ForceBruteConnexion` « firing » côté Prometheus (49 échecs).*

![ForceBruteConnexion inhibée](captures/52-alertmanager-force-brute-inhibee.png)
*Capture 52 — Alertmanager au même moment, alertes inhibées affichées : `ForceBruteConnexion` (172.30.0.18, l'adresse de k6) est « Inhibited ». `ImapEnEchecRecent` est routée vers `aucun`. `TauxErreurs5xxEleve` et `LatenceP95Elevee` sont inhibées par `WebmailIndisponible` (règle de la phase 5).*

![Tableau Application pendant stresscourt](captures/53-dashboard-application-stresscourt.png)
*Capture 53 — Tableau Application sur le second essai : jusqu'à 3 000 réponses 5xx/s au point d'entrée (invisibles auparavant dans ce panneau), courbe « Roundcube retiré par Traefik » ; disponibilité de la période : 91,18 %. Les tuiles du haut affichent la dernière valeur, prise après le test.*

![JVM de GreenMail](captures/54-k6-jvm-greenmail.png)
*Capture 54 — Rangée « Effet sur la plateforme » : tas Java de GreenMail jusqu'à 639 Mio sur 640, puis 95 % du temps en « G1 Old Generation » ; interruption des métriques JVM pendant la tempête de ramasse-miettes.*

![Boîte alertes@ après stresscourt](captures/55-mails-alertes-stresscourt.png)
*Capture 55 — Boîte `alertes@` après le redémarrage de GreenMail : résolutions de `TraefikAucunServeurSain`, `WebmailPageErreur`, `WebmailIndisponible`, `TauxErreurs5xxEleve` et `ServeurMailIndisponible`, et **aucune** alerte de force brute. Les e-mails d'alerte envoyés avant la chute de GreenMail ont été perdus au redémarrage (voir § 4.10.11.4).*

##### 4.10.11.6 Difficultés

| Problème | Correction |
|---|---|
| Inhibition par une source de même fenêtre (5 min) : la force brute est partie 20 s avant la fin de la source | Fenêtre de 7 min, puis nouvel essai : 41 s de marge mesurée |
| Agent JMX illisible pour l'utilisateur `greenmail` : `ADD --chmod=644` s'applique aussi au dossier qu'il crée | Mode 755 |
| Tableau Application : le panneau « classes de statut » mesurait encore au niveau du service (503 absents) | Point d'entrée, capture 53 reprise |
| Check « Trivy » (code scanning) rouge sur la PR : `mailserver/Dockerfile` sans `USER` (DS-0002, high) ni `HEALTHCHECK` (DS-0026) ; l'image de base tourne pourtant sous `greenmail` | `USER 999:999` et `HEALTHCHECK` explicites ; `trivy config` : 0 problème |
| La capture en direct d'Alertmanager attendait `ForceBruteConnexion`, qui n'arrive qu'en fin de palier (comptage Loki en retard) | Capture déclenchée à l'apparition de l'alerte dans Alertmanager |

### 4.11 Phase 10 bis — Conformité au cahier des charges

**Objectif.** Relire le cahier des charges phrase par phrase et combler les écarts :

- un **déploiement** continu, et non plus seulement un environnement éphémère dans le runner ;
- des **tests automatisés** de la plateforme elle-même ;
- une mesure de l'**expérience utilisateur** ;
- une **détection d'anomalies** qui ne repose pas uniquement sur des seuils fixes ;
- une **gestion des incidents** au-delà de l'e-mail ;
- une **matrice de conformité** ([conformite.md](conformite.md)).

Sept points, un commit intermédiaire chacun. Les points 1 et 2 ont été fusionnés par la PR #11, les points 3 à 7 par la PR #19.

#### 4.11.1 Livraison continue : image signée, agent en mode pull, retour arrière automatique

```text
security.yml (main) ─► deploy-dast.yml ─► publication.yml ─► ghcr.io :SHA + :main (cosign)
                                                                    │ toutes les 60 s
                    PC : agent de déploiement ◄──────────────────────┘
                         cosign verify → compose up roundcube → 6 sondes → OK | retour arrière
                         → annotation Grafana, métriques, .env (ROUNDCUBE_IMAGE)
```

- **Une seule image, analysée puis promue.** L'image publiée est l'archive que Trivy a analysée (artefact `image-webmail`). `publication.yml` ne reconstruit rien. Il vérifie que la DAST et l'exécution Sécurité portent sur le même commit de `main`, pousse `:<SHA>` et `:main`, puis signe l'empreinte avec cosign sans clé : le certificat est émis pour l'identité OIDC du workflow de `main`.
- **Agent en mode pull** (`deploiement/agent.py`). Le dépôt est public : un runner auto-hébergé exécuterait le code des PR de n'importe qui sur le poste. L'agent ne reçoit rien et n'ouvre aucun port. Il lit l'empreinte de `:main`, refuse toute image sans signature valide, puis déploie Roundcube seul (`compose up --no-deps --wait`). Il juge la santé avec les sondes de la supervision : 5 sur 6, dont la dernière. Si elles échouent, il revient à la version précédente et met la version refusée sur liste noire. Chaque déploiement devient une annotation dans Grafana.
- **Docker via un proxy** sur un réseau interne (création et démarrage autorisés, `exec` et `build` interdits). C'est un risque accepté, documenté dans `docker-compose.deploiement.yml` et dans [conformite.md](conformite.md).

**Résultats** (7 décembre, après la fusion de la PR #11) :

| Heure (UTC) | Événement |
|---|---|
| 09:26:56 → 09:33:26 | Sécurité (push sur `main`, `6a6008c`) ✔ en 2 min, puis « Déploiement et DAST » (`workflow_run`) ✔ en 4 min 27 s |
| 09:33:30 → 09:34:49 | « Publication de l'image » #1, déclenchée automatiquement : image `sha256:811aae32…` poussée et signée (capture 56) |
| 09:34:47 | Agent : nouvelle empreinte sur `:main` ; 09:34:50 : signature valide (identité `publication.yml@refs/heads/main`) |
| 09:34:53 → 09:36:11 | Déploiement de `6a6008c` : sondes **6/6**, `.env` mis à jour ; annotation « succes » |
| 09:36:32 → 09:37:48 | `gh workflow run publication.yml -f variante=demo-cassee` : image dérivée **signée**, mais dont la base de données est injoignable |
| 09:38:16 → 09:39:52 | Déploiement de la version cassée : sondes **0/6** → **RETOUR ARRIÈRE** automatique |
| 09:41:13 | Version précédente de nouveau en service, sondes 6/6 ; annotation « retour-arriere » ; alerte `DeploiementAnnule` |

**Du push sur `main` à la production : 9 min 15 s** (09:26:56 → 09:36:11), dont 6 min 30 s d'analyses et de DAST. La signature ne suffit pas : la version cassée était correctement signée, et ce sont les sondes qui l'ont refusée. La version saine a été déployée en **1 min 24 s** après sa détection. La version cassée a été retirée **3 min** après sa détection. Pendant ce temps, `WebmailPageErreur` est partie (issue #12, § 4.11.5).

#### 4.11.2 Synchronisation DefectDojo automatique

`scripts/sync_defectdojo.py --boucle 300` tourne dans un conteneur (`defectdojo-sync`). Il interroge l'API GitHub toutes les 5 min et importe chaque nouvelle exécution terminée sur `main`. Le CLI `gh` n'est plus nécessaire. Le téléchargement se limite aux artefacts de rapports, et chaque archive est contrôlée (chemins sortant du dossier refusés).

Premier cycle : import des exécutions 47722023223 (Sécurité) et 47722238508 (DAST). Le tableau Sécurité affiche la tuile « Synchronisation automatique » ; l'alerte `SynchronisationDefectDojoEnRetard` se déclenche après 30 min sans vérification.

#### 4.11.3 Expérience utilisateur : parcours synthétique, Apdex, SLO 99 %

Un parcours k6 tourne **chaque minute** avec un compte dédié (`synthetique@`) :

1. connexion ;
2. boîte de réception ;
3. ouverture de l'e-mail le plus récent ;
4. envoi d'un e-mail à soi-même, ouvert au parcours suivant.

Pour chaque étape, il mesure la durée, la réussite et une catégorie Apdex :

| Catégorie | Condition (T = 0,5 s) |
|---|---|
| satisfait | ≤ T |
| toléré | ≤ 4 T |
| frustré | > 4 T, ou échec |

Une étape jamais atteinte compte comme un échec. Ainsi l'Apdex ne remonte pas quand tout casse.

Le **SLI** est la part de parcours complets réussis. Le **SLO** est de 99 % sur 30 jours, soit un budget d'erreur d'environ 432 parcours. Deux alertes multi-fenêtres suivent ce budget :

| Alerte | Consommation | Fenêtres |
|---|---|---|
| Critical | 14,4 × | 1 h **et** 5 min |
| Warning | 6 × | 6 h **et** 30 min |

Au repos, les étapes durent 0,3 à 0,45 s.

**Défaut trouvé par la démonstration** (Apdex vide sur la capture 60 de premier jet, et alerte de budget qui basculait) :

- **Cause.** La sortie remote write de k6 n'envoie que les séries qui ont reçu un échantillon. Les séries « tolere » ou « echec », initialisées à 0 au démarrage, devenaient périmées (stale) au bout de 5 min. Une catégorie absente vidait alors le calcul de l'Apdex. Un nouvel échec faisait renaître la série à N+1 : `increase()` ne le voyait pas, et l'alerte de budget se résolvait puis repartait (issues #13 et #17).
- **Correctif.** Chaque série reçoit +0 à **chaque** parcours. Les règles comptent 0 pour une catégorie absente. Un test promtool de non-régression a été ajouté ; il échoue sur les anciennes règles.

#### 4.11.4 Détection d'anomalies (référence dynamique)

Les seuils fixes de la phase 5 restent. S'y ajoutent (`anomalies.rules.yml`, 9 alertes étiquetées `detection: dynamique | prevision`) :

- **Écart à la normale.** Score z du trafic, de la latence p95 et des connexions échouées. La référence est la moyenne et l'écart-type de l'heure qui précède, **décalée de 15 min** : sans ce décalage, une anomalie de plus de quelques minutes entre dans sa propre référence et le score z retombe (constaté dans les tests). Un plancher d'écart-type évite un z infini sur un trafic parfaitement constant.
- **Même heure.** Comparaison avec la même heure J-1, et S-1 quand l'historique existe.
- **Prévision** avec `predict_linear` :

  | Ressource | Tendance | Horizon |
  |---|---|---|
  | disque | 6 h | 24 h |
  | mémoire des conteneurs | 1 h | 2 h |
  | mémoire de l'hôte | 1 h | 2 h |
  | tas Java de GreenMail | 30 min | 1 h |

  Chaque prévision ne déclenche qu'au-delà d'un taux d'occupation réel, pour ignorer la montée normale au démarrage.

Tests promtool couvrant :

- un pic (z = 40) ;
- du bruit qui ne déclenche rien ;
- un trafic triplé par rapport à J-1 ;
- une force brute distribuée sur 30 adresses, invisible au seuil par adresse ;
- un disque qui se remplit ou qui reste stable ;
- une fuite mémoire ;
- un tas Java qui se remplit.

#### 4.11.5 Gestion des incidents : runbooks, issues GitHub automatiques

- **30 runbooks** (`docs/runbooks/`), un par alerte, avec la même structure : signification, impact, diagnostic (commandes et requêtes), remédiation, après l'incident. Chaque e-mail porte un bouton **« Procédure (runbook) »** (capture 63).
- **Webhook `incidents-github`.** Alertmanager envoie les alertes critical à un petit service (Python standard, sans port publié, jeton dans `.env` uniquement) :
  - il ouvre une issue avec les étiquettes `incident`, `critical` et le domaine, le résumé, le lien vers le runbook et vers la règle ;
  - à la résolution, il la commente (durée) puis la ferme.
  L'empreinte de l'alerte est écrite dans l'issue : pas de doublon quand Alertmanager renvoie l'alerte, et aucun état à conserver.

**Démonstration : Roundcube arrêté à 09:41:32, relancé à 09:44:12** (chronologie du webhook) :

| Issue | Alerte | Ouverte | Fermée |
|---|---|---|---|
| #12 | `WebmailPageErreur` (pendant la version cassée du § 4.11.1) | 09:40:47 | 09:48:46 |
| #13 | `BudgetErreurConsommationRapide` | 09:43:18 | 09:44:19 |
| #14 | `TraefikAucunServeurSain` | 09:43:21 | 09:47:20 |
| #15 | `ConteneurArrete` | 09:43:46 | 09:44:45 |
| #16 | `WebmailIndisponible` | 09:44:01 | 09:49:00 (5 min 15 s, capture 64) |
| #17 | `BudgetErreurConsommationRapide` (série périmée, voir le § 4.11.3) | 09:48:19 | 09:49:18 |
| #18 | `TauxErreurs5xxEleve` (inhibition levée, effet de traîne, § 4.10.11.4) | 09:49:06 | 09:50:05 |

Toutes les issues se sont fermées sans intervention. Les e-mails sont partis en parallèle : l'issue est un second canal, qui ne dépend pas du serveur mail surveillé.

#### 4.11.6 Job « Tests » obligatoire

Nouveau job de `security.yml`, check obligatoire de `main` comme la security gate (2 min 19 s) :

| Contrôle | Contenu |
|---|---|
| pytest (47 tests) | Gate (sévérités, seuils, secret, rapport manquant) ; agent (décision de santé, cycle simulé : succès, retour arrière, signature refusée) ; webhook (ouverture, doublon, fermeture) ; synchronisation (archive piégée refusée) ; cohérence : chaque alerte a son runbook et les annotations de l'e-mail, les JSON des tableaux sont identiques au générateur, les images sont épinglées |
| promtool | `check rules` + `test rules` des 3 fichiers |
| amtool | Configuration + routage (critical → issue + e-mail, info → aucun) |
| Semgrep | `--test` des règles maison |
| Test fonctionnel (3 tests) | Pile démarrée dans le runner ; en-têtes de sécurité, mot de passe refusé, connexion, **envoi, réception vérifiée par IMAP**, lecture, déconnexion |

Les tests ont aussitôt trouvé un défaut dans l'agent : les chemins par défaut étaient figés à l'import, ce qui empêchait de les rediriger. Le premier passage en CI a fait remonter une alerte Semgrep (`use-defused-xml-parse`) dans le script de résumé JUnit. Corrigée, sans exception.

#### 4.11.7 Matrice de conformité

[conformite.md](conformite.md) associe chacune des 40 exigences à ses preuves et à ses captures : 7 objectifs, 3 blocs, 12 besoins, 10 étapes du scénario et 8 livrables. **Restent non couverts ou partiels :**

- le scénario de bout en bout avec une faille dans le **code** PHP détectée par SAST (phase 11) ;
- la présentation (livrable 8) ;
- la relecture finale de la documentation (phase 12) ;
- la capture 21 (bloc de fusion d'une PR bloquée, prévue en phase 11) ;
- un SLO encore jeune.

Les quatre premiers points ont été traités en phases 11 (§ 4.12) et 12 (§ 4.13), hors support de diapositives ; le SLO mûrit avec le temps (§ 7.2).

#### 4.11.8 Captures

![Publication de l'image](captures/56-github-publication.png)
*Capture 56 — « Publication de l'image » #1, déclenchée par `workflow_run` après la DAST sur `main` (commit `6a6008c`) : un job, 1 min 19 s.*

![Paquet ghcr.io](captures/57-ghcr-paquet.png)
*Capture 57 — Paquet public `webmail-roundcube` sur ghcr.io : étiquette `6a6008c…` (image saine), `6a6008c…-demo-cassee` + `main` (la démonstration de retour arrière a déplacé `main` ; l'agent garde cette empreinte en liste noire), et les signatures cosign (`sha256-….sig`).*

![Rangée Livraison continue](captures/58-dashboard-application-livraison.png)
*Capture 58 — Tableau Application, rangée « Livraison continue » : commit en service (`6a6008c…`), 1 déploiement réussi et 1 retour arrière sur la période, dernière lecture du registre il y a 1 min.*

![Annotations de déploiement](captures/59-dashboard-application-disponibilite-annotations.png)
*Capture 59 — Sondes du tableau Application avec les annotations de déploiement (violet) : déploiement réussi à 10:35 (heure locale), version cassée de 10:38 à 10:41 (la sonde de contenu passe au rouge, puis le retour arrière), et la panne provoquée (Roundcube arrêté) de 10:41 à 10:44.*

![Expérience utilisateur](captures/60-dashboard-experience-utilisateur.png)
*Capture 60 — Tableau « Expérience utilisateur » : la panne fait chuter l'Apdex sur 1 h à 0,79 et consomme le budget (jusqu'à 74× sur 5 min). Le SLI « 30 jours » (84 %) et le budget négatif ne couvrent encore que quelques heures, pannes de démonstration comprises (voir conformite.md).*

![Anomalies](captures/61-dashboard-application-anomalies.png)
*Capture 61 — Référence dynamique : trafic face à « normale ± 3σ » (bande qui se construit avec l'historique, la pile venant de redémarrer) et scores z ; le pic de latence de la panne atteint z = 157.*

![Prévision de saturation](captures/62-dashboard-infrastructure-prevision.png)
*Capture 62 — Projections `predict_linear` : espace disque à 24 h (stable, ~920 Gio libres), mémoire des conteneurs à 2 h rapportée à la limite. Seuls les conteneurs démarrés depuis plus d'une heure sont projetés : juste après le redémarrage de la pile (10:28), la tendance contient la montée de démarrage (pointe à gauche). GreenMail (mailserver) est projeté vers 96 % de sa limite : son tas Java est réservé d'emblée (`-Xms640m`).*

![E-mail avec runbook](captures/63-mail-alerte-runbook.png)
*Capture 63 — E-mail `[ALERTE CRITICAL] Webmail indisponible` dans la boîte `alertes@`, avec le bouton « Procédure (runbook) » à côté du lien vers Grafana.*

![Issue d'incident](captures/64-github-issue-incident.png)
*Capture 64 — Issue #16 ouverte par Alertmanager : description, runbook, tableau de bord, règle, étiquettes ; commentaire de résolution (5 min 15 s) et fermeture automatique.*

![Issues d'incident](captures/65-github-issues-incidents.png)
*Capture 65 — Les 7 issues `incident` de la démonstration, toutes fermées automatiquement.*

![Job Tests](captures/66-github-job-tests.png)
*Capture 66 — Exécution de `security.yml` sur la PR #19 avec le job « Tests » vert, à côté des analyses et de la security gate.*

![Protection de main](captures/67-github-protection-main.png)
*Capture 67 — Protection de `main` : checks obligatoires « Security gate (politique de blocage) » et « Tests » (reconstitution à partir de l'API : page réservée au propriétaire).*

#### 4.11.9 Difficultés

| Problème | Correction |
|---|---|
| `workflow file issue` sur `main` : les `\n` d'un `printf` et des continuations de ligne avaient été transformés en vrais retours à la ligne en écrivant le YAML | Fichiers réécrits, validés par `actionlint` (commit 52aae5c) |
| Apdex vide et alerte de budget qui bascule : séries k6 périmées entre deux échantillons | +0 à chaque parcours, règles robustes, test de non-régression |
| Score z qui ne dépassait jamais 3 : l'anomalie entrait dans sa propre référence | Référence `[1h] offset 15m` |
| Tests promtool : séries espacées de 5 min « disparaissant » entre deux échantillons (fenêtre de recherche de 5 min ouverte à gauche) | Séries à 1 min |
| Valeurs d'alertes non déterministes en test : deux groupes de règles sont évalués en parallèle | Enregistrements et alertes qui les lisent dans le même groupe |
| Projection mémoire illisible (pics à 6 000 %, Roundcube à 931 % une heure après son redémarrage) | Tableau : axe borné à 200 % et projection réservée aux conteneurs démarrés depuis plus d'une heure ; alertes conditionnées à un usage réel (> 60 % de la limite) |
| Check « Semgrep OSS » rouge sur la PR #19 (`use-defused-xml-parse`) | Résumé JUnit lu sans analyseur XML |

### 4.12 Phase 11 — Scénario de démonstration de bout en bout

**Objectif.** Combler le seul trou de la matrice de conformité : l'étape 1 du scénario de
validation (une vulnérabilité dans le **code** du webmail, détectée par SAST) et le parcours
complet en une seule séquence. Il fallait aussi préparer une démonstration de soutenance tenant
en 15 minutes, rejouable, avec plan B. Le scénario détaillé est dans
[scenarios-demo.md](scenarios-demo.md).

#### 4.12.1 Check DAST obligatoire

Jusqu'ici, la protection de `main` exigeait « Security gate (politique de blocage) » et
« Tests ». La gate DAST tournait sur chaque PR sans être exigée : une alerte ZAP High
n'aurait pas bloqué la fusion. « Security gate DAST (ZAP) » a été ajoutée aux checks
obligatoires (API `branches/main/protection/required_status_checks/contexts`). La gate DAST
s'exécute sur l'événement `pull_request`, donc sur le commit de la PR : l'exiger ne bloque pas
les PR qui ne touchent pas à l'application.

#### 4.12.2 Plugin vulnérable `annuaire_demo`

Un vrai plugin Roundcube (`rcube_plugin`, action AJAX `plugin.annuaire_demo-rechercher`) qui
cherche dans le carnet d'adresses de l'utilisateur connecté. La version vulnérable
(`demo/phase11/annuaire_demo.vulnerable.php.modele`, marquée `DEMO VULNERABLE`) contient deux
failles :

- **injection SQL** : `"... AND name LIKE '%" . $terme . "%'"` ;
- **clé d'API en dur** : `const ANNUAIRE_API_KEY = '…'`, valeur factice aléatoire à chaque
  démonstration, jamais écrite dans `main`.

L'exploitation a été vérifiée dans un conteneur de test construit depuis la branche. Avec
`_q=%' OR 1=1 --`, le compte `test@` a lu un contact privé du compte `alertes@` (contact de
test supprimé ensuite). La version corrigée utilise `limitquery` avec `?` et lit la clé dans
l'environnement ; elle a été testée de la même façon.

**Difficulté.** La première version copiait le plugin dans `/var/www/html/plugins`. Le dossier,
créé par root à la construction, empêchait le script de démarrage de l'image (exécuté en
www-data) de recopier Roundcube dans `/var/www/html`. Résultat : erreur 500, plugins `archive`
et `zipdownload` introuvables. Le plugin est maintenant copié dans `/usr/src/roundcubemail/plugins`,
l'arbre que le script recopie. Ce piège aurait été attrapé par les sondes de l'agent (retour
arrière), mais il a été trouvé avant.

**Pourquoi la correction passe par une nouvelle branche.** Gitleaks analyse l'historique de
toutes les branches (`fetch-depth: 0`). Un commit correctif sur `demo-vulnerabilite` laisserait
la clé dans l'historique, et la pipeline resterait rouge (comme celle de toute autre PR tant que
la branche existe). La correction suit donc la procédure d'un vrai secret publié : révocation,
fermeture de la PR, suppression de la branche, puis correction sur une branche propre
(`demo-correction`).

#### 4.12.3 Sévérités alignées entre la gate et DefectDojo

À la première préparation, DefectDojo a importé les deux résultats en **High**, alors que la
gate les comptait **Critical**. L'analyseur Semgrep de DefectDojo convertit « ERROR » en High,
celui de Gitleaks met tout secret en High. L'alerte `VulnerabiliteCritique` ne serait pas partie,
et la plateforme aurait affiché deux sévérités différentes pour la même faille.
`sync_defectdojo.py` aligne maintenant DefectDojo sur `policy.yml` :

- Semgrep : la sévérité suit le score CVSS `security-severity`, avec le même barème que la gate.
  Le rapport envoyé est réécrit, et les résultats déjà connus sont corrigés après le réimport,
  qui ne les met pas à jour.
- Gitleaks : Critical.

Le conteneur `defectdojo-sync` a été reconstruit (1.1.0).

#### 4.12.4 `scripts/demo_soutenance.py` et `scripts/remise_a_zero_demo.py`

Le guide déroule 15 étapes. Pour chacune, il exécute l'action, affiche ce qu'il faut montrer
(URL ouvertes), la phrase à dire au jury, puis attend Entrée, et chronomètre l'étape.

- **Mode rapide** : `--preparer` crée la PR vulnérable et attend la pipeline rouge 1 h avant
  (5 min 04 s mesurées), puis importe dans DefectDojo. Pendant la soutenance, la correction est
  poussée en direct. Les ~5 min de sa pipeline servent à montrer DefectDojo, l'alerte e-mail et
  le test de charge k6, lancé en arrière-plan.
- **Mode complet** : attend chaque pipeline dans l'ordre du scénario.

`remise_a_zero_demo.py` effectue les opérations suivantes :

- il ferme les PR et supprime les branches de démonstration ;
- il retire le plugin de `main` par une PR fusionnée quand ses trois checks sont verts ;
- il réimporte `main` dans DefectDojo et vide la boîte `alertes@` ;
- il vérifie que tout est UP et relève la RAM et le CPU de toutes les piles.

#### 4.12.5 Répétition chronométrée (7 décembre 2026)

Démonstration jouée en entier en mode rapide, avec `--simuler` (chaque étape dure au moins son
temps de parole prévu) : **15 min 01 s** (`docs/chrono-repetition-20261207.md`).

| Étape | Mesure |
|---|---|
| Préparation (push, PR #21, pipeline rouge, import) | 5 min 04 s ; « Sécurité » de la PR : 2 min 41 s |
| Détection | Semgrep `roundcube-sqli-entree-utilisateur` (CVSS 9.0, Critical) ligne 43 ; Gitleaks `generic-api-key` ligne 25 ; gate : 2 Critical → échec ; fusion `BLOCKED` |
| Correction → PR #22 verte | < 5 min (checks tous verts à l'arrivée à l'étape 11) |
| Fusion (`0f17aaf`) → chaîne de `main` | Sécurité 2 min 18 s → Déploiement et DAST 4 min 45 s → Publication 1 min 15 s |
| Agent de déploiement | Signature valide, déploiement, sondes 6/6, « santé OK » à 12:08 (18 min après la fusion, dont ~10 min de coupure DNS vers ghcr.io ; ~10 min sans elle) |
| k6 « charge » pendant la démonstration | 20 VU, p95 399 ms, p99 616 ms, 0 % d'erreurs, seuils respectés |
| Retour à la normale | `defectdojo-sync` importe la chaîne de `main` : 2 vulnérabilités clôturées, alerte résolue |
| Remise à zéro (`remise_a_zero_demo.py`) | PR #23 (retrait du plugin) : 3 checks verts en 4 min 34 s, fusionnée ; branches supprimées, DefectDojo à l'état de `main`, boîte `alertes@` vide, tout UP |
| Ressources (28 conteneurs) | VM Docker : 3,6 Gio sur 15,5 Gio (24 %), CPU max 61 % des 8 cœurs ; **hôte Windows à 86 % de RAM** |

**Incident réel pendant la répétition.** De 11:56 à 12:05, l'agent ne résolvait plus le nom de
ghcr.io (`Name or service not known`). Il a réessayé chaque minute sans intervention, puis a
déployé dès le retour du DNS. C'est le comportement voulu d'un agent en mode pull. Le scénario
prévoit ce cas dans le plan B.

#### 4.12.6 Captures

![Fusion bloquée](captures/21-github-pr-fusion-bloquee.png)
*Capture 21 — PR #21 (plugin vulnérable) vue par le propriétaire : « Merging is blocked », « Security gate (politique de blocage) » en échec et marquée *Required*, bouton de fusion désactivé.*

![Checks rouges](captures/68-github-pr-demo-checks.png)
*Capture 68 — Onglet Checks de la PR #21 : les analyses passent (elles produisent leurs rapports), la Security gate échoue ; code scanning : « Semgrep OSS » en échec.*

![Code scanning dans la PR](captures/69-github-pr-demo-code-scanning.png)
*Capture 69 — Conversation de la PR #21 : alertes de code scanning sur la ligne de l'injection SQL et sur celle de la clé ; commentaire de fermeture (clé révoquée, branche supprimée).*

![PR de correction](captures/70-github-pr-correction.png)
*Capture 70 — PR #22 (correction) : tous les checks verts, dont les trois obligatoires, puis fusionnée.*

![Chaîne de main](captures/71-github-chaine-main.png)
*Capture 71 — Actions filtrées sur `main` : « Merge pull request #22 » → Sécurité (2 min 18 s) → Déploiement et DAST (4 min 45 s) → Publication de l'image (1 min 15 s), enchaînés automatiquement.*

![DefectDojo](captures/72-defectdojo-demo-sqli-cle.png)
*Capture 72 — DefectDojo, constatations actives : l'injection SQL (Semgrep, CWE-89) et la clé d'API (Gitleaks, CWE-798) en tête, en **Critical** comme dans la gate.*

![Tableau Sécurité](captures/73-dashboard-securite-demo.png)
*Capture 73 — Tableau Sécurité pendant la démonstration : 2 vulnérabilités critiques (gitleaks, semgrep), alerte VulnerabiliteCritique en cours.*

![E-mail](captures/74-mail-vulnerabilite-demo.png)
*Capture 74 — Boîte `alertes@` : « [ALERTE CRITICAL] Nouvelle vulnérabilité critique », un bloc par outil (gitleaks, semgrep), avec runbook et lien vers Grafana.*

![k6](captures/75-dashboard-k6-demo.png)
*Capture 75 — Tableau « Tests de charge k6 » sur le test de la démonstration : 20 VU, ~18 requêtes/s, p95 sous 400 ms.*

![Infrastructure](captures/76-dashboard-infrastructure-demo.png)
*Capture 76 — Tableau Infrastructure pendant le même test : CPU et RAM par conteneur (Roundcube, PostgreSQL, GreenMail).*

![Application](captures/77-dashboard-application-demo.png)
*Capture 77 — Tableau Application pendant le même test : temps de réponse, disponibilité, aucune erreur.*

#### 4.12.7 Difficultés

| Problème | Correction |
|---|---|
| Plugin copié dans `/var/www/html/plugins` : erreur 500 (le script de démarrage ne recopie plus Roundcube) | Copie dans `/usr/src/roundcubemail/plugins` |
| Correction impossible par un simple commit : Gitleaks voit la clé dans l'historique de toutes les branches | Procédure de secret compromis : révocation, branche supprimée, correction sur une branche propre |
| DefectDojo en High, gate en Critical : pas d'alerte | Sévérités alignées sur `policy.yml` à l'import (`sync_defectdojo.py`, image 1.1.0) |
| Captures GitHub : `networkidle` jamais atteint sur les pages de checks | `load` + attente fixe |
| Coupure DNS de ~10 min vers ghcr.io depuis l'agent | Aucune : l'agent réessaie seul ; ajouté au plan B |

### 4.13 Phase 12 — Documentation finale

**Objectif.** Rendre le projet lisible par quelqu'un qui ne l'a pas construit : un rapport consolidé, un guide pour préparer la soutenance, un README qui suffit pour installer et démarrer, et des versions Word et PDF du rapport qui se lisent sans GitHub.

#### 4.13.1 Rapport consolidé

Ce rapport a été restructuré :

- page de titre, sommaire, introduction et problématique (§ 1), objectifs (§ 2) ;
- architecture (§ 3) : schéma complet, versions, justification de chaque outil **et des alternatives écartées**, réseaux et exposition ;
- une section par phase (§ 4), numérotée de façon continue. Les renvois internes (« section 8 », « 9.4 »…) ont été réécrits avec les nouveaux numéros ;
- résultats chiffrés (§ 5), conformité au cahier des charges (§ 6), limites et risques acceptés (§ 7), conclusion et perspectives (§ 8) ;
- un index des captures (annexe A).

#### 4.13.2 Guide de soutenance

[guide-soutenance.md](guide-soutenance.md) : chaque composant expliqué simplement (ce que c'est, pourquoi ce choix, son rôle dans le projet, le fichier qui le configure), un glossaire (SAST, DAST, SCA, CVE, CWE, SARIF, CI/CD, SLO, Apdex, p95, VU…) et 30 questions probables du jury avec des réponses courtes.

#### 4.13.3 README

Relu commande par commande, sans rien arrêter ni recréer (la démonstration est prête) : prérequis (Docker, Git, GitHub CLI, Python et ses dépendances), préparation du `.env`, ordre de démarrage des quatre piles (app → observabilité → sécurité → déploiement), interfaces, arrêt. Corrigé : URL réelle du dépôt, script `upload_defectdojo.py` cité mais inexistant (c'est `sync_defectdojo.py`), environnement Python non décrit, phrase obsolète sur les fichiers Compose « ajoutés au fil des phases », lien vers la section avant/après du rapport.

#### 4.13.4 Versions Word et PDF

`scripts/generer_rapport.py` produit `docs/rapport.docx` et `docs/rapport.pdf` à partir de ce fichier, qui reste la seule source :

1. **contrôles** avant toute génération : chaque image citée existe, chaque capture de `docs/captures/` est citée, la numérotation des captures est continue, les numéros de section se suivent, chaque lien interne (`#ancre`) pointe vers un titre existant, le sommaire est à jour ;
2. **schémas Mermaid** rendus en PNG par `minlag/mermaid-cli` 12.0.1 (image épinglée par empreinte, en conteneur : rien à installer), avec un cache ;
3. **Word** : pandoc 3.14, modèle de styles généré (tableaux bordés), images intégrées au fichier ;
4. **PDF** : pandoc vers HTML autonome (images incluses), puis impression A4 par Chromium (Playwright, déjà utilisé pour les captures), avec numéros de page. Pas besoin d'installer LaTeX.

Vérification : nombre d'images intégrées dans chaque fichier, puis ouverture du `.docx` dans Microsoft Word (export PDF par Word) et rendu de pages des deux fichiers pour contrôler à l'œil que les captures s'affichent (captures 78 et 79).

#### 4.13.5 Captures

![Page du rapport PDF](captures/78-rapport-pdf.png)
*Capture 78 — Une page de `docs/rapport.pdf` (rendu de la page par PyMuPDF) : captures intégrées, légendes et numéro de page.*

![Rapport Word ouvert dans Word](captures/79-rapport-docx-word.png)
*Capture 79 — La même partie de `docs/rapport.docx`, telle que Microsoft Word la met en page (le document est ouvert par Word, exporté en PDF par Word, puis la page est rendue en image) : les captures intégrées s'affichent.*

#### 4.13.6 Difficultés

| Problème | Correction |
|---|---|
| Les schémas Mermaid ne sont pas interprétés par pandoc | Rendu en PNG par `mermaid-cli` en conteneur avant la conversion |
| Les ancres GitHub (`#41-phase-1--initialisation`) et celles de pandoc diffèrent (pandoc retire le numéro en tête) | Lecture au format `gfm` : pandoc calcule alors les ancres comme GitHub, et les liens du sommaire fonctionnent dans les trois formats |
| Insérer des numéros de section a décalé les renvois internes de la phase 10 (« section 8 » désignait l'ancienne numérotation) | Renvois réécrits en « § 4.10.10 » ; le contrôle des ancres et de la numérotation est automatique |
| Le schéma complet (35 composants) devenait illisible une fois réduit à une page A4, vertical comme horizontal | Vue d'ensemble compacte en cinq blocs (§ 3.1), suivie du schéma complet sur sa propre page, à agrandir dans le PDF |
| Les deux premières sous-parties « Captures » et « Difficultés » de la phase 10 étaient placées entre les points 7 et 8 | Numérotées 4.10.8 et 4.10.9 et précisées « (première campagne) » |

### 4.14 Phase 13 — Console DevSecOps de soutenance

**Objectif.** La soutenance dure 5 minutes : une démonstration technique pilotée depuis une seule page, à côté du jury. La console DevSecOps (`scripts/console.py`) déroule le projet en 7 étapes. Chaque étape a un bouton d'action, son résultat en direct, ses chiffres clés et un encadré « Comment c'est construit » (outil et version, fichier de configuration avec lien GitHub, deux lignes d'explication). Règle de la phase : **n'ajouter que des fichiers**. Aucun fichier existant de la démonstration, de la pipeline ou des scripts n'est modifié, et la console appelle les outils existants. Guide d'utilisation : [console.md](console.md).

#### 4.14.1 Étape 0 : jeton GitHub pour l'exporter de sécurité (PR séparée)

L'exporter interrogeait l'API GitHub sans jeton : 60 requêtes par heure et par IP, partagées avec `gh`, les scripts et le navigateur de l'hôte. Quand ce quota s'épuisait, `SourceSecuriteInjoignable` (source `github`) se déclenchait, comme le 7 décembre à 14:31 UTC. L'exporter reçoit maintenant le `GITHUB_TOKEN` de `.env`, déjà limité à ce dépôt (variable facultative, image 1.1.0). Vérifié : le journal indique « API GitHub authentifiée », le quota passe à 5 000 requêtes par heure, `security_exporter_source_up{source="github"}` vaut 1 et la règle est `inactive`.

#### 4.14.2 Les 7 étapes

| Étape | Action | En direct | Préparé à l'avance |
|---|---|---|---|
| 1. Architecture | Sonder | 5 blocs, état de 9 services (API de santé ou cible Prometheus `up`), cibles Prometheus, statut des pipelines de `main` | — |
| 2. Analyses | Version vulnérable / corrigée | Gitleaks, Semgrep et Trivy fs en parallèle sur le plugin `annuaire_demo` (≈ 8 s), décision de la vraie gate, import DefectDojo, mise à jour de Prometheus et Grafana | — |
| 3. Pipeline | `gh workflow run security.yml` | État et durée des jobs, checks obligatoires signalés | PR vulnérable (rouge, fusion bloquée) et PR corrigée (verte, fusionnée) |
| 4. DAST | ZAP baseline local (≈ 1 min) | Alertes par risque, décision de la gate DAST, requêtes de l'attaque vues dans Loki | Rapport ZAP du dernier DAST de `main` (artefact GitHub) |
| 5. Déploiement | Actualiser | SHA en production, signature cosign, sondes 6/6, durée push → production, durée de chaque workflow | — |
| 6. Charge | k6 (30 s, 20 VU) | p95, erreurs, CPU de Roundcube et RAM de la VM toutes les 3 s, lien Grafana sur la période exacte | — |
| 7. Sécurité observée | Actualiser | Vulnérabilités actives (DefectDojo par l'exporter), alertes Alertmanager, dernier e-mail de `alertes@` (IMAP) | — |

Un résultat obtenu avant l'ouverture de la console porte la mention **« préparé à HH:MM »** (en jaune). Un résultat obtenu pendant la séance porte « en direct » (en vert). L'onglet **Préparation** lance `scripts/demo_soutenance.py --preparer`, récupère le dernier rapport ZAP, met la base Trivy en cache, puis affiche une checklist : services UP, PR préparées, scan ZAP de moins de 24 h, RAM libre sur l'hôte. Chaque analyse produit un **rapport HTML** téléchargeable (analyse du plugin, k6, ZAP).

**Analyse en direct (étape 2).** Les images sont lues dans `.github/workflows/security.yml` (version **et** empreinte sha256) : ce sont donc les mêmes qu'en CI. Gitleaks utilise l'image officielle de la même version que le binaire de la CI. Le plugin est écrit dans un dossier temporaire, avec une clé factice tirée au hasard, puis supprimé. La décision vient de `security_gate.evaluer()`, avec `security/policy.yml` et `security/exceptions.yml` tels quels. Le seul ajout est un profil `console`, en mémoire, limité aux trois outils lancés : sans lui, la gate refuserait l'absence des rapports Trivy image (principe « fail-closed »). Les résultats sont réimportés dans les tests Gitleaks, Semgrep et Trivy fs de la pipeline Sécurité, comme le fait `--preparer`. L'analyse de la version corrigée les clôture. Mesures : 8,0 s pour la version vulnérable (Gitleaks 1,2 s, Trivy 2,7 s, Semgrep 7,9 s), décision **BLOQUÉ** (2 CRITICAL : CWE-798 ligne 25, CWE-89 ligne 43). DefectDojo enregistre 1 nouveau résultat Gitleaks et 1 nouveau résultat Semgrep. Prometheus voit les 2 CRITICAL 60 s plus tard. `VulnerabiliteCritique` part, et l'e-mail arrive dans `alertes@`. La version corrigée donne **AUTORISÉ** en 7,4 s, clôture les 2 résultats, et Prometheus revient à 0 en 30 s.

#### 4.14.3 Sécurité de la console

La console pilote des outils puissants (Docker, `gh`, DefectDojo) : elle est protégée comme une interface d'administration.

| Mesure | Mise en œuvre | Vérification |
|---|---|---|
| Boucle locale uniquement | `app.run(host="127.0.0.1")`, constante non configurable ; tout en-tête `Host` autre que `127.0.0.1:port` ou `localhost:port` est refusé (DNS rebinding) | `Host: evil.example` → 403 |
| Liste blanche d'actions | 8 actions nommées (`ACTIONS`), sans paramètre ; chaque commande est une liste d'arguments fixe, `subprocess` sans shell | action inconnue → 404 ; test `test_commandes_sans_shell` |
| Jeton anti-CSRF | Jeton aléatoire de 256 bits par démarrage, exigé dans l'en-tête `X-Jeton-CSRF` de chaque POST (comparaison à temps constant) ; en-tête `Origin` contrôlé | POST sans jeton ou depuis une autre origine → 403 |
| Une exécution à la fois | Un verrou par type d'action | second clic → 409 |
| Aucun secret affiché | Gitleaks en `--redact` ; toutes les valeurs secrètes de `.env` (`*PASSWORD*`, `*TOKEN*`, `*KEY*`…), la clé factice de la démo et tout motif de jeton GitHub sont masqués dans les journaux, les résultats, les rapports JSON conservés et les rapports HTML | contrôle des rapports : clé absente |
| Navigateur verrouillé | CSP `default-src 'self'`, aucun script ni style en ligne, `frame-ancestors 'none'`, `nosniff`, `no-referrer` ; données insérées par `textContent`, jamais `innerHTML` ; rapports HTML échappés | l'injection d'un style par Playwright est refusée par la CSP (constaté) |
| Téléchargements bornés | Noms de rapport validés par une expression régulière, dossier fixe | `..%2F..%2F.env` → 404 |
| Analysée comme le reste | Semgrep (`p/php`, `p/owasp-top-ten`, `p/secrets`, règles maison) : **0 résultat** ; Gitleaks : **aucun secret** ; dépendances épinglées dans `console/requirements.txt` (Flask 3.1.3, Werkzeug 3.1.9), analysées par Trivy fs : **0 vulnérabilité** | même pipeline que le webmail |

Tests : `tests/test_console.py`, 12 tests (Host, CSRF, origine, liste blanche, verrou, noms de rapports, masquage, échappement HTML, décision de la gate, commandes sans shell). D'abord ignorés en CI (Flask absent de `tests/requirements.txt`), ils y tournent depuis la PR qui a épinglé `flask==3.1.3` dans ce fichier : un Flask manquant fait désormais échouer le job « Tests » au lieu d'ignorer les tests.

#### 4.14.4 Captures

![Console, étape 1](captures/80-console-architecture.png)
*Capture 80 — Étape 1 : les 5 blocs de l'architecture, 9/9 services UP, 24/24 cibles Prometheus, pipelines de `main` vertes.*

![Console, analyse bloquée](captures/81-console-analyse-bloquee.png)
*Capture 81 — Étape 2, version vulnérable : analyses en 8 s, décision BLOQUÉ de la vraie gate, 2 CRITICAL avec fichier, ligne et CWE, import DefectDojo et Prometheus confirmés.*

![Console, analyse autorisée](captures/82-console-analyse-autorisee.png)
*Capture 82 — Étape 2, version corrigée : AUTORISÉ, 0 CRITICAL ; les résultats de la version vulnérable sont clôturés dans DefectDojo.*

![Console, pipeline](captures/83-console-pipeline.png)
*Capture 83 — Étape 3 : PR #21 rouge (Security gate en échec, fusion bloquée) et PR #22 verte et fusionnée, avec la durée de chaque job ; checks obligatoires signalés.*

![Console, DAST](captures/84-console-dast.png)
*Capture 84 — Étape 4 : dernier DAST de `main` (préparé, avec son heure) et ZAP baseline lancé depuis la console (19 requêtes vues dans Loki), en-têtes de sécurité posés par Traefik, risque accepté `csp-roundcube`.*

![Console, déploiement](captures/85-console-deploiement.png)
*Capture 85 — Étape 5 : commit en production, signature cosign valide (identité du workflow de `main`), sondes 6/6, 11 min 15 s du push à la production.*

![Console, charge](captures/86-console-charge.png)
*Capture 86 — Étape 6 : k6 lancé depuis la console (20 VU, 30 s), p95 442 ms, 0 % d'erreurs, pics de CPU et de RAM, lien Grafana sur la période du test.*

![Console, sécurité observée](captures/87-console-securite-observee.png)
*Capture 87 — Étape 7, juste après l'analyse de la version vulnérable : 2 CRITICAL actives dans DefectDojo, alertes `VulnerabiliteCritique` en cours, e-mail « Nouvelle vulnérabilité critique » reçu.*

![Console, préparation](captures/88-console-preparation.png)
*Capture 88 — Onglet Préparation : la checklist, avant `--preparer`. Deux points sont rouges, et c'est attendu : la PR vulnérable n'est pas encore ouverte (la #21 date de la répétition), et l'hôte n'a que 2,9 Gio libres pendant la séance de développement (fermer les applications avant la soutenance).*

![Console, sécurité](captures/89-console-securite.png)
*Capture 89 — Onglet « Sécurité de la console » : les mesures qui protègent la console elle-même.*

#### 4.14.5 Difficultés

| Problème | Correction |
|---|---|
| Un engagement DefectDojo propre à la console créait un second test « Gitleaks » : l'exporter publiait alors deux séries identiques, et Prometheus en rejetait 21 (`different value but same timestamp`) | Réimport dans les tests de la pipeline Sécurité, comme `--preparer` ; l'engagement de la console a été supprimé |
| La gate refusait les rapports Trivy image manquants (fail-closed) | Profil `console` ajouté en mémoire (3 outils), mêmes seuils et mêmes exceptions |
| Trivy ne reconnaît que les fichiers nommés `requirements.txt` | Dépendances de la console dans `console/requirements.txt`, donc analysées en CI |
| Première analyse Trivy en 70 s (téléchargement de sa base) | Volume `console-trivy-cache`, rempli par la préparation : 2,7 s ensuite |
| Le profil k6 « charge » dure 5 min | `--vus 20 --duration 30s` passés à k6 : ils remplacent les scénarios du script, que cette phase ne modifie pas |

#### 4.14.6 Après la première répétition : run de la bonne PR, remise à zéro, bandeau

**Bug corrigé dans `scripts/demo_soutenance.py`.** Une préparation lancée le 7 décembre a ouvert la PR #29, mais elle a importé dans DefectDojo le run de l'ancienne PR #21. En cause, `execution()` cherchait le dernier run *terminé* portant le nom de branche `demo-vulnerabilite`. Juste après l'ouverture de la PR, sa pipeline tournait encore, donc le run trouvé était celui de la répétition précédente. Désormais, le SHA du commit de tête de chaque PR (`headRefOid`) est enregistré dans `reports/demo/etat.json`, et c'est lui qui désigne les runs : pipeline rouge de la PR vulnérable, puis DAST de la PR corrigée en mode rapide. Tests : `tests/test_demo_soutenance.py`, qui rejoue l'historique réel (run en cours de la nouvelle PR, run terminé de l'ancienne). Vérifié sur une préparation complète : PR #30, attente de **son** run 47891001786 (commit `c58b6b7`, 2 min 27 s), import de ce run, fusion `BLOCKED`, préparation en 5 min 15 s.

**Console.**

- Étape 3 : elle affiche la PR créée par la préparation (`etat.json`) et le run importé. La pastille est verte si ce run porte le SHA de tête de la PR, et rouge (« run d'une autre PR ») sinon.
- Bouton **« Remettre à zéro après répétition »** (onglet Préparation, avec confirmation). Il lance `scripts/remise_a_zero_demo.py`, qui retire aussi le plugin de `main` s'il y a été fusionné, puis archive les résultats de la console. Il partage son verrou avec « Préparer la soutenance » : les deux ne tournent jamais en même temps (HTTP 409). Le test a duré 3 min 16 s : PR #30 fermée, branche supprimée, 0 CRITICAL, aucune alerte.
- **Bandeau** sous l'en-tête, actualisé toutes les 10 s et à chaque fin d'action : « Prêt pour la démo » (checklist entièrement verte), « Préparation en cours », « Remise à zéro en cours », ou « Pas prêt » avec les points à faire.
- **Garde-fou :** « Déclencher la pipeline complète » est refusé tant que la branche `demo-vulnerabilite` existe sur GitHub. Le 7 décembre, un run de `main` lancé dans ces conditions a vu la clé factice (Gitleaks analyse toutes les branches), et sa gate a bloqué `main` jusqu'à un nouveau lancement.

![Console, PR préparée](captures/90-console-pr-preparee.png)
*Capture 90 — Étape 3 juste après la préparation : la PR #30 de cette préparation, fusion bloquée, run importé #47891001786 dont le commit `c58b6b7` est bien la tête de la PR ; bandeau « Prêt pour la démo ».*

![Console, prêt et remise à zéro](captures/91-console-pret-remise.png)
*Capture 91 — Onglet Préparation après `--preparer` : checklist entièrement verte, bandeau « Prêt pour la démo », bouton « Remettre à zéro après répétition ».*

## 5. Résultats chiffrés

### 5.1 Réduction des vulnérabilités

**Image du webmail** (Trivy, phase 6) : le premier scan a conduit à durcir `app/Dockerfile` (mises à jour de sécurité, suppression de la chaîne de compilation, puis passage sans root en phase 7).

| Image | Total | Critical | High | Corrigeables |
|---|---:|---:|---:|---:|
| `roundcube/roundcubemail:1.7.7-apache` + configuration | 3 010 | 4 | 285 | 39 (dont 6 High OpenSSL) |
| Image durcie du projet | **770 (−74 %)** | **1** | **92** | **0** |

- **0 vulnérabilité corrigeable** dans l'image : tout ce qui pouvait être corrigé l'a été. Les 93 Critical et High restantes n'ont pas de correctif publié. Elles sont couvertes par 8 exceptions datées, regroupées selon leur exposition réelle dans Roundcube (§ 4.7.3).
- **Dockerfile** : constat `DS-0002` (« image exécutée en root ») corrigé (1 High → 0), plutôt que couvert par une exception.
- **DefectDojo** (état de `main`) : 0 Critical et 0 High actives, 96 vulnérabilités couvertes par une exception (93 Trivy, 3 ZAP), les mêmes chiffres que la gate.

**Application en fonctionnement** (ZAP, phase 8) :

| | Avant corrections | Après corrections |
|---|---:|---:|
| High | 0 | 0 |
| Medium réels | 1 (CSP absente) | 0 pris en compte (3 faiblesses de la CSP imposées par Roundcube, acceptées jusqu'au 2027-06-02) |
| Low réels | 3 (SameSite, bannière Apache, horodatages) | 1 (faux positif : horodatages de cache) |
| Décision de la gate DAST | autorisée | autorisée |

### 5.2 Tests de charge : avant et après les corrections

Même profil `stress` (paliers de 2 min de 20 à 200 VU), même machine, même état de départ (§ 4.10.10.3).

| Indicateur | Avant | Après | Évolution |
|---|---:|---:|---|
| Point de rupture (premier palier hors objectifs) | 60 VU | **80 VU** | +33 % d'utilisateurs simultanés |
| Capacité utile (parcours complets par seconde) | 4,0 /s à 40 VU | **7,4 /s** à 80 VU | **+85 %** |
| Latence p95 à 60 VU | 12 266 ms | **412 ms** | ÷ 30 |
| Débit à 60 VU | 15,6 req/s | **54,1 req/s** | × 3,5 |
| E-mails envoyés (parcours complets) | 1 059 | **3 240** | × 3 |
| Échecs fonctionnels de 20 à 100 VU | 20 472 | **0** | |
| Refus PostgreSQL « too many clients » | 136 391 | **0** | |
| Processus Apache max | 153 | 86 | `MaxRequestWorkers` ≤ `max_connections` |

Trois corrections, toutes désignées par l'observabilité : `MaxRequestWorkers` 80 (au lieu de 150, au-dessus des 100 connexions PostgreSQL), JVM de GreenMail réglée (tas de 640 Mio, G1), boîte allégée à chaque palier. Le goulot restant est GreenMail, serveur de test qui garde tout en mémoire : son tas sature à 130 VU (639 Mio sur 640, 96 à 98 % du temps en ramasse-miettes), mesuré grâce à l'exporter JMX ajouté (§ 4.10.11.3).

En fonctionnement normal (k6 « charge », 20 VU, pendant la répétition de la démonstration) : p95 de 399 ms, p99 de 616 ms, 0 % d'erreurs.

### 5.3 Délais de détection et d'alerte

Mesurés sur de vrais incidents provoqués (horodatages de Prometheus, d'Alertmanager, du webhook et des e-mails reçus).

| Incident | Début | Alerte active | Notification reçue | Délai total |
|---|---|---|---|---:|
| Force brute : 15 mots de passe faux (phase 5) | 13:31:46 (dernier essai) | 13:32:36 | e-mail 13:32:46 | **1 min 00 s** |
| Roundcube arrêté (phase 5) | 13:39:05 | 13:40:46 | e-mail 13:40:47 | **1 min 42 s** |
| Roundcube arrêté (phase 10 bis) | 09:41:32 | — | issues : `TraefikAucunServeurSain` 09:43:21, `ConteneurArrete` 09:43:46, `WebmailIndisponible` 09:44:01 | **1 min 49 s** (première issue) |
| CPU de Roundcube saturé (phase 5) | 13:31:46 | 13:35:32 | e-mail 13:36:02 | 4 min 16 s (voulu : `rate` sur 2 min + `for: 2m`) |
| Effondrement à 130 VU, règles corrigées (phase 10) | 00:54:13 (début du palier) | `TauxErreurs5xxEleve` 00:56:19 ; `WebmailIndisponible` 00:58:29 | e-mails aux mêmes heures | 2 min 06 s puis 4 min 16 s |
| Push d'une dépendance critique (phase 9) | 22:08:48 (push) | 22:12:43 | e-mail 22:12:58 | **4 min 10 s**, dont 2 min de pipeline |
| Version cassée déployée (phase 10 bis) | 09:38:16 (début du déploiement) | sondes 0/6 | retour arrière terminé 09:41:13 | **2 min 57 s** jusqu'au retour à la version saine |

| Retour à la normale | Fin de l'incident | Notification de résolution | Délai |
|---|---|---|---:|
| Roundcube redémarré (phase 5) | 13:41:35 | e-mail `[RÉSOLU]` 13:42:49 | 1 min 14 s |
| Roundcube redémarré (phase 10 bis) | 09:44:12 | issue #16 commentée et fermée 09:49:00 | 4 min 48 s (alerte à proportion sur 5 min) |
| Vulnérabilité corrigée (phase 9) | 22:16:31 (réimport) | e-mail `[RÉSOLU]` 22:17:58 | 1 min 27 s |

Deux défauts de l'alerting ont été trouvés **par les mesures** et corrigés : l'alerte 5xx muette pendant que Traefik répondait lui-même 503, et les sondes instables qui remettaient à zéro le délai `for` (§ 4.10.10.5 et 4.10.11). Un faux positif de force brute pendant une panne IMAP est désormais inhibé (0 e-mail au second essai).

### 5.4 Chaîne push → production

| Mesure | Durée |
|---|---:|
| Retour au développeur sur une PR (« Sécurité » : 4 analyses + gate + tests) | **2 min 41 s** |
| « Sécurité » sur `main` | 2 min 00 s à 2 min 18 s |
| « Déploiement et DAST » (pile dans le runner + ZAP + smoke k6) | 4 min 27 s à 4 min 45 s |
| « Publication de l'image » (push ghcr.io + signature cosign) | 1 min 15 s à 1 min 19 s |
| Agent : détection → déploiement vérifié (sondes 6/6) | 1 min 24 s |
| **Total : push sur `main` → production** (7 décembre, PR #11) | **9 min 15 s** |
| Total pendant la répétition (fusion de la PR #22), coupure DNS de ~10 min vers ghcr.io comprise | 18 min (~10 min sans la coupure) |

La signature ne suffit pas à accepter une version : l'image cassée de démonstration était correctement signée, et ce sont les sondes qui l'ont refusée puis mise sur liste noire.

### 5.5 Démonstration de bout en bout

Les 10 étapes du scénario de validation (vulnérabilité dans le code → commit → pipeline → SAST → classification → blocage → déploiement de test → ZAP → charge k6 → Grafana) ont été jouées en une seule séquence avec `scripts/demo_soutenance.py` : **15 min 01 s** le 7 décembre 2026 (§ 4.12.5). Pendant le k6, les 28 conteneurs utilisaient 3,6 Gio de RAM (24 % de la VM Docker) et au plus 61 % des 8 cœurs.

### 5.6 Volume de la plateforme

| Élément | Nombre |
|---|---:|
| Piles Docker Compose / conteneurs | 4 / 28 (avec k6) |
| Workflows GitHub Actions / checks obligatoires sur `main` | 3 / 3 |
| Règles d'alerte Prometheus (seuils fixes, SLO, anomalies et prévisions) | 30 |
| Runbooks (un par alerte) | 30 |
| Tableaux de bord Grafana générés par code | 5 |
| Tests pytest | 47 |
| Règles Semgrep maison (testées) / règle Gitleaks maison | 4 / 1 |
| Exceptions de sécurité actives (toutes datées) | 9 |
| Pull requests fusionnées sous protection de `main` (dont celle de cette phase) | 15 |
| Captures d'écran légendées | 79 |

## 6. Conformité au cahier des charges

Le détail (fichier de preuve pour chacune des 40 exigences) est dans [conformite.md](conformite.md). Synthèse :

| Bloc du cahier des charges | Exigences | ✅ | 🟡 |
|---|---:|---:|---:|
| Objectif général et capacités attendues | 8 | 8 | 0 |
| Application cible | 1 | 1 | 0 |
| Architecture fonctionnelle (3 blocs + intégration) | 5 | 5 | 0 |
| Besoins fonctionnels | 13 | 13 | 0 |
| Scénario de validation | 10 | 10 | 0 |
| Livrables | 8 | 7 | 1 |

| Exigence | Réalisation | Captures | État |
|---|---|---|---|
| Intégration au dépôt de code | GitHub Actions, SARIF dans l'onglet Security, protection de `main`, issues d'incident, paquet ghcr.io | 13, 18, 20, 22, 57, 65 | ✅ |
| SAST | Semgrep (`p/php`, `p/owasp-top-ten`, `p/secrets` + 4 règles Roundcube testées) | 13, 14, 69 | ✅ |
| SCA | Trivy fs (dépendances, Dockerfile) et Trivy image | 14, 32 | ✅ |
| Détection de secrets | Gitleaks sur tout l'historique de toutes les branches, règle `roundcube-des-key` | 16–19, 69 | ✅ |
| DAST | OWASP ZAP : baseline + scan authentifié, gate DAST (check obligatoire) | 23–30 | ✅ |
| Gestion des vulnérabilités et des risques | DefectDojo, synchronisation toutes les 5 min, exceptions datées, alerte d'expiration | 31–36, 72 | ✅ |
| Règles de décision automatiques | `policy.yml` + `security_gate.py` ; agent : signature obligatoire, sondes, retour arrière | 16, 19, 21, 59 | ✅ |
| Supervision de l'infrastructure | node_exporter, cAdvisor, JVM GreenMail, prévisions `predict_linear` | 05, 41, 44, 62 | ✅ |
| Monitoring applicatif | Traefik (débit, erreurs, durée), sondes de contenu, traces, parcours synthétique, Apdex, SLO | 06, 40, 48, 60 | ✅ |
| Centralisation des logs | Alloy → Loki, règle Loki de force brute | 02, 24 | ✅ |
| Tableaux de bord | Infrastructure, Application, Sécurité, Tests de charge, Expérience utilisateur | 05–07, 39, 60 | ✅ |
| Alerting et gestion des incidents | 30 alertes, Alertmanager (regroupement, inhibitions), e-mails avec runbook, issues GitHub | 08–12, 52, 63–65 | ✅ |
| Containerisation et déploiement | Image construite une fois, analysée, signée, publiée ; agent en mode pull avec retour arrière | 56–59, 71 | ✅ |
| Tests automatisés | Job « Tests » obligatoire : pytest, promtool, amtool, Semgrep `--test`, test fonctionnel | 66 | ✅ |
| Architecture commune aux deux parties | Un réseau, un Prometheus, un Grafana, un Alertmanager pour la sécurité et l'exploitation | 10, 33, 34, 58 | ✅ |
| Scénario de validation, étapes 1 à 6 (faille → commit → pipeline → SAST → classification → blocage) | Plugin `annuaire_demo` (injection SQL + clé en dur), PR #21 bloquée | 21, 68, 69, 72 | ✅ |
| Scénario, étapes 7 à 10 (déploiement de test → ZAP → charge → Grafana) | Correction PR #22, chaîne de `main`, agent, k6, tableaux | 27, 28, 70, 71, 75–77 | ✅ |
| Livrables 1 à 6 (architecture, pipelines, configuration des outils, collecteurs, tableaux de bord, alertes) | `docs/architecture.md`, `.github/workflows/`, `security/`, `observability/` | — | ✅ |
| Livrable 7 : documentation | Ce rapport, `architecture.md`, `configurations.md`, `resultats.md`, `scenarios-demo.md`, `guide-soutenance.md`, `README.md`, versions Word et PDF | 78, 79 | ✅ |
| Livrable 8 : présentation pratique | Démonstration guidée et répétée (15 min), plan B, remise à zéro ; le support de diapositives est hors dépôt | — | 🟡 |

## 7. Limites et risques acceptés

### 7.1 Risques acceptés (décisions tracées)

Chaque risque accepté est une décision écrite, avec sa justification et, pour les vulnérabilités, une date d'échéance au-delà de laquelle la gate bloque de nouveau.

| Risque | Pourquoi il est accepté | Mesures compensatoires | Échéance / suite |
|---|---|---|---|
| 1 CVE Critical libxml2 sans correctif (déni de service par XML malveillant) | Aucun correctif publié ; atteignable (analyse du HTML des e-mails) | Image sans root, sans capacités, mémoire limitée ; bloquera dès qu'un correctif sortira | **2027-01-03** (30 jours max pour une Critical) |
| 92 CVE High sans correctif (libxml2, ImageMagick, expat, curl, util-linux, gnupg, bibliothèques inutilisées) | Pas de correctif ; exposition évaluée composant par composant | Idem ; plan B pour ImageMagick : retirer l'extension `imagick` | **2027-03-04** (90 jours max) |
| CSP avec `'unsafe-eval'` et `'unsafe-inline'` | Imposé par Roundcube (scripts en ligne, `eval()` des réponses AJAX) ; sans eux, la liste des messages reste vide | Le reste de la CSP (sources limitées à `'self'`, images distantes bloquées), cookies `SameSite=Strict` | **2027-06-02** |
| cAdvisor avec `/var/run` monté | Il interroge containerd par un socket que le proxy ne relaie pas | Lecture seule ; environnement local de démonstration | Production : agent de nœud de l'orchestrateur |
| Agent de déploiement autorisé à créer des conteneurs (via un proxy) | Nécessaire à `docker compose up` | Réseau interne, `exec` et `build` interdits, signature cosign obligatoire | Production : orchestrateur avec contrôle d'admission |
| Compte `exporter-metriques` de DefectDojo capable de modifier des vulnérabilités | La version libre de DefectDojo 3.5 n'a plus de rôle « lecture seule » par produit | L'exporter n'émet que des `GET` ; ni suppression, ni import, ni administration (testé) | Rôle PostgreSQL en lecture seule si nécessaire |
| Force brute masquée pendant une panne IMAP | Sinon, chaque connexion refusée faute d'IMAP déclenche une fausse alerte | Série toujours visible dans Grafana ; inhibition limitée à 7 min après le dernier échec IMAP | Fenêtre à réviser si le retard de Loki augmente |
| Jeton GitHub local (`GITHUB_TOKEN` dans `.env`) | Nécessaire à la synchronisation DefectDojo et aux issues d'incident | Jeton à granularité fine, limité au dépôt ; jamais commité | Renouvellement à l'échéance du jeton |

Aucune exception n'est possible pour un secret : un secret publié se révoque (démontré en phases 7 et 11).

### 7.2 Limites connues

| Limite | Conséquence | Piste |
|---|---|---|
| GreenMail, serveur de test tout en mémoire | Il est le goulot (rupture vers 80 à 100 VU) et perd ses e-mails à chaque redémarrage | Postfix + Dovecot, stockage sur disque |
| Le canal e-mail passe par le serveur surveillé | Si GreenMail tombe, les e-mails attendent ; l'issue GitHub ne couvre que les alertes critical | Webhook Discord ou Slack (prévu en option) |
| Tout tourne sur un seul poste | k6 partage la machine avec la pile ; pas de haute disponibilité ; l'hôte Windows atteint 86 % de RAM pendant un k6 avec les 4 piles | Machines séparées ; orchestrateur |
| Une seule campagne de stress de chaque côté | Variance non mesurée ; les trois corrections ont été appliquées ensemble | Répéter les campagnes, isoler chaque correction |
| DAST d'environ 15 minutes, sans exploration AJAX | Les actions découvertes seulement par JavaScript ne sont pas attaquées | Full scan hebdomadaire ; exploration AJAX quand ZAP le permettra sans blocage |
| SLO 99 % sur 30 jours encore jeune | Le SLI ne couvre que quelques jours, pannes de démonstration comprises | Valeur significative après un mois de fonctionnement |
| Sortie k6 `experimental-prometheus-rw` dépréciée | Retrait prévu dans k6 v3 | Passer par la sortie OpenTelemetry de k6 et le collecteur existant |
| SAST sur le code amont de Roundcube informatif seulement | Les failles connues de Roundcube relèvent du SCA et de la veille de version | Suivre les versions de Roundcube (Renovate ou Dependabot) |

## 8. Conclusion et perspectives

### 8.1 Bilan

La plateforme répond à la problématique par une seule chaîne :

- **décider** : une politique versionnée, appliquée au même endroit à tous les outils (statique et dynamique), avec des exceptions nominatives et datées qui redeviennent bloquantes d'elles-mêmes ;
- **contraindre** : trois checks obligatoires sur `main`, administrateurs compris ; l'image déployée est celle qui a été analysée et attaquée, signée par le workflow de `main`, et refusée si les sondes échouent ;
- **voir** : métriques, logs et traces corrélés ; des sondes qui vérifient le contenu et non le seul code HTTP ; un parcours utilisateur réel chaque minute ;
- **relier** : une vulnérabilité critique et une panne du webmail suivent le même chemin (Prometheus → Alertmanager → e-mail, issue GitHub, runbook).

Le résultat le plus parlant est la boucle complète : l'observabilité a **désigné** les causes de l'effondrement sous charge (GreenMail, Apache au-dessus de PostgreSQL), les corrections ont été **vérifiées** par le même test (+85 % de capacité utile, 0 refus de connexion), et le test a aussi révélé trois angles morts de l'alerting, corrigés et couverts par des tests.

### 8.2 Ce que le projet m'a appris

- **Un outil qui ne trouve rien n'est pas un outil qui a fonctionné** : la gate bloque si un rapport manque (*fail-closed*), le DAST échoue si la session est perdue.
- **Un HTTP 200 ne prouve rien** : Roundcube renvoie ses pages d'erreur en 200 ; seuls des contrôles de contenu et un parcours réel le voient.
- **Bloquer ce que l'équipe peut corriger** : une pipeline rouge en permanence finit ignorée ; une exception datée garde le risque visible.
- **Tester la supervision comme du code** : les règles d'alerte, le routage et les scripts de décision ont leurs tests, car un défaut y rend la plateforme aveugle sans bruit.
- **La règle s'applique aussi à son auteur** : Gitleaks a bloqué une version de ce rapport qui recopiait le secret factice de la démonstration (PR #4).

### 8.3 Perspectives

| Horizon | Amélioration |
|---|---|
| Court terme | Webhook Discord/Slack comme second canal pour toutes les sévérités ; full scan ZAP hebdomadaire ; Renovate pour les versions d'images et de Roundcube |
| Moyen terme | Postfix + Dovecot à la place de GreenMail ; PgBouncer devant PostgreSQL ; génération d'un SBOM (CycloneDX) attaché à l'image et signé |
| Production | Kubernetes + Argo CD, avec un contrôle d'admission qui vérifie les signatures cosign ; secrets dans un coffre (Vault) ; TLS de bout en bout sur Traefik ; Alertmanager et Prometheus redondés |

<!-- saut-de-page -->

## Annexe A — Index des captures

<!-- index-captures -->
| N° | Fichier | Montrée dans |
|---:|---|---|
| 1 | [`01-prometheus-targets.png`](captures/01-prometheus-targets.png) | [4.3 Phase 3 — Observabilité](#43-phase-3--observabilité) |
| 2 | [`02-grafana-loki-logs-acces.png`](captures/02-grafana-loki-logs-acces.png) | [4.3 Phase 3 — Observabilité](#43-phase-3--observabilité) |
| 3 | [`03-grafana-tempo-trace.png`](captures/03-grafana-tempo-trace.png) | [4.3 Phase 3 — Observabilité](#43-phase-3--observabilité) |
| 4 | [`04-grafana-service-graph.png`](captures/04-grafana-service-graph.png) | [4.3 Phase 3 — Observabilité](#43-phase-3--observabilité) |
| 5 | [`05-dashboard-infrastructure.png`](captures/05-dashboard-infrastructure.png) | [4.4 Phase 4 — Tableaux de bord](#44-phase-4--tableaux-de-bord) |
| 6 | [`06-dashboard-application.png`](captures/06-dashboard-application.png) | [4.4 Phase 4 — Tableaux de bord](#44-phase-4--tableaux-de-bord) |
| 7 | [`07-dashboard-securite.png`](captures/07-dashboard-securite.png) | [4.4 Phase 4 — Tableaux de bord](#44-phase-4--tableaux-de-bord) |
| 8 | [`08-prometheus-alertes.png`](captures/08-prometheus-alertes.png) | [4.5 Phase 5 — Alerting](#45-phase-5--alerting) |
| 9 | [`09-alertmanager.png`](captures/09-alertmanager.png) | [4.5 Phase 5 — Alerting](#45-phase-5--alerting) |
| 10 | [`10-dashboard-securite-alertes.png`](captures/10-dashboard-securite-alertes.png) | [4.5 Phase 5 — Alerting](#45-phase-5--alerting) |
| 11 | [`11-mail-alerte.png`](captures/11-mail-alerte.png) | [4.5 Phase 5 — Alerting](#45-phase-5--alerting) |
| 12 | [`12-mail-resolution.png`](captures/12-mail-resolution.png) | [4.5 Phase 5 — Alerting](#45-phase-5--alerting) |
| 13 | [`13-github-actions-main.png`](captures/13-github-actions-main.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 14 | [`14-github-job-summary.png`](captures/14-github-job-summary.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 15 | [`15-github-artefacts.png`](captures/15-github-artefacts.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 16 | [`16-github-run-bloque.png`](captures/16-github-run-bloque.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 17 | [`17-github-pr-bloquee-checks.png`](captures/17-github-pr-bloquee-checks.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 18 | [`18-github-pr-secret-detecte.png`](captures/18-github-pr-secret-detecte.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 19 | [`19-github-job-summary-bloque.png`](captures/19-github-job-summary-bloque.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 20 | [`20-github-security-code-scanning.png`](captures/20-github-security-code-scanning.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 21 | [`21-github-pr-fusion-bloquee.png`](captures/21-github-pr-fusion-bloquee.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) ; [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 22 | [`22-github-protection-main.png`](captures/22-github-protection-main.png) | [4.7 Phase 7 — Politique de blocage et gestion des risques](#47-phase-7--politique-de-blocage-et-gestion-des-risques) |
| 23 | [`23-zap-rapport-avant-corrections.png`](captures/23-zap-rapport-avant-corrections.png) | [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap) |
| 24 | [`24-grafana-loki-attaque-zap.png`](captures/24-grafana-loki-attaque-zap.png) | [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap) |
| 25 | [`25-dashboard-securite-attaque-zap.png`](captures/25-dashboard-securite-attaque-zap.png) | [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap) |
| 26 | [`26-dashboard-application-attaque-zap.png`](captures/26-dashboard-application-attaque-zap.png) | [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap) |
| 27 | [`27-github-dast-execution.png`](captures/27-github-dast-execution.png) | [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap) |
| 28 | [`28-github-dast-job-summary.png`](captures/28-github-dast-job-summary.png) | [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap) |
| 29 | [`29-zap-rapport-apres-corrections.png`](captures/29-zap-rapport-apres-corrections.png) | [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap) |
| 30 | [`30-github-security-zap.png`](captures/30-github-security-zap.png) | [4.8 Phase 8 — Analyse dynamique (DAST) avec OWASP ZAP](#48-phase-8--analyse-dynamique-dast-avec-owasp-zap) |
| 31 | [`31-defectdojo-produit.png`](captures/31-defectdojo-produit.png) | [4.9 Phase 9 — DefectDojo : relier la sécurité à l'observabilité](#49-phase-9--defectdojo--relier-la-sécurité-à-lobservabilité) |
| 32 | [`32-defectdojo-findings.png`](captures/32-defectdojo-findings.png) | [4.9 Phase 9 — DefectDojo : relier la sécurité à l'observabilité](#49-phase-9--defectdojo--relier-la-sécurité-à-lobservabilité) |
| 33 | [`33-dashboard-securite-defectdojo.png`](captures/33-dashboard-securite-defectdojo.png) | [4.9 Phase 9 — DefectDojo : relier la sécurité à l'observabilité](#49-phase-9--defectdojo--relier-la-sécurité-à-lobservabilité) |
| 34 | [`34-mail-vulnerabilite-critique.png`](captures/34-mail-vulnerabilite-critique.png) | [4.9 Phase 9 — DefectDojo : relier la sécurité à l'observabilité](#49-phase-9--defectdojo--relier-la-sécurité-à-lobservabilité) |
| 35 | [`35-dashboard-securite-apres-correction.png`](captures/35-dashboard-securite-apres-correction.png) | [4.9 Phase 9 — DefectDojo : relier la sécurité à l'observabilité](#49-phase-9--defectdojo--relier-la-sécurité-à-lobservabilité) |
| 36 | [`36-mail-vulnerabilite-resolue.png`](captures/36-mail-vulnerabilite-resolue.png) | [4.9 Phase 9 — DefectDojo : relier la sécurité à l'observabilité](#49-phase-9--defectdojo--relier-la-sécurité-à-lobservabilité) |
| 37 | [`37-k6-terminal-charge.png`](captures/37-k6-terminal-charge.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 38 | [`38-k6-terminal-stress.png`](captures/38-k6-terminal-stress.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 39 | [`39-dashboard-k6-stress.png`](captures/39-dashboard-k6-stress.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 40 | [`40-dashboard-application-stress.png`](captures/40-dashboard-application-stress.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 41 | [`41-dashboard-infrastructure-stress.png`](captures/41-dashboard-infrastructure-stress.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 42 | [`42-dashboard-k6-pic.png`](captures/42-dashboard-k6-pic.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 43 | [`43-prometheus-alerte-serveur-mail.png`](captures/43-prometheus-alerte-serveur-mail.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 44 | [`44-dashboard-infrastructure-serveur-mail.png`](captures/44-dashboard-infrastructure-serveur-mail.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 45 | [`45-mail-alerte-latence-pic.png`](captures/45-mail-alerte-latence-pic.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 46 | [`46-k6-avant-apres-charge-reponse.png`](captures/46-k6-avant-apres-charge-reponse.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 47 | [`47-k6-avant-apres-plateforme.png`](captures/47-k6-avant-apres-plateforme.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 48 | [`48-dashboard-application-page-erreur.png`](captures/48-dashboard-application-page-erreur.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 49 | [`49-mail-alerte-page-erreur.png`](captures/49-mail-alerte-page-erreur.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 50 | [`50-k6-terminal-stress-apres.png`](captures/50-k6-terminal-stress-apres.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 51 | [`51-prometheus-alertes-effondrement.png`](captures/51-prometheus-alertes-effondrement.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 52 | [`52-alertmanager-force-brute-inhibee.png`](captures/52-alertmanager-force-brute-inhibee.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 53 | [`53-dashboard-application-stresscourt.png`](captures/53-dashboard-application-stresscourt.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 54 | [`54-k6-jvm-greenmail.png`](captures/54-k6-jvm-greenmail.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 55 | [`55-mails-alertes-stresscourt.png`](captures/55-mails-alertes-stresscourt.png) | [4.10 Phase 10 — Tests de charge (k6)](#410-phase-10--tests-de-charge-k6) |
| 56 | [`56-github-publication.png`](captures/56-github-publication.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 57 | [`57-ghcr-paquet.png`](captures/57-ghcr-paquet.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 58 | [`58-dashboard-application-livraison.png`](captures/58-dashboard-application-livraison.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 59 | [`59-dashboard-application-disponibilite-annotations.png`](captures/59-dashboard-application-disponibilite-annotations.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 60 | [`60-dashboard-experience-utilisateur.png`](captures/60-dashboard-experience-utilisateur.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 61 | [`61-dashboard-application-anomalies.png`](captures/61-dashboard-application-anomalies.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 62 | [`62-dashboard-infrastructure-prevision.png`](captures/62-dashboard-infrastructure-prevision.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 63 | [`63-mail-alerte-runbook.png`](captures/63-mail-alerte-runbook.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 64 | [`64-github-issue-incident.png`](captures/64-github-issue-incident.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 65 | [`65-github-issues-incidents.png`](captures/65-github-issues-incidents.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 66 | [`66-github-job-tests.png`](captures/66-github-job-tests.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 67 | [`67-github-protection-main.png`](captures/67-github-protection-main.png) | [4.11 Phase 10 bis — Conformité au cahier des charges](#411-phase-10-bis--conformité-au-cahier-des-charges) |
| 68 | [`68-github-pr-demo-checks.png`](captures/68-github-pr-demo-checks.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 69 | [`69-github-pr-demo-code-scanning.png`](captures/69-github-pr-demo-code-scanning.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 70 | [`70-github-pr-correction.png`](captures/70-github-pr-correction.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 71 | [`71-github-chaine-main.png`](captures/71-github-chaine-main.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 72 | [`72-defectdojo-demo-sqli-cle.png`](captures/72-defectdojo-demo-sqli-cle.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 73 | [`73-dashboard-securite-demo.png`](captures/73-dashboard-securite-demo.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 74 | [`74-mail-vulnerabilite-demo.png`](captures/74-mail-vulnerabilite-demo.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 75 | [`75-dashboard-k6-demo.png`](captures/75-dashboard-k6-demo.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 76 | [`76-dashboard-infrastructure-demo.png`](captures/76-dashboard-infrastructure-demo.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 77 | [`77-dashboard-application-demo.png`](captures/77-dashboard-application-demo.png) | [4.12 Phase 11 — Scénario de démonstration de bout en bout](#412-phase-11--scénario-de-démonstration-de-bout-en-bout) |
| 78 | [`78-rapport-pdf.png`](captures/78-rapport-pdf.png) | [4.13 Phase 12 — Documentation finale](#413-phase-12--documentation-finale) |
| 79 | [`79-rapport-docx-word.png`](captures/79-rapport-docx-word.png) | [4.13 Phase 12 — Documentation finale](#413-phase-12--documentation-finale) |
| 80 | [`80-console-architecture.png`](captures/80-console-architecture.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 81 | [`81-console-analyse-bloquee.png`](captures/81-console-analyse-bloquee.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 82 | [`82-console-analyse-autorisee.png`](captures/82-console-analyse-autorisee.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 83 | [`83-console-pipeline.png`](captures/83-console-pipeline.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 84 | [`84-console-dast.png`](captures/84-console-dast.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 85 | [`85-console-deploiement.png`](captures/85-console-deploiement.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 86 | [`86-console-charge.png`](captures/86-console-charge.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 87 | [`87-console-securite-observee.png`](captures/87-console-securite-observee.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 88 | [`88-console-preparation.png`](captures/88-console-preparation.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 89 | [`89-console-securite.png`](captures/89-console-securite.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 90 | [`90-console-pr-preparee.png`](captures/90-console-pr-preparee.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
| 91 | [`91-console-pret-remise.png`](captures/91-console-pret-remise.png) | [4.14 Phase 13 — Console DevSecOps de soutenance](#414-phase-13--console-devsecops-de-soutenance) |
<!-- /index-captures -->
