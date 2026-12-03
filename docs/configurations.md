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
| `roundcube` | `webmail-roundcube:phase2` (construite depuis `app/`) | `8080` → 80 | Webmail |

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
| `log_driver` / `log_logins` | `stdout` / `true` | Journaux de connexion sur la sortie standard, collectés par Promtail en phase 3 |

### Variables `.env` ajoutées
`ROUNDCUBEMAIL_DES_KEY` (24 caractères, chiffrement des mots de passe en session), `MAIL_DOMAIN`, `TEST_USER_LOGIN`, `TEST_USER_PASSWORD`.
