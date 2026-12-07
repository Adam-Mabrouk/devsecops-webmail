# ForceBruteConnexion

> **Sévérité** : critical · **Domaine** : securite · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Sécurité »

## Ce que signifie l'alerte

Plus de 10 connexions échouées en 5 minutes depuis une même adresse IP (règle Loki). Inhibée pendant une panne IMAP.

## Impact

Tentative de deviner un mot de passe ; un compte peut être compromis.

## Diagnostic

1. Tableau Sécurité : comptes visés, adresse source, chronologie.
2. Loki : `{service="roundcube", event="login", result="failure"} | client_ip="<ip>"`.
3. Une connexion réussie depuis cette adresse ensuite ? (même requête, `result="success"`).

## Remédiation

- Bloquer l'adresse sur Traefik (middleware `ipAllowList` inversé ou pare-feu de l'hôte).
- Compte visé : changer son mot de passe si une connexion a réussi.

## Après l'incident

Envisager une limitation de débit (middleware `rateLimit` de Traefik) sur `/?_task=login`.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
