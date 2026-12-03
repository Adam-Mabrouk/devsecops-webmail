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
