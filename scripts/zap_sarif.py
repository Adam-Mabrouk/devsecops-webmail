#!/usr/bin/env python3
"""Adapte le rapport SARIF de ZAP à GitHub Code Scanning (phase 8).

ZAP place l'URL testée dans artifactLocation.uri (« http://localhost:8080/?_task=… »).
Code Scanning n'accepte que des emplacements relatifs au dépôt (schéma « file ») et
refuse le fichier entier : « SARIF URI scheme "http" did not match the checkout URI
scheme "file" ». Ce script remplace chaque URL par un chemin fictif, stable et lisible,
sous « dast/ » (ex. dast/localhost_8080/_task=login), et recopie la méthode et l'URL
complètes en tête du message de l'alerte. Le reste du SARIF est conservé.

Usage : python scripts/zap_sarif.py <entrée.sarif.json> <sortie.sarif>
Bibliothèque standard uniquement.
"""
from __future__ import annotations

import json
import sys
import urllib.parse


def chemin_fictif(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    if not u.scheme.startswith("http"):
        return url
    morceaux = ["dast", (u.netloc or "inconnu").replace(":", "_")]
    morceaux += [p for p in u.path.split("/") if p]
    if u.query:
        morceaux.append(u.query)
    return urllib.parse.quote("/".join(morceaux), safe="/=&_-.,")


def convertir(sarif: dict) -> tuple[dict, int]:
    modifies = 0
    for run in sarif.get("runs", []):
        for res in run.get("results", []):
            requete = res.get("webRequest") or {}
            for loc in res.get("locations", []):
                art = loc.get("physicalLocation", {}).get("artifactLocation", {})
                url = art.get("uri", "")
                if url.startswith(("http://", "https://")):
                    art["uri"] = chemin_fictif(url)
                    art.pop("uriBaseId", None)
                    modifies += 1
                    message = res.setdefault("message", {})
                    entete = f"[{requete.get('method', 'GET')} {url}] "
                    if not message.get("text", "").startswith(entete):
                        message["text"] = entete + message.get("text", "")
    return sarif, modifies


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as f:
        sarif, n = convertir(json.load(f))
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(sarif, f, ensure_ascii=False, indent=1)
    print(f"{n} emplacement(s) converti(s) : {sys.argv[2]}")


if __name__ == "__main__":
    main()
