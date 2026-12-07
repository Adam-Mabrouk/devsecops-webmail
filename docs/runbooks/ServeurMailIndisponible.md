# ServeurMailIndisponible

> **Sévérité** : critical · **Domaine** : application · **Règle** : [`observability/prometheus/alert.rules.yml`](../../observability/prometheus/alert.rules.yml) · **Où regarder** : Grafana « Infrastructure »

## Ce que signifie l'alerte

La sonde IMAP (`a1 CAPABILITY`) ou SMTP (`EHLO`) vers GreenMail réussit moins de 80 % du temps sur 5 minutes. Le port peut rester ouvert alors que le serveur ne traite plus les commandes.

## Impact

Plus aucune connexion au webmail (IMAP) ou plus aucun envoi (SMTP). Les e-mails d'alerte, qui passent par ce SMTP, peuvent ne plus partir : l'issue GitHub reste le canal fiable.

## Diagnostic

1. Journaux : `{service="mailserver"} |= "OutOfMemoryError"`.
2. Tas Java : tableau Infrastructure (« Tas Java GreenMail »), ou `jvm_memory_used_bytes{job="greenmail-jvm", area="heap"}`.
3. Test manuel : `python -c "import imaplib; print(imaplib.IMAP4('localhost', 3143).capability())"`.

## Remédiation

- `docker compose -f docker-compose.app.yml restart mailserver` (GreenMail garde les e-mails en mémoire : ils sont perdus).
- Avant le redémarrage, si possible : alléger les boîtes (`scripts/test_charge.py`, fonction `alleger_boite`).

## Après l'incident

Si le tas était plein, regarder la tendance (alerte `TasJavaGreenMailSaturationPrevu`) et la taille des boîtes.

_Alerte critical : une issue GitHub (étiquette `incident`) est ouverte automatiquement et fermée à la résolution._
