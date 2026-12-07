# Agent de déploiement continu (phase 10 bis) : Python + binaires docker, docker compose et
# cosign, tous copiés depuis leurs images officielles épinglées par version ET empreinte.
FROM docker:29.10.1-cli@sha256:4e60c31615e83523afbb59773b25d055c0da9edcd5f80a4c6a6eebad49de1a25 AS docker
FROM ghcr.io/sigstore/cosign/cosign:v3.1.6@sha256:7d08ec40d6f6fd9ced81a498c367ee6d4dd90d73218f58a791f78661bdbef769 AS cosign

FROM python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
COPY --from=cosign /ko-app/cosign /usr/local/bin/cosign
COPY agent.py /app/agent.py
# Dossier d'état (volume) : un volume neuf hérite de ce propriétaire.
RUN mkdir /etat && chown 65534:65534 /etat

# Utilisateur sans privilèges : l'accès à Docker passe par le proxy du socket (réseau
# interne), pas par le socket monté. HOME : cache de cosign (racine de confiance Sigstore).
USER 65534:65534
ENV HOME=/etat PYTHONUNBUFFERED=1
EXPOSE 9130
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9130/metrics', timeout=4)" || exit 1
ENTRYPOINT ["python", "/app/agent.py"]
