# Image du webmail : Roundcube officiel (version épinglée) + configuration du projet.
# Construire notre propre image permet de la scanner avec Trivy dans la CI (phase 6)
# et d'y ajouter le plugin de démonstration (phase 11).
FROM roundcube/roundcubemail:1.7.7-apache

# Durcissement (phase 6, suite au scan Trivy de l'image) :
#  1. mises à jour de sécurité Debian publiées depuis la construction de l'image officielle
#     (ex. OpenSSL : 6 vulnérabilités High corrigeables) ;
#  2. suppression de la chaîne de compilation laissée par l'image PHP (gcc, g++, make,
#     autoconf, en-têtes du noyau…) : inutile à l'exécution, elle portait ~2 200 CVE,
#     dont 3 Critical (linux-libc-dev), et un compilateur aide un attaquant.
# Garde-fou : la construction échoue si la liste des modules PHP change.
RUN set -eux; \
    php -m > /tmp/php-modules-avant; \
    apt-get update; \
    apt-get upgrade -y --no-install-recommends; \
    apt-get purge -y --auto-remove \
        autoconf dpkg-dev file g++ gcc make pkg-config re2c \
        libc6-dev linux-libc-dev libglib2.0-dev; \
    rm -rf /var/lib/apt/lists/*; \
    php -m > /tmp/php-modules-apres; \
    diff /tmp/php-modules-avant /tmp/php-modules-apres; \
    rm /tmp/php-modules-*

# Exécution sans root (phase 7, constat Trivy DS-0002) :
#  - Apache écoute sur 8080 : un port < 1024 exigerait root ou la capacité NET_BIND_SERVICE ;
#  - le script de démarrage de l'image officielle n'écrit que dans des dossiers déjà
#    possédés par www-data (/var/www/html, /var/run/apache2…) ; le dossier temporaire,
#    monté en volume, est créé ici avec le bon propriétaire (un volume neuf en hérite).
# Conséquence : un attaquant qui exploiterait PHP obtiendrait www-data dans le conteneur,
# sans possibilité de redevenir root (no-new-privileges et cap_drop ALL dans le compose).
RUN set -eux; \
    sed -i 's/^Listen 80$/Listen 8080/' /etc/apache2/ports.conf; \
    sed -i 's/<VirtualHost \*:80>/<VirtualHost *:8080>/' /etc/apache2/sites-available/000-default.conf; \
    grep -q '^Listen 8080$' /etc/apache2/ports.conf; \
    grep -q '<VirtualHost \*:8080>' /etc/apache2/sites-available/000-default.conf; \
    mkdir -p /tmp/roundcube-temp; \
    chown www-data:www-data /tmp/roundcube-temp; \
    # Pas de version d'Apache ni de Debian dans les en-têtes et les pages d'erreur
    # (phase 8, alerte ZAP 10009 « In Page Banner Information Leak »).
    printf 'ServerTokens Prod\nServerSignature Off\n' > /etc/apache2/conf-available/zz-masquage.conf; \
    a2enconf zz-masquage

# Nombre maximal de processus Apache aligné sur PostgreSQL (phase 10, optimisation).
# Roundcube ouvre une connexion à la base par requête HTTP : avec 150 processus Apache pour
# max_connections = 100, le stress a produit 136 391 refus « too many clients », que Roundcube
# transforme en pages d'erreur renvoyées en HTTP 200. 80 processus laissent une marge de
# 17 connexions sous les 97 disponibles (100 - 3 réservées au superutilisateur) pour
# l'administration et la maintenance. Au-delà, les requêtes attendent dans la file d'Apache
# (ListenBacklog) au lieu d'échouer. 80 processus tiennent aussi dans les 512 Mio du conteneur.
# À modifier avec max_connections (docker-compose.app.yml, service db).
RUN set -eux; \
    sed -i 's/^\(\s*MaxRequestWorkers\s\+\)150$/\180/' /etc/apache2/mods-available/mpm_prefork.conf; \
    grep -Eq '^\s*MaxRequestWorkers\s+80$' /etc/apache2/mods-available/mpm_prefork.conf

# Les fichiers *.php de /var/roundcube/config/ sont inclus automatiquement
# par le script de démarrage de l'image officielle.
COPY config/custom.inc.php /var/roundcube/config/custom.inc.php

# Plugin de démonstration de la phase 11 (recherche rapide dans le carnet d'adresses)
# et son activation (incluse après ROUNDCUBEMAIL_PLUGINS par le script de démarrage).
# Copié dans l'arbre source que le script de démarrage recopie dans /var/www/html :
# un dossier créé directement dans /var/www/html (propriété de root) ferait échouer
# cette copie, faite en www-data (constaté : erreur 500, plugins archive et
# zipdownload introuvables).
COPY plugins/annuaire_demo/ /usr/src/roundcubemail/plugins/annuaire_demo/
COPY config/annuaire_demo.inc.php /var/roundcube/config/annuaire_demo.inc.php

# www-data (UID/GID numériques : vérifiables par Kubernetes « runAsNonRoot »)
USER 33:33
EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD curl -fsS -o /dev/null http://localhost:8080/ || exit 1
