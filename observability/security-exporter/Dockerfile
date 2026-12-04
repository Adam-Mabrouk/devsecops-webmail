# Exporter Prometheus des métriques de sécurité (phase 9) : DefectDojo, exceptions.yml, GitHub Actions.
FROM python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --require-hashes -r /app/requirements.txt

COPY exporter.py /app/exporter.py

# Utilisateur sans privilèges (UID numérique)
USER 65534:65534
EXPOSE 9120
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9120/metrics', timeout=4)" || exit 1

ENTRYPOINT ["python", "/app/exporter.py"]
