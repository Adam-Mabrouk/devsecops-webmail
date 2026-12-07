# DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION
# Variante VOLONTAIREMENT DÉFECTUEUSE de l'image du webmail (phase 10 bis) : sert uniquement à
# prouver le retour arrière automatique de l'agent de déploiement. Construite et publiée
# seulement à la demande (publication.yml, variante « demo-cassee », lancement manuel).
# Elle part de l'image validée (même commit) et y ajoute une configuration qui pointe la base
# de données vers un hôte inexistant : l'image démarre, mais chaque page est une erreur.
ARG IMAGE=webmail-roundcube:local
FROM ${IMAGE}

COPY --chown=33:33 zz-demo-cassee.inc.php /var/roundcube/config/zz-demo-cassee.inc.php
LABEL org.opencontainers.image.description="DEMO - image volontairement defectueuse (retour arriere)"

USER 33:33
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD curl -fsS -o /dev/null http://localhost:8080/ || exit 1
