# Architecture

> Document complété au fil des phases.

## Vue d'ensemble (prévisionnelle)

```mermaid
flowchart LR
    dev[Développeur] -->|push / PR| gh[GitHub]
    gh --> ci[GitHub Actions]
    ci --> sast[Semgrep / Gitleaks / Trivy]
    ci --> dast[OWASP ZAP]
    sast --> gate{security_gate.py}
    dast --> gate
    sast --> dd[DefectDojo]
    dast --> dd
    gate -->|OK| deploy[Déploiement Docker Compose]
    deploy --> app[Roundcube + PostgreSQL + Mail de test]
    app --> obs[Prometheus / Loki / Tempo]
    dd --> obs
    obs --> graf[Grafana]
    obs --> am[Alertmanager]
    k6[k6] --> app
    k6 --> obs
```

## Choix techniques

La justification détaillée de chaque outil sera ajoutée lors des phases correspondantes.
