# Webhook Alertmanager -> issues GitHub (phase 10 bis). Bibliothèque standard uniquement.
FROM python:3.13.18-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
COPY webhook.py /app/webhook.py
USER 65534:65534
ENV PYTHONUNBUFFERED=1
EXPOSE 9131
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:9131/metrics', timeout=4)" || exit 1
ENTRYPOINT ["python", "/app/webhook.py"]
