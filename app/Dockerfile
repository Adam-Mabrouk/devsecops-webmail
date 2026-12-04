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

# Les fichiers *.php de /var/roundcube/config/ sont inclus automatiquement
# par le script de démarrage de l'image officielle.
COPY config/custom.inc.php /var/roundcube/config/custom.inc.php

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD curl -fsS -o /dev/null http://localhost/ || exit 1
