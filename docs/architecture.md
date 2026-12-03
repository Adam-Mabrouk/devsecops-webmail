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

La justification détaillée de chaque outil est ajoutée lors des phases correspondantes.

### Application (phase 2)

```mermaid
flowchart LR
    user[Navigateur] -->|HTTP :8080| rc[Roundcube 1.7.7<br/>Apache + PHP]
    rc -->|SQL :5432| pg[(PostgreSQL 17)]
    rc -->|IMAP :3143| gm[GreenMail 2.1<br/>SMTP + IMAP]
    rc -->|SMTP :3025| gm
    subgraph webmail-net
        rc
        pg
        gm
    end
```

- **Roundcube** : webmail open source largement déployé, en PHP, avec une image Docker officielle maintenue. C'est une cible réaliste pour les outils SAST, SCA et DAST.
- **PostgreSQL** plutôt que SQLite : un vrai serveur de base de données, plus proche d'un déploiement réel et supervisable en phase 3.
- **GreenMail** plutôt que MailHog : Roundcube authentifie les utilisateurs par **IMAP**, et MailHog ne fournit que SMTP et une interface web. GreenMail fournit SMTP et IMAP, crée les comptes de test au démarrage et vérifie les mots de passe.
- **Image Roundcube construite par le projet** (`app/Dockerfile`) : elle porte notre configuration, sera scannée par Trivy et recevra le plugin vulnérable de démonstration.
