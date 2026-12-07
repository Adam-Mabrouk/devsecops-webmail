"""Test fonctionnel du webmail déployé (phase 10 bis, job « Tests » de la pipeline).

Parcours réel à travers Traefik, comme un utilisateur : page de connexion, mot de passe
refusé, connexion, boîte de réception, envoi d'un e-mail, réception (IMAP) puis lecture
dans Roundcube, déconnexion ; et les en-têtes de sécurité posés par Traefik.

Ignoré sans pile démarrée. Variables : WEBMAIL_URL (ex. http://localhost:8080),
WEBMAIL_UTILISATEUR, WEBMAIL_MOT_DE_PASSE, IMAP_HOTE (défaut localhost), IMAP_PORT (3143).
"""
import http.cookiejar
import imaplib
import os
import re
import time
import urllib.parse
import urllib.request
import uuid

import pytest

CIBLE = os.environ.get("WEBMAIL_URL", "").rstrip("/")
UTILISATEUR = os.environ.get("WEBMAIL_UTILISATEUR", "")
MOT_DE_PASSE = os.environ.get("WEBMAIL_MOT_DE_PASSE", "")
pytestmark = pytest.mark.skipif(not (CIBLE and UTILISATEUR and MOT_DE_PASSE),
                                reason="pile non démarrée (WEBMAIL_URL, WEBMAIL_UTILISATEUR, WEBMAIL_MOT_DE_PASSE)")


class Navigateur:
    def __init__(self):
        self.ouvreur = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.ouvreur.addheaders = [("User-Agent", "Mozilla/5.0 (compatible; test-fonctionnel; webmail-devsecops)")]

    def lire(self, chemin, donnees=None, entetes=None):
        req = urllib.request.Request(CIBLE + chemin, headers=entetes or {},
                                     data=urllib.parse.urlencode(donnees).encode() if donnees else None)
        with self.ouvreur.open(req, timeout=30) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")

    def connexion(self, mot_de_passe):
        _, _, page = self.lire("/?_task=login")
        jeton = re.search(r'name="_token" value="([^"]+)"', page).group(1)
        return self.lire("/?_task=login", {"_token": jeton, "_task": "login", "_action": "login",
                                           "_timezone": "Europe/Paris", "_url": "", "_user": UTILISATEUR,
                                           "_pass": mot_de_passe})


def test_page_de_connexion_et_en_tetes_de_securite():
    statut, entetes, page = Navigateur().lire("/?_task=login")
    assert statut == 200 and 'id="rcmloginuser"' in page
    assert entetes.get("X-Content-Type-Options") == "nosniff"
    assert "frame-ancestors 'self'" in entetes.get("Content-Security-Policy", "")
    assert entetes.get("X-Frame-Options") == "SAMEORIGIN"
    assert not entetes.get("Server") and not entetes.get("X-Powered-By")   # bannières masquées


def test_mauvais_mot_de_passe_refuse():
    try:
        statut, _, page = Navigateur().connexion("mauvais-mot-de-passe")
    except urllib.error.HTTPError as e:      # Roundcube répond 401 à un échec de connexion
        statut, page = e.code, e.read().decode("utf-8", "replace")
    assert statut == 401 or "_task=logout" not in page


def test_parcours_complet_connexion_envoi_reception_lecture():
    n = Navigateur()
    statut, _, page = n.connexion(MOT_DE_PASSE)
    assert statut == 200 and "_task=logout" in page, "connexion refusée"
    jeton = re.search(r'"request_token":"([^"]+)"', page).group(1)
    ajax = {"X-Roundcube-Request": jeton, "X-Requested-With": "XMLHttpRequest"}

    _, _, liste = n.lire("/?_task=mail&_action=list&_mbox=INBOX&_page=1&_remote=1", entetes=ajax)
    assert liste.startswith("{"), "liste de la boîte de réception illisible"

    sujet = f"Test fonctionnel {uuid.uuid4().hex[:8]}"
    _, _, redaction = n.lire("/?_task=mail&_action=compose")
    compose_id = re.search(r'"compose_id":"([^"]+)"', redaction).group(1)
    identite = re.search(r'name="_from"[^>]*>\s*<option value="(\d+)"', redaction).group(1)
    _, _, envoi = n.lire("/?_task=mail&_framed=1", {
        "_token": jeton, "_task": "mail", "_action": "send", "_id": compose_id, "_attachments": "",
        "_from": identite, "_to": UTILISATEUR, "_subject": sujet, "_message": "Corps du test fonctionnel.\n",
        "_is_html": "0", "_priority": "0", "_store_target": "", "_draft_saveid": "", "_draft": ""})
    assert "sent_successfully" in envoi, "envoi refusé"

    # Réception vérifiée côté serveur (IMAP), indépendamment de Roundcube.
    imap = imaplib.IMAP4(os.environ.get("IMAP_HOTE", "localhost"), int(os.environ.get("IMAP_PORT", "3143")))
    imap.login(UTILISATEUR, MOT_DE_PASSE)
    uid = None
    for _ in range(20):
        imap.select("INBOX")
        _, trouves = imap.uid("search", None, f'(SUBJECT "{sujet}")')
        if trouves[0]:
            uid = trouves[0].split()[-1].decode()
            break
        time.sleep(0.5)
    imap.logout()
    assert uid, "e-mail envoyé mais jamais reçu"

    _, _, lecture = n.lire(f"/?_task=mail&_mbox=INBOX&_uid={uid}&_action=show")
    assert 'id="messagebody"' in lecture and "Corps du test fonctionnel." in lecture

    _, _, fin = n.lire(f"/?_task=logout&_token={jeton}")
    assert 'id="rcmloginuser"' in fin
