# Guide de soutenance

> Pour préparer la soutenance du **mercredi 9 décembre 2026**. Trois parties : chaque composant expliqué simplement, un glossaire, puis 30 questions probables du jury avec une réponse courte. Le détail est dans [rapport.md](rapport.md), le déroulé de la démonstration dans [scenarios-demo.md](scenarios-demo.md).

## Le projet en 30 secondes

Une plateforme **unique** pour le webmail Roundcube :

- **avant la production**, chaque modification passe par des analyses de sécurité automatiques (code, dépendances, secrets, image, application en marche). Une politique décide si elle peut être fusionnée ; `main` est protégée, administrateurs compris ;
- **en production**, la plateforme mesure, journalise et trace tout, vérifie qu'un utilisateur peut vraiment se connecter et envoyer un e-mail, et alerte (e-mail, issue GitHub) en cas de panne **ou** de vulnérabilité critique.

Le lien entre les deux : les vulnérabilités deviennent des **métriques** dans le même Prometheus, le même Grafana et le même Alertmanager que la production.

---

## 1. Les composants, un par un

Pour chacun : **ce que c'est**, **pourquoi ce choix**, **son rôle ici**, **le fichier qui le configure**.

### 1.1 Application

| Composant | Ce que c'est | Pourquoi ce choix | Rôle dans le projet | Configuration |
|---|---|---|---|---|
| **Roundcube** 1.7.7 | Webmail open source en PHP (Apache) | Très déployé, déjà attaqué en vrai (CVE-2023-5631, CVE-2025-49113) : cible réaliste | L'application à protéger et à superviser ; reçoit le plugin vulnérable de la démonstration | `app/Dockerfile` (image durcie, sans root, port 8080), `app/config/custom.inc.php` |
| **PostgreSQL** 17 | Base de données relationnelle | Un vrai serveur, observable, avec des limites réalistes (`max_connections`) | Stocke utilisateurs, sessions, carnets d'adresses de Roundcube | `docker-compose.app.yml` (service `db`) |
| **GreenMail** 2.1.16 | Serveur mail de test en Java (SMTP + IMAP) | Roundcube se connecte en IMAP ; MailHog n'a pas d'IMAP | Boîtes des utilisateurs de test et boîte `alertes@` qui reçoit les alertes | `mailserver/Dockerfile` (+ agent JMX), `docker-compose.app.yml` |
| **Traefik** v3.8 | Reverse proxy : le point d'entrée unique devant Roundcube | Fournit métriques, traces et logs JSON **sans modifier Roundcube** ; configuration par fichier, sans socket Docker | Seule porte publiée (8080) ; en-têtes de sécurité (CSP) ; source des métriques HTTP et des traces | `traefik/traefik.yml` (statique), `traefik/dynamic.yml` (routage, en-têtes) |
| **Docker Compose** | Description de conteneurs en YAML | Tout démarre en local, versions épinglées, reproductible | 4 piles, démarrées dans l'ordre : app, observabilité, sécurité, déploiement | `docker-compose.app.yml`, `.observability.yml`, `.security.yml`, `.deploiement.yml` |

### 1.2 Chaîne CI/CD et sécurité

| Composant | Ce que c'est | Pourquoi ce choix | Rôle dans le projet | Configuration |
|---|---|---|---|---|
| **GitHub Actions** | Moteur d'intégration continue de GitHub | Le code est sur GitHub ; résultats SARIF dans l'onglet Security ; checks obligatoires | Exécute les analyses à chaque push, PR et chaque lundi, puis la DAST et la publication | `.github/workflows/security.yml`, `deploy-dast.yml`, `publication.yml` |
| **Gitleaks** 8.30 | Détecteur de secrets (mots de passe, clés) dans Git | Analyse **tout l'historique** de toutes les branches ; règles personnalisables | Bloque tout secret ; règle maison pour la clé DES de Roundcube | `security/gitleaks.toml` |
| **Semgrep** 1.188 | Analyse statique du code (SAST) par motifs | Règles lisibles ; règles maison testées ; CodeQL ne gère pas PHP | Trouve l'injection SQL du plugin de démonstration (règle `roundcube-sqli-entree-utilisateur`) | `security/semgrep/regles/roundcube-php.yml`, `security/semgrep/tests/`, `.semgrepignore` |
| **Trivy** 0.77 | Scanner de vulnérabilités connues (SCA) et de mauvaises configurations | Un outil pour dépendances, Dockerfile et paquets de l'image | `trivy fs` (dépôt) et `trivy image` (image du webmail) ; a conduit à durcir l'image (3 010 → 770 CVE) | jobs `trivy-fs` et `trivy-image` de `security.yml` |
| **Security gate** | Script de décision unique | Une seule politique, versionnée, pour tous les outils ; *fail-closed* | Lit tous les rapports, applique les seuils et les exceptions, écrit le Job Summary, échoue si besoin | `scripts/security_gate.py`, `security/policy.yml`, `security/exceptions.yml` |
| **Protection de `main`** | Règle GitHub sur la branche principale | Sans elle, un job rouge n'est qu'une information | PR obligatoire ; 3 checks obligatoires (« Security gate », « Security gate DAST (ZAP) », « Tests ») ; administrateurs compris | API `repos/…/branches/main/protection` (voir `docs/configurations.md`) |
| **OWASP ZAP** 2.17.1 | Scanner dynamique (DAST) : attaque l'application en marche | Référence libre ; plan d'automatisation versionné | Baseline anonyme, puis scan authentifié ; gate DAST : 1 High → blocage | `security/zap/automation.yaml`, `scripts/zap_session.py`, `scripts/zap_sarif.py` |
| **DefectDojo** 3.5 | Gestionnaire de vulnérabilités | Déduplication, historique, acceptations de risque datées | Centralise les rapports des 5 outils ; importé toutes les 5 min par `defectdojo-sync` | `docker-compose.security.yml`, `scripts/sync_defectdojo.py` |
| **security-exporter** | Petit service Python | Fait entrer la sécurité dans Prometheus | Transforme DefectDojo, `exceptions.yml` et l'état des pipelines en métriques (`security_findings`…) | `observability/security-exporter/` |
| **Job « Tests »** | Tests de la plateforme elle-même | Une règle d'alerte fausse rend la supervision aveugle sans bruit | pytest (47 tests), promtool, amtool, `semgrep --test`, test fonctionnel du webmail | `tests/`, job `tests` de `security.yml` |

### 1.3 Livraison continue

| Composant | Ce que c'est | Pourquoi ce choix | Rôle dans le projet | Configuration |
|---|---|---|---|---|
| **ghcr.io** | Registre d'images de GitHub | Lié au dépôt, gratuit, lecture anonyme | Reçoit l'image **exacte** analysée par Trivy, étiquetée `:SHA` et `:main` | `.github/workflows/publication.yml` |
| **cosign** (Sigstore) | Signature d'images sans clé | Pas de clé privée à garder ; signature liée au workflow de `main` | L'agent refuse toute image qui n'a pas été signée par `publication.yml` sur `main` | `publication.yml`, `deploiement/agent.py` |
| **Agent de déploiement** | Service Python en mode *pull* | Un runner auto-hébergé exécuterait le code des PR d'un dépôt public sur le poste | Toutes les 60 s : lit `:main`, vérifie la signature, déploie, juge avec 6 sondes, revient en arrière si besoin | `deploiement/agent.py`, `docker-compose.deploiement.yml` |

### 1.4 Observabilité

| Composant | Ce que c'est | Pourquoi ce choix | Rôle dans le projet | Configuration |
|---|---|---|---|---|
| **Prometheus** 3.16 | Base de métriques ; interroge les cibles (*scrape*) et évalue les règles | Standard de fait ; règles testables par `promtool` | Toutes les métriques (Traefik, conteneurs, sondes, k6, sécurité) et les 30 règles d'alerte | `observability/prometheus/prometheus.yml`, `alert.rules.yml`, `experience.rules.yml`, `anomalies.rules.yml` |
| **node_exporter** | Métriques de la machine | Standard | CPU, mémoire, disque, réseau de l'hôte | `docker-compose.observability.yml` |
| **cAdvisor** | Métriques par conteneur | Standard pour Docker | CPU, RAM, réseau de chaque conteneur (alertes CPU > 80 %, RAM > 85 %) | `docker-compose.observability.yml` |
| **blackbox_exporter** | Sondes « de l'extérieur » | Vérifier ce que voit l'utilisateur | Page de connexion avec formulaire (pas seulement HTTP 200), IMAP `CAPABILITY`, SMTP `EHLO` | `observability/blackbox/blackbox.yml` |
| **JMX exporter** | Métriques d'une JVM | GreenMail est en Java | Mémoire du tas et ramasse-miettes de GreenMail (le goulot sous charge) | `mailserver/jmx-exporter.yml` |
| **Loki** 3.7 | Base de logs | N'indexe que les labels : léger | Logs de tous les conteneurs ; règle d'enregistrement « connexions échouées par IP » (force brute) | `observability/loki/loki.yml`, `observability/loki/rules/` |
| **Grafana Alloy** 1.22 | Collecteur de logs | Successeur de Promtail (en fin de vie) | Lit les logs Docker via un proxy en lecture seule ; transforme les connexions Roundcube en métriques | `observability/alloy/config.alloy` |
| **OpenTelemetry Collector** | Relais standard de traces | Découple l'application du stockage | Reçoit les traces de Traefik (OTLP), ajoute `peer.service`, les envoie à Tempo | `observability/otel-collector/config.yml` |
| **Tempo** 2.10 | Base de traces | Intégré à Grafana ; produit le graphe de services | Une trace par requête, reliée au log d'accès par le `TraceId` | `observability/tempo/tempo.yml` |
| **Grafana** 13.3 | Tableaux de bord | Un seul outil pour métriques, logs, traces et vulnérabilités | 5 tableaux : Infrastructure, Application, Sécurité, Tests de charge, Expérience utilisateur | `observability/grafana/provisioning/`, tableaux générés par `scripts/generer_dashboards.py` |
| **Alertmanager** 0.35 | Routeur d'alertes | Regroupement, inhibition, routes par sévérité | E-mail vers `alertes@` (lisible dans Roundcube) ; alertes critical vers le webhook des issues | `observability/alertmanager/alertmanager.yml`, `templates/` |
| **incidents-github** | Petit webhook Python | Second canal, indépendant du serveur mail | Ouvre une issue `incident` pour chaque alerte critical, la commente et la ferme à la résolution | `observability/incidents-github/` |
| **Runbooks** | Procédures, une par alerte | Savoir quoi faire à 3 h du matin | Lien « Procédure (runbook) » dans chaque e-mail et chaque issue | `docs/runbooks/` (30 fichiers) |
| **k6** 2.4 | Outil de test de charge en JavaScript | Seuils → code de sortie ; métriques vers Prometheus | Profils smoke, charge, stress, pic, stresscourt ; parcours synthétique chaque minute (SLO, Apdex) | `load-tests/k6/scenario.js`, `load-tests/k6/synthetique.js`, `scripts/test_charge.py` |

### 1.5 Scripts de la démonstration et de la documentation

| Script | Rôle |
|---|---|
| `scripts/demo_soutenance.py` | Guide la démonstration en 15 étapes (action, URL à montrer, phrase à dire, chronomètre) ; `--preparer` 1 h avant |
| `scripts/demo_plugin.py` | Crée les branches `demo-vulnerabilite` et `demo-correction` (clé factice tirée au hasard) |
| `scripts/remise_a_zero_demo.py` | Remet la démonstration dans son état initial et vérifie la santé et les ressources |
| `scripts/captures.py`, `scripts/captures_github.py` | Captures d'écran (Playwright) |
| `scripts/generer_dashboards.py` | Tableaux de bord Grafana « as code » |
| `scripts/generer_rapport.py` | Contrôles du rapport, sommaire, index des captures, versions Word et PDF |

---

## 2. Glossaire

| Terme | Définition simple | Dans le projet |
|---|---|---|
| **DevSecOps** | Intégrer la sécurité à chaque étape du développement et de l'exploitation, au lieu d'un audit à la fin | Contrôles dans la CI, politique de blocage, alertes sécurité en production |
| **CI/CD** | Intégration continue / livraison (ou déploiement) continu : chaque modification est construite, testée, puis livrée automatiquement | GitHub Actions → ghcr.io → agent de déploiement |
| **Pipeline** | Suite automatisée d'étapes déclenchée par un événement (push, PR) | `security.yml` → `deploy-dast.yml` → `publication.yml` |
| **SAST** | *Static Application Security Testing* : analyse du code source sans l'exécuter | Semgrep |
| **DAST** | *Dynamic Application Security Testing* : attaque de l'application en fonctionnement, de l'extérieur | OWASP ZAP |
| **SCA** | *Software Composition Analysis* : recherche de vulnérabilités connues dans les dépendances et paquets | Trivy fs et Trivy image |
| **Secret scanning** | Recherche de mots de passe, clés, jetons dans le code et l'historique | Gitleaks |
| **CVE** | *Common Vulnerabilities and Exposures* : identifiant public d'une vulnérabilité connue (ex. CVE-2020-14343) | Résultats de Trivy |
| **CWE** | *Common Weakness Enumeration* : catégorie de faiblesse (ex. CWE-89 injection SQL, CWE-798 secret codé en dur) | Classification des failles de la démonstration |
| **CVSS** | Score de gravité de 0 à 10 | Semgrep : `security-severity` 9.0 → Critical |
| **Sévérité** | Critical, High, Medium, Low : échelle commune à laquelle la gate ramène tous les outils | `policy.yml` |
| **SARIF** | Format JSON standard des résultats d'analyse statique | Affiché par GitHub dans l'onglet Security et dans les PR |
| **Security gate** | Point de décision automatique : autoriser ou bloquer | `security_gate.py` |
| **Fail-closed** | En cas de doute (rapport manquant, outil en panne), on bloque | La gate bloque si un rapport manque |
| **Faux positif / faux négatif** | Alerte à tort / faille non détectée | ZAP « Timestamp Disclosure » = faux positif |
| **Exception (risque accepté)** | Décision écrite d'accepter un risque, avec responsable, justification et échéance | `security/exceptions.yml` (max 30 j pour une Critical) |
| **Protection de branche** | Règle GitHub qui impose PR et checks verts avant fusion | `main` : 3 checks obligatoires |
| **Check obligatoire** | Statut qui doit être vert pour fusionner une PR | « Security gate », « Security gate DAST (ZAP) », « Tests » |
| **Job Summary** | Résumé Markdown affiché en tête d'une exécution GitHub Actions | Tableau par outil et sévérité de la gate |
| **Injection SQL** | La saisie de l'utilisateur modifie la requête SQL | Plugin `annuaire_demo` : `_q=%' OR 1=1 --` |
| **XSS** | *Cross-Site Scripting* : injecter du JavaScript dans une page vue par d'autres | Défense : CSP posée par Traefik |
| **CSP** | *Content Security Policy* : en-tête qui limite les sources de scripts, styles, images | Ajoutée après ZAP ; `'unsafe-eval'` imposé par Roundcube, accepté et daté |
| **CSRF** | Faire exécuter une action à un utilisateur connecté depuis un autre site | Jeton `_token` de Roundcube ; cookies `SameSite=Strict` |
| **Force brute** | Essais répétés de mots de passe | Alerte : > 10 échecs en 5 min par IP (Loki → Prometheus) |
| **Image Docker / conteneur** | Image : modèle figé (système + application) ; conteneur : image en cours d'exécution | Image Roundcube construite une fois, analysée, signée, déployée |
| **Empreinte (digest)** | Identifiant sha256 du contenu exact d'une image | Images épinglées par empreinte ; l'agent suit l'empreinte de `:main` |
| **Signature sans clé (keyless)** | cosign obtient un certificat éphémère lié à l'identité OIDC du workflow, journalisé dans Rekor | Seul `publication.yml` sur `main` peut produire une image acceptée |
| **OIDC** | Protocole d'identité : GitHub atteste « je suis tel workflow de tel dépôt » | Utilisé par cosign |
| **Mode pull (GitOps)** | L'environnement va chercher la version à déployer, au lieu qu'on la lui pousse | L'agent lit ghcr.io, aucun port entrant |
| **Retour arrière (rollback)** | Revenir automatiquement à la version précédente | Si moins de 5 sondes sur 6 réussissent |
| **Observabilité** | Comprendre l'état interne d'un système à partir de ce qu'il émet : métriques, logs, traces | Prometheus, Loki, Tempo, Grafana |
| **Métrique** | Valeur numérique dans le temps (compteur, jauge, histogramme) | `traefik_service_requests_total` |
| **Log** | Ligne d'événement horodatée | Logs d'accès JSON de Traefik, connexions Roundcube |
| **Trace / span** | Le parcours d'une requête à travers les services ; un span = une étape | Traefik → Roundcube dans Tempo |
| **OTLP** | Protocole standard d'OpenTelemetry pour envoyer traces, métriques, logs | Traefik → OTel Collector |
| **Exporter** | Programme qui expose des métriques au format Prometheus | node_exporter, cAdvisor, blackbox, security-exporter |
| **PromQL / LogQL** | Langages de requête de Prometheus / Loki | Règles d'alerte, panneaux Grafana |
| **Remote write** | Envoi de métriques vers Prometheus (au lieu d'être interrogé) | k6 et Tempo écrivent dans Prometheus |
| **Règle d'enregistrement** | Requête précalculée et stockée comme nouvelle série | Connexions échouées par IP (Loki), Apdex |
| **Inhibition** | Taire une alerte quand une autre, plus explicative, est active | « Webmail indisponible » inhibe « 5xx » ; panne IMAP inhibe la force brute |
| **Runbook** | Procédure de diagnostic et de remédiation d'une alerte | `docs/runbooks/` |
| **Sonde synthétique** | Test automatique qui imite un utilisateur | blackbox (page, IMAP, SMTP) ; parcours k6 chaque minute |
| **SLI** | *Service Level Indicator* : ce qu'on mesure | Part de parcours synthétiques complets réussis |
| **SLO** | *Service Level Objective* : l'objectif fixé sur ce SLI | 99 % sur 30 jours |
| **SLA** | *Service Level Agreement* : engagement contractuel (avec pénalités) | Non utilisé (pas de client) |
| **Budget d'erreur** | Ce que le SLO autorise à échouer : 1 % ≈ 432 parcours sur 30 jours | Alertes multi-fenêtres (14,4× et 6×) |
| **Apdex** | Indice de satisfaction de 0 à 1 : (satisfaits + tolérés / 2) / total | Seuil T = 0,5 s : satisfait ≤ T, toléré ≤ 4 T, frustré au-delà ou en échec |
| **p50 / p95 / p99** | Percentiles : 95 % des requêtes sont plus rapides que le p95 | Objectif k6 : p95 < 800 ms ; alerte p95 > 1 s |
| **Histogramme** | Répartition des durées par tranches, permet de calculer les percentiles | Traefik, k6 (histogrammes natifs) |
| **VU** | *Virtual User* : utilisateur simulé par k6, qui enchaîne le parcours | Rupture à 60 VU avant corrections, 80 VU après |
| **Débit (req/s)** | Nombre de requêtes traitées par seconde | 54 req/s à 60 VU après corrections |
| **Point de rupture / goulot** | Charge à partir de laquelle les objectifs ne sont plus tenus / composant qui limite | GreenMail (mémoire Java) |
| **OOM** | *Out Of Memory* : plus de mémoire disponible | `OutOfMemoryError` de GreenMail à 130 VU |
| **Ramasse-miettes (GC)** | Libération automatique de la mémoire en Java | 96 à 98 % du temps en GC avant l'OOM |
| **Score z** | Écart à la moyenne, en nombre d'écarts-types | Détection d'anomalies (trafic, latence, échecs) |
| **`predict_linear`** | Fonction PromQL qui prolonge une tendance | Disque plein dans 24 h, mémoire dans 2 h |
| **MTTD / MTTR** | Temps moyen de détection / de rétablissement | ~1 à 2 min de détection pour une panne franche |

---

## 3. Trente questions probables du jury

### Démarche et architecture

**1. Pourquoi dites-vous que c'est une plateforme « intégrée » et pas deux projets ?**
Les vulnérabilités deviennent des métriques (`security_findings`) dans le même Prometheus que la production. Le même Grafana les affiche, le même Alertmanager envoie « vulnérabilité critique » et « webmail indisponible » dans la même boîte. Et le déploiement n'a lieu qu'après la gate et la DAST, puis il est jugé par les sondes de la supervision.

**2. Pourquoi Roundcube ?**
Webmail PHP réel, très déployé, déjà attaqué (CVE-2023-5631 exploitée en 2023). Une application jouet donnerait des résultats sans intérêt ; Roundcube produit de vrais constats et de vrais faux positifs à trier.

**3. Pourquoi mettre Traefik devant Roundcube ?**
Roundcube n'expose ni métriques ni traces. Traefik apporte les trois signaux (métriques HTTP avec histogrammes, traces OpenTelemetry, logs JSON) sans modifier l'application, et centralise les en-têtes de sécurité, comme en production.

**4. Pourquoi GreenMail et pas MailHog ?**
Roundcube authentifie les utilisateurs en IMAP ; MailHog n'a pas d'IMAP. GreenMail fournit SMTP et IMAP et crée les comptes au démarrage. C'est un serveur de test : il est d'ailleurs devenu le goulot sous charge.

**5. Pourquoi tout en local et pas dans le cloud ?**
Coût nul, démonstration indépendante d'un fournisseur, et contrainte du sujet. La CI, elle, tourne sur GitHub, et le DAST redémarre la pile dans le runner avec le même `docker-compose.app.yml`.

### Sécurité dans la CI/CD

**6. Quelle différence entre SAST, DAST et SCA ?**
SAST lit le code sans l'exécuter (Semgrep). SCA cherche des vulnérabilités **connues** dans les composants (Trivy). DAST attaque l'application **en marche**, de l'extérieur (ZAP). Ils se complètent : l'injection SQL de la démo est vue par Semgrep, une CSP absente seulement par ZAP.

**7. Comment la politique de blocage décide-t-elle ?**
`security_gate.py` lit les rapports des outils, ramène leurs sévérités à une échelle commune, puis applique `policy.yml` : au moins 1 Critical → blocage, plus de 3 High → blocage, Medium → avertissement. Tout secret est Critical. Pour la DAST, 1 High suffit.

**8. Pourquoi « plus de 3 High » et pas zéro ?**
Bloquer à la première High rendrait la pipeline rouge en permanence sur du code tiers, et l'équipe finirait par l'ignorer. Le seuil est un choix de politique, versionné et relu en PR : on peut le durcir. La DAST, elle, bloque dès 1 High.

**9. Que se passe-t-il si un outil plante ?**
La gate bloque (*fail-closed*). Un outil qui n'a pas produit de rapport n'est pas un outil qui n'a rien trouvé.

**10. Qu'est-ce qui empêche quelqu'un de fusionner malgré une gate rouge ?**
La protection de `main` : PR obligatoire, trois checks obligatoires venant de GitHub Actions, branche à jour, `enforce_admins` (le propriétaire aussi), ni push forcé ni suppression. Un push direct est refusé (`GH006`).

**11. Comment gérez-vous une CVE sans correctif ?**
Par une exception dans `security/exceptions.yml` : responsable, justification, date, échéance (30 jours max pour une Critical, 90 pour une High). À l'échéance, la gate rebloque d'elle-même ; une alerte prévient 7 jours avant. Les résultats restent visibles partout.

**12. Pourquoi ne pas accepter un secret comme exception ?**
Un secret publié est compromis : la seule correction est la révocation. C'est pour cela que, dans la démo, la correction passe par une nouvelle branche : la clé reste dans l'historique de l'ancienne.

**13. Les outils produisent-ils beaucoup de faux positifs ?**
Oui sur le code tiers : Semgrep a donné 45 résultats sur Roundcube, presque tous des faux positifs (scripts en ligne de commande, sorties déjà échappées). C'est pourquoi le SAST sur le code amont est informatif, et seul notre code est bloquant. Chaque constat ZAP a été qualifié (rapport, § 4.8.5).

**14. Comment avez-vous sécurisé la pipeline elle-même ?**
Actions épinglées par SHA de commit, images d'outils par empreinte, binaire Gitleaks vérifié par SHA-256, permissions minimales par job. Trivy est lancé par son image officielle, pas par `trivy-action`, dont des tags ont été compromis en mars 2026.

**15. Le scan authentifié de ZAP a-t-il fonctionné ?**
L'authentification native de ZAP a échoué malgré plusieurs corrections. Plan B : un script ouvre la session comme un navigateur et passe le cookie à ZAP ; après le scan, on vérifie que la session est toujours ouverte, sinon le job échoue (pas de faux vert).

**16. À quoi sert DefectDojo si la gate décide déjà ?**
La gate décide pour **un** commit. DefectDojo garde l'**historique** : déduplication, apparition et clôture de chaque vulnérabilité, acceptations de risque. Son exporter transforme cet état en métriques pour Grafana et l'alerte « vulnérabilité critique ».

### Livraison continue

**17. Comment êtes-vous sûr que ce qui est déployé est ce qui a été analysé ?**
L'image n'est construite qu'une fois. L'archive analysée par Trivy est celle que `publication.yml` pousse sur ghcr.io, puis signe avec cosign. L'agent refuse toute image sans signature valide émise pour le workflow de `main`.

**18. Pourquoi un agent en mode pull et pas un runner auto-hébergé ?**
Le dépôt est public : un runner auto-hébergé pourrait exécuter le code de la PR de n'importe qui sur mon poste. L'agent n'ouvre aucun port : il lit le registre, comme Argo CD ou Flux.

**19. Que se passe-t-il si la nouvelle version est cassée ?**
L'agent la juge avec 6 sondes (au moins 5 réussies, dont la dernière). Sinon, il revient à la version précédente et met la version refusée sur liste noire. Démontré : image cassée **mais signée**, retour arrière en 2 min 57 s.

**20. Combien de temps entre un push et la production ?**
9 min 15 s mesurées : Sécurité 2 min, DAST 4 min 27 s, publication 1 min 19 s, déploiement vérifié 1 min 24 s. Le retour au développeur sur une PR prend environ 2 min 40 s.

### Observabilité et alerting

**21. Quelle différence entre métriques, logs et traces ?**
Une métrique est un nombre dans le temps (combien de requêtes, quelle latence) : idéale pour les alertes. Un log raconte un événement (telle connexion a échoué depuis telle IP). Une trace suit une requête à travers les services. Ici, un log d'accès contient le `TraceId` qui ouvre sa trace dans Tempo.

**22. Pourquoi une sonde qui vérifie le contenu de la page ?**
Parce que Roundcube renvoie sa page d'erreur de base de données en **HTTP 200**. Pendant le premier stress, la disponibilité affichée était de 100 % alors que la moitié des parcours échouaient. La sonde exige maintenant le formulaire de connexion.

**23. Comment détectez-vous une attaque par force brute ?**
Alloy extrait les connexions échouées des logs de Roundcube ; une règle Loki les compte par IP sur 5 min et écrit le résultat dans Prometheus ; au-delà de 10, l'alerte part. Pendant une panne IMAP, elle est inhibée (sinon chaque connexion refusée serait comptée comme un mot de passe faux).

**24. Qu'est-ce qu'un SLO et pourquoi 99 % ?**
Un objectif sur un indicateur mesuré : 99 % des parcours synthétiques (connexion, boîte, lecture, envoi) réussis sur 30 jours. 99 % laisse un budget d'environ 432 échecs par mois, compatible avec un serveur de test sur un poste. Les alertes suivent la vitesse de consommation du budget.

**25. Qu'est-ce que l'Apdex ?**
Un indice de satisfaction entre 0 et 1. Avec T = 0,5 s : une étape en moins de 0,5 s satisfait, jusqu'à 2 s elle est tolérée, au-delà ou en échec elle frustre. Apdex = (satisfaits + tolérés / 2) / total.

**26. Comment évitez-vous d'être noyé d'alertes ?**
Regroupement dans Alertmanager, inhibition des symptômes quand la cause est connue (webmail indisponible → pas d'alerte 5xx), délais `for`, alertes fondées sur des proportions plutôt que sur un échec isolé, et issues GitHub seulement pour les alertes critical.

**27. Quel est votre délai de détection ?**
Mesuré : 1 min pour une force brute, 1 min 42 s pour le webmail arrêté, 1 min 49 s pour la première issue GitHub, 4 min 10 s entre un push vulnérable et l'e-mail (dont 2 min de pipeline).

### Tests de charge

**28. Qu'avez-vous appris des tests de charge ?**
Rupture à 60 VU. L'observabilité a désigné les causes : GreenMail à court de mémoire Java, et Apache autorisé à 150 processus alors que PostgreSQL n'accepte que 100 connexions. Après trois corrections et le **même** test : rupture à 80 VU, +85 % de capacité utile, 0 refus de connexion, 3 fois plus d'e-mails envoyés.

**29. Pourquoi k6 envoie-t-il ses métriques dans Prometheus ?**
Pour voir côte à côte le point de vue client (k6) et serveur (Traefik, cAdvisor) dans les mêmes tableaux, sur la même échelle de temps, et pour que les alertes de production réagissent au test comme à un vrai trafic. Les histogrammes natifs permettent un p95 par palier.

### Limites

**30. Quelles sont les principales limites, et que feriez-vous ensuite ?**
GreenMail (tout en mémoire) reste le goulot ; tout tourne sur une seule machine ; le canal e-mail dépend du serveur mail surveillé (l'issue GitHub ne couvre que les critical) ; le DAST dure 15 min sans exploration AJAX ; le SLO n'a que quelques jours. Ensuite : Postfix + Dovecot, un webhook Discord/Slack, un full scan ZAP hebdomadaire, Renovate, et en production Kubernetes + Argo CD avec vérification des signatures à l'admission.

---

## 4. Rappels pour le jour J

- La veille et 1 h avant : checklists de [scenarios-demo.md](scenarios-demo.md) (`demo_soutenance.py --preparer` 1 h avant, puis ne plus rien pousser sur GitHub).
- Plan B : captures 21, 27, 28, 68 à 71 et 75 à 77 ; `docs/rapport.pdf` sur une clé USB.
- Chiffres à retenir : **9 min 15 s** du push à la production ; **3 010 → 770** CVE dans l'image, **0** corrigeable ; rupture **60 → 80 VU**, **+85 %** de capacité ; **~1 à 2 min** pour détecter une panne ; démonstration en **15 min**.
