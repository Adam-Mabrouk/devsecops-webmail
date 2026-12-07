# Architecture

> Document complété au fil des phases.

## Vue d'ensemble

Une seule plateforme : la chaîne CI/CD (en haut) et l'application observée (en bas) se rejoignent dans Prometheus, Grafana et Alertmanager. Le lien entre les deux est DefectDojo et son exporter (phase 9).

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
    gh -->|artefacts, gh run download| sync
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

| Réseau | Contenu | Exposition |
|---|---|---|
| `webmail-net` (172.30.0.0/24) | Traefik, Roundcube, PostgreSQL, GreenMail, pile d'observabilité, security-exporter | Webmail sur 8080 ; tout le reste sur `127.0.0.1` |
| `deploiement-interne` (interne, sans accès extérieur) | Agent de déploiement ↔ docker-socket-proxy (POST autorisé, `exec` et `build` interdits) | Aucune |
| `defectdojo-net` | DefectDojo (nginx, uWSGI, Celery, PostgreSQL, Valkey), security-exporter | Interface DefectDojo sur `127.0.0.1:8081` |

Ordre de démarrage : `docker-compose.app.yml` (crée `webmail-net`), puis `docker-compose.observability.yml`, puis `docker-compose.security.yml`, puis `docker-compose.deploiement.yml`.

## Choix techniques

La justification détaillée de chaque outil est ajoutée lors des phases correspondantes.

### Application (phase 2)

```mermaid
flowchart LR
    user[Navigateur] -->|HTTP :8080| tr[Traefik 3.8] --> rc[Roundcube 1.7.7<br/>Apache + PHP]
    rc -->|SQL :5432| pg[(PostgreSQL 17)]
    rc -->|IMAP :3143| gm[GreenMail 2.1<br/>SMTP + IMAP]
    rc -->|SMTP :3025| gm
    subgraph webmail-net
        tr
        rc
        pg
        gm
    end
```

- **Roundcube** : webmail open source largement déployé, en PHP, avec une image Docker officielle maintenue. C'est une cible réaliste pour les outils SAST, SCA et DAST.
- **PostgreSQL** plutôt que SQLite : un vrai serveur de base de données, plus proche d'un déploiement réel et supervisable en phase 3.
- **GreenMail** plutôt que MailHog : Roundcube authentifie les utilisateurs par **IMAP**, et MailHog ne fournit que SMTP et une interface web. GreenMail fournit SMTP et IMAP, crée les comptes de test au démarrage et vérifie les mots de passe.
- **Image Roundcube construite par le projet** (`app/Dockerfile`) : elle porte notre configuration, sera scannée par Trivy et recevra le plugin vulnérable de démonstration.

### Observabilité (phase 3)

```mermaid
flowchart LR
    user[Navigateur] -->|:8080| tr[Traefik]
    tr --> rc[Roundcube]

    subgraph Métriques
        prom[(Prometheus)]
    end
    subgraph Logs
        alloy[Alloy] --> loki[(Loki)]
    end
    subgraph Traces
        otel[OTel Collector] --> tempo[(Tempo)]
    end

    tr -- "métriques HTTP :8082" --> prom
    tr -- "spans OTLP gRPC" --> otel
    tr -- "logs d'accès JSON (stdout)" --> proxy[docker-socket-proxy<br/>lecture seule]
    rc -- "logs (stdout)" --> proxy
    proxy --> alloy
    tempo -- "métriques de service<br/>(remote write)" --> prom
    ne[node_exporter] --> prom
    cad[cAdvisor] --> prom
    bb[blackbox_exporter<br/>HTTP + TCP] --> prom
    prom --> am[Alertmanager]
    prom & loki & tempo & am --> graf[Grafana]
```

#### Pourquoi un reverse proxy Traefik devant Roundcube ?

Roundcube (PHP sous Apache) n'expose **ni métriques Prometheus ni traces OpenTelemetry**, et ses logs Apache sont au format texte. Instrumenter PHP (extension OpenTelemetry, exporter Apache) demanderait de modifier l'image et de maintenir ce code. Placer Traefik devant l'application apporte les trois signaux **sans toucher à Roundcube** :

| Signal | Ce que fournit Traefik | Utilisation |
|---|---|---|
| Métriques | `traefik_service_requests_total` (par code, méthode), `traefik_service_request_duration_seconds` (histogramme) | Débit, taux d'erreurs 5xx, latence p95 : dashboards (phase 4) et alertes (phase 5) |
| Traces | Un span par requête, exporté en OTLP vers l'OTel Collector puis Tempo | Analyse de la latence requête par requête |
| Logs | Logs d'accès **JSON** (statut, durée, méthode, chemin, `TraceId`) | Recherche dans Loki ; le `TraceId` relie chaque log à sa trace |

C'est aussi l'architecture d'un déploiement réel : un point d'entrée unique, où l'on centralise les en-têtes de sécurité (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, masquage de `Server` et `X-Powered-By`) et où l'on ajouterait TLS. Ces en-têtes seront vérifiés par ZAP en phase 8.

Choix de mise en œuvre :

- **Configuration par fichier** (`traefik/dynamic.yml`) plutôt que par labels Docker : Traefik n'a **pas accès au socket Docker**, qui équivaut à un accès root sur l'hôte.
- **IP fixe pour Traefik** (172.30.0.10) : Roundcube ne fait confiance à l'en-tête `X-Forwarded-For` que pour cette adresse (`proxy_whitelist`). Les journaux de connexion gardent ainsi l'IP réelle du client, sans permettre à un client de falsifier son adresse.
- **Ports séparés** : le trafic utilisateur (8080), les métriques (8082, réseau interne uniquement) et le tableau de bord (8090, sur `127.0.0.1`) sont sur des points d'entrée distincts, eux-mêmes exclus des métriques, logs et traces.
- **Traefik plutôt que Nginx** : Nginx open source n'exporte ni métriques Prometheus détaillées (histogrammes de latence) ni traces OpenTelemetry sans modules tiers ; Traefik les fournit nativement.

#### Autres choix

- **Grafana Alloy plutôt que Promtail** : Promtail est en fin de vie (plus de correctifs de sécurité depuis 2026), ce qui serait incohérent dans un projet DevSecOps. Alloy est son successeur officiel.
- **docker-socket-proxy** : Alloy découvre les conteneurs et lit leurs logs via l'API Docker. Il y accède à travers un proxy qui n'autorise que les requêtes en lecture (conteneurs, réseaux), et jamais en écriture.
- **cAdvisor** garde un accès direct au socket : il est obligatoirement privilégié (lecture des cgroups) et interroge aussi containerd par socket Unix, que le proxy ne sait pas relayer. C'est un risque accepté pour un environnement local de démonstration.
- **OpenTelemetry Collector entre les applications et Tempo** : les applications ne connaissent que le protocole standard OTLP. Changer de backend de traces, ajouter un échantillonnage ou filtrer des attributs sensibles se fait dans le collecteur, sans toucher aux applications.
- **Tempo génère des métriques** (graphe de services, métriques RED par span) et les écrit dans Prometheus : cela alimente la vue « Service Map » de Grafana. Roundcube n'étant pas instrumenté, il apparaît comme nœud virtuel : le collecteur ajoute `peer.service` au span client de Traefik. Le graphe obtenu est `user → traefik → roundcube`.
- **blackbox_exporter** sonde le parcours utilisateur (`http://traefik/`), Roundcube en direct (pour distinguer une panne du proxy d'une panne de l'application), ainsi que SMTP, IMAP et PostgreSQL en TCP.
- **Corrélation des trois signaux dans Grafana** : un log d'accès renvoie vers sa trace (champ dérivé `trace_id`), une trace renvoie vers les logs du même service, et les exemplars Prometheus renvoient vers les traces.
- **Exposition minimale** : seul le webmail (8080) est publié sur toutes les interfaces. Les outils d'administration (Grafana, Prometheus, Alertmanager, Loki, Tempo, tableau de bord Traefik) ne le sont que sur `127.0.0.1`.

### Tableaux de bord (phase 4)

- **Trois points de vue** sur une seule plateforme :
  - *Infrastructure* : l'exploitant voit si les machines et les conteneurs tiennent ;
  - *Application* : l'équipe produit voit l'expérience des utilisateurs ;
  - *Sécurité* : l'équipe sécurité voit les vulnérabilités issues de la CI/CD **et** les attaques observées en production.

  Ce dernier tableau est le point de rencontre des deux moitiés du projet.
- **Dashboards as code** : les JSON sont générés par `scripts/generer_dashboards.py` et versionnés. Toute modification passe par Git, donc par la revue et par la pipeline, comme le reste du code.
- **Les logs deviennent des métriques** : Alloy transforme les lignes de connexion Roundcube en compteur Prometheus (pour les alertes, phase 5) et en flux Loki indexés (pour l'analyse par IP et par compte). L'IP réelle vient de `X-Forwarded-For`, posé par Traefik : la confiance repose sur le reverse proxy, qui écrase cet en-tête s'il est envoyé par le client.
- **Contrat de métriques** : les panneaux de vulnérabilités sont définis **avant** leurs sources (`security_findings`, `security_pipeline_status`). Les phases 6 à 9 n'auront qu'à produire ces métriques, sans toucher aux tableaux de bord.

### Alerting (phase 5)

```mermaid
flowchart LR
  subgraph Sources
    BB[blackbox_exporter] --> P
    CA[cAdvisor] --> P
    TR[Traefik] --> P
    AL[Alloy] -->|logs| L[Loki]
    L -->|règle d'enregistrement<br/>remote write| P
  end
  P[Prometheus<br/>8 règles d'alerte] --> AM[Alertmanager<br/>regroupement, inhibition]
  AM -->|SMTP| GM[GreenMail<br/>alertes@webmail.local]
  GM -->|IMAP| RC[Roundcube]
  P --> G[Grafana<br/>panneau « Alertes actives »]
```

- **Un seul point de décision** : toutes les alertes sont des règles Prometheus, y compris la force brute. Celle-ci est d'abord calculée dans Loki par une règle d'enregistrement (connexions échouées sur 5 min, par IP), puis écrite dans Prometheus. Une seule page (Prometheus → Alerts) et une seule série `ALERTS` montrent donc tout, et le panneau Grafana « Alertes actives » n'a qu'une requête.
- **Sévérités** : `critical` pour ce qui touche directement les utilisateurs ou la sécurité (webmail indisponible, conteneur arrêté, 5xx > 5 %, force brute, vulnérabilité critique) ; `warning` pour ce qui annonce un problème (CPU, mémoire, latence). Les alertes critiques partent après 10 s de regroupement, les warnings après 30 s.
- **Inhibition** : quand le webmail est indisponible, les alertes de symptôme (5xx, latence) sont retenues. On reçoit la cause, sans les conséquences.
- **Notification « dans la plateforme »** : les e-mails passent par le serveur mail de l'application elle-même (GreenMail) et se lisent dans Roundcube. La démonstration n'a besoin d'aucun service externe. Un webhook Discord ou Slack peut s'ajouter comme second récepteur.
- **Limite connue** : si Roundcube ou GreenMail tombe, la boîte d'alertes devient illisible tant que la panne dure. Les e-mails restent toutefois en file chez Alertmanager, et l'alerte reste visible dans Prometheus, Alertmanager et Grafana. En production, on ajouterait un canal hors plateforme (webhook, SMS).
- **Limites mémoire** : chaque conteneur a désormais un `mem_limit`. Cela protège l'hôte, et c'est la référence de l'alerte « mémoire > 85 % ».

### Pipeline de sécurité (phase 6)

- **Analyses parallèles, décision unique** : les outils ne décident pas eux-mêmes (`--exit-code 0`). La gate applique une seule politique, versionnée dans `security/policy.yml`, à des sévérités ramenées à une échelle commune. Changer un seuil est un commit relu, pas une option cachée dans un job.
- **Fail-closed** : un rapport absent bloque. Sinon, un outil en panne laisserait passer n'importe quoi.
- **Bloquer ce qui est corrigeable** : une CVE sans correctif publié n'est pas actionnable par l'équipe. Elle reste visible (ligne à part, artefacts, DefectDojo en phase 9) et redevient bloquante dès qu'un correctif sort. Bloquer dessus rendrait la pipeline rouge en permanence, et l'équipe finirait par l'ignorer.
- **Code tiers informatif** : le SAST sur le code de Roundcube est surtout du bruit (voir l'analyse du rapport). Les failles connues de Roundcube relèvent du SCA (Trivy) et de la veille de version.
- **Sécurité de la CI elle-même** : actions épinglées par SHA, images des outils par empreinte, binaire vérifié par SHA-256, permissions minimales par job. Trivy est utilisé par son image officielle plutôt que par `trivy-action`, dont les tags ont été détournés en mars 2026.
- **Gitleaks et Semgrep sans actions tierces** : `gitleaks-action` exige une licence pour les organisations, et `semgrep-action` est abandonnée. Les binaires et images officiels suffisent.
- **Le scan améliore l'application** : le premier scan d'image a conduit à durcir `app/Dockerfile` (3 010 → 770 CVE, 0 corrigeable). C'est la boucle DevSecOps attendue : détecter, corriger, vérifier.

### Politique de blocage (phase 7)

- **La protection de branche rend la gate contraignante** : sans elle, un job rouge n'est qu'une information. Avec le check obligatoire, `enforce_admins` et l'interdiction du push direct, aucune modification n'atteint `main` sans avoir été analysée, propriétaire compris.
- **Accepter un risque est une décision, pas un réglage** : chaque exception est nominative, justifiée, datée et expire. Elle vit dans Git, donc passe elle-même par une PR et par la gate. À l'échéance, le blocage revient de lui-même. La durée maximale dépend de la sévérité, pour qu'une Critical ne puisse pas être oubliée un an.
- **Pas d'exception pour un secret** : la seule correction d'un secret exposé est sa révocation. L'accepter n'a pas de sens.
- **Corriger plutôt qu'accepter** : l'image root était corrigeable (port 8080, `USER 33:33`). Elle a été corrigée plutôt que couverte par une exception.
- **Défense en profondeur pour les risques acceptés** : sans root, sans capacités et avec `no-new-privileges`, l'exploitation d'une CVE acceptée (ImageMagick, libxml2) reste confinée à `www-data` dans un conteneur limité en mémoire.
- **Exécution planifiée** : les vulnérabilités apparaissent aussi sans changement de code (nouvelles CVE, exceptions échues). Une analyse hebdomadaire de `main` les rattrape.

### DAST (phase 8)

- **Attaquer ce qui a passé la gate statique** : le DAST suit une exécution réussie de « Sécurité » sur `main` (`workflow_run`), et tourne aussi sur chaque PR. Il vise la vraie pile (Traefik, en-têtes et routage compris), démarrée dans le runner par le même `docker-compose.app.yml` qu'en local : ce qui est testé est ce qui est déployé.
- **Automation Framework plutôt que `zap-baseline.py`** : un seul plan versionné décrit baseline, authentification, exclusions, limites de temps et rapports. Les scripts « packagés » ne savent pas enchaîner un baseline anonyme et un scan authentifié.
- **Authentification par script (plan B)** : l'authentification native de ZAP échouait. Un script de 100 lignes qui se connecte comme un navigateur est plus simple à comprendre et à déboguer qu'un script d'authentification ZAP. Le contrôle de session après le scan empêche le faux vert d'un scan « authentifié » déconnecté.
- **Une politique, des profils** : la gate DAST est le même script que la gate statique, avec le même registre d'exceptions. Seuls le profil (outils évalués) et un seuil changent : une High observée sur l'application en marche bloque dès la première.
- **Corriger au bon endroit** : les en-têtes communs (CSP) sont posés par Traefik, ce qui vaut pour toute application derrière lui ; ce qui relève de l'application (cookies) est réglé dans Roundcube ; la bannière, dans l'image.
- **Observabilité de l'attaque** : ZAP passe par le même Traefik que les utilisateurs. Son trafic, identifié par User-Agent, apparaît dans Loki et dans les tableaux de bord, et l'alerte de force brute se déclenche. Le DAST sert aussi de test des détections.

### Gestion des vulnérabilités (phase 9)

```mermaid
flowchart LR
    gh[Artefacts GitHub Actions] --> sync[sync_defectdojo.py]
    exc[exceptions.yml] --> sync
    sync -->|reimport-scan<br/>1 engagement / pipeline<br/>1 test / outil| dd[(DefectDojo)]
    dd --> exp[security-exporter]
    exc --> exp
    api[API GitHub] --> exp
    exp --> prom[(Prometheus)] --> graf[Grafana] & am[Alertmanager]
```

- **DefectDojo comme registre, Prometheus comme signal** : DefectDojo garde le détail (historique des imports, déduplication, cycle de vie de chaque vulnérabilité, acceptations de risque). Prometheus ne reçoit que des compteurs. Les vulnérabilités suivent ainsi exactement le même chemin que les métriques de production : tableau de bord, règle d'alerte, Alertmanager, e-mail. Il n'y a pas de seconde chaîne de notification à maintenir dans DefectDojo.
- **`reimport-scan` dans un test stable plutôt qu'un nouvel import à chaque exécution** : un import par exécution créerait des centaines de doublons à chaque pipeline. Le réimport dans le même test (un par outil) garde l'historique, déduplique, clôture ce qui a disparu et réactive ce qui revient. La courbe « Évolution par sévérité » montre ainsi des marches qui correspondent à de vrais changements.
- **Une seule source pour les exceptions** : `security/exceptions.yml` reste la référence, relue en PR et appliquée par la gate. DefectDojo en reçoit une copie (acceptations de risque) pour que ses compteurs soient cohérents avec la gate, et l'exporter la lit directement pour l'alerte d'expiration. L'alerte à 7 jours prévient avant que la gate ne bloque de nouveau.
- **Import tiré depuis le poste, pas poussé par la CI** : DefectDojo n'est publié que sur `127.0.0.1`. Plutôt que de l'exposer sur Internet pour un runner GitHub, le conteneur `defectdojo-sync` (phase 10 bis) interroge l'API GitHub toutes les 5 min et télécharge les artefacts des nouvelles exécutions de `main`. En production, DefectDojo serait sur le réseau interne et un runner auto-hébergé appellerait l'API à la fin de chaque pipeline, avec le même script.
- **Exporter dédié, en tâche de fond** : les sources sont interrogées toutes les 60 s (DefectDojo) ou 5 min (GitHub), indépendamment des requêtes de Prometheus. Un tableau de bord ouvert ne multiplie donc pas les appels aux API, et une source lente ne fait pas échouer la collecte. L'exporter est le seul conteneur relié aux deux réseaux : Prometheus ne voit pas DefectDojo.
- **API GitHub avec un jeton limité** : au départ sans jeton (dépôt public), l'exporter partageait le quota anonyme de 60 requêtes par heure et par IP avec `gh`, les scripts et le navigateur de l'hôte, et `SourceSecuriteInjoignable` se déclenchait quand il était épuisé. Depuis l'étape 0 de la phase 13, il reçoit le `GITHUB_TOKEN` de `.env` (jeton à granularité fine, limité à ce dépôt, déjà utilisé par `defectdojo-sync`) : 5 000 requêtes par heure. Les requêtes conditionnelles (`ETag`) sont conservées.
- **Surveiller la surveillance** : l'alerte `SourceSecuriteInjoignable` évite qu'un tableau de bord figé passe pour un état « tout va bien ».

### Tests de charge (phase 10)

- **k6** : scénario en JavaScript versionné avec le code, seuils qui donnent un code de sortie (utilisable en CI), et exécution dans un conteneur sans rien installer. Le même script sert en local (4 profils) et en CI (smoke).
- **Remote write vers le Prometheus existant**, plutôt qu'une base dédiée (InfluxDB) : les mesures côté client (k6) et côté serveur (Traefik, cAdvisor) sont dans la même base, sur la même échelle de temps, et dans les mêmes tableaux de bord. Les alertes de production réagissent au test comme à un vrai trafic. **Histogrammes natifs** : quantiles exacts sur n'importe quelle fenêtre (un palier, un pic), au lieu de quantiles cumulés depuis le début du test.
- **Par Traefik** (`http://traefik`) : le test passe par le même chemin qu'un utilisateur, donc par les métriques, les traces et les logs d'accès.
- **Checks fonctionnels obligatoires** (`checks > 99 %`) : Roundcube renvoie ses pages d'erreur en HTTP 200 ; un test fondé sur les seuls codes HTTP ne voit pas la panne.
- **Sondes applicatives** (`imap_capability`, `smtp_ehlo`) plutôt que des sondes TCP : un port ouvert ne prouve pas que le service répond (constaté pendant le stress).
- **Sonde de contenu** (`http_webmail_contenu`) plutôt qu'un simple code HTTP : Roundcube renvoie sa page d'erreur de base de données en HTTP 200 ; la sonde exige le formulaire de connexion.

### Conformité au cahier des charges (phase 10 bis)

```mermaid
flowchart LR
    gate{Security gate} --> dast{Gate DAST} -->|succès sur main| pub[publication.yml]
    pub -->|même image que celle analysée par Trivy| ghcr[(ghcr.io :SHA, :main)]
    pub -->|cosign sign, OIDC GitHub| rekor[(Sigstore / Rekor)]
    ghcr -->|toutes les 60 s : empreinte de :main| agent[Agent de déploiement]
    agent -->|cosign verify : identité du workflow de main| rekor
    agent -->|compose up roundcube| rc[Roundcube]
    agent -->|sondes blackbox 6 × 10 s| bb[blackbox]
    bb -->|< 5/6 ou dernière en échec| agent
    agent -->|retour arrière + liste noire| rc
    agent -->|annotation| graf[Grafana]
```

- **Construire une fois, promouvoir** : l'image publiée est l'archive exacte que Trivy a analysée dans `security.yml` (artefact `image-webmail`). La publication ne reconstruit pas : ce qui est déployé est ce qui a été scanné, puis attaqué par ZAP. L'enchaînement `workflow_run` vérifie que les trois exécutions portent sur le même commit.
- **Mode pull, sans runner auto-hébergé** : un runner auto-hébergé attaché à un dépôt public exécuterait le code des pull requests de n'importe qui sur le poste. L'agent ne reçoit rien : il lit le registre (lecture anonyme, paquet public), comme le ferait Argo CD ou Flux. Aucun port entrant n'est ouvert.
- **Signature sans clé (cosign keyless)** : le certificat est émis pour l'identité OIDC du workflow `publication.yml` sur `refs/heads/main`. Il n'y a aucune clé privée à stocker. L'agent refuse une image poussée par un autre chemin, même avec un jeton volé (alerte `SignatureImageRefusee`).
- **Santé jugée par les mêmes sondes que la supervision** (contenu de la page de connexion, pas seulement le code HTTP) : 6 sondes à 10 s, au moins 5 réussies **et** la dernière réussie. Une version refusée est mise sur liste noire, pour ne pas boucler entre déploiement et retour arrière.
- **Accès à Docker par un proxy sur réseau interne** : l'agent n'a jamais le socket Docker. Le proxy autorise la création et le démarrage de conteneurs (nécessaires à `compose up`), mais pas `exec` ni `build`. Risque résiduel accepté pour une plateforme de démonstration. En production : un orchestrateur avec un contrôle d'admission vérifiant les signatures.
- **Parcours synthétique plutôt que des sondes seules** : une sonde vérifie qu'une page répond ; le parcours vérifie qu'un utilisateur peut **se connecter, lire et envoyer** un e-mail. C'est lui qui définit le SLI du SLO à 99 %. Les alertes de budget d'erreur suivent la méthode multi-fenêtres du *Site Reliability Workbook* : elles réagissent vite à une panne franche (2 % du budget en 1 h), sans réveiller pour une erreur isolée.
- **Apdex par étape** : un score unique masquerait une étape lente. Le seuil T = 0,5 s correspond aux mesures de référence (0,3–0,45 s par étape au repos).
- **Anomalies par référence dynamique, en plus des seuils fixes** : un seuil fixe (latence > 1 s) ne voit pas une dérive de 0,2 à 0,8 s, ni un trafic anormalement bas. Le score z compare à l'heure qui précède, **décalée de 15 min** pour qu'une anomalie ne contamine pas sa propre référence. Un plancher d'écart-type évite les faux positifs sur un trafic constant. `predict_linear` annonce la saturation (disque, mémoire, tas Java) avant qu'elle n'arrive ; elle ne réagit qu'au-delà d'un taux d'occupation réel, pour ignorer la montée normale au démarrage.
- **Issues GitHub pour les alertes critical seulement** : un incident a besoin d'un endroit où consigner le diagnostic et les actions, et d'un second canal indépendant du serveur mail surveillé. Les warnings restent dans les e-mails pour ne pas noyer les issues. L'empreinte de l'alerte est écrite dans l'issue : le webhook est sans état et retrouve l'issue après un redémarrage.
- **Tests de la plateforme elle-même** : les règles d'alerte, le routage et les scripts de décision (gate, agent, webhook) sont du code. Un défaut y rend la plateforme aveugle sans bruit, ce qu'ont montré les phases 5 et 10. Le job « Tests » est donc un check obligatoire, au même titre que la security gate.
