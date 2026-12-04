<?php
// Configuration complémentaire de Roundcube pour le projet.
// Les paramètres de connexion (base, IMAP, SMTP, clé DES) sont injectés
// par variables d'environnement dans docker-compose.app.yml.

$config['product_name'] = 'Webmail DevSecOps';
$config['language'] = 'fr_FR';

// Authentification SMTP avec les identifiants de l'utilisateur connecté.
$config['smtp_user'] = '%u';
$config['smtp_pass'] = '%p';

// Le serveur de test GreenMail n'utilise pas TLS sur les ports 3143/3025.
$config['imap_conn_options'] = null;
$config['smtp_conn_options'] = null;

// Durcissement minimal.
$config['login_autocomplete'] = 0;   // pas de mémorisation du mot de passe par le navigateur
$config['session_lifetime'] = 30;    // minutes
$config['ip_check'] = true;          // la session est liée à l'adresse IP
$config['x_frame_options'] = 'sameorigin';
// Cookies de session SameSite=Strict (phase 8, alerte ZAP 10054) : le navigateur ne les
// envoie pas sur une requête venant d'un autre site (défense CSRF en plus du jeton
// _token de Roundcube). HttpOnly est déjà le défaut ; Secure attend HTTPS (use_https).
$config['session_samesite'] = 'Strict';
$config['use_https'] = false;        // environnement local uniquement (pas de TLS)

// Roundcube est derrière Traefik : seule l'IP fixe de Traefik est autorisée à
// transmettre l'adresse réelle du client (en-tête X-Forwarded-For).
$config['proxy_whitelist'] = ['172.30.0.10'];

// En-tête Host de confiance (phase 8, constat Semgrep request-host-used) : Roundcube
// construit certaines URL et le domaine des Message-ID à partir de l'en-tête Host, que
// le client contrôle. Un Host non listé est remplacé par « localhost » (et journalisé),
// ce qui neutralise l'empoisonnement de liens par en-tête Host. Le port est ignoré.
//   localhost, 127.0.0.1 : navigateur via Traefik (http://localhost:8080)
//   traefik              : sonde blackbox et ZAP depuis le réseau webmail-net
//   roundcube            : sonde blackbox directe (sans Traefik)
$config['trusted_host_patterns'] = ['localhost', '127.0.0.1', 'traefik', 'roundcube'];

// Journaux sur la sortie standard : collectés par Alloy et envoyés à Loki.
$config['log_driver'] = 'stdout';
$config['log_logins'] = true;
