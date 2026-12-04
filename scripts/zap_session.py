#!/usr/bin/env python3
"""Connexion à Roundcube pour le scan ZAP authentifié (phase 8, « plan B »).

Pourquoi : l'authentification « browser-based » de ZAP 2.17.1 se connecte bien
(Roundcube journalise « Successful login »), mais ZAP ne réutilise pas la session
obtenue : toutes ses requêtes de vérification reçoivent la page de connexion
(insight.auth.failure = 100 %). Ce script fait la connexion lui-même, comme un
navigateur, et rend l'en-tête Cookie que ZAP injecte dans ses requêtes (job replacer).

Déroulé : GET de la page de connexion (cookie de pré-session + jeton CSRF « _token »),
POST _task=login/_action=login avec _user/_pass, puis vérification : la boîte de
réception doit contenir le lien de déconnexion.

Usage (identifiants lus dans l'environnement, jamais en argument) :
    ZAP_UTILISATEUR=… ZAP_MOT_DE_PASSE=… python scripts/zap_session.py --cible http://localhost:8080
        → écrit « roundcube_sessid=…; roundcube_sessauth=… » sur la sortie standard
    python scripts/zap_session.py --cible … --verifier "<cookie>"
        → code 0 si la session est toujours valide (contrôle après le scan)

Contraintes Roundcube : ip_check=true lie la session à l'adresse IP ; le script doit
donc tourner sur la même machine que ZAP (même IP vue par Traefik). Le cookie
roundcube_sessauth reste valide de 30 à 45 min (session_lifetime = 30).
Bibliothèque standard uniquement.
"""
from __future__ import annotations

import argparse
import http.cookiejar
import os
import re
import sys
import urllib.parse
import urllib.request

MARQUEUR_CONNECTE = "_task=logout"
MARQUEUR_DECONNECTE = 'id="rcmloginuser"'


class SansRedirection(urllib.request.HTTPRedirectHandler):
    """Garde la réponse 302 du login (ses Set-Cookie sont lus par le cookiejar)."""

    def redirect_request(self, *args, **kwargs):
        return None


def ouvrir(cible: str, jar: http.cookiejar.CookieJar | None = None, redirections: bool = True):
    gestionnaires = [urllib.request.HTTPCookieProcessor(jar or http.cookiejar.CookieJar())]
    if not redirections:
        gestionnaires.append(SansRedirection())
    o = urllib.request.build_opener(*gestionnaires)
    o.addheaders = [("User-Agent", "Mozilla/5.0 (compatible; OWASP-ZAP-DAST; webmail-devsecops)")]
    return o


def lire(opener, url: str, donnees: dict | None = None, entetes: dict | None = None,
         jar: http.cookiejar.CookieJar | None = None) -> tuple[int, str]:
    corps = urllib.parse.urlencode(donnees).encode() if donnees is not None else None
    req = urllib.request.Request(url, data=corps, headers=entetes or {})
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:        # 302 sans redirection, 401…
        if jar is not None:                    # urllib ignore les Set-Cookie d'une « erreur »
            jar.extract_cookies(e, req)
        return e.code, e.read().decode("utf-8", "replace")


def session_valide(cible: str, cookie: str) -> bool:
    _, page = lire(ouvrir(cible), f"{cible}/?_task=mail&_mbox=INBOX", entetes={"Cookie": cookie})
    return MARQUEUR_CONNECTE in page and MARQUEUR_DECONNECTE not in page


def connexion(cible: str, utilisateur: str, mot_de_passe: str) -> str:
    jar = http.cookiejar.CookieJar()
    opener = ouvrir(cible, jar, redirections=False)
    _, page = lire(opener, f"{cible}/?_task=login")
    jeton = re.search(r'name="_token" value="([^"]+)"', page)
    if not jeton:
        sys.exit("Jeton CSRF « _token » introuvable dans la page de connexion")
    statut, _ = lire(opener, f"{cible}/?_task=login", {
        "_token": jeton.group(1), "_task": "login", "_action": "login",
        "_timezone": "Europe/Paris", "_url": "", "_user": utilisateur, "_pass": mot_de_passe,
    }, jar=jar)
    cookies = {c.name: c.value for c in jar if c.name.startswith("roundcube_")}
    if statut != 302 or "roundcube_sessauth" not in cookies:
        sys.exit(f"Connexion refusée (HTTP {statut}, cookies : {sorted(cookies)})")
    cookie = "; ".join(f"{k}={cookies[k]}" for k in ("roundcube_sessid", "roundcube_sessauth"))
    if not session_valide(cible, cookie):
        sys.exit("Connexion acceptée mais la boîte de réception n'est pas accessible avec le cookie")
    return cookie


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cible", required=True, help="URL du webmail, sans / final")
    p.add_argument("--verifier", metavar="COOKIE", help="vérifie qu'une session est toujours valide")
    a = p.parse_args()
    cible = a.cible.rstrip("/")
    if a.verifier:
        ok = session_valide(cible, a.verifier)
        print("session toujours valide" if ok else "session expirée ou fermée", file=sys.stderr)
        sys.exit(0 if ok else 1)
    utilisateur, mot_de_passe = os.environ.get("ZAP_UTILISATEUR"), os.environ.get("ZAP_MOT_DE_PASSE")
    if not utilisateur or not mot_de_passe:
        sys.exit("Variables ZAP_UTILISATEUR et ZAP_MOT_DE_PASSE requises")
    print(connexion(cible, utilisateur, mot_de_passe))


if __name__ == "__main__":
    main()
