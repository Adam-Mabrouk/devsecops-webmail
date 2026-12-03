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
$config['use_https'] = false;        // environnement local uniquement (pas de TLS)

// Roundcube est derrière Traefik : seule l'IP fixe de Traefik est autorisée à
// transmettre l'adresse réelle du client (en-tête X-Forwarded-For).
$config['proxy_whitelist'] = ['172.30.0.10'];

// Journaux sur la sortie standard : collectés par Alloy et envoyés à Loki.
$config['log_driver'] = 'stdout';
$config['log_logins'] = true;
