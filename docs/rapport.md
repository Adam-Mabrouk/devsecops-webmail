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
| CI/CD et sécurité | GitHub Actions, Gitleaks 8.30.1, Semgrep 1.188.0, Trivy 0.77.0 (phase 6) ; ZAP, DefectDojo, k6 (phases suivantes) |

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

### Phase 6 — Pipeline de sécurité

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

#### Analyse des vulnérabilités trouvées sur Roundcube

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

### Phase 7 — Politique de blocage et gestion des risques

**Objectif** : rendre la politique **contraignante**, c'est-à-dire qu'aucune modification ne puisse atteindre `main` sans passer la security gate, et rendre **explicite et limitée dans le temps** chaque décision d'accepter un risque.

#### Passage du dépôt en public

Avant le changement de visibilité :

- Gitleaks sur tout l'historique de toutes les branches (`--log-opts=--all`), avec la configuration du projet puis avec les seules règles par défaut : 0 fuite ;
- aucune des valeurs réelles du `.env` local ne figure dans l'historique (la seule trouvée, `DEFECTDOJO_URL=http://localhost:8081`, n'est pas un secret) ;
- aucun fichier sensible (`.env`, clés, `.pem`) n'a jamais été commité.

Conséquence assumée : l'adresse e-mail de l'auteur des commits devient publique.

Effet : GitHub Code Scanning est gratuit pour les dépôts publics. L'envoi SARIF fonctionne : **771 alertes** sur `main` (770 Trivy image, 1 Trivy fs avant la correction du Dockerfile). Le `continue-on-error` est retiré. L'étape est seulement sautée pour une PR venant d'un fork, à qui GitHub retire la permission d'écriture.

#### Protection de `main` (API `branches/main/protection`)

| Réglage | Valeur | Effet |
|---|---|---|
| `required_pull_request_reviews` | activé, 0 approbation | Pull request obligatoire. 0 approbation, car un développeur seul ne peut pas approuver sa propre PR ; en équipe : 1 ou plus |
| `required_status_checks.checks` | « Security gate (politique de blocage) », app GitHub Actions (id 15368) | La gate doit être verte. Le check doit venir de GitHub Actions : un autre outil ne peut pas publier un faux statut vert |
| `required_status_checks.strict` | `true` | Branche à jour avec `main` avant fusion : la gate a analysé exactement ce qui sera fusionné |
| `enforce_admins` | `true` | La règle s'applique aussi au propriétaire du dépôt |
| `allow_force_pushes` / `allow_deletions` | `false` | Historique de `main` non réécrivable, branche non supprimable |
| `required_conversation_resolution` | `true` | Les commentaires de revue (dont ceux du bot de code scanning) doivent être résolus |

Vérification : un `git push` direct sur `main` est refusé (`GH006: Protected branch update failed … Changes must be made through a pull request … Required status check "Security gate (politique de blocage)" is expected`).

#### Matrice de décision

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

#### Image sans root

Le constat Trivy `DS-0002` est corrigé sans modifier Roundcube :

- Apache écoute sur **8080** (un port inférieur à 1024 exigerait root) ; image en `USER 33:33` (`www-data`) ;
- le script de démarrage de l'image officielle fonctionne sans root : tout ce qu'il écrit appartient déjà à `www-data`. Seul le dossier temporaire monté en volume est créé dans l'image avec le bon propriétaire ;
- `docker-compose.app.yml` : `cap_drop: [ALL]` et `no-new-privileges:true` ;
- Traefik (`traefik/dynamic.yml`) et la sonde blackbox visent désormais `roundcube:8080`.

Vérifié dans la pile : tous les processus en `www-data`, `CapEff: 0000000000000000`, `NoNewPrivs: 1`. Connexion, envoi d'une pièce jointe (écriture dans le dossier temporaire) et envoi d'e-mail réussis ; 7/7 sondes UP. En CI, Trivy fs ne signale plus rien.

Ce changement réduit l'impact d'une faille encore inconnue. Il rend aussi moins exploitables les CVE acceptées : une exploitation d'ImageMagick ou de libxml2 donnerait `www-data`, sans capacité et sans moyen de redevenir root.

#### Démonstration du blocage (PR #3)

| Étape | Résultat |
|---|---|
| Branche `test-blocage` depuis `main` : `demo/secret-factice.env`, marqué `DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION`, contenant une clé `ROUNDCUBEMAIL_DES_KEY` factice de 24 caractères commençant par `DEMO` (jamais utilisée ; volontairement non recopiée ici, sinon Gitleaks bloquerait aussi cette documentation) | Push, PR #3 vers `main` |
| Gitleaks (règle `roundcube-des-key`) | 1 secret, Critical |
| Code scanning (SARIF Gitleaks) | Le bot `github-advanced-security` commente la ligne du secret dans la PR |
| Security gate | ❌ « 1 vulnérabilité(s) critical (règle : ≤ 0) », code de sortie 1 |
| Protection de `main` | `mergeStateStatus: BLOCKED` : bouton de fusion désactivé |
| Fin | PR fermée sans fusion, branche `test-blocage` supprimée |

Le secret factice reste visible dans l'historique de la PR fermée : c'est sans conséquence pour une valeur factice. C'est d'ailleurs ce qui rendrait obligatoire la révocation d'un vrai secret.

#### Fusions

- **PR #1** (phase 6) : fusionnée dès que son check a été vert sous la nouvelle protection, et non à la fin comme prévu au départ. L'onglet Security n'affiche les alertes de la branche par défaut qu'une fois `main` analysée, et la suite devait partir de `main`.
- **PR #2** (code de la phase 7) : verte, puis fusionnée avant la démonstration, pour que celle-ci ne soit bloquée **que** par le secret.
- **PR #4** : première version de cette documentation, **bloquée par la gate**. Le rapport recopiait la valeur complète du secret factice, et Gitleaks l'a détectée dans `docs/rapport.md`. C'est une démonstration involontaire, mais réelle : la règle s'applique aussi à la documentation et à son auteur. La PR a été fermée et sa branche supprimée, car Gitleaks analyse l'historique de toutes les branches.
- **PR #5** : version corrigée (valeur non recopiée), sans ce commit dans son historique.

#### Captures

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

GitHub n'affiche le Job Summary qu'aux utilisateurs connectés. Ces deux vues sont donc **reconstituées** à partir du résumé réel produit par la gate (artefact `security-gate`), rendu par l'API Markdown de GitHub, et marquées comme telles :

![Job Summary sur main](captures/14-github-job-summary.png)
*Capture 14 — Job Summary sur `main` : autorisée, 93 risques acceptés avec leur responsable et leur échéance, avertissement Medium (reconstitution).*

![Job Summary bloqué](captures/19-github-job-summary-bloque.png)
*Capture 19 — Job Summary de la PR #3 : bloquée par le secret Gitleaks (Critical), les exceptions restant actives (reconstitution).*

Captures à prendre avec un compte connecté (pages réservées au propriétaire ou aux utilisateurs connectés) :

| Fichier prévu | Page |
|---|---|
| `20-github-security-code-scanning.png` | Onglet *Security* → *Code scanning* (alertes de `main`) |
| `21-github-pr-fusion-bloquee.png` | Bloc de fusion d'une PR bloquée (« Merging is blocked ») |
| `22-github-protection-main.png` | *Settings* → *Branches* → règle de `main` |
| `14-…` et `19-…` (remplacement) | Job Summary réel des exécutions 13 et 16 |

**Difficultés** :

| Problème | Correction |
|---|---|
| Après le passage d'Apache sur 8080, Traefik répondait 503 | `watch: true` ne détecte pas la modification d'un fichier monté depuis Windows : `docker compose restart traefik` après un changement de `dynamic.yml` |
| Le volume `roundcube-temp` devait rester accessible en écriture sans root | Dossier créé dans l'image et attribué à `www-data` (un volume neuf hérite du propriétaire) |
| Job Summary, onglet Security et bloc de fusion invisibles sans connexion | Vraies captures pour les pages publiques ; reconstitution marquée pour le Job Summary ; liste des captures à prendre soi-même |
| PR de documentation #4 bloquée : la valeur du secret factice était recopiée dans le rapport | Valeur retirée ; nouvelle branche sans le commit fautif (corriger dans un commit suivant ne suffit pas, l'historique est analysé), PR #4 fermée et branche supprimée |
| Avertissement Medium permanent (194 CVE Medium sans correctif) | Conservé volontairement : la matrice dit « avertir ». Le faire taire demanderait une exception par CVE, ce qui diluerait le registre |
