# Résultats

> Captures et résultats ajoutés au fil des phases.

## Phase 2 — Application

Vérifications effectuées après `docker compose -f docker-compose.app.yml up -d --build --wait` :

| Test | Résultat |
|---|---|
| État des conteneurs (`docker compose ps`) | `db`, `mailserver` et `roundcube` sont `healthy` |
| `GET http://localhost:8080/` | HTTP 200, page de connexion « Webmail DevSecOps » |
| Authentification IMAP avec le bon mot de passe | Acceptée |
| Authentification IMAP avec un mauvais mot de passe | Refusée |
| Envoi d'un mail en SMTP vers l'utilisateur de test | Distribué : `STATUS INBOX (MESSAGES 1)` |
| Connexion à Roundcube (formulaire + jeton CSRF) | HTTP 302 vers `_task=mail`, page « Boîte de réception » |
| Journal Roundcube | `Successful login for test@webmail.local` |
| Base PostgreSQL | 18 tables créées, utilisateur `test@webmail.local` enregistré |

## Phase 3 — Observabilité

Vérifications effectuées après démarrage des deux piles et génération de trafic : connexion à Roundcube, environ 50 requêtes et une page inexistante.

| Test | Résultat |
|---|---|
| Cibles Prometheus | **18/18 UP** |
| Sondes blackbox (`probe_success`) | 7/7 à 1 : Traefik, Roundcube, Loki `/ready`, Tempo `/ready`, SMTP, IMAP, PostgreSQL |
| Connexion à Roundcube via Traefik (http://localhost:8080) | HTTP 302 puis « Boîte de réception » |
| IP client vue par Roundcube | `from 172.30.0.10 (X-Forwarded-For: 172.30.0.1)` : IP réelle transmise par Traefik |
| En-têtes de réponse | `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: same-origin` ; `Server` et `X-Powered-By` absents |
| Métriques Traefik | `traefik_service_requests_total` ventilé par code (200, 302, 404) ; latence p95 ≈ 49 ms |
| cAdvisor | 15 services identifiés par leur nom compose |
| node-exporter | RAM de la VM WSL2 : 15,5 Gio |
| Tempo vers Prometheus | Séries `traces_spanmetrics_calls_total` présentes |
| Loki | Logs des 15 services ; logs d'accès Traefik avec `status` (200, 302, 404) et `trace_id` |
| Corrélation log vers trace | Le `trace_id` d'un log d'accès retrouve sa trace dans Tempo (2 spans `traefik` : `GET`, `ReverseProxy`) |
| Sources de données Grafana | Prometheus OK, Loki OK, Tempo OK ; Alertmanager joignable via le proxy Grafana (`/api/v2/status` : cluster `ready`) |

Problèmes rencontrés et corrigés :

| Problème | Cause | Correction |
|---|---|---|
| Alloy n'envoyait aucun log | `docker-socket-proxy` refusait `GET /networks` (403), utilisé par la découverte Docker | `NETWORKS=1` (lecture seule) |
| cAdvisor ne voyait aucun conteneur | Le module Docker de cAdvisor interroge aussi containerd par socket Unix, que le proxy ne relaie pas | Montage direct de `/var/run` en lecture seule (risque accepté, voir l'architecture) |
| Loki bloqué en 503 | Pause de la VM Docker : Loki s'est retiré de son « ring » | Redémarrage de Loki ; healthcheck Docker supprimé (image sans shell), remplacé par une sonde blackbox |

### Captures d'écran

Générées par `scripts/captures.py` (voir `configurations.md`).

**1. Cibles Prometheus** : les 18 cibles sont UP (application, infrastructure, sondes blackbox HTTP et TCP, pile d'observabilité).

![Cibles Prometheus](captures/01-prometheus-targets.png)

**2. Logs d'accès Traefik dans Loki** : requête `{service="traefik", log_type="access"}`. Une requête de navigation Roundcube (`GET /?_task=mail…`, statut 200) est dépliée ; la section « Liens » propose **Voir la trace**, construit à partir de la métadonnée `trace_id`.

![Logs d'accès dans Loki](captures/02-grafana-loki-logs-acces.png)

**3. Trace correspondante dans Tempo** : ouverte depuis le lien précédent (même `trace_id`). Span serveur `traefik GET`, puis span client `ReverseProxy` vers `roundcube`.

![Trace Tempo](captures/03-grafana-tempo-trace.png)

**4. Graphe de services** : `user → traefik → roundcube`, avec latence moyenne et débit par nœud. Roundcube n'est pas instrumenté : c'est un nœud virtuel, déduit de `peer.service` sur le span client de Traefik.

![Graphe de services](captures/04-grafana-service-graph.png)

Corrections faites pendant la réalisation des captures :

| Problème | Correction |
|---|---|
| Le graphe de services ne montrait que `user → traefik` | `transform/peer_service` dans l'OTel Collector (`peer.service` ← `server.address` sur les spans clients) |
| Un premier essai (ajouter `server.address` aux `peer_attributes` de Tempo) renommait le client racine en `localhost:8080` ou `traefik:80` | Annulé au profit de la règle du collecteur |

## Phase 4 — Tableaux de bord

Trafic généré pour la vérification :

- parcours Roundcube complets dans un navigateur (Playwright) ;
- une connexion échouée par parcours, depuis l'hôte (`172.30.0.1`) ;
- quatre connexions échouées depuis un conteneur jetable du réseau `webmail-net` (`172.30.0.17`, comptes `admin`, `root`, `test`, `postmaster`), pour vérifier la ventilation par IP.

Chaque requête des trois tableaux de bord a ensuite été exécutée sur Prometheus et Loki : **50 requêtes renvoient des données**, et les 7 requêtes de vulnérabilités et de pipeline sont vides, comme attendu (phases 6 à 9).

| Vérification | Résultat |
|---|---|
| Dossier Grafana | « DevSecOps Webmail » : Infrastructure, Application, Sécurité |
| État des services | 13 jobs Prometheus UP, 7 sondes UP |
| Conteneurs (cAdvisor) | 15 services : CPU, mémoire et réseau ; E/S disque pour 10 services |
| Trafic Traefik | Environ 1 req/s pendant les parcours ; latence p95 de 244 ms ; 0 % de 5xx |
| Connexions Roundcube | 15 réussies, 15 échouées sur l'heure (compteur Alloy) |
| Échecs par IP (Loki) | `172.30.0.1` : 12, `172.30.0.17` : 4 ; comptes visés : admin, test, postmaster, root |
| Vulnérabilités et pipeline | « Pas encore de données », fond neutre |

### Captures

**Infrastructure**

![Tableau de bord Infrastructure](captures/05-dashboard-infrastructure.png)

**Application**

![Tableau de bord Application](captures/06-dashboard-application.png)

**Sécurité**

![Tableau de bord Sécurité](captures/07-dashboard-securite.png)

Problèmes rencontrés et corrigés :

| Problème | Cause | Correction |
|---|---|---|
| Courbe des connexions à 0 alors que le total était à 8/9 | Intervalle `1m` placé dans `fieldConfig` au lieu du panneau : fenêtres `increase` trop courtes | `interval` au niveau du panneau |
| Une seule barre, sans nom, pour les échecs par IP | Loki renvoie les requêtes instantanées sous forme de tableau | `reduceOptions.values = true` (une barre par ligne) |
| « Pas encore de données » sur fond vert ou rouge | Couleur de base des seuils appliquée en l'absence de valeur | Base transparente, couleurs à partir de 0 |
| Noms des sondes illisibles (URL) | Le nom de la sonde était l'URL | Label `cible` dans `prometheus.yml` et taille de texte fixe |
| Taux de 4xx gonflé par le script | Déconnexion par GET sans jeton CSRF (403) et appels AJAX interrompus (499) | Clic sur le lien de déconnexion ; attente de fin des appels réseau |

## Phase 5 — Alerting

### Validation des règles

- `promtool check config` : 8 règles chargées. `amtool check-config` : route, inhibition, récepteur et modèle valides.
- `promtool test rules` : tous les cas passent : sonde, force brute (seuil par IP), CPU, conteneur arrêté, mise en veille de l'hôte sans fausse alerte, vulnérabilité critique.
- Ruler Loki : la règle `roundcube:connexions_echouees_5m:par_ip` est évaluée toutes les 30 s et la série arrive dans Prometheus.

### Démonstration des trois alertes (`python scripts/demo_alertes.py tout --captures --vider-boite`)

Horaires du dernier passage complet (heure locale) :

| Scénario | Action | Alerte dans Prometheus | E-mail d'alerte | E-mail de résolution |
|---|---|---|---|---|
| Force brute | 15 connexions échouées depuis 172.30.0.1 (13:31:28 → 13:31:46) | `ForceBruteConnexion` firing à 13:32:36 | 13:32:46 « [ALERTE CRITICAL] Force brute sur le webmail — roundcube — 172.30.0.1 » | 13:37 « [RÉSOLU] … », quand la fenêtre de 5 min se vide |
| CPU | Boucle infinie dans roundcube à partir de 13:31:46 (6 min) | `CpuConteneurEleve` firing à 13:35:32 (rate sur 2 min + `for: 2m`) | 13:36:02 « [ALERTE WARNING] CPU élevé sur un conteneur — roundcube » | 13:39 « [RÉSOLU] … » |
| Arrêt | `docker compose stop roundcube` à 13:39:05 | `WebmailIndisponible` firing à 13:40:46 | 13:40:47 « [ALERTE CRITICAL] Webmail indisponible — webmail » et « [ALERTE CRITICAL] Conteneur arrêté — roundcube » | Redémarrage à 13:41:35 → 13:42:49 « [RÉSOLU] » pour les deux |

Résultat : 8 e-mails dans la boîte `alertes@webmail.local`, soit une alerte et une résolution pour chacune des 4 alertes. Pendant l'arrêt, le taux de 5xx monte (Traefik répond 502), mais aucun e-mail « 5xx » n'est envoyé : l'alerte est inhibée par `WebmailIndisponible`.

### Captures

**Prometheus — page Alerts** (force brute et CPU en cours)

![Prometheus Alerts](captures/08-prometheus-alertes.png)

**Alertmanager** (groupes et annotations)

![Alertmanager](captures/09-alertmanager.png)

**Panneau « Alertes actives »** (tableau de bord Sécurité)

![Alertes actives](captures/10-dashboard-securite-alertes.png)

**E-mail d'alerte dans Roundcube** (boîte `alertes@webmail.local`)

![E-mail d'alerte](captures/11-mail-alerte.png)

**E-mail de résolution**

![E-mail de résolution](captures/12-mail-resolution.png)

Problèmes rencontrés et corrigés :

| Problème | Cause | Correction |
|---|---|---|
| Alerte CPU restée 3 min « en attente » au lieu de 2 | `rate[1m]` sur 4 échantillons cAdvisor : un échantillon manquant remettait le délai `for` à zéro | Fenêtre de 2 min ; boucle CPU de la démo portée à 6 min |
| 15 alertes « Conteneur arrêté » d'un coup, puis résolues une minute plus tard | Mise en veille de l'hôte : la VM Docker suspendue laisse toutes les valeurs `container_last_seen` en retard sur `time()` | Comparaison avec le conteneur vu le plus récemment, et non avec l'horloge ; test unitaire « mise en veille » |
| E-mail de résolution reçu des heures après | Minuteries d'Alertmanager figées pendant la veille de la machine | Le script de démo empêche la mise en veille (`SetThreadExecutionState`) |
| Premier relevé de la force brute à « 1 » au lieu de 15 | Délai d'ingestion des logs (Alloy → Loki) d'environ 30 s | Aucune : l'évaluation suivante (30 s plus tard) voit les 15 échecs |

## Phase 6 — Pipeline de sécurité

Exécution #1 de `security.yml` (push sur `phase-6-pipeline-securite`, commit `4890eaf`) : **5 jobs verts en 3 min 16 s** ; rejouée sur la pull request #1.

| Vérification | Résultat |
|---|---|
| actionlint sur le workflow | Aucune erreur |
| Tests des règles Semgrep (`semgrep --test`) | 4/4 règles validées (cas détectés et cas sûrs ignorés) |
| Règle Gitleaks `roundcube-des-key` | Détecte une clé en `.env` et en PHP ; ignore `changeme` et `${VAR}` ; 0 fuite sur les 8 commits du dépôt |
| Semgrep, code du projet | 41 fichiers, 0 résultat |
| Semgrep, code de Roundcube 1.7.7 | 2 249 fichiers, 45 résultats (7 High, 38 Medium), informatifs |
| Trivy fs | 1 High : `DS-0002` (image exécutée en root) |
| Trivy image d'origine | 3 010 CVE (4 Critical, 285 High), dont 39 corrigeables |
| Trivy image durcie | 770 CVE (1 Critical, 92 High), aucune corrigeable ; dépendances PHP : 0 |
| Image durcie dans la pile | Conteneurs `healthy`, connexion Roundcube réussie, modules PHP identiques |
| Gate, rapports réels | Autorisée : 0 Critical, 1 High (≤ 3), 0 Medium |
| Gate, image d'origine (test local) | **Bloquée** : 7 High (> 3), 18 Medium en avertissement |
| Gate, rapport Trivy fs supprimé (test local) | **Bloquée** : rapport manquant |
| Envoi SARIF vers l'onglet Security | Refusé (dépôt privé sans GitHub Advanced Security), étape non bloquante |

Analyse détaillée des vulnérabilités et captures 13 à 15 : voir [rapport.md](rapport.md#46-phase-6--pipeline-de-sécurité).

### Captures

Remplacées en phase 7 par de vraies captures des pages publiques : voir plus bas.

## Phase 7 — Politique de blocage

| Vérification | Résultat |
|---|---|
| Gitleaks, historique complet de toutes les branches | 0 fuite (configuration du projet et règles par défaut) |
| Valeurs du `.env` local dans l'historique | Aucune, hormis `DEFECTDOJO_URL` (URL locale, pas un secret) |
| Visibilité du dépôt | `PUBLIC` |
| Push direct sur `main` | Refusé (`GH006`) |
| Envoi SARIF | 4/4 « Analysis upload status is complete » ; 771 alertes sur `main` |
| Gate : 4 cas d'exception invalide (expirée, trop longue, secret, incomplète) | 4/4 bloquent |
| Roundcube sans root | `uid=33(www-data)`, `CapEff: 0`, `NoNewPrivs: 1` ; connexion, pièce jointe et envoi OK ; 7/7 sondes UP |
| Trivy fs après correction | 0 résultat (`DS-0002` corrigé) |
| PR #1 et PR #2 | Vertes, fusionnées (`ddcef4b`, `c216b2e`) |
| PR #3 (secret factice) | Gate en échec (1 Critical Gitleaks), `mergeStateStatus: BLOCKED`, fermée, branche supprimée |
| PR #4 (documentation) | Bloquée par Gitleaks : valeur du secret factice recopiée dans le rapport ; fermée, remplacée par la PR #5 |

Captures 13 à 19 et liste des captures à prendre avec un compte connecté : voir [rapport.md](rapport.md#47-phase-7--politique-de-blocage-et-gestion-des-risques).

### Captures

Vraies captures des pages publiques (13, 15 à 18) ; Job Summary réels (14, 19), onglet Security (20) et protection de `main` (22) pris connecté (`captures_github.py --connecte`).

![Exécution sur main](captures/13-github-actions-main.png)

![Job Summary sur main](captures/14-github-job-summary.png)

![Artefacts](captures/15-github-artefacts.png)

![Exécution bloquée](captures/16-github-run-bloque.png)

![Checks de la PR bloquée](captures/17-github-pr-bloquee-checks.png)

![Secret signalé dans la PR](captures/18-github-pr-secret-detecte.png)

![Job Summary bloqué](captures/19-github-job-summary-bloque.png)

![Code scanning](captures/20-github-security-code-scanning.png)

![Protection de main](captures/22-github-protection-main.png)

## Phase 8 — DAST

| Vérification | Résultat |
|---|---|
| `trusted_host_patterns` | `localhost`, `traefik`, `roundcube` conservés ; `attaquant.example` → `localhost` + `Specified host is not trusted` |
| Authentification native ZAP (browser-based) | `insight.auth.failure` = 100 % → plan B |
| `scripts/zap_session.py` | Connexion OK (302 + `roundcube_sessauth`), mauvais mot de passe → 401 refusé, session vérifiée |
| Scan local avant corrections | 0 High, 1 Medium, 3 Low, 5 Info |
| Scan local après corrections | 0 High, 3 Medium acceptés (`csp-roundcube`), 1 Low (faux positif), 6 Info ; session toujours ouverte en fin de scan |
| Gate DAST locale (`--profil dast`) | Autorisée (exit 0) |
| Gate DAST : High simulée / faux positif marqué / rapport absent | Bloque / ignoré / bloque |
| Requêtes d'attaque (fenêtre du scan) | ≈ 5 400 requêtes, dont 1 054 réponses 401 et 164 réponses 404 (1er essai) ; ≈ 2 000 requêtes/min au pic |
| Effet dans Grafana | ForceBruteConnexion déclenchée, 2 573 connexions échouées, 3 060 réponses 4xx, 4xx jusqu'à 48,7 %, p95 440 ms, 0 % de 5xx, disponibilité 100 % |
| Fonctionnement sous CSP | Liste, e-mail HTML, pièce jointe, rédaction, paramètres OK ; images distantes bloquées |
| Actions destructives et déconnexion | 0 requête de ZAP vers `logout`, `delete`, `purge`, `expunge`, `move` |
| Pipeline GitHub (PR #6) | « Déploiement et DAST » vert en ≈ 4 min 30 (ZAP code 0, session valide en fin de scan, gate autorisée) ; « Sécurité » vert |
| Envoi SARIF ZAP | 1er essai refusé (schéma `http`) ; après `zap_sarif.py` : « Analysis upload status is complete », 43 résultats |

### Captures

![Rapport ZAP avant corrections](captures/23-zap-rapport-avant-corrections.png)

![Attaque ZAP dans Loki](captures/24-grafana-loki-attaque-zap.png)

![Tableau de bord Sécurité pendant l'attaque](captures/25-dashboard-securite-attaque-zap.png)

![Tableau de bord Application pendant l'attaque](captures/26-dashboard-application-attaque-zap.png)

![Rapport ZAP après corrections](captures/29-zap-rapport-apres-corrections.png)

![Exécution DAST sur GitHub](captures/27-github-dast-execution.png)

![Job Summary de la gate DAST](captures/28-github-dast-job-summary.png)

![Alertes ZAP dans code scanning](captures/30-github-security-zap.png)

## Phase 9 — DefectDojo et métriques de sécurité

| Vérification | Résultat |
|---|---|
| RAM avant installation | 31,8 Go physiques, 6,5 Go libres ; 15,5 Gio alloués à Docker, 1,3 Gio utilisés |
| `docker compose -f docker-compose.security.yml up -d --wait` | 6 services sains + `initializer` terminé (code 0) en ≈ 1 min |
| Mémoire de DefectDojo | ≈ 1,4 Gio (uWSGI ≈ 880 Mio, worker ≈ 240 Mio, beat ≈ 180 Mio, PostgreSQL ≈ 85 Mio) ; exporter 19 Mio |
| Import de `main` (exécutions 47408999356 et 47431289480) | 2 engagements, 5 tests ; Trivy image 773 vulnérabilités, ZAP 10, Gitleaks / Semgrep / Trivy fs 0 |
| Réimport du même rapport | « inchangés 773 », aucun doublon ; une entrée d'historique de plus par test |
| Exceptions → acceptations de risque | 9 acceptations, 96 vulnérabilités couvertes (93 Trivy image, 3 ZAP CSP) |
| Vulnérabilités actives | 0 Critical, 0 High, 194 Medium, 341 Low, 152 Info : identiques aux compteurs de la gate |
| Droits du compte `exporter-metriques` | GET 200 ; PATCH d'une vulnérabilité 200 (limite de la version libre) ; DELETE 403 ; `reimport-scan` 403 ; `users` 403 |
| Cible Prometheus `security-exporter` | `up`, sources `defectdojo`, `exceptions`, `github` à 1 |
| `promtool check rules` / `promtool test rules` | 10 règles ; tous les tests passent (vulnérabilité critique, exception à J-8 / J-6 / expirée, source injoignable) |
| Démonstration (branche `demo-phase9-vulnerabilite`) | push 22:08:48 → gate bloquée 22:10:47 → import 22:11:09 → alerte 22:12:43 → e-mail 22:12:58 |
| Retour à l'état de `main` | réimport 22:16:31 (« clôturés 1 ») → alerte résolue 22:17:43 → e-mail de résolution 22:17:58 |

### Captures

![Produit DefectDojo](captures/31-defectdojo-produit.png)

![Vulnérabilités DefectDojo](captures/32-defectdojo-findings.png)

![Tableau de bord Sécurité alimenté](captures/33-dashboard-securite-defectdojo.png)

![E-mail d'alerte](captures/34-mail-vulnerabilite-critique.png)

![Tableau de bord après correction](captures/35-dashboard-securite-apres-correction.png)

![E-mail de résolution](captures/36-mail-vulnerabilite-resolue.png)

## Phase 10 — Tests de charge (k6)

| Vérification | Résultat |
|---|---|
| Parcours k6 (1 itération) | 10 requêtes, 8/8 checks : connexion, liste, lecture, rédaction, envoi, déconnexion |
| Remote write k6 → Prometheus | 13 métriques `k6_*`, latences en histogrammes natifs (`k6_http_req_duration_seconds`) |
| Tableaux de bord | « Tests de charge k6 » (24 panneaux) ; rangées k6 dans Application et Infrastructure |
| `promtool check config` / `test rules` | 11 règles ; tous les tests passent, dont `ServeurMailIndisponible` |
| Sondes IMAP / SMTP applicatives | 0 pendant l'incident GreenMail (alors que `tcp_connect` = 1) ; 1 après redémarrage |

Résultats des 4 profils (détail et explication : [rapport.md](rapport.md), phase 10) :

| | smoke | charge | stress | pic |
|---|---:|---:|---:|---:|
| `testid` | smoke-20261206-112345 | charge-20261206-112637 | stress-20261206-113459 | pic-20261206-120730 |
| VU max | 1 | 20 | 200 | 150 |
| Requêtes/s (moyenne) | 0,9 | 13,3 | 151,3 (échecs rapides) | 33,5 (107,5 au pic) |
| p50 / p95 / p99 | 212 / 380 / 400 ms | 304 / 593 / 1 145 ms | 124 / 395 / 14 038 ms | 333 / 1 455 / 2 835 ms |
| Erreurs HTTP / checks réussis | 0 % / 100 % | 0 % / 100 % | 0,15 % / 53,4 % | 0,01 % / 99,98 % |
| CPU max Roundcube / PostgreSQL / Traefik / GreenMail | 2 / 2 / 1 / 1 % | 70 / 80 / 12 / 34 % | 209 / 195 / 50 / 106 % | 251 / 242 / 26 / 86 % |
| RAM max Roundcube / PostgreSQL / Traefik / GreenMail | 98 / 38 / 52 / 122 Mio | 167 / 49 / 61 / 156 Mio | 511 / 239 / 134 / 311 Mio | 510 / 205 / 92 / 243 Mio |
| Alertes | — | — | CPU (3 conteneurs), mémoire Roundcube, latence p95, force brute ; puis serveur mail indisponible | latence p95 |
| Objectifs | ✅ | ✅ | ❌ dès 60 VU | ❌ (p95) |

Point de rupture : **entre 40 VU** (36 req/s, p95 = 390 ms) **et 60 VU** (15,6 req/s, p95 = 12,3 s). Goulot : GreenMail (tas Java de 192 Mio, ramasse-miettes Serial, un cœur), puis Apache (150 processus) > PostgreSQL (100 connexions).

### Captures

![k6 en terminal, profil charge](captures/37-k6-terminal-charge.png)

![k6 en terminal, profil stress](captures/38-k6-terminal-stress.png)

![Tableau de bord k6, stress](captures/39-dashboard-k6-stress.png)

![Application pendant le stress](captures/40-dashboard-application-stress.png)

![Infrastructure pendant le stress](captures/41-dashboard-infrastructure-stress.png)

![Tableau de bord k6, pic](captures/42-dashboard-k6-pic.png)

![Alerte ServeurMailIndisponible](captures/43-prometheus-alerte-serveur-mail.png)

![Infrastructure pendant l'incident GreenMail](captures/44-dashboard-infrastructure-serveur-mail.png)

![E-mail d'alerte de latence](captures/45-mail-alerte-latence-pic.png)


## Phase 10 (suite) — Optimisation guidée par l'observabilité

Même profil `stress` (paliers de 2 min de 20 à 200 VU), même état de départ (boîte réinitialisée, 1 e-mail). Sorties brutes de `scripts/test_charge.py` (`load-tests/k6/results/<testid>-analyse.md`). Analyse : `docs/rapport.md`, § 4.10.10.

### Avant les corrections (`python scripts/test_charge.py --analyser stress-20261206-113459`)

Réanalyse du stress initial avec le comptage des journaux (même conteneurs, avant leur recréation).

#### stress-20261206-113459 (2026-12-06T12:35:03 → 2026-12-06T12:52:23)

| VU max | Requêtes | Req/s | p50 | p95 | p99 | max | Erreurs HTTP | Checks OK | Itérations | E-mails |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 200 | 158855 | 151.3 | 124 ms | 395 ms | 14 038 ms | 60 096 ms | 0.15 % | 53.43 % | 137153 | 1059 |

p95 vue par Traefik : 458 ms

| Conteneur | CPU max (% d'un cœur) | RAM max | Limite | Processus max | OOM |
|---|---:|---:|---:|---:|---:|
| Roundcube | 209 % | 511 Mio | 512 Mio | 153 | 0 |
| PostgreSQL | 195 % | 239 Mio | 512 Mio | 129 | 0 |
| Traefik | 50 % | 134 Mio | 256 Mio | 1 | 0 |
| GreenMail | 106 % | 311 Mio | 768 Mio | 2 | 0 |

Journaux : 136391 refus « too many clients » (PostgreSQL), 2 OutOfMemoryError (GreenMail)

Alertes déclenchées : CpuConteneurEleve (db), CpuConteneurEleve (mailserver), CpuConteneurEleve (roundcube), ForceBruteConnexion (roundcube), LatenceP95Elevee (roundcube), MemoireConteneurElevee (roundcube)

| Palier | VU | Req/s | p50 | p95 | p99 | Erreurs HTTP | Échecs fonct. | CPU Roundcube | RAM Roundcube | CPU PostgreSQL | CPU GreenMail | RAM GreenMail | Processus Roundcube | « too many clients » | SLO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 20 VU | 22 | 18.2 | 223 ms | 377 ms | 416 ms | 0.00 % | 0 | 30 % | 126 Mio | 36 % | 6 % | 240 Mio | 14 | 0 | ✅ |
| 40 VU | 42 | 36.3 | 219 ms | 390 ms | 419 ms | 0.00 % | 0 | 51 % | 160 Mio | 55 % | 15 % | 282 Mio | 20 | 0 | ✅ |
| 60 VU | 60 | 15.6 | 962 ms | 12 266 ms | 20 080 ms | 0.00 % | 0 | 52 % | 381 Mio | 57 % | 106 % | 300 Mio | 62 | 0 | ❌ |
| 80 VU | 82 | 95.1 | 28 ms | 249 ms | 36 919 ms | 0.78 % | 5258 | 30 % | 510 Mio | 47 % | 102 % | 305 Mio | 115 | 5335 | ❌ |
| 100 VU | 103 | 271.6 | 131 ms | 323 ms | 991 ms | 0.01 % | 15214 | 164 % | 508 Mio | 191 % | 77 % | 307 Mio | 151 | 28007 | ❌ |
| 130 VU | 133 | 273.0 | 117 ms | 323 ms | 1 865 ms | 0.17 % | 15148 | 176 % | 505 Mio | 194 % | 72 % | 311 Mio | 151 | 28601 | ❌ |
| 160 VU | 165 | 286.9 | 127 ms | 344 ms | 9 068 ms | 0.16 % | 15660 | 183 % | 510 Mio | 185 % | 74 % | 306 Mio | 153 | 31723 | ❌ |
| 200 VU | 200 | 300.5 | 125 ms | 347 ms | 15 957 ms | 0.08 % | 16077 | 195 % | 509 Mio | 191 % | 76 % | 304 Mio | 152 | 32492 | ❌ |

Premier palier hors objectifs (p95 ≥ 800 ms ou erreurs ≥ 1 %) : 60 VU

### Après les corrections (`python scripts/test_charge.py stress --vider-paliers`)

Apache `MaxRequestWorkers` 80, PostgreSQL `max_connections` 100, GreenMail `-Xms640m -Xmx640m -XX:+UseG1GC` (limite 1 Gio), boîte allégée au début de chaque palier.

#### stress-20261206-124410 (2026-12-06T13:44:15 → 2026-12-06T14:01:05)

| VU max | Requêtes | Req/s | p50 | p95 | p99 | max | Erreurs HTTP | Checks OK | Itérations | E-mails |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 200 | 216916 | 212.6 | 14 ms | 357 ms | 1 168 ms | 60 071 ms | 82.22 % | 11.12 % | 181476 | 3240 |

p95 vue par Traefik : 1 030 ms

| Conteneur | CPU max (% d'un cœur) | RAM max | Limite | Processus max | OOM |
|---|---:|---:|---:|---:|---:|
| Roundcube | 199 % | 497 Mio | 512 Mio | 86 | 0 |
| PostgreSQL | 246 % | 201 Mio | 512 Mio | 86 | 0 |
| Traefik | 82 % | 122 Mio | 256 Mio | 2 | 0 |
| GreenMail | 706 % | 776 Mio | 1 024 Mio | 2 | 0 |

Journaux : 0 refus « too many clients » (PostgreSQL), 199 OutOfMemoryError (GreenMail)

Alertes déclenchées : CpuConteneurEleve (db), CpuConteneurEleve (mailserver), CpuConteneurEleve (roundcube), ForceBruteConnexion (roundcube), LatenceP95Elevee (roundcube), MemoireConteneurElevee (roundcube), ServeurMailIndisponible (IMAP (GreenMail)), ServeurMailIndisponible (SMTP (GreenMail))

| Palier | VU | Req/s | p50 | p95 | p99 | Erreurs HTTP | Échecs fonct. | CPU Roundcube | RAM Roundcube | CPU PostgreSQL | CPU GreenMail | RAM GreenMail | Processus Roundcube | « too many clients » | SLO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 20 VU | 22 | 18.3 | 215 ms | 352 ms | 381 ms | 0.00 % | 0 | 22 % | 203 Mio | 25 % | 7 % | 571 Mio | 25 | 0 | ✅ |
| 40 VU | 40 | 36.2 | 223 ms | 398 ms | 469 ms | 0.00 % | 0 | 60 % | 167 Mio | 62 % | 16 % | 535 Mio | 24 | 0 | ✅ |
| 60 VU | 62 | 54.1 | 221 ms | 412 ms | 458 ms | 0.00 % | 0 | 73 % | 191 Mio | 84 % | 39 % | 683 Mio | 29 | 0 | ✅ |
| 80 VU | 82 | 66.4 | 247 ms | 832 ms | 2 115 ms | 0.00 % | 0 | 123 % | 292 Mio | 133 % | 99 % | 746 Mio | 47 | 0 | ❌ |
| 100 VU | 103 | 62.7 | 280 ms | 2 246 ms | 5 150 ms | 0.00 % | 0 | 147 % | 458 Mio | 157 % | 204 % | 759 Mio | 78 | 0 | ❌ |
| 130 VU | 133 | 356.6 | 7 ms | 25 ms | 1 660 ms | 99.16 % | 48876 | 9 % | 495 Mio | 7 % | 705 % | 768 Mio | 85 | 0 | ❌ |
| 160 VU | 165 | 938.3 | 4 ms | 15 ms | 30 ms | 99.71 % | 118197 | 11 % | 497 Mio | 16 % | 706 % | 769 Mio | 86 | 0 | ❌ |
| 200 VU | 200 | 133.5 | 186 ms | 734 ms | 18 078 ms | 49.64 % | 4025 | 194 % | 497 Mio | 238 % | 432 % | 766 Mio | 85 | 0 | ❌ |

Premier palier hors objectifs (p95 ≥ 800 ms ou erreurs ≥ 1 %) : 80 VU

Journal de l'allègement de la boîte : 110, 452, 703 puis 930 e-mails supprimés dans INBOX au début des paliers 40, 60, 80 et 100 VU (0,8 à 11,4 s). Aux paliers suivants, GreenMail ne répondait plus (délais IMAP dépassés, sessions coupées) : aucun allègement n'a abouti.

### Captures (optimisation)

`.venv\Scripts\python scripts/captures.py --sans-trafic --seulement optimisation` (46, 47, 50) ; `--seulement page-erreur --depuis <ms> --jusqua <ms>` sur la période de l'incident provoqué (48, 49).

![Avant / après : charge et réponse](captures/46-k6-avant-apres-charge-reponse.png)
*46 — Tableau k6, avant | après : 1 065 → 3 252 e-mails envoyés ; plus d'échec avant 130 VU.*

![Avant / après : effet sur la plateforme](captures/47-k6-avant-apres-plateforme.png)
*47 — Avant | après : 153 → 86 processus Apache ; nouveau goulot : GreenMail à 706 % de CPU.*

![Sonde de contenu pendant l'incident](captures/48-dashboard-application-page-erreur.png)
*48 — PostgreSQL saturé : sonde de contenu en échec, sonde HTTP verte.*

![E-mail WebmailPageErreur](captures/49-mail-alerte-page-erreur.png)
*49 — E-mail d'alerte « Webmail en erreur (page de connexion inutilisable) » et sa résolution.*

![k6 en terminal, stress après](captures/50-k6-terminal-stress-apres.png)
*50 — Sortie de k6, stress après corrections.*

## Phase 10 (suite) — Correction des angles morts de l'alerting

Profil `stresscourt` (40, 80, 100 VU, puis 130 VU pendant 5 min), `python scripts/test_charge.py stresscourt --vider-paliers`. Analyse et chronologie des alertes : `docs/rapport.md`, § 4.10.11. Tests : `promtool test rules` (vert), `python scripts/verifier_inhibition.py` (OK).

### Premier essai (inhibition sur 5 min : force brute envoyée à 00:46:19, en fin d'incident)

#### stresscourt-20261206-232847 (2026-12-07T00:28:52 → 2026-12-07T00:40:42)

| VU max | Requêtes | Req/s | p50 | p95 | p99 | max | Erreurs HTTP | Checks OK | Itérations | E-mails |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 130 | 145233 | 201.6 | 10 ms | 369 ms | 2 254 ms | 60 025 ms | 80.81 % | 9.90 % | 120159 | 2898 |

p95 vue par Traefik : 2 449 ms

| Conteneur | CPU max (% d'un cœur) | RAM max | Limite | Processus max | OOM |
|---|---:|---:|---:|---:|---:|
| Roundcube | 137 % | 498 Mio | 512 Mio | 86 | 0 |
| PostgreSQL | 148 % | 199 Mio | 512 Mio | 86 | 0 |
| Traefik | 85 % | 110 Mio | 256 Mio | 2 | 0 |
| GreenMail | 704 % | 833 Mio | 1 024 Mio | 2 | 0 |

JVM GreenMail : tas utilisé max 639 Mio, ramasse-miettes max 98 % du temps

Journaux : 0 refus « too many clients » (PostgreSQL), 91 OutOfMemoryError (GreenMail)

Alertes déclenchées : CpuConteneurEleve (db), CpuConteneurEleve (mailserver), CpuConteneurEleve (roundcube), ForceBruteConnexion (roundcube), ImapEnEchecRecent (IMAP (GreenMail)), LatenceP95Elevee (roundcube), MemoireConteneurElevee (roundcube), ServeurMailIndisponible (IMAP (GreenMail)), ServeurMailIndisponible (SMTP (GreenMail)), TauxErreurs5xxEleve (roundcube), TraefikAucunServeurSain (roundcube), WebmailIndisponible (Webmail (via Traefik)), WebmailPageErreur (Webmail (page de connexion fonctionnelle))

| Palier | VU | Req/s | p50 | p95 | p99 | Erreurs HTTP | Échecs fonct. | CPU Roundcube | RAM Roundcube | CPU PostgreSQL | CPU GreenMail | RAM GreenMail | Tas Java GreenMail | GC GreenMail | Processus Roundcube | « too many clients » | SLO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 40 VU | 40 | 36.5 | 216 ms | 358 ms | 397 ms | 0.00 % | 0 | 45 % | 150 Mio | 53 % | 13 % | 736 Mio | 317 Mio | 0 % | 19 | 0 | ✅ |
| 80 VU | 82 | 70.9 | 223 ms | 495 ms | 718 ms | 0.00 % | 0 | 100 % | 231 Mio | 111 % | 57 % | 833 Mio | 408 Mio | 1 % | 35 | 0 | ✅ |
| 100 VU | 103 | 74.0 | 239 ms | 1 955 ms | 3 069 ms | 0.00 % | 0 | 137 % | 345 Mio | 147 % | 130 % | 791 Mio | 529 Mio | 2 % | 61 | 0 | ❌ |
| 130 VU | 130 | 500.8 | 8 ms | 35 ms | 130 ms | 98.96 % | 232362 | 120 % | 498 Mio | 148 % | 704 % | 812 Mio | 639 Mio | 98 % | 86 | 0 | ❌ |

Premier palier hors objectifs (p95 ≥ 800 ms ou erreurs ≥ 1 %) : 100 VU

### Second essai (inhibition sur 7 min : force brute inhibée puis résolue, jamais envoyée)

#### stresscourt-20261206-234808 (2026-12-07T00:48:13 → 2026-12-07T01:00:08)

| VU max | Requêtes | Req/s | p50 | p95 | p99 | max | Erreurs HTTP | Checks OK | Itérations | E-mails |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 130 | 293658 | 404.8 | 18 ms | 291 ms | 981 ms | 60 075 ms | 88.25 % | 7.10 % | 261889 | 2906 |

p95 vue par Traefik : 1 678 ms

| Conteneur | CPU max (% d'un cœur) | RAM max | Limite | Processus max | OOM |
|---|---:|---:|---:|---:|---:|
| Roundcube | 219 % | 498 Mio | 512 Mio | 87 | 0 |
| PostgreSQL | 277 % | 198 Mio | 512 Mio | 86 | 0 |
| Traefik | 118 % | 99 Mio | 256 Mio | 1 | 0 |
| GreenMail | 680 % | 805 Mio | 1 024 Mio | 1 | 0 |

JVM GreenMail : tas utilisé max 639 Mio, ramasse-miettes max 96 % du temps

Journaux : 0 refus « too many clients » (PostgreSQL), 33 OutOfMemoryError (GreenMail)

Alertes déclenchées : CpuConteneurEleve (db), CpuConteneurEleve (mailserver), CpuConteneurEleve (roundcube), ForceBruteConnexion (roundcube), ImapEnEchecRecent (IMAP (GreenMail)), LatenceP95Elevee (roundcube), MemoireConteneurElevee (roundcube), ServeurMailIndisponible (IMAP (GreenMail)), ServeurMailIndisponible (SMTP (GreenMail)), TauxErreurs5xxEleve (roundcube), TraefikAucunServeurSain (roundcube), WebmailIndisponible (Webmail (via Traefik)), WebmailPageErreur (Webmail (page de connexion fonctionnelle))

| Palier | VU | Req/s | p50 | p95 | p99 | Erreurs HTTP | Échecs fonct. | CPU Roundcube | RAM Roundcube | CPU PostgreSQL | CPU GreenMail | RAM GreenMail | Tas Java GreenMail | GC GreenMail | Processus Roundcube | « too many clients » | SLO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 40 VU | 45 | 36.4 | 220 ms | 374 ms | 405 ms | 0.00 % | 0 | 50 % | 150 Mio | 54 % | 12 % | 500 Mio | 368 Mio | 0 % | 20 | 0 | ✅ |
| 80 VU | 82 | 70.4 | 226 ms | 513 ms | 755 ms | 0.00 % | 0 | 105 % | 225 Mio | 116 % | 52 % | 659 Mio | 414 Mio | 1 % | 35 | 0 | ✅ |
| 100 VU | 103 | 73.2 | 251 ms | 2 116 ms | 3 192 ms | 0.00 % | 0 | 140 % | 382 Mio | 153 % | 104 % | 788 Mio | 587 Mio | 2 % | 66 | 0 | ❌ |
| 130 VU | 130 | 921.1 | 15 ms | 106 ms | 600 ms | 97.23 % | 424845 | 200 % | 498 Mio | 249 % | 680 % | 805 Mio | 639 Mio | 96 % | 87 | 0 | ❌ |

Premier palier hors objectifs (p95 ≥ 800 ms ou erreurs ≥ 1 %) : 100 VU

### Captures

`--seulement alerting-direct` pendant l'effondrement (51, 52), `--seulement alerting-apres` après le redémarrage de GreenMail (53 à 55).

![Alertes pendant l'effondrement](captures/51-prometheus-alertes-effondrement.png)

![ForceBruteConnexion inhibée](captures/52-alertmanager-force-brute-inhibee.png)

![Tableau Application pendant stresscourt](captures/53-dashboard-application-stresscourt.png)

![JVM de GreenMail](captures/54-k6-jvm-greenmail.png)

![Boîte alertes@ après stresscourt](captures/55-mails-alertes-stresscourt.png)

## Phase 10 bis — Conformité au cahier des charges

### Livraison continue (7 décembre, commit `6a6008c`)

| Étape | Début → fin (UTC) | Durée |
|---|---|---|
| Sécurité (push sur `main`) | 09:26:56 → 09:28:55 | 2 min |
| Déploiement et DAST (`workflow_run`) | 09:28:59 → 09:33:26 | 4 min 27 s |
| Publication de l'image (`workflow_run`) : push `:6a6008c…`, `:main`, cosign sign + verify | 09:33:30 → 09:34:49 | 1 min 19 s |
| Agent : détection de l'empreinte `sha256:811aae32…`, signature valide, déploiement | 09:34:47 → 09:34:53 | 6 s |
| Agent : attente 20 s + 6 sondes → **6/6, santé OK** | 09:34:53 → 09:36:11 | 1 min 18 s |
| **Total, du push à la production** | 09:26:56 → 09:36:11 | **9 min 15 s** |

Retour arrière (`variante=demo-cassee`, image signée dont la base est injoignable) : publication 09:36:32 → 09:37:48 ; détection 09:38:12 ; déploiement 09:38:16 ; **sondes 0/6** à 09:39:52 → **RETOUR ARRIÈRE** ; version saine de nouveau validée (6/6) à 09:41:13. L'empreinte refusée est mise sur liste noire.

```text
2026-12-07T09:38:12Z nouvelle version : ghcr.io/adam-mabrouk/devsecops-webmail/webmail-roundcube:main -> sha256:e155de9c…
2026-12-07T09:38:14Z signature valide (https://github.com/Adam-Mabrouk/devsecops-webmail/.github/workflows/publication.yml@refs/heads/main)
2026-12-07T09:38:16Z déploiement de 6a6008c (précédente : …webmail-roundcube@sha256:811aae32…)
2026-12-07T09:39:52Z sondes après déploiement : 0/6 réussies -> ÉCHEC
2026-12-07T09:39:52Z RETOUR ARRIÈRE vers …webmail-roundcube@sha256:811aae32…
2026-12-07T09:41:13Z sondes après retour arrière : 6/6
```

### Incidents : issues GitHub automatiques (Roundcube arrêté de 09:41:32 à 09:44:12)

| Issue | Alerte | Ouverte | Fermée | Durée |
|---|---|---|---|---:|
| #12 | WebmailPageErreur (version cassée) | 09:40:47 | 09:48:46 | 8 min |
| #13 | BudgetErreurConsommationRapide | 09:43:18 | 09:44:19 | 1 min |
| #14 | TraefikAucunServeurSain | 09:43:21 | 09:47:20 | 4 min |
| #15 | ConteneurArrete | 09:43:46 | 09:44:45 | 1 min |
| #16 | WebmailIndisponible | 09:44:01 | 09:49:00 | 5 min |
| #17 | BudgetErreurConsommationRapide (série k6 périmée, corrigé) | 09:48:19 | 09:49:18 | 1 min |
| #18 | TauxErreurs5xxEleve (fin d'inhibition, effet de traîne) | 09:49:06 | 09:50:05 | 1 min |

### Expérience utilisateur (parcours synthétique, période 09:20 → 10:00)

| Étape | Durée au repos | Durée max (panne) |
|---|---:|---:|
| Connexion | 276–327 ms | 2,53 s |
| Boîte de réception | 381–428 ms | 439 ms |
| Ouverture d'un e-mail | 346–374 ms | 383 ms |
| Envoi d'un e-mail | 329–345 ms | — |

Parcours : 24 réussis, 6 échoués ; Apdex sur 1 h : 0,79 (panne comprise) ; taux de consommation du budget jusqu'à 74× sur 5 min ; SLI « 30 jours » de 84 % (historique de quelques heures seulement).

### Tests automatisés

| Suite | Tests | Résultat |
|---|---:|---|
| pytest (scripts, agent, webhook, synchronisation, cohérence) | 47 | ✅ |
| promtool `test rules` (alertes, expérience, anomalies) | 3 fichiers | ✅ |
| amtool (configuration + 3 routages) | 4 | ✅ |
| Semgrep `--test` (règles maison) | 1 fichier | ✅ |
| Test fonctionnel du webmail (pile dans le runner) | 3 | ✅ |

Job « Tests » sur la PR #19 : 2 min 19 s. Protection de `main` : checks obligatoires « Security gate (politique de blocage) » et « Tests ».

### Captures

![Publication de l'image](captures/56-github-publication.png)

![Paquet ghcr.io](captures/57-ghcr-paquet.png)

![Rangée Livraison continue](captures/58-dashboard-application-livraison.png)

![Annotations de déploiement](captures/59-dashboard-application-disponibilite-annotations.png)

![Expérience utilisateur](captures/60-dashboard-experience-utilisateur.png)

![Anomalies](captures/61-dashboard-application-anomalies.png)

![Prévision de saturation](captures/62-dashboard-infrastructure-prevision.png)

![E-mail avec runbook](captures/63-mail-alerte-runbook.png)

![Issue d'incident](captures/64-github-issue-incident.png)

![Issues d'incident](captures/65-github-issues-incidents.png)

![Job Tests](captures/66-github-job-tests.png)

![Protection de main](captures/67-github-protection-main.png)

## Phase 11 — Scénario de démonstration de bout en bout (7 décembre 2026)

Répétition en mode rapide (`scripts/demo_soutenance.py --simuler`) : **15 min 01 s**, détail par étape dans `docs/chrono-repetition-20261207.md`.

| Mesure | Valeur |
|---|---|
| Préparation (`--preparer`) | 5 min 04 s, dont 2 min 41 s de pipeline « Sécurité » sur la PR #21 |
| Résultats de la PR #21 | Semgrep `roundcube-sqli-entree-utilisateur` (CVSS 9.0) ligne 43, Gitleaks `generic-api-key` ligne 25 → gate : 2 Critical, échec ; fusion `BLOCKED` |
| DefectDojo / Prometheus | `security_findings{severity="critical"}` = 1 (gitleaks) + 1 (semgrep) ; alerte `VulnerabiliteCritique` firing, e-mail reçu |
| PR #22 (correction) | Tous les checks verts en moins de 5 min ; fusionnée (`0f17aaf`) |
| Chaîne de `main` | Sécurité 2 min 18 s, Déploiement et DAST 4 min 45 s, Publication 1 min 15 s |
| Agent | Déploiement de `0f17aaf` réussi, sondes 6/6, à 12:08:06 (coupure DNS vers ghcr.io de 11:56 à 12:05) |
| Retour à la normale | `defectdojo-sync` : Gitleaks et Semgrep « clôturés 1 », Critical 0, alerte résolue |
| k6 « charge » (20 VU) pendant la démo | 17,7 requêtes/s, p50 233 ms, p95 399 ms, p99 616 ms, 0 % d'erreurs, seuils ✅ |
| Ressources, 28 conteneurs, au repos | 3,4 Gio (22 % de la VM Docker), CPU 3 % |
| Ressources pendant le k6 | 3,6 Gio (24 %), CPU max 487 % sur 800 % (61 %) ; hôte Windows 27,4 / 31,8 Gio (86 %) |

### Captures

![Fusion bloquée](captures/21-github-pr-fusion-bloquee.png)

![Checks rouges](captures/68-github-pr-demo-checks.png)

![Code scanning](captures/69-github-pr-demo-code-scanning.png)

![PR de correction](captures/70-github-pr-correction.png)

![Chaîne de main](captures/71-github-chaine-main.png)

![DefectDojo](captures/72-defectdojo-demo-sqli-cle.png)

![Tableau Sécurité](captures/73-dashboard-securite-demo.png)

![E-mail d'alerte](captures/74-mail-vulnerabilite-demo.png)

![k6](captures/75-dashboard-k6-demo.png)

![Infrastructure](captures/76-dashboard-infrastructure-demo.png)

![Application](captures/77-dashboard-application-demo.png)

## Phase 12 — Documentation finale (7 décembre 2026)

`python scripts/generer_rapport.py --captures` :

| Contrôle | Résultat |
|---|---|
| Images citées dans `rapport.md` et présentes dans `docs/captures/` | 79 / 79 |
| Captures jamais citées, numéros manquants ou en double | 0 |
| Légendes « Capture N — » cohérentes avec le fichier | 79 / 79 |
| Numérotation des sections (114 titres) et liens internes (`#ancre`, y compris depuis `resultats.md`) | 0 erreur |
| `docs/rapport.docx` : images intégrées | 85 (79 captures + 6 schémas Mermaid) |
| `docs/rapport.pdf` : images intégrées | 85, A4 |
| Ouverture du `.docx` dans Microsoft Word (export PDF par Word) | captures affichées (capture 79) |

![Page du rapport PDF](captures/78-rapport-pdf.png)

![Rapport Word ouvert dans Word](captures/79-rapport-docx-word.png)

## Phase 13 — Console DevSecOps

| Mesure | Résultat |
|---|---|
| Analyse en direct, version vulnérable (Gitleaks + Semgrep + Trivy fs en parallèle) | 8,0 s ; BLOQUÉ, 2 CRITICAL (CWE-798, CWE-89) |
| Analyse en direct, version corrigée | 7,4 s ; AUTORISÉ ; 2 résultats clôturés dans DefectDojo |
| Délai analyse → Prometheus (exporter) | ≤ 60 s ; `VulnerabiliteCritique` puis e-mail dans la minute |
| Première analyse Trivy (sans cache) | 70,6 s (2,7 s avec le volume de cache) |
| k6 depuis la console (20 VU, 30 s) | 550 requêtes, p95 442 ms, 0 % d'erreurs, CPU Roundcube max 22 % |
| ZAP baseline local depuis la console | 57 s, 0 High, 3 Medium (CSP, acceptées), 19 requêtes vues dans Loki |
| Semgrep / Gitleaks / Trivy fs sur la console | 0 / 0 / 0 |
| Tests `tests/test_console.py` | 12 réussis |

![Console, analyse bloquée](captures/81-console-analyse-bloquee.png)

![Console, sécurité observée](captures/87-console-securite-observee.png)
