<div align="center">

# Plateforme intégrée DevSecOps et observabilité pour un webmail

### Rapport de synthèse technique

**Adam Mabrouk** — Polytechnicien — Décembre 2026

Rapport complet (annexe) : [rapport.md](rapport.md) · Dépôt : [github.com/Adam-Mabrouk/devsecops-webmail](https://github.com/Adam-Mabrouk/devsecops-webmail)

</div>

<!-- saut-de-page -->

## Sommaire

<!-- sommaire -->
- [1. Résumé du projet et architecture](#1-résumé-du-projet-et-architecture)
- [2. Chaîne CI/CD de sécurité](#2-chaîne-cicd-de-sécurité)
- [3. DAST avec OWASP ZAP](#3-dast-avec-owasp-zap)
- [4. Gestion des vulnérabilités et lien avec l'observabilité](#4-gestion-des-vulnérabilités-et-lien-avec-lobservabilité)
- [5. Observabilité](#5-observabilité)
- [6. Déploiement continu](#6-déploiement-continu)
- [7. Tests de charge et optimisation](#7-tests-de-charge-et-optimisation)
- [8. Scénario de validation](#8-scénario-de-validation)
- [9. Problèmes rencontrés et solutions](#9-problèmes-rencontrés-et-solutions)
- [10. Console DevSecOps (bonus)](#10-console-devsecops-bonus)
- [11. Limites et perspectives](#11-limites-et-perspectives)
- [Annexe — Matrice de conformité condensée](#annexe--matrice-de-conformité-condensée)
<!-- /sommaire -->

<!-- saut-de-page -->

## 1. Résumé du projet et architecture

**Objectif.** Une seule plateforme qui sécurise la chaîne CI/CD du webmail Roundcube (SAST, SCA, secrets, DAST, politique de blocage) et qui supervise l'application déployée (métriques, logs, traces, tableaux de bord, alertes, tests de charge). Tout tourne en local avec Docker Compose ; le code et la CI sont sur GitHub (dépôt public, `main` protégée).

```mermaid
flowchart LR
    dev([Développeur]) -->|push, PR| CI
    subgraph CI["1 · CI/CD : GitHub Actions"]
        direction TB
        sec["security.yml<br/>Gitleaks · Semgrep<br/>Trivy · Tests · gate"] --> dast["deploy-dast.yml<br/>OWASP ZAP · gate DAST"] --> pub["publication.yml<br/>image signée cosign"]
    end
    subgraph DEP["2 · Livraison"]
        direction TB
        ghcr[(ghcr.io)] --> agent["Agent en mode pull<br/>signature · sondes<br/>retour arrière"]
    end
    subgraph PROD["3 · Production"]
        direction TB
        tr[Traefik :8080] --> rc[Roundcube] --> pg[(PostgreSQL)]
        rc --> gm[GreenMail<br/>SMTP · IMAP]
    end
    subgraph OBS["4 · Observabilité"]
        direction TB
        sig["Prometheus · Loki<br/>Tempo"] --> graf[Grafana]
        sig --> am[Alertmanager]
    end
    subgraph VULN["5 · Vulnérabilités"]
        direction TB
        dd[(DefectDojo)] --> exp[security-exporter]
    end
    CI -->|image analysée| DEP -->|déploie| PROD
    PROD -->|métriques · logs · traces| OBS
    CI -.->|rapports| VULN
    VULN -->|vulnérabilités = métriques| OBS
    OBS -.->|e-mail alertes@| PROD
    OBS -.->|issue « incident »| CI
```

**Résultat en chiffres.**

| Élément | Valeur |
|---|---|
| Piles Docker Compose / conteneurs | 4 / 28 |
| Workflows GitHub Actions / checks obligatoires sur `main` | 3 / 3 (« Security gate », « Security gate DAST (ZAP) », « Tests ») |
| Vulnérabilités de l'image : avant → après durcissement | 3 010 → 770 (−74 %), 0 corrigeable restante |
| Capacité utile sous charge : avant → après optimisation | 4,0 → 7,4 parcours/s (+85 %) |
| Règles d'alerte / runbooks / tableaux de bord générés | 30 / 30 / 5 |
| Push sur `main` → production (image signée, sondes 6/6) | 9 min 15 s |
| Exigences du cahier des charges couvertes | 44 sur 45 (le support de diapositives reste hors dépôt) |

Les deux moitiés partagent le même réseau, le même Prometheus, le même Grafana et le même Alertmanager ; DefectDojo et son exporter font de chaque vulnérabilité une métrique, comme une latence.


| Outil | Version | Rôle | Justification (alternative écartée) |
|---|---|---|---|
| Roundcube | 1.7.7 | Application cible | Webmail PHP réel, avec de vraies CVE (DVWA : pas réaliste) |
| Traefik | v3.8.0 | Reverse proxy | Métriques, traces et logs JSON sans toucher à Roundcube (Nginx libre : ni histogrammes ni traces) |
| PostgreSQL / GreenMail | 17.12 / 2.1.16 | Base, SMTP + IMAP | Serveurs observables ; MailHog n'a pas d'IMAP |
| GitHub Actions | — | CI/CD | SARIF dans l'onglet Security, checks obligatoires (Jenkins : serveur de plus) |
| Gitleaks | 8.30.1 | Secrets | Historique de toutes les branches, règles maison (detect-secrets : pas d'historique) |
| Semgrep | 1.188.0 | SAST | Règles YAML testables, PHP (CodeQL ne gère pas PHP) |
| Trivy | 0.77.0 | SCA, Dockerfile, image | Un outil pour les trois, SARIF (Dependency-Check ne voit pas les paquets de l'image) |
| OWASP ZAP | 2.17.1 | DAST | Plan versionné (Automation Framework), scan authentifié (Burp Pro : payant) |
| DefectDojo | 3.5.400 | Gestion des vulnérabilités | Déduplication, historique, acceptations datées (Dependency-Track : SBOM seulement) |
| Prometheus + exporters | v3.16.0 | Métriques | PromQL, règles testées par `promtool` (Zabbix : orienté hôtes) |
| Loki + Alloy | 3.7.11 / v1.22.0 | Logs | Léger, règles LogQL → Prometheus (Promtail : fin de vie) |
| OTel Collector + Tempo | 0.166.0 / 2.10.10 | Traces | OTLP standard, graphe de services (Jaeger : interface séparée) |
| Grafana / Alertmanager | 13.3.2 / v0.35.1 | Tableaux, alertes | Tableaux générés par code ; regroupement, inhibitions |
| k6 | 2.4.0 | Charge, parcours synthétique | Scénario JS versionné, remote write (JMeter : XML lourd) |
| cosign + ghcr.io | v3.1.6 | Livraison | Signature sans clé liée au workflow de `main` |

Toutes les images sont épinglées par version (et par empreinte dans les workflows) ; un test refuse `latest`. Seul le webmail (8080) est publié ; les interfaces d'administration écoutent sur `127.0.0.1`.

## 2. Chaîne CI/CD de sécurité

### 2.1 Workflows et déclencheurs

| Workflow | Déclencheurs | Contenu |
|---|---|---|
| `security.yml` | `push` (toute branche), `pull_request` vers `main`, chaque lundi 6 h, manuel | Gitleaks, Semgrep, Trivy fs, build + Trivy image, job « Tests », **security gate** |
| `deploy-dast.yml` | `workflow_run` de « Sécurité » réussi sur `main`, `pull_request` | Pile démarrée dans le runner, ZAP, **gate DAST**, smoke k6 |
| `publication.yml` | `workflow_run` de la DAST réussie sur `main` | Image analysée poussée sur ghcr.io et signée |

Les quatre analyses publient JSON + SARIF sans jamais échouer elles-mêmes : la décision est prise à un seul endroit, la gate. Actions épinglées par SHA, images d'outils par empreinte ; Trivy lancé depuis son image (tags de `trivy-action` compromis en mars 2026).

### 2.2 Outils

| Outil | Configuration du projet | Ce qu'il a trouvé |
|---|---|---|
| Gitleaks | `fetch-depth: 0`, toutes les branches ; règle `roundcube-des-key` | Secret factice de la PR #3 ; clé d'API du plugin de démo ; **la valeur recopiée dans une version du rapport** (PR #4 bloquée) |
| Semgrep | `p/php`, `p/owasp-top-ten`, `p/secrets` + 4 règles Roundcube testées par `semgrep --test` | Injection SQL du plugin de démo (CWE-89, CVSS 9.0) ; analyse XML non sûre dans **mes propres scripts**, deux fois |
| Trivy fs | Dépendances et Dockerfile | `DS-0002` (image en root) → corrigé ; `pyyaml==5.3.1` de la démo (CVE-2020-14343) |
| Trivy image | Paquets de l'image construite | 3 010 vulnérabilités sur l'image officielle (voir 2.5) |

Le code amont de Roundcube (2 249 fichiers) est analysé à titre informatif : 45 résultats, dont 23 faux positifs dans un script CLI et 10 usages de l'en-tête `Host`, corrigés par `trusted_host_patterns`. Seul le code du projet est bloquant.

Extrait de la règle maison (`security/semgrep/regles/roundcube-php.yml`) :

```yaml
  - id: roundcube-sqli-entree-utilisateur
    severity: ERROR
    metadata:
      cwe: ["CWE-89: Improper Neutralization of Special Elements used in an SQL Command"]
      security-severity: "9.0"
    mode: taint
    pattern-sources:
      - pattern: rcube_utils::get_input_value(...)
      # … get_input_string, $_GET, $_POST, $_REQUEST, $_COOKIE ; nettoyeurs : quote, intval
    pattern-sinks:
      - patterns:
          - pattern-inside: $DB->query($Q, ...)
          - pattern: $Q
```

### 2.3 Security gate et `policy.yml`

`scripts/security_gate.py` ramène chaque outil à une échelle commune (CVSS `security-severity` pour Semgrep, sévérité Trivy, **tout secret = Critical**), applique la politique, écrit le Job Summary et les métriques `security_findings{severity,tool}`. Elle est **fail-closed** : un rapport manquant bloque, car un outil en panne n'est pas un outil qui n'a rien trouvé.

```yaml
seuils:
  critical:
    max: 0          # au-delà : blocage
    action: bloquer
  high:
    max: 3
    action: bloquer
  medium:
    action: avertir
# …
  dast:
    outils: [zap]
    seuils:
      high: {max: 0, action: bloquer}
```

### 2.4 Exceptions datées

Une CVE sans correctif ne peut pas être corrigée par l'équipe : elle passe par une **décision écrite** dans `security/exceptions.yml`, relue en PR. Durée maximale par sévérité : Critical 30 j, High 90 j, Medium 180 j ; **jamais** pour un secret. Une exception expirée, trop longue ou incomplète est refusée et le résultat redevient bloquant ; l'exécution du lundi le détecte sans commit.

```yaml
- reference: libxml2-critique
  ids: [CVE-2026-6653]
  outils: [trivy-image]
  composants: [libxml2]
  justification: >-
    Déni de service (use-after-free) sur un XML malveillant. […] Atteignable :
    PHP (dom, xml) analyse le HTML des e-mails reçus avec libxml2. […]
  accepte_par: Adam Mabrouk (responsable sécurité du projet)
  date: 2026-12-04
  expiration: 2027-01-03
```

Registre : 93 CVE Critical/High regroupées en 8 exceptions selon leur exposition réelle, plus `csp-roundcube` (ZAP, jusqu'au 2027-06-02). Tests de la gate sur les rapports réels : registre en vigueur → autorisée ; même registre au 2027-01-10 → bloquée (exception expirée) ; exception Critical de 179 jours, exception sur un secret, exception sans responsable → bloquées.

### 2.5 Protection de `main` et résultats

| Réglage (`branches/main/protection`) | Effet |
|---|---|
| PR obligatoire, 3 checks exigés, venant de l'app GitHub Actions | Aucun autre outil ne peut publier un faux statut vert |
| `strict: true` | La gate a analysé exactement ce qui sera fusionné |
| `enforce_admins: true` ; poussée forcée et suppression interdites | La règle s'applique aussi au propriétaire |

| Image | Total | Critical | High | Corrigeables |
|---|---:|---:|---:|---:|
| `roundcube/roundcubemail:1.7.7-apache` + configuration | 3 010 | 4 | 285 | 39 (dont 6 High OpenSSL) |
| Image durcie du projet (mises à jour, sans compilateur, sans root) | **770 (−74 %)** | **1** | **92** | **0** |

Sans ce durcissement, la gate aurait bloqué : 6 High OpenSSL corrigeables + 1 High Dockerfile = 7 > 3. Les 3 Critical du noyau (`linux-libc-dev`) étaient des faux positifs en conteneur, supprimés avec la chaîne de compilation. Image sans root vérifiée : `USER 33:33`, `CapEff: 0`, `NoNewPrivs: 1`.

![Fusion bloquée](captures/21-github-pr-fusion-bloquee.png)
*Capture 21 — PR #21 (plugin vulnérable) : « Merging is blocked », check obligatoire « Security gate (politique de blocage) » en échec, bouton de fusion désactivé.*

## 3. DAST avec OWASP ZAP

**Plan** (`security/zap/automation.yaml`) : baseline passif sans session (2 min), puis exploration authentifiée (3 min) et scan actif limité (10 min, 1 min par règle), rapports HTML, JSON, XML et SARIF. Déconnexion et actions destructives (`delete`, `purge`, `expunge`) exclues. Toutes les requêtes portent le User-Agent `OWASP-ZAP-DAST`, pour isoler l'attaque dans Loki.

**Problème : l'authentification native de ZAP échouait à 100 %.** Roundcube protège son formulaire par un jeton CSRF `_token` lié à la session.

| Piste (30 min au plus, une à la fois) | Constat |
|---|---|
| Méthode *browser-based* + étapes explicites (`#rcmloginuser`…) | Le jeton est lu, mais `insight.auth.failure` reste à 100 % |
| Variable `${ZAP_CIBLE}` dans l'URL de vérification | **Cause n° 1** : non substituée par ZAP ; URL écrite par `sed` |
| Gestion de session *autodetect* (par en-tête) | Forcée à `cookie` ; échec persistant |

**Solution retenue (plan B).** `scripts/zap_session.py` se connecte comme un navigateur : GET de la page, lecture de `_token`, POST des identifiants, contrôle du lien de déconnexion. Le cookie `roundcube_sessid` + `roundcube_sessauth` est passé à ZAP par variable d'environnement (jamais écrit sur disque) et injecté par une règle `replacer` **après** le baseline. Après le scan, `zap_session.py --verifier` contrôle que la session est toujours ouverte : sinon le job échoue, car un scan « authentifié » déconnecté donnerait un faux vert.

| Alerte ZAP | Avant | Verdict | Après |
|---|---|---|---|
| CSP absente (10038) | Medium | Vrai : aucune défense en profondeur contre le XSS | Corrigé (en-tête Traefik) |
| CSP avec `unsafe-eval`, `unsafe-inline` (10055) | — | Imposé par Roundcube (sans `unsafe-eval`, liste des messages vide) | 3 Medium acceptés jusqu'au 2027-06-02 |
| Cookie sans SameSite (10054) | Low | Vrai | Corrigé (`Strict`) |
| Bannière Apache (10009) | Low | Vrai | Corrigé (`ServerTokens Prod`) |
| Horodatages Unix (10096) | Low | Faux positif (paramètres de cache) | Conservé, sans action |
| **High** (injection SQL, XSS, traversée, SSRF…) | **0** | Rien de confirmé par le scan actif | **0** |

Gate DAST (profil `dast`, check obligatoire depuis la phase 11) : **autorisée**. L'attaque est visible dans la plateforme : ~2 000 requêtes/min dans Loki, 2 573 connexions échouées qui déclenchent l'alerte `ForceBruteConnexion`, p95 portée à 440 ms, 0 % de 5xx, disponibilité 100 %.

![Attaque ZAP dans Loki](captures/24-grafana-loki-attaque-zap.png)
*Capture 24 — Grafana Explore (Loki) : requêtes de ZAP vues par Traefik, par minute et par code de statut. Baseline et exploration, puis scan actif (401 des connexions forcées, 404 des chemins devinés).*

## 4. Gestion des vulnérabilités et lien avec l'observabilité

| Composant | Rôle |
|---|---|
| DefectDojo 3.5.400 (`docker-compose.security.yml`) | Produit « Webmail Roundcube », un engagement par pipeline, un test par outil ; `127.0.0.1:8081`, secrets dans `.env`, ≈ 1,4 Gio |
| `defectdojo-sync` (toutes les 5 min) | Importe chaque nouvelle exécution de `main` (`reimport-scan`) : déduplication, clôture des disparues, réactivation des revenues ; exceptions → acceptations de risque datées |
| `security-exporter` | Lit DefectDojo (compte non admin), `exceptions.yml` et l'API GitHub ; publie `security_findings{severity,tool}`, `security_pipeline_status{workflow}`, échéances des exceptions |
| Règles Prometheus | `VulnerabiliteCritique`, `ExceptionSecuriteExpireBientot` (J-7), `SourceSecuriteInjoignable` (15 min), `SynchronisationDefectDojoEnRetard` |

```yaml
      - alert: VulnerabiliteCritique
        expr: sum by (tool) (security_findings{severity="critical"}) > 0
        for: 0m
        labels:
          severity: critical
          domaine: securite
```

**Chronologie mesurée** (phase 9, dépendance `pyyaml==5.3.1` poussée sur une branche jamais fusionnée) :

| Heure (UTC) | Étape |
|---|---|
| 22:08:48 | `git push` |
| 22:10:47 | Trivy fs : 1 Critical ; **gate bloquée** |
| 22:11:09 | Import DefectDojo : « nouveaux 1 » |
| 22:12:43 | `VulnerabiliteCritique` active (tool = trivy-fs) |
| 22:12:58 | **E-mail reçu** dans `alertes@` — 4 min 10 s après le push |
| 22:16:31 → 22:17:58 | Réimport de `main` : CVE clôturée, alerte résolue, e-mail `[RÉSOLU]` |

Problème rencontré : DefectDojo classait en **High** ce que la gate comptait **Critical** (son analyseur Semgrep convertit ERROR en High, celui de Gitleaks met tout secret en High) ; l'alerte ne serait pas partie. `sync_defectdojo.py` réécrit désormais les sévérités selon `policy.yml`. État de `main` : 0 Critical et 0 High actives, 96 vulnérabilités couvertes par une exception, mêmes chiffres que la gate.

![Tableau de bord Sécurité](captures/33-dashboard-securite-defectdojo.png)
*Capture 33 — Tableau de bord Sécurité alimenté par DefectDojo : alerte VulnerabiliteCritique en cours (trivy-fs), répartition par outil, exceptions (9 actives) et statut des pipelines de `main`.*

![E-mail d'alerte](captures/34-mail-vulnerabilite-critique.png)
*Capture 34 — E-mail « Nouvelle vulnérabilité critique » reçu dans la boîte `alertes@`, lu dans Roundcube lui-même, avec les liens vers DefectDojo et le tableau de bord.*

## 5. Observabilité

### 5.1 Métriques, logs, traces, tableaux de bord

| Signal | Chaîne | Points notables |
|---|---|---|
| Métriques | Traefik, node_exporter, cAdvisor, blackbox, JMX GreenMail, k6, exporter sécurité → Prometheus | 24 cibles UP ; sondes de **contenu** (formulaire présent, pas de page d'erreur), IMAP `CAPABILITY`, SMTP `EHLO` |
| Logs | Alloy (via `docker-socket-proxy` en lecture seule) → Loki | Logs d'accès JSON de Traefik avec `TraceId` ; connexions Roundcube réussies/échouées par IP |
| Traces | Traefik → OTel Collector → Tempo | Graphe `user → traefik → roundcube` ; log → trace → logs en un clic |
| Tableaux | 5 tableaux générés par `generer_dashboards.py` | Infrastructure, Application, Sécurité, Tests de charge, Expérience utilisateur ; un test vérifie que les JSON correspondent au générateur |

![Trace Tempo](captures/03-grafana-tempo-trace.png)
*Capture 3 — Trace d'une requête dans Tempo, retrouvée depuis son log d'accès (même `trace_id`) : span serveur Traefik puis span client vers Roundcube.*

### 5.2 Alerting et incidents

30 alertes : seuils fixes (CPU > 80 %, RAM > 85 %, p95 > 1 s, 5xx > 5 %, webmail indisponible, force brute > 10 échecs en 5 min par IP via une règle d'enregistrement Loki), SLO, anomalies, sécurité. Toutes ont un test `promtool` et un **runbook** (`docs/runbooks/`, 30 fichiers) lié dans l'e-mail. Les alertes critical ouvrent aussi une **issue GitHub** (webhook `incidents-github`), commentée et fermée à la résolution : un second canal indépendant du serveur mail surveillé.

```yaml
      - alert: WebmailIndisponible
        expr: avg_over_time(probe_success{job="blackbox-http", cible="Webmail (via Traefik)"}[5m]) < 0.8
        for: 30s
        labels:
          severity: critical
          domaine: application
```

La proportion de réussite sur 5 min remplace un simple `for: 1m`, qu'une sonde qui oscille remettait à zéro (§ 7).

| Incident provoqué | Première notification | Délai |
|---|---|---:|
| Force brute (15 mots de passe faux) | e-mail | 1 min 00 s |
| Roundcube arrêté | e-mail (phase 5) ; issue `TraefikAucunServeurSain` (phase 10 bis) | 1 min 42 s ; 1 min 49 s |
| Push d'une dépendance critique | e-mail `VulnerabiliteCritique` | 4 min 10 s |
| Version cassée déployée | retour arrière automatique | 2 min 57 s |

![Issue d'incident](captures/64-github-issue-incident.png)
*Capture 64 — Issue #16 ouverte par Alertmanager : description, runbook, tableau de bord, règle ; commentaire de résolution (5 min 15 s) et fermeture automatique.*

### 5.3 Expérience utilisateur

Un parcours k6 tourne **chaque minute** avec un compte dédié : connexion, boîte de réception, ouverture du dernier e-mail, envoi d'un e-mail. Chaque étape est classée Apdex (T = 0,5 s ; une étape jamais atteinte compte comme un échec). SLI = parcours complets réussis ; **SLO 99 % sur 30 jours** (budget ≈ 432 parcours), surveillé par deux alertes multi-fenêtres (14,4× sur 1 h et 5 min ; 6× sur 6 h et 30 min).

Défaut trouvé par la démonstration : la sortie remote write de k6 n'envoie que les séries qui reçoivent un échantillon ; les catégories à 0 devenaient périmées, l'Apdex se vidait et l'alerte de budget basculait (issues #13 et #17). Correction : +0 à chaque parcours, règles qui comptent 0 pour une catégorie absente, test de non-régression.

![Expérience utilisateur](captures/60-dashboard-experience-utilisateur.png)
*Capture 60 — Tableau « Expérience utilisateur » : une panne fait chuter l'Apdex sur 1 h à 0,79 et consomme le budget d'erreur (jusqu'à 74× sur 5 min).*

### 5.4 Détection d'anomalies

| Méthode | Règle | Exemple |
|---|---|---|
| Écart à la normale | Score z du trafic, de la p95 et des échecs de connexion, référence = heure précédente **décalée de 15 min** | Sans ce décalage, une anomalie entrait dans sa propre référence et z retombait sous 3 |
| Même heure | Comparaison avec J-1 et S-1 | Trafic triplé |
| Prévision | `predict_linear` : disque (24 h), mémoire des conteneurs et de l'hôte (2 h), tas Java (1 h) | Fuite mémoire, disque qui se remplit |
| Distribuée | Échecs de connexion toutes IP confondues | Force brute sur 30 adresses, invisible au seuil par IP |

![Anomalies](captures/61-dashboard-application-anomalies.png)
*Capture 61 — Trafic face à « normale ± 3σ » et scores z : le pic de latence de la panne atteint z = 157.*

## 6. Déploiement continu

| Étape | Mécanisme |
|---|---|
| Promotion, pas reconstruction | `publication.yml` publie **l'archive que Trivy a analysée** (artefact), après avoir vérifié que la DAST et « Sécurité » portent sur le même commit ; tags `:<SHA>` et `:main` sur ghcr.io |
| Signature | `cosign sign` sans clé (Sigstore) : certificat émis pour l'identité OIDC de `publication.yml@refs/heads/main` |
| Agent en mode pull | `deploiement/agent.py` lit l'empreinte de `:main` toutes les 60 s ; aucun port entrant (un runner auto-hébergé exécuterait le code des PR d'un dépôt public) |
| Contrôles | `cosign verify` avec identité exacte ; `compose up --no-deps --wait roundcube` ; jugement par les **sondes de la supervision** (5/6, dont la dernière) |
| Retour arrière | Sondes en échec → version précédente redéployée, version refusée mise sur liste noire, alerte `DeploiementAnnule`, annotation Grafana |

Mesures du 7 décembre : push sur `main` → production en **9 min 15 s** (Sécurité 2 min, DAST 4 min 27 s, publication 1 min 19 s, agent 1 min 24 s). Une image volontairement cassée **mais correctement signée** a été déployée : sondes 0/6, retour à la version saine en 2 min 57 s. La signature prouve l'origine, pas la santé.

![Annotations de déploiement](captures/59-dashboard-application-disponibilite-annotations.png)
*Capture 59 — Sondes du tableau Application et annotations de déploiement (violet) : déploiement réussi, version cassée (sonde de contenu au rouge, puis retour arrière), puis panne provoquée.*

## 7. Tests de charge et optimisation

Scénario k6 : connexion, boîte, ouverture, envoi. Profils `smoke`, `charge` (20 VU), `stress` (paliers de 2 min de 20 à 200 VU), `pic`, `stresscourt`. Objectifs : p95 < 800 ms, erreurs < 1 %, checks > 99 %.

**Causes mesurées de l'effondrement** (premier stress, rupture entre 40 et 60 VU) :

| Constat | Mesure |
|---|---|
| GreenMail sature le premier | 1 cœur sur 8 : tas Java automatique de 192 Mio et ramasse-miettes Serial (un thread) ; boîte partagée jamais vidée (409 → 893 e-mails) |
| Apache > PostgreSQL | 150 processus Apache pour `max_connections` = 100 : **136 391** refus « too many clients » |
| Panne silencieuse | Roundcube renvoie sa page d'erreur de base en **HTTP 200** : 0 % de 5xx pour Traefik, seuls les checks k6 (53 %) le voient |

**Corrections** : `MaxRequestWorkers` 80 (≤ 97 connexions utilisables) ; JVM GreenMail `-Xmx640m -XX:+UseG1GC`, limite 1 Gio ; boîte allégée à chaque palier.

| Même profil `stress` | Avant | Après |
|---|---:|---:|
| Point de rupture | 60 VU | **80 VU** |
| Capacité utile (parcours complets/s) | 4,0 à 40 VU | **7,4 à 80 VU (+85 %)** |
| p95 à 60 VU | 12 266 ms | **412 ms** |
| Débit à 60 VU | 15,6 req/s | **54,1 req/s** |
| Échecs fonctionnels de 20 à 100 VU | 20 472 | **0** |
| Refus PostgreSQL | 136 391 | **0** |
| E-mails envoyés | 1 059 | **3 240** |

Goulot restant : GreenMail, deux fois plus loin. L'exporter JMX ajouté le prouve : tas à 639 Mio sur 640 à 130 VU, 96 à 98 % du temps en ramasse-miettes, puis `OutOfMemoryError`. La mémoire suit la **concurrence IMAP**, pas la taille de la boîte.

![k6 avant et après](captures/46-k6-avant-apres-charge-reponse.png)
*Capture 46 — Tableau « Tests de charge k6 », avant (gauche) et après (droite), même profil : 3 252 e-mails envoyés au lieu de 1 065. À droite, les 503 de Traefik après la chute de GreenMail à 130 VU.*

**Angles morts de l'alerting révélés par le stress, puis corrigés et testés :**

| Angle mort | Correction | Preuve (`stresscourt`, 130 VU) |
|---|---|---|
| Page d'erreur en HTTP 200 : sonde HTTP verte | Sonde de contenu + `WebmailPageErreur` | Reproduit par 100 connexions `pg_sleep` : alerte en 1 min |
| `TauxErreurs5xxEleve` muette à 99 % d'échecs : les 503 de Traefik « sans serveur sain » ne sont attribués à aucun service | Taux mesuré au point d'entrée ; alerte `TraefikAucunServeurSain` | Active 2 min 06 s après le début du palier |
| Sondes qui oscillent : chaque succès remet `for: 1m` à zéro | Proportion de réussite sur 5 min (`< 0.8`) | `WebmailIndisponible`, `WebmailPageErreur` actives |
| Fausse force brute pendant une panne IMAP (chaque connexion échoue) | Inhibition par `ImapEnEchecRecent` (fenêtre 7 min, 5 min trop courte de 20 s au premier essai) | `ForceBruteConnexion` *suppressed*, 0 e-mail |

![JVM GreenMail](captures/54-k6-jvm-greenmail.png)
*Capture 54 — Tas Java de GreenMail jusqu'à 639 Mio sur 640, puis 95 % du temps en « G1 Old Generation » ; les métriques JVM s'interrompent pendant la tempête de ramasse-miettes.*

## 8. Scénario de validation

Joué en une seule séquence le 7 décembre 2026 avec `scripts/demo_soutenance.py` (**15 min 01 s**), sur un vrai plugin Roundcube `annuaire_demo` marqué `DEMO VULNERABLE` : injection SQL (exploitation vérifiée : `test@` lit un contact privé d'`alertes@`) et clé d'API codée en dur.

| # | Étape du cahier des charges | Résultat obtenu |
|---|---|---|
| 1 | Introduire une vulnérabilité | Plugin vulnérable sur la branche `demo-vulnerabilite` |
| 2 | Commit | Push, PR #21 |
| 3 | Pipeline déclenchée | `security.yml` sur `pull_request`, 2 min 41 s |
| 4 | SAST | Semgrep `roundcube-sqli-entree-utilisateur`, ligne 43 ; Gitleaks `generic-api-key`, ligne 25 |
| 5 | Classification | 2 Critical (CVSS 9.0 ; secret), mêmes sévérités dans DefectDojo |
| 6 | Rapport + blocage | Job Summary, SARIF, gate rouge, fusion `BLOCKED` ; e-mail `VulnerabiliteCritique` |
| 7 | Déploiement de test | Clé révoquée, branche supprimée, correction PR #22 verte ; pile dans le runner puis agent (sondes 6/6) |
| 8 | DAST ZAP | « Déploiement et DAST » 4 min 45 s, gate DAST autorisée |
| 9 | Charge k6 | 20 VU : p95 399 ms, p99 616 ms, 0 % d'erreurs |
| 10 | CPU, RAM, temps de réponse dans Grafana | 28 conteneurs : 3,6 Gio (24 % de la VM Docker), CPU max 61 % des 8 cœurs |

La correction passe par une **branche neuve** : Gitleaks analysant toutes les branches, un correctif sur la branche fautive laisserait la clé dans l'historique. C'est la procédure d'un vrai secret publié.

![Chaîne de main](captures/71-github-chaine-main.png)
*Capture 71 — Actions filtrées sur `main` : fusion de la PR #22 → Sécurité (2 min 18 s) → Déploiement et DAST (4 min 45 s) → Publication de l'image (1 min 15 s), enchaînés automatiquement.*

## 9. Problèmes rencontrés et solutions

| Problème | Cause | Solution |
|---|---|---|
| Authentification ZAP à 100 % d'échec | Jeton CSRF de session ; variable non substituée dans l'URL de vérification | Session ouverte par `zap_session.py`, cookie injecté, session vérifiée après le scan |
| Gate bloquée en permanence | CVE de l'image sans correctif | Image durcie (0 corrigeable) ; reste en exceptions datées et nominatives |
| PR de documentation bloquée (#4) | Le rapport recopiait le secret factice | Valeur retirée, branche recréée sans le commit (l'historique est analysé) |
| `main` rouge pendant une démo | Gitleaks voit la branche `demo-vulnerabilite` encore présente | Suppression de la branche avant toute exécution sur `main` ; garde-fou dans la console |
| Sévérités différentes gate / DefectDojo | Analyseurs DefectDojo (ERROR → High, secret → High) | Sévérités réécrites selon `policy.yml` |
| Disponibilité 100 % pendant un effondrement | Page d'erreur Roundcube en HTTP 200 | Sonde de contenu, `WebmailPageErreur` |
| 136 391 refus PostgreSQL | 150 processus Apache pour 100 connexions | `MaxRequestWorkers` 80 |
| GreenMail sature un cœur | Tas de 192 Mio, ramasse-miettes Serial | `-Xmx640m`, G1 ; JMX exporter pour le mesurer |
| Alerte 5xx muette à 99 % d'échecs | 503 de Traefik hors service | Taux au point d'entrée, `TraefikAucunServeurSain` |
| Apdex vide, alerte de budget instable | Séries k6 périmées | +0 à chaque parcours, test de non-régression |
| SARIF ZAP refusé par GitHub | URI `http` au lieu de `file` | `zap_sarif.py` : URL → chemin `dast/…` |
| Préparation de démo sur un ancien run | Run choisi par nom de branche | Run désigné par le SHA de tête de la PR |

## 10. Console DevSecOps (bonus)

`scripts/console.py` (Flask) : une console de soutenance en 7 étapes (architecture, analyses en direct, pipeline, DAST, déploiement, charge, sécurité observée), avec journaux en direct (SSE), bandeau « Prêt pour la démo », préparation et remise à zéro en un clic. Elle est sécurisée comme le reste :

| Mesure | Mise en œuvre |
|---|---|
| Exposition | `127.0.0.1` uniquement ; en-tête `Host` contrôlé (DNS rebinding) |
| Actions | Liste blanche de 8 actions sans paramètre ; commandes sans shell |
| Requêtes | Jeton anti-CSRF + contrôle d'`Origin` ; CSP stricte, aucun script en ligne |
| Concurrence, secrets | Un verrou par type d'action (HTTP 409) ; valeurs de `.env` et clé factice masquées |
| Contrôle | Elle passe Semgrep, Gitleaks et Trivy (0 résultat) ; 16 tests pytest en CI |

![Console](captures/81-console-analyse-bloquee.png)
*Capture 81 — Console, étape 2 : analyse en direct de la version vulnérable en 8 s, décision BLOQUÉ de la vraie gate, 2 CRITICAL avec fichier, ligne et CWE.*

## 11. Limites et perspectives

| Limite | Perspective |
|---|---|
| GreenMail, tout en mémoire, est le goulot et le canal des e-mails d'alerte | Postfix + Dovecot ; webhook Discord/Slack comme second canal pour toutes les sévérités |
| Tout sur un poste (k6 partage la machine ; hôte à 86 % de RAM) | Machines séparées ; Kubernetes + Argo CD avec contrôle d'admission cosign |
| Une campagne de stress de chaque côté, corrections appliquées ensemble | Répéter, isoler chaque correction ; PgBouncer |
| DAST ≈ 15 min, sans exploration AJAX | Full scan hebdomadaire |
| SLO 30 jours encore jeune ; sortie k6 remote write dépréciée | Mûrit avec le temps ; sortie OpenTelemetry de k6 |
| Agent de déploiement autorisé à créer des conteneurs (via proxy) | Runner dédié ou orchestrateur ; SBOM signé, secrets dans Vault |

<!-- saut-de-page -->

## Annexe — Matrice de conformité condensée

Détail des 45 exigences, fichiers de preuve et captures : [conformite.md](conformite.md).

| Bloc du cahier des charges | Exigences | Couvertes | Principales preuves |
|---|---:|---:|---|
| Objectif général et 7 capacités | 8 | 8 | 3 workflows enchaînés, agent, réseau commun |
| Application cible | 1 | 1 | `app/Dockerfile`, `docker-compose.app.yml` |
| Architecture : 3 blocs + déclenchement + intégration | 5 | 5 | `security.yml`, `deploy-dast.yml`, `observability/` |
| Besoins fonctionnels | 13 | 13 | ci-dessous |
| Scénario de validation | 10 | 10 | § 8, PR #21 et #22 |
| Livrables | 8 | 7 | Support de diapositives hors dépôt (🟡) |

| Besoin | Réalisation | État |
|---|---|:---:|
| Intégration au dépôt | GitHub Actions, SARIF, `main` protégée, issues d'incident, ghcr.io | ✅ |
| SAST | Semgrep + 4 règles Roundcube testées | ✅ |
| SCA | Trivy fs et image | ✅ |
| Secrets | Gitleaks, toutes les branches, règle `roundcube-des-key` | ✅ |
| DAST | ZAP baseline + authentifié, gate DAST obligatoire | ✅ |
| Gestion des vulnérabilités | DefectDojo, synchronisation 5 min, exceptions datées | ✅ |
| Règles de décision | `policy.yml` + gate ; agent : signature, sondes, retour arrière | ✅ |
| Supervision de l'infrastructure | node_exporter, cAdvisor, JVM, `predict_linear` | ✅ |
| Monitoring applicatif | Traefik RED, sondes de contenu, traces, Apdex, SLO | ✅ |
| Logs | Alloy → Loki, règle de force brute | ✅ |
| Tableaux de bord | 5 tableaux générés par code | ✅ |
| Alerting et incidents | 30 alertes testées, runbooks, e-mail + issue GitHub | ✅ |
| Environnement cohérent et automatisé | Un Prometheus, un Grafana, un Alertmanager pour les deux parties | ✅ |
