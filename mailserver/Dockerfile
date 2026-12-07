# syntax=docker/dockerfile:1
# Image du serveur mail de test : GreenMail officiel (version épinglée) + agent Prometheus
# JMX exporter (phase 10), pour mesurer le tas Java et le ramasse-miettes. Le stress a
# montré que GreenMail est le goulot (OutOfMemoryError), sans que l'occupation du tas
# soit mesurable : cAdvisor ne voit que la mémoire du conteneur (tas réservé d'avance
# avec -Xms, donc toujours « plein » vu de l'extérieur).
FROM greenmail/standalone:2.1.16

# Agent téléchargé depuis la publication GitHub officielle, vérifié par empreinte SHA-256
# (celle publiée avec la version : jmx_prometheus_javaagent-1.7.0.jar.sha256).
# Mode 755 et non 644 : ADD applique aussi ce mode au dossier /opt/jmx qu'il crée ; sans
# le droit x, l'utilisateur greenmail ne pourrait pas y entrer.
ADD --chmod=755 --checksum=sha256:0ad843261c567d1924a017d542e14c40f2afff523d940c25ee000742fde4b3a9 \
    https://github.com/prometheus/jmx_exporter/releases/download/1.7.0/jmx_prometheus_javaagent-1.7.0.jar \
    /opt/jmx/jmx_prometheus_javaagent.jar
COPY --chmod=755 jmx-exporter.yml /opt/jmx/config.yml

# Explicites pour l'analyse de configuration (Trivy DS-0002, DS-0026), même si l'image de base
# tourne déjà sous l'utilisateur greenmail (UID/GID 999, numériques comme pour Roundcube) :
# jamais root, et un contrôle de santé porté par l'image (le compose garde le sien).
USER 999:999
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=10 \
  CMD ["bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/3143"]
