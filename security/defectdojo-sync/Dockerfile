# Synchronisation automatique GitHub Actions -> DefectDojo (phase 10 bis).
# Contexte de construction : racine du dépôt (voir docker-compose.security.yml), réduit par
# security/defectdojo-sync/Dockerfile.dockerignore aux deux seuls fichiers copiés.
FROM python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

COPY security/defectdojo-sync/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --require-hashes -r /app/requirements.txt \
 && mkdir /donnees && chown 65534:65534 /donnees
COPY scripts/sync_defectdojo.py /app/sync_defectdojo.py

USER 65534:65534
ENV PYTHONUNBUFFERED=1
EXPOSE 9121
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9121/metrics', timeout=4)" || exit 1
# Toutes les 5 minutes : nouvelle exécution terminée de security.yml ou deploy-dast.yml sur main
# -> téléchargement de ses rapports -> réimport dans DefectDojo -> exceptions.
ENTRYPOINT ["python", "/app/sync_defectdojo.py", "--boucle", "300", "--dossier", "/donnees", \
            "--exceptions", "/config/exceptions.yml"]
