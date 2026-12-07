# SignatureImageRefusee

> **Sévérité** : critical · **Domaine** : securite · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Application »

## Ce que signifie l'alerte

Une image est apparue sur `ghcr.io/…/webmail-roundcube:main` sans signature valide du workflow `publication.yml` de `main`. L'agent ne l'a pas déployée.

## Impact

Aucun déploiement, mais signe possible de compromission du registre ou d'un jeton.

## Diagnostic

1. GitHub, onglet Packages : qui a publié la version, quand, depuis quel workflow ?
2. `cosign verify --certificate-identity https://github.com/Adam-Mabrouk/devsecops-webmail/.github/workflows/publication.yml@refs/heads/main --certificate-oidc-issuer https://token.actions.githubusercontent.com <image>@<empreinte>`.
3. Journal d'audit du dépôt (Settings, Security log).

## Remédiation

- Supprimer la version suspecte du paquet.
- Révoquer les jetons ayant le droit `write:packages` ; republier par la chaîne normale (fusion sur main).

## Après l'incident

Traiter comme un incident de sécurité : chronologie, cause, jetons renouvelés.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
