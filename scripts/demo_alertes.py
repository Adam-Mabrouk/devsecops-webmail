"""Démonstration de l'alerting (phase 5) : déclenche trois alertes et vérifie les e-mails.

Scénarios :
  arret       arrête Roundcube        -> WebmailIndisponible + ConteneurArrete (critical)
  bruteforce  15 connexions échouées  -> ForceBruteConnexion (critical)
  cpu         boucle CPU dans Roundcube -> CpuConteneurEleve (warning)
  tout        bruteforce + cpu en parallèle, puis arret

Pour chaque alerte, le script attend :
  1. l'alerte « firing » dans Prometheus ;
  2. l'e-mail « [ALERTE …] » dans la boîte alertes@<MAIL_DOMAIN> (lu en IMAP sur GreenMail) ;
  3. après la fin de la panne, l'e-mail « [RÉSOLU] ».

    python scripts/demo_alertes.py tout --captures

--captures prend les captures d'alertes (Prometheus, Alertmanager, e-mail dans Roundcube)
au bon moment, avec scripts/captures.py (Playwright, environnement .venv).
"""

from __future__ import annotations

import argparse
import email
import http.cookiejar
import imaplib
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from email.header import decode_header, make_header
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
WEBMAIL = "http://localhost:8080"
PROMETHEUS = "http://127.0.0.1:9090"
COMPOSE_APP = ["docker", "compose", "-f", str(RACINE / "docker-compose.app.yml")]
DEBUT = time.time()


def lire_env() -> dict[str, str]:
    env = {}
    for ligne in (RACINE / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in ligne and not ligne.lstrip().startswith("#"):
            cle, valeur = ligne.split("=", 1)
            env[cle.strip()] = valeur.strip()
    return env


ENV = lire_env()


def journal(message: str) -> None:
    ecoule = int(time.time() - DEBUT)
    print(f"[{time.strftime('%H:%M:%S')} +{ecoule // 60:02d}:{ecoule % 60:02d}] {message}", flush=True)


def attendre(condition, description: str, delai: int, pas: int = 5):
    """Appelle condition() jusqu'à ce qu'elle renvoie une valeur vraie (ou échec après délai s)."""
    limite = time.time() + delai
    while time.time() < limite:
        resultat = condition()
        if resultat:
            return resultat
        time.sleep(pas)
    raise TimeoutError(f"délai dépassé ({delai} s) : {description}")


# ------------------------------------------------------------------ Prometheus
def alertes_actives(nom: str) -> list[dict]:
    with urllib.request.urlopen(f"{PROMETHEUS}/api/v1/alerts", timeout=10) as r:
        alertes = json.load(r)["data"]["alerts"]
    return [a for a in alertes if a["labels"]["alertname"] == nom and a["state"] == "firing"]


# ------------------------------------------------------------------------ IMAP
class BoiteAlertes:
    """Boîte alertes@<MAIL_DOMAIN> sur GreenMail : repère les nouveaux e-mails."""

    def __init__(self) -> None:
        self.adresse = f"alertes@{ENV['MAIL_DOMAIN']}"
        self.vus = set(self._objets())

    def _objets(self) -> list[str]:
        imap = imaplib.IMAP4("127.0.0.1", 3143)
        try:
            imap.login(self.adresse, ENV["ALERT_MAILBOX_PASSWORD"])
            imap.select("INBOX", readonly=True)
            _, donnees = imap.search(None, "ALL")
            objets = []
            for num in donnees[0].split():
                _, brut = imap.fetch(num, "(BODY.PEEK[HEADER.FIELDS (SUBJECT MESSAGE-ID)])")
                entete = email.message_from_bytes(brut[0][1])
                objets.append(f"{entete['Message-ID']}|{make_header(decode_header(entete['Subject'] or ''))}")
            return objets
        finally:
            imap.logout()

    def vider(self) -> None:
        """Supprime tous les e-mails de la boîte (démonstration rejouable sur une boîte propre)."""
        imap = imaplib.IMAP4("127.0.0.1", 3143)
        try:
            imap.login(self.adresse, ENV["ALERT_MAILBOX_PASSWORD"])
            imap.select("INBOX")
            _, donnees = imap.search(None, "ALL")
            for num in donnees[0].split():
                imap.store(num, "+FLAGS", r"\Deleted")
            imap.expunge()
        finally:
            imap.logout()
        self.vus = set()

    def attendre(self, *motifs: str, delai: int = 600) -> str:
        """Attend un nouvel e-mail dont l'objet contient tous les motifs ; renvoie l'objet."""
        def nouveau():
            for cle in self._objets():
                if cle not in self.vus and all(m in cle for m in motifs):
                    self.vus.add(cle)
                    return cle.split("|", 1)[1]
            return None
        objet = attendre(nouveau, "e-mail " + " + ".join(motifs), delai, pas=10)
        journal(f"  e-mail reçu : « {objet} »")
        return objet


# ------------------------------------------------------------------ scénarios
def connexions_echouees(nombre: int) -> None:
    """Tentatives de connexion avec un mauvais mot de passe, comme un robot de force brute."""
    comptes = ["admin", "root", "postmaster", "test", "contact"]
    for i in range(nombre):
        jarre = http.cookiejar.CookieJar()
        ouvreur = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jarre))
        ouvreur.addheaders = [("User-Agent", "demo-force-brute/1.0")]
        page = ouvreur.open(WEBMAIL + "/", timeout=15).read().decode("utf-8", "replace")
        jeton = re.search(r'name="_token" value="([^"]+)"', page).group(1)
        donnees = urllib.parse.urlencode({
            "_token": jeton, "_task": "login", "_action": "login", "_timezone": "Europe/Paris", "_url": "",
            "_user": f"{comptes[i % len(comptes)]}@{ENV['MAIL_DOMAIN']}", "_pass": f"essai-{i}",
        }).encode()
        try:
            ouvreur.open(WEBMAIL + "/?_task=login", donnees, timeout=15)
        except urllib.error.HTTPError as e:   # Roundcube répond 401 à un échec de connexion
            if e.code != 401:
                raise
    journal(f"  {nombre} connexions échouées envoyées depuis l'hôte")


def demarrer_bruteforce(boite: BoiteAlertes) -> None:
    journal("FORCE BRUTE : 15 connexions échouées en quelques secondes")
    connexions_echouees(15)


def verifier_bruteforce(boite: BoiteAlertes) -> None:
    attendre(lambda: alertes_actives("ForceBruteConnexion"), "ForceBruteConnexion firing", 300)
    journal("  Prometheus : ForceBruteConnexion = firing")
    boite.attendre("[ALERTE CRITICAL]", "Force brute")


def resolution_bruteforce(boite: BoiteAlertes) -> None:
    journal("  attente de la résolution (la fenêtre de 5 min doit se vider)")
    boite.attendre("[RÉSOLU]", "Force brute", delai=900)


def demarrer_cpu(boite: BoiteAlertes, duree: int) -> None:
    journal(f"CPU : boucle infinie dans le conteneur roundcube pendant {duree} s")
    subprocess.run(COMPOSE_APP + ["exec", "-d", "roundcube", "timeout", str(duree), "sh", "-c",
                                  "while :; do :; done"], check=True)


def verifier_cpu(boite: BoiteAlertes) -> None:
    attendre(lambda: alertes_actives("CpuConteneurEleve"), "CpuConteneurEleve firing", 420)
    journal("  Prometheus : CpuConteneurEleve = firing")
    boite.attendre("[ALERTE WARNING]", "CPU élevé")


def resolution_cpu(boite: BoiteAlertes) -> None:
    journal("  attente de la résolution (fin de la boucle CPU)")
    boite.attendre("[RÉSOLU]", "CPU élevé", delai=900)


def scenario_arret(boite: BoiteAlertes, panne: int) -> None:
    journal("ARRÊT : docker compose stop roundcube")
    subprocess.run(COMPOSE_APP + ["stop", "roundcube"], check=True, capture_output=True)
    attendre(lambda: alertes_actives("WebmailIndisponible"), "WebmailIndisponible firing", 300)
    journal("  Prometheus : WebmailIndisponible = firing")
    boite.attendre("[ALERTE CRITICAL]", "Webmail indisponible")
    boite.attendre("[ALERTE CRITICAL]", "Conteneur arrêté")
    restant = panne - (time.time() - DEBUT_PANNE[0])
    if restant > 0:
        journal(f"  la panne dure encore {int(restant)} s")
        time.sleep(restant)
    journal("RÉPARATION : docker compose start roundcube")
    subprocess.run(COMPOSE_APP + ["start", "roundcube"], check=True, capture_output=True)
    boite.attendre("[RÉSOLU]", "Webmail indisponible", delai=600)
    boite.attendre("[RÉSOLU]", "Conteneur arrêté", delai=600)


DEBUT_PANNE = [0.0]


def captures(*cles: str) -> None:
    python = RACINE / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    journal(f"  captures : {', '.join(cles)}")
    subprocess.run([str(python), str(RACINE / "scripts" / "captures.py"), "--sans-trafic",
                    "--seulement", ",".join(cles)], check=True)


def empecher_veille() -> None:
    """Windows : empêche la mise en veille pendant la démonstration. Une veille suspend la VM
    Docker Desktop : les minuteries d'Alertmanager et les relevés de cAdvisor sont figés."""
    if sys.platform == "win32":
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)


def main() -> None:
    parseur = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parseur.add_argument("scenario", choices=["arret", "bruteforce", "cpu", "tout"])
    parseur.add_argument("--duree-cpu", type=int, default=360, help="durée de la boucle CPU (s)")
    parseur.add_argument("--duree-panne", type=int, default=150, help="durée minimale de l'arrêt de Roundcube (s)")
    parseur.add_argument("--captures", action="store_true", help="prendre les captures d'alertes")
    parseur.add_argument("--vider-boite", action="store_true", help="vider la boîte alertes@ avant de commencer")
    args = parseur.parse_args()

    empecher_veille()
    boite = BoiteAlertes()
    if args.vider_boite:
        boite.vider()
    journal(f"boîte {boite.adresse} : {len(boite.vus)} e-mail(s) déjà présents")
    try:
        if args.scenario in ("bruteforce", "tout"):
            demarrer_bruteforce(boite)
        if args.scenario in ("cpu", "tout"):
            demarrer_cpu(boite, args.duree_cpu)
        if args.scenario in ("bruteforce", "tout"):
            verifier_bruteforce(boite)
        if args.scenario in ("cpu", "tout"):
            verifier_cpu(boite)
        if args.captures and args.scenario == "tout":
            captures("alertes-prometheus", "alertmanager", "dashboard-securite-alertes")
        if args.scenario in ("cpu", "tout"):
            resolution_cpu(boite)
        if args.scenario in ("bruteforce", "tout"):
            resolution_bruteforce(boite)
        if args.scenario in ("arret", "tout"):
            DEBUT_PANNE[0] = time.time()
            scenario_arret(boite, args.duree_panne)
        if args.captures:
            captures("mail-alerte")
    finally:
        # Quoi qu'il arrive, Roundcube est relancé (sans effet s'il tourne déjà).
        subprocess.run(COMPOSE_APP + ["start", "roundcube"], capture_output=True)
    journal("démonstration terminée : chaque alerte a envoyé son e-mail puis sa résolution")


if __name__ == "__main__":
    main()
