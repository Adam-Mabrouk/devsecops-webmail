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
