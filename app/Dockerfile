# Image du webmail : Roundcube officiel (version épinglée) + configuration du projet.
# Construire notre propre image permet de la scanner avec Trivy dans la CI (phase 6)
# et d'y ajouter le plugin de démonstration (phase 11).
FROM roundcube/roundcubemail:1.7.7-apache

# Les fichiers *.php de /var/roundcube/config/ sont inclus automatiquement
# par le script de démarrage de l'image officielle.
COPY config/custom.inc.php /var/roundcube/config/custom.inc.php

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD curl -fsS -o /dev/null http://localhost/ || exit 1
