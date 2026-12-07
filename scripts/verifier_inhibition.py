#!/usr/bin/env python3
"""Vérifie l'inhibition de ForceBruteConnexion par ImapEnEchecRecent dans Alertmanager (phase 10).

promtool teste les règles de Prometheus, pas Alertmanager. Ce script envoie deux alertes
synthétiques à l'API d'Alertmanager (label verification="inhibition", pour ne rien mélanger
aux vraies alertes) :
  1. ImapEnEchecRecent (la panne IMAP) ;
  2. ForceBruteConnexion (des connexions échouées) ;
puis vérifie que la seconde est « suppressed », inhibée par la première, et les expire.
ForceBruteConnexion attend 45 s avant le premier envoi (route dédiée) et reste inhibée
pendant tout le test : aucun e-mail ne part.

    python scripts/verifier_inhibition.py

Bibliothèque standard uniquement. Code de sortie 0 si l'inhibition fonctionne, 1 sinon.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request

ALERTMANAGER = os.environ.get("ALERTMANAGER_URL", "http://127.0.0.1:9093")
MARQUE = {"verification": "inhibition"}


def envoyer(alertes: list[dict]) -> None:
    req = urllib.request.Request(f"{ALERTMANAGER}/api/v2/alerts", data=json.dumps(alertes).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(req, timeout=10).read()


def alerte(nom: str, labels: dict, fin: dt.datetime) -> dict:
    return {"labels": {"alertname": nom, **MARQUE, **labels},
            "annotations": {"titre": f"{nom} (vérification de l'inhibition)"},
            "startsAt": dt.datetime.now(dt.timezone.utc).isoformat(), "endsAt": fin.isoformat()}


def etat(nom: str) -> dict | None:
    filtre = urllib.parse.urlencode([("filter", f'alertname="{nom}"'), ("filter", 'verification="inhibition"')])
    with urllib.request.urlopen(f"{ALERTMANAGER}/api/v2/alerts?{filtre}", timeout=10) as r:
        res = json.load(r)
    return res[0]["status"] if res else None


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # console Windows
    maintenant = dt.datetime.now(dt.timezone.utc)
    dans_2_min = maintenant + dt.timedelta(minutes=2)
    source = alerte("ImapEnEchecRecent", {"severity": "info", "service": "mailserver", "cible": "IMAP (GreenMail)"},
                    dans_2_min)
    cible = alerte("ForceBruteConnexion", {"severity": "critical", "service": "roundcube",
                                           "client_ip": "192.0.2.99"}, dans_2_min)
    envoyer([source])
    time.sleep(1)
    envoyer([cible])
    time.sleep(2)
    statut = etat("ForceBruteConnexion")
    print(f"ForceBruteConnexion pendant une panne IMAP : {statut}")
    ok = bool(statut) and statut["state"] == "suppressed" and statut.get("inhibitedBy")
    # Nettoyage : la cible d'abord (toujours inhibée tant que la source est active), puis la source.
    passe = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
    for a in (cible, source):
        a["endsAt"] = passe.isoformat()
        envoyer([a])
    print("OK : ForceBruteConnexion est inhibée par ImapEnEchecRecent" if ok
          else "ÉCHEC : ForceBruteConnexion n'est pas inhibée")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
